from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from core.deps import get_current_user
from database import get_db
from models.transaction import Transaction
from models.user import User
from models.wallet import WalletTransaction
from schemas.common import Page
from models.credit_pack import CreditPack, valid_pack_credits
from schemas.wallet import CreditPackOut, TransactionOut, WalletEntryOut, WalletOut
from services import pricing
from services.wallet_service import get_or_create_wallet

router = APIRouter(prefix="/api/wallet", tags=["Wallet"])


@router.get("", response_model=WalletOut)
def get_wallet(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    wallet = get_or_create_wallet(db, user.id)
    db.commit()
    out = WalletOut.model_validate(wallet)
    out.balance_kes = pricing.to_kes(wallet.balance, wallet.currency, pricing.current_rate(db))
    return out


@router.get("/packs", response_model=list[CreditPackOut], summary="Credit packs on sale, with the KES charge at the current rate")
def packs(db: Session = Depends(get_db)):
    rate = pricing.current_rate(db)
    rows = db.scalars(select(CreditPack).where(CreditPack.is_active.is_(True))
                      .order_by(CreditPack.sort_order, CreditPack.credits)).all()
    out = []
    for p in rows:
        if not valid_pack_credits(p.credits):   # never offer less than $5 or odd amounts
            continue
        q = pricing.topup_quote(p.credits, rate)
        out.append(CreditPackOut(id=p.id, credits=p.credits, label=p.label, price_kes=q.price_kes, fee_amount=q.fee_amount,
                                 rounding=q.rounding, total=q.total, fx_rate=float(rate.usd_kes)))
    return out


@router.get("/ledger", response_model=Page[WalletEntryOut], summary="Wallet ledger: credits and debits")
def ledger(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
           user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    wallet = get_or_create_wallet(db, user.id)
    stmt = select(WalletTransaction).where(WalletTransaction.wallet_id == wallet.id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    items = db.scalars(stmt.order_by(WalletTransaction.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.get("/transactions", response_model=Page[TransactionOut], summary="Payment attempts (deposits) and their status")
def transactions(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                 user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    stmt = select(Transaction).where(Transaction.user_id == user.id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    items = db.scalars(stmt.order_by(Transaction.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return Page(items=items, total=total, page=page, page_size=page_size)
