"""Centralised currency conversion and checkout pricing.

Every price shown or charged anywhere in Voxline goes through this module:

* Catalogue items keep their original price and pricing currency (USD or KES).
* The active USD→KES rate and checkout fee live in `pricing_rates` (newest row wins) and are
  changed by administrators, never hard-coded in the frontend.
* Customers hold **credits** (1 credit = 1 US dollar, stored in USD cents). Orders debit their USD
  price from credits. Customers pay by M-Pesa (through Palpluss) in KES, the settlement currency:
  either a credit pack or one order, at the KES equivalent plus the checkout fee. M-Pesa only
  charges whole shillings, so that KES total is rounded **up** to the next shilling and the exact
  figure is shown before the customer confirms (never a USD number charged as KES).
* Orders and top-ups store the rate they used, so historical prices never move.

All amounts are integers in minor units (cents). Rounding is half-up to the nearest cent.
"""
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException, status
from sqlalchemy import case, select
from sqlalchemy.orm import Session

from core.config import settings
from models.pricing import PricingRate

USD = "USD"
SETTLEMENT = settings.CURRENCY.upper()   # "KES": what customers pay by M-Pesa
CREDITS = USD                            # wallets hold credits in USD cents
SUPPORTED = (USD, SETTLEMENT)


@dataclass(frozen=True)
class Rate:
    usd_kes: Decimal
    fee_percent: Decimal
    fee_fixed: int
    id: int | None
    updated_at: datetime | None


@dataclass(frozen=True)
class Quote:
    list_price: int
    list_currency: str
    price_usd: int
    price_kes: int
    fee_amount: int
    total: int          # charged, in SETTLEMENT currency
    rate: Rate


def _round(value: Decimal) -> int:
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def current_rate(db: Session) -> Rate:
    row = db.scalar(select(PricingRate).order_by(PricingRate.created_at.desc(), PricingRate.id.desc()).limit(1))
    if row is None:
        return Rate(Decimal(settings.USD_KES_RATE), Decimal("0"), 0, None, None)
    return Rate(Decimal(row.usd_kes_rate), Decimal(row.fee_percent), row.fee_fixed, row.id, row.created_at)


def check_currency(currency: str) -> str:
    c = (currency or "").upper()
    if c not in SUPPORTED:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Prices must be in {' or '.join(SUPPORTED)}")
    return c


def to_kes(amount: int, currency: str, rate: Rate | Decimal) -> int:
    r = rate.usd_kes if isinstance(rate, Rate) else rate
    if currency.upper() == SETTLEMENT:
        return amount
    if currency.upper() == USD:
        return _round(Decimal(amount) * r)
    raise ValueError(f"Unsupported currency {currency}")


def to_usd(amount: int, currency: str, rate: Rate | Decimal) -> int:
    r = rate.usd_kes if isinstance(rate, Rate) else rate
    if currency.upper() == USD:
        return amount
    if currency.upper() == SETTLEMENT:
        return _round(Decimal(amount) / r)
    raise ValueError(f"Unsupported currency {currency}")


def dual(amount: int, currency: str, rate: Rate) -> tuple[int, int]:
    """(usd_cents, kes_cents) for a catalogue price."""
    return to_usd(amount, currency, rate), to_kes(amount, currency, rate)


def fee_for(kes_amount: int, rate: Rate) -> int:
    return _round(Decimal(kes_amount) * rate.fee_percent / Decimal(100)) + rate.fee_fixed


def quote(amount: int, currency: str, rate: Rate) -> Quote:
    usd, kes = dual(amount, currency, rate)
    fee = fee_for(kes, rate)
    return Quote(amount, currency.upper(), usd, kes, fee, kes + fee, rate)


def kes_sort_key(model, rate: Rate):
    """SQL expression for sorting mixed-currency prices by their KES value."""
    return case((model.currency == USD, model.price * float(rate.usd_kes)), else_=model.price)


def apply_prices(out, obj, rate: Rate):
    """Fill `price_usd` / `price_kes` on a response schema from an ORM row with price + currency."""
    out.price_usd, out.price_kes = dual(obj.price, obj.currency, rate)
    return out


def set_rate(db: Session, usd_kes: Decimal, fee_percent: Decimal, fee_fixed: int, note: str | None, actor_id: int | None,
             source: str = "admin") -> PricingRate:
    row = PricingRate(usd_kes_rate=usd_kes, fee_percent=fee_percent, fee_fixed=fee_fixed, note=note,
                      source=source, created_by_id=actor_id)
    db.add(row)
    db.flush()
    return row


def whole_shillings(minor: int) -> int:
    """Round KES cents UP to a whole shilling (M-Pesa STK Push only charges whole shillings)."""
    return -(-minor // 100) * 100


@dataclass(frozen=True)
class TopUp:
    credits: int        # USD cents added to the wallet
    price_kes: int      # KES equivalent at the rate
    fee_amount: int     # KES checkout fee
    total: int          # KES charged by M-Pesa: price_kes + fee_amount + rounding (whole shillings)
    rate: Rate
    rounding: int = 0   # KES cents added to reach a whole shilling (0–99)


def mpesa_total(price_kes: int, rate: Rate) -> tuple[int, int, int]:
    """(fee, rounding, total) for an M-Pesa charge of `price_kes` KES cents."""
    fee = fee_for(price_kes, rate)
    total = whole_shillings(price_kes + fee)
    return fee, total - price_kes - fee, total


def topup_quote(credits: int, rate: Rate) -> TopUp:
    kes = to_kes(credits, USD, rate)
    fee, rounding, total = mpesa_total(kes, rate)
    return TopUp(credits, kes, fee, total, rate, rounding)


def to_credits(amount: int, currency: str, fx_rate: Decimal | float | None) -> int:
    """Convert an amount recorded in another currency (legacy KES orders/top-ups) to credits at its stored rate."""
    if currency.upper() == CREDITS:
        return amount
    return to_usd(amount, currency, Decimal(str(fx_rate or settings.USD_KES_RATE)))
