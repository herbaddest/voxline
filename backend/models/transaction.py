import enum
from datetime import datetime

from sqlalchemy import JSON, BigInteger, DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base
from models.base import TimestampMixin, str_enum


class TransactionStatus(str, enum.Enum):
    pending = "pending"
    success = "success"
    failed = "failed"
    abandoned = "abandoned"


class TransactionPurpose(str, enum.Enum):
    wallet_deposit = "wallet_deposit"


class Transaction(TimestampMixin, Base):
    """A payment attempt with an external gateway (Paystack)."""

    __tablename__ = "transactions"
    __table_args__ = (Index("ix_transactions_user_created", "user_id", "created_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    gateway: Mapped[str] = mapped_column(String(32), default="paystack", nullable=False)
    purpose: Mapped[TransactionPurpose] = mapped_column(
        str_enum(TransactionPurpose, "transaction_purpose"), default=TransactionPurpose.wallet_deposit, nullable=False
    )
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)  # minor units
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    status: Mapped[TransactionStatus] = mapped_column(
        str_enum(TransactionStatus, "transaction_status"), default=TransactionStatus.pending, nullable=False, index=True
    )
    authorization_url: Mapped[str | None] = mapped_column(String(500))
    access_code: Mapped[str | None] = mapped_column(String(120))
    gateway_transaction_id: Mapped[str | None] = mapped_column(String(64))
    gateway_response: Mapped[str | None] = mapped_column(String(255))
    channel: Mapped[str | None] = mapped_column(String(32))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Set exactly once when the wallet has been credited — the idempotency marker.
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    raw_payload: Mapped[dict | None] = mapped_column(JSON)

    user = relationship("User")
