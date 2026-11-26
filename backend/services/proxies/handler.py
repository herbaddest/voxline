from models.order import Order, ServiceType
from models.proxy import ProxyOrder, ProxyProduct
from services.orders.stocked import StockedProductHandler
from services.proxies.provider import get_proxy_provider

PROTOCOL = {"http": "HTTP", "https": "HTTPS", "socks5": "SOCKS5"}
IP_TYPE = {"datacenter": "Datacenter", "residential": "Residential", "isp": "ISP", "mobile": "Mobile"}


class ProxyHandler(StockedProductHandler):
    service_type = ServiceType.proxy
    noun = "proxy"
    product_model = ProxyProduct
    instance_model = ProxyOrder
    instance_attr = "proxy_order"
    product_fk = "proxy_product_id"

    def provider(self):
        return get_proxy_provider()

    def describe(self, p: ProxyProduct) -> tuple[str, str | None]:
        return p.name, f"{PROTOCOL[p.protocol.value]} · {IP_TYPE[p.ip_type.value]} · {p.duration_days} days"

    def build_instance(self, order: Order, p: ProxyProduct) -> ProxyOrder:
        return ProxyOrder(
            order_id=order.id, user_id=order.user_id, proxy_product_id=p.id, product_name=p.name,
            country_name=p.country.name, country_iso=p.country.iso_code, city=p.city, protocol=p.protocol,
            ip_type=p.ip_type, auth_method=p.auth_method, rotation=p.rotation, bandwidth_gb=p.bandwidth_gb,
            duration_days=p.duration_days,
        )
