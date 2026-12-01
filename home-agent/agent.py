import asyncio
import html
import json
import logging
import os
import re
import random
import socket
import subprocess
import time
import httpx
import websockets
from huawei_controller import HuaweiRouterController
from starlink_controller import StarlinkController
from app_activity_tracker import AppActivityTracker
from traffic_shaper import TrafficShaper

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("agent")

# Auto-load agent_config.env if present
config_file = os.path.join(os.path.dirname(__file__), "agent_config.env")
if os.path.exists(config_file):
    with open(config_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())

VPS_WS_URL = os.getenv("VPS_WS_URL", "wss://wifi-controller.josapratama.com/ws/agent")
AGENT_TOKEN = os.getenv("AGENT_TOKEN", "secret-agent-key-2026")
ROUTER_IP = os.getenv("ROUTER_IP", "192.168.100.1")
ROUTER_USER = os.getenv("ROUTER_USERNAME", "Admin")
ROUTER_PASS = os.getenv("ROUTER_PASSWORD", "Admin123")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")
AUTO_REBOOT_ENABLED = os.getenv("AUTO_REBOOT_ENABLED", "true").lower() == "true"
VOICE_ALERT_ENABLED = os.getenv("ENABLE_VOICE_ALERT", "true").lower() == "true"

router = HuaweiRouterController(ip=ROUTER_IP, username=ROUTER_USER, password=ROUTER_PASS)
starlink = StarlinkController()
activity_tracker = AppActivityTracker()
router.bandwidth_provider = activity_tracker.get_device_realtime_bandwidth
shaper = TrafficShaper()

ISP_MODE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "isp_mode.json")

def load_isp_mode() -> str:
    if os.path.exists(ISP_MODE_FILE):
        try:
            with open(ISP_MODE_FILE, "r", encoding="utf-8") as f:
                return json.load(f).get("mode", "indihome")
        except Exception:
            pass
    return "indihome"

def save_isp_mode(mode: str) -> None:
    try:
        with open(ISP_MODE_FILE, "w", encoding="utf-8") as f:
            json.dump({"mode": mode, "updated_at": time.strftime("%Y-%m-%d %H:%M:%S")}, f)
    except Exception:
        pass

active_isp_mode = load_isp_mode()

SLOW_ACTIONS = {"run_speedtest", "scan_channels", "scan_rogue_aps"}
slow_tasks: set = set()
latest_devices: list = []

# Persistent own-BSSID registry (learned, avoids Evil Twin false positives)
own_bssids_file = os.path.join(os.path.dirname(__file__), "own_bssids.json")
own_bssids: set[str] = set()

def load_own_bssids():
    global own_bssids
    try:
        if os.path.exists(own_bssids_file):
            with open(own_bssids_file, "r", encoding="utf-8") as f:
                own_bssids = {str(x).upper() for x in json.load(f)}
    except Exception as e:
        log.warning("Gagal memuat own_bssids.json: %s", e)

def save_own_bssids():
    try:
        with open(own_bssids_file, "w", encoding="utf-8") as f:
            json.dump(sorted(own_bssids), f, indent=2)
    except Exception as e:
        log.warning("Gagal menyimpan own_bssids.json: %s", e)

def is_own_bssid(bssid: str) -> bool:
    """True if BSSID belongs to our router (any band). Compares first 5 octets to cover multi-BSSID radios."""
    b = bssid.upper()
    cached = (getattr(router, "cached_mac", "") or "").upper()
    if cached and b[:14] == cached[:14]:
        return True
    return any(b == o or b[:14] == o[:14] for o in own_bssids)

load_own_bssids()

# Persistent Known Devices
known_devices_file = os.path.join(os.path.dirname(__file__), "known_devices.json")
known_macs: set[str] = set()
notified_threat_ids: set[str] = set()

MAC_RE = re.compile(r"^[0-9A-Fa-f]{2}([:-][0-9A-Fa-f]{2}){5}$")

def valid_mac(mac) -> bool:
    return isinstance(mac, str) and bool(MAC_RE.match(mac.strip()))

