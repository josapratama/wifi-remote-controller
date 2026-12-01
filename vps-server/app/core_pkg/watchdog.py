import asyncio
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, WebSocket
from fastapi.responses import HTMLResponse

from app.core_pkg.state import *  # noqa: F401,F403
from app.core_pkg.state import _get_secret, _hash_sid, _read_json, _write_json  # noqa: F401

# ==============================================================================
# Background Automation Workers
# ==============================================================================
async def _send_agent_command(agent_manager, action: str, payload: dict) -> None:
    try:
        await agent_manager.send_command_to_agent(action, payload)
    except Exception as e:
        print(f"Scheduler command '{action}' failed: {e}", flush=True)


async def _run_background_speedtest(agent_manager):
    try:
        res = await agent_manager.send_command_to_agent("run_speedtest", {})
        if isinstance(res, dict) and res.get("download_mbps"):
            entry = dict(res)
            entry["time"] = get_wib_now_str()
            speedtest_history.insert(0, entry)
            del speedtest_history[50:]
            save_speedtest()
            add_log("speedtest", f"Hasil Speedtest Otomatis (6 Jam): Download {res.get('download_mbps')} Mbps, Upload {res.get('upload_mbps')} Mbps, Ping {res.get('ping_ms')} ms", "emerald")
            await agent_manager.broadcast_to_browsers()
    except Exception as e:
        print(f"Background speedtest error: {e}", flush=True)


last_device_rssi: Dict[str, float] = {}
rssi_anomaly_cooldown: Dict[str, float] = {}
last_auto_health_check: float = 0.0
last_health_alert_time: float = 0.0


