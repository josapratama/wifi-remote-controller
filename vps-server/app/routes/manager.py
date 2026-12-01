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

