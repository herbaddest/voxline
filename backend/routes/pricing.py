"""Exchange rate and checkout fee: public read, admin write (append-only history)."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from core.deps import require_admin
from database import get_db
from models.pricing import PricingRate
from models.user import User
from schemas.common import Page
from schemas.pricing import PricingOut, PricingRateOut, PricingUpdate
from services import pricing

public = APIRouter(prefix="/api/pricing", tags=["Pricing"])
admin = APIRouter(prefix="/api/admin/pricing", tags=["Admin"], dependencies=[Depends(require_admin)])


def _current(db: Session) -> PricingOut:
    r = pricing.current_rate(db)
    return PricingOut(quote=pricing.SETTLEMENT, usd_kes_rate=float(r.usd_kes), fee_percent=float(r.fee_percent),
                      fee_fixed=r.fee_fixed, updated_at=r.updated_at, source="admin" if r.id else "config")


@public.get("", response_model=PricingOut, summary="Current USD/KES rate and checkout fee")
def current(db: Session = Depends(get_db)):
    return _current(db)


@admin.get("/history", response_model=Page[PricingRateOut], summary="Every rate/fee change, newest first")
def history(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100), db: Session = Depends(get_db)):
    total = db.scalar(select(func.count(PricingRate.id)))
    rows = db.scalars(select(PricingRate).options(joinedload(PricingRate.created_by))
                      .order_by(PricingRate.created_at.desc(), PricingRate.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    items = []
    for row in rows:
        out = PricingRateOut.model_validate(row)
        out.created_by_email = row.created_by.email if row.created_by else None
        items.append(out)
    return Page(items=items, total=total, page=page, page_size=page_size)


@admin.post("", response_model=PricingOut, summary="Set a new USD/KES rate and fee (applies to new orders only)")
def update(data: PricingUpdate, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    pricing.set_rate(db, data.usd_kes_rate, data.fee_percent, data.fee_fixed, data.note, user.id)
    db.commit()
    return _current(db)
