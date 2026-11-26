from datetime import datetime
from decimal import Decimal

from sqlalchemy import BigInteger, DateTime, ForeignKey, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base


class PricingRate(Base):
    """One version of the platform's pricing parameters (append-only history).

    The newest row is the active one. Rows are never edited, so every order and payment can
    point at the exact rate and fee that applied when it was created.
    """

    __tablename__ = "pricing_rates"

    id: Mapped[int] = mapped_column(primary_key=True)
    # How many units of the settlement currency (KES) one US dollar buys.
    usd_kes_rate: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    # Checkout fee charged on top of the item price (both may be 0).
    fee_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("0"), nullable=False)
    fee_fixed: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)  # KES minor units
    note: Mapped[str | None] = mapped_column(String(255))
    source: Mapped[str] = mapped_column(String(20), default="admin", nullable=False)  # admin | config | seed
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False, index=True)

    created_by = relationship("User")
