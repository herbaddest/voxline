"""Shared catalogue helpers used by the proxy and RDP modules."""
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from models.base import ProductStatus
from models.number import Country


def countries_with_product_counts(db: Session, model) -> list[tuple[Country, int]]:
    """Active countries that have at least one listed product of `model`, with in-stock counts."""
    in_stock = or_(model.stock.is_(None), model.stock > 0)
    stmt = (
        select(Country, func.count(model.id).filter(in_stock))
        .join(model, and_(model.country_id == Country.id, model.status == ProductStatus.active))
        .where(Country.is_active.is_(True))
        .group_by(Country.id)
        .order_by(Country.name)
    )
    return db.execute(stmt).all()


def stock_label(stock: int | None) -> str:
    if stock is None:
        return "In stock"
    if stock <= 0:
        return "Out of stock"
    if stock <= 5:
        return f"{stock} left"
    return "In stock"
