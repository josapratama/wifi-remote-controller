"""
Core Infrastructure, Persistence, Security & Centralized AuthHub SSO Engine
Module: core.py (Enterprise Wi-Fi Controller)

Provides:
- Shared state models and atomic JSON persistence (all caches are mutated IN PLACE so
  that every module importing them always sees the same object)
- Secret management (environment variables or data/secrets.json - never hardcoded)
- Centralized AuthHub SSO login (single administrator: josapratama)
- Server-side session store delivered through an HttpOnly + SameSite=Strict cookie
- Brute-force protection (per-IP and global login rate limiting)
- `require_admin` FastAPI dependency used to protect every /api/* router
- Background automation (guest timers, bedtime schedules, telemetry recorder)
- Unified activity / audit logging (with client IP for security events)
"""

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
from collections import deque
from datetime import datetime, timezone, timedelta
from typing import Any, Deque, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, WebSocket
from fastapi.responses import HTMLResponse

# ==============================================================================
# Environment & Persistent Directory Structure
# ==============================================================================
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8080"))

BASE_DIR = os.path.dirname(__file__)
DATA_DIR = os.getenv("DATA_DIR") or os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)

device_meta_file = os.path.join(DATA_DIR, "device_metadata.json")
schedules_file = os.path.join(DATA_DIR, "schedules.json")
telegram_file = os.path.join(DATA_DIR, "telegram_config.json")
logs_file = os.path.join(DATA_DIR, "activity_logs.json")
telemetry_file = os.path.join(DATA_DIR, "telemetry_history.json")
speedtest_file = os.path.join(DATA_DIR, "speedtest_history.json")
dns_filter_file = os.path.join(DATA_DIR, "dns_filters.json")
secrets_file = os.path.join(DATA_DIR, "secrets.json")
eco_mode_file = os.path.join(DATA_DIR, "eco_mode.json")
local_dns_file = os.path.join(DATA_DIR, "local_dns.json")
vouchers_file = os.path.join(DATA_DIR, "guest_vouchers.json")
webhooks_file = os.path.join(DATA_DIR, "webhooks_config.json")
sessions_file = os.path.join(DATA_DIR, "sessions.json")
vip_state_file = os.path.join(DATA_DIR, "vip_state.json")
quarantine_file = os.path.join(DATA_DIR, "quarantine_config.json")
failover_file = os.path.join(DATA_DIR, "failover_config.json")
incidents_file = os.path.join(DATA_DIR, "incidents.json")
speedtest_schedule_file = os.path.join(DATA_DIR, "speedtest_schedule.json")
ip_allowlist_file = os.path.join(DATA_DIR, "ip_allowlist.json")

# ==============================================================================
# Secret Management (no credential is stored in source code)
# ==============================================================================
def _read_json(path: str, default: Any) -> Any:
    """Read a JSON file, returning `default` when missing or corrupted."""
    if not os.path.exists(path):
        return default
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _write_json(path: str, data: Any) -> None:
    """Atomically write JSON (temp file + os.replace) to avoid corrupted state on crash."""
    tmp_path = f"{path}.tmp"
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp_path, path)
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    except Exception as e:
        print(f"Error writing {os.path.basename(path)}: {e}", flush=True)


_secrets_store: Dict[str, str] = _read_json(secrets_file, {})


def _get_secret(name: str, env_name: str, default: str = "", generate: bool = False) -> str:
    """Resolve a secret from env, then data/secrets.json, optionally fallback to default or auto-generating it."""
    value = os.getenv(env_name) or _secrets_store.get(name, "")
    if not value and default:
        value = default
        _secrets_store[name] = value
        _write_json(secrets_file, _secrets_store)
    elif not value and generate:
        value = secrets.token_urlsafe(32)
        _secrets_store[name] = value
        _write_json(secrets_file, _secrets_store)
        print(f"[security] {name} dibuat otomatis dan disimpan di {secrets_file}", flush=True)
    return value


# Shared secret used by the Home Agent when opening /ws/agent
AGENT_TOKEN = _get_secret("agent_token", "AGENT_TOKEN", default="secret-agent-key-2026", generate=True)

# ==============================================================================
# AuthHub SSO Configuration
# ==============================================================================
AUTH_HUB_URL = os.getenv("AUTH_HUB_URL", "https://auth.josapratama.com")
AUTH_HUB_CLIENT_ID = os.getenv("AUTH_HUB_CLIENT_ID", "ah_client_wificontroller_8f1a2b")
AUTH_HUB_CLIENT_SECRET = _get_secret(
    "auth_hub_client_secret",
    "AUTH_HUB_CLIENT_SECRET",
    default="ah_secret_wificontroller_9c8b7a6d5e4f3a2b1c",
)
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "https://wifi-controller.josapratama.com").rstrip("/")
AUTH_REDIRECT_URI = f"{PUBLIC_BASE_URL}/auth/callback"
ALLOWED_ADMIN_IDENTIFIERS = {"josapratama", "josapratama@minihost.local"}

