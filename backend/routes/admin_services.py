"""Admin: proxy products, RDP plans, credential delivery and service status."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from core.config import settings
from core.deps import require_admin
from core.time import utcnow
from database import get_db
from models.base import ProductStatus, ServiceStatus
from models.number import Country
from models.order import Order, OrderEvent, OrderStatus, ServiceType
from decimal import Decimal

from models.proxy import ProxyAuthMethod, ProxyIPVersion, ProxyOrder, ProxyProduct
from models.rdp import RDPOrder, RDPPlan
from models.user import User
from services import pricing
from routes.serializers import order_load_options, order_out, product_out
from schemas.common import Message, Page
from schemas.orders import AdminOrderOut
from schemas.products import (AdminProxyProductOut, AdminRDPPlanOut, ProxyDeliveryIn, ProxyProductCreate, ProxyProductUpdate,
                              RDPDeliveryIn, RDPPlanCreate, RDPPlanUpdate, ServiceStatusUpdate)
from services.credentials import encrypt
from services.notification_service import notify

router = APIRouter(prefix="/api/admin", tags=["Admin · Proxies & RDPs"], dependencies=[Depends(require_admin)])


# ------------------------------------------------------------------ shared product CRUD
def _country(db: Session, country_id: int) -> Country:
    c = db.get(Country, country_id)
    if c is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Unknown country")
    return c


def _get_product(db: Session, model, item_id: int):
    p = db.scalar(select(model).options(joinedload(model.country)).where(model.id == item_id))
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    return p


def _list_products(db: Session, model, schema, q, country_id, status_filter, seeded, page, page_size, extra_search=()):
    stmt = select(model).join(Country).options(joinedload(model.country))
    if q:
        term = f"%{q.strip()}%"
        stmt = stmt.where(or_(model.name.ilike(term), Country.name.ilike(term), *(c.ilike(term) for c in extra_search)))
    if country_id:
        stmt = stmt.where(model.country_id == country_id)
    if status_filter:
        stmt = stmt.where(model.status == status_filter)
    if seeded is not None:
        stmt = stmt.where(model.is_seeded.is_(seeded))
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    rate = pricing.current_rate(db)
    items = db.scalars(stmt.order_by(Country.name, pricing.kes_sort_key(model, rate), model.id).offset((page - 1) * page_size).limit(page_size)).unique().all()
    return Page(items=[product_out(p, schema, rate=rate) for p in items], total=total, page=page, page_size=page_size)


def _check_proxy_price(db: Session, p: ProxyProduct) -> None:
    """IPv4 proxies may not be priced under MIN_IPV4_PROXY_USD (default $8). IPv6 has no floor."""
    if p.ip_version != ProxyIPVersion.ipv4:
        return
    floor = Decimal(settings.MIN_IPV4_PROXY_USD)
    if Decimal(pricing.to_usd(p.price, p.currency, pricing.current_rate(db))) < floor * 100:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"IPv4 proxies start at ${floor:.2f}. Raise the price or choose IPv6.")


def _create_product(db: Session, model, schema, data, check=None):
    _country(db, data.country_id)
    p = model(**data.model_dump())
    if check:
        check(db, p)
    db.add(p)
    db.commit()
    return product_out(_get_product(db, model, p.id), schema, rate=pricing.current_rate(db))


def _update_product(db: Session, model, schema, item_id: int, data, check=None):
    p = db.scalar(select(model).where(model.id == item_id).with_for_update())
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    changes = data.model_dump(exclude_unset=True)
    if "country_id" in changes:
        _country(db, changes["country_id"])
    for k, v in changes.items():
        setattr(p, k, v)   # existing orders keep their own price/spec snapshot
    if check and ({"price", "currency", "ip_version"} & changes.keys()):
        check(db, p)
    db.commit()
    return product_out(_get_product(db, model, item_id), schema, rate=pricing.current_rate(db))


def _delete_product(db: Session, model, instance_model, fk: str, item_id: int) -> Message:
    p = db.scalar(select(model).where(model.id == item_id).with_for_update())
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    if db.scalar(select(func.count(instance_model.id)).where(getattr(instance_model, fk) == p.id)):
        p.status = ProductStatus.archived
        db.commit()
        return Message(detail="This item has order history, so it was archived instead of deleted")
    db.delete(p)
    db.commit()
    return Message(detail="Deleted")


# ------------------------------------------------------------------ proxy products
@router.get("/proxy-products", response_model=Page[AdminProxyProductOut])
def admin_proxy_products(q: str | None = Query(None, max_length=60), country_id: int | None = None,
                         status_filter: ProductStatus | None = Query(None, alias="status"), seeded: bool | None = None,
                         page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200), db: Session = Depends(get_db)):
    return _list_products(db, ProxyProduct, AdminProxyProductOut, q, country_id, status_filter, seeded, page, page_size,
                          (ProxyProduct.city,))


@router.post("/proxy-products", response_model=AdminProxyProductOut, status_code=status.HTTP_201_CREATED)
def create_proxy_product(data: ProxyProductCreate, db: Session = Depends(get_db)):
    return _create_product(db, ProxyProduct, AdminProxyProductOut, data, check=_check_proxy_price)


@router.get("/proxy-products/{product_id}", response_model=AdminProxyProductOut)
def get_proxy_product(product_id: int, db: Session = Depends(get_db)):
    return product_out(_get_product(db, ProxyProduct, product_id), AdminProxyProductOut, rate=pricing.current_rate(db))


@router.patch("/proxy-products/{product_id}", response_model=AdminProxyProductOut)
def update_proxy_product(product_id: int, data: ProxyProductUpdate, db: Session = Depends(get_db)):
    return _update_product(db, ProxyProduct, AdminProxyProductOut, product_id, data, check=_check_proxy_price)


@router.delete("/proxy-products/{product_id}", response_model=Message)
def delete_proxy_product(product_id: int, db: Session = Depends(get_db)):
    return _delete_product(db, ProxyProduct, ProxyOrder, "proxy_product_id", product_id)


# ------------------------------------------------------------------ RDP plans
@router.get("/rdp-plans", response_model=Page[AdminRDPPlanOut])
def admin_rdp_plans(q: str | None = Query(None, max_length=60), country_id: int | None = None,
                    status_filter: ProductStatus | None = Query(None, alias="status"), seeded: bool | None = None,
                    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200), db: Session = Depends(get_db)):
    return _list_products(db, RDPPlan, AdminRDPPlanOut, q, country_id, status_filter, seeded, page, page_size,
                          (RDPPlan.location, RDPPlan.os_name))


@router.post("/rdp-plans", response_model=AdminRDPPlanOut, status_code=status.HTTP_201_CREATED)
def create_rdp_plan(data: RDPPlanCreate, db: Session = Depends(get_db)):
    return _create_product(db, RDPPlan, AdminRDPPlanOut, data)


@router.get("/rdp-plans/{plan_id}", response_model=AdminRDPPlanOut)
def get_rdp_plan(plan_id: int, db: Session = Depends(get_db)):
    return product_out(_get_product(db, RDPPlan, plan_id), AdminRDPPlanOut, rate=pricing.current_rate(db))


@router.patch("/rdp-plans/{plan_id}", response_model=AdminRDPPlanOut)
def update_rdp_plan(plan_id: int, data: RDPPlanUpdate, db: Session = Depends(get_db)):
    return _update_product(db, RDPPlan, AdminRDPPlanOut, plan_id, data)


@router.delete("/rdp-plans/{plan_id}", response_model=Message)
def delete_rdp_plan(plan_id: int, db: Session = Depends(get_db)):
    return _delete_product(db, RDPPlan, RDPOrder, "rdp_plan_id", plan_id)


# ------------------------------------------------------------------ delivery & service status
DELIVERABLE = (OrderStatus.payment_confirmed, OrderStatus.processing, OrderStatus.active)


def _order_with_instance(db: Session, order_id: int, service_type: ServiceType):
    order = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if order is None or order.service_type != service_type:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{service_type.value.upper()} order not found")
    inst = order.proxy_order if service_type == ServiceType.proxy else order.rdp_order
    inst = db.scalar(select(type(inst)).where(type(inst).id == inst.id).with_for_update())
    return order, inst


def _reload(db: Session, order_id: int) -> AdminOrderOut:
    o = db.scalar(select(Order).options(*order_load_options(admin=True)).where(Order.id == order_id)
                  .execution_options(populate_existing=True))
    return order_out(o, admin=True)


def _deliver(db: Session, order: Order, inst, secret: dict, note: str | None, admin: User, noun: str) -> None:
    if order.status not in DELIVERABLE:
        raise HTTPException(status.HTTP_409_CONFLICT, "Access details can only be set on paid orders that are not closed")
    if inst.service_status not in (ServiceStatus.provisioning, ServiceStatus.active, ServiceStatus.suspended):
        raise HTTPException(status.HTTP_409_CONFLICT, "This service has ended")
    replacing = inst.credentials_enc is not None
    inst.credentials_enc = encrypt(secret)
    inst.credentials_set_at = utcnow()
    inst.delivery_note = note
    # The audit trail records THAT details were set and by whom — never the values.
    db.add(OrderEvent(order_id=order.id, status=order.status, actor_id=admin.id,
                      note=f"Access details {'updated' if replacing else 'added'} by support."))
    if order.status == OrderStatus.active:
        notify(db, order.user_id, "order_update", f"{noun} access updated",
               f"New access details for order {order.reference} are available in My Services.", f"/progress/{order.reference}")


@router.put("/proxy-orders/{order_id}/delivery", response_model=AdminOrderOut,
            summary="Set (encrypted) proxy connection details. Write-only: values are never returned to admins.")
def deliver_proxy(order_id: int, data: ProxyDeliveryIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    order, inst = _order_with_instance(db, order_id, ServiceType.proxy)
    if inst.auth_method != ProxyAuthMethod.ip_whitelist and not (data.username and data.password):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "This proxy uses username/password authentication: both are required")
    secret = {"host": data.host, "port": data.port}
    if data.username and data.password:
        secret |= {"username": data.username, "password": data.password}
    _deliver(db, order, inst, secret, data.note, admin, "Proxy")
    db.commit()
    return _reload(db, order_id)


@router.put("/rdp-orders/{order_id}/delivery", response_model=AdminOrderOut,
            summary="Set (encrypted) RDP login details. Write-only: values are never returned to admins.")
def deliver_rdp(order_id: int, data: RDPDeliveryIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    order, inst = _order_with_instance(db, order_id, ServiceType.rdp)
    _deliver(db, order, inst, {"host": data.host, "port": data.port, "username": data.username, "password": data.password},
             data.note, admin, "RDP")
    db.commit()
    return _reload(db, order_id)


def _set_service_status(db: Session, order_id: int, service_type: ServiceType, data: ServiceStatusUpdate, admin: User):
    if data.service_status not in (ServiceStatus.active, ServiceStatus.suspended):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "Only 'active' and 'suspended' can be set here. To end a service, cancel or complete its order.")
    order, inst = _order_with_instance(db, order_id, service_type)
    if order.status != OrderStatus.active or inst.service_status not in (ServiceStatus.active, ServiceStatus.suspended):
        raise HTTPException(status.HTTP_409_CONFLICT, "Only delivered, running services can be suspended or resumed")
    if inst.service_status == data.service_status:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Service is already {data.service_status.value}")
    inst.service_status = data.service_status
    verb = "suspended" if data.service_status == ServiceStatus.suspended else "resumed"
    note = f"Service {verb}." + (f" {data.note}" if data.note else "")
    db.add(OrderEvent(order_id=order.id, status=order.status, actor_id=admin.id, note=note))
    notify(db, order.user_id, "order_update", f"Service {verb}", f"{order.item_label} (order {order.reference}): {note}",
           f"/progress/{order.reference}")
    db.commit()
    return _reload(db, order_id)


@router.patch("/proxy-orders/{order_id}/service-status", response_model=AdminOrderOut, summary="Suspend or resume a proxy")
def proxy_service_status(order_id: int, data: ServiceStatusUpdate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return _set_service_status(db, order_id, ServiceType.proxy, data, admin)


@router.patch("/rdp-orders/{order_id}/service-status", response_model=AdminOrderOut, summary="Suspend or resume an RDP server")
def rdp_service_status(order_id: int, data: ServiceStatusUpdate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return _set_service_status(db, order_id, ServiceType.rdp, data, admin)
