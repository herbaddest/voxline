from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from schemas.numbers import CountryBrief


class Money(BaseModel):
    """A price in its list currency plus both display currencies (derived by services/pricing.py)."""
    price: int
    currency: str
    price_usd: int
    price_kes: int


# ------------------------------------------------------------------ public
class NumberServiceOut(BaseModel):
    slug: str
    name: str
    is_general: bool
    description: str | None
    from_price: Money | None = None     # cheapest option where numbers are in stock
    countries_in_stock: int = 0


class CountryOfferOut(BaseModel):
    country: CountryBrief
    activation: Money | None
    rental_7d: Money | None
    rental_30d: Money | None
    sms_stock: int        # free lines that can receive SMS codes for this service
    voice_stock: int      # free lines that can receive voice-call codes


class NumberServiceDetailOut(NumberServiceOut):
    activation_minutes: int
    rental_terms: list[int]
    telecom_connected: bool             # False → codes cannot be received yet; the UI must say so
    countries: list[CountryOfferOut]


# ------------------------------------------------------------------ admin
class PriceRowOut(BaseModel):
    id: int
    country: CountryBrief | None        # None = default for every country
    currency: str
    activation_price: int | None
    rental_7d_price: int | None
    rental_30d_price: int | None
    is_active: bool


class AdminNumberServiceOut(BaseModel):
    id: int
    slug: str
    name: str
    is_general: bool
    description: str | None
    match_keywords: str | None
    is_active: bool
    sort_order: int
    is_seeded: bool
    orders_count: int = 0
    min_price_usd: str                  # configured floor for this service
    default: PriceRowOut | None
    overrides: list[PriceRowOut]
    created_at: datetime


SLUG = r"^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$"


class PriceFields(BaseModel):
    # The price matrix is set in USD (the primary display currency); KES is derived at the current rate.
    currency: Literal["USD"] = "USD"
    activation_price: int | None = Field(default=None, gt=0, description="Minor units; empty = not offered / use default")
    rental_7d_price: int | None = Field(default=None, gt=0)
    rental_30d_price: int | None = Field(default=None, gt=0)


class CountryPriceIn(PriceFields):
    is_active: bool = Field(default=True, description="False = this service is not sold in this country")


class NumberServiceCreate(BaseModel):
    slug: str = Field(pattern=SLUG)
    name: str = Field(min_length=2, max_length=80)
    is_general: bool = False
    description: str | None = Field(default=None, max_length=255)
    match_keywords: str | None = Field(default=None, max_length=255)
    is_active: bool = True
    sort_order: int = Field(default=100, ge=0, le=10_000)
    default_prices: PriceFields | None = None

    @field_validator("slug", mode="before")
    @classmethod
    def lower(cls, v):
        return str(v).strip().lower()


class NumberServiceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    is_general: bool | None = None
    description: str | None = Field(default=None, max_length=255)
    match_keywords: str | None = Field(default=None, max_length=255)
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=10_000)
