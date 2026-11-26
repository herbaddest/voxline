from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from core.deps import get_current_user
from database import get_db
from models.order import Order, OrderStatus, ServiceType
from models.user import User
from routes.serializers import order_load_options, order_out
from schemas.common import Page
from models.number_service import DeliveryMethod, NumberMode
from services.orders.base import OrderRequest
from services.orders.registry import get_handler
from schemas.orders import OrderCreate, OrderOut, QuoteOut
from schemas.wallet import DepositInitOut
from services import paystack_service, pricing
from services.paystack_service import PaystackClient, get_client
from services.orders import service as order_service

router = APIRouter(prefix="/api", tags=["Orders & Progress"])


def _load(db: Session, order_id: int) -> Order:
    return db.scalar(select(Order).options(*order_load_options()).where(Order.id == order_id)
                     .execution_options(populate_existing=True))


def _request(data) -> OrderRequest:
    return OrderRequest(item_id=data.item_id, number_service=data.number_service, country=data.country, mode=data.mode,
                        rental_days=data.rental_days, delivery=data.delivery)


@router.get("/orders/quote", response_model=QuoteOut,
            summary="Price breakdown at the current rate: USD reference, KES price, fees, KES total. "
                    "Proxies/RDPs: item_id. Numbers: number_service + country + mode (+ rental_days).")
def quote(service_type: ServiceType, item_id: int | None = None, number_service: str | None = None,
          country: str | None = Query(None, min_length=2, max_length=2), mode: NumberMode | None = None,
          rental_days: int | None = None, delivery: DeliveryMethod | None = None, db: Session = Depends(get_db)):
    req = OrderRequest(item_id=item_id, number_service=number_service, country=country, mode=mode,
                       rental_days=rental_days, delivery=delivery)
    price, currency = get_handler(service_type).price(db, req)
    rate = pricing.current_rate(db)
    q = pricing.quote(price, currency, rate)
    return QuoteOut(service_type=service_type, item_id=item_id, list_price=q.list_price, list_currency=q.list_currency,
                    price_usd=q.price_usd, price_kes=q.price_kes, fee_amount=q.fee_amount, fee_percent=float(rate.fee_percent),
                    fee_fixed=rate.fee_fixed, total=q.total, currency=pricing.SETTLEMENT, fx_rate=float(rate.usd_kes),
                    rate_updated_at=rate.updated_at)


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


@router.post("/orders/{reference}/pay", response_model=OrderOut, summary="Pay a pending order from wallet balance")
def pay_order(reference: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    order = order_service.pay_order_from_wallet(db, user, reference)
    db.commit()
    return order_out(_load(db, order.id))


@router.post("/orders/{reference}/paystack", response_model=DepositInitOut, status_code=status.HTTP_201_CREATED,
             summary="Pay a pending order with Paystack (charges the order's KES total)")
def pay_with_paystack(reference: str, user: User = Depends(get_current_user), db: Session = Depends(get_db),
                      client: PaystackClient = Depends(get_client)):
    order = order_service.get_user_order(db, user, reference, lock=True)
    try:
        tx = paystack_service.initialize_order_payment(db, client, user, order)
    except order_service.ReservationExpired:
        db.commit()
        raise
    db.commit()
    return DepositInitOut(reference=tx.reference, authorization_url=tx.authorization_url, access_code=tx.access_code)


@router.post("/orders/{reference}/cancel", response_model=OrderOut, summary="Cancel an unpaid order")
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
    return order_out(_load(db, order.id))
