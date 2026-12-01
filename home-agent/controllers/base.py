"""Base controller interface shared by ISP hardware controllers."""
import asyncio
from typing import Any, Dict
from shared.network_utils import is_tcp_reachable


class BaseNetworkController:
    """Common reachability & lifecycle interface for Huawei and Starlink controllers."""

    def __init__(self, host: str, port: int):
        self.host = host
        self.port = port

    def is_reachable_sync(self, timeout: float = 0.8) -> bool:
        return is_tcp_reachable(self.host, self.port, timeout=timeout)

    async def is_reachable(self, timeout: float = 0.8) -> bool:
        return await asyncio.to_thread(self.is_reachable_sync, timeout)

    async def reboot(self) -> Dict[str, Any]:
        raise NotImplementedError
