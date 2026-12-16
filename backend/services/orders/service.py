"""Shared order engine for every service category (numbers, proxies, RDPs).

Lifecycle
    pending ──pay──▶ payment_confirmed ──▶ processing ──▶ active ──▶ completed
       │                    │                   │            │
       └──────────────▶ cancelled / failed ◀────┴────────────┘

* `pending → payment_confirmed` happens ONLY through a successful debit of the customer's credits
  (1 credit = $1). Customers get credits by M-Pesa through Palpluss — a credit pack, or the exact
  amount of one reserved order — and only after the payment is verified with the Palpluss API
  (services/palpluss_service.py). An M-Pesa order payment adds its credits and pays the order from
  them in the same database transaction, so payment status and order status stay separate and a
  failed or unverified payment never activates anything.
* Prices are converted once, at order time, by services/pricing.py and frozen on the order
  (list price + currency, USD charged in credits, KES reference, rate).
* Instant categories (numbers) go payment_confirmed → processing → active in the same request, so
  the customer sees the number immediately.
* Cancelling/failing a paid order before it becomes active refunds the credits automatically.
* Unpaid orders release their item after ORDER_RESERVATION_MINUTES.
* Category-specific work (reserving a number, decrementing proxy stock, delivering RDP
  credentials, …) is delegated to the category's ServiceHandler (services/orders/registry.py).
"""
from datetime import timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from core.config import settings
from core.security import generate_reference
from core.time import utcnow
from models.order import Order, OrderEvent, OrderStatus, PaymentStatus, ServiceType
from models.user import User
from models.wallet import WalletEntryKind
from services import pricing, wallet_service
from services.notification_service import notify
from services.orders.base import OrderRequest
from services.orders.registry import all_handlers, get_handler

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
    body = f"Order {order.reference} ({order.item_label}) is now: {label}."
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


def _new_reference(db: Session) -> str:
    for _ in range(10):
        ref = generate_reference("VX", 8)
        if not db.scalar(select(Order.id).where(Order.reference == ref)):
            return ref
    raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Could not allocate an order reference")


def create_order(db: Session, user: User, service_type: ServiceType, req: OrderRequest) -> Order:
    expire_stale_reservations(db)
    open_unpaid = db.scalar(select(func.count(Order.id)).where(Order.user_id == user.id, Order.status == OrderStatus.pending))
    if open_unpaid >= MAX_OPEN_UNPAID_ORDERS:
        raise HTTPException(status.HTTP_409_CONFLICT, f"You already have {MAX_OPEN_UNPAID_ORDERS} unpaid orders. Pay or cancel one first.")

    handler = get_handler(service_type)
    reserved_until = utcnow() + timedelta(minutes=settings.ORDER_RESERVATION_MINUTES)
    item = handler.reserve(db, user, req, reserved_until)
    rate = pricing.current_rate(db)
    price_usd, price_kes = pricing.dual(item.amount, item.currency, rate)

    order = Order(
        reference=_new_reference(db), user_id=user.id, service_type=service_type, item_label=item.label,
        item_detail=item.detail, country_snapshot=item.country_name, country_iso=item.country_iso,
        amount=price_usd, currency=pricing.CREDITS, list_price=item.amount, list_currency=item.currency.upper(),
        price_usd=price_usd, price_kes=price_kes, fee_amount=0, fx_rate=rate.usd_kes,
        pricing_rate_id=rate.id, billing_period_days=item.period_days,
        status=OrderStatus.pending, payment_status=PaymentStatus.unpaid, reserved_until=reserved_until,
        status_note="Awaiting payment", **item.order_fields,
    )
    db.add(order)
    db.flush()
    handler.attach(db, order, item)
    db.add(OrderEvent(order_id=order.id, status=OrderStatus.pending, actor_id=user.id,
                      note=f"{handler.noun.capitalize()} reserved until payment (holds for {settings.ORDER_RESERVATION_MINUTES} minutes)."))
    return order


class ReservationExpired(HTTPException):
    def __init__(self):
        super().__init__(status.HTTP_409_CONFLICT, "The reservation expired. Please place the order again.")


def ensure_payable(db: Session, order: Order) -> None:
    if order.status != OrderStatus.pending or order.payment_status != PaymentStatus.unpaid:
        raise HTTPException(status.HTTP_409_CONFLICT, "This order is not awaiting payment")
    if order.reserved_until and order.reserved_until < utcnow():
        _expire(db, order)
        raise ReservationExpired()


def pay_order_from_wallet(db: Session, user: User, reference: str) -> Order:
    order = get_user_order(db, user, reference, lock=True)
    try:
        ensure_payable(db, order)
    except ReservationExpired:
        db.commit()
        raise
    return _settle_from_wallet(db, order, user.id, "Paid with credits.")