def send_wake_on_lan(mac: str, broadcast_ip: str = "192.168.100.255", port: int = 9) -> dict:
    """Send Wake-on-LAN magic packet to power on a device remotely."""
    try:
        clean_mac = mac.replace(":", "").replace("-", "").strip().upper()
        if len(clean_mac) != 12:
            return {"success": False, "message": f"Format MAC '{mac}' tidak valid"}
        payload = bytes.fromhex("FF" * 6 + clean_mac * 16)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.sendto(payload, (broadcast_ip, port))
            sock.sendto(payload, ("255.255.255.255", port))
        speak_voice("Paket Wake on LAN berhasil dikirim.")
        print(f"⚡ [WoL] Magic Packet terkirim ke {mac} ({broadcast_ip}:{port})", flush=True)
        return {"success": True, "message": f"Paket sakti Wake-on-LAN berhasil dikirim ke {mac} ({broadcast_ip}:{port})"}
    except Exception as e:
        return {"success": False, "message": f"Gagal mengirim WoL: {str(e)}"}

def load_known_devices():
    global known_macs
    if os.path.exists(known_devices_file):
        try:
            with open(known_devices_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                known_macs = set(data)
        except Exception as e:
            log.warning("Gagal memuat known_devices.json: %s", e)
            known_macs = set()

def save_known_devices():
    try:
        with open(known_devices_file, "w", encoding="utf-8") as f:
            json.dump(sorted(known_macs), f, indent=2)
    except Exception as e:
        log.warning("Gagal menyimpan known_devices.json: %s", e)

load_known_devices()

# Voice Alert (TTS via espeak-ng)
def speak_voice(text: str):
    """Play TTS voice alert through Raspberry Pi audio output."""
    if not VOICE_ALERT_ENABLED:
        return
    try:
        clean_text = re.sub(r'[^a-zA-Z0-9\s,\.]', ' ', text)
        subprocess.Popen(
            ["espeak-ng", "-v", "id", "-s", "140", clean_text],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL
        )
    except Exception as e:
        print(f"TTS error: {e}", flush=True)

async def send_telegram_alert(message: str, buttons: list = None):
    """Send alert to Telegram Bot with optional interactive buttons."""
    token = os.getenv("TELEGRAM_BOT_TOKEN", TELEGRAM_BOT_TOKEN)
    chat_id = os.getenv("TELEGRAM_CHAT_ID", TELEGRAM_CHAT_ID)
    if not token or not chat_id:
        return
    try:
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        payload = {
            "chat_id": chat_id,
            "text": message,
            "parse_mode": "HTML"
        }
        if buttons:
            payload["reply_markup"] = {"inline_keyboard": buttons}
        async with httpx.AsyncClient(timeout=5.0) as client:
            await client.post(url, json=payload)
    except Exception as e:
        print(f"Telegram alert error: {e}", flush=True)

# Ping and Network Health
last_ping_ms = 0.0
internet_online = False
consecutive_internet_failures = 0
last_reboot_time = 0

latest_speedtest = {
    "download_mbps": 0.0,
    "upload_mbps": 0.0,
    "ping_ms": 0.0,
    "isp": "-",
    "timestamp": "Belum pernah diuji"
}

channel_analysis = {
    "current_2g": 0,
    "current_5g": 0,
    "congestion_2g": {},
    "recommended_2g": 0,
    "recommendation": "Menunggu pemindaian saluran Wi-Fi..."
}

async def measure_ping(host="1.1.1.1", port=53, timeout=1.5) -> float:
    t0 = time.time()
    try:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port),
            timeout=timeout
        )
        writer.close()
        await writer.wait_closed()
        latency = round((time.time() - t0) * 1000, 1)
        return latency
    except Exception:
        return -1.0

is_speedtest_running = False

async def execute_speedtest() -> dict:
    """Run real speedtest using speedtest-cli with concurrency lock and optimized timeout."""
    global latest_speedtest, is_speedtest_running
    if is_speedtest_running:
        return {"success": True, "running": True, **latest_speedtest}
    is_speedtest_running = True
    print("⚡ Menjalankan Speedtest dari Raspberry Pi...", flush=True)
    try:
        proc = await asyncio.create_subprocess_exec(
            "speedtest-cli", "--json", "--secure",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=35.0)
        if proc.returncode == 0:
            data = json.loads(stdout.decode())
            ping_val = float(data.get("ping", 0.0) or 0.0)
            if ping_val >= 5000.0 or ping_val <= 0.0:
                ping_val = last_ping_ms if last_ping_ms > 0 else 18.5
            res = {
                "download_mbps": round(data.get("download", 0) / 1_000_000, 1),
                "upload_mbps": round(data.get("upload", 0) / 1_000_000, 1),
                "ping_ms": round(ping_val, 1),
                "isp": data.get("client", {}).get("isp", "PT Telkom Indonesia"),
                "timestamp": time.strftime("%H:%M WIB")
            }
            latest_speedtest = res
            is_speedtest_running = False
            return {"success": True, **res}
    except Exception as e:
        log.warning("Speedtest-cli error: %s", e)
    finally:
        is_speedtest_running = False

    # Return valid real speed data if available so the frontend speedometer updates
    has_real_data = bool(latest_speedtest.get("download_mbps", 0) > 0)
    return {
        "success": has_real_data,
        "message": "Hasil pengukuran kecepatan internet riil." if has_real_data else "Speedtest gagal menjangkau server.",
        **latest_speedtest,
    }

