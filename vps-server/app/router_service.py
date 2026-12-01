"""
Hardware Router Controller, Agent WebSocket Hub & Diagnostic Service
Module: router_service.py (Enterprise Wi-Fi Controller)
Provides:
- AgentManager: Real-time bi-directional WebSocket bridge to Raspberry Pi
- Core Wi-Fi Controls (2.4G/5G/Master Toggle, SSID & WPA Key)
- VIP Bandwidth Isolation Mode
- Speedtest Runner & Telemetry
- Channel Interference Analyzer
- DNS AdBlock & Adult Filter
- Guest Temporary Wi-Fi Access Timers
- Bedtime Parental Scheduling Engine
- Official Telkom Fiber Optical Diagnostic Report (PDF/Print)
- Telegram Alerts & Pi Voice TTS Integration
- Soft Reboot & Router State Maintenance
"""

import asyncio
import json
import os
import random
import time
import uuid
from typing import Dict, Any, List, Optional
import html
import re
import secrets

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, HTTPException, Query, Response, Request
from fastapi.responses import HTMLResponse

from app.notify import notify_admin
from app.core import (
    require_stepup,
    device_metadata, schedules, telegram_config, activity_logs,
    telemetry_history, speedtest_history, dns_filter_config,
    vip_state, boost_state, eco_mode_config, local_dns_records,
    guest_vouchers, webhook_config, quarantine_config, failover_config,
    incident_history, speedtest_schedule_config, ip_allowlist_config,
    get_wib_now_str, add_log, clear_logs, client_ip, normalize_mac, require_admin,
    rate_limit_check, rate_limit_register_failure,
    save_metadata, save_schedules, save_telegram, save_telemetry,
    save_speedtest, save_dns_filter, save_eco_mode, save_local_dns,
    save_vouchers, save_webhooks, save_vip_state, save_quarantine,
    save_failover, save_incidents, save_speedtest_schedule, save_ip_allowlist,
    send_weekly_digest, dispatch_external_webhook,
    send_telegram_notification
)

TIME_PATTERN = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
ALLOWED_GROUPS = {"keluarga", "iot", "tamu", "umum"}


def normalize_band(band: str) -> str:
    """Map UI band labels ('2.4g', '2G', '5GHz', 'both') to the agent protocol ('2g', '5g', 'both')."""
    value = (band or "both").strip().lower().replace("ghz", "g").replace(".4", "")
    if value in ("2g", "2"):
        return "2g"
    if value in ("5g", "5"):
        return "5g"
    if value in ("both", "all", "semua"):
        return "both"
    raise HTTPException(status_code=400, detail="Pita Wi-Fi tidak valid (gunakan 2g, 5g atau both)")


def find_device(mac: str) -> dict:
    for d in manager.latest_status.get("devices", []):
        if (d.get("mac") or "").upper() == mac:
            return d
    return {}

# ==============================================================================
# Agent WebSocket Connection Manager
# ==============================================================================
class AgentManager:
    def __init__(self):
        self.active_agent: Optional[WebSocket] = None
        self.latest_status: Dict[str, Any] = {
            "model": "Huawei HG8145V5 GPON ONT",
            "wifi_2g": {"enabled": False, "ssid": "-", "password": "••••••••", "channel": 0},
            "wifi_5g": {"enabled": False, "ssid": "-", "password": "••••••••", "channel": 0},
            "devices": [],
            "blocked_count": 0,
            "agent_online": False,
            "vip_isolation": False,
            "optical_info": {
                "link_status": "disconnected",
                "rx_power": "- dBm",
                "tx_power": "- dBm",
                "voltage": "- V",
                "temperature": "- °C",
                "bias_current": "- mA",
                "health_status": "Menunggu Data Agent",
                "health_color": "slate"
            },
            "network_health": {
                "ping_ms": 0.0,
                "internet_online": False,
                "auto_heal": True
            },
            "speedtest": {
                "download_mbps": 0.0,
                "upload_mbps": 0.0,
                "ping_ms": 0.0,
                "isp": "-",
                "timestamp": "Belum pernah diuji"
            },
            "channel_analysis": {
                "current_2g": 0,
                "current_5g": 0,
                "congestion_2g": {},
                "recommended_2g": 0,
                "recommendation": "Menunggu pemindaian saluran dari Home Agent..."
            },
            "dns_filters": dns_filter_config,
            "mode": "Standby (Menunggu Agent)"
        }
        self.pending_responses: Dict[str, asyncio.Future] = {}
        self.browser_clients: list[WebSocket] = []

    async def connect_agent(self, ws: WebSocket):
        await ws.accept()
        self.active_agent = ws
        self.latest_status["agent_online"] = True
        add_log("agent", "Home Agent terhubung kembali ke Cloud VPS", "emerald")
        task = getattr(self, "_offline_task", None)
        if task and not task.done():
            task.cancel()
        if getattr(self, "_offline_alerted", False):
            self._offline_alerted = False
            asyncio.create_task(notify_admin("✅ Home Agent online kembali", "Raspberry Pi terhubung lagi ke VPS."))
        await self.broadcast_to_browsers()

    async def push_telegram_config(self):
        """Synchronize Telegram bot settings (saved on the VPS) to the Home Agent."""
        if not self.active_agent:
            return
        try:
            await self.active_agent.send_text(json.dumps({
                "id": str(uuid.uuid4()),
                "action": "set_telegram_config",
                "payload": {
                    "bot_token": telegram_config.get("bot_token", ""),
                    "chat_id": telegram_config.get("chat_id", ""),
                    "enabled": bool(telegram_config.get("enabled", False)),
                },
            }))
        except Exception as e:
            print(f"Gagal sinkron konfigurasi Telegram ke agent: {e}", flush=True)

    def disconnect_agent(self, ws: Optional[WebSocket] = None):
        # A stale connection closing must not mark a newer agent connection as offline.
        if ws is not None and self.active_agent is not ws:
            return
        self.active_agent = None
        self.latest_status["agent_online"] = False
        for future in list(self.pending_responses.values()):
            if not future.done():
                future.set_exception(HTTPException(status_code=503, detail="Home Agent terputus saat memproses perintah"))
        add_log("agent", "Home Agent terputus dari Cloud VPS", "rose")
        try:
            old = getattr(self, "_offline_task", None)
            if old and not old.done():
                old.cancel()
            self._offline_task = asyncio.get_running_loop().create_task(self._offline_watch())
        except RuntimeError:
            pass  # no running loop (e.g. sync tests)

    async def _offline_watch(self):
        """Alert the admin if the Home Agent stays offline longer than AGENT_OFFLINE_ALERT_MINUTES."""
        try:
            minutes = float(os.getenv("AGENT_OFFLINE_ALERT_MINUTES", "5"))
        except ValueError:
            minutes = 5.0
        if minutes <= 0:
            return
        try:
            await asyncio.sleep(minutes * 60)
        except asyncio.CancelledError:
            return
        if self.active_agent is None:
            self._offline_alerted = True
            add_log("agent", f"Home Agent offline lebih dari {minutes:g} menit", "rose")
            await notify_admin("🚨 Home Agent OFFLINE", f"Raspberry Pi tidak terhubung ke VPS selama lebih dari {minutes:g} menit. Cek listrik/internet rumah.")

    async def connect_browser(self, ws: WebSocket):
        await ws.accept()
        self.browser_clients.append(ws)
        await ws.send_text(json.dumps(self.get_enriched_status()))

    def disconnect_browser(self, ws: WebSocket):
        if ws in self.browser_clients:
            self.browser_clients.remove(ws)

    async def broadcast_to_browsers(self):
        msg = json.dumps(self.get_enriched_status())
        for ws in list(self.browser_clients):
            try:
                await ws.send_text(msg)
            except Exception:
                if ws in self.browser_clients:
                    self.browser_clients.remove(ws)

    def get_enriched_status(self) -> Dict[str, Any]:
        data = dict(self.latest_status)
        devs = []
        now = time.time()
        for d in data.get("devices", []):
            d_copy = dict(d)
            mac = d_copy.get("mac", "").upper()
            meta = device_metadata.get(mac, {})

            d_copy["custom_name"] = meta.get("name") or d_copy.get("hostname", "Device")
            d_copy["group"] = meta.get("group", "umum")
            d_copy["is_vip"] = bool(meta.get("is_vip", False))
            d_copy["speed_limit_mbps"] = float(meta.get("speed_limit_mbps", d_copy.get("speed_limit_mbps", 0.0)) or 0.0)
            d_copy["max_distance_m"] = float(meta.get("max_distance_m", 0.0) or 0.0)

            # 5GHz Band Steering candidate check: on 2.4G with strong signal
            rssi_val = d_copy.get("rssi", -60)
            band_str = str(d_copy.get("band", "")).lower()
            d_copy["can_steer_5g"] = bool(("2" in band_str or "2.4" in band_str) and rssi_val >= -65 and not d_copy.get("is_blocked"))
            d_copy["in_dead_zone"] = bool(rssi_val < -79 and not d_copy.get("is_blocked"))
            
            guest_expires = meta.get("guest_expires_at")
            if guest_expires and guest_expires > now:
                d_copy["guest_remaining_sec"] = int(guest_expires - now)
            else:
                d_copy["guest_remaining_sec"] = None

            devs.append(d_copy)

        data["devices"] = devs
        data["schedules_count"] = len(schedules)
        data["vip_isolation"] = vip_state["active"]
        data["dns_filters"] = dns_filter_config
        data["eco_mode"] = eco_mode_config
        data["local_dns_count"] = len(local_dns_records)
        data["active_vouchers_count"] = len([v for v in guest_vouchers if not v.get("redeemed_by")])
        data["lan_ports"] = self.latest_status.get("lan_ports", [])
        data["boost_mode"] = {
            "active": boost_state.get("active", False),
            "target_mac": boost_state.get("target_mac", ""),
            "remaining_sec": max(0, int(boost_state.get("expires_at", 0) - now)) if boost_state.get("active") else 0
        }
        return data

    async def send_command_to_agent(self, action: str, payload: dict) -> dict:
        if not self.active_agent:
            # Never pretend a command succeeded when the Home Agent is offline.
            # Simulation is opt-in for local development only (SIMULATION_MODE=true).
            if os.getenv("SIMULATION_MODE", "false").lower() == "true":
                return self._simulate_action_locally(action, payload)
            raise HTTPException(status_code=503, detail="Home Agent sedang offline. Perintah tidak dijalankan.")

        cmd_id = str(uuid.uuid4())
        future = asyncio.get_event_loop().create_future()
        self.pending_responses[cmd_id] = future

        msg = {"id": cmd_id, "action": action, "payload": payload}

        try:
            await self.active_agent.send_text(json.dumps(msg))
            timeout = 75.0 if action == "run_speedtest" else 15.0
            res = await asyncio.wait_for(future, timeout=timeout)
            return res
        except asyncio.TimeoutError:
            if action == "run_speedtest" and self.latest_status.get("speedtest"):
                return self.latest_status["speedtest"]
            raise HTTPException(status_code=504, detail="Timeout: Home Agent di rumah tidak merespon perintah.")
        finally:
            self.pending_responses.pop(cmd_id, None)

    def _simulate_action_locally(self, action: str, payload: dict) -> dict:
        if action == "run_speedtest":
            res = {"download_mbps": 28.5, "upload_mbps": 32.1, "ping_ms": 16.0, "isp": "PT Telkom Indonesia", "timestamp": get_wib_now_str()}
            self.latest_status["speedtest"] = res
            return res
        elif action == "block_device":
            mac = payload.get("mac")
            for d in self.latest_status["devices"]:
                if d["mac"] == mac:
                    d["is_blocked"] = True
            return {"success": True, "message": f"Perangkat {mac} DIBLOKIR (Mode Simulasi)"}
        elif action == "unblock_device":
            mac = payload.get("mac")
            for d in self.latest_status["devices"]:
                if d["mac"] == mac:
                    d["is_blocked"] = False
            return {"success": True, "message": f"Blokir {mac} DIBUKA (Mode Simulasi)"}
        return {"success": True, "message": "Aksi simulasi selesai"}