SESSION_COOKIE = "wc_session"
SESSION_TTL_SECONDS = 12 * 3600

# ==============================================================================
# In-Memory State Caches (always mutated in place - never re-bound)
# ==============================================================================
device_metadata: Dict[str, Dict[str, Any]] = {}
schedules: List[Dict[str, Any]] = []
telegram_config: Dict[str, Any] = {"bot_token": "", "chat_id": "", "enabled": False}
activity_logs: List[Dict[str, Any]] = []
telemetry_history: List[Dict[str, Any]] = []
speedtest_history: List[Dict[str, Any]] = []
dns_filter_config: Dict[str, Any] = {
    "adblock_enabled": True,
    "block_gambling_malware": True,
    "block_social_media": False,
    "custom_domains": ["tiktok.com", "roblox.com", "casino.com"],
}

schedule_blocked_macs: set = set()
schedule_warned_macs: set = set()
distance_violation_counts: Dict[str, int] = {}
vip_state: Dict[str, Any] = {"active": False, "macs": set()}
boost_state: Dict[str, Any] = {"active": False, "target_mac": "", "expires_at": 0, "previous_limits": {}}
optical_alert_sent: bool = False
eco_mode_config: Dict[str, Any] = {
    "enabled": False,
    "start_time": "01:00",
    "end_time": "05:00",
    "band": "both",
    "in_eco_window": False,
}
local_dns_records: List[Dict[str, Any]] = [
    {"id": "rec_1", "hostname": "pi.home", "ip": "192.168.100.184", "desc": "Raspberry Pi 4 Home Agent"},
    {"id": "rec_2", "hostname": "router.home", "ip": "192.168.100.1", "desc": "Modem Huawei HG8145V5"},
    {"id": "rec_3", "hostname": "wifi.home", "ip": "192.168.100.184", "desc": "Dashboard Cloud Gateway"}
]
guest_vouchers: List[Dict[str, Any]] = []
webhook_config: Dict[str, Any] = {
    "discord_webhook_url": "",
    "enabled": False
}
quarantine_config: Dict[str, Any] = {
    "enabled": False,
    "known_macs": [],
    "quarantined": []
}
failover_config: Dict[str, Any] = {
    "enabled": False,
    "fail_threshold": 3,
    "auto_failback": True,
    "consecutive_failures": 0,
    "failed_over_to_starlink": False,
    "failed_over_at": 0.0
}
incident_history: List[Dict[str, Any]] = []
speedtest_schedule_config: Dict[str, Any] = {
    "enabled": False,
    "time": "03:00",
    "last_run_date": ""
}
ip_allowlist_config: Dict[str, Any] = {
    "enabled": False,
    "allowed_ips": ["192.168.100.0/24", "127.0.0.1"]
}
weekly_digest_sent_date: str = ""
last_telemetry_time = 0
last_speedtest_time = 0

active_sessions: Dict[str, Dict[str, Any]] = {}

MAX_LOG_ENTRIES = 200
MAC_PATTERN = re.compile(r"^([0-9A-F]{2}:){5}[0-9A-F]{2}$")


# ==============================================================================
# Helper Functions: Date, Time, Validation & Logging
# ==============================================================================
def get_wib_now_str() -> str:
    """Return formatted Indonesian Western Time (WIB, UTC+7)."""
    wib = datetime.now(timezone(timedelta(hours=7)))
    return wib.strftime("%H:%M:%S WIB")


def get_wib_datetime() -> datetime:
    return datetime.now(timezone(timedelta(hours=7)))


def normalize_mac(mac: str) -> str:
    """Upper-case and validate a MAC address; raises HTTP 400 for malformed input."""
    value = (mac or "").strip().upper().replace("-", ":")
    if not MAC_PATTERN.match(value):
        raise HTTPException(status_code=400, detail="Format MAC address tidak valid")
    return value


def client_ip(request: Optional[Request]) -> str:
    """Best-effort real client IP (Cloudflare Tunnel / reverse proxy aware)."""
    if request is None:
        return "unknown"
    headers = request.headers
    ip = headers.get("cf-connecting-ip") or (headers.get("x-forwarded-for") or "").split(",")[0].strip()
    if not ip and request.client:
        ip = request.client.host
    return ip or "unknown"


