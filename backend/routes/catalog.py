"""Public catalogue for proxies and RDP plans. Never exposes stock counts, notes or provider IDs."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from database import get_db
from models.base import ProductStatus
from models.number import Country
from models.proxy import ProxyIPType, ProxyIPVersion, ProxyProduct, ProxyProtocol
from models.rdp import OSFamily, RDPPlan
from routes.serializers import product_out
from schemas.common import Page
from schemas.numbers import CountryOut
from schemas.products import ProxyProductOut, RDPPlanOut
from services import pricing
from services.catalog_common import countries_with_product_counts
from services.proxies import catalog as proxy_catalog
from services.rdps import catalog as rdp_catalog

proxies = APIRouter(prefix="/api/proxies", tags=["Proxies"])
rdps = APIRouter(prefix="/api/rdps", tags=["RDPs"])


def _countries(db: Session, model) -> list[CountryOut]:
    return [CountryOut(id=c.id, name=c.name, iso_code=c.iso_code, dial_code=c.dial_code, is_active=c.is_active, available_count=n)
            for c, n in countries_with_product_counts(db, model)]


def _page(db: Session, stmt, order_by, page: int, page_size: int, rate: pricing.Rate):
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    items = db.scalars(stmt.order_by(*order_by).offset((page - 1) * page_size).limit(page_size)).unique().all()
    return Page(items=[product_out(p, rate=rate) for p in items], total=total, page=page, page_size=page_size)


def _sorts(model, rate: pricing.Rate, extra: dict) -> dict:
    """Price sorts compare KES values so USD- and KES-priced items interleave correctly."""
    key = pricing.kes_sort_key(model, rate)
    return {"price_asc": (key.asc(),), "price_desc": (key.desc(),), "newest": (model.created_at.desc(),),
            **{k: (*cols, key.asc()) for k, cols in extra.items()}}


def _get_public(db: Session, model, item_id: int, noun: str):
    p = db.scalar(select(model).options(joinedload(model.country)).join(Country)
                  .where(model.id == item_id, model.status == ProductStatus.active, Country.is_active.is_(True)))
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{noun} not found or no longer listed")
    return product_out(p, rate=pricing.current_rate(db))


# ------------------------------------------------------------------ proxies


@proxies.get("/countries", response_model=list[CountryOut], summary="Countries with listed proxy products")
def proxy_countries(db: Session = Depends(get_db)):
    return _countries(db, ProxyProduct)


@proxies.get("", response_model=Page[ProxyProductOut], summary="Browse proxy products")
def list_proxies(
    country: str | None = Query(None, min_length=2, max_length=2, description="ISO country code"),
    protocol: ProxyProtocol | None = None,
    ip_type: ProxyIPType | None = None,
    ip_version: ProxyIPVersion | None = None,
    q: str | None = Query(None, max_length=60),
    in_stock: bool = False,
    sort: str = Query("price_asc", pattern="^(price_asc|price_desc|duration|newest)$"),
    page: int = Query(1, ge=1), page_size: int = Query(24, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = proxy_catalog.public_query(country, protocol.value if protocol else None, ip_type.value if ip_type else None, q, in_stock,
                                     ip_version.value if ip_version else None)
    rate = pricing.current_rate(db)
    sorts = _sorts(ProxyProduct, rate, {"duration": (ProxyProduct.duration_days.asc(),)})
    return _page(db, stmt, (*sorts[sort], ProxyProduct.id), page, page_size, rate)


@proxies.get("/{product_id}", response_model=ProxyProductOut)
def get_proxy(product_id: int, db: Session = Depends(get_db)):
    return _get_public(db, ProxyProduct, product_id, "Proxy product")


# ------------------------------------------------------------------ RDPs


@rdps.get("/countries", response_model=list[CountryOut], summary="Countries with listed RDP plans")
def rdp_countries(db: Session = Depends(get_db)):
    return _countries(db, RDPPlan)


@rdps.get("", response_model=Page[RDPPlanOut], summary="Browse RDP / remote desktop plans")
def list_rdps(
    country: str | None = Query(None, min_length=2, max_length=2),
    os_family: OSFamily | None = None,
    min_ram: int | None = Query(None, ge=1, le=2048),
    q: str | None = Query(None, max_length=60),
    in_stock: bool = False,
    sort: str = Query("price_asc", pattern="^(price_asc|price_desc|ram|newest)$"),
    page: int = Query(1, ge=1), page_size: int = Query(24, ge=1, le=100),
    db: Session = Depends(get_db),
):
    stmt = rdp_catalog.public_query(country, os_family.value if os_family else None, min_ram, q, in_stock)
    rate = pricing.current_rate(db)
    sorts = _sorts(RDPPlan, rate, {"ram": (RDPPlan.ram_gb.desc(),)})
    return _page(db, stmt, (*sorts[sort], RDPPlan.id), page, page_size, rate)


@rdps.get("/{plan_id}", response_model=RDPPlanOut)
def get_rdp(plan_id: int, db: Session = Depends(get_db)):
    return _get_public(db, RDPPlan, plan_id, "RDP plan")
