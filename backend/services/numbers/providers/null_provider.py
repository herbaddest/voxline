from services.numbers.providers.base import ProviderNotConfigured, TelecomProvider

_MSG = "No telecom provider is connected. Set TELECOM_PROVIDER and implement an adapter in services/providers/."


class NullProvider(TelecomProvider):
    """Default provider: refuses every telecom operation explicitly.

    With this provider, numbers are managed manually by administrators and are never
    shown as able to receive SMS or calls.
    """

    name = "none"

    def is_configured(self) -> bool:
        return False

    def _fail(self, *args, **kwargs):
        raise ProviderNotConfigured(_MSG)

    search_available = check_availability = acquire_number = activate_number = _fail
    renew_number = release_number = fetch_messages = parse_sms_webhook = parse_call_webhook = _fail
