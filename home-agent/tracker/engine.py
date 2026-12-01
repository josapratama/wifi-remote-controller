"""Core AppActivityTracker engine: DNS resolution, rules, and packet capture."""
import asyncio
import json
import os
import socket
import time
from datetime import datetime
from typing import Dict, List, Optional, Set, Tuple

from tracker.catalog import APP_CATALOG, OTHER_CATALOG, STANDBY_CATALOG
from tracker.dns_proxy import RealDnsProxyProtocol
from tracker.analytics import TrackerAnalyticsMixin

class AppActivityTracker(TrackerAnalyticsMixin):
    def __init__(self, data_file=None):
        if not data_file:
            data_file = os.path.join(os.path.dirname(os.path.dirname(__file__)), "activity_logs.json")
        self.data_file = data_file
        self.devices: Dict[str, dict] = {}  # keyed by normalized uppercase MAC
        self.device_rules: Dict[str, dict] = {}  # Parental rules & quotas
        self.ip_to_mac: Dict[str, str] = {}
        self.local_dns_records: List[dict] = []
        self.live_bandwidth_history: List[dict] = []
        self.threat_logs: List[dict] = []
        self.fup_config: dict = {"monthly_limit_gb": 1200.0, "billing_cycle_day": 1}
        self.recent_threats_notified: Set[str] = set()
        self.dns_server_transport = None
        self.dns_tcp_server = None
        
        # Transparent network traffic inspector (DNS + TLS SNI + real-time bandwidth)
        try:
            from transparent_interceptor import TransparentInterceptor
            self.interceptor = TransparentInterceptor(
                iface="wlan0",
                router_ip="192.168.100.1",
                event_callback=self._handle_intercepted_event
            )
        except Exception as e:
            print(f"[ActivityTracker] Interceptor init warning: {e}", flush=True)
            self.interceptor = None

        self.load()

    def _handle_intercepted_event(self, mac: str, ip: str, domain: str, data_mb: float = 0.05):
        """Callback invoked when TransparentInterceptor catches authentic network domains."""
        self.record_event(mac, ip, domain, data_mb=data_mb)

    def get_device_realtime_bandwidth(self, mac: str) -> Tuple[float, float]:
        """Query genuine bandwidth (rx_kbps, tx_kbps) measured by TransparentInterceptor."""
        if self.interceptor:
            return self.interceptor.get_device_realtime_bandwidth(mac)
        return (0.0, 0.0)

    def stop(self):
        """Cleanly stop interceptor and restore network routing."""
        if self.interceptor:
            self.interceptor.stop()

    def get_today_str(self) -> str:
        return datetime.now().strftime("%Y-%m-%d")

    def load(self):
        if os.path.exists(self.data_file):
            try:
                with open(self.data_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.devices = data.get("devices", {})
                    self.device_rules = data.get("device_rules", {})
                    self.threat_logs = data.get("threat_logs", [])
                    self.fup_config = data.get("fup_config", {"monthly_limit_gb": 1200.0, "billing_cycle_day": 1})
                    self.local_dns_records = data.get("local_dns_records", [])
            except Exception as e:
                print(f"[ActivityTracker] Error loading: {e}", flush=True)

    def save(self):
        try:
            with open(self.data_file, "w", encoding="utf-8") as f:
                json.dump({
                    "devices": self.devices,
                    "device_rules": self.device_rules,
                    "threat_logs": self.threat_logs[:100],
                    "fup_config": self.fup_config,
                    "local_dns_records": self.local_dns_records
                }, f, indent=2)
        except Exception as e:
            print(f"[ActivityTracker] Error saving: {e}", flush=True)

    def update_ip_mac_mapping(self, ip: str, mac: str, hostname: str = ""):
        if ip and mac:
            clean_ip = ip.strip()
            clean_mac = mac.strip().upper()
            self.ip_to_mac[clean_ip] = clean_mac
            if self.interceptor:
                self.interceptor.register_device(clean_mac, clean_ip, hostname)

    def resolve_mac_for_ip(self, ip: str) -> str:
        """Resolve MAC for an IP address, with ARP cache lookup fallback."""
        if not ip:
            return ""
        if ip in self.ip_to_mac:
            return self.ip_to_mac[ip]

        # Read kernel /proc/net/arp as fallback
        try:
            if os.path.exists("/proc/net/arp"):
                with open("/proc/net/arp", "r", encoding="utf-8") as f:
                    for line in f.readlines()[1:]:
                        parts = line.split()
                        if len(parts) >= 4 and parts[0] == ip:
                            found_mac = parts[3].upper()
                            if found_mac != "00:00:00:00:00:00":
                                self.ip_to_mac[ip] = found_mac
                                return found_mac
        except Exception:
            pass

        return ""

    def set_local_dns_records(self, records: List[dict]):
        """Update synchronized local DNS records."""
        self.local_dns_records = records or []
        self.save()

    def resolve_local_dns(self, domain: str) -> Optional[str]:
        """Check if domain matches any registered local DNS record."""
        d = domain.lower().strip().rstrip(".")
        for r in self.local_dns_records:
            h = r.get("hostname", "").lower().strip().rstrip(".")
            if h and (d == h or d.endswith("." + h)):
                return r.get("ip")
        return None

    async def forward_dns_query(self, query_data: bytes, timeout: float = 2.0) -> bytes:
        """Forward a DNS query to upstream public DNS (Cloudflare 1.1.1.1 / Google 8.8.8.8)."""
        loop = asyncio.get_running_loop()
        upstreams = [("1.1.1.1", 53), ("8.8.8.8", 53), ("1.0.0.1", 53)]

        for upstream in upstreams:
            sock = None
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.setblocking(False)
                await loop.sock_connect(sock, upstream)
                await loop.sock_sendall(sock, query_data)
                resp = await asyncio.wait_for(loop.sock_recv(sock, 4096), timeout=timeout)
                sock.close()
                return resp
            except Exception:
                if sock:
                    try:
                        sock.close()
                    except Exception:
                        pass
        return b""

    def get_device_rules(self, mac: str) -> dict:
        mac = mac.upper().strip()
        today = self.get_today_str()
        if mac not in self.device_rules:
            self.device_rules[mac] = {
                "mac": mac,
                "blocked_apps": [],
                "max_daily_quota_mb": 0,
                "max_screen_time_mins": 0,
                "speed_limit_mbps": 0.0,
                "quota_used_mb": 0.0,
                "screen_time_mins": 0,
                "last_active_time": time.time(),
                "last_date": today,
                "smart_alerts": True,
                "is_quota_exceeded": False,
                "is_screen_time_exceeded": False,
                "blocked_app_attempts": 0
            }

        rule = self.device_rules[mac]
        if "speed_limit_mbps" not in rule:
            rule["speed_limit_mbps"] = 0.0

        # Auto-reset quota & screen time on new day
        if rule.get("last_date") != today:
            rule["last_date"] = today
            rule["quota_used_mb"] = 0.0
            rule["screen_time_mins"] = 0
            rule["is_quota_exceeded"] = False
            rule["is_screen_time_exceeded"] = False
            rule["blocked_app_attempts"] = 0

        return rule

    def set_device_rules(self, mac: str, rules_update: dict) -> dict:
        rule = self.get_device_rules(mac)
        if "blocked_apps" in rules_update and isinstance(rules_update["blocked_apps"], list):
            rule["blocked_apps"] = [str(x).lower().strip() for x in rules_update["blocked_apps"]]
        if "max_daily_quota_mb" in rules_update:
            rule["max_daily_quota_mb"] = int(rules_update["max_daily_quota_mb"] or 0)
        if "max_screen_time_mins" in rules_update:
            rule["max_screen_time_mins"] = int(rules_update["max_screen_time_mins"] or 0)
        if "speed_limit_mbps" in rules_update:
            try:
                rule["speed_limit_mbps"] = float(rules_update["speed_limit_mbps"] or 0.0)
            except Exception:
                rule["speed_limit_mbps"] = 0.0
        if "smart_alerts" in rules_update:
            rule["smart_alerts"] = bool(rules_update["smart_alerts"])

        # Re-verify thresholds
        if rule["max_daily_quota_mb"] > 0 and rule["quota_used_mb"] >= rule["max_daily_quota_mb"]:
            rule["is_quota_exceeded"] = True
        else:
            rule["is_quota_exceeded"] = False

        if rule["max_screen_time_mins"] > 0 and rule["screen_time_mins"] >= rule["max_screen_time_mins"]:
            rule["is_screen_time_exceeded"] = True
        else:
            rule["is_screen_time_exceeded"] = False

        self.save()
        return rule

    def classify_domain(self, domain: str) -> dict:
        d = domain.lower().strip().rstrip(".")
        for app in APP_CATALOG:
            for pattern in app["domains"]:
                if d == pattern or d.endswith("." + pattern):
                    return app
        return OTHER_CATALOG

    def sync_device_network_telemetry(self, mac: str, ip: str, hostname: str, rx_kbps: float = 0.0, tx_kbps: float = 0.0) -> dict:
        """
        Synchronize authentic router telemetry for a device.
        Marks idle devices as Standby instead of fabricating random applications.
        """
        if not mac:
            return {"status": "ok"}
        mac = mac.upper().strip()
        if ip:
            self.update_ip_mac_mapping(ip, mac)

        now_ts = time.time()
        now_str = datetime.now().strftime("%H:%M:%S")

        if mac not in self.devices:
            self.devices[mac] = {
                "mac": mac,
                "ip": ip or "-",
                "hostname": hostname or "Perangkat Wi-Fi",
                "last_active": now_ts,
                "last_active_str": now_str,
                "current_app": STANDBY_CATALOG,
                "app_counts": {},
                "category_counts": {},
                "recent_logs": [],
                "rx_kbps": rx_kbps,
                "tx_kbps": tx_kbps,
                "total_data_mb": 0.0
            }

        dev = self.devices[mac]
        if ip and ip != "-":
            dev["ip"] = ip
        if hostname:
            dev["hostname"] = hostname
        dev["rx_kbps"] = rx_kbps
        dev["tx_kbps"] = tx_kbps

        # If device has no recent DNS queries in the last 300 seconds:
        time_since_last_dns = now_ts - dev.get("last_dns_time", 0)
        tot_rate = rx_kbps + tx_kbps

        if time_since_last_dns > 300:
            if tot_rate > 8.0:
                # Active bandwidth without recent DNS query (e.g. ongoing background download or streaming)
                dev["current_app"] = {
                    "id": "web_traffic",
                    "name": f"Lalu Lintas Jaringan ({round(tot_rate, 1)} KB/s)",
                    "category": "Transfer Data Riil",
                    "icon": "fa-solid fa-cloud-arrow-down",
                    "color": "#38bdf8"
                }
            else:
                # Device is idle / standby
                dev["current_app"] = STANDBY_CATALOG

        return {"status": "ok", "mac": mac}

    def record_event(self, mac: str, ip: str, domain: str, raw_app=None, data_mb: float = 0.05) -> dict:
        """
        Record an authentic DNS activity event from genuine network traffic.
        """
        if not mac:
            return {"status": "ok"}
        mac = mac.upper()
        if ip:
            self.update_ip_mac_mapping(ip, mac)

        app_info = raw_app if raw_app else self.classify_domain(domain)
        now_ts = time.time()
        now_str = datetime.now().strftime("%H:%M:%S")

        # Check Parental Rules & Limits
        rule = self.get_device_rules(mac)
        app_id = app_info["id"]

        is_app_blocked = app_id in rule.get("blocked_apps", [])
        if is_app_blocked:
            rule["blocked_app_attempts"] = rule.get("blocked_app_attempts", 0) + 1

        # Quota and screen time calculation
        rule["quota_used_mb"] = round(rule.get("quota_used_mb", 0.0) + data_mb, 2)

        last_t = rule.get("last_active_time", now_ts)
        elapsed_min = (now_ts - last_t) / 60.0
        if 0.1 <= elapsed_min <= 5.0:
            rule["screen_time_mins"] = int(rule.get("screen_time_mins", 0) + elapsed_min)
        elif rule.get("screen_time_mins", 0) == 0:
            rule["screen_time_mins"] = 1
        rule["last_active_time"] = now_ts

        if rule.get("max_daily_quota_mb", 0) > 0 and rule["quota_used_mb"] >= rule["max_daily_quota_mb"]:
            rule["is_quota_exceeded"] = True

        if rule.get("max_screen_time_mins", 0) > 0 and rule["screen_time_mins"] >= rule["max_screen_time_mins"]:
            rule["is_screen_time_exceeded"] = True

        # Register or update device record
        if mac not in self.devices:
            self.devices[mac] = {
                "mac": mac,
                "ip": ip or "-",
                "last_active": now_ts,
                "last_active_str": now_str,
                "last_dns_time": now_ts,
                "current_app": {
                    "id": app_info["id"],
                    "name": app_info["name"],
                    "category": app_info["category"],
                    "icon": app_info["icon"],
                    "color": app_info["color"]
                },
                "app_counts": {},
                "category_counts": {},
                "recent_logs": [],
                "total_data_mb": 0.0
            }

        dev = self.devices[mac]
        if ip and ip != "-":
            dev["ip"] = ip
        dev["last_active"] = now_ts
        dev["last_active_str"] = now_str
        dev["last_dns_time"] = now_ts
        dev["current_app"] = {
            "id": app_info["id"],
            "name": app_info["name"],
            "category": app_info["category"],
            "icon": app_info["icon"],
            "color": app_info["color"]
        }
        dev["total_data_mb"] = round(dev.get("total_data_mb", 0.0) + data_mb, 2)

        # Increment authentic query counters and data volume
        dev["app_counts"][app_id] = dev["app_counts"].get(app_id, 0) + 1
        dev.setdefault("app_bytes", {})
        dev["app_bytes"][app_id] = round(dev["app_bytes"].get(app_id, 0.0) + data_mb, 2)
        cat = app_info["category"]
        dev["category_counts"][cat] = dev["category_counts"].get(cat, 0) + 1

        # Keep last 80 authentic domain queries
        log_entry = {
            "time": now_str,
            "domain": domain,
            "app_id": app_info["id"],
            "app_name": app_info["name"],
            "category": app_info["category"],
            "icon": app_info["icon"],
            "color": app_info["color"],
            "is_blocked_app": is_app_blocked
        }
        dev["recent_logs"].insert(0, log_entry)
        if len(dev["recent_logs"]) > 80:
            dev["recent_logs"] = dev["recent_logs"][:80]

        return {
            "is_app_blocked": is_app_blocked,
            "app_name": app_info["name"],
            "is_quota_exceeded": rule.get("is_quota_exceeded", False),
            "is_screen_time_exceeded": rule.get("is_screen_time_exceeded", False),
            "rule": rule
        }


    async def start_dns_server(self, host: str = "0.0.0.0", port: int = 53):
        """
        Start the high-performance Asyncio UDP DNS Proxy Server.
        Gracefully binds to LAN Wi-Fi IP (192.168.100.184:53) or fallback ports.
        """
        loop = asyncio.get_running_loop()
        bind_targets = [
            ("192.168.100.184", 53),
            ("0.0.0.0", 53),
            ("0.0.0.0", 53530)
        ]

        for h, p in bind_targets:
            try:
                sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                try:
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
                except Exception:
                    pass
                sock.bind((h, p))
                sock.setblocking(False)
                transport, _ = await loop.create_datagram_endpoint(
                    lambda: RealDnsProxyProtocol(self),
                    sock=sock
                )
                self.dns_server_transport = transport
                print(f"🚀 [DNS Proxy] Server UDP DNS Aktif & Mendengarkan pada {h}:{p}", flush=True)
                break
            except Exception as e:
                print(f"⚠️ [DNS Proxy] Tidak dapat mengikat port UDP {h}:{p}: {e}", flush=True)

    async def run_packet_sniffer(self):
        """
        Runs the genuine real-time packet sniffer & DNS service on the Raspberry Pi:
        1. Launches built-in UDP DNS proxy server on port 53
        2. Monitors broadcast ARP for network defense and MAC spoofing detection
        3. Monitors mDNS (UDP 5353) multicast for confirmed Apple AirPlay, Chromecast, and Spotify Connect events
        """
        print("[ActivityTracker] Memulai mesin pemantau jaringan & DNS proxy riil...", flush=True)

        # 1. Start DNS Server
        await self.start_dns_server("0.0.0.0", 53)

        # 2. Start Transparent Interceptor (ARP redirector + TLS SNI + real-time bandwidth sniffer)
        if self.interceptor:
            self.interceptor.start()

        # 3. Maintain persistent background monitoring lifecycle
        try:
            while True:
                await asyncio.sleep(3600)
        except asyncio.CancelledError:
            pass
        finally:
            self.stop()

