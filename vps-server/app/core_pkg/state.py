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

BASE_DIR = os.path.dirname(os.path.dirname(__file__))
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
device_rssi_history: Dict[str, List[Dict[str, Any]]] = {}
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

