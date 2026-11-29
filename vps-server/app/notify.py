"""Admin notifications: Telegram + Web Push (PWA).

Web Push is optional: it needs `pip install pywebpush`. Without it the push endpoints
answer 501 and notify_admin() simply uses Telegram.
VAPID keys are generated once and stored in DATA_DIR/vapid_private.pem.
"""
import asyncio
import base64
import json
import os
import urllib.request
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException

from app.core import DATA_DIR, add_log, require_admin, telegram_config

try:  # optional dependency
    from pywebpush import WebPushException, webpush
    from py_vapid import Vapid
    from cryptography.hazmat.primitives import serialization
    PUSH_AVAILABLE = True
except Exception:  # pragma: no cover - depends on environment
    PUSH_AVAILABLE = False

SUBS_FILE = os.path.join(DATA_DIR, "push_subscriptions.json")
VAPID_PEM = os.path.join(DATA_DIR, "vapid_private.pem")
VAPID_SUBJECT = os.getenv("VAPID_SUBJECT", "mailto:admin@localhost")
MAX_SUBSCRIPTIONS = 20

push_router = APIRouter(dependencies=[Depends(require_admin)])


def _load_subs() -> List[Dict[str, Any]]:
    try:
        with open(SUBS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_subs(subs: List[Dict[str, Any]]) -> None:
    os.makedirs(os.path.dirname(SUBS_FILE), exist_ok=True)
    tmp = SUBS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(subs, f)
    os.replace(tmp, SUBS_FILE)


def _vapid() -> "Vapid":
    v = Vapid()
    if os.path.exists(VAPID_PEM):
        return Vapid.from_file(VAPID_PEM)
    v.generate_keys()
    os.makedirs(os.path.dirname(VAPID_PEM), exist_ok=True)
    v.save_key(VAPID_PEM)
    try:
        os.chmod(VAPID_PEM, 0o600)
    except OSError:
        pass
    return v


def _public_key_b64() -> str:
    raw = _vapid().public_key.public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _valid_subscription(sub: Any) -> bool:
    return (
        isinstance(sub, dict)
        and isinstance(sub.get("endpoint"), str)
        and sub["endpoint"].startswith("https://")
        and isinstance(sub.get("keys"), dict)
        and bool(sub["keys"].get("p256dh"))
        and bool(sub["keys"].get("auth"))
    )


def _send_telegram_sync(text: str) -> None:
    token = str(telegram_config.get("bot_token", "")).strip()
    chat_id = str(telegram_config.get("chat_id", "")).strip()
    if not (token and chat_id and telegram_config.get("enabled")):
        return
    body = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=6)


def _send_push_sync(title: str, body: str) -> int:
    if not PUSH_AVAILABLE:
        return 0
    subs = _load_subs()
    if not subs:
        return 0
    payload = json.dumps({"title": title, "body": body})
    alive, sent = [], 0
    for sub in subs:
        try:
            webpush(subscription_info=sub, data=payload, vapid_private_key=VAPID_PEM,
                    vapid_claims={"sub": VAPID_SUBJECT}, ttl=3600)
            alive.append(sub)
            sent += 1
        except WebPushException as e:
            status = getattr(getattr(e, "response", None), "status_code", None)
            if status not in (404, 410):  # 404/410 = subscription gone, drop it
                alive.append(sub)
        except Exception:
            alive.append(sub)
    if len(alive) != len(subs):
        _save_subs(alive)
    return sent


async def notify_admin(title: str, body: str) -> None:
    """Best-effort notification through every configured channel. Never raises."""
    text = f"<b>{title}</b>\n{body}"
    for fn, args in ((_send_telegram_sync, (text,)), (_send_push_sync, (title, body))):
        try:
            await asyncio.to_thread(fn, *args)
        except Exception as e:
            print(f"[notify] {fn.__name__} gagal: {e}", flush=True)


@push_router.get("/api/push/public-key")
async def push_public_key():
    if not PUSH_AVAILABLE:
        raise HTTPException(status_code=501, detail="Web Push belum aktif di server (pip install pywebpush).")
    return {"publicKey": await asyncio.to_thread(_public_key_b64)}


@push_router.post("/api/push/subscribe")
async def push_subscribe(payload: dict):
    if not PUSH_AVAILABLE:
        raise HTTPException(status_code=501, detail="Web Push belum aktif di server (pip install pywebpush).")
    sub = payload.get("subscription")
    if not _valid_subscription(sub):
        raise HTTPException(status_code=400, detail="Subscription tidak valid")
    subs = [s for s in _load_subs() if s.get("endpoint") != sub["endpoint"]]
    subs.insert(0, {"endpoint": sub["endpoint"], "keys": {"p256dh": sub["keys"]["p256dh"], "auth": sub["keys"]["auth"]}})
    _save_subs(subs[:MAX_SUBSCRIPTIONS])
    add_log("push", "Perangkat baru mendaftar notifikasi Web Push", "emerald")
    return {"ok": True, "count": min(len(subs), MAX_SUBSCRIPTIONS)}


@push_router.post("/api/push/unsubscribe")
async def push_unsubscribe(payload: dict):
    endpoint = str(payload.get("endpoint", ""))
    subs = [s for s in _load_subs() if s.get("endpoint") != endpoint]
    _save_subs(subs)
    return {"ok": True, "count": len(subs)}


@push_router.post("/api/push/test")
async def push_test():
    if not PUSH_AVAILABLE:
        raise HTTPException(status_code=501, detail="Web Push belum aktif di server (pip install pywebpush).")
    sent = await asyncio.to_thread(_send_push_sync, "🔔 Tes Notifikasi", "Web Push Wi-Fi Controller berfungsi.")
    return {"ok": sent > 0, "sent": sent}
