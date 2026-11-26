"""Telecom provider contract.

Voxline talks to phone-number providers (Twilio, Telnyx, Vonage, Africa's Talking, ...) only
through this interface. To connect a real provider:

1. Create `services/providers/<name>.py` with a class implementing `TelecomProvider`.
2. Register it in `services/providers/registry.py`.
3. Set `TELECOM_PROVIDER=<name>` (+ the provider's credentials) in the environment.

Nothing else in the application needs to change: inventory sync, provisioning, SMS and
voice services call these methods and store results in existing tables.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime


class ProviderError(Exception):
    """Raised when the provider rejects or fails a request."""


class ProviderNotConfigured(ProviderError):
    """Raised when no telecom provider is connected."""


@dataclass
class ProviderNumber:
    e164: str
    country_iso: str
    provider_number_id: str
    number_type: str = "mobile"
    sms_capable: bool = True
    voice_capable: bool = False
    monthly_cost_minor: int | None = None
    currency: str | None = None
    metadata: dict = field(default_factory=dict)


@dataclass
class ProvisionResult:
    provider_number_id: str
    connected: bool  # True once the line can actually receive traffic
    expires_at: datetime | None = None
    metadata: dict = field(default_factory=dict)


@dataclass
class InboundSms:
    provider_message_id: str
    to_e164: str
    sender: str
    body: str
    received_at: datetime
    raw: dict = field(default_factory=dict)


@dataclass
class InboundCall:
    provider_call_id: str
    to_e164: str
    caller: str
    status: str
    started_at: datetime
    duration_seconds: int = 0
    raw: dict = field(default_factory=dict)


class TelecomProvider(ABC):
    name: str = "abstract"

    @abstractmethod
    def is_configured(self) -> bool: ...

    # --- Inventory -------------------------------------------------------
    @abstractmethod
    def search_available(self, country_iso: str, number_type: str | None = None, limit: int = 20) -> list[ProviderNumber]: ...

    @abstractmethod
    def check_availability(self, e164: str) -> bool: ...

    # --- Purchasing / lifecycle -----------------------------------------
    @abstractmethod
    def acquire_number(self, e164: str, provider_number_id: str | None = None) -> ProvisionResult: ...

    @abstractmethod
    def activate_number(self, provider_number_id: str, sms_webhook_url: str, voice_webhook_url: str | None) -> ProvisionResult: ...

    @abstractmethod
    def renew_number(self, provider_number_id: str, days: int) -> datetime | None: ...

    @abstractmethod
    def release_number(self, provider_number_id: str) -> None: ...

    # --- Messaging & voice ----------------------------------------------
    @abstractmethod
    def fetch_messages(self, provider_number_id: str, since: datetime | None = None) -> list[InboundSms]: ...

    @abstractmethod
    def parse_sms_webhook(self, headers: dict, body: bytes) -> InboundSms: ...

    @abstractmethod
    def parse_call_webhook(self, headers: dict, body: bytes) -> InboundCall: ...