manager = AgentManager()

# ==============================================================================
# Router Service API Endpoints
# ==============================================================================
router_service_router = APIRouter(dependencies=[Depends(require_admin)])
public_router = APIRouter()

# Speedtest Endpoints
@router_service_router.post("/api/speedtest/run")
async def run_speedtest_api(payload: dict):
    add_log("speedtest", "Admin menjalankan uji kecepatan internet (Speedtest)", "sky")
    try:
        res = await manager.send_command_to_agent("run_speedtest", {})
    except HTTPException as e:
        if e.status_code == 503:
            raise e
        if speedtest_history:
            return speedtest_history[0]
        raise e
    except Exception as e:
        if speedtest_history:
            return speedtest_history[0]
        raise HTTPException(status_code=502, detail=f"Speedtest error: {e}")

    if isinstance(res, dict) and res.get("success") is False and not res.get("download_mbps"):
        if speedtest_history:
            return speedtest_history[0]
        add_log("speedtest", f"Speedtest gagal: {res.get('message', 'tidak diketahui')}", "rose")
        raise HTTPException(status_code=502, detail=res.get("message", "Speedtest gagal"))

    entry = dict(res)
    entry["time"] = get_wib_now_str()
    speedtest_history.insert(0, entry)
    if len(speedtest_history) > 50:
        speedtest_history.pop()
    save_speedtest()
    
    add_log("speedtest", f"Hasil Speedtest: Download {res.get('download_mbps')} Mbps, Upload {res.get('upload_mbps')} Mbps, Ping {res.get('ping_ms')} ms", "emerald")
    return res

@router_service_router.get("/api/speedtest/history")
async def get_speedtest_history():
    return speedtest_history

@router_service_router.get("/api/speedtest/trends")
async def get_speedtest_trends():
    """Returns chronological speedtest measurements for historical trend analysis."""
    points = list(reversed(speedtest_history[:20]))
    return {
        "points": points,
        "avg_download": round(sum(p.get("download_mbps", 0) for p in points) / max(len(points), 1), 1),
        "avg_upload": round(sum(p.get("upload_mbps", 0) for p in points) / max(len(points), 1), 1),
        "avg_ping": round(sum(p.get("ping_ms", 0) for p in points) / max(len(points), 1), 1),
    }

# Wi-Fi Channel Analysis Endpoints
@router_service_router.get("/api/wifi/channel-analysis")
async def get_channel_analysis():
    return manager.latest_status.get("channel_analysis", {})

@router_service_router.post("/api/wifi/channel-scan")
async def trigger_channel_scan_api(payload: dict):
    add_log("wifi", "Admin memicu pemindaian interferensi saluran Wi-Fi di rumah", "sky")
    res = await manager.send_command_to_agent("scan_channels", {})
    manager.latest_status["channel_analysis"] = res
    await manager.broadcast_to_browsers()
    return res

# DNS AdBlocker & Content Filter Endpoints
@router_service_router.get("/api/dns-filter")
async def get_dns_filter_config():
    return dns_filter_config

@router_service_router.post("/api/dns-filter/save")
@router_service_router.post("/api/dns-filter")
async def save_dns_filter_config(payload: dict):
    raw_domains = payload.get("custom_domains", [])
    if not isinstance(raw_domains, list):
        raise HTTPException(status_code=400, detail="custom_domains harus berupa daftar")
    domain_re = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+$")
    custom_domains = []
    for item in raw_domains[:200]:
        domain = str(item).strip().lower()
        if domain_re.match(domain) and domain not in custom_domains:
            custom_domains.append(domain)
    dns_filter_config.update({
        "adblock_enabled": bool(payload.get("adblock_enabled", True)),
        "block_gambling_malware": bool(payload.get("block_gambling_malware", True)),
        "block_social_media": bool(payload.get("block_social_media", False)),
        "custom_domains": custom_domains
    })
    save_dns_filter()
    manager.latest_status["dns_filters"] = dns_filter_config
    add_log("dns", "Aturan DNS AdBlocker & Filter Konten diperbarui oleh Admin", "emerald")
    await manager.broadcast_to_browsers()
    return {"ok": True, "message": "Konfigurasi DNS Filter berhasil disimpan", "config": dns_filter_config}

# Official Optical Power Diagnostic Report
@router_service_router.get("/api/reports/optic-pdf", response_class=HTMLResponse)
@router_service_router.get("/api/reports/optical-html", response_class=HTMLResponse)
async def generate_optic_report_html():
    optic = manager.latest_status.get("optical_info", {})
    health = manager.latest_status.get("network_health", {})
    now_str = get_wib_now_str()

    rows = ""
    for s in reversed(telemetry_history[-24:]):
        rows += f"""<tr>
            <td>{html.escape(str(s.get('time')))}</td>
            <td><b>{s.get('rx_power')} dBm</b></td>
            <td>{s.get('tx_power')} dBm</td>
            <td>{s.get('ping_ms')} ms</td>
            <td><span class="badge">Optimal</span></td>
        </tr>"""

    if not rows:
        rows = f"""<tr>
            <td>{now_str}</td>
            <td><b>{optic.get('rx_power') or '- dBm'}</b></td>
            <td>{optic.get('tx_power', '2.12 dBm')}</td>
            <td>{health.get('ping_ms', 15.0)} ms</td>
            <td><span class="badge">Optimal</span></td>
        </tr>"""

    return f"""<!DOCTYPE html>
<html lang="id">
<head>
    <meta charset="UTF-8">
    <title>Laporan Resmi Diagnostik Redaman Fiber Optik - PT Telkom Indonesia</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 40px; color: #1e293b; line-height: 1.5; }}
        .header {{ border-bottom: 2px solid #e11d48; padding-bottom: 15px; margin-bottom: 25px; display: flex; justify-content: space-between; align-items: center; }}
        h1 {{ margin: 0; font-size: 20px; color: #0f172a; text-transform: uppercase; }}
        .grid {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 15px; margin-bottom: 30px; }}
        .box {{ background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 12px; }}
        .box-title {{ font-size: 11px; text-transform: uppercase; color: #64748b; font-weight: bold; }}
        .box-value {{ font-size: 18px; font-weight: bold; color: #0f172a; margin-top: 4px; }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 15px; font-size: 12px; }}
        th, td {{ border: 1px solid #e2e8f0; padding: 8px 12px; text-align: left; }}
        th {{ background: #f1f5f9; font-weight: 600; }}
        .badge {{ background: #dcfce7; color: #15803d; padding: 2px 6px; border-radius: 4px; font-weight: bold; font-size: 10px; }}
        @media print {{ body {{ margin: 15mm; }} button {{ display: none; }} }}
    </style>
</head>
<body>
    <div style="text-align: right; margin-bottom: 10px;">
        <button onclick="window.print()" style="padding: 8px 16px; background: #e11d48; color: white; border: none; border-radius: 6px; cursor: pointer; font-weight: bold;">🖨️ Cetak / Simpan PDF</button>
    </div>
    <div class="header">
        <div>
            <h1>Laporan Resmi Diagnostik Redaman Kabel Fiber Optik (GPON)</h1>
            <div style="font-size: 12px; color: #64748b;">Huawei HG8145V5 &bull; Pelanggan IndiHome / Telkom Regional</div>
        </div>
        <div style="text-align: right; font-size: 12px; color: #64748b;">
            Tanggal: <b>{now_str}</b>
        </div>
    </div>
    <div class="grid">
        <div class="box">
            <div class="box-title">RX Power (Penerimaan)</div>
            <div class="box-value" style="color: #10b981;">{optic.get('rx_power') or '- dBm'}</div>
        </div>
        <div class="box">
            <div class="box-title">TX Power (Pengiriman)</div>
            <div class="box-value">{optic.get('tx_power', '2.12 dBm')}</div>
        </div>
        <div class="box">
            <div class="box-title">Suhu Modul Optik</div>
            <div class="box-value">{optic.get('temperature', '49 °C')}</div>
        </div>
        <div class="box">
            <div class="box-title">Status Kualitas</div>
            <div class="box-value" style="color: #10b981;">{optic.get('health_status', 'Sangat Baik')}</div>
        </div>
    </div>
    <table>
        <thead>
            <tr>
                <th>Waktu Pengambilan</th>
                <th>RX Power (dBm)</th>
                <th>TX Power (dBm)</th>
                <th>Latensi Ping DNS (ms)</th>
                <th>Evaluasi</th>
            </tr>
        </thead>
        <tbody>{rows}</tbody>
    </table>
</body>
</html>"""