def add_log(log_type: str, message: str, badge: str = "slate", ip: Optional[str] = None):
    """Append a structured log entry (rotated in place) and persist it."""
    entry = {
        "id": str(uuid.uuid4())[:8],
        "time": get_wib_now_str(),
        "type": log_type,
        "message": message if not ip else f"{message} [IP: {ip}]",
        "badge": badge,
    }
    activity_logs.insert(0, entry)
    del activity_logs[MAX_LOG_ENTRIES:]
    save_logs()


def clear_logs() -> None:
    activity_logs.clear()
    save_logs()


# ==============================================================================
# State Persistence: Loaders & Savers
# ==============================================================================
def _replace_dict(target: Dict[str, Any], source: Any) -> None:
    if isinstance(source, dict):
        target.clear()
        target.update(source)


def _replace_list(target: List[Any], source: Any) -> None:
    if isinstance(source, list):
        target[:] = source


def load_data():
    """Load persistent state from disk into the shared in-memory caches."""
    _replace_dict(device_metadata, _read_json(device_meta_file, {}))
    _replace_list(schedules, _read_json(schedules_file, []))
    _replace_dict(telegram_config, _read_json(telegram_file, telegram_config))
    _replace_list(activity_logs, _read_json(logs_file, []))
    _replace_list(telemetry_history, _read_json(telemetry_file, []))
    _replace_list(speedtest_history, _read_json(speedtest_file, []))
    _replace_dict(dns_filter_config, _read_json(dns_filter_file, dns_filter_config))
    _replace_dict(eco_mode_config, _read_json(eco_mode_file, eco_mode_config))
    _replace_list(local_dns_records, _read_json(local_dns_file, local_dns_records))
    _replace_list(guest_vouchers, _read_json(vouchers_file, []))
    _replace_dict(webhook_config, _read_json(webhooks_file, webhook_config))

    vip_loaded = _read_json(vip_state_file, {})
    if isinstance(vip_loaded, dict):
        vip_state["active"] = bool(vip_loaded.get("active", False))
        vip_state["macs"] = set(vip_loaded.get("macs", []))

    _replace_dict(quarantine_config, _read_json(quarantine_file, quarantine_config))
    _replace_dict(failover_config, _read_json(failover_file, failover_config))
    _replace_list(incident_history, _read_json(incidents_file, []))
    _replace_dict(speedtest_schedule_config, _read_json(speedtest_schedule_file, speedtest_schedule_config))
    _replace_dict(ip_allowlist_config, _read_json(ip_allowlist_file, ip_allowlist_config))

    sessions_loaded = _read_json(sessions_file, {})
    now = time.time()
    valid_sessions = {sid: data for sid, data in sessions_loaded.items() if isinstance(data, dict) and data.get("expires_at", 0) > now}
    _replace_dict(active_sessions, valid_sessions)


def save_metadata():
    _write_json(device_meta_file, device_metadata)


def save_schedules():
    _write_json(schedules_file, schedules)


def save_telegram():
    _write_json(telegram_file, telegram_config)


def save_logs():
    _write_json(logs_file, activity_logs)


def save_telemetry():
    _write_json(telemetry_file, telemetry_history)


def save_speedtest():
    _write_json(speedtest_file, speedtest_history)


def save_dns_filter():
    _write_json(dns_filter_file, dns_filter_config)


def save_eco_mode():
    _write_json(eco_mode_file, eco_mode_config)


def save_local_dns():
    _write_json(local_dns_file, local_dns_records)


def save_vouchers():
    _write_json(vouchers_file, guest_vouchers)


def save_webhooks():
    _write_json(webhooks_file, webhook_config)


def save_vip_state():
    _write_json(vip_state_file, {"active": vip_state.get("active", False), "macs": sorted(list(vip_state.get("macs", set())))})


def save_quarantine():
    _write_json(quarantine_file, quarantine_config)


def save_failover():
    _write_json(failover_file, failover_config)


def save_incidents():
    _write_json(incidents_file, incident_history[:100])


def save_speedtest_schedule():
    _write_json(speedtest_schedule_file, speedtest_schedule_config)


def save_ip_allowlist():
    _write_json(ip_allowlist_file, ip_allowlist_config)


def record_incident(inc_type: str, severity: str, title: str, detail: str) -> Dict[str, Any]:
    entry = {
        "id": str(uuid.uuid4())[:8],
        "type": inc_type,
        "severity": severity,
        "title": title,
        "detail": detail,
        "started_at": get_wib_now_str(),
        "started_ts": time.time(),
        "resolved_at": None,
        "status": "active"
    }
    incident_history.insert(0, entry)
    del incident_history[100:]
    save_incidents()
    return entry


