"""Proxy fulfilment provider contract.

`manual` (default): an administrator enters the connection details when fulfilling the order.
To automate delivery, implement `ProxyProvider` for your upstream (e.g. a reseller API), register it in
PROVIDERS and set PROXY_PROVIDER=<name>. When `is_automatic()` is True, credentials are fetched from
the provider when an order is moved to Active.
"""
from abc import ABC, abstractmethod
from functools import lru_cache

from core.config import settings


class ProxyProvider(ABC):
    name = "abstract"

    @abstractmethod
    def is_automatic(self) -> bool: ...

    @abstractmethod
    def provision(self, proxy_order) -> dict:
        """Create the proxy upstream; return {host, port, username, password, ...}."""

    @abstractmethod
    def terminate(self, proxy_order) -> None: ...

    def update_whitelist(self, proxy_order, ips: list[str]) -> None:  # optional
        return None


class ManualProxyProvider(ProxyProvider):
    name = "manual"

    def is_automatic(self) -> bool:
        return False

    def provision(self, proxy_order) -> dict:
        raise NotImplementedError("Manual provider: an administrator enters credentials")

    def terminate(self, proxy_order) -> None:
        return None


PROVIDERS: dict[str, type[ProxyProvider]] = {"manual": ManualProxyProvider}


@lru_cache
def get_proxy_provider() -> ProxyProvider:
    return PROVIDERS.get(settings.PROXY_PROVIDER.lower(), ManualProxyProvider)()