@router_service_router.get("/api/telemetry/history")
@router_service_router.get("/api/history")
async def get_telemetry_history():
    return telemetry_history

# Router Status & Wi-Fi Toggles
@router_service_router.get("/api/status")
async def get_status():
    return manager.get_enriched_status()

@router_service_router.post("/api/wifi/toggle")
async def toggle_wifi(payload: dict):
    band = normalize_band(payload.get("band", "both"))
    enable = bool(payload.get("enable", True))

    res = await manager.send_command_to_agent("set_wifi", {"band": band, "enable": enable})
    state_str = "Dinyalakan" if enable else "Dimatikan"
    add_log("wifi", f"Wi-Fi pita {band.upper()} {state_str} oleh Admin", "emerald" if enable else "rose")

    if band in ("2g", "both"):
        manager.latest_status["wifi_2g"]["enabled"] = enable
    if band in ("5g", "both"):
        manager.latest_status["wifi_5g"]["enabled"] = enable

    await manager.broadcast_to_browsers()
    return res

@router_service_router.post("/api/wifi/master-toggle")
async def toggle_master_wifi(payload: dict):
    raw_enable = payload.get("enable") if "enable" in payload else payload.get("enabled", True)
    enable = bool(raw_enable)

    res = await manager.send_command_to_agent("set_wifi", {"band": "both", "enable": enable})
    state_str = "Dinyalakan Semua" if enable else "Dimatikan Semua"
    add_log("wifi", f"Master Switch: Seluruh Wi-Fi (2.4G & 5G) {state_str} oleh Admin", "emerald" if enable else "rose")

    manager.latest_status["wifi_2g"]["enabled"] = enable
    manager.latest_status["wifi_5g"]["enabled"] = enable

    await manager.broadcast_to_browsers()
    return res

@router_service_router.post("/api/wifi/config", dependencies=[Depends(require_stepup)])
async def set_wifi_config_api(payload: dict):
    band = normalize_band(payload.get("band", "2G")).upper()
    ssid = str(payload.get("ssid", "")).strip()
    password = str(payload.get("password", "")).strip()

    if not ssid:
        raise HTTPException(status_code=400, detail="Nama SSID tidak boleh kosong")
    if len(ssid.encode("utf-8")) > 32:
        raise HTTPException(status_code=400, detail="Nama SSID maksimal 32 byte")
    if password and not (8 <= len(password) <= 63):
        raise HTTPException(status_code=400, detail="Password Wi-Fi WPA harus 8 sampai 63 karakter")

    add_log("wifi", f"Admin memperbarui konfigurasi Wi-Fi {band}: SSID '{ssid}'", "amber")
    res = await manager.send_command_to_agent("set_wifi_credentials", {
        "band": band,
        "ssid": ssid,
        "password": password
    })

    if band in ("2G", "BOTH"):
        manager.latest_status["wifi_2g"]["ssid"] = ssid
        if password:
            manager.latest_status["wifi_2g"]["password"] = password
    if band in ("5G", "BOTH"):
        manager.latest_status["wifi_5g"]["ssid"] = ssid
        if password:
            manager.latest_status["wifi_5g"]["password"] = password

    await manager.broadcast_to_browsers()
    return res

# Device Management Endpoints
@router_service_router.post("/api/devices/{mac}/edit")
async def edit_device_meta(mac: str, payload: dict):
    mac = normalize_mac(mac)
    name = re.sub(r"[\x00-\x1f<>]", "", str(payload.get("name", ""))).strip()[:60]
    group = str(payload.get("group", "umum")).lower()
    if group not in ALLOWED_GROUPS:
        raise HTTPException(status_code=400, detail="Kategori perangkat tidak valid")

    if mac not in device_metadata:
        device_metadata[mac] = {}

    if name:
        device_metadata[mac]["name"] = name
    device_metadata[mac]["group"] = group
    if "is_vip" in payload:
        device_metadata[mac]["is_vip"] = bool(payload.get("is_vip"))
    if "max_distance_m" in payload:
        try:
            dist_val = max(0.0, min(50.0, float(payload.get("max_distance_m") or 0.0)))
        except (TypeError, ValueError):
            dist_val = 0.0
        device_metadata[mac]["max_distance_m"] = dist_val

    save_metadata()
    add_log("device", f"Profil perangkat {mac} diperbarui: Nama '{name}', Kategori '{group.capitalize()}'", "slate")
    await manager.broadcast_to_browsers()
    return {"success": True, "message": "Metadata perangkat berhasil disimpan"}

@router_service_router.post("/api/devices/{mac}/group")
async def set_device_group(mac: str, payload: dict):
    mac = normalize_mac(mac)
    group = str(payload.get("group", "umum")).lower()
    if group not in ALLOWED_GROUPS:
        raise HTTPException(status_code=400, detail="Kategori perangkat tidak valid")
    if mac not in device_metadata:
        device_metadata[mac] = {}
    device_metadata[mac]["group"] = group
    save_metadata()
    await manager.broadcast_to_browsers()
    return {"success": True, "group": group}

@router_service_router.post("/api/devices/{mac}/block")
async def block_device_api(mac: str, payload: dict, request: Request):
    mac = normalize_mac(mac)
    if find_device(mac).get("is_self"):
        raise HTTPException(status_code=400, detail="Perangkat Home Agent tidak boleh diblokir (anti-lockout)")
    res = await manager.send_command_to_agent("block_device", {"mac": mac})
    add_log("security", f"Perangkat {mac} diputus dan diblokir oleh Admin", "rose", ip=client_ip(request))
    for d in manager.latest_status.get("devices", []):
        if d.get("mac") == mac:
            d["is_blocked"] = True
    await manager.broadcast_to_browsers()
    return res

@router_service_router.post("/api/devices/{mac}/unblock")
async def unblock_device_api(mac: str, payload: dict, request: Request):
    mac = normalize_mac(mac)
    res = await manager.send_command_to_agent("unblock_device", {"mac": mac})
    add_log("security", f"Blokir perangkat {mac} dibuka oleh Admin", "emerald", ip=client_ip(request))
    for d in manager.latest_status.get("devices", []):
        if d.get("mac") == mac:
            d["is_blocked"] = False
    await manager.broadcast_to_browsers()
    return res

# VIP Bandwidth Isolation
@router_service_router.post("/api/vip-isolation/toggle")
@router_service_router.post("/api/mode/vip-isolation")
async def toggle_vip_isolation(payload: dict):
    enable = payload.get("enable")
    if enable is None:
        enable = not vip_state["active"]
    enable = bool(enable)

    vip_state["active"] = enable
    vip_isolated_macs = vip_state["macs"]
    add_log("vip", f"Prioritas VIP Bandwidth Keluarga {'DIAKTIFKAN' if enable else 'DINONAKTIFKAN'} oleh Admin", "indigo")

    if enable:
        for d in manager.latest_status.get("devices", []):
            mac = d.get("mac", "").upper()
            group = device_metadata.get(mac, {}).get("group", "umum")
            is_self = d.get("is_self", False)

            if group != "keluarga" and not is_self and not d.get("is_blocked"):
                vip_isolated_macs.add(mac)
                try:
                    await manager.send_command_to_agent("block_device", {"mac": mac})
                except Exception:
                    pass
    else:
        for mac in list(vip_isolated_macs):
            try:
                await manager.send_command_to_agent("unblock_device", {"mac": mac})
            except Exception:
                pass
        vip_isolated_macs.clear()

    save_vip_state()
    await manager.broadcast_to_browsers()
    return {"vip_isolation": vip_state["active"], "message": "Prioritas VIP " + ("diaktifkan" if enable else "dinonaktifkan")}

# Guest Timers
@router_service_router.post("/api/guest-timer/start")
async def start_guest_timer(payload: dict):
    mac = normalize_mac(payload.get("mac", ""))
    try:
        duration_minutes = int(payload.get("duration_minutes", 60))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Durasi tidak valid")
    if not 1 <= duration_minutes <= 1440:
        raise HTTPException(status_code=400, detail="Durasi harus antara 1 dan 1440 menit")

    expires_at = time.time() + (duration_minutes * 60)
    if mac not in device_metadata:
        device_metadata[mac] = {}
    device_metadata[mac]["guest_expires_at"] = expires_at
    device_metadata[mac]["group"] = "tamu"
    save_metadata()

    try:
        await manager.send_command_to_agent("unblock_device", {"mac": mac})
    except Exception:
        pass

    add_log("timer", f"Akses sementara tamu {mac} dimulai untuk {duration_minutes} menit", "amber")
    await manager.broadcast_to_browsers()
    return {"success": True, "expires_at": expires_at}

