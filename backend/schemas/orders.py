from datetime import datetime

from pydantic import BaseModel, Field

from models.order import OrderStatus, PaymentStatus
from schemas.common import ORMModel


class OrderCreate(BaseModel):
    phone_number_id: int
    pay_now: bool = Field(default=True, description="Pay from wallet immediately if balance allows")


class OrderEventOut(ORMModel):
    status: OrderStatus
    note: str | None
    created_at: datetime


class OrderOut(ORMModel):
    reference: str
    phone_number_id: int
    number: str = Field(validation_alias="number_snapshot")
    country: str = Field(validation_alias="country_snapshot")
    country_iso: str | None = None
    amount: int
    currency: str
    billing_period_days: int | None
    status: OrderStatus
    payment_status: PaymentStatus
    payment_method: str
    status_note: str | None
    status_updated_at: datetime
    reserved_until: datetime | None
    paid_at: datetime | None
    created_at: datetime
    events: list[OrderEventOut] = []


class AdminOrderOut(OrderOut):
    id: int
    user_id: int
    user_email: str | None = None


class OrderStatusUpdate(BaseModel):
    status: OrderStatus
    note: str | None = Field(default=None, max_length=500)
