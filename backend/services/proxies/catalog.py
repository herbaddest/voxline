from sqlalchemy import or_, select
from sqlalchemy.orm import joinedload

from models.base import ProductStatus
from models.number import Country
from models.proxy import ProxyProduct


def public_query(country: str | None = None, protocol: str | None = None, ip_type: str | None = None,
                 q: str | None = None, in_stock_only: bool = False, ip_version: str | None = None):
    stmt = (select(ProxyProduct).join(Country).options(joinedload(ProxyProduct.country))
            .where(ProxyProduct.status == ProductStatus.active, Country.is_active.is_(True)))
    if country:
        stmt = stmt.where(Country.iso_code == country.upper())
    if protocol:
        stmt = stmt.where(ProxyProduct.protocol == protocol)
    if ip_type:
        stmt = stmt.where(ProxyProduct.ip_type == ip_type)
    if ip_version:
        stmt = stmt.where(ProxyProduct.ip_version == ip_version)
    if q:
        term = f"%{q.strip()}%"
        stmt = stmt.where(or_(ProxyProduct.name.ilike(term), Country.name.ilike(term), ProxyProduct.city.ilike(term)))
    if in_stock_only:
        stmt = stmt.where(or_(ProxyProduct.stock.is_(None), ProxyProduct.stock > 0))
    return stmt
