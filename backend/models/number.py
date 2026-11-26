import enum
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base
from models.base import TimestampMixin, str_enum


class Country(TimestampMixin, Base):
    __tablename__ = "countries"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    iso_code: Mapped[str] = mapped_column(String(2), unique=True, nullable=False)  # ISO 3166-1 alpha-2
    dial_code: Mapped[str] = mapped_column(String(8), nullable=False)  # e.g. "+254"
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    numbers = relationship("PhoneNumber", back_populates="country")


class NumberType(str, enum.Enum):
    mobile = "mobile"
    local = "local"
    toll_free = "toll_free"


class NumberStatus(str, enum.Enum):
    """Inventory / ownership state of a number."""
    available = "available"   # listed and purchasable
    reserved = "reserved"     # held by an open order
    assigned = "assigned"     # belongs to a user
    inactive = "inactive"     # hidden from catalogue (admin)
    retired = "retired"       # permanently removed from service


class ConnectionStatus(str, enum.Enum):
    """Telecom state. Only `connected` numbers may receive SMS / calls."""
    not_connected = "not_connected"
    pending_activation = "pending_activation"
    connected = "connected"
    suspended = "suspended"


class PhoneNumber(TimestampMixin, Base):
    __tablename__ = "phone_numbers"
    __table_args__ = (
        UniqueConstraint("provider", "provider_number_id", name="uq_phone_numbers_provider_ref"),
        Index("ix_phone_numbers_status_country", "status", "country_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)  # E.164
    country_id: Mapped[int] = mapped_column(ForeignKey("countries.id", ondelete="RESTRICT"), nullable=False, index=True)
    number_type: Mapped[NumberType] = mapped_column(str_enum(NumberType, "number_type"), default=NumberType.mobile, nullable=False)

    # Capabilities the line supports *once connected*. Never shown as usable unless connection_status == connected.
    sms_capable: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    voice_capable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Legacy per-line price (v1–v5). Numbers are now sold through number services (models/number_service.py);
    # these columns are kept for history and are no longer used for new orders.
    price: Mapped[int | None] = mapped_column(Integer)  # minor units
    currency: Mapped[str | None] = mapped_column(String(3))
    billing_period_days: Mapped[int | None] = mapped_column(Integer)

    status: Mapped[NumberStatus] = mapped_column(str_enum(NumberStatus, "number_status"), default=NumberStatus.available, nullable=False)
    connection_status: Mapped[ConnectionStatus] = mapped_column(
        str_enum(ConnectionStatus, "connection_status"), default=ConnectionStatus.not_connected, nullable=False
    )

    # Provider integration fields
    provider: Mapped[str] = mapped_column(String(40), default="manual", nullable=False)  # manual | seed | twilio | ...
    provider_number_id: Mapped[str | None] = mapped_column(String(120))
    provider_metadata: Mapped[dict | None] = mapped_column(JSON)
    is_seeded: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # development seed inventory
    notes: Mapped[str | None] = mapped_column(String(500))  # admin-only

    # Ownership
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    reserved_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)

    country = relationship("Country", back_populates="numbers")
    owner = relationship("User")

    @property
    def can_receive_sms(self) -> bool:
        return self.sms_capable and self.connection_status == ConnectionStatus.connected and self.status == NumberStatus.assigned

    @property
    def can_receive_calls(self) -> bool:
        return self.voice_capable and self.connection_status == ConnectionStatus.connected and self.status == NumberStatus.assigned
