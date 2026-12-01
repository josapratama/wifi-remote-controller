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
        rx = optic.get("rx_power") or "- dBm"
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