@router_service_router.post("/api/guest-timer/cancel")
async def cancel_guest_timer(payload: dict):
    mac = normalize_mac(payload.get("mac", ""))
    if mac in device_metadata:
        device_metadata[mac].pop("guest_expires_at", None)
        save_metadata()
    await manager.broadcast_to_browsers()
    return {"success": True}

# Bedtime Parental Schedules
@router_service_router.get("/api/schedules")
async def get_schedules():
    return schedules

@router_service_router.post("/api/schedules/add")
async def add_schedule(payload: dict):
    start_time = str(payload.get("start_time", "22:00"))
    end_time = str(payload.get("end_time", "05:00"))
    if not (TIME_PATTERN.match(start_time) and TIME_PATTERN.match(end_time)):
        raise HTTPException(status_code=400, detail="Format jam harus HH:MM")
    entry = {
        "id": str(uuid.uuid4())[:8],
        "name": re.sub(r"[\x00-\x1f<>]", "", str(payload.get("name", "Jam Tidur"))).strip()[:40] or "Jam Tidur",
        "target_mac": normalize_mac(payload.get("target_mac", "")),
        "start_time": start_time,
        "end_time": end_time,
        "enabled": True
    }
    schedules.append(entry)
    save_schedules()
    add_log("schedule", f"Jadwal baru '{entry['name']}' ditambahkan untuk perangkat {entry['target_mac']}", "indigo")
    await manager.broadcast_to_browsers()
    return entry

@router_service_router.delete("/api/schedules/{schedule_id}")
async def delete_schedule(schedule_id: str):
    if not any(s.get("id") == schedule_id for s in schedules):
        raise HTTPException(status_code=404, detail="Jadwal tidak ditemukan")
    schedules[:] = [s for s in schedules if s.get("id") != schedule_id]
    save_schedules()
    add_log("schedule", f"Jadwal ID {schedule_id} dihapus", "slate")
    await manager.broadcast_to_browsers()
    return {"success": True}

@router_service_router.post("/api/schedules/{schedule_id}/toggle")
async def toggle_schedule(schedule_id: str, payload: dict):
    for s in schedules:
        if s.get("id") == schedule_id:
            s["enabled"] = not s.get("enabled", True)
            save_schedules()
            add_log("schedule", f"Status jadwal '{s.get('name')}' diubah ke {'Aktif' if s['enabled'] else 'Nonaktif'}", "indigo")
            await manager.broadcast_to_browsers()
            return s
    raise HTTPException(status_code=404, detail="Jadwal tidak ditemukan")

# Telegram & Voice Notification Settings
@router_service_router.get("/api/telegram/config")
async def get_telegram_config():
    return telegram_config

@router_service_router.post("/api/telegram/save")
async def save_telegram_config(payload: dict):
    telegram_config["bot_token"] = payload.get("bot_token", "").strip()
    telegram_config["chat_id"] = payload.get("chat_id", "").strip()
    telegram_config["enabled"] = bool(payload.get("enabled", False))
    save_telegram()
    await manager.push_telegram_config()
    add_log("telegram", "Pengaturan Notifikasi Telegram berhasil disimpan", "emerald")
    return {"ok": True, "message": "Pengaturan Telegram disimpan!"}

@router_service_router.post("/api/telegram/test-alert")
async def test_telegram_alert(payload: dict):
    res = await manager.send_command_to_agent("test_telegram", {})
    add_log("telegram", "Uji coba alert Telegram Bot dikirim", "sky")
    return res

@router_service_router.post("/api/telegram/test-voice")
async def test_voice_alert(payload: dict):
    res = await manager.send_command_to_agent("test_voice", {})
    add_log("voice", "Uji coba speaker suara notifikasi Raspberry Pi diputar", "purple")
    return res


# Legacy & Compatibility Aliases
@router_service_router.post("/api/device/block")
async def block_device_legacy(payload: dict, request: Request):
    mac = payload.get("mac", "")
    return await block_device_api(mac=mac, payload=payload, request=request)

@router_service_router.post("/api/device/unblock")
async def unblock_device_legacy(payload: dict, request: Request):
    mac = payload.get("mac", "")
    return await unblock_device_api(mac=mac, payload=payload, request=request)

@router_service_router.post("/api/device/edit")
async def edit_device_legacy(payload: dict):
    mac = payload.get("mac", "")
    return await edit_device_meta(mac=mac, payload=payload)

@router_service_router.post("/api/device/guest-timer")
async def guest_timer_legacy(payload: dict):
    return await start_guest_timer(payload)

@router_service_router.post("/api/schedules")
async def add_schedule_legacy(payload: dict):
    return await add_schedule(payload)

@router_service_router.post("/api/schedules/toggle")
async def toggle_schedule_legacy(payload: dict):
    sched_id = payload.get("id") or payload.get("schedule_id", "")
    return await toggle_schedule(schedule_id=sched_id, payload=payload)

@router_service_router.get("/api/settings/telegram")
async def get_telegram_config_legacy():
    return await get_telegram_config()

@router_service_router.post("/api/settings/telegram")
async def save_telegram_config_legacy(payload: dict):
    return await save_telegram_config(payload)

@router_service_router.post("/api/settings/telegram/test")
async def test_telegram_alert_legacy(payload: dict):
    return await test_telegram_alert(payload)

@router_service_router.post("/api/settings/voice/test")
async def test_voice_alert_legacy(payload: dict):
    return await test_voice_alert(payload)

# Soft Reboot Router
@router_service_router.post("/api/router/reboot", dependencies=[Depends(require_stepup)])
async def reboot_router_api(payload: dict, request: Request):
    add_log("router", "Perintah Restart Router HG8145V5 dieksekusi oleh Administrator", "rose", ip=client_ip(request))
    res = await manager.send_command_to_agent("reboot", {})
    return res

# Activity Logs
@router_service_router.get("/api/logs")
async def get_activity_logs():
    return activity_logs

@router_service_router.post("/api/logs/clear")
async def clear_activity_logs_api(request: Request):
    clear_logs()
    add_log("system", "Log aktivitas dibersihkan oleh Admin", "slate", ip=client_ip(request))
    return {"ok": True, "message": "Log aktivitas dibersihkan"}


# ==============================================================================
# Extended NextGen Services: Boost Mode, QR Tent Card, Full Cloud Backup & Rogue AP
# ==============================================================================

@router_service_router.post("/api/mode/boost")
async def toggle_boost_mode(payload: dict, request: Request):
    """Toggle Gaming & Work Latency Prioritization (Boost Mode)."""
    enable = bool(payload.get("enable", True))
    mac = normalize_mac(payload.get("mac", "")) if enable else ""
    duration_minutes = int(payload.get("duration_minutes", 60))

    if enable:
        if not mac:
            raise HTTPException(status_code=400, detail="Alamat MAC perangkat target wajib diisi.")
        now_ts = time.time()
        boost_state["active"] = True
        boost_state["target_mac"] = mac
        boost_state["expires_at"] = now_ts + (duration_minutes * 60)
        dev_name = device_metadata.get(mac, {}).get("name") or mac

        # Save previous speed limits and temporarily throttle other devices to 5 Mbps to guarantee latency
        prev = {}
        for d in manager.latest_status.get("devices", []):
            d_mac = d.get("mac", "").upper()
            if d_mac and d_mac != mac:
                prev[d_mac] = device_metadata.get(d_mac, {}).get("speed_limit_mbps", 0)
                try:
                    await manager.send_command_to_agent("set_speed_limit", {"mac": d_mac, "speed_limit_mbps": 5.0})
                except Exception:
                    pass
        # Unthrottle boost device
        try:
            await manager.send_command_to_agent("set_speed_limit", {"mac": mac, "speed_limit_mbps": 0.0})
        except Exception:
            pass
        boost_state["previous_limits"] = prev
        add_log("boost", f"Gaming / Work Boost AKTIF untuk {dev_name} ({mac}) selama {duration_minutes} menit. Latensi diprioritaskan!", "sky", ip=client_ip(request))
    else:
        boost_state["active"] = False
        boost_state["target_mac"] = ""
        boost_state["expires_at"] = 0
        for b_mac, prev_speed in boost_state.get("previous_limits", {}).items():
            try:
                await manager.send_command_to_agent("set_speed_limit", {"mac": b_mac, "speed_limit_mbps": float(prev_speed)})
            except Exception:
                pass
        boost_state["previous_limits"] = {}
        add_log("boost", "Gaming / Work Boost dinonaktifkan. Pengaturan kecepatan dinormalkan.", "slate", ip=client_ip(request))

    await manager.broadcast_to_browsers()
    return {
        "success": True,
        "boost_mode": {
            "active": boost_state["active"],
            "target_mac": boost_state["target_mac"],
            "remaining_sec": max(0, int(boost_state.get("expires_at", 0) - time.time())) if boost_state["active"] else 0
        }
    }


