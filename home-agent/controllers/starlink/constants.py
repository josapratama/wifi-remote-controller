"""Starlink-specific configuration constants."""
import os

DEFAULT_DISH_IP = os.getenv("STARLINK_DISH_IP", "192.168.100.1")
DEFAULT_DISH_PORT = int(os.getenv("STARLINK_DISH_PORT", "9200"))
DEFAULT_ROUTER_IP = os.getenv("STARLINK_ROUTER_IP", "192.168.1.1")
TELEMETRY_CACHE_TTL_SEC = 3.0
HTTP_PROBE_TIMEOUT_SEC = 3.0
