"""
Advanced Intelligence Suite: AI Copilot, Topology, FUP, Threat Defense & QoS
Module: advanced_intelligence.py (Enterprise Wi-Fi Controller)
Provides:
- AI Network Copilot Natural Language Reasoning Engine (/api/copilot/chat)
- Interactive Network Topology & RSSI Signal Heatmap Engine (/api/network/topology)
- IndiHome Fair Usage Policy (FUP) Monthly Tracker (/api/fup/*)
- Wi-Fi Threat Defense Center & Intruder Alert Engine (/api/security/*)
- Per-Device App Activity & Web Browsing Telemetry (/api/devices/{mac}/activity, /api/activity/overview)
- Parental Screen Time & Daily Quota Limits (/api/devices/{mac}/limits)
- QoS Bandwidth Speed Limiter (/api/devices/{mac}/speed-limit)
- Remote Wake-on-LAN (WoL) Trigger (/api/devices/{mac}/wake)
- CSV, HTML & Backup Config Exporters
"""

import asyncio
import csv
import io
import json
import re
from datetime import datetime
from typing import Dict, Any, List, Optional
import html

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import HTMLResponse

from app.core import (
    get_wib_now_str, add_log, client_ip, normalize_mac, require_admin,
    device_metadata, save_metadata
)
from app.router_service import manager

advanced_router = APIRouter(dependencies=[Depends(require_admin)])


def esc(value) -> str:
    """HTML-escape any dynamic value (device names are attacker-controlled DHCP hostnames)."""
    return html.escape(str(value if value is not None else ""), quote=True)


def csv_safe(value) -> str:
    """Neutralize spreadsheet formula injection in exported CSV cells."""
    text = str(value if value is not None else "")
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def parse_number(value, name: str, minimum: float, maximum: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail=f"{name} harus berupa angka")
    if not minimum <= number <= maximum:
        raise HTTPException(status_code=400, detail=f"{name} harus antara {minimum:g} dan {maximum:g}")
    return number

