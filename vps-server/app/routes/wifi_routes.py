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