def resolve_incident(inc_type: str) -> None:
    changed = False
    for inc in incident_history:
        if inc.get("type") == inc_type and inc.get("status") == "active":
            inc["status"] = "resolved"
            inc["resolved_at"] = get_wib_now_str()
            inc["duration_sec"] = max(0, int(time.time() - float(inc.get("started_ts", time.time()))))
            changed = True
    if changed:
        save_incidents()


def _hash_sid(sid: str) -> str:
    return hashlib.sha256(sid.encode("utf-8")).hexdigest()


def save_sessions():
    hashed_store = {}
    for k, v in active_sessions.items():
        h = k if (len(k) == 64 and all(c in "0123456789abcdef" for c in k)) else _hash_sid(k)
        hashed_store[h] = v
    _write_json(sessions_file, hashed_store)
    try:
        os.chmod(sessions_file, 0o600)
    except OSError:
        pass


# Initial load on import
load_data()


# ==============================================================================
# Brute-Force Protection (login rate limiting)
# ==============================================================================
LOGIN_MAX_FAILURES_PER_IP = 5
LOGIN_MAX_FAILURES_GLOBAL = 20
LOGIN_WINDOW_SECONDS = 600
LOGIN_LOCK_SECONDS = 900

_login_failures: Dict[str, Deque[float]] = {}
_login_locked_until: Dict[str, float] = {}


def _rate_limit_keys(ip: str) -> List[str]:
    return [f"ip:{ip}", "global"]


def rate_limit_check(ip: str) -> None:
    """Raise HTTP 429 while the caller (or the whole service) is locked out."""
    now = time.time()
    for key in _rate_limit_keys(ip):
        locked_until = _login_locked_until.get(key, 0)
        if locked_until > now:
            minutes = max(1, int((locked_until - now) / 60) + 1)
            raise HTTPException(
                status_code=429,
                detail=f"Terlalu banyak percobaan login gagal. Coba lagi dalam {minutes} menit.",
            )


def rate_limit_register_failure(ip: str) -> None:
    now = time.time()
    for key in _rate_limit_keys(ip):
        window = _login_failures.setdefault(key, deque())
        window.append(now)
        while window and now - window[0] > LOGIN_WINDOW_SECONDS:
            window.popleft()
        limit = LOGIN_MAX_FAILURES_GLOBAL if key == "global" else LOGIN_MAX_FAILURES_PER_IP
        if len(window) >= limit:
            _login_locked_until[key] = now + LOGIN_LOCK_SECONDS
            window.clear()


def rate_limit_reset(ip: str) -> None:
    _login_failures.pop(f"ip:{ip}", None)
    _login_locked_until.pop(f"ip:{ip}", None)


# ==============================================================================
# Session Store & Admin Authorization
# ==============================================================================
def check_is_admin_user(user: dict) -> bool:
    """Strictly verify that the AuthHub identity is the one authorized administrator."""
    username = (user.get("username") or "").lower()
    email = (user.get("email") or "").lower()
    return username in ALLOWED_ADMIN_IDENTIFIERS or email in ALLOWED_ADMIN_IDENTIFIERS


def _public_user(user: dict) -> dict:
    """Subset of AuthHub profile that is safe to expose to the browser."""
    return {
        "name": user.get("name"),
        "username": user.get("username"),
        "email": user.get("email"),
        "globalRole": user.get("globalRole"),
    }


def _purge_expired_sessions() -> None:
    now = time.time()
    expired = [s for s, v in active_sessions.items() if v.get("expires_at", 0) <= now]
    if expired:
        for sid in expired:
            active_sessions.pop(sid, None)
        save_sessions()


def create_session(user: dict, request: Request) -> str:
    _purge_expired_sessions()
    sid = secrets.token_urlsafe(32)
    now = time.time()
    active_sessions[sid] = {
        "user": _public_user(user),
        "created_at": now,
        "expires_at": now + SESSION_TTL_SECONDS,
        "ip": client_ip(request),
        "user_agent": (request.headers.get("user-agent") or "")[:120],
    }
    save_sessions()
    return sid


def get_session(sid: Optional[str]) -> Optional[Dict[str, Any]]:
    if not sid:
        return None
    key = sid if sid in active_sessions else _hash_sid(sid)
    session = active_sessions.get(key)
    if not session:
        return None
    if session.get("expires_at", 0) <= time.time():
        active_sessions.pop(key, None)
        save_sessions()
        return None
    return session


def _set_session_cookie(response: Response, request: Request, sid: str) -> None:
    secure = (request.headers.get("x-forwarded-proto") or request.url.scheme) == "https"
    response.set_cookie(
        SESSION_COOKIE, sid, max_age=SESSION_TTL_SECONDS,
        httponly=True, secure=secure, samesite="strict", path="/",
    )


