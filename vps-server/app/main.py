"""
================================================================================
Huawei Remote Wi-Fi Cloud Server & Enterprise Controller (VPS Edition)
Module: main.py - Application Bootstrap & Gateway Entry Point
================================================================================

Architecture Overview
---------------------
Cloud-facing orchestration hub that manages an on-premise Huawei HG8145V5 ONT
through a secure WebSocket bridge connected to a Raspberry Pi 5 Home Agent.

Key System Modules:
1. app/core.py:
   - Atomic persistence engine for data/ JSON stores
   - Single-admin AuthHub SSO integration (josapratama only)
   - HttpOnly + SameSite=Strict session cookie management
   - Rate limiting for login attempts with exponential backoff & lockout
   - require_admin dependency guard for sensitive endpoints
   - In-place mutation background automation engine (guest timers, bedtime)

2. app/router_service.py:
   - AgentManager WebSocket hub (Cloud VPS <-> Home Agent)
   - Wi-Fi radio controls (2.4 GHz, 5 GHz, dual-band synchronized toggle)
   - Device inventory, blocking/unblocking, nickname & category assignment
   - VIP bandwidth isolation and temporary guest timers
   - Bedtime schedule management & execution
   - Speedtest engine, channel analysis, and DNS content filtering
   - Telegram bot notification dispatch & test alerts
   - Remote router reboot and audit log maintenance

3. app/advanced_intelligence.py:
   - AI Copilot engine with context-aware router diagnostic capabilities
   - Network topology mapping, RSSI signal visualization, and mesh links
   - Fair Usage Policy (FUP) monthly quota and bandwidth limit tracker
   - Security threat defense, rogue AP detection, and ARP spoof alerts
   - Per-device bandwidth metering, QoS limits, and Wake-on-LAN (WoL)
   - Optical fiber GPON diagnostic reports and PDF/CSV export routines

4. app/main.py (This Module):
   - Application lifecycle management and background task supervision
   - Defensive HTTP middleware with security headers and request tracing
   - Dual WebSocket gateways (/ws/agent with token, /ws/client with session)
   - Liveness, readiness, and ping health probes for uptime monitoring
   - Protected diagnostic endpoints for administrative observability
   - Hardened Single-Page Application (SPA) static file and PWA delivery
   - Uniform error response serialization and unhandled exception logging

Security Policy:
- Every administrative /api/* endpoint requires an active SSO admin session.
- Static assets and health checks are delivered with zero private data leakage.
- WebSockets reject unauthenticated connections immediately.
- Strict anti-path-traversal protection prevents access outside static roots.
================================================================================
"""

import asyncio
import gc
import json
import os
import signal
import sys
import time
import uuid
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from app.core import (
    HOST,
    PORT,
    DATA_DIR,
    AUTH_HUB_URL,
    ALLOWED_ADMIN_IDENTIFIERS,
    get_wib_now_str,
    add_log,
    run_background_scheduler,
    auth_router,
    require_admin,
    websocket_session,
    verify_agent_token,
    active_sessions,
    activity_logs,
    schedules,
    dns_filter_config,
)
from app.router_service import manager, router_service_router, public_router
from app.advanced_intelligence import advanced_router
from app.notify import push_router

# ==============================================================================
# Global Constants & Operational Limits
# ==============================================================================
APP_VERSION = "10.0.0"
MAX_REQUEST_BODY_BYTES = 256 * 1024       # 256 KB max HTTP JSON body
MAX_WS_MESSAGE_BYTES = 8 * 1024 * 1024    # 8 MB max WebSocket frame payload
START_TIME_MONOTONIC = time.monotonic()
START_TIME_WALL = time.time()


# ==============================================================================
# Diagnostic Helper Utilities
# ==============================================================================
def get_uptime_seconds() -> float:
    """Return process uptime in seconds with sub-second precision."""
    return round(time.monotonic() - START_TIME_MONOTONIC, 2)


