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
    send_telegram_notification,
)
from app.routes.manager import (
    TIME_PATTERN, ALLOWED_GROUPS, normalize_band, find_device,
    manager, router_service_router, public_router,
)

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
