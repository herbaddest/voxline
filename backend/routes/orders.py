from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from core.deps import get_current_user
from database import get_db
from models.number import PhoneNumber
from models.order import Order, OrderStatus
from models.user import User
from routes.serializers import order_out
from schemas.common import Page
from schemas.orders import OrderCreate, OrderOut
from services import order_service

router = APIRouter(prefix="/api", tags=["Orders & Progress"])


def _load(db: Session, order_id: int) -> Order:
    return db.scalar(select(Order).options(selectinload(Order.events), joinedload(Order.phone_number).joinedload(PhoneNumber.country))
                     .where(Order.id == order_id).execution_options(populate_existing=True))


@router.post("/orders", response_model=OrderOut, status_code=status.HTTP_201_CREATED,
             summary="Create an order for a number (reserves it); optionally pay from wallet immediately")
def create_order(data: OrderCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    order = order_service.create_order(db, user, data.phone_number_id)
    db.commit()
    if data.pay_now:
        try:
            order_service.pay_order_from_wallet(db, user, order.reference)
            db.commit()
        except HTTPException as exc:
            db.rollback()
            if exc.status_code != status.HTTP_402_PAYMENT_REQUIRED:
                raise
            # Insufficient funds: order stays pending and the number stays reserved.
    return order_out(_load(db, order.id))


@router.post("/orders/{reference}/pay", response_model=OrderOut, summary="Pay a pending order from wallet balance")
def pay_order(reference: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    order = order_service.pay_order_from_wallet(db, user, reference)
    db.commit()
    return order_out(_load(db, order.id))


@router.post("/orders/{reference}/cancel", response_model=OrderOut, summary="Cancel an unpaid order")
def cancel_order(reference: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    order = order_service.cancel_by_user(db, user, reference)
    db.commit()
    return order_out(_load(db, order.id))


@router.get("/progress", response_model=Page[OrderOut], summary="List the current user's orders with progress")
def list_progress(
    status_filter: OrderStatus | None = Query(None, alias="status"),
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
    if open_only:
        stmt = stmt.where(Order.status.notin_(order_service.TERMINAL))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    orders = db.scalars(stmt.options(selectinload(Order.events), joinedload(Order.phone_number).joinedload(PhoneNumber.country))
                        .order_by(Order.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).unique().all()
    return Page(items=[order_out(o) for o in orders], total=total, page=page, page_size=page_size)


@router.get("/progress/{reference}", response_model=OrderOut, summary="Get one order with its full status timeline")
def get_progress(reference: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    order_service.run_housekeeping(db)
    order = order_service.get_user_order(db, user, reference)
    return order_out(_load(db, order.id))
