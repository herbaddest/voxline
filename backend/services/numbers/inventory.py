"""Number inventory: catalogue queries and (future) provider synchronisation."""
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from models.number import Country, NumberStatus, PhoneNumber
from services.numbers.providers.base import ProviderNotConfigured
from services.numbers.providers.registry import get_provider

PUBLIC_STATUSES = (NumberStatus.available, NumberStatus.reserved)


def public_numbers_query(country_iso: str | None = None, q: str | None = None, number_type: str | None = None,
                         include_reserved: bool = True):
    statuses = PUBLIC_STATUSES if include_reserved else (NumberStatus.available,)
    stmt = (
        select(PhoneNumber)
        .join(Country)
        .options(joinedload(PhoneNumber.country))
        .where(PhoneNumber.status.in_(statuses), Country.is_active.is_(True))
    )
    if country_iso:
        stmt = stmt.where(Country.iso_code == country_iso.upper())
    if number_type:
        stmt = stmt.where(PhoneNumber.number_type == number_type)
    if q:
        term = f"%{q.strip()}%"
        digits = "".join(c for c in q if c.isdigit())
        conds = [Country.name.ilike(term), Country.iso_code.ilike(q.strip())]
        if digits:
            conds.append(PhoneNumber.number.like(f"%{digits}%"))
        stmt = stmt.where(or_(*conds))
    return stmt


def countries_with_counts(db: Session, only_active: bool = True, only_with_stock: bool = False):
    count_sq = (
        select(PhoneNumber.country_id, func.count(PhoneNumber.id).label("n"))
        .where(PhoneNumber.status == NumberStatus.available)
        .group_by(PhoneNumber.country_id)
        .subquery()
    )
    stmt = select(Country, func.coalesce(count_sq.c.n, 0)).outerjoin(count_sq, count_sq.c.country_id == Country.id)
    if only_active:
        stmt = stmt.where(Country.is_active.is_(True))
    if only_with_stock:
        stmt = stmt.where(count_sq.c.n > 0)
    return db.execute(stmt.order_by(Country.name)).all()


def sync_from_provider(db: Session, country: Country, default_price: int, currency: str) -> int:
    """Import numbers offered by the connected provider as *inactive* records for admin review."""
    provider = get_provider()
    if not provider.is_configured():
        raise ProviderNotConfigured("No telecom provider connected")
    added = 0
    for pn in provider.search_available(country.iso_code):
        if db.scalar(select(PhoneNumber.id).where(PhoneNumber.number == pn.e164)):
            continue
        db.add(PhoneNumber(
            number=pn.e164, country_id=country.id, number_type=pn.number_type, sms_capable=pn.sms_capable,
            voice_capable=pn.voice_capable, price=default_price, currency=currency, status=NumberStatus.inactive,
            provider=provider.name, provider_number_id=pn.provider_number_id, provider_metadata=pn.metadata,
        ))
        added += 1
    db.flush()
    return added