def _settle_from_wallet(db: Session, order: Order, actor_id: int | None, note: str) -> Order:
    wallet = wallet_service.lock_wallet(db, order.user_id)
    try:
        wallet_service.debit(db, wallet, wallet_service.order_credits(order), WalletEntryKind.order_payment,
                             f"PAY-{order.reference}", f"{order.item_label} (order {order.reference})",
                             order_id=order.id, actor_id=actor_id)
    except wallet_service.InsufficientFunds:
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, "Not enough credits. Top up and try again.")

    handler = get_handler(order.service_type)
    handler.on_paid(db, order)
    order.payment_method = "credits"
    order.payment_status = PaymentStatus.paid
    order.paid_at = utcnow()
    order.reserved_until = None
    _event(db, order, OrderStatus.payment_confirmed, note, actor_id)
    if handler.instant_activation:
        _event(db, order, OrderStatus.processing, handler.on_processing(db, order), None)
        _event(db, order, OrderStatus.active, handler.on_active(db, order), None)
    _notify_status(db, order, order.status_note if handler.instant_activation else None)
    return order


def _refund(db: Session, order: Order, description: str, actor_id: int | None = None) -> None:
    wallet = wallet_service.lock_wallet(db, order.user_id)
    wallet_service.credit(db, wallet, wallet_service.order_credits(order), WalletEntryKind.refund, f"REF-{order.reference}",
                          description, order_id=order.id, actor_id=actor_id)
    order.payment_status = PaymentStatus.refunded


def cancel_by_user(db: Session, user: User, reference: str) -> Order:
    """Unpaid orders: release the reservation. Active activations with no code yet: refund and release."""
    order = get_user_order(db, user, reference, lock=True)
    handler = get_handler(order.service_type)
    if order.status == OrderStatus.pending:
        handler.on_cancelled(db, order, was_active=False)
        _event(db, order, OrderStatus.cancelled, "Cancelled by customer.", user.id)
        return order
    if order.status == OrderStatus.active and order.payment_status == PaymentStatus.paid:
        handler.customer_cancel(db, order)   # raises 409 when not allowed
        _refund(db, order, f"Refund for order {order.reference}: cancelled before a code arrived", user.id)
        _event(db, order, OrderStatus.cancelled, "Cancelled by customer before a code arrived. Credits refunded.", user.id)
        _notify_status(db, order, None)
        return order
    raise HTTPException(status.HTTP_409_CONFLICT, "This order can't be cancelled. Contact support.")


def admin_set_status(db: Session, order_id: int, new_status: OrderStatus, note: str | None, admin: User) -> Order:
    order = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if order is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order not found")
    if new_status == order.status:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Order already has this status")
    if new_status not in ADMIN_TRANSITIONS.get(order.status, set()):
        hint = " Payment can only be confirmed by a verified wallet debit." if new_status == OrderStatus.payment_confirmed else ""
        raise HTTPException(status.HTTP_409_CONFLICT, f"Cannot move order from {order.status.value} to {new_status.value}.{hint}")

    handler = get_handler(order.service_type)
    auto_note = None
    if new_status == OrderStatus.processing:
        auto_note = handler.on_processing(db, order)
    elif new_status == OrderStatus.active:
        auto_note = handler.on_active(db, order)
    elif new_status == OrderStatus.completed:
        handler.on_completed(db, order)
    elif new_status in (OrderStatus.cancelled, OrderStatus.failed):
        was_active = order.status == OrderStatus.active
        if order.payment_status == PaymentStatus.paid and (not was_active or handler.refundable_when_active(db, order)):
            _refund(db, order, f"Refund for order {order.reference}", admin.id)
            auto_note = "Credits refunded."
        handler.on_cancelled(db, order, was_active=was_active)

    full_note = " ".join(p for p in (note, auto_note) if p) or None
    _event(db, order, new_status, full_note, admin.id)
    _notify_status(db, order, full_note)
    return order


# ---------------------------------------------------------------- housekeeping
def _expire(db: Session, order: Order) -> None:
    get_handler(order.service_type).on_cancelled(db, order, was_active=False)
    _event(db, order, OrderStatus.cancelled, "Reservation expired before payment.", None)


def expire_stale_reservations(db: Session) -> int:
    stale = db.scalars(select(Order).where(Order.status == OrderStatus.pending, Order.reserved_until < utcnow())
                       .with_for_update(skip_locked=True)).all()
    for order in stale:
        _expire(db, order)
    if stale:
        db.flush()
    return len(stale)


def expire_ended_terms(db: Session) -> int:
    """Close active orders whose service term has ended, for every category."""
    count = 0
    for handler in all_handlers():
        for order in handler.expire_ended_terms(db):
            _event(db, order, OrderStatus.completed, "Service term ended.", None)
            _notify_status(db, order)
            count += 1
    db.flush()
    return count


def close_activations(db: Session) -> int:
    """Close single-use activations whose window ended. No code received → failed and refunded."""
    count = 0
    for handler in all_handlers():
        for order, used in handler.ended_activations(db):
            if used:
                _event(db, order, OrderStatus.completed, "Activation window closed. The number has been released.", None)
            else:
                _refund(db, order, f"Refund for order {order.reference}: no code received")
                _event(db, order, OrderStatus.failed,
                       f"No code arrived within {settings.ACTIVATION_WINDOW_MINUTES} minutes. Credits refunded.", None)
            _notify_status(db, order, order.status_note if not used else None)
            count += 1
    db.flush()
    return count


def run_housekeeping(db: Session) -> dict:
    result = {"expired_reservations": expire_stale_reservations(db), "closed_activations": close_activations(db),
              "ended_terms": expire_ended_terms(db)}
    db.commit()
    return result