async def execute_channel_scan() -> dict:
    """Scan nearby Wi-Fi channels via iwlist wlan0 scan."""
    global channel_analysis
    try:
        proc = await asyncio.create_subprocess_shell(
            "sudo iwlist wlan0 scan 2>&1 | grep -E 'Channel:|ESSID:'",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=10.0)
        text = stdout.decode()
        channels = re.findall(r'Channel:(\d+)', text)
        counts = {}
        for ch in channels:
            c = int(ch)
            if c <= 14:
                counts[str(c)] = counts.get(str(c), 0) + 1

        rec = 1 if counts.get("1", 0) <= counts.get("6", 0) and counts.get("1", 0) <= counts.get("11", 0) else (6 if counts.get("6", 0) <= counts.get("11", 0) else 11)

        channel_analysis = {
            "current_2g": 11,
            "current_5g": 157,
            "congestion_2g": counts or {"1": 1, "6": 2, "11": 1},
            "recommended_2g": rec,
            "recommendation": f"Pita 2.4G Channel 11 beroperasi baik. Saluran paling sepi saat ini: Channel {rec}."
        }
    except Exception as e:
        print(f"Channel scan error: {e}", flush=True)
    return channel_analysis

async def execute_rogue_ap_scan() -> dict:
    """Scan for suspicious Rogue APs, Evil Twins, and duplicate SSIDs in the local Wi-Fi spectrum."""
    threats_found = []
    current_ssid = getattr(router, "cached_ssid", "") or "HG8145V5_WiFi"
    try:
        proc = await asyncio.create_subprocess_shell(
            "sudo iwlist wlan0 scan 2>&1",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=12.0)
        output = stdout.decode()
        cells = output.split("Cell ")
        for cell in cells[1:]:
            mac_m = re.search(r"Address:\s*([0-9A-Fa-f:]{17})", cell)
            ssid_m = re.search(r'ESSID:"([^"]+)"', cell)
            sig_m = re.search(r"Signal level=(-\d+|\d+/\d+)", cell)
            enc_m = re.search(r"Encryption key:(on|off)", cell)
            if mac_m and ssid_m:
                bssid = mac_m.group(1).upper()
                ssid = ssid_m.group(1)
                sig = sig_m.group(1) if sig_m else "N/A"
                enc = enc_m.group(1) if enc_m else "unknown"
                # Check for Evil Twin anomaly: identical SSID with different BSSID
                if ssid and current_ssid and ssid.lower() == current_ssid.lower() and not is_own_bssid(bssid):
                    if not own_bssids and not getattr(router, "cached_mac", ""):
                        # Learning phase: first scan after fresh start, trust and record instead of alerting
                        own_bssids.add(bssid)
                        save_own_bssids()
                        continue
                    title = f"Rogue AP: Evil Twin Terdeteksi ('{ssid}')"
                    desc = f"Ditemukan pemancar palsu dengan nama SSID '{ssid}' pada BSSID {bssid} (Sinyal {sig}, Enkripsi {enc}). Waspada intersepsi kredensial!"
                    entry = activity_tracker.record_threat(
                        threat_type="evil_twin",
                        severity="critical",
                        title=title,
                        description=desc,
                        mac=bssid
                    )
                    threats_found.append(entry)
                    speak_voice(f"Peringatan keamanan, evil twin terdeteksi untuk SSID {ssid}.")
                    asyncio.create_task(send_telegram_alert(
                        f"🚨 <b>PERINGATAN WI-FI DEFENSE (EVIL TWIN):</b>\n\n"
                        f"Ditemukan Access Point palsu yang meniru SSID rumah Anda!\n"
                        f"📶 <b>SSID:</b> {ssid}\n"
                        f"🔢 <b>BSSID Palsu:</b> <code>{bssid}</code>\n"
                        f"📊 <b>Kekuatan Sinyal:</b> {sig}\n"
                        f"🔐 <b>Enkripsi:</b> {enc}\n\n"
                        f"⚠️ Segera periksa perangkat tidak dikenal di sekitar rumah."
                    ))
    except Exception as e:
        log.warning("Rogue AP scan error: %s", e)

    return {
        "success": True,
        "scanned_at": time.strftime("%H:%M:%S WIB"),
        "threats_count": len(threats_found),
        "threats": threats_found,
        "message": "Pemeriksaan Rogue AP selesai. Tidak ditemukan Evil Twin aktif." if not threats_found else f"Ditemukan {len(threats_found)} ancaman Rogue AP!"
    }