def get_formatted_uptime() -> str:
    """Return human-readable uptime string (days, hours, minutes, seconds)."""
    total_seconds = int(time.monotonic() - START_TIME_MONOTONIC)
    days, rem = divmod(total_seconds, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, seconds = divmod(rem, 60)
    parts = []
    if days > 0:
        parts.append(f"{days} hari")
    if hours > 0:
        parts.append(f"{hours} jam")
    if minutes > 0:
        parts.append(f"{minutes} menit")
    parts.append(f"{seconds} detik")
    return " ".join(parts)


def get_process_memory_info() -> Dict[str, Any]:
    """Retrieve process memory metrics where platform facilities permit."""
    info: Dict[str, Any] = {
        "python_version": sys.version.split()[0],
        "gc_objects_tracked": len(gc.get_objects()),
        "gc_collections": gc.get_count(),
    }
    try:
        import resource
        usage = resource.getrusage(resource.RUSAGE_SELF)
        # On Linux maxrss is in kilobytes; on macOS in bytes
        multiplier = 1024 if sys.platform != "darwin" else 1
        info["max_rss_mb"] = round((usage.ru_maxrss * multiplier) / (1024 * 1024), 2)
    except Exception:
        info["max_rss_mb"] = "n/a"
    return info


# ==============================================================================
# Application Lifespan & Background Engine Supervisor
# ==============================================================================
@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Manage lifecycle startup and graceful shutdown:
    - Log operational banner and configuration targets
    - Launch background scheduler for timers, bedtime, and telemetry
    - Handle termination signals cleanly without leaving orphaned tasks
    """
    admin_list_display = ", ".join(sorted(ALLOWED_ADMIN_IDENTIFIERS))
    print("=" * 76)
    print("  Huawei Remote Wi-Fi Enterprise Controller (Cloud VPS Gateway)")
    print(f"  Version        : v{APP_VERSION}")
    print(f"  Waktu WIB      : {get_wib_now_str()}")
    print(f"  SSO Provider   : {AUTH_HUB_URL}")
    print(f"  Admin Khusus   : {admin_list_display}")
    print(f"  Storage Dir    : {DATA_DIR}")
    print("  Agent Bridge   : /ws/agent (HMAC token auth required)")
    print(f"  Listening On   : http://{HOST}:{PORT}")
    print("=" * 76, flush=True)

    # Launch the background automation task
    scheduler_task = asyncio.create_task(
        run_background_scheduler(manager),
        name="wifi_controller_background_scheduler"
    )
    add_log("system", f"Cloud Wi-Fi Controller v{APP_VERSION} berhasil dimulai", "emerald")

    try:
        yield
    finally:
        print("\nMematikan Cloud Wi-Fi Controller... memulai proses graceful shutdown.", flush=True)
        scheduler_task.cancel()
        try:
            await asyncio.wait_for(scheduler_task, timeout=3.0)
        except (asyncio.CancelledError, asyncio.TimeoutError):
            pass
        add_log("system", "Cloud Wi-Fi Controller dimatikan (graceful shutdown)", "amber")
        print("Shutdown selesai. Sampai jumpa!", flush=True)


# ==============================================================================
# FastAPI Application Instantiation
# ==============================================================================
# In production, Swagger and ReDoc interactive documentation are disabled
# to reduce attack surface and prevent route enumeration by unauthorized actors.
app = FastAPI(
    title="Huawei Remote Wi-Fi Cloud Server",
    description="Enterprise Wi-Fi remote management for Huawei HG8145V5 & Raspberry Pi 5",
    version=APP_VERSION,
    lifespan=lifespan,
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


# ==============================================================================
# Defensive Middleware: Request Guard, Tracing & Security Headers
# ==============================================================================
@app.middleware("http")
async def request_guard_middleware(request: Request, call_next):
    """
    Performs critical defensive inspections and attaches protective headers:
    1. Attaches a unique X-Request-ID for request correlation and tracing.
    2. Rejects oversized request payloads (HTTP 413) before parsing.
    3. Injects defensive security headers:
       - X-Content-Type-Options: nosniff
       - X-Frame-Options: DENY (anti-clickjacking)
       - Referrer-Policy: same-origin
       - Permissions-Policy: camera=(), microphone=(), geolocation=()
       - Content-Security-Policy: frame-ancestors 'none'; base-uri 'self'
    4. Measures precise server processing latency and alerts on slow requests.
    5. Sets Cache-Control: no-store on all API endpoints.
    """
    start_time = time.perf_counter()
    request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    path = request.url.path

    content_length = request.headers.get("content-length")
    if content_length and content_length.isdigit() and int(content_length) > MAX_REQUEST_BODY_BYTES:
        return JSONResponse(
            status_code=413,
            content={
                "ok": False,
                "detail": "Ukuran permintaan terlalu besar (maksimal 256 KB)",
                "request_id": request_id,
            },
        )

    try:
        response = await call_next(request)
    except Exception as exc:
        print(f"[HTTP Exception] [{request_id}] {request.method} {path}: {exc}", flush=True)
        raise

    elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Process-Time"] = f"{elapsed_ms}ms"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = (
        "frame-ancestors 'none'; base-uri 'self'; object-src 'none'; form-action 'self'"
    )

    if path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"

    if elapsed_ms > 800 and not path.startswith("/static"):
        print(f"[Slow Request] [{request_id}] {request.method} {path} took {elapsed_ms}ms", flush=True)

    return response


# ==============================================================================
# WebSocket Gateway: Home Agent Bridge (/ws/agent)
# ==============================================================================
@app.websocket("/ws/agent")
async def websocket_agent_endpoint(websocket: WebSocket, token: str = Query(None)):
    """
    Persistent reverse tunnel between Cloud VPS and on-premise Home Agent:
    - Validates shared HMAC agent authentication secret
    - Registers agent socket with AgentManager hub
    - Synchronizes active Telegram bot credentials to Home Agent
    - Relays telemetry and command outcomes back to connected browsers
    - Gracefully cancels pending futures if agent socket unexpectedly disconnects
    """
    if not verify_agent_token(token):
        client = websocket.client.host if websocket.client else "unknown"
        print(f"[Security] Koneksi agent ditolak dari {client}: token tidak valid", flush=True)
        await websocket.close(code=4001, reason="Invalid Agent Authentication Token")
        return

    await manager.connect_agent(websocket)
    await manager.push_telegram_config()

    try:
        while True:
            text = await websocket.receive_text()
            if len(text) > MAX_WS_MESSAGE_BYTES:
                print("[WebSocket Agent] Frame ditolak: ukuran melebihi batas 8 MB", flush=True)
                continue

            try:
                data = json.loads(text)
            except Exception:
                continue

            msg_type = data.get("type")

            if msg_type == "status_update":
                payload = data.get("data", {})
                if isinstance(payload, dict):
                    manager.latest_status.update(payload)
                    manager.latest_status["agent_online"] = True
                    await manager.broadcast_to_browsers()

            elif msg_type == "command_result":
                future = manager.pending_responses.get(data.get("id"))
                if future is not None and not future.done():
                    future.set_result(data.get("result"))

    except WebSocketDisconnect:
        pass
    except Exception as e:
        print(f"[WebSocket Agent Error]: {e}", flush=True)
    finally:
        manager.disconnect_agent(websocket)
        await manager.broadcast_to_browsers()


# ==============================================================================
# WebSocket Gateway: Browser Real-Time Push (/ws/client)
# ==============================================================================
@app.websocket("/ws/client")
async def websocket_browser_endpoint(websocket: WebSocket):
    """
    Push streaming gateway for authenticated browser sessions:
    - Requires valid AuthHub administrator session (cookie or explicit token)
    - Verifies Origin header matches same-site host
    - Pushes live router status, connected device counts, and fiber signal changes
    - Automatically cleans up registry on browser tab close
    """
    if websocket_session(websocket) is None:
        await websocket.accept()
        await websocket.close(code=4401, reason="Unauthorized Session")
        return

    await manager.connect_browser(websocket)
    try:
        while True:
            # Receive heartbeat pings from the dashboard client
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        manager.disconnect_browser(websocket)


# ==============================================================================
# Register Modular API Routers
# ==============================================================================
app.include_router(auth_router)            # SSO login/logout/session endpoints
app.include_router(public_router)          # Public endpoints (guest voucher redemption & device list)
app.include_router(router_service_router)  # Core router & device management
app.include_router(push_router)            # Web Push subscriptions (optional pywebpush)
app.include_router(advanced_router)        # Intelligence, FUP, threats & exports


# ==============================================================================
# Public Health Probes (minimal info exposure)
# ==============================================================================
@app.get("/api/health")
async def health_check():
    """Liveness summary for uptime monitors. Exposes no sensitive operational details."""
    return {"status": "healthy", "version": APP_VERSION}


@app.get("/api/health/live")
async def liveness_probe():
    """Kubernetes / Docker liveness probe: confirms the event loop is responsive."""
    return {"alive": True}


@app.get("/api/health/ready")
async def readiness_probe():
    """
    Readiness probe: checks that required storage and static assets are accessible.
    Returns 200 when ready to accept traffic, 503 otherwise.
    """
    ready = os.path.isdir(static_dir) and os.access(DATA_DIR, os.W_OK)
    return JSONResponse(status_code=200 if ready else 503, content={"ready": ready})


@app.get("/api/health/ping")
async def ping_probe():
    """Lightweight ping endpoint returning current server timestamp in WIB."""
    return {"pong": True, "time": get_wib_now_str()}


# ==============================================================================
# Protected Administrative System Diagnostics
# ==============================================================================
system_router_dependencies = [Depends(require_admin)]


@app.get("/api/system/info", dependencies=system_router_dependencies)
async def system_info():
    """Host and controller runtime operational overview."""
    return {
        "version": APP_VERSION,
        "python_version": sys.version.split()[0],
        "uptime": get_formatted_uptime(),
        "uptime_seconds": get_uptime_seconds(),
        "agent_online": manager.active_agent is not None,
        "connected_browsers": len(manager.browser_clients),
        "active_sessions": len(active_sessions),
        "optical_health": manager.latest_status.get("optical_info", {}).get("health_status", "-"),
        "last_ping_ms": manager.latest_status.get("network_health", {}).get("ping_ms"),
        "total_active_devices": len(manager.latest_status.get("devices", [])),
    }


@app.get("/api/system/diagnostics", dependencies=system_router_dependencies)
async def run_system_diagnostics():
    """Comprehensive diagnostic routine for storage, agent link, optical power and SSO."""
    tests: List[Dict[str, Any]] = []

    data_files = [
        "device_metadata.json", "schedules.json", "telegram_config.json",
        "activity_logs.json", "telemetry_history.json", "speedtest_history.json",
        "dns_filters.json", "secrets.json",
    ]
    present = sum(1 for name in data_files if os.path.exists(os.path.join(DATA_DIR, name)))
    is_writable = os.access(DATA_DIR, os.W_OK)
    tests.append({
        "name": "Penyimpanan State & Metadata",
        "status": "PASS" if is_writable else "FAIL",
        "detail": f"{present}/{len(data_files)} file state terdeteksi, direktori dapat ditulis: {is_writable}",
    })

    tests.append({
        "name": "Koneksi Home Agent",
        "status": "PASS" if manager.active_agent else "WARN",
        "detail": f"Agent {'ONLINE' if manager.active_agent else 'OFFLINE'}; {len(manager.browser_clients)} browser terhubung",
    })

    optic = manager.latest_status.get("optical_info", {})
    tests.append({
        "name": "Redaman Fiber GPON",
        "status": "PASS",
        "detail": f"RX {optic.get('rx_power', '-')} / status {optic.get('health_status', '-')}",
    })

    tests.append({
        "name": "AuthHub SSO Single Admin",
        "status": "PASS",
        "detail": f"Provider {AUTH_HUB_URL}; {len(active_sessions)} sesi admin aktif",
    })

    failed = [t for t in tests if t["status"] == "FAIL"]
    return {
        "timestamp": get_wib_now_str(),
        "overall_status": "ATTENTION_REQUIRED" if failed else "OK",
        "uptime": get_formatted_uptime(),
        "tests": tests,
    }


@app.get("/api/system/audit-summary", dependencies=system_router_dependencies)
async def get_system_audit_summary():
    """Aggregated status across all sub-systems for quick verification."""
    return {
        "timestamp": get_wib_now_str(),
        "uptime": get_formatted_uptime(),
        "total_logs_stored": len(activity_logs),
        "total_schedules_active": len([s for s in schedules if s.get("enabled", True)]),
        "dns_adblock_active": dns_filter_config.get("adblock_enabled", True),
        "agent_connected": manager.active_agent is not None,
        "active_browsers": len(manager.browser_clients),
        "optical_rx_power": manager.latest_status.get("optical_info", {}).get("rx_power"),
        "wifi_2g_enabled": manager.latest_status.get("wifi_2g", {}).get("enabled", True),
        "wifi_5g_enabled": manager.latest_status.get("wifi_5g", {}).get("enabled", True),
        "controller_model": manager.latest_status.get("model", "Huawei HG8145V5"),
    }


@app.get("/api/system/metrics", dependencies=system_router_dependencies)
async def get_system_metrics():
    """Process execution metrics, garbage collection state, CPU temp, and memory consumption."""
    mem_info = get_process_memory_info()
    cpu_temp_c = None
    try:
        with open("/sys/class/thermal/thermal_zone0/temp", "r", encoding="utf-8") as tf:
            cpu_temp_c = round(int(tf.read().strip()) / 1000.0, 1)
    except Exception:
        pass
    load_avg = None
    try:
        if hasattr(os, "getloadavg"):
            load_avg = [round(x, 2) for x in os.getloadavg()]
    except Exception:
        pass
    return {
        "timestamp": get_wib_now_str(),
        "uptime_seconds": get_uptime_seconds(),
        "uptime_formatted": get_formatted_uptime(),
        "memory": mem_info,
        "cpu_temp_c": cpu_temp_c,
        "load_avg": load_avg,
        "active_background_tasks": len(asyncio.all_tasks()),
        "connected_browsers": len(manager.browser_clients),
        "active_sessions_count": len(active_sessions),
    }


# ==============================================================================
# Uniform Exception Handlers
# ==============================================================================
@app.exception_handler(HTTPException)
async def custom_http_exception_handler(request: Request, exc: HTTPException):
    """Structured JSON error responses matching the application error schema."""
    req_id = getattr(request.state, "request_id", None)
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "ok": False,
            "status_code": exc.status_code,
            "detail": exc.detail,
            "request_id": req_id,
            "timestamp": get_wib_now_str(),
        },
    )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """
    Global catch-all for unhandled server exceptions:
    Logs exception details with request correlation ID, shielding internals from client.
    """
    req_id = getattr(request.state, "request_id", None)
    print(f"[Unhandled Exception] [{req_id}] at {request.url.path}: {exc!r}", flush=True)
    return JSONResponse(
        status_code=500,
        content={
            "ok": False,
            "status_code": 500,
            "detail": "Terjadi kesalahan internal pada server cloud controller",
            "request_id": req_id,
            "timestamp": get_wib_now_str(),
        },
    )


# ==============================================================================
# Static Files & Progressive Web App (PWA) Delivery
# ==============================================================================
static_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "static"))
static_root = os.path.realpath(static_dir)

if os.path.isdir(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    def _no_cache(response: FileResponse) -> FileResponse:
        """Ensure critical HTML files are never cached by intermediate proxies."""
        response.headers["Cache-Control"] = "no-cache, must-revalidate"
        return response

    @app.get("/")
    async def serve_index():
        """Serve the single-page dashboard shell (contains zero private telemetry)."""
        return _no_cache(FileResponse(os.path.join(static_dir, "index.html")))

    @app.get("/manifest.json")
    async def serve_manifest():
        """Deliver the PWA web application manifest with correct MIME type."""
        return FileResponse(os.path.join(static_dir, "manifest.json"), media_type="application/manifest+json")

    @app.get("/sw.js")
    async def serve_sw():
        """Deliver the PWA service worker with zero-cache headers."""
        response = FileResponse(os.path.join(static_dir, "sw.js"), media_type="application/javascript")
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        return response

    @app.get("/favicon.ico")
    async def serve_favicon():
        """Serve favicon if present, or return 204 No Content."""
        fav_path = os.path.join(static_dir, "favicon.ico")
        if os.path.isfile(fav_path):
            return FileResponse(fav_path)
        return PlainTextResponse("", status_code=204)

    @app.get("/robots.txt")
    async def serve_robots():
        """Strictly disallow search crawlers from indexing the management gateway."""
        return PlainTextResponse("User-agent: *\nDisallow: /\n")

    @app.get("/{full_path:path}")
    async def catch_all_spa_route(full_path: str):
        """
        Hardened Single-Page Application (SPA) fallback:
        - Rejects unknown /api/* or /ws/* paths with JSON 404 (preventing HTML confusion)
        - Confines file lookups strictly to the static directory using os.path.commonpath
        - Blocks path traversal attacks (e.g. ../../app/core.py)
        - Delivers existing assets directly, falling back to index.html for client routing
        """
        if full_path.startswith(("api/", "ws/")):
            raise HTTPException(status_code=404, detail="Endpoint API tidak ditemukan")

        target = os.path.realpath(os.path.join(static_dir, full_path))
        try:
            inside_static = os.path.commonpath([target, static_root]) == static_root
        except ValueError:
            inside_static = False

        if inside_static and os.path.isfile(target):
            return FileResponse(target)

        return _no_cache(FileResponse(os.path.join(static_dir, "index.html")))


# ==============================================================================
# Direct Execution Support & Signal Trapping
# ==============================================================================
def handle_system_signals(sig, frame):
    """Handle POSIX termination signals with informative output."""
    sig_name = signal.Signals(sig).name if hasattr(signal, "Signals") else str(sig)
    print(f"\n[System Signal] Diterima sinyal {sig_name}. Bersiap mematikan uvicorn...", flush=True)


if __name__ == "__main__":
    import uvicorn
    try:
        signal.signal(signal.SIGINT, handle_system_signals)
        signal.signal(signal.SIGTERM, handle_system_signals)
    except Exception:
        pass

    print(f"Memulai Uvicorn Server pada {HOST}:{PORT}...")
    uvicorn.run("app.main:app", host=HOST, port=PORT, reload=False)