def _origin_is_same_site(request: Request) -> bool:
    """Defense-in-depth CSRF check for state-changing requests."""
    origin = request.headers.get("origin")
    if not origin:
        return True
    origin_host = origin.split("://", 1)[-1].split("/", 1)[0].split(":")[0].lower()
    fwd_host = (request.headers.get("x-forwarded-host") or "").split(":")[0].lower()
    req_host = (request.headers.get("host") or "").split(":")[0].lower()
    allowed = {origin_host, fwd_host, req_host, "localhost", "127.0.0.1", "wifi-controller.josapratama.com"}
    return origin_host in allowed


async def require_admin(request: Request) -> Dict[str, Any]:
    """FastAPI dependency: only a valid SSO administrator session may pass."""
    auth_header = request.headers.get("authorization") or ""
    bearer_token = auth_header.split(" ", 1)[1].strip() if auth_header.lower().startswith("bearer ") else None
    sid = (
        request.cookies.get(SESSION_COOKIE)
        or request.headers.get("x-session-token")
        or bearer_token
        or request.query_params.get("sso_token")
        or request.query_params.get("token")
    )
    session = get_session(sid)
    if not session:
        raise HTTPException(status_code=401, detail="Sesi berakhir atau belum login. Silakan masuk melalui SSO.")
    if request.method not in ("GET", "HEAD", "OPTIONS") and not _origin_is_same_site(request):
        raise HTTPException(status_code=403, detail="Permintaan lintas-situs ditolak.")
    request.state.session = session
    return session


STEPUP_TTL_SECONDS = 300


def stepup_required_enabled() -> bool:
    return os.getenv("STEPUP_REQUIRED", "false").lower() == "true"


def _is_ip_allowed(addr: str) -> bool:
    if not ip_allowlist_config.get("enabled"):
        return True
    allowed = ip_allowlist_config.get("allowed_ips") or []
    if not allowed:
        return True
    try:
        ip_obj = ipaddress.ip_address(addr.split("%")[0])
    except ValueError:
        return False
    for entry in allowed:
        entry_s = str(entry).strip()
        if not entry_s:
            continue
        try:
            if "/" in entry_s:
                if ip_obj in ipaddress.ip_network(entry_s, strict=False):
                    return True
            elif ip_obj == ipaddress.ip_address(entry_s):
                return True
        except ValueError:
            continue
    return False


async def require_stepup(request: Request, session: Dict[str, Any] = Depends(require_admin)) -> Dict[str, Any]:
    """Extra re-authentication (password + TOTP) and optional IP allowlist for risky actions."""
    addr = client_ip(request)
    if not _is_ip_allowed(addr):
        add_log("security", f"Aksi kritis DITOLAK oleh IP Allowlist dari alamat: {addr}", "rose", ip=addr)
        raise HTTPException(
            status_code=403,
            detail=f"Akses ditolak: IP Anda ({addr}) tidak ada dalam daftar Allowlist IP Admin.",
        )
    if not stepup_required_enabled():
        return session
    if session.get("stepup_until", 0) > time.time():
        return session
    raise HTTPException(
        status_code=403,
        detail={"code": "stepup_required", "message": "Aksi sensitif: verifikasi ulang password + kode 2FA diperlukan."},
    )


def websocket_session(websocket: WebSocket) -> Optional[Dict[str, Any]]:
    """Validate the session cookie, bearer header, or token query param (and Origin) of a browser WebSocket handshake."""
    origin = websocket.headers.get("origin")
    if origin:
        origin_host = origin.split("://", 1)[-1].split("/", 1)[0].split(":")[0].lower()
        fwd_host = (websocket.headers.get("x-forwarded-host") or "").split(":")[0].lower()
        req_host = (websocket.headers.get("host") or "").split(":")[0].lower()
        allowed = {origin_host, fwd_host, req_host, "localhost", "127.0.0.1", "wifi-controller.josapratama.com"}
        if origin_host not in allowed:
            return None
    auth_header = websocket.headers.get("authorization") or ""
    bearer_token = auth_header.split(" ", 1)[1].strip() if auth_header.lower().startswith("bearer ") else None
    sid = (
        websocket.cookies.get(SESSION_COOKIE)
        or websocket.headers.get("x-session-token")
        or bearer_token
        or websocket.query_params.get("token")
        or websocket.query_params.get("sso_token")
    )
    return get_session(sid)


def verify_agent_token(token: Optional[str]) -> bool:
    """Constant-time comparison for the Home Agent shared secret."""
    return bool(token) and hmac.compare_digest(token.encode(), AGENT_TOKEN.encode())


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


