from sqlalchemy import BigInteger, Boolean, CheckConstraint, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from database import Base
from models.base import TimestampMixin

# Credits are sold from $5 upwards in $5 steps ($5, $10, $15, …). Amounts are USD cents.
PACK_MIN = 500
PACK_STEP = 500


def valid_pack_credits(credits: int) -> bool:
    return credits >= PACK_MIN and credits % PACK_STEP == 0


class CreditPack(TimestampMixin, Base):
    """A top-up option. Customers buy credits in packs; 1 credit = 1 US dollar.

    M-Pesa (through Palpluss) charges the KES equivalent at the rate that is current when the top-up starts,
    plus any checkout fee, rounded up to whole shillings; the transaction stores that rate. Packs are managed in Admin → Pricing.
    """

    __tablename__ = "credit_packs"
    __table_args__ = (CheckConstraint("credits > 0", name="ck_credit_packs_credits_positive"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    credits: Mapped[int] = mapped_column(BigInteger, nullable=False)          # USD cents, e.g. 1000 = $10 of credits
    label: Mapped[str | None] = mapped_column(String(60))                     # optional, e.g. "Most popular"
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
