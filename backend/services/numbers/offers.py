"""Number services catalogue: price resolution, stock per country and line selection.

See models/number_service.py for the selling model (activation vs rental, default + per-country prices).
"""
from dataclasses import dataclass
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from core.config import settings
from models.number import Country, NumberStatus, PhoneNumber
from models.number_service import DeliveryMethod, NumberMode, NumberService, NumberServicePrice, RENTAL_TERMS, mode_column
from models.order import Order, OrderStatus
from services import pricing

PRICE_FIELDS = ("activation_price", "rental_7d_price", "rental_30d_price")
# A line is never handed out twice for the same service, because the previous customer's account (e.g.
# WhatsApp) may still be registered to it. "Used" = the order was ever activated (even if it was later
# refunded) or it is paid and still being fulfilled.
IN_PROGRESS = (OrderStatus.payment_confirmed, OrderStatus.processing, OrderStatus.active)


def _used_lines(service_id: int):
    return select(Order.phone_number_id).where(
        Order.number_service_id == service_id, Order.phone_number_id.is_not(None),
        or_(Order.activated_at.is_not(None), Order.status.in_(IN_PROGRESS)))


@dataclass
class Resolved:
    activation_price: int | None
    rental_7d_price: int | None
    rental_30d_price: int | None
    currency: str
    source: str  # "default" | "country"

    def price_for(self, mode: NumberMode, rental_days: int | None) -> int | None:
        return getattr(self, mode_column(mode, rental_days))

    @property
    def offered(self) -> bool:
        return any(getattr(self, f) is not None for f in PRICE_FIELDS)


def split_rows(service: NumberService) -> tuple[NumberServicePrice | None, dict[int, NumberServicePrice]]:
    default, by_country = None, {}
    for row in service.prices:
        if row.country_id is None:
            default = row
        else:
            by_country[row.country_id] = row
    return default, by_country


def resolve(default: NumberServicePrice | None, row: NumberServicePrice | None) -> Resolved | None:
    """Per-field fallback from the country row to the default row. None = not sold in this country."""
    if row is not None and not row.is_active:
        return None
    if default is None and row is None:
        return None
    values = {}
    for f in PRICE_FIELDS:
        v = getattr(row, f) if row is not None else None
        values[f] = v if v is not None else (getattr(default, f) if default is not None else None)
    currency = (row.currency if row is not None else default.currency)
    return Resolved(**values, currency=currency, source="country" if row is not None else "default")


def usable_numbers_query(country_id: int, service_id: int, delivery: DeliveryMethod | None):
    """Available lines in a country that have never been used for this service."""
    used = _used_lines(service_id)
    stmt = select(PhoneNumber).where(PhoneNumber.country_id == country_id, PhoneNumber.status == NumberStatus.available,
                                     PhoneNumber.id.notin_(used))
    if delivery == DeliveryMethod.voice:
        stmt = stmt.where(PhoneNumber.voice_capable.is_(True))
    elif delivery == DeliveryMethod.sms:
        stmt = stmt.where(PhoneNumber.sms_capable.is_(True))
    return stmt


def stock_by_country(db: Session, service_id: int) -> dict[int, tuple[int, int]]:
    """country_id → (lines that can take SMS codes, lines that can take voice codes)."""
    used = _used_lines(service_id)
    rows = db.execute(
        select(PhoneNumber.country_id,
               func.count().filter(PhoneNumber.sms_capable.is_(True)),
               func.count().filter(PhoneNumber.voice_capable.is_(True)))
        .where(PhoneNumber.status == NumberStatus.available, PhoneNumber.id.notin_(used))
        .group_by(PhoneNumber.country_id)
    ).all()
    return {cid: (sms, voice) for cid, sms, voice in rows}


def get_service(db: Session, slug: str, public: bool = True) -> NumberService:
    stmt = select(NumberService).options(selectinload(NumberService.prices)).where(NumberService.slug == slug)
    if public:
        stmt = stmt.where(NumberService.is_active.is_(True))
    svc = db.scalar(stmt)
    if svc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Service not found")
    return svc


