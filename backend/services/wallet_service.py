"""Wallet ledger operations.

Every balance change happens inside a DB transaction with the wallet row locked
(SELECT ... FOR UPDATE) and is recorded as an immutable WalletTransaction with a
unique reference. Re-using a reference is a no-op, which makes credits idempotent.
"""
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from core.config import settings
from models.wallet import Wallet, WalletEntryKind, WalletEntryType, WalletTransaction


def get_or_create_wallet(db: Session, user_id: int) -> Wallet:
    wallet = db.scalar(select(Wallet).where(Wallet.user_id == user_id))
    if wallet is None:
        wallet = Wallet(user_id=user_id, balance=0, currency=settings.CURRENCY)
        db.add(wallet)
        db.flush()
    return wallet


def lock_wallet(db: Session, user_id: int) -> Wallet:
    wallet = db.scalar(select(Wallet).where(Wallet.user_id == user_id).with_for_update())
    if wallet is None:
        get_or_create_wallet(db, user_id)
        wallet = db.scalar(select(Wallet).where(Wallet.user_id == user_id).with_for_update())
    return wallet


class InsufficientFunds(Exception):
    pass


def _existing(db: Session, reference: str) -> WalletTransaction | None:
    return db.scalar(select(WalletTransaction).where(WalletTransaction.reference == reference))


def credit(db: Session, wallet: Wallet, amount: int, kind: WalletEntryKind, reference: str, description: str,
           transaction_id: int | None = None, order_id: int | None = None, actor_id: int | None = None) -> WalletTransaction:
    """Caller must hold a lock on `wallet` (use lock_wallet)."""
    if amount <= 0:
        raise ValueError("amount must be positive")
    existing = _existing(db, reference)
    if existing:
        return existing
    wallet.balance += amount
    entry = WalletTransaction(
        wallet_id=wallet.id, entry_type=WalletEntryType.credit, kind=kind, amount=amount,
        balance_after=wallet.balance, currency=wallet.currency, reference=reference, description=description,
        transaction_id=transaction_id, order_id=order_id, created_by_id=actor_id,
    )
    db.add(entry)
    db.flush()
    return entry


def debit(db: Session, wallet: Wallet, amount: int, kind: WalletEntryKind, reference: str, description: str,
          order_id: int | None = None, actor_id: int | None = None) -> WalletTransaction:
    """Caller must hold a lock on `wallet` (use lock_wallet)."""
    if amount <= 0:
        raise ValueError("amount must be positive")
    existing = _existing(db, reference)
    if existing:
        return existing
    if wallet.balance < amount:
        raise InsufficientFunds()
    wallet.balance -= amount
    entry = WalletTransaction(
        wallet_id=wallet.id, entry_type=WalletEntryType.debit, kind=kind, amount=amount,
        balance_after=wallet.balance, currency=wallet.currency, reference=reference, description=description,
        order_id=order_id, created_by_id=actor_id,
    )
    db.add(entry)
    db.flush()
    return entry


def ensure_currency(wallet: Wallet, currency: str) -> None:
    if wallet.currency != currency:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Currency mismatch: wallet is {wallet.currency}, item is {currency}")
