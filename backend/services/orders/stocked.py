"""Shared handler logic for stock-tracked catalogue products (proxies, RDP plans).

Each product keeps an optional `stock` counter (None = unlimited). Reserving decrements it under a
row lock; cancelling or failing before delivery puts it back. Each purchase gets a service-instance
row (ProxyOrder / RDPOrder) holding a snapshot of the specs and the encrypted credentials.
"""
from datetime import timedelta

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from core.time import utcnow
from models.base import ProductStatus, ServiceStatus
from models.order import Order, OrderStatus
from services.orders.base import OrderRequest, ReservedItem, ServiceHandler

LIVE = (ServiceStatus.active, ServiceStatus.suspended)


class StockedProductHandler(ServiceHandler):
    product_model: type
    instance_model: type
    instance_attr: str        # Order relationship name: "proxy_order" / "rdp_order"
    product_fk: str           # instance column referencing the product

    # -- hooks for subclasses ------------------------------------------------
    def describe(self, product) -> tuple[str, str | None]:
        raise NotImplementedError

    def build_instance(self, order: Order, product):
        raise NotImplementedError

    def provider(self):
        raise NotImplementedError

    def processing_note(self) -> str:
        return f"Your {self.noun} is being prepared. Connection details will appear in My Services once it is ready."

    # -- implementation --------------------------------------------------------
    def instance(self, order: Order):
        inst = getattr(order, self.instance_attr)
        if inst is None:
            raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Order is missing its service record")
        return inst

    def _require_item(self, req: OrderRequest) -> int:
        if req.item_id is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "item_id is required")
        return req.item_id

    def price(self, db: Session, req: OrderRequest) -> tuple[int, str]:
        p = db.get(self.product_model, self._require_item(req))
        if p is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Item not found")
        return p.price, p.currency

    def reserve(self, db: Session, user, req: OrderRequest, reserved_until) -> ReservedItem:
        item_id = self._require_item(req)
        P = self.product_model
        product = db.scalar(select(P).options(joinedload(P.country)).where(P.id == item_id).with_for_update(of=P))
        if product is None or product.status == ProductStatus.archived:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"{self.noun.capitalize()} not found")
        if product.status != ProductStatus.active or not product.country.is_active:
            raise HTTPException(status.HTTP_409_CONFLICT, "This product is not available right now")
        if not product.in_stock:
            raise HTTPException(status.HTTP_409_CONFLICT, "This product is out of stock")
        if product.stock is not None:
            product.stock -= 1
        label, detail = self.describe(product)
        return ReservedItem(label=label, detail=detail, country_name=product.country.name,
                            country_iso=product.country.iso_code, amount=product.price, currency=product.currency,
                            period_days=product.duration_days, context=product)

    def attach(self, db: Session, order: Order, reserved: ReservedItem) -> None:
        db.add(self.build_instance(order, reserved.context))
        db.flush()

    def on_processing(self, db: Session, order: Order) -> str | None:
        return self.processing_note()

    def on_active(self, db: Session, order: Order) -> str | None:
        inst = self.instance(order)
        provider = self.provider()
        if inst.credentials_enc is None and provider.is_automatic():
            from services.credentials import encrypt
            inst.credentials_enc = encrypt(provider.provision(inst))
            inst.credentials_set_at = utcnow()
        if inst.credentials_enc is None:
            raise HTTPException(status.HTTP_409_CONFLICT,
                                f"Add the {self.noun} access details (Delivery) before marking this order active.")
        now = utcnow()
        inst.service_status = ServiceStatus.active
        inst.activated_at = now
        inst.expires_at = now + timedelta(days=inst.duration_days)
        return f"Access details are available in My Services."

    def on_completed(self, db: Session, order: Order) -> None:
        inst = self.instance(order)
        if inst.service_status in LIVE or inst.service_status == ServiceStatus.provisioning:
            inst.service_status = ServiceStatus.expired

    def on_cancelled(self, db: Session, order: Order, was_active: bool) -> None:
        inst = self.instance(order)
        if was_active:
            inst.service_status = ServiceStatus.terminated
            provider = self.provider()
            if provider.is_automatic():
                provider.terminate(inst)
            return
        inst.service_status = ServiceStatus.cancelled
        product = db.scalar(select(self.product_model).where(self.product_model.id == getattr(inst, self.product_fk)).with_for_update())
        if product is not None and product.stock is not None:
            product.stock += 1

    def expire_ended_terms(self, db: Session) -> list[Order]:
        M = self.instance_model
        rows = db.scalars(select(M).where(M.service_status.in_(LIVE), M.expires_at < utcnow()).with_for_update(skip_locked=True)).all()
        ended = []
        for inst in rows:
            inst.service_status = ServiceStatus.expired
            if inst.order.status == OrderStatus.active:
                ended.append(inst.order)
        return ended

    def service_id(self, order: Order) -> int | None:
        inst = getattr(order, self.instance_attr)
        return inst.id if inst else None
