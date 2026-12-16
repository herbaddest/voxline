from datetime import datetime

from pydantic import BaseModel, Field, field_validator

from models.credit_pack import PACK_MIN, valid_pack_credits

from models.transaction import TransactionPurpose, TransactionStatus
from models.wallet import WalletEntryKind, WalletEntryType
from schemas.common import ORMModel


class WalletOut(ORMModel):
    balance: int           # credits, in USD cents (1 credit = $1)
    currency: str          # "USD"
    balance_kes: int = 0   # reference equivalent at the current rate
    updated_at: datetime


class WalletEntryOut(ORMModel):
    id: int
    entry_type: WalletEntryType
    kind: WalletEntryKind
    amount: int
    balance_after: int
    currency: str
    reference: str
    description: str
    created_at: datetime


class TransactionOut(ORMModel):
    reference: str
    gateway: str                      # "palpluss" (older rows: "paystack")
    purpose: TransactionPurpose
    amount: int                       # KES cents the customer was asked to pay (whole shillings for M-Pesa)
    currency: str
    amount_usd: int | None = None     # credits bought (USD cents)
    fee_amount: int = 0               # KES fee included in amount
    fx_rate: float | None = None      # KES per USD used
    order_reference: str | None = None
    status: TransactionStatus
    provider_status: str | None = None
    gateway_response: str | None      # result text (safe to show)
    channel: str | None
    phone_masked: str | None = None
    mpesa_receipt: str | None = None
    amount_paid: int | None = None    # KES cents confirmed by Palpluss
    livemode: bool | None = None      # False = simulated test payment
    paid_at: datetime | None
    created_at: datetime


class AdminTransactionOut(TransactionOut):
    id: int
    user_id: int
    user_email: str | None = None
    user_name: str | None = None
    phone: str | None = None
    gateway_transaction_id: str | None = None
    provider_checkout_id: str | None = None
    result_code: str | None = None
    processed_at: datetime | None


class PaymentConfigOut(BaseModel):
    gateway: str = "palpluss"
    method: str = "mpesa"
    configured: bool
    currency: str                  # what M-Pesa charges (KES)
    credit_currency: str = "USD"   # 1 credit = 1 USD
    max_amount: int                # largest single M-Pesa charge, KES cents


class CreditPackOut(BaseModel):
    id: int
    credits: int          # USD cents
    label: str | None
    price_kes: int        # KES equivalent at the current rate
    fee_amount: int       # KES checkout fee
    rounding: int = 0     # KES cents added to reach a whole shilling
    total: int            # KES charged by M-Pesa (whole shillings)
    fx_rate: float


class AdminCreditPackOut(ORMModel):
    id: int
    credits: int
    label: str | None
    is_active: bool
    sort_order: int
    created_at: datetime


def _check_pack_credits(v: int | None) -> int | None:
    if v is not None and not valid_pack_credits(v):
        raise ValueError("Credit packs start at $5 and go up in $5 steps ($5, $10, $15, …).")
    return v


class CreditPackIn(BaseModel):
    credits: int = Field(ge=PACK_MIN, le=1_000_000, description="USD cents: $5 or more, in $5 steps")
    label: str | None = Field(default=None, max_length=60)
    is_active: bool = True
    sort_order: int = Field(default=100, ge=0, le=10_000)

    _credits = field_validator("credits")(_check_pack_credits)


class CreditPackUpdate(BaseModel):
    credits: int | None = Field(default=None, ge=PACK_MIN, le=1_000_000)
    label: str | None = Field(default=None, max_length=60)
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=10_000)

    _credits = field_validator("credits")(_check_pack_credits)


class MpesaTopupIn(BaseModel):
    pack_id: int = Field(description="Credit pack to buy")
    phone: str = Field(min_length=9, max_length=20, description="M-Pesa number: 07…, 01…, 2547… or +2547…")


class MpesaOrderIn(BaseModel):
    order_reference: str = Field(min_length=3, max_length=32)
    phone: str = Field(min_length=9, max_length=20, description="M-Pesa number: 07…, 01…, 2547… or +2547…")


class WalletAdjustment(BaseModel):
    entry_type: WalletEntryType
    amount: int = Field(gt=0, description="Credits in USD cents")
    description: str = Field(min_length=3, max_length=255)
