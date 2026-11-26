from datetime import datetime

from pydantic import BaseModel, Field

from models.order import OrderStatus, PaymentStatus, ServiceType
from schemas.common import ORMModel


class OrderCreate(BaseModel):
    service_type: ServiceType = Field(description="number | proxy | rdp")
    item_id: int = Field(description="ID of the phone number, proxy product or RDP plan")
    pay_now: bool = Field(default=True, description="Pay from wallet immediately if balance allows")


class OrderEventOut(ORMModel):
    status: OrderStatus
    note: str | None
    created_at: datetime


class OrderOut(ORMModel):
    reference: str
    service_type: ServiceType
    item_label: str
    item_detail: str | None
    item_id: int | None = None       # catalogue item (number / product / plan)
    service_id: int | None = None    # service instance in My Services
    country: str = Field(validation_alias="country_snapshot")
    country_iso: str | None
    amount: int                     # total charged (KES) = price_kes + fee_amount
    currency: str
    list_price: int
    list_currency: str
    price_usd: int                  # USD reference at order time
    price_kes: int                  # KES before fees
    fee_amount: int
    fx_rate: float                  # KES per USD used for this order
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
    delivery_set: bool | None = None       # proxy/RDP: credentials entered
    service_status: str | None = None      # proxy/RDP instance status
    allowed_ips: list[str] | None = None   # proxy: customer whitelist
    delivery_note: str | None = None


class QuoteOut(BaseModel):
    service_type: ServiceType
    item_id: int
    list_price: int
    list_currency: str
    price_usd: int
    price_kes: int
    fee_amount: int
    fee_percent: float
    fee_fixed: int
    total: int                      # amount that will be charged
    currency: str                   # settlement currency (KES)
    fx_rate: float
    rate_updated_at: datetime | None


class OrderStatusUpdate(BaseModel):
    status: OrderStatus
    note: str | None = Field(default=None, max_length=500)
