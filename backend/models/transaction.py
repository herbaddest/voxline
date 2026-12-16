import enum
from datetime import datetime

from decimal import Decimal

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, ForeignKey, Index, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base
from models.base import TimestampMixin, str_enum


class TransactionStatus(str, enum.Enum):
    pending = "pending"        # STK prompt sent / waiting for the customer or M-Pesa
    success = "success"        # verified with the provider; credits added exactly once
    failed = "failed"          # declined, insufficient funds, unreachable, wrong amount, …
    cancelled = "cancelled"    # the customer dismissed the M-Pesa prompt
    abandoned = "abandoned"    # expired / no final result from M-Pesa in time


class TransactionPurpose(str, enum.Enum):
    wallet_deposit = "wallet_deposit"
    order_payment = "order_payment"   # M-Pesa payment for one order: credits added, then the order is paid from them


class Transaction(TimestampMixin, Base):
    """A payment attempt with an external gateway: M-Pesa STK Push through Palpluss
    (rows from before the switch keep gateway="paystack" as history)."""

    __tablename__ = "transactions"
    __table_args__ = (
        Index("ix_transactions_user_created", "user_id", "created_at"),
        # One provider transaction can never be applied to two of our rows, and one M-Pesa receipt
        # can never credit twice.
        Index("uq_transactions_gateway_txid", "gateway", "gateway_transaction_id", unique=True),
        Index("uq_transactions_mpesa_receipt", "mpesa_receipt", unique=True),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    reference: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    gateway: Mapped[str] = mapped_column(String(32), default="palpluss", nullable=False)
    purpose: Mapped[TransactionPurpose] = mapped_column(
        str_enum(TransactionPurpose, "transaction_purpose"), default=TransactionPurpose.wallet_deposit, nullable=False
    )
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)  # minor units: what we asked the customer to pay
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id", ondelete="SET NULL"), index=True)
    fx_rate: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))   # KES per USD when the payment started
    amount_usd: Mapped[int | None] = mapped_column(BigInteger)        # credits bought (USD cents)
    fee_amount: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0", nullable=False)  # KES fee included in amount
    credit_pack_id: Mapped[int | None] = mapped_column(ForeignKey("credit_packs.id", ondelete="SET NULL"))
    status: Mapped[TransactionStatus] = mapped_column(
        str_enum(TransactionStatus, "transaction_status"), default=TransactionStatus.pending, nullable=False, index=True
    )
    # Legacy Paystack hosted-checkout fields (kept so old rows stay readable).
    authorization_url: Mapped[str | None] = mapped_column(String(500))
    access_code: Mapped[str | None] = mapped_column(String(120))
    gateway_transaction_id: Mapped[str | None] = mapped_column(String(64))   # Palpluss transactionId (UUID)
    gateway_response: Mapped[str | None] = mapped_column(String(255))        # provider result text shown to people
    channel: Mapped[str | None] = mapped_column(String(32))                  # "mpesa"
    # M-Pesa / Palpluss details
    phone: Mapped[str | None] = mapped_column(String(16))                    # 2547XXXXXXXX the prompt was sent to
    provider_status: Mapped[str | None] = mapped_column(String(16))          # PENDING, PROCESSING, SUCCESS, FAILED, …
    provider_request_id: Mapped[str | None] = mapped_column(String(64))      # Safaricom MerchantRequestID
    provider_checkout_id: Mapped[str | None] = mapped_column(String(64))     # Safaricom CheckoutRequestID
    result_code: Mapped[str | None] = mapped_column(String(16))              # M-Pesa result code ("0" = success)
    mpesa_receipt: Mapped[str | None] = mapped_column(String(32))            # proof of payment (unique)
    amount_paid: Mapped[int | None] = mapped_column(BigInteger)              # minor units confirmed by the provider
    livemode: Mapped[bool | None] = mapped_column(Boolean)                   # False = simulated (test key)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # last status query
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Set exactly once when the wallet has been credited — the idempotency marker.
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    raw_payload: Mapped[dict | None] = mapped_column(JSON)

    user = relationship("User")
    order = relationship("Order")

    @property
    def phone_masked(self) -> str | None:
        p = self.phone
        return f"{p[:4]}****{p[-3:]}" if p and len(p) >= 8 else p

    @property
    def order_reference(self) -> str | None:
        return self.order.reference if self.order_id and self.order else None
