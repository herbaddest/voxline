"""SMS reception. Messages only exist for numbers connected through a real provider."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from models.number import PhoneNumber
from models.telecom import InboundMessage
from services.numbers.providers.base import InboundSms
from services.numbers.providers.registry import get_provider


class FeatureUnavailable(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def sms_availability(number: PhoneNumber) -> tuple[bool, str]:
    if not get_provider().is_configured():
        return False, "SMS reception is not available yet — no telecom provider is connected to Voxline."
    if not number.sms_capable:
        return False, "This number does not support SMS."
    if not number.can_receive_sms:
        return False, "This number is not connected to the telecom network yet."
    return True, "ok"


def list_messages(db: Session, number: PhoneNumber, limit: int = 50) -> list[InboundMessage]:
    ok, reason = sms_availability(number)
    if not ok:
        raise FeatureUnavailable(reason)
    return list(db.scalars(
        select(InboundMessage).where(InboundMessage.phone_number_id == number.id)
        .order_by(InboundMessage.received_at.desc()).limit(limit)
    ))


def ingest_inbound_sms(db: Session, sms: InboundSms, provider_name: str) -> InboundMessage | None:
    """Store a webhook-delivered SMS (idempotent on provider_message_id)."""
    number = db.scalar(select(PhoneNumber).where(PhoneNumber.number == sms.to_e164))
    if number is None or not number.can_receive_sms:
        return None
    exists = db.scalar(select(InboundMessage.id).where(
        InboundMessage.provider == provider_name, InboundMessage.provider_message_id == sms.provider_message_id))
    if exists:
        return None
    msg = InboundMessage(phone_number_id=number.id, user_id=number.owner_id, sender=sms.sender, body=sms.body,
                         received_at=sms.received_at, provider=provider_name,
                         provider_message_id=sms.provider_message_id, raw_payload=sms.raw)
    db.add(msg)
    return msg
