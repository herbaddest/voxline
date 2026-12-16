import enum
from datetime import datetime

from decimal import Decimal

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Integer, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base
from models.base import TimestampMixin, str_enum
from models.number_service import DeliveryMethod, NumberMode


class ServiceType(str, enum.Enum):
    number = "number"
    proxy = "proxy"
    rdp = "rdp"


class OrderStatus(str, enum.Enum):
    pending = "pending"
    payment_confirmed = "payment_confirmed"
    processing = "processing"
    active = "active"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"


class PaymentStatus(str, enum.Enum):
    unpaid = "unpaid"
    paid = "paid"
    refunded = "refunded"


class Order(TimestampMixin, Base):
    """Shared order record for every service category.

    Category-specific data lives in its own table:
      * number → `phone_number_id` (the PhoneNumber row is the service instance)
      * proxy  → `ProxyOrder` (one-to-one via proxy_orders.order_id)
      * rdp    → `RDPOrder`   (one-to-one via rdp_orders.order_id)
    """

    __tablename__ = "orders"
    __table_args__ = (
        Index("ix_orders_user_created", "user_id", "created_at"),
        Index("ix_orders_user_service", "user_id", "service_type"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    service_type: Mapped[ServiceType] = mapped_column(str_enum(ServiceType, "service_type"), default=ServiceType.number, nullable=False, index=True)
    phone_number_id: Mapped[int | None] = mapped_column(ForeignKey("phone_numbers.id", ondelete="RESTRICT"), index=True)

    # Snapshot at time of order (catalogue items and prices can change later)
    item_label: Mapped[str] = mapped_column(String(120), nullable=False)
    item_detail: Mapped[str | None] = mapped_column(String(255))
    country_snapshot: Mapped[str] = mapped_column(String(100), nullable=False)
    country_iso: Mapped[str | None] = mapped_column(String(2))
    # Pricing snapshot. `amount`/`currency` is what the order costs in credits (USD cents; orders placed
    # before credits used KES). The rest preserves the historical conversion (price_kes at fx_rate).
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    list_price: Mapped[int] = mapped_column(BigInteger, nullable=False)     # catalogue price, minor units
    list_currency: Mapped[str] = mapped_column(String(3), nullable=False)   # currency the item is priced in
    price_usd: Mapped[int] = mapped_column(BigInteger, nullable=False)      # USD cents (reference)
    price_kes: Mapped[int] = mapped_column(BigInteger, nullable=False)      # KES cents before fees
    fee_amount: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    fx_rate: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)  # KES per USD at order time
    pricing_rate_id: Mapped[int | None] = mapped_column(ForeignKey("pricing_rates.id", ondelete="SET NULL"))
    billing_period_days: Mapped[int | None] = mapped_column(Integer)

    # Numbers only: what the number is for and how codes are delivered.
    number_service_id: Mapped[int | None] = mapped_column(ForeignKey("number_services.id", ondelete="SET NULL"), index=True)
    number_mode: Mapped[NumberMode | None] = mapped_column(str_enum(NumberMode, "number_mode"))
    delivery_method: Mapped[DeliveryMethod | None] = mapped_column(str_enum(DeliveryMethod, "delivery_method"))
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    activation_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)

    status: Mapped[OrderStatus] = mapped_column(str_enum(OrderStatus, "order_status"), default=OrderStatus.pending, nullable=False, index=True)
    payment_status: Mapped[PaymentStatus] = mapped_column(str_enum(PaymentStatus, "payment_status"), default=PaymentStatus.unpaid, nullable=False)
    payment_method: Mapped[str] = mapped_column(String(32), default="wallet", nullable=False)
    status_note: Mapped[str | None] = mapped_column(String(500))
    status_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    reserved_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user = relationship("User", back_populates="orders", foreign_keys=[user_id])
    phone_number = relationship("PhoneNumber")
    number_service = relationship("NumberService")
    proxy_order = relationship("ProxyOrder", back_populates="order", uselist=False)
    rdp_order = relationship("RDPOrder", back_populates="order", uselist=False)
    events = relationship("OrderEvent", back_populates="order", order_by="OrderEvent.id", cascade="all, delete-orphan")


class OrderEvent(Base):
    """Status history for an order — drives the Progress timeline."""

    __tablename__ = "order_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True)
    status: Mapped[OrderStatus] = mapped_column(str_enum(OrderStatus, "order_event_status"), nullable=False)
    note: Mapped[str | None] = mapped_column(String(500))
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    order = relationship("Order", back_populates="events")
