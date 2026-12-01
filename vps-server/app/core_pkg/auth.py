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
