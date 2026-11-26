"""Orders: creation, wallet payment, status transitions and housekeeping.

Lifecycle
    pending ──pay──▶ payment_confirmed ──▶ processing ──▶ active ──▶ completed
       │                    │                   │            │
       └──────────────▶ cancelled / failed ◀────┴────────────┘

* `pending → payment_confirmed` happens ONLY through a successful wallet debit.
* Cancelling/failing a paid order before it becomes active refunds the wallet automatically.
* Unpaid orders release their number after ORDER_RESERVATION_MINUTES.
"""
from datetime import timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from core.config import settings
from core.security import generate_reference
from core.time import utcnow
from models.number import NumberStatus, PhoneNumber
from models.order import Order, OrderEvent, OrderStatus, PaymentStatus
from models.user import User
from models.wallet import WalletEntryKind
from services import provisioning_service, wallet_service
from services.notification_service import notify

MAX_OPEN_UNPAID_ORDERS = 3
TERMINAL = {OrderStatus.completed, OrderStatus.failed, OrderStatus.cancelled}

# Transitions administrators may perform manually.
ADMIN_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.pending: {OrderStatus.cancelled, OrderStatus.failed},
    OrderStatus.payment_confirmed: {OrderStatus.processing, OrderStatus.cancelled, OrderStatus.failed},
    OrderStatus.processing: {OrderStatus.active, OrderStatus.cancelled, OrderStatus.failed},
    OrderStatus.active: {OrderStatus.completed, OrderStatus.cancelled, OrderStatus.failed},
}

STATUS_LABELS = {
    OrderStatus.pending: "Pending",
    OrderStatus.payment_confirmed: "Payment confirmed",
    OrderStatus.processing: "Processing",
    OrderStatus.active: "Active",
    OrderStatus.completed: "Completed",
    OrderStatus.failed: "Failed",
    OrderStatus.cancelled: "Cancelled",
}


def _event(db: Session, order: Order, new_status: OrderStatus, note: str | None, actor_id: int | None) -> None:
    order.status = new_status
    order.status_note = note
    order.status_updated_at = utcnow()
    db.add(OrderEvent(order_id=order.id, status=new_status, note=note, actor_id=actor_id))


def _notify_status(db: Session, order: Order, note: str | None = None) -> None:
    label = STATUS_LABELS[order.status]
    body = f"Order {order.reference} for {order.number_snapshot} is now: {label}."
    if note:
        body += f" {note}"
    notify(db, order.user_id, "order_update", f"Order {label.lower()}", body, f"/progress/{order.reference}")


def get_user_order(db: Session, user: User, reference: str, lock: bool = False) -> Order:
    stmt = select(Order).where(Order.reference == reference, Order.user_id == user.id)
    if lock:
        stmt = stmt.with_for_update()
    order = db.scalar(stmt)
    if order is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
    return order


def create_order(db: Session, user: User, phone_number_id: int) -> Order:
    expire_stale_reservations(db)
    open_unpaid = db.scalar(
        select(func.count(Order.id)).where(Order.user_id == user.id, Order.status == OrderStatus.pending)
    )
    if open_unpaid >= MAX_OPEN_UNPAID_ORDERS:
        raise HTTPException(status.HTTP_409_CONFLICT, f"You already have {MAX_OPEN_UNPAID_ORDERS} unpaid orders. Pay or cancel one first.")

    number = db.scalar(
        select(PhoneNumber).options(joinedload(PhoneNumber.country)).where(PhoneNumber.id == phone_number_id).with_for_update(of=PhoneNumber)
    )
    if number is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Number not found")
    if number.status != NumberStatus.available or not number.country.is_active:
        raise HTTPException(status.HTTP_409_CONFLICT, "This number is no longer available")

    reserved_until = utcnow() + timedelta(minutes=settings.ORDER_RESERVATION_MINUTES)
    number.status = NumberStatus.reserved
    number.owner_id = user.id
    number.reserved_until = reserved_until

    for _ in range(5):
        ref = generate_reference("VX", 8)
        if not db.scalar(select(Order.id).where(Order.reference == ref)):
            break
    order = Order(
        reference=ref, user_id=user.id, phone_number_id=number.id, number_snapshot=number.number,
        country_snapshot=number.country.name, amount=number.price, currency=number.currency,
        billing_period_days=number.billing_period_days, status=OrderStatus.pending,
        payment_status=PaymentStatus.unpaid, reserved_until=reserved_until,
    )
    db.add(order)
    db.flush()
    db.add(OrderEvent(order_id=order.id, status=OrderStatus.pending,
                      note=f"Number reserved until payment (holds for {settings.ORDER_RESERVATION_MINUTES} minutes).", actor_id=user.id))
    order.status_note = "Awaiting payment"
    return order


