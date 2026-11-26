"""Numbers by service: public catalogue + admin service / price-matrix management."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from core.config import settings
from core.deps import require_admin
from database import get_db
from models.number import Country
from models.number_service import RENTAL_TERMS, NumberService, NumberServicePrice
from models.order import Order
from schemas.common import Message
from schemas.number_services import (AdminNumberServiceOut, CountryOfferOut, CountryPriceIn, Money, NumberServiceCreate,
                                     NumberServiceDetailOut, NumberServiceOut, NumberServiceUpdate, PriceFields, PriceRowOut)
from schemas.numbers import CountryBrief
from services import pricing
from services.numbers import offers
from services.numbers.providers.registry import get_provider
from services.orders import service as order_service

public = APIRouter(prefix="/api/number-services", tags=["Numbers"])
admin = APIRouter(prefix="/api/admin/number-services", tags=["Admin · Number services"], dependencies=[Depends(require_admin)])


def _money(amount: int | None, currency: str, rate: pricing.Rate) -> Money | None:
    if amount is None:
        return None
    u, k = pricing.dual(amount, currency, rate)
    return Money(price=amount, currency=currency, price_usd=u, price_kes=k)


def _summary(db: Session, svc: NumberService, rate: pricing.Rate, offers_list=None) -> dict:
    offers_list = offers_list if offers_list is not None else offers.country_offers(db, svc)
    low = offers.lowest_price(db, svc)
    return dict(slug=svc.slug, name=svc.name, is_general=svc.is_general, description=svc.description,
                from_price=_money(low[0], low[1], rate) if low else None,
                countries_in_stock=sum(1 for _, _, sms, voice in offers_list if sms or voice))


# ------------------------------------------------------------------ public
@public.get("", response_model=list[NumberServiceOut], summary="Services numbers can be bought for, with a starting price")
def list_services(db: Session = Depends(get_db)):
    order_service.expire_stale_reservations(db)
    db.commit()
    rate = pricing.current_rate(db)
    return [NumberServiceOut(**_summary(db, s, rate)) for s in offers.active_services(db)]


@public.get("/{slug}", response_model=NumberServiceDetailOut,
            summary="Countries, prices per mode (activation / rental) and free lines for one service")
def service_detail(slug: str, db: Session = Depends(get_db)):
    svc = offers.get_service(db, slug)
    rate = pricing.current_rate(db)
    rows = offers.country_offers(db, svc)
    countries = [CountryOfferOut(country=CountryBrief.model_validate(c), activation=_money(r.activation_price, r.currency, rate),
                                 rental_7d=_money(r.rental_7d_price, r.currency, rate),
                                 rental_30d=_money(r.rental_30d_price, r.currency, rate), sms_stock=sms, voice_stock=voice)
                 for c, r, sms, voice in rows]
    return NumberServiceDetailOut(**_summary(db, svc, rate, rows), activation_minutes=settings.ACTIVATION_WINDOW_MINUTES,
                                  rental_terms=list(RENTAL_TERMS), telecom_connected=get_provider().is_configured(),
                                  countries=countries)


# ------------------------------------------------------------------ admin
def _row_out(row: NumberServicePrice) -> PriceRowOut:
    return PriceRowOut(id=row.id, country=CountryBrief.model_validate(row.country) if row.country else None,
                       currency=row.currency, activation_price=row.activation_price, rental_7d_price=row.rental_7d_price,
                       rental_30d_price=row.rental_30d_price, is_active=row.is_active)


def _admin_out(db: Session, svc: NumberService) -> AdminNumberServiceOut:
    default, by_country = offers.split_rows(svc)
    overrides = sorted(by_country.values(), key=lambda r: r.country.name if r.country else "")
    n = db.scalar(select(func.count(Order.id)).where(Order.number_service_id == svc.id)) or 0
    return AdminNumberServiceOut(
        id=svc.id, slug=svc.slug, name=svc.name, is_general=svc.is_general, description=svc.description,
        match_keywords=svc.match_keywords, is_active=svc.is_active, sort_order=svc.sort_order, is_seeded=svc.is_seeded,
        orders_count=n, min_price_usd=f"{offers.floor_usd(svc):.2f}", default=_row_out(default) if default else None,
        overrides=[_row_out(r) for r in overrides], created_at=svc.created_at,
    )


def _load(db: Session, service_id: int) -> NumberService:
    svc = db.scalar(select(NumberService).options(selectinload(NumberService.prices).selectinload(NumberServicePrice.country))
                    .where(NumberService.id == service_id).execution_options(populate_existing=True))
    if svc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Service not found")
    return svc


def _values(data: PriceFields) -> dict:
    return {f: getattr(data, f) for f in offers.PRICE_FIELDS}


@admin.get("", response_model=list[AdminNumberServiceOut])
def admin_list(db: Session = Depends(get_db)):
    ids = db.scalars(select(NumberService.id).order_by(NumberService.is_general.desc(), NumberService.sort_order, NumberService.name)).all()
    return [_admin_out(db, _load(db, i)) for i in ids]


@admin.post("", response_model=AdminNumberServiceOut, status_code=status.HTTP_201_CREATED)
def admin_create(data: NumberServiceCreate, db: Session = Depends(get_db)):
    if db.scalar(select(NumberService.id).where(NumberService.slug == data.slug)):
        raise HTTPException(status.HTTP_409_CONFLICT, "A service with this slug already exists")
    svc = NumberService(**data.model_dump(exclude={"default_prices"}))
    db.add(svc)
    db.flush()
    if data.default_prices is not None:
        offers.check_floor(db, svc, _values(data.default_prices), data.default_prices.currency)
        db.add(NumberServicePrice(service_id=svc.id, country_id=None, currency=data.default_prices.currency, **_values(data.default_prices)))
    db.commit()
    return _admin_out(db, _load(db, svc.id))


@admin.patch("/{service_id}", response_model=AdminNumberServiceOut)
def admin_update(service_id: int, data: NumberServiceUpdate, db: Session = Depends(get_db)):
    svc = _load(db, service_id)
    changes = data.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(svc, k, v)
    if "is_general" in changes:  # a different floor now applies to the existing prices
        for row in svc.prices:
            offers.check_floor(db, svc, {f: getattr(row, f) for f in offers.PRICE_FIELDS}, row.currency)
    db.commit()
    return _admin_out(db, _load(db, service_id))


@admin.delete("/{service_id}", response_model=Message)
def admin_delete(service_id: int, db: Session = Depends(get_db)):
    svc = _load(db, service_id)
    if db.scalar(select(func.count(Order.id)).where(Order.number_service_id == svc.id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "This service has orders. Deactivate it instead.")
    db.delete(svc)
    db.commit()
    return Message(detail="Service deleted")


@admin.put("/{service_id}/prices/default", response_model=AdminNumberServiceOut, summary="Set the default prices (all countries)")
def set_default_prices(service_id: int, data: PriceFields, db: Session = Depends(get_db)):
    svc = _load(db, service_id)
    offers.check_floor(db, svc, _values(data), data.currency)
    default, _ = offers.split_rows(svc)
    if default is None:
        db.add(NumberServicePrice(service_id=svc.id, country_id=None, currency=data.currency, **_values(data)))
    else:
        default.currency = data.currency
        for k, v in _values(data).items():
            setattr(default, k, v)
    db.commit()
    return _admin_out(db, _load(db, service_id))


@admin.put("/{service_id}/prices/{country_id}", response_model=AdminNumberServiceOut,
           summary="Override prices for one country (empty fields fall back to the default)")
def set_country_prices(service_id: int, country_id: int, data: CountryPriceIn, db: Session = Depends(get_db)):
    svc = _load(db, service_id)
    if db.get(Country, country_id) is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Unknown country")
    offers.check_floor(db, svc, _values(data), data.currency)
    _, by_country = offers.split_rows(svc)
    row = by_country.get(country_id)
    if row is None:
        row = NumberServicePrice(service_id=svc.id, country_id=country_id)
        db.add(row)
    row.currency, row.is_active = data.currency, data.is_active
    for k, v in _values(data).items():
        setattr(row, k, v)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Prices for this country were changed at the same time. Reload and retry.")
    return _admin_out(db, _load(db, service_id))


@admin.delete("/{service_id}/prices/{country_id}", response_model=AdminNumberServiceOut,
              summary="Remove a country override (the default prices apply again)")
def delete_country_prices(service_id: int, country_id: int, db: Session = Depends(get_db)):
    svc = _load(db, service_id)
    _, by_country = offers.split_rows(svc)
    row = by_country.get(country_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No override for this country")
    db.delete(row)
    db.commit()
    return _admin_out(db, _load(db, service_id))
