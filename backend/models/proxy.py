import enum
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base
from models.base import ProductStatus, ServiceStatus, TimestampMixin, str_enum


class ProxyProtocol(str, enum.Enum):
    http = "http"
    https = "https"
    socks5 = "socks5"


class ProxyIPType(str, enum.Enum):
    datacenter = "datacenter"
    residential = "residential"
    isp = "isp"
    mobile = "mobile"


class ProxyIPVersion(str, enum.Enum):
    ipv4 = "ipv4"   # works everywhere
    ipv6 = "ipv6"   # much cheaper; only sites with IPv6 support (roughly 40–50%)


class ProxyAuthMethod(str, enum.Enum):
    user_pass = "user_pass"
    ip_whitelist = "ip_whitelist"
    both = "both"


class ProxyRotation(str, enum.Enum):
    static = "static"
    rotating = "rotating"


class ProxyProduct(TimestampMixin, Base):
    __tablename__ = "proxy_products"
    __table_args__ = (Index("ix_proxy_products_status_country", "status", "country_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    country_id: Mapped[int] = mapped_column(ForeignKey("countries.id", ondelete="RESTRICT"), nullable=False, index=True)
    city: Mapped[str | None] = mapped_column(String(80))
    protocol: Mapped[ProxyProtocol] = mapped_column(str_enum(ProxyProtocol, "proxy_protocol"), nullable=False)
    ip_type: Mapped[ProxyIPType] = mapped_column(str_enum(ProxyIPType, "proxy_ip_type"), nullable=False)
    ip_version: Mapped[ProxyIPVersion] = mapped_column(str_enum(ProxyIPVersion, "proxy_ip_version"), default=ProxyIPVersion.ipv4, nullable=False)
    auth_method: Mapped[ProxyAuthMethod] = mapped_column(str_enum(ProxyAuthMethod, "proxy_auth_method"), default=ProxyAuthMethod.user_pass, nullable=False)
    rotation: Mapped[ProxyRotation] = mapped_column(str_enum(ProxyRotation, "proxy_rotation"), default=ProxyRotation.static, nullable=False)
    bandwidth_gb: Mapped[int | None] = mapped_column(Integer)  # None = unmetered
    duration_days: Mapped[int] = mapped_column(Integer, nullable=False)
    price: Mapped[int] = mapped_column(Integer, nullable=False)  # minor units
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    stock: Mapped[int | None] = mapped_column(Integer)  # None = unlimited
    status: Mapped[ProductStatus] = mapped_column(str_enum(ProductStatus, "product_status"), default=ProductStatus.active, nullable=False)
    description: Mapped[str | None] = mapped_column(String(500))

    provider: Mapped[str] = mapped_column(String(40), default="manual", nullable=False)
    provider_product_id: Mapped[str | None] = mapped_column(String(120))
    is_seeded: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str | None] = mapped_column(String(500))  # admin-only

    country = relationship("Country")

    @property
    def in_stock(self) -> bool:
        return self.stock is None or self.stock > 0


class ProxyOrder(TimestampMixin, Base):
    """A purchased proxy — the service instance behind an Order.

    Product specs are copied at purchase so later catalogue edits never change what the customer bought.
    Connection credentials are stored encrypted (see services/credentials.py) and are only returned to
    the owning user through a dedicated endpoint.
    """

    __tablename__ = "proxy_orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id", ondelete="CASCADE"), unique=True, nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    proxy_product_id: Mapped[int] = mapped_column(ForeignKey("proxy_products.id", ondelete="RESTRICT"), nullable=False, index=True)

    # spec snapshot
    product_name: Mapped[str] = mapped_column(String(120), nullable=False)
    country_name: Mapped[str] = mapped_column(String(100), nullable=False)
    country_iso: Mapped[str] = mapped_column(String(2), nullable=False)
    city: Mapped[str | None] = mapped_column(String(80))
    protocol: Mapped[ProxyProtocol] = mapped_column(str_enum(ProxyProtocol, "proxy_order_protocol"), nullable=False)
    ip_type: Mapped[ProxyIPType] = mapped_column(str_enum(ProxyIPType, "proxy_order_ip_type"), nullable=False)
    ip_version: Mapped[ProxyIPVersion] = mapped_column(str_enum(ProxyIPVersion, "proxy_order_ip_version"), default=ProxyIPVersion.ipv4, nullable=False)
    auth_method: Mapped[ProxyAuthMethod] = mapped_column(str_enum(ProxyAuthMethod, "proxy_order_auth"), nullable=False)
    rotation: Mapped[ProxyRotation] = mapped_column(str_enum(ProxyRotation, "proxy_order_rotation"), nullable=False)
    bandwidth_gb: Mapped[int | None] = mapped_column(Integer)
    duration_days: Mapped[int] = mapped_column(Integer, nullable=False)

    service_status: Mapped[ServiceStatus] = mapped_column(str_enum(ServiceStatus, "proxy_service_status"), default=ServiceStatus.provisioning, nullable=False, index=True)
    allowed_ips: Mapped[list | None] = mapped_column(JSON)  # customer-provided whitelist
    credentials_enc: Mapped[str | None] = mapped_column(Text)  # Fernet-encrypted JSON
    credentials_set_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivery_note: Mapped[str | None] = mapped_column(String(500))  # shown to customer, non-secret
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)

    order = relationship("Order", back_populates="proxy_order")
    product = relationship("ProxyProduct")