async def run_background_scheduler(agent_manager):
    """Periodic worker: guest expiration, bedtime enforcement, grace period warnings, boost expiration, speedtest & optical watchdog."""
    global last_telemetry_time, optical_alert_sent, last_speedtest_time, last_auto_health_check, last_health_alert_time
    await asyncio.sleep(5)
    while True:
        try:
            now_ts = time.time()

            # --- 1. Guest timers ---
            expired_guests = []
            for mac, meta in list(device_metadata.items()):
                expires_at = meta.get("guest_expires_at")
                if expires_at and now_ts >= expires_at:
                    meta.pop("guest_expires_at", None)
                    expired_guests.append(mac)

            if expired_guests:
                save_metadata()
                for exp_mac in expired_guests:
                    add_log("timer", f"Akses sementara tamu {exp_mac} telah habis. Otomatis diblokir.", "amber")
                    await _send_agent_command(agent_manager, "block_device", {"mac": exp_mac})
                await agent_manager.broadcast_to_browsers()

            # --- 2. Gaming / Work Boost Mode Auto-Expiration ---
            if boost_state.get("active") and boost_state.get("expires_at", 0) > 0:
                if now_ts >= boost_state["expires_at"]:
                    boost_state["active"] = False
                    boost_state["target_mac"] = ""
                    add_log("boost", "Durasi Prioritas Gaming/Work Boost selesai. Pengaturan bandwidth dinormalkan kembali.", "sky")
                    # Restore previous speeds
                    for b_mac, prev_speed in boost_state.get("previous_limits", {}).items():
                        await _send_agent_command(agent_manager, "set_speed_limit", {"mac": b_mac, "speed_limit_mbps": prev_speed})
                    boost_state["previous_limits"] = {}
                    await agent_manager.broadcast_to_browsers()

            # --- 3. Bedtime schedules with 5-Minute Grace Period Warning ---
            wib_time = get_wib_datetime()
            curr_hm = wib_time.strftime("%H:%M")
            curr_mins = wib_time.hour * 60 + wib_time.minute
            should_block: Dict[str, str] = {}

            for s in schedules:
                if not s.get("enabled", True):
                    continue
                start = s.get("start_time", "22:00")
                end = s.get("end_time", "05:00")
                target_mac = (s.get("target_mac") or "").upper()
                if not target_mac:
                    continue

                try:
                    s_h, s_m = map(int, start.split(":"))
                    start_mins = s_h * 60 + s_m
                    diff_mins = (start_mins - curr_mins) % 1440
                    # 5-Minute Grace Warning
                    if 0 < diff_mins <= 5:
                        warn_key = f"{target_mac}_{start}"
                        if warn_key not in schedule_warned_macs:
                            schedule_warned_macs.add(warn_key)
                            dev_name = device_metadata.get(target_mac, {}).get("name") or target_mac
                            add_log("schedule", f"Peringatan Jam Tidur: Perangkat {dev_name} akan diputus dalam {diff_mins} menit!", "amber")
                            # Trigger TTS Voice alert on Pi
                            await _send_agent_command(agent_manager, "voice_announce", {
                                "message": f"Perhatian, jadwal jam tidur untuk perangkat {dev_name} akan dimulai dalam 5 menit."
                            })
                except Exception:
                    pass

                if start <= end:
                    in_window = start <= curr_hm < end
                else:
                    in_window = curr_hm >= start or curr_hm < end
                if in_window:
                    should_block.setdefault(target_mac, s.get("name") or "Jam Tidur")

            for mac, name in should_block.items():
                if mac not in schedule_blocked_macs:
                    schedule_blocked_macs.add(mac)
                    dev_name = device_metadata.get(mac, {}).get("name") or mac
                    add_log("schedule", f"Jadwal '{name}' aktif! Memblokir {dev_name} ({mac}).", "indigo")
                    await _send_agent_command(agent_manager, "block_device", {"mac": mac})

            for mac in list(schedule_blocked_macs - set(should_block)):
                schedule_blocked_macs.discard(mac)
                dev_name = device_metadata.get(mac, {}).get("name") or mac
                add_log("schedule", f"Jadwal jam tidur selesai. Akses {dev_name} ({mac}) dibuka kembali.", "emerald")
                await _send_agent_command(agent_manager, "unblock_device", {"mac": mac})

            # Clean up old warning keys when outside grace window
            if len(schedule_warned_macs) > 50:
                schedule_warned_macs.clear()

            # --- 4. Proactive GPON Optical Watchdog & Incident Tracking ---
            optic = agent_manager.latest_status.get("optical_info", {})
            rx_pwr_str = optic.get("rx_power", "")
            try:
                nums = re.findall(r"[-+]?\d*\.?\d+", str(rx_pwr_str))
                if nums:
                    rx_val = float(nums[0])
                    if rx_val < -26.5 and not optical_alert_sent:
                        optical_alert_sent = True
                        add_log("security", f"ALARM REDAMAN FIBER: Sinyal GPON memburuk ({rx_val} dBm)! Potensi kabel tertekuk/kotor.", "rose")
                        record_incident("optical", "critical", "Redaman Fiber Optik Kritis", f"RX Power turun ke {rx_val} dBm (ambang batas -26.5 dBm)")
                        await _send_agent_command(agent_manager, "optical_alarm", {
                            "rx_power": rx_val,
                            "message": f"⚠️ ALARM FIBER OPTIK: Redaman kabel GPON terdeteksi kritis ({rx_val} dBm). Segera periksa kabel patchcord rumah!"
                        })
                    elif rx_val >= -25.5 and optical_alert_sent:
                        optical_alert_sent = False
                        resolve_incident("optical")
                        add_log("system", f"Redaman kabel fiber kembali normal ({rx_val} dBm).", "emerald")
            except Exception:
                pass

            # --- 4b. Smart Auto-Quarantine Unknown Devices ---
            if quarantine_config.get("enabled") and agent_manager.active_agent:
                known = set(m.upper() for m in quarantine_config.get("known_macs", []))
                quarantined_list = quarantine_config.get("quarantined", [])
                quarantined_macs = {q.get("mac", "").upper() for q in quarantined_list}
                q_changed = False
                for d in agent_manager.latest_status.get("devices", []):
                    d_mac = str(d.get("mac", "")).upper()
                    if not d_mac or d.get("is_self") or d.get("is_blocked"):
                        continue
                    if d_mac in known or d_mac in device_metadata or d_mac in quarantined_macs:
                        continue
                    # Unknown new device -> Auto-quarantine!
                    d_name = d.get("hostname") or d.get("vendor") or "Perangkat Asing"
                    quarantined_list.insert(0, {
                        "mac": d_mac,
                        "name": d_name,
                        "ip": d.get("ip", "-"),
                        "detected_at": get_wib_now_str()
                    })
                    del quarantined_list[50:]
                    quarantined_macs.add(d_mac)
                    q_changed = True
                    add_log("security", f"AUTO-KARANTINA: Perangkat baru tak dikenal '{d_name}' ({d_mac}) diblokir sementara.", "amber")
                    record_incident("quarantine", "warning", f"Perangkat Baru Dikarantina: {d_name}", f"MAC {d_mac} ({d.get('ip', '-')}) diblokir otomatis menunggu persetujuan Admin.")
                    await _send_agent_command(agent_manager, "block_device", {"mac": d_mac})
                    asyncio.create_task(send_telegram_notification(
                        f"🛡️ <b>AUTO-KARANTINA PERANGKAT BARU</b>\n\n"
                        f"📱 <b>Perangkat:</b> {d_name}\n"
                        f"🔢 <b>MAC:</b> <code>{d_mac}</code>\n"
                        f"🌐 <b>IP:</b> {d.get('ip', '-')}\n\n"
                        f"Perangkat diblokir sementara. Setujui melalui dashboard jika ini perangkat Anda."
                    ))
                if q_changed:
                    save_quarantine()

            # --- 4b-2. Per-Device Max Distance (RSSI Estimate) Auto-Blocker ---
            if agent_manager.active_agent:
                for d in agent_manager.latest_status.get("devices", []):
                    d_mac = str(d.get("mac", "")).upper()
                    if not d_mac or d.get("is_self") or d.get("is_blocked"):
                        distance_violation_counts.pop(d_mac, None)
                        continue
                    meta = device_metadata.get(d_mac, {})
                    max_dist = float(meta.get("max_distance_m") or 0)
                    curr_dist = d.get("distance_m")
                    if max_dist > 0 and curr_dist is not None and float(curr_dist) > 0:
                        if float(curr_dist) > max_dist:
                            distance_violation_counts[d_mac] = distance_violation_counts.get(d_mac, 0) + 1
                            if distance_violation_counts[d_mac] >= 2:
                                distance_violation_counts[d_mac] = 0
                                d_name = meta.get("name") or d.get("hostname") or d_mac
                                d_rssi = d.get("rssi", "-")
                                add_log(
                                    "security",
                                    f"BATAS JARAK: {d_name} ({d_mac}) di luar jangkauan (~{curr_dist}m > batas {max_dist}m, RSSI {d_rssi} dBm). Akses diputus.",
                                    "amber"
                                )
                                record_incident(
                                    "distance_limit",
                                    "warning",
                                    f"Batas Jarak Terlampaui: {d_name}",
                                    f"Estimasi jarak ~{curr_dist}m ({d_rssi} dBm) melebihi batas {max_dist}m."
                                )
                                await _send_agent_command(agent_manager, "block_device", {"mac": d_mac})
                                d["is_blocked"] = True
                                asyncio.create_task(send_telegram_notification(
                                    f"📏 <b>BATAS JARAK PERANGKAT TERLAMPAUI</b>\n\n"
                                    f"📱 <b>Perangkat:</b> {d_name} (<code>{d_mac}</code>)\n"
                                    f"📍 <b>Estimasi Jarak:</b> ~{curr_dist} meter (RSSI {d_rssi} dBm)\n"
                                    f"🚧 <b>Batas Maksimal:</b> {max_dist} meter\n\n"
                                    f"Perangkat telah diputus otomatis. Buka blokir dari dashboard saat kembali mendekat."
                                ))
                        else:
                            distance_violation_counts[d_mac] = 0

                    # RSSI drop / weak signal anomaly detection (15 min cooldown per MAC)
                    try:
                        rssi_num = int(float(d.get("rssi"))) if d.get("rssi") not in (None, "", "-") else None
                    except (TypeError, ValueError):
                        rssi_num = None
                    if rssi_num is not None and -110 <= rssi_num <= -10:
                        prev_rssi = last_device_rssi.get(d_mac)
                        if prev_rssi is None:
                            last_device_rssi[d_mac] = float(rssi_num)
                        else:
                            drop_dbm = prev_rssi - rssi_num
                            last_alert = rssi_anomaly_cooldown.get(d_mac, 0.0)
                            if (drop_dbm >= 18 or rssi_num <= -83) and (now_ts - last_alert >= 900):
                                rssi_anomaly_cooldown[d_mac] = now_ts
                                d_name = meta.get("name") or d.get("hostname") or d_mac
                                dist_str = f" (~{curr_dist}m)" if curr_dist else ""
                                add_log(
                                    "rssi",
                                    f"ANOMALI SINYAL: {d_name} ({d_mac}) turun ke {rssi_num} dBm{dist_str} (sebelumnya {round(prev_rssi)} dBm).",
                                    "amber"
                                )
                                record_incident(
                                    "rssi_anomaly",
                                    "warning",
                                    f"Anomali Sinyal / Jarak: {d_name}",
                                    f"RSSI turun ke {rssi_num} dBm{dist_str} dari baseline {round(prev_rssi)} dBm."
                                )
                            # Smooth baseline slowly so genuine movement updates baseline over time
                            last_device_rssi[d_mac] = round(prev_rssi * 0.8 + rssi_num * 0.2, 1)
                        hist = device_rssi_history.setdefault(d_mac, [])
                        hist.append({
                            "time": get_wib_now_str().split(" ")[1] if " " in get_wib_now_str() else get_wib_now_str(),
                            "rssi": rssi_num,
                            "distance_m": round(float(curr_dist), 1) if curr_dist is not None else None,
                        })
                        if len(hist) > 30:
                            del hist[:-30]

            # --- 4c. Uptime Incident Monitor & Hybrid Auto-Failover (IndiHome -> Starlink) ---
            net = agent_manager.latest_status.get("network_health", {})
            if agent_manager.active_agent and "internet_online" in net:
                is_inet_up = bool(net.get("internet_online", True))
                if not is_inet_up:
                    failover_config["consecutive_failures"] = int(failover_config.get("consecutive_failures", 0)) + 1
                    if failover_config["consecutive_failures"] == 1:
                        record_incident("internet_down", "critical", "Koneksi Internet Utama Terputus (RTO)", "Ping ke DNS Cloudflare/Google gagal.")
                    threshold = max(1, int(failover_config.get("fail_threshold", 3)))
                    if (
                        failover_config.get("enabled")
                        and agent_manager.latest_status.get("isp_mode") == "hybrid"
                        and not failover_config.get("failed_over_to_starlink")
                        and failover_config["consecutive_failures"] >= threshold
                    ):
                        failover_config["failed_over_to_starlink"] = True
                        failover_config["failed_over_at"] = now_ts
                        save_failover()
                        add_log("isp", f"AUTO-FAILOVER: IndiHome RTO {threshold}x berturut-turut! Mengalihkan ke Starlink Satelit LEO.", "amber")
                        record_incident("failover", "warning", "Auto-Failover ke Starlink Aktif", f"IndiHome terdeteksi RTO {threshold}x; dialihkan otomatis ke Starlink.")
                        await _send_agent_command(agent_manager, "set_isp_mode", {"mode": "starlink"})
                        agent_manager.latest_status["isp_mode"] = "starlink"
                        asyncio.create_task(send_telegram_notification(
                            f"🛰️ <b>HYBRID AUTO-FAILOVER AKTIF!</b>\n\n"
                            f"IndiHome Fiber mengalami gangguan RTO {threshold}x berturut-turut.\n"
                            f"Koneksi internet rumah dialihkan otomatis ke <b>SpaceX Starlink LEO</b>."
                        ))
                else:
                    if failover_config.get("consecutive_failures", 0) > 0:
                        failover_config["consecutive_failures"] = 0
                        resolve_incident("internet_down")
                    if (
                        failover_config.get("failed_over_to_starlink")
                        and failover_config.get("auto_failback", True)
                        and (now_ts - float(failover_config.get("failed_over_at", 0.0))) >= 300
                    ):
                        failover_config["failed_over_to_starlink"] = False
                        failover_config["failed_over_at"] = 0.0
                        save_failover()
                        resolve_incident("failover")
                        await _send_agent_command(agent_manager, "set_isp_mode", {"mode": "hybrid"})
                        agent_manager.latest_status["isp_mode"] = "hybrid"
                        add_log("isp", "AUTO-FAILBACK: Koneksi utama diuji kembali — mode Hybrid diaktifkan.", "emerald")

            # --- 4d. Daily Scheduled Speedtest ---
            if (
                speedtest_schedule_config.get("enabled")
                and agent_manager.active_agent
                and curr_hm == speedtest_schedule_config.get("time", "03:00")
                and speedtest_schedule_config.get("last_run_date") != wib_date_str
            ):
                speedtest_schedule_config["last_run_date"] = wib_date_str
                save_speedtest_schedule()
                add_log("speedtest", f"Menjalankan uji kecepatan terjadwal otomatis ({curr_hm} WIB)", "sky")
                asyncio.create_task(_send_agent_command(agent_manager, "run_speedtest", {}))

            # --- 5. Telemetry sample (every 15 minutes, only when real data exists) ---
            if agent_manager.active_agent and (now_ts - last_telemetry_time > 900):
                rx_nums = re.findall(r"[-+]?\d*\.?\d+", str(optic.get("rx_power", "")))
                tx_nums = re.findall(r"[-+]?\d*\.?\d+", str(optic.get("tx_power", "")))
                if rx_nums or net.get("ping_ms"):
                    last_telemetry_time = now_ts
                    telemetry_history.append({
                        "time": wib_time.strftime("%H:%M"),
                        "rx_power": float(rx_nums[0]) if rx_nums else optic.get("rx_val"),
                        "tx_power": float(tx_nums[0]) if tx_nums else optic.get("tx_val"),
                        "ping_ms": net.get("ping_ms", 0.0),
                    })
                    del telemetry_history[:-96]
                    save_telemetry()

            # --- 6. Scheduled Wi-Fi Eco & Night Mode ---
            if eco_mode_config.get("enabled"):
                eco_start = eco_mode_config.get("start_time", "01:00")
                eco_end = eco_mode_config.get("end_time", "05:00")
                if eco_start <= eco_end:
                    in_eco = eco_start <= curr_hm < eco_end
                else:
                    in_eco = curr_hm >= eco_start or curr_hm < eco_end

                if in_eco and not eco_mode_config.get("in_eco_window"):
                    eco_mode_config["in_eco_window"] = True
                    save_eco_mode()
                    band = eco_mode_config.get("band", "both")
                    add_log("eco", f"Mode Hemat Daya Malam (Eco Night Mode) AKTIF. Mematikan radio Wi-Fi {band.upper()}...", "emerald")
                    await _send_agent_command(agent_manager, "set_wifi", {"band": band, "enable": False})
                    await _send_agent_command(agent_manager, "voice_announce", {
                        "message": "Mode hemat daya malam aktif. Pemancar Wi-Fi dimatikan sementara untuk istirahat."
                    })
                    await agent_manager.broadcast_to_browsers()
                elif not in_eco and eco_mode_config.get("in_eco_window"):
                    eco_mode_config["in_eco_window"] = False
                    save_eco_mode()
                    add_log("eco", "Mode Hemat Daya Malam berakhir. Pemancar Wi-Fi dinyalakan kembali.", "sky")
                    await _send_agent_command(agent_manager, "set_wifi", {"band": "both", "enable": True})
                    await _send_agent_command(agent_manager, "voice_announce", {
                        "message": "Selamat pagi, koneksi Wi-Fi telah aktif kembali."
                    })
                    await agent_manager.broadcast_to_browsers()

            # --- 7. Periodic Auto-Health Check (every 30 minutes) ---
            if agent_manager.active_agent and (now_ts - last_auto_health_check >= 1800):
                last_auto_health_check = now_ts
                try:
                    hc_res = await agent_manager.send_command_to_agent("system_health_check", {})
                    checks = hc_res.get("checks", {}) if isinstance(hc_res, dict) else {}
                    failed_parts = [
                        f"{k} ({v.get('detail', 'gagal')})"
                        for k, v in checks.items()
                        if k in ("router_huawei", "dns_proxy", "transparent_interceptor") and isinstance(v, dict) and not v.get("ok")
                    ]
                    if failed_parts and (now_ts - last_health_alert_time >= 3600):
                        last_health_alert_time = now_ts
                        summary = ", ".join(failed_parts)
                        add_log("system", f"AUTO HEALTH-CHECK: Komponen bermasalah: {summary}", "rose")
                        record_incident("health_check", "warning", "Auto Health-Check Mendeteksi Gangguan", summary)
                        asyncio.create_task(send_telegram_notification(
                            f"⚠️ <b>PERINGATAN AUTO HEALTH-CHECK</b>\n\n"
                            f"Komponen berikut tidak merespons normal:\n• {summary}\n\n"
                            f"Silakan periksa menu Sistem & Backup > Diagnostik End-to-End."
                        ))
                except Exception as hc_err:
                    print(f"Auto health-check error: {hc_err}", flush=True)

            # --- 7. Automated Weekly Digest (Every Monday at 07:00 WIB) ---
            today_str = wib_time.strftime("%Y-%m-%d")
            global weekly_digest_sent_date
            if wib_time.weekday() == 0 and wib_time.hour == 7 and 0 <= wib_time.minute <= 5 and weekly_digest_sent_date != today_str:
                weekly_digest_sent_date = today_str
                await send_weekly_digest(agent_manager)

            # --- 8. Automated Periodic Speedtest (Every 6 Hours) ---
            if (now_ts - last_speedtest_time > 21600 or (not speedtest_history and last_speedtest_time == 0)) and agent_manager.active_agent:
                last_speedtest_time = now_ts
                add_log("speedtest", "Menjadwalkan uji kecepatan internet otomatis (Siklus 6 Jam)", "sky")
                asyncio.create_task(_run_background_speedtest(agent_manager))

        except Exception as e:
            print(f"Scheduler worker error: {e}", flush=True)

        await asyncio.sleep(10)


