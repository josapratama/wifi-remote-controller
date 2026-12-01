"""Huawei HG8145V5 authentication, CSRF extraction, connection and reboot."""
import os
import re
import socket
import base64
from typing import Dict, Any

class HuaweiAuthMixin:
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

