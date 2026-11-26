from functools import lru_cache

from core.config import settings
from services.numbers.providers.base import TelecomProvider
from services.numbers.providers.null_provider import NullProvider

# Map TELECOM_PROVIDER values to adapter classes. Add real adapters here, e.g.
#   from services.numbers.providers.twilio import TwilioProvider
#   PROVIDERS["twilio"] = TwilioProvider
PROVIDERS: dict[str, type[TelecomProvider]] = {
    "none": NullProvider,
}


@lru_cache
def get_provider() -> TelecomProvider:
    cls = PROVIDERS.get(settings.TELECOM_PROVIDER.lower(), NullProvider)
    return cls()
