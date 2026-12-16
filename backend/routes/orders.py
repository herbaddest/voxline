from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from core.deps import get_current_user
from database import get_db
from models.order import Order, OrderStatus, PaymentStatus, ServiceType
from models.user import User
from routes.serializers import order_load_options, order_out
from schemas.common import Page
from models.number_service import DeliveryMethod, NumberMode
from services.orders.base import OrderRequest
from services.orders.registry import get_handler
from schemas.orders import OrderCreate, OrderOut, QuoteOut
from services import palpluss_service, pricing
from services.orders import service as order_service

router = APIRouter(prefix="/api", tags=["Orders & Progress"])


def _load(db: Session, order_id: int) -> Order:
    return db.scalar(select(Order).options(*order_load_options()).where(Order.id == order_id)
                     .execution_options(populate_existing=True))


def _request(data) -> OrderRequest:
    return OrderRequest(item_id=data.item_id, number_service=data.number_service, country=data.country, mode=data.mode,
                        rental_days=data.rental_days, delivery=data.delivery)


@router.get("/orders/quote", response_model=QuoteOut,
            summary="Price in credits (USD) with the KES reference at the current rate. "
                    "Proxies/RDPs: item_id. Numbers: number_service + country + mode (+ rental_days).")
def quote(service_type: ServiceType, item_id: int | None = None, number_service: str | None = None,
          country: str | None = Query(None, min_length=2, max_length=2), mode: NumberMode | None = None,
          rental_days: int | None = None, delivery: DeliveryMethod | None = None, db: Session = Depends(get_db)):
    req = OrderRequest(item_id=item_id, number_service=number_service, country=country, mode=mode,
                       rental_days=rental_days, delivery=delivery)
    price, currency = get_handler(service_type).price(db, req)
    rate = pricing.current_rate(db)
    usd, kes = pricing.dual(price, currency, rate)
    m_fee, m_round, m_total = pricing.mpesa_total(kes, rate)
    return QuoteOut(service_type=service_type, item_id=item_id, list_price=price, list_currency=currency.upper(),
                    price_usd=usd, price_kes=kes, fee_amount=0, fee_percent=0, fee_fixed=0, total=usd,
                    currency=pricing.CREDITS, fx_rate=float(rate.usd_kes), rate_updated_at=rate.updated_at,
                    mpesa_fee=m_fee, mpesa_rounding=m_round, mpesa_total=m_total)


@router.post("/orders", response_model=OrderOut, status_code=status.HTTP_201_CREATED,
             summary="Order a number, proxy or RDP plan (reserves it); optionally pay from wallet immediately")
def create_order(data: OrderCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    order = order_service.create_order(db, user, data.service_type, _request(data))
    db.commit()
    if data.pay_now:
        try:
            order_service.pay_order_from_wallet(db, user, order.reference)
            db.commit()
        except HTTPException as exc:
            db.rollback()
            if exc.status_code != status.HTTP_402_PAYMENT_REQUIRED:
                raise
            # Insufficient funds: the order stays pending and the item stays reserved.
    return order_out(_load(db, order.id))


@router.post("/orders/{reference}/pay", response_model=OrderOut, summary="Pay a pending order with credits")
def pay_order(reference: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    order = order_service.pay_order_from_wallet(db, user, reference)
    db.commit()
    return order_out(_load(db, order.id))


@router.post("/orders/{reference}/cancel", response_model=OrderOut,
             summary="Cancel an unpaid order, or an active number activation that hasn't received a code (refunds the credits)")
def cancel_order(reference: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    order = order_service.cancel_by_user(db, user, reference)
    db.commit()
    return order_out(_load(db, order.id))


@router.get("/progress", response_model=Page[OrderOut], summary="List the current user's orders (all categories)")
def list_progress(
    status_filter: OrderStatus | None = Query(None, alias="status"),
    service_type: ServiceType | None = None,
    open_only: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    order_service.run_housekeeping(db)
    stmt = select(Order).where(Order.user_id == user.id)
    if status_filter:
        stmt = stmt.where(Order.status == status_filter)
    if service_type:
        stmt = stmt.where(Order.service_type == service_type)
    if open_only:
        stmt = stmt.where(Order.status.notin_(order_service.TERMINAL))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    orders = db.scalars(stmt.options(*order_load_options()).order_by(Order.created_at.desc(), Order.id.desc())
                        .offset((page - 1) * page_size).limit(page_size)).unique().all()
    return Page(items=[order_out(o) for o in orders], total=total, page=page, page_size=page_size)


@router.get("/progress/{reference}", response_model=OrderOut, summary="Get one order with its full status timeline")
def get_progress(reference: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    order_service.run_housekeeping(db)
    order = order_service.get_user_order(db, user, reference)
    out = order_out(_load(db, order.id))
    if order.status == OrderStatus.pending and order.payment_status == PaymentStatus.unpaid:
        out.mpesa_total = palpluss_service.order_charge(db, order)[2]
    return out
