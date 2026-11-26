from sqlalchemy import or_, select
from sqlalchemy.orm import joinedload

from models.base import ProductStatus
from models.number import Country
from models.rdp import RDPPlan


def public_query(country: str | None = None, os_family: str | None = None, min_ram: int | None = None,
                 q: str | None = None, in_stock_only: bool = False):
    stmt = (select(RDPPlan).join(Country).options(joinedload(RDPPlan.country))
            .where(RDPPlan.status == ProductStatus.active, Country.is_active.is_(True)))
    if country:
        stmt = stmt.where(Country.iso_code == country.upper())
    if os_family:
        stmt = stmt.where(RDPPlan.os_family == os_family)
    if min_ram:
        stmt = stmt.where(RDPPlan.ram_gb >= min_ram)
    if q:
        term = f"%{q.strip()}%"
        stmt = stmt.where(or_(RDPPlan.name.ilike(term), Country.name.ilike(term), RDPPlan.location.ilike(term), RDPPlan.os_name.ilike(term)))
    if in_stock_only:
        stmt = stmt.where(or_(RDPPlan.stock.is_(None), RDPPlan.stock > 0))
    return stmt
