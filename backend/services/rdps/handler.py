from models.order import Order, ServiceType
from models.rdp import RDPOrder, RDPPlan
from services.orders.stocked import StockedProductHandler
from services.rdps.provider import get_rdp_provider


class RDPHandler(StockedProductHandler):
    service_type = ServiceType.rdp
    noun = "RDP server"
    product_model = RDPPlan
    instance_model = RDPOrder
    instance_attr = "rdp_order"
    product_fk = "rdp_plan_id"

    def provider(self):
        return get_rdp_provider()

    def describe(self, p: RDPPlan) -> tuple[str, str | None]:
        return p.name, f"{p.os_name} · {p.cpu_cores} vCPU · {p.ram_gb} GB RAM · {p.storage_gb} GB {p.storage_type}"

    def build_instance(self, order: Order, p: RDPPlan) -> RDPOrder:
        return RDPOrder(
            order_id=order.id, user_id=order.user_id, rdp_plan_id=p.id, plan_name=p.name,
            country_name=p.country.name, country_iso=p.country.iso_code, location=p.location,
            os_family=p.os_family, os_name=p.os_name, cpu_cores=p.cpu_cores, ram_gb=p.ram_gb,
            storage_gb=p.storage_gb, storage_type=p.storage_type, bandwidth_gb=p.bandwidth_gb,
            admin_access=p.admin_access, duration_days=p.duration_days,
        )
