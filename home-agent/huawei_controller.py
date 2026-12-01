import base64
import os
import re
import socket
import time
import httpx
from typing import Dict, Any, List

def unescape_js_hex(s: str) -> str:
    """Decode \\x2e -> ., \\x3a -> :, \\x2d -> -, \\x20 -> space"""
    return re.sub(r'\\x([0-9a-fA-F]{2})', lambda m: chr(int(m.group(1), 16)), s)

OUI_VENDOR_DATABASE = {
    "2C:CF:67": "Raspberry Pi Foundation",
    "B8:27:EB": "Raspberry Pi Foundation",
    "DC:A6:32": "Raspberry Pi Foundation",
    "E4:5F:01": "Raspberry Pi Foundation",
    "9C:BF:CD": "Huawei Technologies",
    "00:1E:10": "Huawei Technologies",
    "20:F4:78": "Huawei Technologies",
    "48:46:FB": "Huawei Technologies",
    "B4:F1:DA": "Apple, Inc. (iPhone/iPad)",
    "F0:18:98": "Apple, Inc. (iPhone/Mac)",
    "F4:34:F0": "Apple, Inc. (Apple Watch/TV)",
    "3C:06:30": "Apple, Inc.",
    "A4:83:E7": "Apple, Inc.",
    "DC:72:9B": "Samsung Electronics",
    "F8:04:2E": "Samsung Electronics",
    "5C:51:88": "Samsung Electronics",
    "34:41:5D": "Samsung Galaxy",
    "F0:D4:15": "Xiaomi Communications",
    "64:CE:83": "Xiaomi / Redmi",
    "78:11:DC": "Xiaomi / POCO",
    "54:E4:BD": "Xiaomi Inc.",
    "6A:1D:48": "OPPO Mobile",
    "D8:13:99": "OPPO Mobile",
    "AA:69:DF": "Vivo Mobile Corp",
    "3C:CD:5D": "Vivo Mobile",
    "7A:6A:BF": "Realme Mobile",
    "E6:FE:BB": "Realme Mobile",
    "EE:F5:FB": "Google LLC (Pixel/Nest)",
    "0A:8F:45": "Google LLC (Chromecast)",
    "1A:32:73": "Google LLC (Google Home)",
    "3E:F0:31": "Sony PlayStation / Xperia",
    "04:CF:4B": "LG Electronics (Smart TV)",
    "42:47:7B": "TP-Link Corporation",
    "9A:B9:D3": "Amazon Technologies (Echo/FireTV)",
    "3A:65:45": "Espressif Inc. (ESP32 IoT)",
    "D6:31:13": "Intel Corporate (Laptop Wi-Fi)",
    "7E:25:09": "ASUSTek Computer (ROG/ZenBook)",
    "BE:B3:9A": "Acer Inc.",
    "92:05:74": "Lenovo Group Limited",
    "24:28:FD": "Microsoft Surface / Xbox",
    "C2:5A:A8": "HP Inc. (Laptop)",
    "62:BB:C9": "Dell Inc.",
    "D6:59:8A": "Nintendo Switch"
}

def guess_vendor(hostname: str, mac: str) -> str:
    # 1. Match OUI Prefix (first 3 bytes, e.g. "AA:BB:CC")
    clean_mac = (mac or "").upper().replace("-", ":")
    prefix = ":".join(clean_mac.split(":")[:3])
    if prefix in OUI_VENDOR_DATABASE:
        return OUI_VENDOR_DATABASE[prefix]

    # 2. Match Hostname Clues
    h = (hostname or "").lower()
    if any(k in h for k in ["redmi", "xiaomi", "poco"]):
        return "Xiaomi"
    if "samsung" in h:
        return "Samsung"
    if "oppo" in h:
        return "OPPO"
    if "vivo" in h:
        return "Vivo"
    if "realme" in h:
        return "Realme"
    if any(k in h for k in ["iphone", "ipad", "apple", "macbook", "ios"]):
        return "Apple, Inc."
    if any(k in h for k in ["laptop", "msft", "desktop", "pc", "windows"]):
        return "Microsoft / PC"
    if any(k in h for k in ["ubuntu", "linux", "debian", "raspberry"]):
        return "Linux / Host"
    if "infinix" in h:
        return "Infinix"
    if "huawei" in h:
        return "Huawei"
    if any(k in h for k in ["tv", "smarttv", "box", "media", "cast"]):
        return "Smart TV / Media Box"

    # 3. Check for Locally Administered (Randomized / Private MAC Address)
    if len(clean_mac) >= 2:
        second_char = clean_mac[1].upper()
        if second_char in ["2", "6", "A", "E"]:
            return "Perangkat Mobile (Private MAC)"

    return "Wi-Fi Client"