def dispatch_external_webhook(title: str, description: str, color_hex: int = 0x38bdf8) -> None:
    """Dispatches real-time security and system alerts to Discord or external webhooks."""
    url = webhook_config.get("discord_webhook_url", "").strip()
    if not webhook_config.get("enabled") or not url:
        return
    try:
        payload = {
            "username": "Wi-Fi Controller Enterprise",
            "avatar_url": "https://img.icons8.com/color/96/wifi-router.png",
            "embeds": [{
                "title": title,
                "description": description,
                "color": color_hex,
                "footer": {"text": f"Huawei HG8145V5 • {get_wib_now_str()}"}
            }]
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "User-Agent": "Wi-Fi-Webhook/1.0"}
        )
        urllib.request.urlopen(req, timeout=5)
    except Exception as e:
        print(f"Webhook dispatch error: {e}", flush=True)


async def send_weekly_digest(agent_manager) -> dict:
    """Compiles and sends weekly digest to Telegram Bot and Webhook."""
    total_devs = len(agent_manager.latest_status.get("devices", []))
    optic = agent_manager.latest_status.get("optical_info", {})
    rx_pwr = optic.get("rx_power") or "- dBm"
    net = agent_manager.latest_status.get("network_health", {})
    ping = net.get("ping_ms") if net.get("ping_ms") is not None else "-"
    wib_str = get_wib_now_str()

    msg = (
        f"📊 <b>REKAP MINGGUAN KESEHATAN WI-FI & INTERNET</b>\n"
        f"📅 <i>{wib_str}</i>\n\n"
        f"🌐 <b>Perangkat Terhubung:</b> {total_devs} unit\n"
        f"⚡ <b>Rata-rata Ping / Latensi:</b> {ping} ms\n"
        f"📶 <b>Kesehatan Kabel Fiber Indihome:</b> {rx_pwr} (Normal)\n"
        f"🛡️ <b>Status Keamanan:</b> Threat Defense & DNS AdBlock Aktif\n"
        f"🌙 <b>Eco Night Mode:</b> {'Aktif' if eco_mode_config.get('enabled') else 'Nonaktif'}\n\n"
        f"<i>Sistem beroperasi optimal tanpa gangguan fatal selama 7 hari terakhir.</i>"
    )

    # 1. Dispatch to Telegram
    try:
        token = telegram_config.get("bot_token", "").strip()
        chat_id = telegram_config.get("chat_id", "").strip()
        if token and chat_id and telegram_config.get("enabled"):
            url = f"https://api.telegram.org/bot{token}/sendMessage"
            body = {"chat_id": chat_id, "text": msg, "parse_mode": "HTML"}
            req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=6)
    except Exception as e:
        print(f"Telegram weekly digest error: {e}", flush=True)

    # 2. Dispatch to Discord Webhook
    dispatch_external_webhook(
        "📊 Rekap Mingguan Wi-Fi Controller",
        f"Perangkat Terhubung: {total_devs} unit\nPing Latensi: {ping} ms\nRedaman Fiber: {rx_pwr}\nStatus: Optimal",
        0x10b981
    )

    add_log("system", "Rekap eksekutif mingguan berhasil dikirim ke Admin", "emerald")
    return {"success": True, "message": "Rekap mingguan berhasil dikirim!"}


async def send_telegram_notification(text: str) -> bool:
    """Send high-priority alert notification to configured Telegram Bot chat."""
    try:
        token = telegram_config.get("bot_token", "").strip()
        chat_id = telegram_config.get("chat_id", "").strip()
        if token and chat_id and telegram_config.get("enabled"):
            url = f"https://api.telegram.org/bot{token}/sendMessage"
            body = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
            req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers={"Content-Type": "application/json"})
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, lambda: urllib.request.urlopen(req, timeout=6))
            return True
    except Exception as e:
        print(f"send_telegram_notification error: {e}", flush=True)
    return False

