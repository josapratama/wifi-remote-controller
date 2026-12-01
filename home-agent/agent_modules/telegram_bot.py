"""Voice TTS (espeak-ng) and Telegram Bot interactive poller."""
import asyncio
import html
import os
import re
import subprocess
import httpx
from agent_modules.config import (
    log, router, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, VOICE_ALERT_ENABLED
)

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

