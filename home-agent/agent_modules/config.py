"""Global configuration, state files, and hardware instances for Home Agent."""
import json
import logging
import os
import re
import socket
import time

from controllers import HuaweiRouterController, StarlinkController
from tracker import AppActivityTracker
from traffic_shaper import TrafficShaper

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("agent")

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
config_file = os.path.join(ROOT_DIR, "agent_config.env")
if os.path.exists(config_file):
    with open(config_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())

VPS_WS_URL = os.getenv("VPS_WS_URL", "wss://wifi-controller.josapratama.com/ws/agent")
AGENT_TOKEN = os.getenv("AGENT_TOKEN", "secret-agent-key-2026")
ROUTER_IP = os.getenv("ROUTER_IP", "192.168.100.1")
ROUTER_USER = os.getenv("ROUTER_USERNAME", "Admin")
ROUTER_PASS = os.getenv("ROUTER_PASSWORD", "Admin123")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
AUTO_REBOOT_ENABLED = os.getenv("AUTO_REBOOT_ENABLED", "true").lower() == "true"
VOICE_ALERT_ENABLED = os.getenv("ENABLE_VOICE_ALERT", "true").lower() == "true"

router = HuaweiRouterController(ip=ROUTER_IP, username=ROUTER_USER, password=ROUTER_PASS)
starlink = StarlinkController()
activity_tracker = AppActivityTracker()
router.bandwidth_provider = activity_tracker.get_device_realtime_bandwidth
shaper = TrafficShaper()

ISP_MODE_FILE = os.path.join(ROOT_DIR, "isp_mode.json")

def load_isp_mode() -> str:
    if os.path.exists(ISP_MODE_FILE):
        try:
            with open(ISP_MODE_FILE, "r", encoding="utf-8") as f:
                return json.load(f).get("mode", "indihome")
        except Exception:
            pass
    return "indihome"

def save_isp_mode(mode: str) -> None:
    try:
        with open(ISP_MODE_FILE, "w", encoding="utf-8") as f:
            json.dump({"mode": mode, "updated_at": time.strftime("%Y-%m-%d %H:%M:%S")}, f)
    except Exception:
        pass

active_isp_mode = load_isp_mode()

SLOW_ACTIONS = {"run_speedtest", "scan_channels", "scan_rogue_aps"}
slow_tasks: set = set()
latest_devices: list = []

# Persistent own-BSSID registry (learned, avoids Evil Twin false positives)
own_bssids_file = os.path.join(ROOT_DIR, "own_bssids.json")
own_bssids: set[str] = set()

def load_own_bssids():
    global own_bssids
    try:
        if os.path.exists(own_bssids_file):
            with open(own_bssids_file, "r", encoding="utf-8") as f:
                own_bssids = {str(x).upper() for x in json.load(f)}
    except Exception as e:
        log.warning("Gagal memuat own_bssids.json: %s", e)

def save_own_bssids():
    try:
        with open(own_bssids_file, "w", encoding="utf-8") as f:
            json.dump(sorted(own_bssids), f, indent=2)
    except Exception as e:
        log.warning("Gagal menyimpan own_bssids.json: %s", e)

def is_own_bssid(bssid: str) -> bool:
    """True if BSSID belongs to our router (any band). Compares first 5 octets to cover multi-BSSID radios."""
    b = bssid.upper()
    cached = (getattr(router, "cached_mac", "") or "").upper()
    if cached and b[:14] == cached[:14]:
        return True
    return any(b == o or b[:14] == o[:14] for o in own_bssids)

load_own_bssids()

# Persistent Known Devices
known_devices_file = os.path.join(ROOT_DIR, "known_devices.json")
known_macs: set[str] = set()
notified_threat_ids: set[str] = set()

MAC_RE = re.compile(r"^[0-9A-Fa-f]{2}([:-][0-9A-Fa-f]{2}){5}$")

def valid_mac(mac) -> bool:
    return isinstance(mac, str) and bool(MAC_RE.match(mac.strip()))

def send_wake_on_lan(mac: str, broadcast_ip: str = "192.168.100.255", port: int = 9) -> dict:
    """Send Wake-on-LAN magic packet to power on a device remotely."""
    try:
        clean_mac = mac.replace(":", "").replace("-", "").strip().upper()
        if len(clean_mac) != 12:
            return {"success": False, "message": f"Format MAC '{mac}' tidak valid"}
        payload = bytes.fromhex("FF" * 6 + clean_mac * 16)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.sendto(payload, (broadcast_ip, port))
            sock.sendto(payload, ("255.255.255.255", port))
        speak_voice("Paket Wake on LAN berhasil dikirim.")
        print(f"⚡ [WoL] Magic Packet terkirim ke {mac} ({broadcast_ip}:{port})", flush=True)
        return {"success": True, "message": f"Paket sakti Wake-on-LAN berhasil dikirim ke {mac} ({broadcast_ip}:{port})"}
    except Exception as e:
        return {"success": False, "message": f"Gagal mengirim WoL: {str(e)}"}

def load_known_devices():
    global known_macs
    if os.path.exists(known_devices_file):
        try:
            with open(known_devices_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                known_macs = set(data)
        except Exception as e:
            log.warning("Gagal memuat known_devices.json: %s", e)
            known_macs = set()

def save_known_devices():
    try:
        with open(known_devices_file, "w", encoding="utf-8") as f:
            json.dump(sorted(known_macs), f, indent=2)
    except Exception as e:
        log.warning("Gagal menyimpan known_devices.json: %s", e)

load_known_devices()

# Voice Alert (TTS via espeak-ng)
