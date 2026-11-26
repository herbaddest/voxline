from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from database import get_db
from models.number import Country, NumberStatus, NumberType, PhoneNumber
from schemas.common import Page
from schemas.numbers import CountryOut, PublicNumberOut
from routes.serializers import number_out
from services import pricing
from services.numbers import inventory as inventory_service
from services.orders import service as order_service

router = APIRouter(prefix="/api", tags=["Numbers"])

def _sorts(rate: pricing.Rate) -> dict:
    key = pricing.kes_sort_key(PhoneNumber, rate)   # compare mixed USD/KES prices by KES value
    return {"price_asc": key.asc(), "price_desc": key.desc(), "newest": PhoneNumber.created_at.desc(),
            "number": PhoneNumber.number.asc()}


@router.get("/countries", response_model=list[CountryOut])
def list_countries(with_stock: bool = Query(False, description="Only countries with available numbers"), db: Session = Depends(get_db)):
    rows = inventory_service.countries_with_counts(db, only_active=True, only_with_stock=with_stock)
    return [CountryOut(id=c.id, name=c.name, iso_code=c.iso_code, dial_code=c.dial_code, is_active=c.is_active, available_count=n)
            for c, n in rows]


@router.get("/numbers", response_model=Page[PublicNumberOut])
def list_numbers(
    country: str | None = Query(None, min_length=2, max_length=2, description="ISO country code, e.g. KE"),
    q: str | None = Query(None, max_length=60, description="Search country name or digits"),
    number_type: NumberType | None = None,
    available_only: bool = False,
    sort: str = Query("price_asc", pattern="^(price_asc|price_desc|newest|number)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(24, ge=1, le=100),
    db: Session = Depends(get_db),
):
    order_service.expire_stale_reservations(db)
    db.commit()
    stmt = inventory_service.public_numbers_query(country, q, number_type.value if number_type else None, include_reserved=not available_only)
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    rate = pricing.current_rate(db)
    items = db.scalars(stmt.order_by(_sorts(rate)[sort], PhoneNumber.id).offset((page - 1) * page_size).limit(page_size)).unique().all()
    return Page(items=[number_out(n, PublicNumberOut, rate) for n in items], total=total, page=page, page_size=page_size)


@router.get("/numbers/featured", response_model=list[PublicNumberOut])
def featured_numbers(limit: int = Query(6, ge=1, le=12), db: Session = Depends(get_db)):
    """A small spread of available numbers across countries (for the homepage)."""
    rate = pricing.current_rate(db)
    sub = (
        select(PhoneNumber.id, func.row_number().over(partition_by=PhoneNumber.country_id,
                                                      order_by=pricing.kes_sort_key(PhoneNumber, rate)).label("rn"))
        .join(Country).where(PhoneNumber.status == NumberStatus.available, Country.is_active.is_(True)).subquery()
    )
    ids = db.scalars(select(sub.c.id).order_by(sub.c.rn, sub.c.id).limit(limit)).all()
    if not ids:
        return []
    items = db.scalars(select(PhoneNumber).options(joinedload(PhoneNumber.country)).where(PhoneNumber.id.in_(ids))).all()
    order = {i: n for n, i in enumerate(ids)}
    return [number_out(n, PublicNumberOut, rate) for n in sorted(items, key=lambda x: order[x.id])]


@router.get("/numbers/{number_id}", response_model=PublicNumberOut)
def get_number(number_id: int, db: Session = Depends(get_db)):
    n = db.scalar(select(PhoneNumber).options(joinedload(PhoneNumber.country)).join(Country)
                  .where(PhoneNumber.id == number_id, PhoneNumber.status.in_(inventory_service.PUBLIC_STATUSES),
                         Country.is_active.is_(True)))
    if n is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Number not found or no longer listed")
    return number_out(n, PublicNumberOut, pricing.current_rate(db))