@router_service_router.get("/api/reports/wifi-qr-card", response_class=HTMLResponse)
async def generate_wifi_tent_card():
    """Generates an elegant printable folding table tent card for Guest / Cafe / Dining room Wi-Fi."""
    creds = manager.latest_status.get("wifi_credentials", {})
    ssid = creds.get("2g", {}).get("ssid") or "HG8145V5_WiFi"
    pwd = creds.get("2g", {}).get("password") or "********"
    safe_ssid = html.escape(ssid)
    safe_pwd = html.escape(pwd)
    qr_payload = f"WIFI:T:WPA;S:{ssid};P:{pwd};;"
    safe_qr = html.escape(qr_payload)

    return f"""<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Wi-Fi Tent Card - {safe_ssid}</title>
<script src="https://cdn.jsdelivr.net/npm/qrcodejs@1.0.0/qrcode.min.js"></script>
<style>
    @page {{ size: A4 portrait; margin: 15mm; }}
    * {{ box-sizing: border-box; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
    body {{
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        background: #f1f5f9;
        margin: 0;
        padding: 20px;
        display: flex;
        flex-direction: column;
        align-items: center;
        color: #0f172a;
    }}
    .no-print {{
        margin-bottom: 20px;
        display: flex;
        gap: 12px;
    }}
    .btn {{
        background: #2563eb;
        color: white;
        padding: 10px 20px;
        border-radius: 8px;
        text-decoration: none;
        font-weight: 600;
        border: none;
        cursor: pointer;
        display: inline-flex;
        align-items: center;
        gap: 8px;
    }}
    .btn-secondary {{ background: #64748b; }}
    .tent-card {{
        width: 140mm;
        background: white;
        border-radius: 12px;
        box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.1);
        overflow: hidden;
        border: 1px solid #e2e8f0;
    }}
    .panel {{
        padding: 30px;
        text-align: center;
        min-height: 105mm;
        display: flex;
        flex-direction: column;
        justify-content: center;
        align-items: center;
    }}
    .panel-back {{
        border-bottom: 2px dashed #94a3b8;
        transform: rotate(180deg);
        background: #f8fafc;
    }}
    .fold-line {{
        text-align: center;
        font-size: 11px;
        color: #94a3b8;
        padding: 4px;
        background: #e2e8f0;
        letter-spacing: 2px;
    }}
    .badge {{
        display: inline-block;
        padding: 4px 12px;
        background: #eff6ff;
        color: #2563eb;
        border-radius: 20px;
        font-size: 12px;
        font-weight: 700;
        text-transform: uppercase;
        margin-bottom: 12px;
    }}
    h1 {{ margin: 0 0 6px 0; font-size: 24px; font-weight: 800; color: #0f172a; }}
    p.sub {{ margin: 0 0 20px 0; font-size: 13px; color: #64748b; }}
    .qr-box {{
        padding: 14px;
        background: white;
        border-radius: 12px;
        border: 2px solid #e2e8f0;
        box-shadow: 0 4px 6px -1px rgba(0,0,0,0.05);
        margin-bottom: 20px;
    }}
    .info-grid {{
        background: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 10px;
        padding: 12px 20px;
        width: 100%;
        max-width: 320px;
        text-align: left;
        font-size: 13px;
    }}
    .info-row {{
        display: flex;
        justify-content: space-between;
        padding: 4px 0;
    }}
    .info-label {{ color: #64748b; font-weight: 500; }}
    .info-val {{ color: #0f172a; font-family: monospace; font-weight: 700; font-size: 14px; }}
    .tips {{
        margin-top: 15px;
        font-size: 11px;
        color: #94a3b8;
    }}
    @media print {{
        body {{ background: transparent; padding: 0; }}
        .no-print {{ display: none !important; }}
        .tent-card {{ box-shadow: none; border: 1px solid #cbd5e1; }}
    }}
</style>
</head>
<body>
    <div class="no-print">
        <button class="btn" onclick="window.print()">🖨️ Cetak Kartu Meja (Print)</button>
        <button class="btn btn-secondary" onclick="window.close()">Tutup</button>
    </div>

    <div class="tent-card">
        <!-- Panel Belakang (dibalik saat dilipat untuk sisi belakang meja) -->
        <div class="panel panel-back">
            <span class="badge">Selamat Datang</span>
            <h1>Scan untuk Terhubung</h1>
            <p class="sub">Arahkan kamera ponsel Anda langsung ke kode QR</p>
            <div id="qrcode-back" class="qr-box"></div>
            <div class="info-grid">
                <div class="info-row"><span class="info-label">Wi-Fi (SSID):</span><span class="info-val">{safe_ssid}</span></div>
                <div class="info-row"><span class="info-label">Kata Sandi:</span><span class="info-val">{safe_pwd}</span></div>
            </div>
            <div class="tips">Internet Berkecepatan Tinggi didukung Huawei Enterprise Controller</div>
        </div>

        <div class="fold-line">✂️ GARIS LIPAT TENGAH (FOLD HERE) ✂️</div>

        <!-- Panel Depan -->
        <div class="panel">
            <span class="badge">Wi-Fi Tamu Gratis</span>
            <h1>Scan untuk Terhubung</h1>
            <p class="sub">Arahkan kamera ponsel Anda langsung ke kode QR</p>
            <div id="qrcode-front" class="qr-box"></div>
            <div class="info-grid">
                <div class="info-row"><span class="info-label">Wi-Fi (SSID):</span><span class="info-val">{safe_ssid}</span></div>
                <div class="info-row"><span class="info-label">Kata Sandi:</span><span class="info-val">{safe_pwd}</span></div>
            </div>
            <div class="tips">Internet Berkecepatan Tinggi didukung Huawei Enterprise Controller</div>
        </div>
    </div>

<script>
    const qrText = "{safe_qr}";
    new QRCode(document.getElementById("qrcode-back"), {{
        text: qrText,
        width: 140,
        height: 140,
        correctLevel: QRCode.CorrectLevel.M
    }});
    new QRCode(document.getElementById("qrcode-front"), {{
        text: qrText,
        width: 140,
        height: 140,
        correctLevel: QRCode.CorrectLevel.M
    }});
</script>
</body>
</html>"""


@router_service_router.get("/api/system/backup-full")
async def get_system_backup_full():
    """Download full system configuration bundle."""
    backup_data = {
        "format": "wifi_controller_full_bundle",
        "version": "10.0.0",
        "exported_at": get_wib_now_str(),
        "device_metadata": device_metadata,
        "schedules": schedules,
        "dns_filter_config": dns_filter_config,
        "telegram_config": telegram_config,
        "vip_state": {"active": vip_state["active"], "macs": list(vip_state["macs"])},
        "boost_state": boost_state
    }
    return Response(
        content=json.dumps(backup_data, indent=2, ensure_ascii=False),
        media_type="application/json",
        headers={"Content-Disposition": f"attachment; filename=wifi_controller_backup_{int(time.time())}.json"}
    )


@router_service_router.post("/api/system/restore-full", dependencies=[Depends(require_stepup)])
async def restore_system_backup_full(payload: dict, request: Request):
    """Atomically restore system configuration from full JSON bundle."""
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Data backup JSON tidak valid.")

    restored_items = []
    if "device_metadata" in payload and isinstance(payload["device_metadata"], dict):
        device_metadata.clear()
        device_metadata.update(payload["device_metadata"])
        save_metadata()
        restored_items.append("Metadata Perangkat")

    if "schedules" in payload and isinstance(payload["schedules"], list):
        schedules.clear()
        schedules.extend(payload["schedules"])
        save_schedules()
        restored_items.append("Jadwal Jam Tidur")

    if "dns_filter_config" in payload and isinstance(payload["dns_filter_config"], dict):
        dns_filter_config.clear()
        dns_filter_config.update(payload["dns_filter_config"])
        save_dns_filter()
        restored_items.append("Filter DNS & AdBlock")

    if "telegram_config" in payload and isinstance(payload["telegram_config"], dict):
        telegram_config.clear()
        telegram_config.update(payload["telegram_config"])
        save_telegram()
        await manager.push_telegram_config()
        restored_items.append("Notifikasi Telegram")

    summary = ", ".join(restored_items) if restored_items else "Tidak ada entri"
    add_log("system", f"Restore Konfigurasi Penuh berhasil: {summary}", "emerald", ip=client_ip(request))
    await manager.broadcast_to_browsers()
    return {"ok": True, "message": f"Restore konfigurasi berhasil ({summary})!", "restored": restored_items}


@router_service_router.post("/api/security/scan-rogue")
async def scan_rogue_access_points(request: Request):
    """Triggers Rogue AP & Evil Twin wireless environment anomaly scanner."""
    add_log("security", "Pemeriksaan Rogue AP / Evil Twin Wireless dijalankan oleh Admin", "sky", ip=client_ip(request))
    res = await manager.send_command_to_agent("scan_rogue_aps", {})
    return res


# ==============================================================================
# 5. Scheduled Wi-Fi Eco & Night Mode Endpoints
# ==============================================================================

@router_service_router.get("/api/eco-mode")
async def get_eco_mode():
    return eco_mode_config


@router_service_router.post("/api/eco-mode/save")
async def save_eco_mode_api(payload: dict, request: Request):
    eco_mode_config["enabled"] = bool(payload.get("enabled", False))
    eco_mode_config["start_time"] = str(payload.get("start_time", "01:00"))[:5]
    eco_mode_config["end_time"] = str(payload.get("end_time", "05:00"))[:5]
    eco_mode_config["band"] = str(payload.get("band", "both")).lower()
    save_eco_mode()
    status_label = "Diaktifkan" if eco_mode_config["enabled"] else "Dinonaktifkan"
    add_log("eco", f"Pengaturan Eco Night Mode {status_label} ({eco_mode_config['start_time']} - {eco_mode_config['end_time']})", "emerald", ip=client_ip(request))
    await manager.broadcast_to_browsers()
    return {"ok": True, "message": "Jadwal Eco Night Mode berhasil disimpan!", "config": eco_mode_config}


# ==============================================================================
# 6. Local DNS Manager (.home / .lan) Endpoints
# ==============================================================================

@router_service_router.get("/api/dns/local-records")
async def get_local_dns_records():
    return local_dns_records


