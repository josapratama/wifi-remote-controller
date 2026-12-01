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






