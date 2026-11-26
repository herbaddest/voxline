from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from schemas.common import ORMModel


class PricingOut(BaseModel):
    base: str = "USD"
    quote: str
    usd_kes_rate: float
    fee_percent: float
    fee_fixed: int          # KES minor units
    updated_at: datetime | None
    source: str             # "admin" | "config" (env default, no admin rate saved yet)


class PricingRateOut(ORMModel):
    id: int
    usd_kes_rate: float
    fee_percent: float
    fee_fixed: int
    note: str | None
    source: str
    created_by_email: str | None = None
    created_at: datetime


class PricingUpdate(BaseModel):
    usd_kes_rate: Decimal = Field(gt=0, le=100000, max_digits=12, decimal_places=4, description="KES per 1 USD")
    fee_percent: Decimal = Field(default=Decimal("0"), ge=0, le=50, max_digits=5, decimal_places=2)
    fee_fixed: int = Field(default=0, ge=0, le=10_000_000, description="Fixed fee per order, KES minor units")
    note: str | None = Field(default=None, max_length=255)
