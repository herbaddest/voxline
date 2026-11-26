"""RDP / VPS fulfilment provider contract.

`manual` (default): an administrator creates the server and enters the login details.
To automate, implement `RDPProvider` against your hosting API (e.g. a cloud or VPS reseller), register it
in PROVIDERS and set RDP_PROVIDER=<name>.
"""
from abc import ABC, abstractmethod
from functools import lru_cache

from core.config import settings


class RDPProvider(ABC):
    name = "abstract"

    @abstractmethod
    def is_automatic(self) -> bool: ...

    @abstractmethod
    def provision(self, rdp_order) -> dict:
        """Create the server; return {host, port, username, password}."""

    @abstractmethod
    def terminate(self, rdp_order) -> None: ...

    def reboot(self, rdp_order) -> None:  # optional power action
        raise NotImplementedError


class ManualRDPProvider(RDPProvider):
    name = "manual"

    def is_automatic(self) -> bool:
        return False

    def provision(self, rdp_order) -> dict:
        raise NotImplementedError("Manual provider: an administrator enters credentials")

    def terminate(self, rdp_order) -> None:
        return None


PROVIDERS: dict[str, type[RDPProvider]] = {"manual": ManualRDPProvider}


@lru_cache
def get_rdp_provider() -> RDPProvider:
    return PROVIDERS.get(settings.RDP_PROVIDER.lower(), ManualRDPProvider)()
