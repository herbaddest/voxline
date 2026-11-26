"""Contract between the shared order engine and each service category.

The order engine (services/orders/service.py) owns everything that is common — references,
reservations, wallet payment, refunds, status history, notifications. Each category
(numbers, proxies, RDPs) plugs in a `ServiceHandler` that knows how to reserve, deliver and
release its own kind of item. Adding a new category = one new handler + its models.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from sqlalchemy.orm import Session

from models.order import Order, ServiceType
from models.user import User


@dataclass
class ReservedItem:
    label: str                      # e.g. "+254711204518" or "Kenya Residential SOCKS5"
    detail: str | None              # short spec line shown on orders
    country_name: str
    country_iso: str | None
    amount: int                     # minor units
    currency: str
    period_days: int | None
    order_fields: dict = field(default_factory=dict)  # extra Order columns, e.g. {"phone_number_id": 3}
    context: Any = None             # handler-private (e.g. the locked product row)


class ServiceHandler(ABC):
    service_type: ServiceType
    noun: str  # used in customer-facing messages: "number", "proxy", "RDP server"

    @abstractmethod
    def reserve(self, db: Session, user: User, item_id: int, reserved_until: datetime) -> ReservedItem:
        """Lock the catalogue item, verify availability and hold it. Raise HTTPException on failure."""

    def attach(self, db: Session, order: Order, reserved: ReservedItem) -> None:
        """Create category-specific rows once the Order exists."""

    def on_paid(self, db: Session, order: Order) -> None:
        """Payment confirmed."""

    def on_processing(self, db: Session, order: Order) -> str | None:
        """Start fulfilment. May return a note for the customer."""
        return None

    @abstractmethod
    def on_active(self, db: Session, order: Order) -> str | None:
        """Deliver the service. Raise HTTPException(409) if it cannot be delivered yet."""

    @abstractmethod
    def on_completed(self, db: Session, order: Order) -> None:
        """Order closed (term ended or closed by admin)."""

    @abstractmethod
    def on_cancelled(self, db: Session, order: Order, was_active: bool) -> None:
        """Cancelled/failed: release the reserved item (and restock if it was never delivered)."""

    @abstractmethod
    def expire_ended_terms(self, db: Session) -> list[Order]:
        """Mark services whose term has ended; return their still-active orders so the engine can close them."""

    def service_id(self, order: Order) -> int | None:
        """ID of the service instance in My Services (for links)."""
        return None
