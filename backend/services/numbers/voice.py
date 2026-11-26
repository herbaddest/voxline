"""Call handling. Calls only exist for voice-capable numbers connected through a real provider."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from models.number import PhoneNumber
from models.telecom import CallDirection, CallRecord
from services.numbers.messaging import FeatureUnavailable
from services.numbers.providers.base import InboundCall
from services.numbers.providers.registry import get_provider


def voice_availability(number: PhoneNumber) -> tuple[bool, str]:
    if not get_provider().is_configured():
        return False, "Calls are not available yet — no telecom provider is connected to Voxline."
    if not number.voice_capable:
        return False, "This number does not support voice calls."
    if not number.can_receive_calls:
        return False, "This number is not connected to the telecom network yet."
    return True, "ok"


def list_calls(db: Session, number: PhoneNumber, limit: int = 50) -> list[CallRecord]:
    ok, reason = voice_availability(number)
    if not ok:
        raise FeatureUnavailable(reason)
    return list(db.scalars(
        select(CallRecord).where(CallRecord.phone_number_id == number.id).order_by(CallRecord.started_at.desc()).limit(limit)
    ))


def ingest_inbound_call(db: Session, call: InboundCall, provider_name: str) -> CallRecord | None:
    number = db.scalar(select(PhoneNumber).where(PhoneNumber.number == call.to_e164))
    if number is None or not number.can_receive_calls:
        return None
    rec = CallRecord(phone_number_id=number.id, user_id=number.owner_id, direction=CallDirection.inbound,
                     counterparty=call.caller, status=call.status, duration_seconds=call.duration_seconds,
                     started_at=call.started_at, provider=provider_name, provider_call_id=call.provider_call_id,
                     raw_payload=call.raw)
    db.add(rec)
    return rec