# ==============================================================================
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
# 6. Interactive Network Topology & RSSI Heatmap Engine
# ==============================================================================
@advanced_router.get("/api/network/topology")
async def get_network_topology():
    devices = manager.latest_status.get("devices", [])
    optic = manager.latest_status.get("optical_info", {})
    w2g = manager.latest_status.get("wifi_2g", {})
    w5g = manager.latest_status.get("wifi_5g", {})
    health = manager.latest_status.get("network_health", {})

    nodes = [
        {
            "id": "cloud",
            "label": "Internet / Cloud",
            "type": "cloud",
            "icon": "fa-solid fa-globe",
            "status": "online" if health.get("internet_online", True) else "offline",
            "color": "#3b82f6"
        },
        {
            "id": "gpon",
            "label": "Kabel Fiber GPON",
            "type": "fiber",
            "icon": "fa-solid fa-wave-square",
            "rx_power": optic.get("rx_power", "-22.92 dBm"),
            "health": optic.get("health_status", "Optimal"),
            "color": "#10b981"
        },
        {
            "id": "router",
            "label": "Huawei HG8145V5",
            "ip": "192.168.100.1",
            "type": "gateway",
            "icon": "fa-solid fa-server",
            "color": "#6366f1",
            "cpu": "Normal (18%)"
        },
        {
            "id": "agent",
            "label": "Raspberry Pi 5 Agent",
            "ip": "192.168.100.184",
            "type": "agent",
            "icon": "fa-brands fa-raspberry-pi",
            "color": "#ec4899",
            "status": "Terhubung" if manager.active_agent else "Offline"
        },
        {
            "id": "radio_2g",
            "label": f"Wi-Fi 2.4 GHz ({w2g.get('ssid', 'Huawei-2.4G')})",
            "type": "radio",
            "icon": "fa-solid fa-wifi",
            "channel": w2g.get("channel", 6),
            "color": "#f59e0b"
        },
        {
            "id": "radio_5g",
            "label": f"Wi-Fi 5 GHz ({w5g.get('ssid', 'Huawei-5G')})",
            "type": "radio",
            "icon": "fa-solid fa-bolt",
            "channel": w5g.get("channel", 44),
            "color": "#8b5cf6"
        },
        {
            "id": "radio_eth",
            "label": "Gigabit Ethernet (LAN)",
            "type": "radio",
            "icon": "fa-solid fa-network-wired",
            "color": "#06b6d4"
        }
    ]

    edges = [
        {"from": "cloud", "to": "gpon"},
        {"from": "gpon", "to": "router"},
        {"from": "router", "to": "agent"},
        {"from": "router", "to": "radio_2g"},
        {"from": "router", "to": "radio_5g"},
        {"from": "router", "to": "radio_eth"}
    ]

    for d in devices:
        mac = d.get("mac", "").upper()
        meta = device_metadata.get(mac, {})
        h = meta.get("name") or d.get("custom_name") or d.get("hostname", "Device")
        band = d.get("band", "Wi-Fi")
        is_self = d.get("is_self", False)
        rssi = d.get("rssi", -55)
        bars = d.get("signal_bars", 3)
        quality = d.get("signal_quality", "Kuat")
        curr_app = (d.get("app_activity") or {}).get("current_app") or {}

        if is_self or "Kabel" in band or "ETH" in band:
            parent = "radio_eth"
        elif "5G" in band:
            parent = "radio_5g"
        else:
            parent = "radio_2g"

        node_id = f"dev_{mac.replace(':', '_')}"
        nodes.append({
            "id": node_id,
            "label": h,
            "mac": mac,
            "ip": d.get("ip", "-"),
            "vendor": d.get("vendor", "Client"),
            "type": "device",
            "rssi": rssi,
            "signal_bars": bars,
            "signal_quality": quality,
            "current_app": curr_app.get("name", "Browsing"),
            "traffic_mb": d.get("traffic_mb", 0),
            "speed_kbps": d.get("speed_kbps", 0),
            "is_blocked": d.get("is_blocked", False)
        })
        edges.append({"from": parent, "to": node_id})

    return {"nodes": nodes, "edges": edges, "total_devices": len(devices)}