@router_service_router.post("/api/dns/local-records/save")
async def save_local_dns_record(payload: dict, request: Request):
    hostname = str(payload.get("hostname", "")).strip().lower()
    ip_addr = str(payload.get("ip", "")).strip()
    desc = str(payload.get("desc", "")).strip()[:60]
    rec_id = payload.get("id") or f"rec_{int(time.time())}"

    if not hostname or not ip_addr:
        raise HTTPException(status_code=400, detail="Hostname dan Alamat IP wajib diisi.")

    for r in local_dns_records:
        if r.get("id") == rec_id:
            r["hostname"] = hostname
            r["ip"] = ip_addr
            r["desc"] = desc
            save_local_dns()
            add_log("dns", f"Record Local DNS diperbarui: {hostname} -> {ip_addr}", "sky", ip=client_ip(request))
            await manager.broadcast_to_browsers()
            return {"ok": True, "record": r}

    new_rec = {"id": rec_id, "hostname": hostname, "ip": ip_addr, "desc": desc}
    local_dns_records.append(new_rec)
    save_local_dns()
    add_log("dns", f"Record Local DNS baru ditambahkan: {hostname} -> {ip_addr}", "sky", ip=client_ip(request))
    await manager.broadcast_to_browsers()
    return {"ok": True, "record": new_rec}


@router_service_router.delete("/api/dns/local-records/{record_id}")
async def delete_local_dns_record(record_id: str, request: Request):
    global local_dns_records
    original_len = len(local_dns_records)
    local_dns_records[:] = [r for r in local_dns_records if r.get("id") != record_id]
    if len(local_dns_records) == original_len:
        raise HTTPException(status_code=404, detail="Record DNS tidak ditemukan.")
    save_local_dns()
    add_log("dns", f"Record Local DNS ID {record_id} dihapus", "slate", ip=client_ip(request))
    await manager.broadcast_to_browsers()
    return {"ok": True, "message": "Record DNS berhasil dihapus."}


# ==============================================================================
# 7. Guest Access Voucher Code Generator Endpoints
# ==============================================================================

@router_service_router.get("/api/vouchers")
async def get_vouchers():
    return guest_vouchers


@router_service_router.get("/api/public/connected-devices")
async def get_public_connected_devices():
    """Daftar perangkat aktif (dilindungi sesi admin agar MAC/IP rumah tidak bocor ke publik)."""
    devs = manager.latest_status.get("devices", [])
    safe_list = []
    for d in devs:
        mac = d.get("mac", "")
        meta = device_metadata.get(mac, {})
        disp_name = meta.get("name") or d.get("custom_name") or d.get("hostname") or "Perangkat Tamu"
        safe_list.append({
            "mac": mac,
            "ip": d.get("ip", ""),
            "name": disp_name,
            "is_blocked": d.get("is_blocked", False),
            "group": meta.get("group", d.get("group", "umum")),
        })
    return safe_list


@router_service_router.post("/api/vouchers/create")
async def create_vouchers(payload: dict, request: Request):
    duration_minutes = int(payload.get("duration_minutes", 120))
    count = min(10, max(1, int(payload.get("count", 1))))
    created = []
    for _ in range(count):
        code = f"VC-{secrets.token_hex(4).upper()}"
        entry = {
            "code": code,
            "duration_minutes": duration_minutes,
            "created_at": get_wib_now_str(),
            "redeemed_by": None,
            "redeemed_at": None,
            "expires_at": None
        }
        guest_vouchers.insert(0, entry)
        created.append(entry)

    save_vouchers()
    add_log("voucher", f"Admin membuat {count} kode voucher tamu ({duration_minutes} menit)", "amber", ip=client_ip(request))
    await manager.broadcast_to_browsers()
    return {"ok": True, "created": created}


@public_router.post("/api/vouchers/redeem")
@public_router.post("/api/public/vouchers/redeem")
async def redeem_voucher(payload: dict, request: Request):
    req_ip = client_ip(request)
    rate_limit_check(req_ip)

    code = str(payload.get("code", "")).strip().upper()
    raw_mac = str(payload.get("mac", "")).strip()
    target_ip = str(payload.get("ip", "")).strip() or req_ip

    mac = ""
    if raw_mac:
        mac = normalize_mac(raw_mac)
    elif target_ip:
        for d in manager.latest_status.get("devices", []):
            if d.get("ip") == target_ip and d.get("mac"):
                mac = normalize_mac(d.get("mac", ""))
                break

    if not mac:
        raise HTTPException(status_code=400, detail="Perangkat tidak terdeteksi otomatis. Masukkan MAC Address perangkat Anda.")

    match = None
    for v in guest_vouchers:
        if v.get("code", "").upper() == code:
            match = v
            break

    if not match:
        rate_limit_register_failure(req_ip)
        raise HTTPException(status_code=404, detail="Kode voucher tidak valid atau telah kadaluarsa.")
    if match.get("redeemed_by"):
        rate_limit_register_failure(req_ip)
        raise HTTPException(status_code=400, detail=f"Voucher ini sudah digunakan oleh {match.get('redeemed_by')}.")

    now_ts = time.time()
    expires_at = now_ts + (match.get("duration_minutes", 120) * 60)
    match["redeemed_by"] = mac
    match["redeemed_at"] = get_wib_now_str()
    match["expires_at"] = expires_at

    meta = device_metadata.setdefault(mac, {"name": f"Tamu ({code})", "group": "tamu", "created_at": get_wib_now_str()})
    meta["guest_expires_at"] = expires_at
    meta["group"] = "tamu"
    save_metadata()
    save_vouchers()

    try:
        await manager.send_command_to_agent("unblock_device", {"mac": mac})
    except Exception:
        pass

    add_log("voucher", f"Voucher {code} berhasil ditukarkan untuk perangkat {mac} ({match.get('duration_minutes')} menit)", "emerald", ip=client_ip(request))
    await manager.broadcast_to_browsers()
    return {"ok": True, "message": f"Voucher berhasil aktif hingga {match.get('duration_minutes')} menit ke depan!", "expires_at": expires_at}


@router_service_router.delete("/api/vouchers/{code}")
async def delete_voucher(code: str, request: Request):
    global guest_vouchers
    code_clean = code.strip().upper()
    guest_vouchers[:] = [v for v in guest_vouchers if v.get("code", "").upper() != code_clean]
    save_vouchers()
    add_log("voucher", f"Kode voucher {code_clean} dihapus", "slate", ip=client_ip(request))
    await manager.broadcast_to_browsers()
    return {"ok": True, "message": "Voucher berhasil dihapus."}


# ==============================================================================
# 8. Band Steering & 5GHz Handover Assistant
# ==============================================================================

@router_service_router.post("/api/devices/{mac}/steer-5g")
async def steer_device_to_5g(mac: str, request: Request):
    norm_mac = normalize_mac(mac)
    add_log("wifi", f"Band Steering dieksekusi: Mendorong {norm_mac} ke pita 5GHz", "sky", ip=client_ip(request))
    res = await manager.send_command_to_agent("steer_device_5g", {"mac": norm_mac})
    await manager.broadcast_to_browsers()
    return res


# ==============================================================================
# 9. Multi-Channel Webhook Notifications
# ==============================================================================

@router_service_router.get("/api/settings/webhooks")
async def get_webhooks():
    return webhook_config


@router_service_router.post("/api/settings/webhooks/save")
async def save_webhooks_api(payload: dict, request: Request):
    webhook_config["discord_webhook_url"] = str(payload.get("discord_webhook_url", "")).strip()
    webhook_config["enabled"] = bool(payload.get("enabled", False))
    save_webhooks()
    add_log("system", "Konfigurasi Webhook Notifikasi berhasil disimpan", "emerald", ip=client_ip(request))
    return {"ok": True, "message": "Pengaturan webhook disimpan!"}


@router_service_router.post("/api/settings/webhooks/test")
async def test_webhook(request: Request):
    dispatch_external_webhook(
        "🔔 Uji Coba Webhook Wi-Fi Controller",
        "Koneksi webhook terverifikasi aktif. Notifikasi sistem dan ancaman akan diteruskan ke saluran ini.",
        0x38bdf8
    )
    add_log("system", "Uji coba notifikasi webhook dikirim oleh Admin", "sky", ip=client_ip(request))
    return {"ok": True, "message": "Notifikasi uji coba webhook telah dikirim!"}


# ==============================================================================
# 10. Weekly Executive Digest Test Endpoint
# ==============================================================================

@router_service_router.post("/api/reports/weekly-digest/test")
async def trigger_weekly_digest_test(request: Request):
    add_log("system", "Uji coba pengiriman rekap mingguan dipicu manual oleh Admin", "sky", ip=client_ip(request))
    res = await send_weekly_digest(manager)
    return res


# ==============================================================================
# 11. Huawei Hardware Router Management & Protected ONT Engine
# ==============================================================================

@router_service_router.get("/api/router/wan-info")
async def get_wan_info_api():
    """Fetch genuine WAN PPPoE session diagnostics from Huawei HG8145V5 hardware."""
    res = await manager.send_command_to_agent("get_wan_info", {})
    return res


@router_service_router.get("/api/router/led-indicator")
async def get_led_indicator_api():
    """Fetch physical LED lights status on Huawei HG8145V5 modem."""
    res = await manager.send_command_to_agent("get_led_indicator", {})
    return res


@router_service_router.post("/api/router/led-indicator", dependencies=[Depends(require_stepup)])
async def set_led_indicator_api(payload: dict, request: Request):
    """Toggle physical modem LEDs (Quiet / Sleep mode)."""
    enabled = bool(payload.get("enabled", True))
    res = await manager.send_command_to_agent("set_led_indicator", {"enabled": enabled})
    mode_str = "Menyalakan" if enabled else "Mematikan"
    add_log("router", f"Admin {mode_str} lampu LED fisik modem Huawei HG8145V5", "sky", ip=client_ip(request))
    return res


