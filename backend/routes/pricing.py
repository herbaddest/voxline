"""Exchange rate and checkout fee (public read, admin write, append-only history) and credit packs."""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from core.deps import require_admin
from database import get_db
from models.credit_pack import CreditPack
from models.pricing import PricingRate
from models.transaction import Transaction
from schemas.common import Message
from schemas.wallet import AdminCreditPackOut, CreditPackIn, CreditPackUpdate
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


@admin.post("", response_model=PricingOut, summary="Set a new USD/KES rate and top-up fee (applies to new orders and top-ups only)")
def update(data: PricingUpdate, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    pricing.set_rate(db, data.usd_kes_rate, data.fee_percent, data.fee_fixed, data.note, user.id)
    db.commit()
    return _current(db)


# ------------------------------------------------------------------ credit packs
packs_admin = APIRouter(prefix="/api/admin/credit-packs", tags=["Admin"], dependencies=[Depends(require_admin)])


def _pack(db: Session, pack_id: int) -> CreditPack:
    pack = db.get(CreditPack, pack_id)
    if pack is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Credit pack not found")
    return pack


@packs_admin.get("", response_model=list[AdminCreditPackOut], summary="All credit packs, including hidden ones")
def list_packs(db: Session = Depends(get_db)):
    return db.scalars(select(CreditPack).order_by(CreditPack.sort_order, CreditPack.credits)).all()


@packs_admin.post("", response_model=AdminCreditPackOut, status_code=status.HTTP_201_CREATED)
def create_pack(data: CreditPackIn, db: Session = Depends(get_db)):
    pack = CreditPack(**data.model_dump())
    db.add(pack)
    db.commit()
    return pack


@packs_admin.patch("/{pack_id}", response_model=AdminCreditPackOut)
def update_pack(pack_id: int, data: CreditPackUpdate, db: Session = Depends(get_db)):
    pack = _pack(db, pack_id)
    for k, v in data.model_dump(exclude_unset=True).items():
        if k in ("credits", "is_active", "sort_order") and v is None:
            continue
        setattr(pack, k, v)
    db.commit()
    return pack


@packs_admin.delete("/{pack_id}", response_model=Message, summary="Delete a pack (hidden instead if it was ever bought)")
def delete_pack(pack_id: int, db: Session = Depends(get_db)):
    pack = _pack(db, pack_id)
    if db.scalar(select(func.count(Transaction.id)).where(Transaction.credit_pack_id == pack.id)):
        pack.is_active = False
        db.commit()
        return Message(detail="This pack has been bought before, so it was hidden instead of deleted.")
    db.delete(pack)
    db.commit()
    return Message(detail="Pack deleted")