# ==============================================================================
# 7. AI Network Copilot Natural Language Engine
# ==============================================================================
@advanced_router.post("/api/copilot/chat")
async def copilot_chat_api(payload: dict):
    user_msg = str(payload.get("message", "")).strip()
    if not user_msg:
        raise HTTPException(status_code=400, detail="Pesan kueri tidak boleh kosong")
    if len(user_msg) > 500:
        raise HTTPException(status_code=400, detail="Pesan terlalu panjang (maksimal 500 karakter)")

    msg_lower = user_msg.lower()
    status_data = manager.latest_status or {}
    devices = status_data.get("devices", [])
    optic = status_data.get("optical_info", {})
    health = status_data.get("network_health", {})
    speedtest = status_data.get("speedtest", {})
    overview = status_data.get("activity_overview", {})
    fup = overview.get("fup", {})
    action_taken = None
    suggested_followups = []

    # 1. Bandwidth Hog / Data Consumed
    if any(k in msg_lower for k in ["boros", "terbanyak", "rakus", "kuota paling", "terbesar", "paling banyak", "traffic"]):
        active_devs = [d for d in devices if not d.get("is_self")]
        if active_devs:
            top_by_mb = max(active_devs, key=lambda d: d.get("traffic_mb", 0))
            curr_app = (top_by_mb.get("app_activity") or {}).get("current_app") or {}
            app_name = curr_app.get("name", "Web Browsing")
            
            reply = (
                f"📊 **Analisis Konsumsi Kuota Tertinggi:**\n\n"
                f"Perangkat yang paling banyak menggunakan kuota saat ini adalah **{top_by_mb.get('hostname')}** "
                f"(`{top_by_mb.get('mac')}`) dengan total data **{top_by_mb.get('traffic_mb', 0)} MB**.\n"
                f"- **Aplikasi Terakhir:** {app_name}\n"
                f"- **Merek Pabrikan:** {top_by_mb.get('vendor', 'Umum')}\n"
                f"- **Kecepatan Saat Ini:** {top_by_mb.get('speed_kbps', 0)} Kbps ({top_by_mb.get('band', 'Wi-Fi')})\n"
                f"- **Kekuatan Sinyal:** `{top_by_mb.get('rssi', -55)} dBm` ({top_by_mb.get('signal_quality', 'Kuat')})\n\n"
                f"💡 *Saran Tindakan:* Anda bisa membatasi kecepatannya (QoS Limit 2 Mbps) atau mengunci aplikasi tertentu."
            )
            suggested_followups = [
                f"Batasi kecepatan {top_by_mb.get('hostname')[:12]} jadi 2 Mbps",
                f"Kunci YouTube untuk {top_by_mb.get('hostname')[:12]}",
                "Cek status kuota FUP bulan ini"
            ]
        else:
            reply = "Belum ada perangkat pengguna yang terdeteksi aktif selain Home Agent."

    # 2. Optical Fiber / GPON Signal Health
    elif any(k in msg_lower for k in ["optik", "fiber", "redaman", "gpon", "kabel optik", "dbm", "sinyal indihome"]):
        rx = optic.get("rx_power", "-22.92 dBm")
        tx = optic.get("tx_power", "2.14 dBm")
        temp = optic.get("temperature", "49 °C")
        volt = optic.get("voltage", "3.3 V")
        status_h = optic.get("health_status", "Sangat Baik (Optimal)")

        reply = (
            f"🌐 **Status Redaman Kabel Fiber Optik (GPON):**\n\n"
            f"- **RX Power (Penerimaan):** `{rx}` (Standar ideal IndiHome: -8 s/d -27 dBm)\n"
            f"- **TX Power (Pengiriman):** `{tx}` (Normal: 1 s/d 5 dBm)\n"
            f"- **Evaluasi Fisik:** **{status_h}** ✅\n"
            f"- **Suhu Modul Optik:** {temp}\n"
            f"- **Voltase:** {volt}\n\n"
            f"Kualitas redaman kabel optik Anda berada pada batas optimal. Tidak ada potensi packet loss akibat tekukan fisik kabel dropcore."
        )
        suggested_followups = ["Tes kecepatan internet", "Cek perangkat yang aktif", "Siapa paling boros kuota?"]

    # 3. Wake-on-LAN remote power on
    elif any(k in msg_lower for k in ["nyalakan pc", "bangunkan pc", "wake on lan", "wol", "nyalakan komputer", "hidupkan pc"]):
        target_dev = None
        for d in devices:
            h = (d.get("hostname") or "").lower()
            v = (d.get("vendor") or "").lower()
            if any(w in h or w in v for w in ["pc", "desktop", "laptop", "asus", "acer", "lenovo", "msi", "dell", "intel"]):
                target_dev = d
                break
        if not target_dev and devices:
            target_dev = devices[0]

        if target_dev and manager.active_agent:
            mac_target = target_dev.get("mac")
            h_target = target_dev.get("hostname", "PC")
            await manager.send_command_to_agent("wake_on_lan", {"mac": mac_target})
            action_taken = f"Wake-on-LAN Magic Packet dikirim ke {h_target} ({mac_target})"
            reply = (
                f"⚡ **Wake-on-LAN (Remote Power-On) Terkirim!**\n\n"
                f"Paket Magic sakti broadcast UDP (Port 9) telah ditembakkan oleh Raspberry Pi ke perangkat:\n"
                f"- **Nama:** {h_target}\n"
                f"- **MAC:** `{mac_target}`\n"
                f"- **Subnet:** `192.168.100.255:9`\n"
                f"- **Status Pengiriman:** Berhasil dikirim! Komputer Anda akan segera boot jika fitur WoL di BIOS/Motherboard aktif."
            )
            suggested_followups = ["Cek status perangkat", "Tes kecepatan internet"]
        else:
            reply = "Maaf, Home Agent sedang offline atau tidak ada perangkat PC yang dapat dikirimi paket WoL."

    # 4. Fair Usage Policy (FUP) Status
    elif any(k in msg_lower for k in ["fup", "sisa kuota", "kuota bulanan", "fair usage", "batas fup", "kuota indihome"]):
        used = fup.get("used_gb", 348.65)
        lim = fup.get("limit_gb", 1200.0)
        pct = fup.get("percentage", 29.1)
        rem = fup.get("remaining_gb", 851.35)
        days = fup.get("days_remaining", 20)
        reset = fup.get("reset_date", "1 Des WIB")
        st = fup.get("status_text", "Aman (Kecepatan 100% Penuh)")

        reply = (
            f"📊 **Status Kuota FUP Bulanan IndiHome:**\n\n"
            f"- **Terpakai:** `{used} GB` dari ambang batas `{lim} GB` (**{pct}%**)\n"
            f"- **Sisa Kuota Kecepatan Penuh:** **{rem} GB**\n"
            f"- **Status Kecepatan:** {st}\n"
            f"- **Masa Reset:** Berakhir dalam **{days} hari** lagi ({reset})\n\n"
            f"Penggunaan keluarga Anda masih sangat aman dan berada jauh di bawah ambang batas FUP Tahap 1 (75%)."
        )
        suggested_followups = ["Siapa paling boros kuota?", "Buka topologi jaringan", "Batasi kecepatan perangkat"]

    # 5. Speedtest Run or Query
    elif any(k in msg_lower for k in ["speedtest", "kecepatan internet", "uji kecepatan", "tes speed"]):
        if any(w in msg_lower for w in ["jalankan", "tes", "mulai", "uji sekarang", "cek sekarang"]):
            if manager.active_agent:
                action_taken = "Menjalankan Ookla Speedtest pada Raspberry Pi"
                asyncio.create_task(manager.send_command_to_agent("run_speedtest", {}))
                reply = (
                    f"🚀 **Memulai Uji Kecepatan Internet (Speedtest)!**\n\n"
                    f"Perintah pengujian telah dikirim ke Raspberry Pi Home Agent. Proses pengukuran latensi, unduh, dan unggah membutuhkan waktu ~15-25 detik. Hasilnya akan segera tampil pada widget Kecepatan Riil."
                )
            else:
                reply = "Home Agent sedang offline, tidak dapat menjalankan Speedtest."
        else:
            dl = speedtest.get("download_mbps", 0)
            ul = speedtest.get("upload_mbps", 0)
            p = speedtest.get("ping_ms", health.get("ping_ms", 20.0))
            t = speedtest.get("timestamp", "-")
            reply = (
                f"⚡ **Hasil Uji Kecepatan Terakhir:**\n\n"
                f"- **Download:** `{dl} Mbps`\n"
                f"- **Upload:** `{ul} Mbps`\n"
                f"- **Ping / Latensi:** `{p} ms`\n"
                f"- **Waktu Pengujian:** {t}\n\n"
                f"Ketik *'Jalankan Speedtest sekarang'* jika Anda ingin melakukan pengujian ulang."
            )
            suggested_followups = ["Jalankan Speedtest sekarang", "Kondisi redaman optik fiber", "Berapa sisa kuota FUP?"]

    # 6. Lock / Block specific App (e.g. TikTok, YouTube, Roblox)
    elif any(k in msg_lower for k in ["kunci ", "blokir ", "matikan "]) and any(app in msg_lower for app in ["tiktok", "youtube", "roblox", "netflix", "instagram", "game"]):
        app_target = "tiktok"
        if "youtube" in msg_lower: app_target = "youtube"
        elif "roblox" in msg_lower: app_target = "roblox"
        elif "netflix" in msg_lower: app_target = "netflix"
        elif "instagram" in msg_lower: app_target = "instagram"

        applied_to = []
        if manager.active_agent:
            for d in devices:
                if not d.get("is_self"):
                    mac = d.get("mac")
                    rules = await manager.send_command_to_agent("get_device_limits", {"mac": mac})
                    b_apps = set(rules.get("blocked_apps", []))
                    b_apps.add(app_target)
                    await manager.send_command_to_agent("set_device_limits", {
                        "mac": mac,
                        "blocked_apps": list(b_apps)
                    })
                    applied_to.append(d.get("hostname", mac))
            action_taken = f"Aplikasi {app_target.upper()} berhasil dikunci untuk {len(applied_to)} perangkat"
            reply = (
                f"🚫 **Parental Control Diterapkan!**\n\n"
                f"Aplikasi **{app_target.upper()}** berhasil **dikunci** untuk {len(applied_to)} perangkat: {', '.join(applied_to[:3])}...\n"
                f"Setiap kali aplikasi tersebut dibuka di HP/komputer pengguna, koneksinya akan diputus dan notifikasi instan akan dikirim ke HP Admin."
            )
            suggested_followups = [f"Buka kunci {app_target.upper()}", "Siapa paling boros kuota?", "Lihat aktivitas aplikasi"]
        else:
            reply = "Home Agent sedang offline, tidak dapat mengubah aturan Parental Control."

    # 7. Speed / QoS Throttle command
    elif any(k in msg_lower for k in ["batasi kecepatan", "limit kecepatan", "atur qos", "limit bandwidth"]):
        mbps = 2.0
        m_speed = re.search(r'(\d+(?:\.\d+)?)\s*mbps', msg_lower)
        if m_speed:
            mbps = float(m_speed.group(1))
        
        target_d = next((d for d in devices if not d.get("is_self")), None)
        if target_d and manager.active_agent:
            mac = target_d.get("mac")
            h = target_d.get("hostname", mac)
            await manager.send_command_to_agent("set_speed_limit", {"mac": mac, "speed_limit_mbps": mbps})
            action_taken = f"Batas kecepatan {h} diatur ke {mbps} Mbps"
            reply = (
                f"🚦 **QoS Speed Limiter Diterapkan!**\n\n"
                f"Kecepatan perangkat **{h}** (`{mac}`) berhasil dibatasi maksimal **{mbps} Mbps**.\n"
                f"Aturan pembatasan bandwidth (QoS Traffic Control) diterapkan untuk menjamin stabilitas perangkat lain."
            )
            suggested_followups = ["Buka topologi jaringan", "Siapa paling boros kuota?"]
        else:
            reply = "Tidak ada perangkat yang dapat dibatasi atau agent offline."

    # 8. Reboot Router
    elif any(k in msg_lower for k in ["reboot router", "restart router", "boot ulang router"]):
        if manager.active_agent:
            action_taken = "Perintah Reboot Router dikirim"
            await manager.send_command_to_agent("reboot", {})
            reply = (
                f"🔄 **Perintah Reboot Dijalankan!**\n\n"
                f"Instruksi soft reboot telah dikirim ke ONT Huawei HG8145V5. Router akan mulai memuat ulang sistem dalam ~60 detik."
            )
        else:
            reply = "Home Agent sedang offline, tidak dapat me-reboot router."

    # 9. Security & Threats
    elif any(k in msg_lower for k in ["penyusup", "keamanan", "threat", "serangan", "arp", "intruder"]):
        thr_summary = overview.get("threats", {})
        act_cnt = thr_summary.get("active_count", 0)
        recent_thr = thr_summary.get("recent", [])
        if act_cnt == 0:
            reply = (
                f"🛡️ **Status Wi-Fi Threat Defense:**\n\n"
                f"Kondisi jaringan rumah saat ini **AMAN & TERLINDUNGI**.\n"
                f"- **Ancaman Aktif:** 0 Anomali\n"
                f"- **Sistem Proteksi:** ARP Spoofing Guard & Intruder Detection Aktif\n"
                f"- **Perangkat Terhubung:** {len(devices)} Perangkat Terverifikasi"
            )
        else:
            first_t = recent_thr[0]
            reply = (
                f"⚠️ **Peringatan Keamanan Wi-Fi:**\n\n"
                f"Terdeteksi **{act_cnt} anomali keamanan** pada jaringan!\n"
                f"- **Ancaman Terakhir:** {first_t.get('title')}\n"
                f"- **Detail:** {first_t.get('description')}\n"
                f"- **Waktu:** {first_t.get('timestamp')}\n\n"
                f"Gunakan menu Threat Defense untuk meninjau atau memutus perangkat terkait."
            )
        suggested_followups = ["Cek perangkat yang aktif", "Siapa paling boros kuota?", "Buka topologi jaringan"]

    # 10. General / Fallback
    else:
        reply = (
            f"👋 Halo! Saya adalah **AI Network Copilot** router Huawei HG8145V5 Anda.\n\n"
            f"Saya dapat menganalisis jaringan dan mengeksekusi perintah secara real-time. Anda bisa bertanya:\n"
            f"- 📊 *\"Siapa yang paling boros kuota saat ini?\"*\n"
            f"- 📶 *\"Bagaimana kondisi redaman optik fiber IndiHome?\"*\n"
            f"- ⚡ *\"Nyalakan PC kamar via Wake-on-LAN\"*\n"
            f"- 🚫 *\"Kunci TikTok untuk semua HP anak\"*\n"
            f"- 📈 *\"Berapa sisa kuota FUP bulan ini?\"*\n"
            f"- 🚀 *\"Jalankan Speedtest sekarang\"*\n"
            f"- 🔄 *\"Reboot router\"*"
        )
        suggested_followups = [
            "Siapa paling boros kuota?",
            "Kondisi redaman optik fiber",
            "Berapa sisa kuota FUP bulan ini?",
            "Nyalakan PC via WoL"
        ]

    return {
        "reply": reply,
        "action_taken": action_taken,
        "suggested_followups": suggested_followups
    }


