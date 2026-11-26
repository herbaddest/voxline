"""Number services: what a number is bought *for* (WhatsApp, Telegram, … or general use) and its price matrix.

Customers no longer pick a specific line. They choose a service, a country and a mode:

* activation — the number is held for one code (ACTIVATION_WINDOW_MINUTES). If no code arrives in that
  window the order is refunded automatically.
* rental     — the same number for a fixed term (7 or 30 days), receiving that service's codes for the
  whole term. A "general use" rental receives messages from any sender.

A line is picked from available inventory in that country when the order is placed and revealed to the
customer once the order is paid.

Prices live in `number_service_prices`: one row per service with `country_id = NULL` is the default for
every country, and optional per-country rows override it. Each price field falls back to the default
independently, and an empty (NULL) price means that mode is not offered.
"""
import enum

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base
from models.base import TimestampMixin, str_enum


class NumberMode(str, enum.Enum):
    activation = "activation"
    rental = "rental"


class DeliveryMethod(str, enum.Enum):
    sms = "sms"
    voice = "voice"


RENTAL_TERMS = (7, 30)  # days; each has its own price column


class NumberService(TimestampMixin, Base):
    __tablename__ = "number_services"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    is_general: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # receives from any sender
    description: Mapped[str | None] = mapped_column(String(255))
    # Comma-separated words used to recognise this service's messages (sender or text), e.g. "whatsapp".
    match_keywords: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    is_seeded: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    prices = relationship("NumberServicePrice", back_populates="service", cascade="all, delete-orphan",
                          order_by="NumberServicePrice.id")

    @property
    def keywords(self) -> list[str]:
        return [k.strip().lower() for k in (self.match_keywords or "").split(",") if k.strip()]


class NumberServicePrice(TimestampMixin, Base):
    __tablename__ = "number_service_prices"
    __table_args__ = (
        # one default row per service, and one row per (service, country)
        Index("uq_nsp_service_default", "service_id", unique=True, postgresql_where=text("country_id IS NULL")),
        Index("uq_nsp_service_country", "service_id", "country_id", unique=True,
              postgresql_where=text("country_id IS NOT NULL")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    service_id: Mapped[int] = mapped_column(ForeignKey("number_services.id", ondelete="CASCADE"), nullable=False, index=True)
    country_id: Mapped[int | None] = mapped_column(ForeignKey("countries.id", ondelete="CASCADE"), index=True)
    currency: Mapped[str] = mapped_column(String(3), default="USD", nullable=False)
    # Minor units. NULL = not offered here (or, on a country row, "use the default").
    activation_price: Mapped[int | None] = mapped_column(Integer)
    rental_7d_price: Mapped[int | None] = mapped_column(Integer)
    rental_30d_price: Mapped[int | None] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)  # country rows only: False = not sold here

    service = relationship("NumberService", back_populates="prices")
    country = relationship("Country")


def mode_column(mode: NumberMode, rental_days: int | None) -> str:
    if mode == NumberMode.activation:
        return "activation_price"
    return f"rental_{rental_days}d_price"


__all__ = ["DeliveryMethod", "NumberMode", "NumberService", "NumberServicePrice", "RENTAL_TERMS", "mode_column", "str_enum"]