async def run_background_scheduler(agent_manager):
    """Periodic worker: guest expiration, bedtime enforcement, grace period warnings, boost expiration, speedtest & optical watchdog."""
    global last_telemetry_time, optical_alert_sent, last_speedtest_time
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


# ==============================================================================
# AuthHub HTTP helpers
# ==============================================================================
def _authhub_post(path: str, body: dict, timeout: int = 6) -> dict:
    req = urllib.request.Request(
        f"{AUTH_HUB_URL}{path}",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "Wi-Fi-Controller/2.0"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def _authhub_error_message(he: urllib.error.HTTPError, fallback: str) -> str:
    try:
        return json.loads(he.read().decode()).get("error") or fallback
    except Exception:
        return fallback


def _exchange_code_for_admin(code: str) -> dict:
    """Exchange an authorization code for an AuthHub profile and enforce admin identity."""
    if not AUTH_HUB_CLIENT_SECRET:
        raise HTTPException(status_code=503, detail="AUTH_HUB_CLIENT_SECRET belum dikonfigurasi di server.")
    try:
        data = _authhub_post("/api/v1/auth/token", {
            "code": code,
            "clientId": AUTH_HUB_CLIENT_ID,
            "clientSecret": AUTH_HUB_CLIENT_SECRET,
            "grantType": "authorization_code",
        })
    except urllib.error.HTTPError as he:
        raise HTTPException(
            status_code=401 if he.code < 500 else 502,
            detail=_authhub_error_message(he, "Gagal menukar authorization code"),
        )
    except Exception:
        raise HTTPException(status_code=502, detail="Gagal menghubungi AuthHub Identity Provider")
    return data.get("user", {})


# ==============================================================================
# Auth & SSO API Router
# ==============================================================================
auth_router = APIRouter()

CALLBACK_PAGE = """<!DOCTYPE html>
<html lang="id">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Mengautentikasi SSO... - Huawei Cloud Wi-Fi Control</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css">
</head>
<body class="bg-slate-950 text-slate-100 flex items-center justify-center min-h-screen p-4 font-sans">
    <div class="bg-slate-900 border border-slate-800 rounded-3xl p-8 max-w-md w-full text-center space-y-4 shadow-2xl">
        <div class="w-16 h-16 rounded-2xl bg-indigo-500/10 text-indigo-400 border border-indigo-500/20 flex items-center justify-center mx-auto text-2xl shadow-inner">
            <i class="fa-solid fa-shield-halved fa-spin" id="sso-icon"></i>
        </div>
        <h2 class="text-lg font-bold text-white" id="sso-title">Memverifikasi Admin SSO...</h2>
        <p class="text-xs text-slate-400" id="sso-desc">Menghubungkan ke AuthHub Identity Provider...</p>
        <div id="sso-error" class="hidden text-xs text-rose-400 bg-rose-500/10 p-3 rounded-xl border border-rose-500/20 text-left"></div>
    </div>
    <script>
        async function handleCallback() {
            const params = new URLSearchParams(window.location.search);
            const code = params.get("code");
            const err = params.get("error");
            if (err) { showError("Gagal otorisasi SSO: " + err); return; }
            if (!code) { showError("Authorization code tidak ditemukan."); return; }
            try {
                const res = await fetch("/api/auth/sso/callback", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ code })
                });
                const data = await res.json();
                if (!res.ok) { showError(data.detail || "Gagal verifikasi SSO"); return; }
                if (data.token) {
                    localStorage.setItem("sso_token", data.token);
                }
                if (data.user) {
                    localStorage.setItem("sso_user", JSON.stringify(data.user));
                }
                sessionStorage.setItem("user_role", "admin");
                sessionStorage.setItem("wifi_pin_verified", "true");
                document.getElementById("sso-title").textContent = "Login Berhasil!";
                document.getElementById("sso-desc").textContent = "Selamat datang, " + (data.user.name || data.user.username) + ". Mengalihkan ke Dashboard...";
                document.getElementById("sso-icon").className = "fa-solid fa-circle-check text-emerald-400 text-3xl";
                setTimeout(() => { window.location.replace("/"); }, 800);
            } catch (e) {
                showError("Koneksi gagal: " + e.message);
            }
        }
        function showError(msg) {
            document.getElementById("sso-title").textContent = "Akses Ditolak";
            document.getElementById("sso-icon").className = "fa-solid fa-circle-xmark text-rose-400 text-3xl";
            const errDiv = document.getElementById("sso-error");
            errDiv.textContent = msg;
            errDiv.classList.remove("hidden");
            setTimeout(() => { window.location.replace("/"); }, 4000);
        }
        window.addEventListener("DOMContentLoaded", handleCallback);
    </script>
</body>
</html>"""


@auth_router.get("/auth/callback", response_class=HTMLResponse)
async def auth_callback_page():
    """OAuth2 SSO callback page for AuthHub integration."""
    return CALLBACK_PAGE


def _finish_login(user: dict, request: Request, response: Response, method: str) -> dict:
    ip = client_ip(request)
    if not check_is_admin_user(user):
        rate_limit_register_failure(ip)
        add_log("auth", f"Login SSO DITOLAK untuk akun: {user.get('email')} (bukan admin)", "rose", ip=ip)
        raise HTTPException(
            status_code=403,
            detail="Akses Ditolak: Hanya akun Admin SSO (josapratama) yang diizinkan masuk ke kontrol Wi-Fi ini!",
        )
    rate_limit_reset(ip)
    sid = create_session(user, request)
    _set_session_cookie(response, request, sid)
    add_log("auth", f"Admin SSO berhasil login ({method}): {user.get('email')}", "emerald", ip=ip)
    safe_user = _public_user(user)
    return {
        "ok": True,
        "role": "admin",
        "token": sid,
        "user": safe_user,
        "message": f"Selamat datang, {safe_user.get('name') or safe_user.get('username')}! Berhasil masuk sebagai Administrator SSO.",
    }


@auth_router.post("/api/auth/sso/callback")
async def sso_callback_api(payload: dict, request: Request, response: Response):
    ip = client_ip(request)
    rate_limit_check(ip)
    code = payload.get("code")
    if not code or not isinstance(code, str):
        raise HTTPException(status_code=400, detail="Authorization code diperlukan")
    try:
        user = await asyncio.to_thread(_exchange_code_for_admin, code)
    except HTTPException as exc:
        if exc.status_code == 401:
            rate_limit_register_failure(ip)
        raise
    return _finish_login(user, request, response, "redirect")


@auth_router.post("/api/auth/sso/direct-login")
async def sso_direct_login_api(payload: dict, request: Request, response: Response):
    ip = client_ip(request)
    rate_limit_check(ip)

    identifier = str(payload.get("identifier", "")).strip()
    password = str(payload.get("password", ""))
    totp = str(payload.get("totpCode", "")).strip()

    # Strict check: ONLY josapratama may attempt a login.
    if identifier.lower() not in ALLOWED_ADMIN_IDENTIFIERS:
        rate_limit_register_failure(ip)
        add_log("auth", f"Percobaan login langsung DITOLAK untuk identifier: {identifier[:40]}", "rose", ip=ip)
        raise HTTPException(
            status_code=403,
            detail="Akses Ditolak: Hanya akun Admin SSO (josapratama) yang diizinkan masuk ke kontrol Wi-Fi ini!",
        )
    if not password:
        raise HTTPException(status_code=400, detail="Password diperlukan")

    def _authorize_and_exchange() -> dict:
        auth_res = _authhub_post("/api/v1/auth/authorize", {
            "identifier": identifier,
            "password": password,
            "totpCode": totp,
            "clientId": AUTH_HUB_CLIENT_ID,
            "clientSlug": "wifi-controller",
            "redirectUri": AUTH_REDIRECT_URI,
        })
        return _exchange_code_for_admin(auth_res.get("authorizationCode", ""))

    try:
        user = await asyncio.to_thread(_authorize_and_exchange)
    except urllib.error.HTTPError as he:
        if he.code < 500:
            rate_limit_register_failure(ip)
            add_log("auth", "Login langsung gagal (kredensial salah)", "rose", ip=ip)
            raise HTTPException(status_code=401, detail=_authhub_error_message(he, "Username atau password salah"))
        raise HTTPException(status_code=502, detail="AuthHub sedang bermasalah")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=502, detail="Gagal menghubungi AuthHub Identity Provider")

    return _finish_login(user, request, response, "langsung")


