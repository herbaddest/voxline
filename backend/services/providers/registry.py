from functools import lru_cache

from core.config import settings
from services.providers.base import TelecomProvider
from services.providers.null_provider import NullProvider

# Map TELECOM_PROVIDER values to adapter classes. Add real adapters here, e.g.
#   from services.providers.twilio import TwilioProvider
#   PROVIDERS["twilio"] = TwilioProvider
PROVIDERS: dict[str, type[TelecomProvider]] = {
    "none": NullProvider,
}


@lru_cache
def get_provider() -> TelecomProvider:
    cls = PROVIDERS.get(settings.TELECOM_PROVIDER.lower(), NullProvider)
    return cls()