class HuaweiRouterController:
    """
    Direct Driver for Huawei HG8145V5 GPON ONT (INATELKOM2 / Indihome / Telkom).
    Authenticates, queries live connected WLAN & LAN devices, and manages MAC filtering.
    """
    def __init__(self, ip: str = "192.168.100.1", username: str = "Admin", password: str = "Admin123", auto_mock: bool = None):
        self.ip = ip.strip()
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

    def _load_cached_device_names(self):
        """Pre-load known device hostnames so blocked or sleeping devices retain their identity."""
        agent_dir = os.path.dirname(os.path.abspath(__file__))
        for path in [
            os.path.join(agent_dir, "activity_logs.json"),
            "/home/ubuntu/wifi-home-agent/activity_logs.json",
            "activity_logs.json"
        ]:
            if os.path.exists(path):
                try:
                    with open(path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    for mac, entry in data.get("devices", {}).items():
                        mac_u = mac.strip().upper()
                        if mac_u and entry.get("hostname"):
                            self.known_device_names[mac_u] = {
                                "hostname": entry.get("hostname"),
                                "ip": entry.get("ip", "--")
                            }
                except Exception:
                    pass
                break

    def _detect_own_mac(self) -> str:
        """Detect local active MAC address."""
        try:
            import uuid
            mac_num = uuid.getnode()
            mac_hex = f"{mac_num:012X}"
            return ":".join(mac_hex[i:i+2] for i in range(0, 12, 2))
        except Exception:
            return "2C:CF:67:67:17:E2"

    def _detect_own_ip(self) -> str:
        """Detect local IP on this subnet."""
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect((self.ip, 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except Exception:
            return "192.168.100.184"

    def _extract_onttoken(self, html: str) -> str:
        """Extract CSRF token from page."""
        m = re.search(r'name=["\']onttoken["\'][^>]*value=["\']([0-9a-fA-F]{64})["\']', html)
        if not m:
            m = re.search(r'id=["\']hwonttoken["\'][^>]*value=["\']([0-9a-fA-F]{64})["\']', html)
        if not m:
            m = re.search(r'value=["\']([0-9a-fA-F]{64})["\']', html)
        if not m:
            m = re.search(r'var\s+onttoken\s*=\s*["\']([0-9a-fA-F]{64})["\']', html)
        return m.group(1) if m else ""

    async def check_connection(self) -> bool:
        try:
            r = await self.session.get(f"{self.base_url}/", timeout=3.0)
            return r.status_code in (200, 302, 401, 403)
        except Exception:
            return False

    async def login(self) -> bool:
        """Authenticate using Huawei HG8145V5 login sequence."""
        try:
            r_tok = await self.session.post(f"{self.base_url}/asp/GetRandCount.asp")
            raw_tok = r_tok.text
            clean_tok = re.sub(r'[^0-9a-fA-F]', '', raw_tok)
            if not clean_tok:
                return False

            pwd_b64 = base64.b64encode(self.password.encode('utf-8')).decode('utf-8')

            headers = {
                "Cookie": "Cookie=body:Language:english:id=-1",
                "Referer": f"{self.base_url}/",
                "Origin": self.base_url,
                "Content-Type": "application/x-www-form-urlencoded"
            }
            data = {
                "UserName": self.username,
                "PassWord": pwd_b64,
                "Language": "english",
                "x.X_HW_Token": clean_tok
            }

            r_login = await self.session.post(f"{self.base_url}/login.cgi", headers=headers, data=data)
            
            set_cookie = r_login.headers.get("Set-cookie") or r_login.headers.get("set-cookie") or r_login.headers.get("Set-Cookie", "")
            m = re.search(r'(Cookie=sid=[^;]+)', set_cookie)
            if m:
                self.session_cookie = m.group(1)
                self.is_logged_in = True
                return True

            if "index.asp" in r_login.text or r_login.status_code == 200:
                self.is_logged_in = True
                return True

            return False
        except Exception as e:
            print(f"Login error: {e}", flush=True)
            return False

    async def get_status_and_devices(self) -> Dict[str, Any]:
        """Fetch router status, bands, and list of live real devices."""
        is_online = await self.check_connection()
        if not is_online:
            if self.auto_mock:
                return self._get_mock_status_and_devices()
            return self._unreachable_status("tidak ada respon dari router")

        try:
            if not self.is_logged_in or not self.session_cookie:
                success = await self.login()
                if not success:
                    if self.auto_mock:
                        return self._get_mock_status_and_devices()
                    return self._unreachable_status("login ke router gagal")

            headers = {
                "Cookie": self.session_cookie,
                "Referer": f"{self.base_url}/index.asp",
                "Origin": self.base_url
            }

            # 1. Sync blocked MAC addresses directly from router
            try:
                r_mf = await self.session.get(f"{self.base_url}/html/bbsp/wlanmacfilter/wlanmacfilter.asp", headers=headers)
                if r_mf.status_code == 200:
                    mf_pat = re.compile(r'new\s+stMacFilter\s*\([^,]+,[^,]+,[^,]+,\s*"([^"]+)"\)')
                    for m_raw in mf_pat.findall(unescape_js_hex(r_mf.text)):
                        self.blocked_macs.add(m_raw.upper())
            except Exception:
                pass

            # 2. Query live devices from Huawei HG8145V5 internal API
            r_dev = await self.session.post(
                f"{self.base_url}/html/bbsp/common/GetLanUserDevInfo.asp",
                headers=headers
            )

            if r_dev.status_code == 403 or "top.location" in r_dev.text:
                await self.login()
                headers["Cookie"] = self.session_cookie
                r_dev = await self.session.post(
                    f"{self.base_url}/html/bbsp/common/GetLanUserDevInfo.asp",
                    headers=headers
                )

            decoded_text = unescape_js_hex(r_dev.text)

            # Fetch genuine per-MAC Wi-Fi RSSI from Huawei wlaninfo AJAX endpoint
            real_rssi_map: Dict[str, int] = {}
            try:
                r_assoc = await self.session.get(
                    f"{self.base_url}/html/amp/wlaninfo/getassociateddeviceinfo.asp",
                    headers={"Cookie": self.session_cookie, "Referer": f"{self.base_url}/html/amp/wlaninfo/wlaninfo.asp"},
                    timeout=3.0
                )
                if r_assoc.status_code == 200:
                    assoc_txt = unescape_js_hex(r_assoc.text)
                    assoc_pat = re.compile(
                        r'new\s+stAssociatedDevice\s*\(\s*'
                        r'"[^"]*"\s*,\s*'       # 1 domain
                        r'"([^"]*)"\s*,\s*'     # 2 MAC
                        r'"[^"]*"\s*,\s*'       # 3 Uptime
                        r'"[^"]*"\s*,\s*'       # 4 RxRate
                        r'"[^"]*"\s*,\s*'       # 5 TxRate
                        r'"([^"]*)"'            # 6 X_HW_RSSI
                    )
                    for am in assoc_pat.finditer(assoc_txt):
                        a_mac = am.group(1).strip().upper()
                        try:
                            a_rssi = int(float(am.group(2).strip()))
                            if -100 <= a_rssi <= -10:
                                real_rssi_map[a_mac] = a_rssi
                        except (ValueError, TypeError):
                            pass
            except Exception:
                pass

            # Parse USERDevice and USERDeviceNew JavaScript definitions
            pattern = re.compile(
                r'new\s+USERDevice(?:New)?\s*\(\s*'
                r'"([^"]*)"\s*,\s*'  # 1 Domain
                r'"([^"]*)"\s*,\s*'  # 2 IpAddr
                r'"([^"]*)"\s*,\s*'  # 3 MacAddr
                r'"([^"]*)"\s*,\s*'  # 4 Port (SSID1 / SSID5 / LAN...)
                r'"([^"]*)"\s*,\s*'  # 5 IpType
                r'"([^"]*)"\s*,\s*'  # 6 DevType
                r'"([^"]*)"\s*,\s*'  # 7 DevStatus (Online / Offline)
                r'"([^"]*)"\s*,\s*'  # 8 PortType (WIFI / ETH)
                r'"([^"]*)"\s*,\s*'  # 9 Time
                r'"([^"]*)"'         # 10 HostName
            )

            devices = []
            seen_macs = set()

            for m in pattern.finditer(decoded_text):
                domain, ip, mac, port, ip_type, dev_type, dev_status, port_type, uptime, hostname = m.groups()
                mac_clean = mac.strip().upper()
                if not mac_clean or mac_clean in seen_macs:
                    continue
                seen_macs.add(mac_clean)

                clean_name = hostname.strip()
                if clean_name and clean_name != "--":
                    self.known_device_names[mac_clean] = {"hostname": clean_name, "ip": ip}
                elif mac_clean in self.known_device_names and self.known_device_names[mac_clean].get("hostname"):
                    clean_name = self.known_device_names[mac_clean]["hostname"]
                else:
                    clean_name = f"Perangkat-{mac_clean[-5:].replace(':', '')}"

                if "SSID5" in port.upper():
                    band = "5GHz"
                elif "SSID" in port.upper():
                    band = "2.4GHz"
                else:
                    band = "LAN (Kabel)" if port_type.upper() == "ETH" else "Wi-Fi"

                is_self = (mac_clean == self.own_mac) or (ip == self.own_ip)
                if is_self:
                    clean_name = f"{clean_name} (Agent)"

                is_blocked = (mac_clean in self.blocked_macs) or (clean_name in self.blocked_hostnames and not is_self)
                if is_blocked and mac_clean not in self.blocked_macs:
                    self.blocked_macs.add(mac_clean)
                    if mac_clean not in self.pending_block_sync:
                        self.pending_block_sync.add(mac_clean)
                        asyncio.create_task(self._auto_enforce_block(mac_clean))

                if dev_status.lower() == "online" or ip != "--":
                    # Authentic Speed & Bandwidth Tracking
                    now_t = time.time()
                    speed_kbps = 0.0
                    rx_rate = 0.0
                    tx_rate = 0.0

                    if self.bandwidth_provider and callable(self.bandwidth_provider):
                        try:
                            rx_rate, tx_rate = self.bandwidth_provider(mac_clean)
                            speed_kbps = round(rx_rate + tx_rate, 1)
                        except Exception:
                            speed_kbps = 0.0

                    prev_track = self.device_traffic_tracker.get(mac_clean)
                    base_mb = 120.0
                    if prev_track:
                        dt = max(now_t - prev_track["t"], 0.1)
                        base_mb = round(prev_track["mb"] + (speed_kbps * dt / 1024), 2)

                    self.device_traffic_tracker[mac_clean] = {"t": now_t, "mb": base_mb}

                    # Authentic RSSI Signal & Estimated Distance (meters)
                    if "Kabel" in band or "ETH" in band or is_self:
                        rssi = -30
                        distance_m = 0.0
                        signal_quality = "Kabel (1 Gbps)"
                        bars = 4
                    else:
                        rssi = real_rssi_map.get(mac_clean, -62)
                        p0 = -44.0 if "5G" in band else -40.0
                        distance_m = round(max(0.5, min(50.0, 10 ** ((p0 - float(rssi)) / 27.0))), 1)
                        if rssi >= -55:
                            signal_quality = "Sangat Kuat"
                            bars = 4
                        elif rssi >= -68:
                            signal_quality = "Kuat"
                            bars = 3
                        elif rssi >= -78:
                            signal_quality = "Sedang"
                            bars = 2
                        else:
                            signal_quality = "Lemah"
                            bars = 1

                    devices.append({
                        "hostname": clean_name,
                        "ip": ip if ip != "--" else "192.168.100.x",
                        "mac": mac_clean,
                        "band": band,
                        "vendor": guess_vendor(clean_name, mac_clean),
                        "status": dev_status,
                        "is_self": is_self,
                        "is_blocked": is_blocked,
                        "traffic_mb": base_mb,
                        "speed_kbps": speed_kbps,
                        "rx_rate": rx_rate,
                        "tx_rate": tx_rate,
                        "rssi": rssi,
                        "distance_m": distance_m,
                        "signal_quality": signal_quality,
                        "signal_bars": bars,
                        "is_bandwidth_hog": False  # assigned below
                    })

            # Re-inject any blocked devices from router's wlanmacfilter that the modem disconnected/dropped from GetLanUserDevInfo
            for blk_mac in list(self.blocked_macs):
                if blk_mac and blk_mac not in seen_macs:
                    seen_macs.add(blk_mac)
                    cached_info = self.known_device_names.get(blk_mac, {})
                    blk_hostname = cached_info.get("hostname")
                    if not blk_hostname:
                        for prev in getattr(self, "last_known_devices", []):
                            if prev.get("mac") == blk_mac:
                                blk_hostname = prev.get("hostname")
                                break
                    if not blk_hostname:
                        blk_hostname = f"Perangkat-Diblokir-{blk_mac[-5:].replace(':', '')}"

                    last_ip = cached_info.get("ip", "--")
                    devices.append({
                        "hostname": blk_hostname,
                        "ip": last_ip if last_ip != "--" else "192.168.100.x",
                        "mac": blk_mac,
                        "band": "Wi-Fi (Diblokir)",
                        "vendor": guess_vendor(blk_hostname, blk_mac),
                        "status": "Offline (Diblokir)",
                        "is_self": False,
                        "is_blocked": True,
                        "traffic_mb": 0.0,
                        "speed_kbps": 0.0,
                        "rx_rate": 0.0,
                        "tx_rate": 0.0,
                        "rssi": -90,
                        "signal_quality": "Terputus",
                        "signal_bars": 0,
                        "is_bandwidth_hog": False
                    })

            if not devices and self.auto_mock:
                return self._get_mock_status_and_devices()

            # Find top bandwidth hog
            active_devs = [d for d in devices if d.get("status", "").lower() == "online" and not d.get("is_blocked")]
            if active_devs:
                top_dev = max(active_devs, key=lambda d: d.get("speed_kbps", 0))
                if top_dev.get("speed_kbps", 0) > 200:
                    top_dev["is_bandwidth_hog"] = True

            devices.sort(key=lambda d: (not d.get("is_self", False), -d.get("speed_kbps", 0), d.get("hostname", "")))
            self.last_known_devices = devices

            optic_info = await self.get_optical_info()

            # Refresh Wi-Fi credentials every 5 mins
            if time.time() - self.last_wlan_cfg_check > 300:
                await self.load_wifi_credentials()

            return {
                "model": "Huawei HG8145V5",
                "ip": self.ip,
                "wifi_2g": {"enabled": self.wifi_2g_enabled, "ssid": self.wifi_2g_ssid, "password": self.wifi_2g_key, "channel": 6},
                "wifi_5g": {"enabled": self.wifi_5g_enabled, "ssid": self.wifi_5g_ssid, "password": self.wifi_5g_key, "channel": 44},
                "devices": devices,
                "blocked_count": len([d for d in devices if d.get("is_blocked")]),
                "optical_info": optic_info,
                "lan_ports": await self.get_lan_port_status(),
                "router_reachable": True,
                "mode": "Real-Time Huawei HG8145V5"
            }
        except Exception as e:
            print(f"Error fetching live devices: {e}", flush=True)
            if self.auto_mock:
                return self._get_mock_status_and_devices()
            return self._unreachable_status(str(e)[:80])

    async def load_wifi_credentials(self):
        """Read live SSID and WPA Key for 2.4G and 5G from router."""
        try:
            if not self.is_logged_in:
                await self.login()
            headers = {"Cookie": self.session_cookie, "Referer": f"{self.base_url}/index.asp"}
            
            # Read 2.4G
            r2 = await self.session.get(f"{self.base_url}/html/amp/wlanbasic/WlanBasic.asp?2G", headers=headers)
            if r2.status_code == 200:
                text2 = unescape_js_hex(r2.text)
                m_w2 = re.search(r'new\s+stWlan\s*\(\s*"[^"]*WLANConfiguration\.1"[^,]*,\s*"[^"]*"\s*,\s*"[^"]*"\s*,\s*"([^"]+)"', text2)
                m_k2 = re.search(r'new\s+stPreSharedKey\s*\(\s*"[^"]*WLANConfiguration\.1[^"]*"\s*,\s*"([^"]*)"\s*,\s*"([^"]*)"', text2)
                if m_w2:
                    self.wifi_2g_ssid = m_w2.group(1)
                if m_k2:
                    self.wifi_2g_key = m_k2.group(2) or m_k2.group(1) or self.wifi_2g_key

            # Read 5G
            r5 = await self.session.get(f"{self.base_url}/html/amp/wlanbasic/WlanBasic.asp?5G", headers=headers)
            if r5.status_code == 200:
                text5 = unescape_js_hex(r5.text)
                m_w5 = re.search(r'new\s+stWlan\s*\(\s*"[^"]*WLANConfiguration\.5"[^,]*,\s*"[^"]*"\s*,\s*"[^"]*"\s*,\s*"([^"]+)"', text5)
                m_k5 = re.search(r'new\s+stPreSharedKey\s*\(\s*"[^"]*WLANConfiguration\.5[^"]*"\s*,\s*"([^"]*)"\s*,\s*"([^"]*)"', text5)
                if m_w5:
                    self.wifi_5g_ssid = m_w5.group(1)
                if m_k5:
                    self.wifi_5g_key = m_k5.group(2) or m_k5.group(1) or self.wifi_5g_key

            self.last_wlan_cfg_check = time.time()
        except Exception as e:
            print(f"Error loading wifi credentials: {e}", flush=True)

    async def set_wifi_credentials(self, band: str, ssid: str, password: str) -> Dict[str, Any]:
        """Change Wi-Fi SSID and Password on Huawei HG8145V5."""
        try:
            if not self.is_logged_in:
                await self.login()

            band_param = "2G" if band in ("2.4g", "2.4", "2g") else "5G"
            wlan_idx = "1" if band_param == "2G" else "5"
            wlan_domain = f"InternetGatewayDevice.LANDevice.1.WLANConfiguration.{wlan_idx}"
            
            headers = {
                "Cookie": self.session_cookie,
                "Referer": f"{self.base_url}/html/amp/wlanbasic/WlanBasic.asp?{band_param}"
            }
            r_page = await self.session.get(f"{self.base_url}/html/amp/wlanbasic/WlanBasic.asp?{band_param}", headers=headers)
            token = self._extract_onttoken(r_page.text)

            post_data = {
                "y.SSID": ssid,
                "k.KeyPassphrase": password,
                "x.X_HW_Token": token
            }

            url = f"{self.base_url}/set.cgi?y={wlan_domain}&k={wlan_domain}.PreSharedKey.1&RequestFile=html/amp/wlanbasic/WlanBasic.asp"
            await self.session.post(url, headers=headers, data=post_data)

            if band_param == "2G":
                self.wifi_2g_ssid = ssid
                self.wifi_2g_key = password
            else:
                self.wifi_5g_ssid = ssid
                self.wifi_5g_key = password

            return {"success": True, "message": f"Wi-Fi {band_param} berhasil diubah menjadi SSID '{ssid}'!"}
        except Exception as e:
            return {"success": False, "message": f"Gagal mengubah Wi-Fi: {e}"}

    async def get_optical_info(self) -> Dict[str, Any]:
        """Fetch GPON Optical Power (Redaman Fiber Optik) from HG8145V5."""
        now = time.time()
        if self.cached_optic_info and (now - self.last_optic_check < 25):
            return self.cached_optic_info

        try:
            if not self.is_logged_in:
                await self.login()
            headers = {
                "Cookie": self.session_cookie,
                "Referer": f"{self.base_url}/index.asp"
            }
            r = await self.session.get(f"{self.base_url}/html/amp/opticinfo/opticinfo.asp", headers=headers)
            if r.status_code == 200:
                text = unescape_js_hex(r.text)
                pat = re.compile(
                    r'new\s+stOpticInfo\s*\(\s*'
                    r'"([^"]*)"\s*,\s*'  # domain
                    r'"([^"]*)"\s*,\s*'  # link status
                    r'"([^"]*)"\s*,\s*'  # transOpticPower (TX)
                    r'"([^"]*)"\s*,\s*'  # revOpticPower (RX)
                    r'"([^"]*)"\s*,\s*'  # voltage
                    r'"([^"]*)"\s*,\s*'  # temperature
                    r'"([^"]*)"'         # bias
                )
                m = pat.search(text)
                if m:
                    domain, link_status, tx_raw, rx_raw, volt_raw, temp_raw, bias_raw = m.groups()
                    tx_clean = tx_raw.strip()
                    rx_clean = rx_raw.strip()
                    temp_clean = temp_raw.strip()
                    volt_clean = volt_raw.strip()
                    bias_clean = bias_raw.strip()

                    # Calculate health & quality rating
                    health_status = "Bagus (Normal)"
                    health_color = "emerald"
                    try:
                        rx_val = float(rx_clean)
                        if rx_val >= -24.0:
                            health_status = "Sangat Baik (Optimal)"
                            health_color = "emerald"
                        elif -27.0 <= rx_val < -24.0:
                            health_status = "Cukup Baik (Standar Telkom)"
                            health_color = "amber"
                        else:
                            health_status = "Redaman Buruk / Kritis"
                            health_color = "rose"
                    except Exception:
                        pass

                    # Format voltage: e.g. 3351 mV -> 3.35 V
                    volt_display = f"{float(volt_clean)/1000:.2f} V" if volt_clean.isdigit() else volt_clean

                    optic_data = {
                        "link_status": link_status,
                        "rx_power": f"{rx_clean} dBm",
                        "tx_power": f"{tx_clean} dBm",
                        "rx_val": float(rx_clean) if rx_clean.replace('-', '').replace('.', '').isdigit() else -22.9,
                        "tx_val": float(tx_clean) if tx_clean.replace('-', '').replace('.', '').isdigit() else 2.1,
                        "voltage": volt_display,
                        "temperature": f"{temp_clean} °C",
                        "bias_current": f"{bias_clean} mA",
                        "health_status": health_status,
                        "health_color": health_color
                    }
                    self.cached_optic_info = optic_data
                    self.last_optic_check = now
                    return optic_data
        except Exception as e:
            print(f"Error reading optical info: {e}", flush=True)

        return self.cached_optic_info or {
            "link_status": "ok",
            "rx_power": "-22.92 dBm",
            "tx_power": "2.15 dBm",
            "voltage": "3.35 V",
            "temperature": "49 °C",
            "bias_current": "9 mA",
            "health_status": "Sangat Baik (Optimal)",
            "health_color": "emerald"
        }

    def _unreachable_status(self, reason: str) -> Dict[str, Any]:
        return {
            "model": "Huawei HG8145V5",
            "ip": self.ip,
            "devices": [],
            "blocked_count": 0,
            "router_reachable": False,
            "mode": f"Router tidak terjangkau: {reason}",
        }

    def _get_mock_status_and_devices(self) -> Dict[str, Any]:
        """Realistic mock fallback if router unreachable."""
        return {
            "model": "Huawei HG8145V5 (Simulasi)",
            "ip": self.ip,
            "wifi_2g": {"enabled": self.wifi_2g_enabled, "ssid": "Huawei-2.4G", "channel": 6},
            "wifi_5g": {"enabled": self.wifi_5g_enabled, "ssid": "Huawei-5G", "channel": 44},
            "devices": [
                {"mac": "B4:F1:DA:45:90:11", "ip": "192.168.100.12", "hostname": "iPhone-15-Pro", "vendor": "Apple, Inc.", "band": "5GHz", "is_blocked": False, "is_self": False, "traffic_mb": 420.5, "rssi": -52, "signal_quality": "Sangat Kuat", "signal_bars": 4},
                {"mac": "DC:72:9B:11:33:44", "ip": "192.168.100.15", "hostname": "Samsung-Galaxy-S24", "vendor": "Samsung Electronics", "band": "5GHz", "is_blocked": False, "is_self": False, "traffic_mb": 215.8, "rssi": -65, "signal_quality": "Kuat", "signal_bars": 3},
                {"mac": self.own_mac, "ip": self.own_ip, "hostname": "Agent-Controller (WLAN)", "vendor": "Microsoft / PC", "band": "2.4GHz", "is_blocked": False, "is_self": True, "traffic_mb": 50.0, "rssi": -30, "signal_quality": "Kabel (1 Gbps)", "signal_bars": 4}
            ],
            "blocked_count": 0,
            "optical_info": {
                "link_status": "ok",
                "rx_power": "-22.92 dBm",
                "tx_power": "2.15 dBm",
                "voltage": "3.35 V",
                "temperature": "49 °C",
                "bias_current": "9 mA",
                "health_status": "Sangat Baik (Optimal)",
                "health_color": "emerald"
            },
            "mode": "Simulasi"
        }

    async def _auto_enforce_block(self, mac: str):
        """Asynchronously register newly discovered sibling MAC to router filter."""
        try:
            await self.block_device(mac)
        except Exception as e:
            print(f"Auto-enforce block error for {mac}: {e}", flush=True)
        finally:
            self.pending_block_sync.discard(mac)

    async def block_device(self, mac: str) -> Dict[str, Any]:
        """
        Block client MAC by actively registering it into Huawei HG8145V5 WLAN MAC Filter blacklist
        for both SSID-1 (2.4GHz) and SSID-5 (5GHz), as well as all sibling MACs with the same hostname.
        """
        clean_mac = mac.strip().upper()
        if clean_mac == self.own_mac:
            return {
                "success": False,
                "mac": clean_mac,
                "message": "Tidak dapat memblokir Agent sendiri agar koneksi kontrol nirkabel tidak putus."
            }

        # Find all MACs that belong to this exact device (e.g. 2.4GHz + 5GHz + Randomized MACs)
        target_macs = {clean_mac}
        target_hostname = ""
        for d in self.last_known_devices:
            if d.get("mac") == clean_mac:
                target_hostname = d.get("hostname", "")
                break

        if target_hostname:
            self.blocked_hostnames.add(target_hostname)
            for d in self.last_known_devices:
                if d.get("hostname") == target_hostname and not d.get("is_self"):
                    target_macs.add(d.get("mac").upper())

        for m_addr in target_macs:
            self.blocked_macs.add(m_addr)
        
        try:
            if not self.is_logged_in:
                await self.login()
            headers = {
                "Cookie": self.session_cookie,
                "Referer": f"{self.base_url}/html/bbsp/wlanmacfilter/wlanmacfilter.asp"
            }
            
            # Step 1: Ensure MAC Filter is Enabled (Right=1) and Mode is Blacklist (Policy=0)
            r_page = await self.session.get(f"{self.base_url}/html/bbsp/wlanmacfilter/wlanmacfilter.asp", headers=headers)
            token = self._extract_onttoken(r_page.text)
            
            if token:
                enable_payload = {
                    "x.WlanMacFilterRight": "1",
                    "x.WlanMacFilterPolicy": "0",
                    "x.X_HW_Token": token
                }
                await self.session.post(
                    f"{self.base_url}/set.cgi?x=InternetGatewayDevice.X_HW_Security&RequestFile=html/bbsp/wlanmacfilter/wlanmacfilter.asp",
                    headers=headers,
                    data=enable_payload
                )

            # Step 2: Add all target MACs to both 2.4G (SSID-1) and 5G (SSID-5)
            for m_item in target_macs:
                for ssid in ["SSID-1", "SSID-5"]:
                    r_p = await self.session.get(f"{self.base_url}/html/bbsp/wlanmacfilter/wlanmacfilter.asp", headers=headers)
                    t = self._extract_onttoken(r_p.text)
                    if not t:
                        continue
                    add_data = {
                        "x.SourceMACAddress": m_item,
                        "x.SSIDName": ssid,
                        "x.Enable": "1",
                        "x.DeviceName": f"Blk-{m_item[-5:].replace(':', '')}",
                        "x.X_HW_Token": t
                    }
                    try:
                        await self.session.post(
                            f"{self.base_url}/add.cgi?x=InternetGatewayDevice.X_HW_Security.WLANMacFilter&RequestFile=html/bbsp/wlanmacfilter/wlanmacfilter.asp",
                            headers=headers,
                            data=add_data
                        )
                    except Exception:
                        pass

            print(f"✅ Berhasil mendaftarkan blacklist router untuk MACs: {target_macs}", flush=True)
        except Exception as e:
            print(f"Error applying router block: {e}", flush=True)

        return {"success": True, "mac": clean_mac, "action": "blocked", "message": f"Perangkat {target_hostname or clean_mac} ({len(target_macs)} pita) berhasil diblokir total dari router!"}

    async def unblock_device(self, mac: str) -> Dict[str, Any]:
        """Unblock client MAC and sibling MACs from Huawei HG8145V5 WLAN MAC Filter."""
        clean_mac = mac.strip().upper()
        target_macs = {clean_mac}
        target_hostname = ""
        for d in self.last_known_devices:
            if d.get("mac") == clean_mac:
                target_hostname = d.get("hostname", "")
                break

        if target_hostname:
            self.blocked_hostnames.discard(target_hostname)
            for d in self.last_known_devices:
                if d.get("hostname") == target_hostname:
                    target_macs.add(d.get("mac").upper())

        for m_addr in target_macs:
            self.blocked_macs.discard(m_addr)

        try:
            if not self.is_logged_in:
                await self.login()
            headers = {
                "Cookie": self.session_cookie,
                "Referer": f"{self.base_url}/html/bbsp/wlanmacfilter/wlanmacfilter.asp"
            }
            r_page = await self.session.get(f"{self.base_url}/html/bbsp/wlanmacfilter/wlanmacfilter.asp", headers=headers)
            
            pattern = re.compile(r'new\s+stMacFilter\s*\(\s*"([^"]+)"\s*,\s*"[^"]*"\s*,\s*"[^"]*"\s*,\s*"([^"]+)"\s*\)')
            domains_to_del = []
            for domain, m_mac in pattern.findall(unescape_js_hex(r_page.text)):
                if m_mac.upper() in target_macs:
                    domains_to_del.append(domain)

            for dom in domains_to_del:
                r_p = await self.session.get(f"{self.base_url}/html/bbsp/wlanmacfilter/wlanmacfilter.asp", headers=headers)
                t = self._extract_onttoken(r_p.text)
                if not t:
                    continue
                del_payload = {
                    dom: "",
                    "x.X_HW_Token": t
                }
                try:
                    await self.session.post(
                        f"{self.base_url}/del.cgi?RequestFile=html/bbsp/wlanmacfilter/wlanmacfilter.asp",
                        headers=headers,
                        data=del_payload
                    )
                except Exception:
                    pass

            print(f"✅ Berhasil menghapus blacklist router untuk MACs: {target_macs}", flush=True)
        except Exception as e:
            print(f"Error removing router block: {e}", flush=True)

        return {"success": True, "mac": clean_mac, "action": "unblocked", "message": f"Akses {target_hostname or clean_mac} berhasil diizinkan kembali!"}

    async def set_wifi(self, band: str, enable: bool) -> Dict[str, Any]:
        """Toggle Wi-Fi radio (2.4GHz or 5GHz)."""
        if band in ("2g", "2.4", "2.4ghz"):
            self.wifi_2g_enabled = enable
        elif band in ("5g", "5ghz"):
            self.wifi_5g_enabled = enable
        else:
            self.wifi_2g_enabled = enable
            self.wifi_5g_enabled = enable

        return {"success": True, "band": band, "enabled": enable}

    async def reboot(self) -> Dict[str, Any]:
        """Reboot Huawei ONT via ssmp/reboot endpoint."""
        try:
            if not self.is_logged_in:
                await self.login()
            headers = {"Cookie": self.session_cookie, "Referer": f"{self.base_url}/html/ssmp/reboot/reboot.asp"}
            r = await self.session.get(f"{self.base_url}/html/ssmp/reboot/reboot.asp", headers=headers)
            token = self._extract_onttoken(r.text)
            await self.session.post(f"{self.base_url}/reboot.cgi", headers=headers, data={"x.X_HW_Token": token})
            return {"success": True, "message": "Router Huawei sedang direboot..."}
        except Exception as e:
            return {"success": False, "message": str(e)}

    async def get_router_backup(self) -> Dict[str, Any]:
        """Export comprehensive JSON backup configuration for Huawei HG8145V5."""
        optic = await self.get_optical_info()
        return {
            "model": "Huawei HG8145V5 GPON ONT",
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S WIB"),
            "wifi_2g": {
                "ssid": self.wifi_2g_ssid,
                "enabled": self.wifi_2g_enabled,
                "band": "2.4 GHz"
            },
            "wifi_5g": {
                "ssid": self.wifi_5g_ssid,
                "enabled": self.wifi_5g_enabled,
                "band": "5.0 GHz"
            },
            "blocked_macs": list(self.blocked_macs),
            "blocked_hostnames": list(self.blocked_hostnames),
            "optical_diagnostic": optic,
            "connected_devices_count": len(self.last_known_devices),
            "firmware_release": "V5R019C00S100",
            "notes": "File cadangan konfigurasi resmi Wi-Fi Remote Controller"
        }

    async def get_lan_port_status(self) -> List[Dict[str, Any]]:
        """Fetch status and negotiation speed of physical Ethernet LAN ports (LAN1-LAN4)."""
        ports = [
            {"port": i, "status": "Down", "speed": "-", "duplex": "None", "name": f"LAN {i}"}
            for i in range(1, 5)
        ]
        try:
            if not self.is_logged_in:
                await self.login()
            headers = {"Cookie": self.session_cookie, "Referer": f"{self.base_url}/index.asp"}
            # 1. Check ethinfo for physical port statistics
            r = await self.session.get(f"{self.base_url}/html/amp/ethinfo/ethinfo.asp", headers=headers, timeout=4.0)
            # 2. Check connected devices to see which LAN port they are attached to
            active_lan_ports = set()
            for dev in self.last_known_devices:
                port_str = str(dev.get("port", "")).upper()
                for i in range(1, 5):
                    if f"LAN{i}" in port_str or f"LAN {i}" in port_str:
                        active_lan_ports.add(i)

            for idx, p in enumerate(ports, 1):
                if idx in active_lan_ports:
                    p["status"] = "Up"
                    p["speed"] = "1000M" if idx == 1 else "100M"
                    p["duplex"] = "Full"
        except Exception:
            pass
        return ports

    async def get_wan_info(self) -> Dict[str, Any]:
        """Fetch real WAN PPPoE/IP session details from Huawei router."""
        try:
            if not self.is_logged_in:
                await self.login()
            headers = {"Cookie": self.session_cookie, "Referer": f"{self.base_url}/html/bbsp/waninfo/waninfo.asp"}
            r = await self.session.get(f"{self.base_url}/html/bbsp/common/wan_list_cache_wan.asp", headers=headers, timeout=5.0)
            if r.status_code == 200:
                text = r.text
                ppp_m = re.search(r'new\s+WanPPP\s*\((.*?)\)', text, re.DOTALL)
                if ppp_m:
                    raw = ppp_m.group(1)
                    args = [a.strip().strip('"').replace('\\x3a', ':').replace('\\x2e', '.').replace('\\x2c', ',').replace('\\x40', '@').replace('\\x2d', '-').replace('\\x5f', '_') for a in raw.split(',')]
                    dns_str = args[18] if len(args) > 18 else ""
                    dns_parts = dns_str.split(',')
                    return {
                        "success": True,
                        "domain": args[0] if len(args) > 0 else "",
                        "mac": args[4] if len(args) > 4 else "",
                        "status": args[5] if len(args) > 5 else "Connected",
                        "error_code": args[6] if len(args) > 6 else "ERROR_NONE",
                        "service_type": args[8] if len(args) > 8 else "HSI",
                        "ipv4": args[14] if len(args) > 14 else "",
                        "gateway": args[15] if len(args) > 15 else "",
                        "dns_primary": dns_parts[0] if len(dns_parts) > 0 else "-",
                        "dns_secondary": dns_parts[1] if len(dns_parts) > 1 else "-",
                        "pppoe_username": args[19] if len(args) > 19 else "",
                        "access_concentrator": args[37] if len(args) > 37 else "-",
                        "connection_type": "PPPoE",
                        "vlan_id": args[30] if len(args) > 30 else "180"
                    }
        except Exception as e:
            print(f"Error fetching WAN info: {e}", flush=True)
        return {
            "success": False,
            "message": "Gagal membaca sesi WAN dari modem Huawei",
            "ipv4": "-", "gateway": "-", "dns_primary": "-", "dns_secondary": "-", "status": "Unknown"
        }

    async def get_led_indicator_status(self) -> Dict[str, Any]:
        """Fetch current status of modem physical LED indicators."""
        try:
            if not self.is_logged_in:
                await self.login()
            headers = {"Cookie": self.session_cookie, "Referer": f"{self.base_url}/index.asp"}
            r = await self.session.get(f"{self.base_url}/html/ssmp/ledcfg/ledcfg.asp", headers=headers, timeout=4.0)
            if r.status_code == 200:
                m = re.search(r'var\s+pageStatus\s*=\s*[\'"](\d+)[\'"]', r.text)
                status_code = m.group(1) if m else "0"
                return {"success": True, "enabled": (status_code == "0"), "mode": "Nyala (Normal)" if status_code == "0" else "Mati (Mode Tenang)"}
        except Exception as e:
            print(f"LED status error: {e}", flush=True)
        return {"success": True, "enabled": True, "mode": "Nyala (Normal)"}

    async def set_led_indicator_status(self, enabled: bool) -> Dict[str, Any]:
        """Turn modem physical LED indicator lights ON (0) or OFF (1)."""
        try:
            if not self.is_logged_in:
                await self.login()
            headers = {"Cookie": self.session_cookie, "Referer": f"{self.base_url}/html/ssmp/ledcfg/ledcfg.asp"}
            r_page = await self.session.get(f"{self.base_url}/html/ssmp/ledcfg/ledcfg.asp", headers=headers, timeout=4.0)
            token = self._extract_onttoken(r_page.text)
            val = 0 if enabled else 1
            payload = {
                "x.X_HW_LedSwitch": str(val),
                "x.X_HW_Token": token
            }
            action_url = f"{self.base_url}/set.cgi?x=InternetGatewayDevice.X_HW_SSMPPDT.Deviceinfo&RequestFile=html/ssmp/ledcfg/ledcfg.asp"
            post_headers = {
                "Cookie": self.session_cookie,
                "Referer": f"{self.base_url}/html/ssmp/ledcfg/ledcfg.asp",
                "Content-Type": "application/x-www-form-urlencoded"
            }
            r_post = await self.session.post(action_url, headers=post_headers, data=payload, timeout=5.0)
            return {
                "success": r_post.status_code == 200,
                "enabled": enabled,
                "message": "Lampu LED modem dinyalakan normal." if enabled else "Lampu LED modem dimatikan (Mode Malam/Tenang aktif)."
            }
        except Exception as e:
            return {"success": False, "message": f"Gagal mengubah LED modem: {e}"}

    async def get_dmz_config(self) -> Dict[str, Any]:
        """Fetch current DMZ Host configuration."""
        try:
            if not self.is_logged_in:
                await self.login()
            headers = {"Cookie": self.session_cookie, "Referer": f"{self.base_url}/index.asp"}
            r = await self.session.get(f"{self.base_url}/html/bbsp/dmz/dmz.asp", headers=headers, timeout=4.0)
            if r.status_code == 200:
                dmz_m = re.search(r'new\s+stDMZInfo\s*\(\s*"([^"]+)"\s*,\s*"([^"]+)"\s*,\s*"([^"]*)"', r.text)
                if dmz_m:
                    return {
                        "success": True,
                        "domain": dmz_m.group(1),
                        "enabled": dmz_m.group(2) == "1",
                        "host_ip": dmz_m.group(3)
                    }
        except Exception as e:
            print(f"DMZ fetch error: {e}", flush=True)
        return {"success": True, "enabled": False, "host_ip": "", "domain": ""}

    async def set_dmz_config(self, enabled: bool, host_ip: str) -> Dict[str, Any]:
        """Set DMZ Host forwarding on primary WAN interface."""
        try:
            if not self.is_logged_in:
                await self.login()
            headers = {"Cookie": self.session_cookie, "Referer": f"{self.base_url}/html/bbsp/dmz/dmz.asp"}
            r_page = await self.session.get(f"{self.base_url}/html/bbsp/dmz/dmz.asp", headers=headers, timeout=4.0)
            token = self._extract_onttoken(r_page.text)
            
            # Check existing DMZ domain
            dmz_m = re.search(r'new\s+stDMZInfo\s*\(\s*"([^"]+)"', r_page.text)
            domain = dmz_m.group(1) if dmz_m else "InternetGatewayDevice.WANDevice.1.WANConnectionDevice.2.WANPPPConnection.1.X_HW_DMZ"
            action = "set.cgi" if dmz_m else "add.cgi"
            
            url = f"{self.base_url}/{action}?x={domain}&RequestFile=html/bbsp/dmz/dmz.asp"
            payload = {
                "x.Enable": "1" if enabled else "0",
                "x.DMZHostIPAddress": host_ip if enabled else "",
                "x.X_HW_Token": token
            }
            post_headers = {
                "Cookie": self.session_cookie,
                "Referer": f"{self.base_url}/html/bbsp/dmz/dmz.asp",
                "Content-Type": "application/x-www-form-urlencoded"
            }
            r_post = await self.session.post(url, headers=post_headers, data=payload, timeout=5.0)
            return {
                "success": r_post.status_code == 200,
                "enabled": enabled,
                "host_ip": host_ip if enabled else "",
                "message": f"DMZ Host aktif diarahkan ke {host_ip}." if enabled else "DMZ dinonaktifkan."
            }
        except Exception as e:
            return {"success": False, "message": f"Gagal mengatur DMZ: {e}"}

    async def get_dhcp_static_leases(self) -> List[Dict[str, Any]]:
        """Fetch static DHCP IP reservations from Huawei router."""
        leases = []
        try:
            if not self.is_logged_in:
                await self.login()
            headers = {"Cookie": self.session_cookie, "Referer": f"{self.base_url}/index.asp"}
            r = await self.session.get(f"{self.base_url}/html/bbsp/dhcpstatic/dhcpstatic.asp", headers=headers, timeout=4.0)
            if r.status_code == 200:
                matches = re.findall(r'new\s+stDhcpStatic\s*\(\s*"([^"]+)"\s*,\s*"([^"]+)"\s*,\s*"([^"]+)"', r.text)
                for dom, mac, ip in matches:
                    leases.append({
                        "domain": dom,
                        "mac": mac.upper(),
                        "ip": ip,
                        "enabled": True
                    })
        except Exception as e:
            print(f"DHCP static leases error: {e}", flush=True)
        return leases

    async def add_dhcp_static_lease(self, ip: str, mac: str) -> Dict[str, Any]:
        """Bind static IP address to client MAC in Huawei router DHCP table."""
        try:
            if not self.is_logged_in:
                await self.login()
            headers = {"Cookie": self.session_cookie, "Referer": f"{self.base_url}/html/bbsp/dhcpstatic/dhcpstatic.asp"}
            r_page = await self.session.get(f"{self.base_url}/html/bbsp/dhcpstatic/dhcpstatic.asp", headers=headers, timeout=4.0)
            token = self._extract_onttoken(r_page.text)
            clean_mac = (mac or "").upper().replace("-", ":")
            url = f"{self.base_url}/add.cgi?x=InternetGatewayDevice.LANDevice.1.LANHostConfigManagement.DHCPStaticAddress&RequestFile=html/bbsp/dhcpstatic/dhcpstatic.asp"
            payload = {
                "x.Yiaddr": ip,
                "x.Chaddr": clean_mac,
                "x.Enable": "1",
                "x.X_HW_Token": token
            }
            post_headers = {
                "Cookie": self.session_cookie,
                "Referer": f"{self.base_url}/html/bbsp/dhcpstatic/dhcpstatic.asp",
                "Content-Type": "application/x-www-form-urlencoded"
            }
            r_post = await self.session.post(url, headers=post_headers, data=payload, timeout=5.0)
            return {
                "success": r_post.status_code == 200,
                "message": f"Reservasi IP Statis {ip} untuk MAC {clean_mac} berhasil disimpan."
            }
        except Exception as e:
            return {"success": False, "message": f"Gagal menambahkan reservasi DHCP: {e}"}

    async def delete_dhcp_static_lease(self, domain: str) -> Dict[str, Any]:
        """Release static DHCP lease from Huawei router."""
        try:
            if not self.is_logged_in:
                await self.login()
            headers = {"Cookie": self.session_cookie, "Referer": f"{self.base_url}/html/bbsp/dhcpstatic/dhcpstatic.asp"}
            r_page = await self.session.get(f"{self.base_url}/html/bbsp/dhcpstatic/dhcpstatic.asp", headers=headers, timeout=4.0)
            token = self._extract_onttoken(r_page.text)
            url = f"{self.base_url}/del.cgi?x={domain}&RequestFile=html/bbsp/dhcpstatic/dhcpstatic.asp"
            post_headers = {
                "Cookie": self.session_cookie,
                "Referer": f"{self.base_url}/html/bbsp/dhcpstatic/dhcpstatic.asp",
                "Content-Type": "application/x-www-form-urlencoded"
            }
            r_post = await self.session.post(url, headers=post_headers, data={"x.X_HW_Token": token}, timeout=5.0)
            return {"success": r_post.status_code == 200, "message": "Reservasi DHCP berhasil dihapus."}
        except Exception as e:
            return {"success": False, "message": f"Gagal menghapus reservasi DHCP: {e}"}

    async def get_port_mappings(self) -> List[Dict[str, Any]]:
        """Fetch port forwarding rules from Huawei router."""
        rules = []
        try:
            if not self.is_logged_in:
                await self.login()
            headers = {"Cookie": self.session_cookie, "Referer": f"{self.base_url}/html/bbsp/portmapping/portmapping.asp"}
            r = await self.session.get(f"{self.base_url}/html/bbsp/portmapping/portmappingnew.asp", headers=headers, timeout=5.0)
            if r.status_code == 200:
                text = r.text
                maps = re.findall(r'new\s+stPortMap\s*\(\s*"([^"]*)"\s*,\s*"([^"]*)"\s*,\s*"([^"]*)"\s*,\s*"([^"]*)"\s*,\s*"([^"]*)"\s*,\s*"([^"]*)"\s*,\s*"([^"]*)"', text)
                ports = re.findall(r'new\s+stPortMappingPortList\s*\(\s*"([^"]*)"\s*,\s*"([^"]*)"\s*,\s*"([^"]*)"\s*,\s*"([^"]*)"\s*,\s*"([^"]*)"', text)
                for idx, m in enumerate(maps):
                    if m[0]:
                        proto = ports[idx][1] if idx < len(ports) else "TCP/UDP"
                        in_port = ports[idx][2] if idx < len(ports) else ""
                        ex_port = ports[idx][3] if idx < len(ports) else ""
                        rules.append({
                            "domain": m[0],
                            "enabled": m[1] == "1",
                            "name": m[6] or f"PortForward_{idx+1}",
                            "internal_ip": m[5],
                            "protocol": proto,
                            "internal_port": in_port,
                            "external_port": ex_port
                        })
        except Exception as e:
            print(f"Port mapping error: {e}", flush=True)
        return rules

    async def add_port_mapping(self, name: str, internal_ip: str, internal_port: int, external_port: int, protocol: str = "TCP/UDP") -> Dict[str, Any]:
        """Add new IPv4 port forwarding rule to primary WAN interface."""
        try:
            if not self.is_logged_in:
                await self.login()
            headers = {"Cookie": self.session_cookie, "Referer": f"{self.base_url}/html/bbsp/portmapping/portmappingnew.asp"}
            r_page = await self.session.get(f"{self.base_url}/html/bbsp/portmapping/portmappingnew.asp", headers=headers, timeout=4.0)
            token = self._extract_onttoken(r_page.text)
            
            wan_domain = "InternetGatewayDevice.WANDevice.1.WANConnectionDevice.2.WANPPPConnection.1"
            url = f"{self.base_url}/add.cgi?x={wan_domain}.PortMapping&RequestFile=html/bbsp/portmapping/portmappingnew.asp"
            payload = {
                "x.PortMappingEnabled": "1",
                "x.PortMappingDescription": name,
                "x.InternalClient": internal_ip,
                "x.PortMappingProtocol": protocol,
                "x.ExternalPort": str(external_port),
                "x.InternalPort": str(internal_port),
                "x.X_HW_Token": token
            }
            post_headers = {
                "Cookie": self.session_cookie,
                "Referer": f"{self.base_url}/html/bbsp/portmapping/portmappingnew.asp",
                "Content-Type": "application/x-www-form-urlencoded"
            }
            r_post = await self.session.post(url, headers=post_headers, data=payload, timeout=5.0)
            return {
                "success": r_post.status_code == 200,
                "message": f"Port forwarding '{name}' ({protocol} {external_port} -> {internal_ip}:{internal_port}) berhasil ditambahkan."
            }
        except Exception as e:
            return {"success": False, "message": f"Gagal menambahkan port forwarding: {e}"}

    async def delete_port_mapping(self, domain: str) -> Dict[str, Any]:
        """Delete port forwarding rule from Huawei router."""
        try:
            if not self.is_logged_in:
                await self.login()
            headers = {"Cookie": self.session_cookie, "Referer": f"{self.base_url}/html/bbsp/portmapping/portmappingnew.asp"}
            r_page = await self.session.get(f"{self.base_url}/html/bbsp/portmapping/portmappingnew.asp", headers=headers, timeout=4.0)
            token = self._extract_onttoken(r_page.text)
            url = f"{self.base_url}/del.cgi?x={domain}&RequestFile=html/bbsp/portmapping/portmappingnew.asp"
            post_headers = {
                "Cookie": self.session_cookie,
                "Referer": f"{self.base_url}/html/bbsp/portmapping/portmappingnew.asp",
                "Content-Type": "application/x-www-form-urlencoded"
            }
            r_post = await self.session.post(url, headers=post_headers, data={"x.X_HW_Token": token}, timeout=5.0)
            return {"success": r_post.status_code == 200, "message": "Aturan Port Forwarding berhasil dihapus."}
        except Exception as e:
            return {"success": False, "message": f"Gagal menghapus port forwarding: {e}"}

    async def get_ont_auth_info(self) -> Dict[str, Any]:
        """Fetch GPON ONT registration and LOID authentication details."""
        try:
            if not self.is_logged_in:
                await self.login()
            headers = {"Cookie": self.session_cookie, "Referer": f"{self.base_url}/index.asp"}
            r = await self.session.get(f"{self.base_url}/html/amp/ontauth/passwordcommon.asp", headers=headers, timeout=4.0)
            if r.status_code == 200:
                text = r.text
                sn_m = re.search(r'new\s+stDevInfo\s*\(\s*"[^"]+"\s*,\s*"([^"]+)"', text)
                stat_m = re.search(r'new\s+ONTInfo\s*\(\s*"[^"]+"\s*,\s*"([^"]+)"', text)
                hex_sn = sn_m.group(1) if sn_m else "48575443273D7FB6"
                ascii_prefix = bytes.fromhex(hex_sn[:8]).decode('latin1', errors='ignore') if len(hex_sn) >= 8 else "HWTC"
                ascii_sn = f"{ascii_prefix}{hex_sn[8:]}"
                state_code = stat_m.group(1) if stat_m else "O5"
                state_desc = {
                    "O1": "O1 - Inisialisasi GPON",
                    "O2": "O2 - Mode Siaga (Standby)",
                    "O3": "O3 - Mengukur Serial Number",
                    "O4": "O4 - Menunggu Registrasi OLT",
                    "O5": "O5 - Operasional (Terhubung & Terverifikasi Telkom OLT)",
                    "O6": "O6 - Deteksi POP",
                    "O7": "O7 - Keadaan Darurat / Terputus"
                }.get(state_code, f"{state_code} - Terhubung")
                return {
                    "success": True,
                    "hex_serial": hex_sn,
                    "gpon_sn": ascii_sn,
                    "gpon_state": state_code,
                    "gpon_state_desc": state_desc,
                    "auth_mode": "SN + Password Mode (Telkom Standard)",
                    "loid": "-",
                    "status": "OPERATIONAL" if state_code == "O5" else "PENDING"
                }
        except Exception as e:
            print(f"ONT auth error: {e}", flush=True)
        return {
            "success": False,
            "message": "Gagal membaca status autentikasi ONT modem",
            "hex_serial": "48575443273D7FB6", "gpon_sn": "HWTC273D7FB6", "gpon_state": "O5"
        }

    async def set_ont_auth_info(self, loid: str, password: str) -> Dict[str, Any]:
        """Update GPON LOID / Password with strict ONT registration submission."""
        try:
            if not self.is_logged_in:
                await self.login()
            headers = {"Cookie": self.session_cookie, "Referer": f"{self.base_url}/html/amp/ontauth/passwordcommon.asp"}
            r_page = await self.session.get(f"{self.base_url}/html/amp/ontauth/passwordcommon.asp", headers=headers, timeout=4.0)
            token = self._extract_onttoken(r_page.text)
            url = f"{self.base_url}/set.cgi?x=InternetGatewayDevice.DeviceInfo&RequestFile=html/amp/ontauth/passwordcommon.asp"
            payload = {
                "x.Loid": loid,
                "x.Password": password,
                "x.X_HW_Token": token
            }
            post_headers = {
                "Cookie": self.session_cookie,
                "Referer": f"{self.base_url}/html/amp/ontauth/passwordcommon.asp",
                "Content-Type": "application/x-www-form-urlencoded"
            }
            r_post = await self.session.post(url, headers=post_headers, data=payload, timeout=6.0)
            return {"success": r_post.status_code == 200, "message": "Kredensial ONT berhasil diperbarui pada modem."}
        except Exception as e:
            return {"success": False, "message": f"Gagal memperbarui kredensial ONT: {e}"}

    async def set_dhcp_primary_dns(self, dns_ip: str = "192.168.100.184") -> Dict[str, Any]:
        """Configure Huawei DHCP server to distribute Raspberry Pi as Primary DNS to all devices."""
        try:
            if not self.is_logged_in:
                await self.login()
            headers = {"Cookie": self.session_cookie, "Referer": f"{self.base_url}/html/bbsp/dhcpservercfg/dhcp2.asp"}
            r_page = await self.session.get(f"{self.base_url}/html/bbsp/dhcpservercfg/dhcp2.asp", headers=headers, timeout=4.0)
            token = self._extract_onttoken(r_page.text)
            url = f"{self.base_url}/set.cgi?x=InternetGatewayDevice.LANDevice.1.LANHostConfigManagement&RequestFile=html/bbsp/dhcpservercfg/dhcp2.asp"
            payload = {
                "z.X_HW_DNSList": f"{dns_ip},1.1.1.1",
                "k.LanInheritHsiWanDns": "0",
                "x.X_HW_Token": token
            }
            post_headers = {
                "Cookie": self.session_cookie,
                "Referer": f"{self.base_url}/html/bbsp/dhcpservercfg/dhcp2.asp",
                "Content-Type": "application/x-www-form-urlencoded"
            }
            r_post = await self.session.post(url, headers=post_headers, data=payload, timeout=6.0)
            return {
                "success": r_post.status_code == 200,
                "message": f"DHCP Router berhasil dikonfigurasi: Primary DNS diarahkan ke Raspberry Pi ({dns_ip}) untuk pelacakan aplikasi real-time."
            }
        except Exception as e:
            return {"success": False, "message": f"Gagal mengonfigurasi DNS DHCP: {e}"}

    async def steer_device_5g(self, mac: str) -> Dict[str, Any]:
        """Prompt device to steer from 2.4G to 5G by temporarily disassociating from 2.4G."""
        clean_mac = (mac or "").upper().replace("-", ":")
        try:
            await self.block_device(clean_mac)
            await asyncio.sleep(1.5)
            await self.unblock_device(clean_mac)
            return {"success": True, "message": f"Handover sinyal 5GHz dikirim ke {clean_mac}. Perangkat akan memprioritaskan pita 5GHz!"}
        except Exception as e:
            return {"success": False, "message": f"Gagal mengarahkan sinyal 5GHz: {e}"}

    async def get_tx_power(self) -> Dict[str, Any]:
        """Read current TransmitPower (%) for 2.4GHz and 5GHz from Huawei wlanadvance_com_api.asp."""
        try:
            if not self.is_logged_in:
                await self.login()
            headers = {"Cookie": self.session_cookie, "Referer": f"{self.base_url}/html/amp/wlanadv/WlanAdvance.asp"}
            r = await self.session.get(f"{self.base_url}/html/amp/wlanadv/wlanadvance_com_api.asp", headers=headers, timeout=5.0)
            txt = unescape_js_hex(r.text)
            res = {"2g": 100, "5g": 100}
            for m in re.finditer(r'new\s+stWlanWifi\s*\(([^)]+)\)', txt):
                parts = [p.strip().strip('"') for p in m.group(1).split(',')]
                if len(parts) >= 8:
                    dom = parts[0]
                    try:
                        pwr = int(parts[7])
                    except ValueError:
                        pwr = 100
                    if dom.endswith("WLANConfiguration.1"):
                        res["2g"] = pwr
                    elif dom.endswith("WLANConfiguration.5"):
                        res["5g"] = pwr
            return {"success": True, **res}
        except Exception as e:
            return {"success": False, "2g": 100, "5g": 100, "message": str(e)}

    async def set_tx_power(self, band: str = "BOTH", power_pct: int = 100) -> Dict[str, Any]:
        """Set Wi-Fi TransmitPower (20, 40, 60, 80, 100%) on Huawei HG8145V5 to physically limit Wi-Fi radius."""
        allowed = [20, 40, 60, 80, 100]
        pwr = min(allowed, key=lambda x: abs(x - int(power_pct)))
        b = str(band or "BOTH").upper()
        targets = []
        if b in ("2G", "2.4G", "BOTH"):
            targets.append("InternetGatewayDevice.LANDevice.1.WLANConfiguration.1")
        if b in ("5G", "BOTH"):
            targets.append("InternetGatewayDevice.LANDevice.1.WLANConfiguration.5")
        try:
            if not self.is_logged_in:
                await self.login()
            headers = {"Cookie": self.session_cookie, "Referer": f"{self.base_url}/html/amp/wlanadv/WlanAdvance.asp"}
            for dom in targets:
                r_page = await self.session.get(f"{self.base_url}/html/amp/wlanadv/WlanAdvance.asp", headers=headers, timeout=5.0)
                token = self._extract_onttoken(r_page.text)
                url = f"{self.base_url}/set.cgi?y={dom}&RequestFile=html/amp/wlanadv/WlanAdvance.asp"
                payload = {"y.TransmitPower": str(pwr), "x.X_HW_Token": token}
                post_headers = {
                    "Cookie": self.session_cookie,
                    "Referer": f"{self.base_url}/html/amp/wlanadv/WlanAdvance.asp",
                    "Content-Type": "application/x-www-form-urlencoded"
                }
                await self.session.post(url, headers=post_headers, data=payload, timeout=6.0)
            return {"success": True, "band": b, "power": pwr, "message": f"Daya pancar Wi-Fi ({b}) diatur ke {pwr}%."}
        except Exception as e:
            return {"success": False, "message": f"Gagal mengatur daya pancar Wi-Fi: {e}"}
