from datetime import datetime

from pydantic import BaseModel

from models.user import UserRole
from schemas.common import ORMModel


class AdminUserOut(ORMModel):
    id: int
    email: str
    full_name: str
    phone: str | None
    role: UserRole
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None
    wallet_balance: int = 0
    numbers_count: int = 0
    proxies_count: int = 0
    rdps_count: int = 0
    orders_count: int = 0


class AdminUserUpdate(BaseModel):
    role: UserRole | None = None
    is_active: bool | None = None


class AdminStats(BaseModel):
    users: int
    numbers_total: int
    numbers_available: int
    numbers_assigned: int
    orders_open: int
    orders_total: int
    revenue_paid: int          # USD cents
    deposits_success: int      # KES received by M-Pesa (minor units; includes older Paystack payments)
    credits_sold: int = 0      # USD cents of credits bought
    credits_outstanding: int = 0   # unspent credits across all customers (USD cents)
    currency: str              # settlement currency for deposits_success
    payments_configured: bool  # Palpluss API key set
    telecom_provider: str
    proxy_products_active: int = 0
    rdp_plans_active: int = 0
    proxies_active: int = 0
    rdps_active: int = 0
    deliveries_pending: int = 0
    proxy_provider: str = "manual"
    rdp_provider: str = "manual"
