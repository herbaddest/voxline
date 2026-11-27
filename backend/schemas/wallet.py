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
    gateway: str
    purpose: TransactionPurpose
    amount: int
    currency: str
    amount_usd: int | None = None     # credits bought (USD cents)
    fee_amount: int = 0               # KES fee included in amount
    fx_rate: float | None = None
    order_reference: str | None = None
    status: TransactionStatus
    gateway_response: str | None
    channel: str | None
    paid_at: datetime | None
    created_at: datetime


class AdminTransactionOut(TransactionOut):
    id: int
    user_id: int
    user_email: str | None = None
    processed_at: datetime | None


class PaymentConfigOut(BaseModel):
    gateway: str = "paystack"
    configured: bool
    currency: str                  # what Paystack charges (KES)
    credit_currency: str = "USD"   # 1 credit = 1 USD
    public_key: str | None


class CreditPackOut(BaseModel):
    id: int
    credits: int          # USD cents
    label: str | None
    price_kes: int        # KES equivalent at the current rate
    fee_amount: int       # KES checkout fee
    total: int            # KES charged by Paystack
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


class DepositInit(BaseModel):
    pack_id: int = Field(description="Credit pack to buy")


class DepositInitOut(BaseModel):
    reference: str
    authorization_url: str
    access_code: str | None


class WalletAdjustment(BaseModel):
    entry_type: WalletEntryType
    amount: int = Field(gt=0, description="Credits in USD cents")
    description: str = Field(min_length=3, max_length=255)