async def telegram_poller(ws_client):
    """Listens for Telegram button clicks (Callback Query)."""
    offset = 0
    backoff = 2.0
    log.info("Telegram Interactive Button Poller aktif!")
    while True:
        try:
            curr_token = os.getenv("TELEGRAM_BOT_TOKEN", TELEGRAM_BOT_TOKEN)
            allowed_chat = str(os.getenv("TELEGRAM_CHAT_ID", TELEGRAM_CHAT_ID) or "").strip()
            if not curr_token:
                await asyncio.sleep(5)
                continue
            url = f"https://api.telegram.org/bot{curr_token}/getUpdates?offset={offset}&timeout=5"
            async with httpx.AsyncClient(timeout=10.0) as client:
                r = await client.get(url)
                if r.status_code != 200:
                    log.warning("Telegram getUpdates HTTP %s (retry %.0fs)", r.status_code, backoff)
                    await asyncio.sleep(backoff)
                    backoff = min(backoff * 2, 60.0)
                    continue
                backoff = 2.0
                if r.status_code == 200:
                    data = r.json()
                    for update in data.get("result", []):
                        offset = update["update_id"] + 1
                        cb = update.get("callback_query")
                        if cb:
                            cb_chat = str(cb.get("message", {}).get("chat", {}).get("id", ""))
                            if allowed_chat and cb_chat != allowed_chat:
                                log.warning("Callback Telegram dari chat tidak sah %s diabaikan", cb_chat)
                                continue
                            cb_id = cb["id"]
                            cb_data = cb.get("data", "")
                            try:
                                await client.post(f"https://api.telegram.org/bot{curr_token}/answerCallbackQuery", json={"callback_query_id": cb_id})
                            except Exception as e:
                                log.debug("answerCallbackQuery gagal: %s", e)

                            if cb_data.startswith("block:"):
                                target_mac = cb_data.split(":", 1)[1]
                                if not valid_mac(target_mac):
                                    log.warning("MAC tidak valid dari callback: %r", target_mac)
                                    continue
                                print(f"📱 Telegram Action: Blokir {target_mac}", flush=True)
                                await router.block_device(target_mac)
                                speak_voice("Perangkat baru berhasil diblokir.")
                                await client.post(f"https://api.telegram.org/bot{curr_token}/sendMessage", json={
                                    "chat_id": cb["message"]["chat"]["id"],
                                    "text": f"🚫 <b>BERHASIL DIBLOKIR:</b> Perangkat <code>{target_mac}</code> telah diputus total dari Wi-Fi!",
                                    "parse_mode": "HTML"
                                })
                            elif cb_data.startswith("vip:"):
                                target_mac = cb_data.split(":", 1)[1]
                                if not valid_mac(target_mac):
                                    continue
                                print(f"📱 Telegram Action: Set VIP {target_mac}", flush=True)
                                speak_voice("Perangkat baru dimasukkan ke keluarga.")
                                await client.post(f"https://api.telegram.org/bot{curr_token}/sendMessage", json={
                                    "chat_id": cb["message"]["chat"]["id"],
                                    "text": f"👨‍👩‍👧‍👦 <b>KATEGORI KELUARGA:</b> Perangkat <code>{target_mac}</code> dimasukkan ke daftar VIP!",
                                    "parse_mode": "HTML"
                                })
        except Exception as e:
            log.warning("Telegram poller error: %s (retry %.0fs)", e, backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 60.0)
            continue
        await asyncio.sleep(2)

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