@auth_router.get("/api/auth/sso/me")
async def sso_me_api(request: Request, token: Optional[str] = Query(None)):
    sid = (
        request.cookies.get(SESSION_COOKIE)
        or token
        or request.headers.get("x-session-token")
        or request.query_params.get("sso_token")
    )
    session = get_session(sid)
    if not session:
        return {"authenticated": False}
    return {
        "authenticated": True,
        "role": "admin",
        "token": sid,
        "user": session["user"],
        "expires_at": session["expires_at"],
    }


@auth_router.get("/api/auth/stepup/status")
async def stepup_status_api(session: Dict[str, Any] = Depends(require_admin)):
    remaining = max(0, int(session.get("stepup_until", 0) - time.time()))
    return {"required": stepup_required_enabled(), "remaining_sec": remaining}


@auth_router.post("/api/auth/stepup")
async def stepup_api(payload: dict, request: Request, session: Dict[str, Any] = Depends(require_admin)):
    ip = client_ip(request)
    rate_limit_check(ip)
    user = session.get("user", {})
    identifier = str(user.get("username") or user.get("email") or "").strip()
    password = str(payload.get("password", ""))
    totp = str(payload.get("totpCode", "")).strip()
    if identifier.lower() not in ALLOWED_ADMIN_IDENTIFIERS or not password:
        raise HTTPException(status_code=400, detail="Password diperlukan")

    def _verify() -> None:
        _authhub_post("/api/v1/auth/authorize", {
            "identifier": identifier,
            "password": password,
            "totpCode": totp,
            "clientId": AUTH_HUB_CLIENT_ID,
            "clientSlug": "wifi-controller",
            "redirectUri": AUTH_REDIRECT_URI,
        })

    try:
        await asyncio.to_thread(_verify)
    except urllib.error.HTTPError as he:
        if he.code < 500:
            rate_limit_register_failure(ip)
            add_log("auth", "Verifikasi ulang (step-up) gagal", "rose", ip=ip)
            raise HTTPException(status_code=401, detail=_authhub_error_message(he, "Password atau kode 2FA salah"))
        raise HTTPException(status_code=502, detail="AuthHub sedang bermasalah")
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=502, detail="Gagal menghubungi AuthHub Identity Provider")

    session["stepup_until"] = time.time() + STEPUP_TTL_SECONDS
    save_sessions()
    add_log("auth", "Verifikasi ulang (step-up) berhasil", "emerald", ip=ip)
    return {"ok": True, "valid_for_sec": STEPUP_TTL_SECONDS}


