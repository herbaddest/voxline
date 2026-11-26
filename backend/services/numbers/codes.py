"""Which received messages / calls belong to a number order.

* General-use numbers show everything the line receives.
* Service numbers show messages whose sender or text mentions one of the service's keywords
  (e.g. "whatsapp"). Services without keywords show everything.
* An activation only counts what arrived inside its window.

Nothing is ever received until a telecom provider is connected; see services/numbers/messaging.py.
"""
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from models.number_service import DeliveryMethod, NumberMode, NumberService
from models.order import Order
from models.telecom import CallDirection, CallRecord, InboundMessage


def message_filter(service: NumberService | None):
    if service is None or service.is_general or not service.keywords:
        return None
    conds = []
    for k in service.keywords:
        term = f"%{k}%"
        conds.append(InboundMessage.sender.ilike(term))
        conds.append(InboundMessage.body.ilike(term))
    return or_(*conds)


def order_messages_query(order: Order):
    stmt = select(InboundMessage).where(InboundMessage.phone_number_id == order.phone_number_id)
    if order.activated_at is not None:
        stmt = stmt.where(InboundMessage.received_at >= order.activated_at)
    if order.number_mode == NumberMode.activation and order.activation_expires_at is not None:
        stmt = stmt.where(InboundMessage.received_at <= order.activation_expires_at)
    flt = message_filter(order.number_service)
    if flt is not None:
        stmt = stmt.where(flt)
    return stmt


def code_received(db: Session, order: Order) -> bool:
    """True when the activation window caught at least one matching SMS (or an inbound call for voice delivery)."""
    if order.activated_at is None:
        return False
    if db.scalar(select(func.count()).select_from(order_messages_query(order).subquery())):
        return True
    if order.delivery_method == DeliveryMethod.voice:
        conds = [CallRecord.phone_number_id == order.phone_number_id, CallRecord.direction == CallDirection.inbound,
                 CallRecord.started_at >= order.activated_at]
        if order.activation_expires_at is not None:
            conds.append(CallRecord.started_at <= order.activation_expires_at)
        return bool(db.scalar(select(func.count(CallRecord.id)).where(and_(*conds))))
    return False
