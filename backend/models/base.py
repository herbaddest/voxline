import enum
from datetime import datetime

from sqlalchemy import DateTime, Enum, func
from sqlalchemy.orm import Mapped, mapped_column


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


def str_enum(enum_cls: type[enum.Enum], name: str):
    """Store enums as VARCHAR + CHECK constraint (portable, easy to migrate)."""
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        length=32,
        validate_strings=True,
        values_callable=lambda e: [m.value for m in e],
    )


class ProductStatus(str, enum.Enum):
    """Catalogue state for proxy products and RDP plans."""
    active = "active"        # listed and purchasable (subject to stock)
    inactive = "inactive"    # hidden from customers
    archived = "archived"    # removed but kept for order history


class ServiceStatus(str, enum.Enum):
    """Lifecycle of a delivered proxy / RDP service instance."""
    provisioning = "provisioning"  # paid or awaiting payment; not delivered yet
    active = "active"              # delivered; credentials visible to the owner
    suspended = "suspended"        # temporarily disabled by an administrator
    expired = "expired"            # term ended
    cancelled = "cancelled"        # order cancelled/failed before delivery
    terminated = "terminated"      # ended early after delivery
