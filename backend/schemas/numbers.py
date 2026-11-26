from datetime import datetime

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from models.number import ConnectionStatus, NumberStatus, NumberType
from schemas.common import ORMModel


class CountryBrief(ORMModel):
    id: int
    name: str
    iso_code: str
    dial_code: str


class CountryOut(CountryBrief):
    is_active: bool
    available_count: int = 0


class CountryIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    iso_code: str = Field(min_length=2, max_length=2, pattern=r"^[A-Za-z]{2}$")
    dial_code: str = Field(pattern=r"^\+[0-9]{1,6}$")
    is_active: bool = True

    @field_validator("iso_code")
    @classmethod
    def upper(cls, v: str) -> str:
        return v.upper()


class CountryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    dial_code: str | None = Field(default=None, pattern=r"^\+[0-9]{1,6}$")
    is_active: bool | None = None


class PublicNumberOut(ORMModel):
    """What any visitor may see. Ownership and admin notes are never included."""
    id: int
    number: str
    country: CountryBrief
    number_type: NumberType
    sms_capable: bool
    voice_capable: bool
    price: int | None = None        # legacy per-line price (v1–v5); numbers are now priced per service
    currency: str | None = None
    price_usd: int = 0
    price_kes: int = 0
    billing_period_days: int | None
    status: NumberStatus
    connection_status: ConnectionStatus


class MyNumberOut(ORMModel):
    id: int
    number: str
    country: CountryBrief
    number_type: NumberType
    status: NumberStatus
    connection_status: ConnectionStatus
    sms_capable: bool
    voice_capable: bool
    can_receive_sms: bool
    can_receive_calls: bool
    assigned_at: datetime | None
    expires_at: datetime | None
    billing_period_days: int | None
    order_reference: str | None = None
    order_status: str | None = None
    paid_usd: int | None = None      # from the order's pricing snapshot
    paid_amount: int | None = None   # KES charged
    paid_currency: str | None = None
    number_service: str | None = None          # e.g. "WhatsApp"
    number_service_general: bool | None = None
    number_mode: str | None = None             # activation | rental
    delivery_method: str | None = None         # sms | voice
    activation_expires_at: datetime | None = None
    code_received: bool = False            # an activation's code has arrived (no customer refund after this)
    can_cancel: bool = False               # customer can still cancel this activation for a refund
    telecom_connected: bool = False


class AdminNumberOut(PublicNumberOut):
    provider: str
    provider_number_id: str | None
    is_seeded: bool
    notes: str | None
    owner_id: int | None
    owner_email: str | None = None
    reserved_until: datetime | None
    assigned_at: datetime | None
    expires_at: datetime | None
    created_at: datetime
    updated_at: datetime


E164 = r"^\+[1-9][0-9]{6,14}$"


class NumberCreate(BaseModel):
    number: str = Field(pattern=E164, description="E.164 format, e.g. +254700123456")
    country_id: int
    number_type: NumberType = NumberType.mobile
    sms_capable: bool = True
    voice_capable: bool = False
    status: NumberStatus = NumberStatus.available
    provider: str = Field(default="manual", max_length=40)
    provider_number_id: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("number", mode="before")
    @classmethod
    def normalise(cls, v):
        return "".join(ch for ch in str(v) if ch.isdigit() or ch == "+")


class NumberUpdate(BaseModel):
    country_id: int | None = None
    number_type: NumberType | None = None
    sms_capable: bool | None = None
    voice_capable: bool | None = None
    status: NumberStatus | None = None
    connection_status: ConnectionStatus | None = None
    provider: str | None = Field(default=None, max_length=40)
    provider_number_id: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=500)