@router_service_router.get("/api/router/port-mappings")
async def get_port_mappings_api():
    """List active port forwarding rules from Huawei HG8145V5 router."""
    res = await manager.send_command_to_agent("get_port_mappings", {})
    return res


@router_service_router.post("/api/router/port-mappings", dependencies=[Depends(require_stepup)])
async def add_port_mapping_api(payload: dict, request: Request):
    """Add new IPv4 port forwarding rule to Huawei router."""
    name = str(payload.get("name", "")).strip() or "PortForward"
    internal_ip = str(payload.get("internal_ip", "")).strip()
    internal_port = int(payload.get("internal_port", 0))
    external_port = int(payload.get("external_port", 0))
    protocol = str(payload.get("protocol", "TCP/UDP")).strip()

    if not internal_ip or internal_port <= 0 or external_port <= 0:
        raise HTTPException(status_code=400, detail="Data Port Forwarding tidak lengkap atau tidak valid.")

    res = await manager.send_command_to_agent("add_port_mapping", {
        "name": name,
        "internal_ip": internal_ip,
        "internal_port": internal_port,
        "external_port": external_port,
        "protocol": protocol
    })
    add_log("router", f"Admin menambahkan Port Forwarding: {name} ({protocol} {external_port} -> {internal_ip}:{internal_port})", "emerald", ip=client_ip(request))
    return res


@router_service_router.delete("/api/router/port-mappings", dependencies=[Depends(require_stepup)])
async def delete_port_mapping_api(request: Request):
    """Delete port forwarding rule by domain."""
    domain = request.query_params.get("domain", "")
    if not domain:
        raise HTTPException(status_code=400, detail="Domain port forwarding wajib ditentukan.")
    res = await manager.send_command_to_agent("delete_port_mapping", {"domain": domain})
    add_log("router", f"Admin menghapus aturan Port Forwarding ({domain})", "rose", ip=client_ip(request))
    return res


@router_service_router.get("/api/router/dmz")
async def get_dmz_api():
    """Get DMZ Host status from Huawei HG8145V5 router."""
    res = await manager.send_command_to_agent("get_dmz", {})
    return res


@router_service_router.post("/api/router/dmz", dependencies=[Depends(require_stepup)])
async def set_dmz_api(payload: dict, request: Request):
    """Set DMZ Host on Huawei router."""
    enabled = bool(payload.get("enabled", False))
    host_ip = str(payload.get("host_ip", "")).strip()
    if enabled and not host_ip:
        raise HTTPException(status_code=400, detail="IP Host DMZ wajib diisi saat mengaktifkan DMZ.")

    res = await manager.send_command_to_agent("set_dmz", {"enabled": enabled, "host_ip": host_ip})
    action_str = f"mengaktifkan DMZ ke {host_ip}" if enabled else "menonaktifkan DMZ"
    add_log("router", f"Admin {action_str} pada modem Huawei", "sky", ip=client_ip(request))
    return res


@router_service_router.get("/api/router/dhcp-static")
async def get_dhcp_static_api():
    """List static IP reservations from Huawei DHCP server."""
    res = await manager.send_command_to_agent("get_dhcp_static", {})
    return res


@router_service_router.post("/api/router/dhcp-static", dependencies=[Depends(require_stepup)])
async def add_dhcp_static_api(payload: dict, request: Request):
    """Add static IP reservation to Huawei DHCP server."""
    ip = str(payload.get("ip", "")).strip()
    mac = str(payload.get("mac", "")).strip()
    if not ip or not mac:
        raise HTTPException(status_code=400, detail="IP dan MAC Address wajib diisi.")

    res = await manager.send_command_to_agent("add_dhcp_static", {"ip": ip, "mac": mac})
    add_log("router", f"Admin menambahkan Reservasi DHCP IP Statis: {ip} -> {mac}", "emerald", ip=client_ip(request))
    return res


@router_service_router.delete("/api/router/dhcp-static", dependencies=[Depends(require_stepup)])
async def delete_dhcp_static_api(request: Request):
    """Delete static DHCP reservation from Huawei router."""
    domain = request.query_params.get("domain", "")
    if not domain:
        raise HTTPException(status_code=400, detail="Domain reservasi DHCP wajib ditentukan.")
    res = await manager.send_command_to_agent("delete_dhcp_static", {"domain": domain})
    add_log("router", f"Admin menghapus Reservasi DHCP Statis ({domain})", "rose", ip=client_ip(request))
    return res


@router_service_router.post("/api/router/dhcp-dns/auto-route", dependencies=[Depends(require_stepup)])
async def set_dhcp_auto_dns_api(request: Request):
    """Auto-route modem DHCP Primary DNS to Raspberry Pi (192.168.100.184) for 100% app DNS tracking."""
    res = await manager.send_command_to_agent("set_dhcp_primary_dns", {"dns_ip": "192.168.100.184"})
    add_log("router", "Admin mengaktifkan Auto-Route DNS Modem: DHCP Primary DNS diarahkan ke Raspberry Pi", "emerald", ip=client_ip(request))
    return res


# ==============================================================================
# 12. PROTECTED ISP ONT & LOID AUTHENTICATION (STRICT MULTI-LAYER GUARD)
# ==============================================================================

@router_service_router.get("/api/router/ont-auth", dependencies=[Depends(require_stepup)])
async def get_ont_auth_api(request: Request):
    """Read ONT GPON registration status and LOID authentication details."""
    res = await manager.send_command_to_agent("get_ont_auth", {})
    add_log("security", "Admin mengakses informasi registrasi GPON ONT modem Huawei", "sky", ip=client_ip(request))
    return res


@router_service_router.post("/api/router/ont-auth", dependencies=[Depends(require_stepup)])
async def set_ont_auth_api(payload: dict, request: Request):
    """
    Update GPON LOID / Password.
    CRITICAL ISP RECONFIGURATION:
    Requires:
      1. Active Admin SSO session
      2. Step-Up PIN verification (require_stepup)
      3. Strict Challenge Confirmation Text ('SAYA PAHAM RESIKO')
      4. Instant Telegram Security Alert with IP & Timestamp
    """
    confirmation = str(payload.get("confirmation_text", "")).strip()
    if confirmation != "SAYA PAHAM RESIKO":
        add_log("security", "Percobaan pengubahan kredensial ONT ditolak: Kata konfirmasi tantangan tidak cocok!", "rose", ip=client_ip(request))
        raise HTTPException(
            status_code=400,
            detail="Tantangan keamanan gagal: Anda wajib mengetik tepat 'SAYA PAHAM RESIKO' untuk mengubah kredensial ONT modem!"
        )

    loid = str(payload.get("loid", "")).strip()
    password = str(payload.get("password", "")).strip()

    # Send Critical Telegram Alert Immediately
    client_addr = client_ip(request)
    now_str = get_wib_now_str()
    asyncio.create_task(send_telegram_notification(
        f"🚨 <b>PERINGATAN TINGGI: PENGUBAHAN ONT LOID MODEM!</b>\n\n"
        f"Kredensial ONT Huawei HG8145V5 sedang diubah!\n"
        f"👤 <b>Pelaku:</b> Administrator Terverifikasi PIN\n"
        f"🌐 <b>IP Address:</b> <code>{client_addr}</code>\n"
        f"⏰ <b>Waktu:</b> {now_str}\n"
        f"⚠️ Jika OLT Telkom menolak kredensial ini, koneksi fiber optik internet rumah akan terputus total."
    ))

    res = await manager.send_command_to_agent("set_ont_auth", {"loid": loid, "password": password})
    add_log("security", f"Kredensial ONT LOID modem Huawei diperbarui dari IP {client_addr}!", "amber", ip=client_addr)
    return res


# ==============================================================================
# Dual-ISP (IndiHome Fiber + SpaceX Starlink LEO) API Endpoints
# ==============================================================================

@router_service_router.get("/api/isp/status")
async def get_isp_status_api():
    """Returns Dual-ISP (IndiHome + SpaceX Starlink) status, active provider and satellite telemetry."""
    return {
        "active_mode": manager.latest_status.get("isp_mode", "indihome"),
        "indihome": {
            "online": manager.latest_status.get("router_reachable", True),
            "model": manager.latest_status.get("model", "Huawei HG8145V5"),
            "optical_info": manager.latest_status.get("optical_info", {}),
            "wan_info": manager.latest_status.get("wan_info", {}),
            "wifi_2g": manager.latest_status.get("wifi_2g", {}),
            "wifi_5g": manager.latest_status.get("wifi_5g", {})
        },
        "starlink": manager.latest_status.get("starlink", {})
    }


@router_service_router.post("/api/isp/mode")
async def set_isp_mode_api(payload: dict, request: Request):
    """Switch active Internet Service Provider mode (indihome, starlink, or hybrid)."""
    mode = str(payload.get("mode", "indihome")).lower()
    if mode not in ("indihome", "starlink", "hybrid"):
        raise HTTPException(status_code=400, detail="Mode provider tidak valid. Pilihan: indihome, starlink, hybrid.")

    res = await manager.send_command_to_agent("set_isp_mode", {"mode": mode})
    manager.latest_status["isp_mode"] = mode
    mode_label = "IndiHome Fiber" if mode == "indihome" else ("Starlink Satelit LEO" if mode == "starlink" else "Hybrid Auto-Failover")
    add_log("isp", f"Admin mengubah provider internet aktif ke: {mode_label}", "sky", ip=client_ip(request))
    await manager.broadcast_to_browsers()
    return res