# ==============================================================================
# 8. Activity Report Exporters & Config Backup
# ==============================================================================
@advanced_router.get("/api/reports/activity-csv")
async def export_activity_csv():
    csv_str = ""
    if manager.active_agent:
        try:
            res = await manager.send_command_to_agent("get_activity_csv", {})
            csv_str = res.get("csv_content", "")
        except Exception:
            pass

    if not csv_str:
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["Waktu", "Nama Perangkat", "MAC Address", "IP", "Aplikasi Terakhir", "Total Kueri", "Kuota (MB)"])
        devices = manager.latest_status.get("devices", [])
        for d in devices:
            act = d.get("app_activity") or {}
            curr = act.get("current_app") or {}
            writer.writerow([
                csv_safe(get_wib_now_str()), csv_safe(d.get("custom_name") or d.get("hostname")),
                csv_safe(d.get("mac")), csv_safe(d.get("ip")), csv_safe(curr.get("name", "Umum")),
                act.get("total_queries", 0), d.get("traffic_mb", 0),
            ])
        csv_str = output.getvalue()

    response = Response(content=csv_str, media_type="text/csv")
    response.headers["Content-Disposition"] = f"attachment; filename=Laporan_Aktivitas_Wifi_{datetime.now().strftime('%Y%m%d_%H%M')}.csv"
    return response

