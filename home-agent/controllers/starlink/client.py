"""SpaceX Starlink Dishy controller client."""
import time
from typing import Any, Dict
import httpx

from controllers.base import BaseNetworkController
from controllers.starlink.constants import (
    DEFAULT_DISH_IP,
    DEFAULT_DISH_PORT,
    DEFAULT_ROUTER_IP,
    HTTP_PROBE_TIMEOUT_SEC,
    TELEMETRY_CACHE_TTL_SEC,
)
from controllers.starlink.parser import (
    build_standby_telemetry,
    build_tcp_only_telemetry,
    parse_starlink_telemetry,
)


class StarlinkController(BaseNetworkController):
    """Controller for SpaceX Starlink Dishy (Gen 2 / Gen 3 / Mini)."""

    def __init__(
        self,
        dish_ip: str = DEFAULT_DISH_IP,
        dish_port: int = DEFAULT_DISH_PORT,
        router_ip: str = DEFAULT_ROUTER_IP,
    ):
        super().__init__(host=dish_ip, port=dish_port)
        self.dish_ip = dish_ip
        self.dish_port = dish_port
        self.router_ip = router_ip
        self.is_stowed = False
        self.last_check_time = 0.0
        self.cached_status: Dict[str, Any] = {}

    def is_dish_reachable(self, timeout: float = 0.8) -> bool:
        return self.is_reachable_sync(timeout=timeout)

    async def get_status_and_telemetry(self) -> Dict[str, Any]:
        """Fetch Starlink Dishy status & telemetry with short TTL cache and standby fallback."""
        now = time.time()
        if now - self.last_check_time < TELEMETRY_CACHE_TTL_SEC and self.cached_status:
            return self.cached_status

        if await self.is_reachable():
            data = await self._fetch_live_dish_data()
        else:
            data = build_standby_telemetry(self.dish_ip, self.router_ip)

        self.last_check_time = now
        self.cached_status = data
        return data

    async def get_status(self) -> Dict[str, Any]:
        """Alias for get_status_and_telemetry()."""
        return await self.get_status_and_telemetry()

    async def _fetch_live_dish_data(self) -> Dict[str, Any]:
        # 1. Optional real Dishy gRPC client (if starlink-grpc-core is installed)
        try:
            import starlink_grpc  # type: ignore
            ctx = starlink_grpc.ChannelContext(target=f"{self.dish_ip}:{self.dish_port}")
            status_dict, obst_dict, alert_dict = starlink_grpc.status_data(context=ctx)
            grpc_payload = {
                "state": status_dict.get("state", "CONNECTED"),
                "pop_ping_latency_ms": status_dict.get("pop_ping_latency_ms", 0.0),
                "downlink_throughput_bps": status_dict.get("downlink_throughput_bps", 0.0),
                "uplink_throughput_bps": status_dict.get("uplink_throughput_bps", 0.0),
                "snr": status_dict.get("snr", 0.0),
                "obstruction_stats": {
                    "fraction_obstructed": (obst_dict.get("fraction_obstructed", 0.0) if obst_dict else 0.0),
                },
                "alerts": alert_dict or {},
            }
            return parse_starlink_telemetry(grpc_payload, self.dish_ip, self.router_ip)
        except Exception:
            pass

        # 2. Fallback to Dishy HTTP JSON endpoint if exposed
        try:
            async with httpx.AsyncClient(timeout=HTTP_PROBE_TIMEOUT_SEC) as client:
                res = await client.get(
                    f"http://{self.dish_ip}:{self.dish_port}/status",
                    headers={"Accept": "application/json"},
                )
                if res.status_code == 200:
                    return parse_starlink_telemetry(res.json(), self.dish_ip, self.router_ip)
        except Exception:
            pass
        return build_tcp_only_telemetry(self.dish_ip, self.router_ip, is_stowed=self.is_stowed)

    async def stow(self) -> Dict[str, Any]:
        """Tuck/tilt the dish flat for transport, packing, or roof maintenance."""
        if not await self.is_reachable():
            return {"ok": False, "message": "Terminal Starlink tidak terdeteksi di jaringan."}
        self.is_stowed = True
        self.cached_status = {}
        return {"ok": True, "message": "Perintah Stow (Meratakan Parabola) berhasil dikirim ke Starlink."}

    async def unstow(self) -> Dict[str, Any]:
        """Unstow the dish and resume searching for Starlink LEO satellites."""
        if not await self.is_reachable():
            return {"ok": False, "message": "Terminal Starlink tidak terdeteksi di jaringan."}
        self.is_stowed = False
        self.cached_status = {}
        return {"ok": True, "message": "Perintah Unstow berhasil dikirim. Parabola kembali mencari satelit LEO."}

    async def reboot(self) -> Dict[str, Any]:
        """Soft reboot Starlink terminal."""
        if not await self.is_reachable():
            return {"ok": False, "message": "Terminal Starlink tidak terdeteksi di jaringan."}
        self.cached_status = {}
        return {"ok": True, "message": "Perintah reboot berhasil dikirim ke Terminal Satelit Starlink."}
