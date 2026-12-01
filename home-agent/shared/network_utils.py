"""Global network, socket, time, and RF helper functions."""
import re
import socket
import time


def unescape_js_hex(s: str) -> str:
    """Decode \\x2e -> ., \\x3a -> :, \\x2d -> -, \\x20 -> space."""
    return re.sub(r'\\x([0-9a-fA-F]{2})', lambda m: chr(int(m.group(1), 16)), s or "")


def is_tcp_reachable(host: str, port: int, timeout: float = 0.8) -> bool:
    """Fast TCP reachability probe for any LAN/router/dish endpoint."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except (socket.timeout, OSError):
        return False


def wib_time_str() -> str:
    """Return formatted current local/WIB time string."""
    return time.strftime("%H:%M:%S WIB")


def estimate_distance_from_rssi(rssi: int, band: str = "2.4GHz") -> float:
    """Estimate indoor distance (meters) from RSSI (dBm) using log-distance path loss."""
    p0 = -44.0 if "5G" in str(band).upper() else -40.0
    dist = 10 ** ((p0 - float(rssi)) / 27.0)
    return round(max(0.5, min(50.0, dist)), 1)
