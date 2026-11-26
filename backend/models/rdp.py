import enum
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base
from models.base import ProductStatus, ServiceStatus, TimestampMixin, str_enum


class OSFamily(str, enum.Enum):
    windows = "windows"
    linux = "linux"


class RDPPlan(TimestampMixin, Base):
    __tablename__ = "rdp_plans"
    __table_args__ = (Index("ix_rdp_plans_status_country", "status", "country_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    country_id: Mapped[int] = mapped_column(ForeignKey("countries.id", ondelete="RESTRICT"), nullable=False, index=True)
    location: Mapped[str | None] = mapped_column(String(80))  # city / datacenter
    os_family: Mapped[OSFamily] = mapped_column(str_enum(OSFamily, "os_family"), default=OSFamily.windows, nullable=False)
    os_name: Mapped[str] = mapped_column(String(80), nullable=False)  # e.g. "Windows Server 2022"
    cpu_cores: Mapped[int] = mapped_column(Integer, nullable=False)
    ram_gb: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_gb: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_type: Mapped[str] = mapped_column(String(16), default="SSD", nullable=False)
    bandwidth_gb: Mapped[int | None] = mapped_column(Integer)  # None = unmetered
    admin_access: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    duration_days: Mapped[int] = mapped_column(Integer, nullable=False)
    price: Mapped[int] = mapped_column(Integer, nullable=False)  # minor units
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    stock: Mapped[int | None] = mapped_column(Integer)  # None = unlimited
    status: Mapped[ProductStatus] = mapped_column(str_enum(ProductStatus, "rdp_product_status"), default=ProductStatus.active, nullable=False)
    description: Mapped[str | None] = mapped_column(String(500))

    provider: Mapped[str] = mapped_column(String(40), default="manual", nullable=False)
    provider_plan_id: Mapped[str | None] = mapped_column(String(120))
    is_seeded: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str | None] = mapped_column(String(500))

    country = relationship("Country")

    @property
    def in_stock(self) -> bool:
        return self.stock is None or self.stock > 0


class RDPOrder(TimestampMixin, Base):
    """A purchased RDP server — the service instance behind an Order. Credentials are encrypted at rest."""

    __tablename__ = "rdp_orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), unique=True, nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    rdp_plan_id: Mapped[int] = mapped_column(ForeignKey("rdp_plans.id", ondelete="RESTRICT"), nullable=False, index=True)

    # spec snapshot
    plan_name: Mapped[str] = mapped_column(String(120), nullable=False)
    country_name: Mapped[str] = mapped_column(String(100), nullable=False)
    country_iso: Mapped[str] = mapped_column(String(2), nullable=False)
    location: Mapped[str | None] = mapped_column(String(80))
    os_family: Mapped[OSFamily] = mapped_column(str_enum(OSFamily, "rdp_order_os_family"), nullable=False)
    os_name: Mapped[str] = mapped_column(String(80), nullable=False)
    cpu_cores: Mapped[int] = mapped_column(Integer, nullable=False)
    ram_gb: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_gb: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_type: Mapped[str] = mapped_column(String(16), nullable=False)
    bandwidth_gb: Mapped[int | None] = mapped_column(Integer)
    admin_access: Mapped[bool] = mapped_column(Boolean, nullable=False)
    duration_days: Mapped[int] = mapped_column(Integer, nullable=False)

    service_status: Mapped[ServiceStatus] = mapped_column(str_enum(ServiceStatus, "rdp_service_status"), default=ServiceStatus.provisioning, nullable=False, index=True)
    credentials_enc: Mapped[str | None] = mapped_column(Text)
    credentials_set_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivery_note: Mapped[str | None] = mapped_column(String(500))
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)

    order = relationship("Order", back_populates="rdp_order")
    plan = relationship("RDPPlan")