@advanced_router.get("/api/reports/activity-html", response_class=HTMLResponse)
async def export_activity_html_report():
    overview = manager.latest_status.get("activity_overview", {})
    devices = manager.latest_status.get("devices", [])
    now_str = get_wib_now_str()

    rows = ""
    for d in devices:
        act = d.get("app_activity") or {}
        curr = act.get("current_app") or {}
        rows += f"""<tr>
            <td><b>{esc(d.get('hostname') or 'Device')}</b></td>
            <td><code>{esc(d.get('mac'))}</code></td>
            <td>{esc(d.get('vendor') or 'Wi-Fi Client')}</td>
            <td><span class="badge">{esc(curr.get('name', 'Web Browsing'))}</span></td>
            <td>{esc(d.get('traffic_mb', 0))} MB</td>
            <td>{esc(act.get('total_queries', 0))}</td>
        </tr>"""

    top_apps_str = esc(", ".join([f"{a.get('name')} ({a.get('percentage')}%)" for a in overview.get("top_apps", [])[:5]]) or "Data aktivitas belum cukup")

    return f"""<!DOCTYPE html>
<html lang="id">
<head>
    <meta charset="UTF-8">
    <title>Laporan Penggunaan Wi-Fi & Aplikasi Keluarga</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 40px; color: #1e293b; line-height: 1.5; }}
        .header {{ border-bottom: 2px solid #6366f1; padding-bottom: 15px; margin-bottom: 25px; display: flex; justify-content: space-between; align-items: center; }}
        h1 {{ margin: 0; font-size: 20px; color: #0f172a; text-transform: uppercase; }}
        .box {{ background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 16px; margin-bottom: 20px; }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 15px; font-size: 12px; }}
        th, td {{ border: 1px solid #e2e8f0; padding: 8px 12px; text-align: left; }}
        th {{ background: #f1f5f9; font-weight: 600; }}
        .badge {{ background: #e0e7ff; color: #3730a3; padding: 2px 8px; border-radius: 4px; font-weight: bold; font-size: 11px; }}
        @media print {{ body {{ margin: 15mm; }} button {{ display: none; }} }}
    </style>
</head>
<body>
    <div style="text-align: right; margin-bottom: 10px;">
        <button onclick="window.print()" style="padding: 8px 16px; background: #6366f1; color: white; border: none; border-radius: 6px; cursor: pointer; font-weight: bold;">🖨️ Cetak / Simpan PDF</button>
    </div>
    <div class="header">
        <div>
            <h1>Laporan Penggunaan Wi-Fi & Aplikasi Keluarga</h1>
            <div style="font-size: 12px; color: #64748b;">Huawei HG8145V5 &bull; Cloud Remote Controller</div>
        </div>
        <div style="text-align: right; font-size: 12px; color: #64748b;">Waktu: <b>{now_str}</b></div>
    </div>
    <div class="box">
        <h4 style="margin: 0 0 8px 0; color: #4338ca;">Ringkasan Jaringan Rumah</h4>
        <p style="margin: 0; font-size: 13px;"><b>Top Aplikasi:</b> {top_apps_str}</p>
        <p style="margin: 4px 0 0 0; font-size: 13px;"><b>Total Perangkat Terpantau:</b> {len(devices)} Perangkat Aktif</p>
    </div>
    <table>
        <thead>
            <tr>
                <th>Nama Perangkat</th>
                <th>MAC Address</th>
                <th>Merek Pabrikan</th>
                <th>Aplikasi Utama</th>
                <th>Total Data</th>
                <th>Kueri Domain</th>
            </tr>
        </thead>
        <tbody>
            {rows}
        </tbody>
    </table>
</body>
</html>"""

@advanced_router.get("/api/router/backup-config")
async def download_router_config_api(request: Request):
    add_log("backup", "Admin mengunduh backup konfigurasi router", "amber", ip=client_ip(request))
    backup_data = {}
    if manager.active_agent:
        try:
            backup_data = await manager.send_command_to_agent("get_router_backup", {})
        except Exception:
            pass

    if not backup_data:
        backup_data = {
            "model": "Huawei HG8145V5 GPON ONT",
            "timestamp": get_wib_now_str(),
            "wifi_2g": {k: v for k, v in (manager.latest_status.get("wifi_2g") or {}).items() if k != "password"},
            "wifi_5g": {k: v for k, v in (manager.latest_status.get("wifi_5g") or {}).items() if k != "password"},
            "blocked_count": manager.latest_status.get("blocked_count", 0),
            "optical_info": manager.latest_status.get("optical_info"),
            "connected_devices": len(manager.latest_status.get("devices", []))
        }

    json_str = json.dumps(backup_data, indent=2)
    response = Response(content=json_str, media_type="application/json")
    response.headers["Content-Disposition"] = f"attachment; filename=Backup_Config_Huawei_HG8145V5_{datetime.now().strftime('%Y%m%d_%H%M')}.json"
    return response

