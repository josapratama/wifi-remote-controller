import asyncio
import html
import json
import os
import random
import re
import secrets
import time
import uuid
from typing import Dict, Any, List, Optional

from fastapi import Depends, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse

from app.notify import notify_admin
from app.core import (
    require_stepup,
    device_metadata, device_rssi_history, schedules, telegram_config, activity_logs,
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
    send_telegram_notification,
)
from app.routes.manager import (
    TIME_PATTERN, ALLOWED_GROUPS, normalize_band, find_device,
    manager, router_service_router, public_router,
)

# Device Management Endpoints
@router_service_router.get("/api/devices/{mac}/rssi-history")
async def get_device_rssi_history_api(mac: str):
    clean_mac = normalize_mac(mac)
    return {"mac": clean_mac, "history": device_rssi_history.get(clean_mac, [])}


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
