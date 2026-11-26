from fastapi import HTTPException, status

from models.order import ServiceType
from services.orders.base import ServiceHandler


def _build() -> dict[ServiceType, ServiceHandler]:
    from services.numbers.handler import NumberHandler
    from services.proxies.handler import ProxyHandler
    from services.rdps.handler import RDPHandler

    return {h.service_type: h for h in (NumberHandler(), ProxyHandler(), RDPHandler())}


_HANDLERS: dict[ServiceType, ServiceHandler] | None = None


def all_handlers() -> list[ServiceHandler]:
    global _HANDLERS
    if _HANDLERS is None:
        _HANDLERS = _build()
    return list(_HANDLERS.values())


def get_handler(service_type: ServiceType) -> ServiceHandler:
    for h in all_handlers():
        if h.service_type == service_type:
            return h
    raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Unknown service type: {service_type}")
