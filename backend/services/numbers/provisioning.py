"""Number purchasing / activation.

Without a telecom provider, provisioning is manual: an administrator arranges the line
out-of-band and updates the order. The number stays `not_connected` until a provider
confirms it, so it is never presented as able to receive SMS or calls.
"""
from datetime import timedelta

from core.config import settings
from core.time import utcnow
from models.number import ConnectionStatus, NumberStatus, PhoneNumber
from services.numbers.providers.registry import get_provider


def begin_provisioning(number: PhoneNumber) -> str:
    provider = get_provider()
    if not provider.is_configured() or number.provider in ("manual", "seed"):
        return "Manual provisioning — an administrator will activate this number."
    result = provider.acquire_number(number.number, number.provider_number_id)
    number.provider_number_id = result.provider_number_id
    number.connection_status = ConnectionStatus.pending_activation
    return "Number acquired from provider; awaiting activation."


def activate(number: PhoneNumber, owner_id: int, billing_period_days: int | None) -> None:
    now = utcnow()
    number.status = NumberStatus.assigned
    number.owner_id = owner_id
    number.reserved_until = None
    number.assigned_at = now
    number.expires_at = now + timedelta(days=billing_period_days) if billing_period_days else None

    provider = get_provider()
    if provider.is_configured() and number.provider_number_id and number.provider not in ("manual", "seed"):
        base = settings.public_api_base
        result = provider.activate_number(number.provider_number_id, f"{base}/api/telecom/sms", f"{base}/api/telecom/voice")
        number.connection_status = ConnectionStatus.connected if result.connected else ConnectionStatus.pending_activation
        if result.expires_at:
            number.expires_at = result.expires_at


def release(number: PhoneNumber, relist: bool) -> None:
    """Detach a number from its owner. Relisted numbers go back on sale; otherwise they await admin review."""
    provider = get_provider()
    if provider.is_configured() and number.provider_number_id and number.provider not in ("manual", "seed") and not relist:
        provider.release_number(number.provider_number_id)
    number.owner_id = None
    number.reserved_until = None
    number.assigned_at = None
    number.expires_at = None
    number.connection_status = ConnectionStatus.not_connected
    number.status = NumberStatus.available if relist else NumberStatus.inactive
