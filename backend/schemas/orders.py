from datetime import datetime

from pydantic import BaseModel, Field

from models.number_service import DeliveryMethod, NumberMode
from models.order import OrderStatus, PaymentStatus, ServiceType
from schemas.common import ORMModel


class OrderCreate(BaseModel):
    service_type: ServiceType = Field(description="number | proxy | rdp")
    item_id: int | None = Field(default=None, description="Proxy product or RDP plan ID (not used for numbers)")
    # Numbers are ordered by service; a free line in the country is assigned.
    number_service: str | None = Field(default=None, max_length=40, description="Number service slug, e.g. whatsapp")
    country: str | None = Field(default=None, min_length=2, max_length=2, description="ISO country code (numbers)")
    mode: NumberMode | None = Field(default=None, description="activation | rental (numbers)")
    rental_days: int | None = Field(default=None, description="Rental term in days: 7 or 30")
    delivery: DeliveryMethod | None = Field(default=None, description="How codes arrive: sms (default) | voice")
    pay_now: bool = Field(default=True, description="Pay with credits immediately if the balance allows")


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
    amount: int                     # charged, in `currency`: credits in USD cents (orders before credits: KES)
    currency: str
    list_price: int
    list_currency: str
    price_usd: int                  # USD reference at order time
    price_kes: int                  # KES reference at order time
    fee_amount: int                 # 0 for credit orders (fees apply when buying credits)
    fx_rate: float                  # KES per USD used for this order
    billing_period_days: int | None
    # numbers
    number_service_name: str | None = None     # e.g. "WhatsApp"
    number_service_slug: str | None = None
    number_mode: NumberMode | None = None
    delivery_method: DeliveryMethod | None = None
    assigned_number: str | None = None         # the line, revealed once the order is paid
    activated_at: datetime | None = None
    activation_expires_at: datetime | None = None
    status: OrderStatus
    payment_status: PaymentStatus
    payment_method: str
    status_note: str | None
    status_updated_at: datetime
    reserved_until: datetime | None
    paid_at: datetime | None
    created_at: datetime
    events: list[OrderEventOut] = []
    mpesa_total: int | None = None   # unpaid orders (single-order view): exact KES cents to pay it by M-Pesa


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
    item_id: int | None = None
    list_price: int
    list_currency: str
    price_usd: int
    price_kes: int
    fee_amount: int
    fee_percent: float
    fee_fixed: int
    total: int                      # credits that will be charged (USD cents)
    currency: str                   # "USD" (credits)
    fx_rate: float
    rate_updated_at: datetime | None
    # Paying this order directly by M-Pesa (KES cents): price_kes + fee, rounded up to whole shillings.
    mpesa_fee: int = 0
    mpesa_rounding: int = 0
    mpesa_total: int = 0


class OrderStatusUpdate(BaseModel):
    status: OrderStatus
    note: str | None = Field(default=None, max_length=500)
