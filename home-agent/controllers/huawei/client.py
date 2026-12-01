"""Huawei HG8145V5 GPON ONT Router Controller."""
import os
import httpx
from controllers.base import BaseNetworkController
from controllers.huawei.auth import HuaweiAuthMixin
from controllers.huawei.devices import HuaweiDeviceMixin
from controllers.huawei.wifi import HuaweiWifiMixin
from controllers.huawei.advanced import HuaweiAdvancedMixin


class HuaweiRouterController(
    BaseNetworkController,
    HuaweiAuthMixin,
    HuaweiDeviceMixin,
    HuaweiWifiMixin,
    HuaweiAdvancedMixin,
):
    """Direct Driver for Huawei HG8145V5 GPON ONT (INATELKOM2 / Indihome / Telkom)."""
    def __init__(self, ip: str = "192.168.100.1", username: str = "Admin", password: str = "Admin123", auto_mock: bool = None):
        self.ip = ip.strip()
        super().__init__(host=self.ip, port=80)
        self.base_url = f"http://{self.ip}"
        self.username = username
        self.password = password
        # Mock/simulated data is opt-in (ROUTER_AUTO_MOCK=true) so a real outage is never masked by fake devices.
        if auto_mock is None:
            auto_mock = os.getenv("ROUTER_AUTO_MOCK", "false").lower() == "true"
        self.auto_mock = auto_mock
        self.session = httpx.AsyncClient(timeout=10.0, follow_redirects=False)
        self.is_logged_in = False
        self.session_cookie = ""
        
        # Blocklist tracking
        self.blocked_macs: set[str] = set()
        self.blocked_hostnames: set[str] = set()
        self.last_known_devices: list[dict] = []
        
        # Self-Immunity: Detect own MAC and IP
        self.own_mac = self._detect_own_mac().upper()
        self.own_ip = self._detect_own_ip()

        self.wifi_2g_enabled = True
        self.wifi_5g_enabled = True
        
        # Real Wi-Fi SSID & Password storage
        self.wifi_2g_ssid = "GALERI ALTURA 2.4G"
        self.wifi_5g_ssid = "GALERI ALTURA 5G"
        self.wifi_2g_key = "Joni1973"
        self.wifi_5g_key = "Joni1973"
        self.last_wlan_cfg_check = 0
        
        # Bandwidth & Speed Tracking per MAC
        self.device_traffic_tracker: Dict[str, dict] = {}
        self.bandwidth_provider = None

        # Optical status cache
        self.cached_optic_info = None
        self.last_optic_check = 0
        self.pending_block_sync: set[str] = set()

        # Cache of known device hostnames and last IPs for persistent tracking
        self.known_device_names: Dict[str, dict] = {}
        self._load_cached_device_names()

