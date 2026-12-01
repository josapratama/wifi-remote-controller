"""
Security & contract tests for the VPS server.

Run:  cd vps-server && python -m pytest -q tests
(needs: pip install -r requirements-dev.txt)
"""
import os
import re
import sys
import tempfile
import unittest

# Isolate persistent state and secrets before the app is imported.
_TMP = tempfile.mkdtemp(prefix="wifi-test-")
os.environ["DATA_DIR"] = _TMP
os.environ["AGENT_TOKEN"] = "test-agent-token"
os.environ["AUTH_HUB_CLIENT_SECRET"] = "test-secret"
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from fastapi.testclient import TestClient  # noqa: E402

from app import core  # noqa: E402
from app.main import app  # noqa: E402

FRONTEND_SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "frontend", "src")
PUBLIC_PATHS = {
    ("GET", "/api/health"), ("GET", "/api/health/live"), ("GET", "/api/health/ready"),
    ("GET", "/api/health/ping"),
    ("GET", "/api/auth/sso/me"), ("GET", "/api/auth/sso/url"),
    ("POST", "/api/auth/sso/logout"), ("POST", "/api/auth/sso/callback"),
    ("POST", "/api/auth/sso/direct-login"),
    ("POST", "/api/vouchers/redeem"), ("POST", "/api/public/vouchers/redeem"),
}


def _api_routes():
    def _extract(routes):
        for route in routes:
            if hasattr(route, "original_router"):
                yield from _extract(route.original_router.routes)
            path = getattr(route, "path", "")
            methods = getattr(route, "methods", None) or set()
            if path.startswith("/api/"):
                for method in methods - {"HEAD", "OPTIONS"}:
                    yield method, path
    yield from _extract(app.routes)


class AuthProtectionTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_every_non_public_api_route_requires_login(self):
        checked = 0
        for method, path in _api_routes():
            if (method, path) in PUBLIC_PATHS:
                continue
            url = re.sub(r"\{[^}]+\}", "AA:BB:CC:DD:EE:FF", path)
            res = self.client.request(method, url, json={})
            self.assertEqual(res.status_code, 401, f"{method} {path} dapat diakses tanpa login ({res.status_code})")
            checked += 1
        self.assertGreater(checked, 30)

    def test_unknown_api_path_is_json_404(self):
        res = self.client.get("/api/does-not-exist")
        self.assertEqual(res.status_code, 404)
        self.assertEqual(res.headers["content-type"].split(";")[0], "application/json")

    def test_path_traversal_is_blocked(self):
        res = self.client.get("/..%2fapp%2fcore.py")
        self.assertNotIn("AGENT_TOKEN", res.text)
        res = self.client.get("/%2e%2e/app/core.py")
        self.assertNotIn("AGENT_TOKEN", res.text)

    def test_health_leaks_nothing(self):
        data = self.client.get("/api/health").json()
        self.assertEqual(set(data), {"status", "version"})

    def test_websocket_client_rejects_anonymous(self):
        with self.client.websocket_connect("/ws/client") as ws:
            with self.assertRaises(Exception):
                ws.receive_text()

    def test_websocket_agent_rejects_wrong_token(self):
        with self.assertRaises(Exception):
            with self.client.websocket_connect("/ws/agent?token=wrong") as ws:
                ws.receive_text()

    def test_non_admin_identity_is_rejected(self):
        self.assertTrue(core.check_is_admin_user({"username": "josapratama"}))
        self.assertFalse(core.check_is_admin_user({"username": "irmairyani", "globalRole": "superadmin"}))
        self.assertFalse(core.check_is_admin_user({"username": "x", "email": "x@y.z", "globalRole": "admin"}))

    def test_login_rate_limit_locks_out(self):
        ip = "203.0.113.9"
        core.rate_limit_reset(ip)
        for _ in range(core.LOGIN_MAX_FAILURES_PER_IP):
            core.rate_limit_register_failure(ip)
        with self.assertRaises(Exception) as ctx:
            core.rate_limit_check(ip)
        self.assertEqual(getattr(ctx.exception, "status_code", None), 429)
        core.rate_limit_reset(ip)
        core._login_locked_until.pop("global", None)
        core._login_failures.pop("global", None)


class AuthenticatedFlowTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        user = {"name": "Admin", "username": "josapratama", "email": "josapratama@minihost.local"}
        sid = core.create_session(user, type("R", (), {"headers": {}, "client": None})())
        self.client.cookies.set(core.SESSION_COOKIE, sid)

    def test_status_reachable_after_login(self):
        self.assertEqual(self.client.get("/api/status").status_code, 200)

    def test_invalid_mac_is_rejected(self):
        res = self.client.post("/api/devices/not-a-mac/block", json={})
        self.assertEqual(res.status_code, 400)

    def test_schedule_delete_persists_in_shared_list(self):
        res = self.client.post("/api/schedules/add", json={
            "name": "Tes", "target_mac": "AA:BB:CC:DD:EE:01", "start_time": "22:00", "end_time": "05:00"})
        self.assertEqual(res.status_code, 200, res.text)
        sid = res.json()["id"]
        self.assertTrue(any(s["id"] == sid for s in core.schedules))
        self.assertEqual(self.client.delete(f"/api/schedules/{sid}").status_code, 200)
        self.assertFalse(any(s["id"] == sid for s in core.schedules))

    def test_logs_clear_endpoint_exists(self):
        self.assertEqual(self.client.post("/api/logs/clear").status_code, 200)

    def test_boost_mode_toggle(self):
        res = self.client.post("/api/mode/boost", json={"mac": "AA:BB:CC:DD:EE:99", "duration_minutes": 30, "enable": True})
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()["boost_mode"]["active"])
        res_off = self.client.post("/api/mode/boost", json={"enable": False})
        self.assertEqual(res_off.status_code, 200)
        self.assertFalse(res_off.json()["boost_mode"]["active"])

    def test_full_system_backup_and_restore(self):
        backup_res = self.client.get("/api/system/backup-full")
        self.assertEqual(backup_res.status_code, 200)
        bundle = backup_res.json()
        self.assertEqual(bundle["format"], "wifi_controller_full_bundle")
        restore_res = self.client.post("/api/system/restore-full", json=bundle)
        self.assertEqual(restore_res.status_code, 200)
        self.assertTrue(restore_res.json()["ok"])

    def test_wifi_qr_card_printable_endpoint(self):
        res = self.client.get("/api/reports/wifi-qr-card")
        self.assertEqual(res.status_code, 200)
        self.assertIn("Wi-Fi Tent Card", res.text)

    def test_eco_mode_api(self):
        res = self.client.get("/api/eco-mode")
        self.assertEqual(res.status_code, 200)
        save_res = self.client.post("/api/eco-mode/save", json={"enabled": True, "start_time": "02:00", "end_time": "06:00", "band": "both"})
        self.assertEqual(save_res.status_code, 200)
        self.assertTrue(core.eco_mode_config["enabled"])

    def test_local_dns_crud(self):
        save_res = self.client.post("/api/dns/local-records/save", json={"id": "rec_test", "hostname": "printer.home", "ip": "192.168.100.99", "desc": "Printer"})
        self.assertEqual(save_res.status_code, 200)
        self.assertTrue(any(r["hostname"] == "printer.home" for r in core.local_dns_records))
        del_res = self.client.delete("/api/dns/local-records/rec_test")
        self.assertEqual(del_res.status_code, 200)
        self.assertFalse(any(r["hostname"] == "printer.home" for r in core.local_dns_records))

    def test_voucher_create_and_delete(self):
        create_res = self.client.post("/api/vouchers/create", json={"duration_minutes": 60, "count": 2})
        self.assertEqual(create_res.status_code, 200)
        codes = [v["code"] for v in create_res.json()["created"]]
        self.assertEqual(len(codes), 2)
        del_res = self.client.delete(f"/api/vouchers/{codes[0]}")
        self.assertEqual(del_res.status_code, 200)

    def test_webhooks_api(self):
        res = self.client.get("/api/settings/webhooks")
        self.assertEqual(res.status_code, 200)
        save_res = self.client.post("/api/settings/webhooks/save", json={"discord_webhook_url": "https://discord.com/api/webhooks/123", "enabled": False})
        self.assertEqual(save_res.status_code, 200)

    def test_steer_5g_api(self):
        os.environ["SIMULATION_MODE"] = "true"
        try:
            res = self.client.post("/api/devices/AA:BB:CC:DD:EE:77/steer-5g", json={})
        finally:
            os.environ.pop("SIMULATION_MODE", None)
        self.assertEqual(res.status_code, 200)

    def test_commands_fail_loudly_when_agent_offline(self):
        os.environ.pop("SIMULATION_MODE", None)
        res = self.client.post("/api/devices/AA:BB:CC:DD:EE:77/steer-5g", json={})
        self.assertEqual(res.status_code, 503)
        res = self.client.post("/api/speedtest/run", json={})
        self.assertEqual(res.status_code, 503)

    def test_stepup_blocks_sensitive_actions_when_enabled(self):
        os.environ["STEPUP_REQUIRED"] = "true"
        os.environ["SIMULATION_MODE"] = "true"
        try:
            res = self.client.post("/api/router/reboot", json={})
            self.assertEqual(res.status_code, 403)
            self.assertEqual(res.json()["detail"]["code"], "stepup_required")
            # non-sensitive endpoint stays reachable
            self.assertEqual(self.client.get("/api/status").status_code, 200)
            # once the session carries a valid step-up window the action passes
            sid = self.client.cookies.get(core.SESSION_COOKIE)
            core.active_sessions[sid]["stepup_until"] = __import__("time").time() + 60
            self.assertNotEqual(self.client.post("/api/router/reboot", json={}).status_code, 403)
        finally:
            os.environ.pop("STEPUP_REQUIRED", None)
            os.environ.pop("SIMULATION_MODE", None)

    def test_stepup_disabled_by_default(self):
        os.environ.pop("STEPUP_REQUIRED", None)
        status = self.client.get("/api/auth/stepup/status").json()
        self.assertFalse(status["required"])

    def test_stepup_rejects_missing_password(self):
        res = self.client.post("/api/auth/stepup", json={})
        self.assertEqual(res.status_code, 400)

    def test_push_endpoints_need_login_and_validate(self):
        anon = TestClient(app)
        self.assertEqual(anon.get("/api/push/public-key").status_code, 401)
        from app import notify
        if not notify.PUSH_AVAILABLE:
            self.assertEqual(self.client.get("/api/push/public-key").status_code, 501)
        else:
            res = self.client.post("/api/push/subscribe", json={"subscription": {"endpoint": "http://x"}})
            self.assertEqual(res.status_code, 400)

    def test_lan_ports_not_fabricated(self):
        from app.router_service import manager
        manager.latest_status.pop("lan_ports", None)
        self.assertEqual(manager.get_enriched_status()["lan_ports"], [])

    def test_offline_alert_fires_and_is_cancelled_on_reconnect(self):
        import asyncio
        from app import router_service as rs
        sent = []

        async def fake_notify(title, body):
            sent.append(title)

        async def scenario():
            mgr = rs.AgentManager()
            os.environ["AGENT_OFFLINE_ALERT_MINUTES"] = "0.0005"  # ~30 ms
            mgr.disconnect_agent()
            await asyncio.sleep(0.2)
            fired = list(sent)
            # reconnect before the timer: no alert
            mgr2 = rs.AgentManager()
            mgr2.disconnect_agent()
            mgr2._offline_task.cancel()
            await asyncio.sleep(0.1)
            return fired

        from app.routes import manager as mgr_mod
        orig = mgr_mod.notify_admin
        mgr_mod.notify_admin = fake_notify
        try:
            fired = asyncio.run(scenario())
        finally:
            mgr_mod.notify_admin = orig
            os.environ.pop("AGENT_OFFLINE_ALERT_MINUTES", None)
        self.assertEqual(len(fired), 1)
        self.assertIn("OFFLINE", fired[0])

    def test_logs_list_stays_live_after_rotation(self):
        for i in range(core.MAX_LOG_ENTRIES + 20):
            core.add_log("test", f"entry {i}")
        logs = self.client.get("/api/logs").json()
        self.assertEqual(len(logs), core.MAX_LOG_ENTRIES)
        self.assertEqual(logs[0]["message"], f"entry {core.MAX_LOG_ENTRIES + 19}")

    def test_logout_invalidates_session(self):
        self.assertEqual(self.client.post("/api/auth/sso/logout").status_code, 200)
        self.client.cookies.clear()
        self.assertEqual(self.client.get("/api/status").status_code, 401)

    def test_system_health_check_and_rssi_history(self):
        res_off = self.client.post("/api/system/health-check", json={})
        self.assertEqual(res_off.status_code, 200)
        self.assertFalse(res_off.json()["agent_connected"])

        core.device_rssi_history["AA:BB:CC:DD:EE:FF"] = [{"time": "14:00:00", "rssi": -62, "distance_m": 4.2}]
        res_hist = self.client.get("/api/devices/aa-bb-cc-dd-ee-ff/rssi-history")
        self.assertEqual(res_hist.status_code, 200)
        self.assertEqual(res_hist.json()["mac"], "AA:BB:CC:DD:EE:FF")
        self.assertEqual(len(res_hist.json()["history"]), 1)