def pay_order_from_wallet(db: Session, user: User, reference: str) -> Order:
    order = get_user_order(db, user, reference, lock=True)
    if order.status != OrderStatus.pending or order.payment_status != PaymentStatus.unpaid:
        raise HTTPException(status.HTTP_409_CONFLICT, "This order is not awaiting payment")
    if order.reserved_until and order.reserved_until < utcnow():
        _expire(db, order)
        db.commit()
        raise HTTPException(status.HTTP_409_CONFLICT, "The reservation expired. Please select the number again.")

    wallet = wallet_service.lock_wallet(db, user.id)
    wallet_service.ensure_currency(wallet, order.currency)
    try:
        wallet_service.debit(db, wallet, order.amount, WalletEntryKind.order_payment, f"PAY-{order.reference}",
                             f"Payment for {order.number_snapshot} (order {order.reference})", order_id=order.id, actor_id=user.id)
    except wallet_service.InsufficientFunds:
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, "Insufficient wallet balance. Add funds and try again.")

    number = db.scalar(select(PhoneNumber).where(PhoneNumber.id == order.phone_number_id).with_for_update())
    number.reserved_until = None  # held indefinitely now that it is paid
    order.payment_status = PaymentStatus.paid
    order.paid_at = utcnow()
    order.reserved_until = None
    _event(db, order, OrderStatus.payment_confirmed, "Paid from wallet balance.", user.id)
    _notify_status(db, order)
    return order


def cancel_by_user(db: Session, user: User, reference: str) -> Order:
    order = get_user_order(db, user, reference, lock=True)
    if order.status != OrderStatus.pending:
        raise HTTPException(status.HTTP_409_CONFLICT, "Only unpaid orders can be cancelled. Contact support for paid orders.")
    number = db.scalar(select(PhoneNumber).where(PhoneNumber.id == order.phone_number_id).with_for_update())
    if number.status == NumberStatus.reserved and number.owner_id == user.id:
        provisioning_service.release(number, relist=True)
    _event(db, order, OrderStatus.cancelled, "Cancelled by customer.", user.id)
    return order


def admin_set_status(db: Session, order_id: int, new_status: OrderStatus, note: str | None, admin: User) -> Order:
    order = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if order is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
    if new_status == order.status:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Order already has this status")
    allowed = ADMIN_TRANSITIONS.get(order.status, set())
    if new_status not in allowed:
        hint = " Payment can only be confirmed by a verified wallet debit." if new_status == OrderStatus.payment_confirmed else ""
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"Cannot move order from {order.status.value} to {new_status.value}.{hint}")

    number = db.scalar(select(PhoneNumber).where(PhoneNumber.id == order.phone_number_id).with_for_update())
    auto_note = None

    if new_status == OrderStatus.processing:
        auto_note = provisioning_service.begin_provisioning(number)
    elif new_status == OrderStatus.active:
        provisioning_service.activate(number, order.user_id, order.billing_period_days)
    elif new_status == OrderStatus.completed:
        if number.owner_id == order.user_id:
            provisioning_service.release(number, relist=False)
    elif new_status in (OrderStatus.cancelled, OrderStatus.failed):
        was_active = order.status == OrderStatus.active
        if order.payment_status == PaymentStatus.paid and not was_active:
            wallet = wallet_service.lock_wallet(db, order.user_id)
            wallet_service.credit(db, wallet, order.amount, WalletEntryKind.refund, f"REF-{order.reference}",
                                  f"Refund for order {order.reference}", order_id=order.id, actor_id=admin.id)
            order.payment_status = PaymentStatus.refunded
            auto_note = "Payment refunded to wallet."
        if number.owner_id == order.user_id:
            provisioning_service.release(number, relist=not was_active)

    full_note = " ".join(p for p in (note, auto_note) if p) or None
    _event(db, order, new_status, full_note, admin.id)
    _notify_status(db, order, full_note)
    return order


# ---------------------------------------------------------------- housekeeping
def _expire(db: Session, order: Order) -> None:
    number = db.get(PhoneNumber, order.phone_number_id)
    if number and number.status == NumberStatus.reserved and number.owner_id == order.user_id:
        provisioning_service.release(number, relist=True)
    _event(db, order, OrderStatus.cancelled, "Reservation expired before payment.", None)


def expire_stale_reservations(db: Session) -> int:
    stale = db.scalars(
        select(Order).where(Order.status == OrderStatus.pending, Order.reserved_until < utcnow())
        .with_for_update(skip_locked=True)
    ).all()
    for order in stale:
        _expire(db, order)
    if stale:
        db.flush()
    return len(stale)


def expire_ended_terms(db: Session) -> int:
    """Close active orders whose number term has ended and release the number for admin review."""
    now = utcnow()
    numbers = db.scalars(
        select(PhoneNumber).where(PhoneNumber.status == NumberStatus.assigned, PhoneNumber.expires_at < now)
        .with_for_update(skip_locked=True)
    ).all()
    for number in numbers:
        order = db.scalar(select(Order).where(Order.phone_number_id == number.id, Order.user_id == number.owner_id,
                                              Order.status == OrderStatus.active).order_by(Order.id.desc()))
        if order:
            _event(db, order, OrderStatus.completed, "Number term ended.", None)
            _notify_status(db, order)
        provisioning_service.release(number, relist=False)
    if numbers:
        db.flush()
    return len(numbers)


def run_housekeeping(db: Session) -> dict:
    result = {"expired_reservations": expire_stale_reservations(db), "ended_terms": expire_ended_terms(db)}
    db.commit()
    return result
