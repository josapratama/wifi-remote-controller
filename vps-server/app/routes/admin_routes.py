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


@router_service_router.get("/api/system/health-check")
@router_service_router.post("/api/system/health-check")
async def system_health_check_api(request: Request):
    """Run end-to-end live diagnostic across VPS gateway, Pi Agent, Huawei router, DNS proxy, and interceptor."""
    if not manager.active_agent:
        return {
            "ok": False,
            "vps_gateway": "online",
            "agent_connected": False,
            "checks": {},
            "message": "Home Agent sedang offline — tidak dapat memeriksa router lokal.",
        }
    res = await manager.send_command_to_agent("system_health_check", {})
    add_log("system", "Diagnostik Sistem End-to-End dijalankan oleh Admin", "sky", ip=client_ip(request))
    return {
        "ok": bool(res.get("success", True)),
        "vps_gateway": "online",
        "agent_connected": True,
        "checked_at": res.get("checked_at", get_wib_now_str()),
        "checks": res.get("checks", {}),
    }


# ==============================================================================