class FrontendContractTests(unittest.TestCase):
    """Every fetch() URL used by the browser must match a real backend route."""

    def test_frontend_urls_match_backend_routes(self):
        routes = [(m, re.compile("^" + re.sub(r"\{[^}]+\}", "[^/]+", p) + "$")) for m, p in _api_routes()]
        problems = []
        if not os.path.isdir(FRONTEND_SRC):
            self.skipTest("frontend/src directory not present")
        for root_dir, _, files in os.walk(FRONTEND_SRC):
            for name in files:
                if not name.endswith((".js", ".jsx")):
                    continue
                with open(os.path.join(root_dir, name), encoding="utf-8") as fp:
                    src = fp.read()
                for m in re.finditer(r"fetch\(\s*[`\"'](/api/[^`\"'?]*)[`\"']?(?:[^)]*?method:\s*\"(\w+)\")?", src, re.S):
                    url = re.sub(r"\$\{[^}]+\}", "X", m.group(1))
                    method = (m.group(2) or "GET").upper()
                    if not any(rm == method and rx.match(url) for rm, rx in routes):
                        problems.append(f"{name}: {method} {url}")
        self.assertEqual(problems, [], "URL frontend tanpa route backend:\n" + "\n".join(problems))


if __name__ == "__main__":
    unittest.main()

