"""Schemas for proxy products, RDP plans and the services customers own."""
from datetime import datetime
from ipaddress import ip_network

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from models.base import ProductStatus, ServiceStatus
from models.proxy import ProxyAuthMethod, ProxyIPType, ProxyIPVersion, ProxyProtocol, ProxyRotation
from models.rdp import OSFamily
from schemas.common import ORMModel
from schemas.numbers import CountryBrief


# ------------------------------------------------------------------ proxies
class ProxyProductOut(ORMModel):
    id: int
    name: str
    country: CountryBrief
    city: str | None
    protocol: ProxyProtocol
    ip_type: ProxyIPType
    ip_version: ProxyIPVersion
    auth_method: ProxyAuthMethod
    rotation: ProxyRotation
    bandwidth_gb: int | None
    duration_days: int
    price: int
    currency: str
    price_usd: int = 0   # derived by services/pricing.py
    price_kes: int = 0
    in_stock: bool
    stock_label: str = ""
    description: str | None


class AdminProxyProductOut(ProxyProductOut):
    stock: int | None
    status: ProductStatus
    provider: str
    provider_product_id: str | None
    is_seeded: bool
    notes: str | None
    created_at: datetime
    updated_at: datetime


class _ProxyFields(BaseModel):
    name: str = Field(min_length=3, max_length=120)
    country_id: int
    city: str | None = Field(default=None, max_length=80)
    protocol: ProxyProtocol
    ip_type: ProxyIPType
    ip_version: ProxyIPVersion = ProxyIPVersion.ipv4
    auth_method: ProxyAuthMethod = ProxyAuthMethod.user_pass
    rotation: ProxyRotation = ProxyRotation.static
    bandwidth_gb: int | None = Field(default=None, ge=1, le=100_000)
    duration_days: int = Field(ge=1, le=3650)
    price: int = Field(gt=0, description="Minor units")
    currency: Literal["USD", "KES"] = Field(default="KES", description="Pricing currency of `price` (USD or KES)")
    stock: int | None = Field(default=None, ge=0, le=1_000_000, description="Leave empty for unlimited")
    status: ProductStatus = ProductStatus.active
    description: str | None = Field(default=None, max_length=500)
    provider: str = Field(default="manual", max_length=40)
    provider_product_id: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=500)


class ProxyProductCreate(_ProxyFields):
    pass


class ProxyProductUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=120)
    country_id: int | None = None
    city: str | None = Field(default=None, max_length=80)
    protocol: ProxyProtocol | None = None
    ip_type: ProxyIPType | None = None
    ip_version: ProxyIPVersion | None = None
    auth_method: ProxyAuthMethod | None = None
    rotation: ProxyRotation | None = None
    bandwidth_gb: int | None = Field(default=None, ge=1, le=100_000)
    duration_days: int | None = Field(default=None, ge=1, le=3650)
    price: int | None = Field(default=None, gt=0)
    currency: Literal["USD", "KES"] | None = None
    stock: int | None = Field(default=None, ge=0, le=1_000_000)
    status: ProductStatus | None = None
    description: str | None = Field(default=None, max_length=500)
    provider: str | None = Field(default=None, max_length=40)
    provider_product_id: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=500)


# ------------------------------------------------------------------ RDP
class RDPPlanOut(ORMModel):
    id: int
    name: str
    country: CountryBrief
    location: str | None
    os_family: OSFamily
    os_name: str
    cpu_cores: int
    ram_gb: int
    storage_gb: int
    storage_type: str
    bandwidth_gb: int | None
    admin_access: bool
    duration_days: int
    price: int
    currency: str
    price_usd: int = 0   # derived by services/pricing.py
    price_kes: int = 0
    in_stock: bool
    stock_label: str = ""
    description: str | None


class AdminRDPPlanOut(RDPPlanOut):
    stock: int | None
    status: ProductStatus
    provider: str
    provider_plan_id: str | None
    is_seeded: bool
    notes: str | None
    created_at: datetime
    updated_at: datetime


class RDPPlanCreate(BaseModel):
    name: str = Field(min_length=3, max_length=120)
    country_id: int
    location: str | None = Field(default=None, max_length=80)
    os_family: OSFamily = OSFamily.windows
    os_name: str = Field(min_length=2, max_length=80)
    cpu_cores: int = Field(ge=1, le=256)
    ram_gb: int = Field(ge=1, le=2048)
    storage_gb: int = Field(ge=1, le=100_000)
    storage_type: str = Field(default="SSD", pattern=r"^(SSD|NVMe|HDD)$")
    bandwidth_gb: int | None = Field(default=None, ge=1, le=1_000_000)
    admin_access: bool = True
    duration_days: int = Field(ge=1, le=3650)
    price: int = Field(gt=0)
    currency: Literal["USD", "KES"] = Field(default="KES", description="Pricing currency of `price` (USD or KES)")
    stock: int | None = Field(default=None, ge=0, le=1_000_000)
    status: ProductStatus = ProductStatus.active
    description: str | None = Field(default=None, max_length=500)
    provider: str = Field(default="manual", max_length=40)
    provider_plan_id: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=500)


class RDPPlanUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=120)
    country_id: int | None = None
    location: str | None = Field(default=None, max_length=80)
    os_family: OSFamily | None = None
    os_name: str | None = Field(default=None, min_length=2, max_length=80)
    cpu_cores: int | None = Field(default=None, ge=1, le=256)
    ram_gb: int | None = Field(default=None, ge=1, le=2048)
    storage_gb: int | None = Field(default=None, ge=1, le=100_000)
    storage_type: str | None = Field(default=None, pattern=r"^(SSD|NVMe|HDD)$")
    bandwidth_gb: int | None = Field(default=None, ge=1, le=1_000_000)
    admin_access: bool | None = None
    duration_days: int | None = Field(default=None, ge=1, le=3650)
    price: int | None = Field(default=None, gt=0)
    currency: Literal["USD", "KES"] | None = None
    stock: int | None = Field(default=None, ge=0, le=1_000_000)
    status: ProductStatus | None = None
    description: str | None = Field(default=None, max_length=500)
    provider: str | None = Field(default=None, max_length=40)
    provider_plan_id: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=500)


# ------------------------------------------------------------------ owned services
class MyProxyOut(ORMModel):
    id: int
    order_reference: str | None = None
    paid_usd: int | None = None    # from the order's pricing snapshot
    paid_amount: int | None = None # KES charged
    paid_currency: str | None = None
    product_name: str
    country_name: str
    country_iso: str
    city: str | None
    protocol: ProxyProtocol
    ip_type: ProxyIPType
    ip_version: ProxyIPVersion
    auth_method: ProxyAuthMethod
    rotation: ProxyRotation
    bandwidth_gb: int | None
    duration_days: int
    service_status: ServiceStatus
    allowed_ips: list[str] | None
    credentials_available: bool = False
    delivery_note: str | None
    activated_at: datetime | None
    expires_at: datetime | None
    created_at: datetime


class MyRDPOut(ORMModel):
    id: int
    order_reference: str | None = None
    paid_usd: int | None = None    # from the order's pricing snapshot
    paid_amount: int | None = None # KES charged
    paid_currency: str | None = None
    plan_name: str
    country_name: str
    country_iso: str
    location: str | None
    os_family: OSFamily
    os_name: str
    cpu_cores: int
    ram_gb: int
    storage_gb: int
    storage_type: str
    bandwidth_gb: int | None
    admin_access: bool
    duration_days: int
    service_status: ServiceStatus
    credentials_available: bool = False
    delivery_note: str | None
    activated_at: datetime | None
    expires_at: datetime | None
    created_at: datetime


class ProxyCredentialsOut(BaseModel):
    host: str
    port: int
    username: str | None = None
    password: str | None = None
    protocol: ProxyProtocol
    connection_string: str


class RDPCredentialsOut(BaseModel):
    host: str
    port: int
    username: str
    password: str


class AllowedIPsUpdate(BaseModel):
    allowed_ips: list[str] = Field(max_length=10)

    @field_validator("allowed_ips")
    @classmethod
    def valid_ips(cls, v: list[str]) -> list[str]:
        out = []
        for ip in v:
            ip = ip.strip()
            if not ip:
                continue
            try:
                ip_network(ip, strict=False)
            except ValueError:
                raise ValueError(f"{ip} is not a valid IP address or CIDR range")
            out.append(ip)
        return out


# ------------------------------------------------------------------ admin delivery
HOST_PATTERN = r"^[A-Za-z0-9.\-:\[\]]{2,255}$"


class ProxyDeliveryIn(BaseModel):
    host: str = Field(pattern=HOST_PATTERN)
    port: int = Field(ge=1, le=65535)
    username: str | None = Field(default=None, max_length=255)
    password: str | None = Field(default=None, max_length=255)
    note: str | None = Field(default=None, max_length=500, description="Non-secret instructions shown to the customer")


class RDPDeliveryIn(BaseModel):
    host: str = Field(pattern=HOST_PATTERN)
    port: int = Field(default=3389, ge=1, le=65535)
    username: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=1, max_length=255)
    note: str | None = Field(default=None, max_length=500)


class ServiceStatusUpdate(BaseModel):
    service_status: ServiceStatus = Field(description="active or suspended")
    note: str | None = Field(default=None, max_length=500)
