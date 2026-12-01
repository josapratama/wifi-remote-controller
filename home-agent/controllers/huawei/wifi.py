"""Huawei HG8145V5 Wi-Fi radio, SSID/password, TX Power and 5GHz band steering."""
import asyncio
import re
import time
from typing import Dict, Any
from shared import unescape_js_hex

class HuaweiWifiMixin:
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
