import asyncio
import csv
import html
import io
import json
import re
from datetime import datetime
from typing import Dict, Any, List, Optional

from fastapi import Depends, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse

from app.core import (
    get_wib_now_str, add_log, client_ip, normalize_mac, require_admin,
    device_metadata, save_metadata,
)
from app.router_service import manager
from app.intelligence.common import advanced_router, esc, csv_safe, parse_number

# 1. App Activity Monitoring & Parental Quota/Screen Time Endpoints
# ==============================================================================
@advanced_router.get("/api/devices/{mac}/activity")
async def get_device_activity(mac: str):
    mac = normalize_mac(mac)
    if manager.active_agent:
        try:
            return await manager.send_command_to_agent("get_device_activity", {"mac": mac})
        except Exception:
            pass

    for d in manager.latest_status.get("devices", []):
        if d.get("mac") == mac:
            return d.get("app_activity") or {
                "mac": mac,
                "has_data": False,
                "current_app": None,
                "app_breakdown": [],
                "recent_logs": []
            }
    return {"mac": mac, "has_data": False, "current_app": None, "app_breakdown": [], "recent_logs": []}

@advanced_router.get("/api/activity/overview")
async def get_global_activity_overview():
    if manager.active_agent:
        try:
            return await manager.send_command_to_agent("get_activity_overview", {})
        except Exception:
            pass
    return manager.latest_status.get("activity_overview", {
        "total_devices_tracked": len(manager.latest_status.get("devices", [])),
        "total_queries_recorded": 0,
        "total_blocked_app_attempts": 0,
        "top_apps": [],
        "devices": [],
        "bandwidth_waveform": []
    })

@advanced_router.get("/api/devices/{mac}/limits")
async def get_device_limits_api(mac: str):
    mac = normalize_mac(mac)
    if manager.active_agent:
        try:
            return await manager.send_command_to_agent("get_device_limits", {"mac": mac})
        except Exception:
            pass
    return {
        "mac": mac,
        "blocked_apps": [],
        "max_daily_quota_mb": 0,
        "max_screen_time_mins": 0,
        "quota_used_mb": 0.0,
        "screen_time_mins": 0,
        "smart_alerts": True,
        "speed_limit_mbps": 0.0
    }

@advanced_router.post("/api/devices/{mac}/limits")
async def set_device_limits_api(mac: str, payload: dict):
    mac = normalize_mac(mac)
    blocked_apps = payload.get("blocked_apps", [])
    if not isinstance(blocked_apps, list):
        raise HTTPException(status_code=400, detail="blocked_apps harus berupa daftar")
    clean = {
        "mac": mac,
        "blocked_apps": [str(a).lower()[:30] for a in blocked_apps[:50]],
        "max_daily_quota_mb": int(parse_number(payload.get("max_daily_quota_mb", 0) or 0, "Kuota harian", 0, 10_000_000)),
        "max_screen_time_mins": int(parse_number(payload.get("max_screen_time_mins", 0) or 0, "Waktu layar", 0, 1440)),
        "smart_alerts": bool(payload.get("smart_alerts", True)),
    }
    res = await manager.send_command_to_agent("set_device_limits", clean)
    add_log("limits", f"Batas kuota/waktu layar perangkat {mac} diperbarui oleh Admin", "purple")
    await manager.broadcast_to_browsers()
    return res


# ==============================================================================
# 2. Remote Wake-on-LAN (WoL) Trigger API
# ==============================================================================
@advanced_router.post("/api/devices/{mac}/wake")
async def wake_on_lan_api(mac: str, request: Request, payload: dict = None):
    mac = normalize_mac(mac)
    res = await manager.send_command_to_agent("wake_on_lan", {"mac": mac})
    add_log("wol", f"Paket Magic Wake-on-LAN dikirim ke {mac}", "cyan", ip=client_ip(request))
    return res


# ==============================================================================
# 3. QoS Bandwidth Speed Limiter API
# ==============================================================================
@advanced_router.post("/api/devices/{mac}/speed-limit")
async def set_device_speed_limit_api(mac: str, payload: dict):
    mac = normalize_mac(mac)
    raw_mbps = payload.get("speed_limit_mbps")
    if raw_mbps is None and payload.get("speed_limit_kbps") is not None:
        raw_mbps = float(payload.get("speed_limit_kbps") or 0) / 1024.0
    speed = parse_number(raw_mbps or 0.0, "Batas kecepatan", 0, 1000)
    res = await manager.send_command_to_agent("set_speed_limit", {"mac": mac, "speed_limit_mbps": speed})
    meta = device_metadata.setdefault(mac, {})
    meta["speed_limit_mbps"] = speed
    save_metadata()
    speed_text = f"{speed} Mbps" if speed > 0 else "Tanpa Batas (Unlimited)"
    add_log("qos", f"Batas kecepatan perangkat {mac} diatur ke {speed_text}", "yellow")
    await manager.broadcast_to_browsers()
    return res


# ==============================================================================
# 4. IndiHome Fair Usage Policy (FUP) APIs
# ==============================================================================
@advanced_router.get("/api/fup/status")
async def get_fup_status_api():
    if manager.active_agent:
        try:
            return await manager.send_command_to_agent("get_fup_status", {})
        except Exception:
            pass
    overview = manager.latest_status.get("activity_overview", {})
    return overview.get("fup", {
        "period": "Bulan Berjalan",
        "used_gb": 0.0,
        "limit_gb": 1200.0,
        "remaining_gb": 1200.0,
        "percentage": 0.0,
        "days_remaining": 0,
        "reset_date": "Tanggal 1 setiap bulan",
        "status_text": "Menunggu Telemetri Home Agent",
        "color": "slate"
    })

@advanced_router.post("/api/fup/config")
async def set_fup_config_api(payload: dict):
    limit_gb = parse_number(payload.get("monthly_limit_gb", 1200.0), "Batas FUP", 1, 100000)
    res = await manager.send_command_to_agent("set_fup_config", {"monthly_limit_gb": limit_gb})
    add_log("fup", f"Ambang batas kuota FUP bulanan diatur ke {limit_gb} GB", "blue")
    await manager.broadcast_to_browsers()
    return res


# ==============================================================================
# 5. Security & Wi-Fi Threat Defense APIs
# ==============================================================================
@advanced_router.get("/api/security/threats")
async def get_threat_logs_api():
    if manager.active_agent:
        try:
            return await manager.send_command_to_agent("get_threat_logs", {})
        except Exception:
            pass
    overview = manager.latest_status.get("activity_overview", {})
    return overview.get("threats", {"active_count": 0, "recent": []})

@advanced_router.post("/api/security/threats/dismiss")
async def dismiss_threat_api(payload: dict):
    tid = payload.get("id", "")
    res = await manager.send_command_to_agent("dismiss_threat", {"id": tid})
    return res


# ==============================================================================