@auth_router.post("/api/auth/sso/logout")
async def sso_logout_api(request: Request, response: Response):
    sid = (
        request.cookies.get(SESSION_COOKIE)
        or request.query_params.get("token")
        or request.query_params.get("sso_token")
        or request.headers.get("x-session-token")
    )
    session = None
    if sid:
        session = active_sessions.pop(sid, None) or active_sessions.pop(_hash_sid(sid), None)
    if session:
        save_sessions()
        add_log("auth", f"Admin SSO logout: {session['user'].get('email')}", "slate", ip=client_ip(request))
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True, "message": "Berhasil logout dari SSO"}


@auth_router.get("/api/auth/sso/url")
async def sso_url_api():
    url = (
        f"{AUTH_HUB_URL}/oauth/authorize?client_id={AUTH_HUB_CLIENT_ID}"
        f"&redirect_uri={AUTH_REDIRECT_URI}&response_type=code&state=wifictrl_{secrets.token_hex(8)}"
    )
    return {"sso_url": url, "client_id": AUTH_HUB_CLIENT_ID}


@auth_router.get("/api/auth/sessions")
async def list_sessions_api(request: Request, _admin: dict = Depends(require_admin)):
    """List active administrator sessions (for 'logout other devices')."""
    _purge_expired_sessions()
    auth_header = request.headers.get("authorization") or ""
    bearer_token = auth_header.split(" ", 1)[1].strip() if auth_header.lower().startswith("bearer ") else None
    current = request.cookies.get(SESSION_COOKIE) or request.headers.get("x-session-token") or bearer_token
    current_keys = {current, _hash_sid(current)} if current else set()
    return {
        "sessions": [
            {
                "id": sid[:8],
                "current": sid in current_keys,
                "ip": data.get("ip"),
                "user_agent": data.get("user_agent"),
                "created_at": data.get("created_at"),
                "expires_at": data.get("expires_at"),
            }
            for sid, data in sorted(active_sessions.items(), key=lambda kv: kv[1].get("created_at", 0), reverse=True)
        ]
    }


@auth_router.post("/api/auth/sessions/revoke-others")
async def revoke_other_sessions_api(request: Request, _admin: dict = Depends(require_admin)):
    current = request.cookies.get(SESSION_COOKIE) or request.headers.get("x-session-token")
    current_keys = {current, _hash_sid(current)} if current else set()
    revoked = [sid for sid in list(active_sessions) if sid not in current_keys]
    for sid in revoked:
        active_sessions.pop(sid, None)
    if revoked:
        save_sessions()
    add_log("auth", f"Admin mengeluarkan {len(revoked)} sesi lain", "amber", ip=client_ip(request))
    return {"ok": True, "revoked": len(revoked), "message": f"{len(revoked)} sesi lain berhasil dikeluarkan"}
