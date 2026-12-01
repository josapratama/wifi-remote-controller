"""Huawei & Starlink Home Agent WebSocket bridge entrypoint."""
import asyncio
import html
import json
import os
import random
import socket
import time
import websockets

from agent_modules.config import (
    log, VPS_WS_URL, AGENT_TOKEN, ROUTER_IP, AUTO_REBOOT_ENABLED, VOICE_ALERT_ENABLED,
    router, starlink, activity_tracker, shaper,
    active_isp_mode, save_isp_mode,
    SLOW_ACTIONS, slow_tasks, latest_devices,
    own_bssids, load_own_bssids, is_own_bssid,
    known_macs, notified_threat_ids, load_known_devices, save_known_devices,
    valid_mac, send_wake_on_lan,
)
from agent_modules.telegram_bot import speak_voice, send_telegram_alert, telegram_poller
from agent_modules.scanners import (
    measure_ping, execute_speedtest, execute_channel_scan, execute_rogue_ap_scan,
    latest_speedtest, channel_analysis, last_ping_ms, internet_online,
)

current_active_ws = None

def get_optimal_ws_url() -> str:
    """Determine optimal WebSocket endpoint (prefer zero-latency loopback if container runs on same machine)."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(0.3)
        res = s.connect_ex(("127.0.0.1", 15100))
        s.close()
        if res == 0:
            return f"ws://127.0.0.1:15100/ws/agent?token={AGENT_TOKEN}"
    except Exception:
        pass
    return f"{VPS_WS_URL}?token={AGENT_TOKEN}"


async def run_agent():
    global last_ping_ms, internet_online, consecutive_internet_failures, last_reboot_time, current_active_ws, active_isp_mode
    print("=" * 60)
    print("  Huawei Remote Agent (Home Side - Full Enterprise Suite)")
    print(f"  Target Router: {ROUTER_IP}")
    print(f"  Connecting to VPS: {VPS_WS_URL}")
    print(f"  Voice Alerts (TTS): {'AKTIF' if VOICE_ALERT_ENABLED else 'NONAKTIF'}")
    print(f"  Auto-Reboot on Internet Loss: {'AKTIF' if AUTO_REBOOT_ENABLED else 'NONAKTIF'}")
    print("=" * 60)

    # Initial voice announcement
    speak_voice("Sistem pengontrol Wi-Fi aktif.")

    # Initial load of Wi-Fi credentials & channel scan
    await router.load_wifi_credentials()
    asyncio.create_task(execute_channel_scan())

    reconnect_delay = 2.0
    while True:
        try:
            ws_target = get_optimal_ws_url()
            async with websockets.connect(
                ws_target,
                ping_interval=30,
                ping_timeout=60,
                close_timeout=30,
                max_size=10_000_000
            ) as ws:
                current_active_ws = ws
                print(f"✅ Berhasil terhubung ke VPS Cloud ({ws_target.split('?')[0]})! Sinkronisasi aktif.")
                reconnect_delay = 2.0

                # Task: Periodic status push to VPS
                async def status_pusher():
                    global last_ping_ms, internet_online, consecutive_internet_failures, last_reboot_time, active_isp_mode
                    while True:
                        try:
                            # 1. Check Ping & Internet Health
                            ping_val = await measure_ping()
                            if ping_val > 0:
                                last_ping_ms = ping_val
                                internet_online = True
                                consecutive_internet_failures = 0
                            else:
                                ping_val2 = await measure_ping("8.8.8.8", 53)
                                if ping_val2 > 0:
                                    last_ping_ms = ping_val2
                                    internet_online = True
                                    consecutive_internet_failures = 0
                                else:
                                    internet_online = False
                                    consecutive_internet_failures += 1

                            # Auto-Failover Watchdog for Dual-ISP Hybrid Mode
                            if active_isp_mode == "hybrid" and consecutive_internet_failures >= 3:
                                try:
                                    st_status = await starlink.get_status_and_telemetry()
                                    if st_status.get("online"):
                                        speak_voice("Perhatian: IndiHome mengalami gangguan. Sistem otomatis mengalihkan lalu lintas ke satelit Starlink.")
                                except Exception:
                                    pass

                            # Auto-Heal
                            now = time.time()
                            if AUTO_REBOOT_ENABLED and consecutive_internet_failures >= 6 and (now - last_reboot_time > 600):
                                print("🚨 INTERNET MATI TERLALU LAMA! Menjalankan Auto-Heal Reboot...", flush=True)
                                speak_voice("Koneksi internet terputus. Melakukan reboot otomatis router.")
                                last_reboot_time = now
                                consecutive_internet_failures = 0
                                await router.reboot()
                                await asyncio.sleep(60)

                            # 2. Get Router Status & Devices
                            status_data = await router.get_status_and_devices()

                            # 3. Check for New Devices (Intruder Alert) with Telegram Inline Buttons & Voice
                            devices = status_data.get("devices", [])
                            first_time_init = len(known_macs) == 0

                            for d in devices:
                                mac = d.get("mac", "").upper()
                                ip = d.get("ip", "-")
                                hostname = d.get("hostname", "Perangkat Wi-Fi")
                                is_self = d.get("is_self", False)
                                if not mac:
                                    continue

                                # Register IP-MAC in tracker
                                if ip and ip != "-":
                                    activity_tracker.update_ip_mac_mapping(ip, mac, hostname)

                                # Synchronize authentic router bandwidth telemetry (Never fake random apps)
                                rx_kbps = float(d.get("rx_rate", 0.0) or 0.0)
                                tx_kbps = float(d.get("tx_rate", 0.0) or 0.0)
                                if rx_kbps == 0.0 and tx_kbps == 0.0:
                                    tot_k = float(d.get("speed_kbps", 0.0) or 0.0)
                                    rx_kbps = tot_k * 0.7
                                    tx_kbps = tot_k * 0.3
                                activity_tracker.sync_device_network_telemetry(mac, ip, hostname, rx_kbps, tx_kbps)
                                rule_state = activity_tracker.get_device_rules(mac)

                                # Check Parental Control Alerts: Quota or Screen Time Exceeded
                                if rule_state and not is_self:
                                    if rule_state.get("blocked_app_attempts", 0) > 0 and rule_state.get("blocked_apps"):
                                        blk_key = f"parental_blk_{mac}_{rule_state.get('blocked_app_attempts')}"
                                        if blk_key not in notified_threat_ids:
                                            notified_threat_ids.add(blk_key)
                                            btn_blk = [[{"text": f"🚫 Putus Total {hostname[:12]}", "callback_data": f"block:{mac}"}]]
                                            asyncio.create_task(send_telegram_alert(
                                                f"🚫 <b>PERINGATAN PARENTAL CONTROL:</b>\n\nPerangkat <b>{hostname}</b> (<code>{mac}</code>) terdeteksi mencoba mengakses aplikasi/domain terlarang!\nPermintaan telah diblokir otomatis secara riil oleh DNS Sinkhole.",
                                                btn_blk
                                            ))
                                    elif rule_state.get("is_quota_exceeded"):
                                        limit_mb = rule_state.get("max_daily_quota_mb", 0)
                                        q_key = f"quota_{mac}_{rule_state.get('last_date')}"
                                        if q_key not in notified_threat_ids:
                                            notified_threat_ids.add(q_key)
                                            print(f"⏰ [Quota] Kuota harian perangkat {hostname} ({mac}) telah habis ({limit_mb} MB)!", flush=True)
                                            speak_voice(f"Batas kuota harian perangkat {hostname} telah habis.")
                                            asyncio.create_task(send_telegram_alert(
                                                f"⏰ <b>KUOTA HARIAN HABIS:</b>\n\nPerangkat <b>{hostname}</b> (<code>{mac}</code>) telah melampaui batas kuota <b>{limit_mb} MB</b> hari ini."
                                            ))
                                    elif rule_state.get("is_screen_time_exceeded"):
                                        limit_m = rule_state.get("max_screen_time_mins", 0)
                                        st_key = f"screentime_{mac}_{rule_state.get('last_date')}"
                                        if st_key not in notified_threat_ids:
                                            notified_threat_ids.add(st_key)
                                            print(f"⏳ [ScreenTime] Waktu layar perangkat {hostname} ({mac}) telah habis ({limit_m} menit)!", flush=True)
                                            speak_voice(f"Waktu layar perangkat {hostname} telah habis.")
                                            asyncio.create_task(send_telegram_alert(
                                                f"⏳ <b>BATAS WAKTU LAYAR HABIS:</b>\n\nPerangkat <b>{hostname}</b> (<code>{mac}</code>) telah mencapai batas waktu layar <b>{limit_m} menit</b> hari ini."
                                            ))

                                # Dead-Zone & Signal Degradation Warning
                                rssi_val = d.get("rssi", -60)
                                if rssi_val <= -82 and not is_self and not d.get("is_blocked"):
                                    dead_key = f"deadzone_{mac}"
                                    if dead_key not in notified_threat_ids:
                                        notified_threat_ids.add(dead_key)
                                        speak_voice(f"Titik sinyal lemah terdeteksi pada perangkat {hostname}.")
                                        asyncio.create_task(send_telegram_alert(
                                            f"📶 <b>PERINGATAN WI-FI DEAD ZONE:</b>\n\n"
                                            f"Perangkat <b>{hostname}</b> (<code>{mac}</code>) terdeteksi berada di sudut mati sinyal Wi-Fi (<b>{rssi_val} dBm</b>).\n"
                                            f"Koneksi rentan putus/lambat. Pertimbangkan memasang Wi-Fi Extender atau Mesh!"
                                        ))

                                # Attach app activity summary to device dict
                                d["app_activity"] = activity_tracker.get_device_summary(mac)

                                if is_self:
                                    continue

                                if mac not in known_macs:
                                    d["is_new"] = True
                                    known_macs.add(mac)
                                    save_known_devices()

                                    if not first_time_init:
                                        band = d.get("band", "-")
                                        
                                        # Voice speech alert
                                        speak_voice(f"Perhatian, perangkat baru terhubung ke Wi-Fi.")

                                        msg = (
                                            f"🚨 <b>PERANGKAT BARU TERHUBUNG KE WI-FI!</b>\n\n"
                                            f"📱 <b>Nama:</b> {html.escape(str(hostname))}\n"
                                            f"🔢 <b>MAC:</b> <code>{mac}</code>\n"
                                            f"🌐 <b>IP:</b> {ip}\n"
                                            f"📶 <b>Pita:</b> {band}\n\n"
                                            f"Pilih tindakan instan di bawah:"
                                        )
                                        buttons = [
                                            [
                                                {"text": "🚫 Putus & Blokir", "callback_data": f"block:{mac}"},
                                                {"text": "👨‍👩‍👧‍👦 Jadikan Keluarga", "callback_data": f"vip:{mac}"}
                                            ]
                                        ]
                                        print(f"🚨 New device detected: {hostname} ({mac})", flush=True)
                                        asyncio.create_task(send_telegram_alert(msg, buttons))

                            # 4. Attach Extended Telemetry Info & Activity Overview
                            status_data["network_health"] = {
                                "ping_ms": last_ping_ms,
                                "internet_online": internet_online,
                                "auto_heal": AUTO_REBOOT_ENABLED
                            }
                            # Sample live bandwidth waveform
                            latest_devices[:] = devices
                            tot_speed = sum(d.get("speed_kbps", 0) for d in devices)
                            rx_val = float(tot_speed)
                            tx_val = float(tot_speed) * 0.4
                            activity_tracker.push_bandwidth_point(rx_val, tx_val)

                            status_data["speedtest"] = latest_speedtest
                            status_data["channel_analysis"] = channel_analysis
                            overview = activity_tracker.get_global_overview()
                            status_data["activity_overview"] = overview

                            # Smart Threat Defense: Check for unnotified critical security alerts
                            for thr in overview.get("threats", {}).get("recent", []):
                                if thr.get("severity") == "critical" and not thr.get("dismissed") and thr.get("id") not in notified_threat_ids:
                                    notified_threat_ids.add(thr.get("id"))
                                    speak_voice("Peringatan keamanan, ancaman jaringan terdeteksi.")
                                    msg = (
                                        f"🛡️ <b>PERINGATAN WI-FI THREAT DEFENSE:</b>\n\n"
                                        f"⚠️ <b>{thr.get('title')}</b>\n"
                                        f"📝 {thr.get('description')}\n"
                                        f"🔢 <b>MAC:</b> <code>{thr.get('mac')}</code>\n"
                                        f"🌐 <b>IP:</b> {thr.get('ip')}\n"
                                        f"⏰ <b>Waktu:</b> {thr.get('timestamp')}"
                                    )
                                    btn = [[{"text": "🚫 Putus & Blokir", "callback_data": f"block:{thr.get('mac')}"}]] if thr.get("mac") else None
                                    asyncio.create_task(send_telegram_alert(msg, btn))

                            # Attach SpaceX Starlink satellite telemetry and dual-ISP mode
                            try:
                                status_data["starlink"] = await starlink.get_status_and_telemetry()
                            except Exception as ex:
                                status_data["starlink"] = {"online": False, "error": str(ex)}
                            status_data["isp_mode"] = active_isp_mode

                            payload = {
                                "type": "status_update",
                                "data": status_data
                            }
                            await ws.send(json.dumps(payload))
                            await asyncio.sleep(4)
                        except asyncio.CancelledError:
                            break
                        except Exception as e:
                            print(f"Push status error: {e}", flush=True)
                            await asyncio.sleep(5)

                pusher_task = asyncio.create_task(status_pusher())
                telegram_task = asyncio.create_task(telegram_poller(ws))
                sniffer_task = asyncio.create_task(activity_tracker.run_packet_sniffer())

                try:
                    # Task: Listen for commands from VPS
                    async for message in ws:
                        cmd = json.loads(message)
                        action = cmd.get("action")
                        payload = cmd.get("payload", {})
                        cmd_id = cmd.get("id")

                        print(f"📩 Menerima perintah dari VPS: {action} ({payload})")
                        res = {}

                        if action in ("block_device", "unblock_device", "steer_device_5g", "wake_on_lan") and not valid_mac(payload.get("mac", "")):
                            await ws.send(json.dumps({"type": "command_result", "id": cmd_id, "result": {"success": False, "message": "Format MAC tidak valid"}}))
                            continue

                        if action in SLOW_ACTIONS:
                            # Run long operations without blocking the command loop
                            async def _run_slow(act=action, cid=cmd_id):
                                try:
                                    if act == "run_speedtest":
                                        speak_voice("Memulai uji kecepatan internet.")
                                        r = await execute_speedtest()
                                    elif act == "scan_channels":
                                        r = await execute_channel_scan()
                                    else:
                                        r = await execute_rogue_ap_scan()
                                except Exception as e:
                                    r = {"success": False, "message": str(e)}
                                try:
                                    target_ws = current_active_ws or ws
                                    await target_ws.send(json.dumps({"type": "command_result", "id": cid, "result": r}))
                                    await target_ws.send(json.dumps({"type": "status_update", "data": {**(await router.get_status_and_devices()), "speedtest": latest_speedtest, "channel_analysis": channel_analysis}}))
                                except Exception as e:
                                    log.warning("Gagal mengirim hasil %s: %s", act, e)
                            slow_tasks.add(t := asyncio.create_task(_run_slow()))
                            t.add_done_callback(slow_tasks.discard)
                            continue

                        if action == "block_device":
                            mac = payload.get("mac")
                            res = await router.block_device(mac)
                        elif action == "unblock_device":
                            mac = payload.get("mac")
                            res = await router.unblock_device(mac)
                        elif action == "set_wifi":
                            band = payload.get("band", "both")
                            enable = payload.get("enable", True)
                            res = await router.set_wifi(band, enable)
                        elif action == "set_wifi_credentials":
                            band = payload.get("band", "2G")
                            ssid = payload.get("ssid", "")
                            password = payload.get("password", "")
                            res = await router.set_wifi_credentials(band, ssid, password)
                        elif action == "reboot":
                            speak_voice("Perintah restart router diterima.")
                            res = await router.reboot()
                        elif action == "run_speedtest":
                            speak_voice("Memulai uji kecepatan internet.")
                            res = await execute_speedtest()
                        elif action == "scan_channels":
                            res = await execute_channel_scan()
                        elif action == "test_voice":
                            speak_voice("Uji coba speaker berhasil. Suara notifikasi aktif.")
                            res = {"success": True, "message": "Suara notifikasi berhasil diputar di Raspberry Pi!"}
                        elif action == "get_status":
                            res = await router.get_status_and_devices()
                        elif action == "set_telegram_config":
                            tok = str(payload.get("bot_token", "") or "").strip()
                            cid = str(payload.get("chat_id", "") or "").strip()
                            if payload.get("enabled", False) and tok and cid:
                                os.environ["TELEGRAM_BOT_TOKEN"] = tok
                                os.environ["TELEGRAM_CHAT_ID"] = cid
                                res = {"success": True, "message": "Konfigurasi Telegram diterapkan"}
                            else:
                                os.environ["TELEGRAM_BOT_TOKEN"] = ""
                                os.environ["TELEGRAM_CHAT_ID"] = ""
                                res = {"success": True, "message": "Telegram dinonaktifkan"}
                        elif action == "test_telegram":
                            btn = [[{"text": "✅ Test Berhasil", "callback_data": "test:ok"}]]
                            await send_telegram_alert("🔔 <b>Uji Coba Notifikasi Wi-Fi Controller!</b>\n\nKoneksi Telegram Bot berhasil aktif dengan tombol interaktif.", btn)
                            res = {"success": True, "message": "Notifikasi Telegram berhasil dikirim!"}
                        elif action == "get_device_activity":
                            mac = payload.get("mac", "")
                            res = activity_tracker.get_device_detail(mac)
                        elif action == "sync_local_dns":
                            records = payload.get("records", [])
                            activity_tracker.set_local_dns_records(records)
                            res = {"success": True, "count": len(records)}
                        elif action == "get_activity_overview":
                            res = activity_tracker.get_global_overview()
                        elif action == "set_device_limits":
                            mac = payload.get("mac", "")
                            res = activity_tracker.set_device_rules(mac, payload)
                        elif action == "get_device_limits":
                            mac = payload.get("mac", "")
                            res = activity_tracker.get_device_rules(mac)
                        elif action == "get_router_backup":
                            res = await router.get_router_backup()
                        elif action == "get_activity_csv":
                            res = {"csv_content": activity_tracker.generate_activity_report_csv()}
                        elif action == "wake_on_lan":
                            mac = payload.get("mac", "")
                            bip = payload.get("broadcast_ip", "192.168.100.255")
                            res = send_wake_on_lan(mac, bip)
                        elif action == "set_speed_limit":
                            mac = payload.get("mac", "")
                            speed = float(payload.get("speed_limit_mbps", 0.0))
                            res = activity_tracker.set_device_rules(mac, {"speed_limit_mbps": speed})
                            dev_ip = next((d.get("ip") for d in latest_devices if str(d.get("mac", "")).upper() == mac.upper()), None)
                            if dev_ip:
                                res = {**res, "qos": await shaper.apply(dev_ip, speed)}
                        elif action == "get_fup_status":
                            res = activity_tracker.get_fup_status()
                        elif action == "set_fup_config":
                            lim = float(payload.get("monthly_limit_gb", 1200.0))
                            res = activity_tracker.set_fup_config(lim)
                        elif action == "get_threat_logs":
                            res = {"threats": activity_tracker.get_threat_logs()}
                        elif action == "dismiss_threat":
                            tid = payload.get("id", "")
                            res = {"success": activity_tracker.dismiss_threat(tid)}
                        elif action == "voice_announce":
                            msg = payload.get("message", "")
                            if msg:
                                speak_voice(msg)
                            res = {"success": True, "message": "Pengumuman suara berhasil diputar."}
                        elif action == "optical_alarm":
                            rx_pwr = payload.get("rx_power", "-27.0")
                            msg = payload.get("message", "Alarm redaman optik fiber")
                            speak_voice("Peringatan, redaman kabel optik kritis.")
                            asyncio.create_task(send_telegram_alert(
                                f"🚨 <b>ALARM SISTEM GPON FIBER OPTIK:</b>\n\n"
                                f"⚠️ Redaman kabel fiber drop kritis: <b>{rx_pwr} dBm</b>!\n"
                                f"Koneksi internet berisiko mengalami packet loss tinggi atau terputus total.\n"
                                f"Harap cek kabel patchcord kuning fiber yang masuk ke modem Huawei!"
                            ))
                            res = {"success": True, "message": "Alarm redaman optik diumumkan."}
                        elif action == "scan_rogue_aps":
                            res = await execute_rogue_ap_scan()
                        elif action == "system_health_check":
                            ping_res = await measure_ping()
                            router_ok = False
                            try:
                                router_ok = bool(await router.check_connection())
                            except Exception:
                                router_ok = False
                            interceptor = getattr(activity_tracker, "interceptor", None)
                            starlink_info = {"mode": active_isp_mode, "checked": False}
                            if active_isp_mode in ("starlink", "hybrid"):
                                try:
                                    st_res = await starlink.get_status()
                                    starlink_info = {"mode": active_isp_mode, "checked": True, "reachable": bool(st_res.get("router_reachable"))}
                                except Exception:
                                    starlink_info = {"mode": active_isp_mode, "checked": True, "reachable": False}
                            res = {
                                "success": True,
                                "checked_at": time.strftime("%H:%M:%S WIB"),
                                "checks": {
                                    "vps_websocket": {"ok": True, "detail": "Terhubung"},
                                    "router_huawei": {"ok": router_ok, "detail": f"{ROUTER_IP} ({'OK' if router_ok else 'Unreachable'})"},
                                    "dns_proxy": {"ok": bool(getattr(activity_tracker, "dns_running", False)), "detail": "UDP :53"},
                                    "transparent_interceptor": {"ok": bool(getattr(interceptor, "running", False)), "detail": "ARP & iptables"},
                                    "internet_ping": {"ok": ping_res > 0, "detail": f"{ping_res} ms" if ping_res > 0 else "RTO"},
                                    "starlink": starlink_info,
                                },
                            }
                        elif action == "steer_device_5g":
                            mac = payload.get("mac", "")
                            speak_voice("Mengarahkan perangkat ke pita 5 gigahertz.")
                            res = await router.steer_device_5g(mac)
                        elif action == "get_wan_info":
                            res = await router.get_wan_info()
                        elif action == "get_led_indicator":
                            res = await router.get_led_indicator_status()
                        elif action == "set_led_indicator":
                            res = await router.set_led_indicator_status(payload.get("enabled", True))
                        elif action == "get_dmz":
                            res = await router.get_dmz_config()
                        elif action == "set_dmz":
                            res = await router.set_dmz_config(payload.get("enabled", False), payload.get("host_ip", ""))
                        elif action == "get_dhcp_static":
                            res = await router.get_dhcp_static_leases()
                        elif action == "add_dhcp_static":
                            res = await router.add_dhcp_static_lease(payload.get("ip", ""), payload.get("mac", ""))
                        elif action == "delete_dhcp_static":
                            res = await router.delete_dhcp_static_lease(payload.get("domain", ""))
                        elif action == "get_port_mappings":
                            res = await router.get_port_mappings()
                        elif action == "add_port_mapping":
                            res = await router.add_port_mapping(
                                payload.get("name", ""),
                                payload.get("internal_ip", ""),
                                int(payload.get("internal_port", 80)),
                                int(payload.get("external_port", 80)),
                                payload.get("protocol", "TCP/UDP")
                            )
                        elif action == "delete_port_mapping":
                            res = await router.delete_port_mapping(payload.get("domain", ""))
                        elif action == "get_ont_auth":
                            res = await router.get_ont_auth_info()
                        elif action == "set_ont_auth":
                            res = await router.set_ont_auth_info(payload.get("loid", ""), payload.get("password", ""))
                        elif action == "set_dhcp_primary_dns":
                            res = await router.set_dhcp_primary_dns(payload.get("dns_ip", "192.168.100.184"))
                        elif action == "get_tx_power":
                            res = await router.get_tx_power()
                        elif action == "set_tx_power":
                            res = await router.set_tx_power(payload.get("band", "BOTH"), int(payload.get("power", 100)))
                        # ==============================================================================
                        # Dual-ISP (IndiHome + SpaceX Starlink) Handlers
                        # ==============================================================================
                        elif action == "set_isp_mode":
                            new_mode = str(payload.get("mode", "indihome")).lower()
                            if new_mode in ("indihome", "starlink", "hybrid"):
                                active_isp_mode = new_mode
                                save_isp_mode(new_mode)
                                mode_label = "IndiHome Fiber" if new_mode == "indihome" else ("Starlink Satelit LEO" if new_mode == "starlink" else "Hybrid Auto-Failover")
                                speak_voice(f"Mode provider diubah ke {mode_label}")
                                res = {"ok": True, "active_mode": active_isp_mode, "message": f"Provider aktif berhasil diubah ke {mode_label}!"}
                            else:
                                res = {"ok": False, "detail": "Mode ISP tidak valid"}
                        elif action == "get_starlink_status":
                            res = await starlink.get_status_and_telemetry()
                        elif action == "starlink_stow":
                            res = await starlink.stow()
                            speak_voice("Perintah stow parabola Starlink dijalankan.")
                        elif action == "starlink_unstow":
                            res = await starlink.unstow()
                            speak_voice("Parabola Starlink kembali aktif mencari satelit.")
                        elif action == "starlink_reboot":
                            res = await starlink.reboot()
                            speak_voice("Memulai reboot terminal satelit Starlink.")
                        else:
                            res = {"success": False, "message": f"Aksi tidak dikenal: {action}"}

                        # Send reply back to VPS
                        reply = {
                            "type": "command_result",
                            "id": cmd_id,
                            "result": res
                        }
                        await ws.send(json.dumps(reply))

                        # Immediately push fresh status
                        fresh_status = await router.get_status_and_devices()
                        fresh_status["network_health"] = {
                            "ping_ms": last_ping_ms,
                            "internet_online": internet_online,
                            "auto_heal": AUTO_REBOOT_ENABLED
                        }
                        fresh_status["speedtest"] = latest_speedtest
                        fresh_status["channel_analysis"] = channel_analysis
                        try:
                            fresh_status["starlink"] = await starlink.get_status_and_telemetry()
                        except Exception:
                            pass
                        fresh_status["isp_mode"] = active_isp_mode
                        await ws.send(json.dumps({"type": "status_update", "data": fresh_status}))

                finally:
                    pusher_task.cancel()
                    telegram_task.cancel()
                    sniffer_task.cancel()
                    activity_tracker.stop()
                    activity_tracker.save()

        except Exception as e:
            wait = reconnect_delay + random.uniform(0, 1.5)
            log.warning("Koneksi ke VPS terputus: %s. Reconnect dalam %.1f detik...", e, wait)
            await asyncio.sleep(wait)
            reconnect_delay = min(reconnect_delay * 2, 60.0)

if __name__ == "__main__":
    asyncio.run(run_agent())
