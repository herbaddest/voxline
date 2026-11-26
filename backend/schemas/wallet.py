from datetime import datetime

from pydantic import BaseModel, Field

from models.transaction import TransactionPurpose, TransactionStatus
from models.wallet import WalletEntryKind, WalletEntryType
from schemas.common import ORMModel


class WalletOut(ORMModel):
    balance: int
    currency: str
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
    currency: str
    min_deposit: int
    max_deposit: int
    public_key: str | None


class DepositInit(BaseModel):
    amount: int = Field(gt=0, description="Amount in major units (e.g. 500 = KES 500.00)")


class DepositInitOut(BaseModel):
    reference: str
    authorization_url: str
    access_code: str | None


class WalletAdjustment(BaseModel):
    entry_type: WalletEntryType
    amount: int = Field(gt=0, description="Minor units")
    description: str = Field(min_length=3, max_length=255)
