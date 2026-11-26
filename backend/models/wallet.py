import enum

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base
from models.base import TimestampMixin, str_enum


class Wallet(TimestampMixin, Base):
    __tablename__ = "wallets"
    __table_args__ = (CheckConstraint("balance >= 0", name="ck_wallets_balance_non_negative"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    balance: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)  # minor units
    currency: Mapped[str] = mapped_column(String(3), nullable=False)

    user = relationship("User", back_populates="wallet")
    entries = relationship("WalletTransaction", back_populates="wallet", order_by="WalletTransaction.id.desc()")


class WalletEntryType(str, enum.Enum):
    credit = "credit"
    debit = "debit"


class WalletEntryKind(str, enum.Enum):
    deposit = "deposit"
    order_payment = "order_payment"
    refund = "refund"
    adjustment = "adjustment"


class WalletTransaction(TimestampMixin, Base):
    """Immutable ledger entry. `reference` is unique, which makes credits/debits idempotent."""

    __tablename__ = "wallet_transactions"
    __table_args__ = (CheckConstraint("amount > 0", name="ck_wallet_tx_amount_positive"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    wallet_id: Mapped[int] = mapped_column(ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False, index=True)
    entry_type: Mapped[WalletEntryType] = mapped_column(str_enum(WalletEntryType, "wallet_entry_type"), nullable=False)
    kind: Mapped[WalletEntryKind] = mapped_column(str_enum(WalletEntryKind, "wallet_entry_kind"), nullable=False)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    balance_after: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    transaction_id: Mapped[int | None] = mapped_column(ForeignKey("transactions.id", ondelete="SET NULL"), index=True)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id", ondelete="SET NULL"), index=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    wallet = relationship("Wallet", back_populates="entries")