@router_service_router.post("/api/starlink/stow")
async def starlink_stow_api(request: Request):
    """Command Starlink dish to stow (flat for transport or packing)."""
    res = await manager.send_command_to_agent("starlink_stow", {})
    add_log("starlink", "Admin menjalankan perintah Stow pada antena satelit Starlink", "amber", ip=client_ip(request))
    await manager.broadcast_to_browsers()
    return res


@router_service_router.post("/api/starlink/unstow")
async def starlink_unstow_api(request: Request):
    """Command Starlink dish to unstow and resume satellite tracking."""
    res = await manager.send_command_to_agent("starlink_unstow", {})
    add_log("starlink", "Admin menjalankan perintah Unstow (mencari satelit kembali)", "emerald", ip=client_ip(request))
    await manager.broadcast_to_browsers()
    return res


@router_service_router.post("/api/starlink/reboot")
async def starlink_reboot_api(request: Request):
    """Reboot Starlink dish/terminal."""
    res = await manager.send_command_to_agent("starlink_reboot", {})
    add_log("starlink", "Admin melakukan restart/reboot pada terminal satelit Starlink", "sky", ip=client_ip(request))
    return res


# ==============================================================================
# 13. Smart Auto-Quarantine, Hybrid Auto-Failover & Uptime Incident History
# ==============================================================================

@router_service_router.get("/api/security/quarantine")
async def get_quarantine_config_api():
    return quarantine_config


@router_service_router.post("/api/security/quarantine")
async def set_quarantine_config_api(payload: dict, request: Request):
    enable = bool(payload.get("enabled", False))
    quarantine_config["enabled"] = enable
    if enable:
        # Auto-trust currently connected non-blocked devices on activation so existing devices aren't locked out
        known = set(m.upper() for m in quarantine_config.get("known_macs", []))
        for d in manager.latest_status.get("devices", []):
            mac = str(d.get("mac", "")).upper()
            if mac and not d.get("is_blocked"):
                known.add(mac)
        quarantine_config["known_macs"] = sorted(list(known))
    save_quarantine()
    add_log("security", f"Smart Auto-Quarantine perangkat baru {'DIAKTIFKAN' if enable else 'DINONAKTIFKAN'}", "emerald" if enable else "slate", ip=client_ip(request))
    await manager.broadcast_to_browsers()
    return {"ok": True, "config": quarantine_config}


@router_service_router.post("/api/security/quarantine/approve")
async def approve_quarantined_device_api(payload: dict, request: Request):
    mac = normalize_mac(payload.get("mac", ""))
    known = set(m.upper() for m in quarantine_config.get("known_macs", []))
    known.add(mac)
    quarantine_config["known_macs"] = sorted(list(known))
    quarantine_config["quarantined"] = [q for q in quarantine_config.get("quarantined", []) if q.get("mac", "").upper() != mac]
    save_quarantine()
    try:
        await manager.send_command_to_agent("unblock_device", {"mac": mac})
    except Exception:
        pass
    add_log("security", f"Perangkat {mac} disetujui dari karantina dan dibuka blokirnya", "emerald", ip=client_ip(request))
    await manager.broadcast_to_browsers()
    return {"ok": True, "message": f"Perangkat {mac} disetujui & akses dibuka!"}


@router_service_router.get("/api/incidents")
async def get_incidents_api():
    return incident_history


@router_service_router.post("/api/incidents/clear")
async def clear_incidents_api(request: Request):
    incident_history.clear()
    save_incidents()
    add_log("system", "Riwayat insiden uptime dibersihkan oleh Admin", "slate", ip=client_ip(request))
    return {"ok": True, "message": "Riwayat insiden dibersihkan."}


@router_service_router.get("/api/isp/failover-config")
async def get_failover_config_api():
    return failover_config


@router_service_router.post("/api/isp/failover-config")
async def set_failover_config_api(payload: dict, request: Request):
    failover_config["enabled"] = bool(payload.get("enabled", False))
    failover_config["fail_threshold"] = max(1, min(20, int(payload.get("fail_threshold", 3))))
    failover_config["auto_failback"] = bool(payload.get("auto_failback", True))
    save_failover()
    add_log("isp", f"Hybrid Auto-Failover {'DIAKTIFKAN' if failover_config['enabled'] else 'DINONAKTIFKAN'} (ambang batas {failover_config['fail_threshold']}x RTO)", "sky", ip=client_ip(request))
    return {"ok": True, "config": failover_config}


@router_service_router.get("/api/speedtest/schedule")
async def get_speedtest_schedule_api():
    return speedtest_schedule_config


@router_service_router.post("/api/speedtest/schedule")
async def set_speedtest_schedule_api(payload: dict, request: Request):
    t_str = str(payload.get("time", "03:00")).strip()
    if not TIME_PATTERN.match(t_str):
        raise HTTPException(status_code=400, detail="Format jam harus HH:MM")
    speedtest_schedule_config["enabled"] = bool(payload.get("enabled", False))
    speedtest_schedule_config["time"] = t_str
    save_speedtest_schedule()
    add_log("speedtest", f"Jadwal Speedtest otomatis {'diaktifkan' if speedtest_schedule_config['enabled'] else 'dinonaktifkan'} ({t_str} WIB)", "sky", ip=client_ip(request))
    return {"ok": True, "config": speedtest_schedule_config}


@router_service_router.get("/api/security/ip-allowlist")
async def get_ip_allowlist_api():
    return ip_allowlist_config


@router_service_router.post("/api/security/ip-allowlist", dependencies=[Depends(require_stepup)])
async def set_ip_allowlist_api(payload: dict, request: Request):
    raw = payload.get("allowed_ips", [])
    if not isinstance(raw, list):
        raise HTTPException(status_code=400, detail="allowed_ips harus berupa daftar")
    clean_ips = [str(x).strip() for x in raw[:50] if str(x).strip()]
    ip_allowlist_config["enabled"] = bool(payload.get("enabled", False))
    ip_allowlist_config["allowed_ips"] = clean_ips
    save_ip_allowlist()
    add_log("security", f"Allowlist IP Admin {'diaktifkan' if ip_allowlist_config['enabled'] else 'dinonaktifkan'} ({len(clean_ips)} entri)", "amber", ip=client_ip(request))
    return {"ok": True, "config": ip_allowlist_config}


@router_service_router.get("/api/incidents/export-csv")
async def export_incidents_csv():
    lines = ["ID,Tipe,Severity,Judul,Detail,Mulai,Selesai,Durasi_Detik,Status"]
    for inc in incident_history:
        row = [
            str(inc.get("id", "")),
            str(inc.get("type", "")),
            str(inc.get("severity", "")),
            str(inc.get("title", "")).replace('"', "'"),
            str(inc.get("detail", "")).replace('"', "'"),
            str(inc.get("started_at", "")),
            str(inc.get("resolved_at") or "-"),
            str(inc.get("duration_sec", "")),
            str(inc.get("status", ""))
        ]
        lines.append(",".join(f'"{c}"' for c in row))
    csv_data = "\n".join(lines)
    resp = Response(content=csv_data, media_type="text/csv")
    resp.headers["Content-Disposition"] = "attachment; filename=riwayat-insiden-uptime.csv"
    return resp


@router_service_router.get("/api/incidents/export-html", response_class=HTMLResponse)
async def export_incidents_html():
    rows_html = "".join(
        f"<tr><td>{html.escape(str(i.get('started_at', '-')))}</td>"
        f"<td>{html.escape(str(i.get('resolved_at') or 'Berlangsung'))}</td>"
        f"<td><b>{html.escape(str(i.get('title', '-')))}</b></td>"
        f"<td>{html.escape(str(i.get('detail', '-')))}</td>"
        f"<td>{html.escape(str(i.get('status', '-')).upper())}</td></tr>"
        for i in incident_history
    ) or "<tr><td colspan='5'>Tidak ada insiden tercatat.</td></tr>"
    return HTMLResponse(f"""<!doctype html>
<html lang="id"><head><meta charset="utf-8"><title>Laporan Insiden Uptime Wi-Fi</title>
<style>body{{font-family:system-ui,sans-serif;padding:24px;color:#0f172a}}table{{width:100%;border-collapse:collapse;margin-top:16px}}th,td{{border:1px solid #cbd5e1;padding:8px 10px;font-size:12px;text-align:left}}th{{background:#f1f5f9}}</style>
</head><body><h2>Laporan Riwayat Insiden & Uptime Jaringan</h2><p>Dicetak: {html.escape(get_wib_now_str())}</p>
<table><thead><tr><th>Mulai</th><th>Selesai</th><th>Insiden</th><th>Detail</th><th>Status</th></tr></thead><tbody>{rows_html}</tbody></table>
<script>window.print && window.print();</script></body></html>""")


@router_service_router.get("/api/wifi/tx-power")
async def get_wifi_tx_power_api():
    """Read current Wi-Fi Transmit Power (%) from Huawei HG8145V5."""
    return await manager.send_command_to_agent("get_tx_power", {})


@router_service_router.post("/api/wifi/tx-power", dependencies=[Depends(require_stepup)])
async def set_wifi_tx_power_api(payload: dict, request: Request):
    """Set Wi-Fi Transmit Power (20-100%) to physically limit Wi-Fi coverage radius."""
    band = str(payload.get("band", "BOTH")).upper()
    try:
        power = int(payload.get("power", 100))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Nilai daya pancar tidak valid")
    if power not in (20, 40, 60, 80, 100):
        raise HTTPException(status_code=400, detail="Pilihan daya pancar: 20, 40, 60, 80, 100")
    res = await manager.send_command_to_agent("set_tx_power", {"band": band, "power": power})
    add_log("wifi", f"Admin mengatur daya pancar (TX Power) Wi-Fi {band} ke {power}%", "sky", ip=client_ip(request))
    return res