def active_services(db: Session) -> list[NumberService]:
    return list(db.scalars(select(NumberService).options(selectinload(NumberService.prices))
                           .where(NumberService.is_active.is_(True))
                           .order_by(NumberService.is_general.desc(), NumberService.sort_order, NumberService.name)))


def country_offers(db: Session, service: NumberService) -> list[tuple[Country, Resolved, int, int]]:
    """Every active country where the service is priced: (country, prices, sms stock, voice stock)."""
    default, by_country = split_rows(service)
    stock = stock_by_country(db, service.id)
    out = []
    for c in db.scalars(select(Country).where(Country.is_active.is_(True)).order_by(Country.name)):
        r = resolve(default, by_country.get(c.id))
        if r is None or not r.offered:
            continue
        sms, voice = stock.get(c.id, (0, 0))
        out.append((c, r, sms, voice))
    return out


def lowest_price(db: Session, service: NumberService) -> tuple[int, str] | None:
    """Cheapest price among countries that currently have stock (falls back to all priced countries)."""
    offers = country_offers(db, service)
    rate = pricing.current_rate(db)

    def cheapest(rows):
        best = None
        for _, r, *_ in rows:
            for f in PRICE_FIELDS:
                v = getattr(r, f)
                if v is not None:
                    k = pricing.to_kes(v, r.currency, rate)
                    if best is None or k < best[0]:
                        best = (k, v, r.currency)
        return best

    best = cheapest([o for o in offers if o[2] or o[3]]) or cheapest(offers)
    return (best[1], best[2]) if best else None


# ------------------------------------------------------------------ admin validation
def floor_usd(service: NumberService) -> Decimal:
    return Decimal(settings.MIN_GENERAL_NUMBER_USD if service.is_general else settings.MIN_SERVICE_NUMBER_USD)


def check_floor(db: Session, service: NumberService, values: dict, currency: str) -> None:
    """Reject prices under the configured floor (general use ≥ $10, other services ≥ $5 by default)."""
    floor = floor_usd(service)
    rate = pricing.current_rate(db)
    for f in PRICE_FIELDS:
        v = values.get(f)
        if v is None:
            continue
        usd_cents = pricing.to_usd(v, currency, rate)
        if Decimal(usd_cents) < floor * 100:
            kind = "General-use" if service.is_general else "Service"
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                f"{kind} number prices start at ${floor:.2f}. {f.replace('_', ' ').capitalize()} is below that.")


def mode_label(mode: NumberMode, rental_days: int | None) -> str:
    if mode == NumberMode.activation:
        return f"Activation ({settings.ACTIVATION_WINDOW_MINUTES} min)"
    return f"Rental {rental_days} days"


DELIVERY_LABEL = {DeliveryMethod.sms: "SMS", DeliveryMethod.voice: "Voice call"}


def validate_choice(mode: NumberMode, rental_days: int | None) -> int | None:
    if mode == NumberMode.rental:
        if rental_days not in RENTAL_TERMS:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                                f"Rental term must be one of: {', '.join(str(d) for d in RENTAL_TERMS)} days")
        return rental_days
    return None


def price_for_choice(db: Session, service: NumberService, country: Country, mode: NumberMode, rental_days: int | None) -> tuple[int, str]:
    default, by_country = split_rows(service)
    r = resolve(default, by_country.get(country.id))
    price = r.price_for(mode, rental_days) if r else None
    if price is None:
        what = "activations" if mode == NumberMode.activation else f"{rental_days}-day rentals"
        raise HTTPException(status.HTTP_409_CONFLICT, f"{service.name} {what} are not offered in {country.name}.")
    return price, r.currency


def get_country(db: Session, iso: str) -> Country:
    c = db.scalar(select(Country).where(Country.iso_code == iso.upper(), Country.is_active.is_(True)))
    if c is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Country not found")
    return c
