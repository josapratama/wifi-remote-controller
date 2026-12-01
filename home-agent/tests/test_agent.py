"""Tests for home-agent helpers. Run: cd home-agent && python -m unittest discover -s tests"""
import asyncio
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
os.environ.setdefault("ENABLE_VOICE_ALERT", "false")

import traffic_shaper as ts  # noqa: E402


class ShaperCommandTests(unittest.TestCase):
    def test_class_id_is_stable_and_never_default(self):
        self.assertEqual(ts.class_id_for_ip("192.168.100.10"), "1:640a")
        self.assertNotEqual(ts.class_id_for_ip("10.0.255.255"), ts.DEFAULT_CLASS)
        self.assertEqual(ts.class_id_for_ip("10.0.0.0"), "1:1")

    def test_limit_commands_are_argv_lists(self):
        cmds = ts.build_limit_commands("eth0", "192.168.100.10", 5)
        self.assertTrue(all(isinstance(c, list) for c in cmds))
        self.assertIn("5mbit", cmds[0])
        self.assertIn("192.168.100.10/32", cmds[1])

    def test_rejects_injection_and_bad_input(self):
        with self.assertRaises(ValueError):
            ts.build_limit_commands("eth0; rm -rf /", "192.168.100.10", 5)
        with self.assertRaises(ValueError):
            ts.build_limit_commands("eth0", "1.2.3.4; reboot", 5)
        with self.assertRaises(ValueError):
            ts.build_limit_commands("eth0", "192.168.100.10", 0)

    def test_disabled_shaper_does_not_run_tc(self):
        os.environ.pop("QOS_ENABLED", None)
        res = asyncio.run(ts.TrafficShaper().apply("192.168.100.10", 5))
        self.assertFalse(res["enforced"])


class AgentHelperTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import agent  # noqa: F401
            cls.agent = agent
        except Exception as e:  # missing deps (httpx/websockets) on dev machine
            raise unittest.SkipTest(f"agent import unavailable: {e}")

    def test_valid_mac(self):
        a = self.agent
        self.assertTrue(a.valid_mac("AA:BB:CC:DD:EE:FF"))
        self.assertTrue(a.valid_mac("aa-bb-cc-dd-ee-ff"))
        self.assertFalse(a.valid_mac("AA:BB:CC:DD:EE"))
        self.assertFalse(a.valid_mac("AA:BB:CC:DD:EE:FF; reboot"))
        self.assertFalse(a.valid_mac(None))

    def test_own_bssid_matches_other_bands_of_same_radio(self):
        a = self.agent
        a.own_bssids.clear()
        a.own_bssids.add("AA:BB:CC:DD:EE:01")
        self.assertTrue(a.is_own_bssid("AA:BB:CC:DD:EE:02"))
        self.assertFalse(a.is_own_bssid("11:22:33:44:55:66"))
        a.own_bssids.clear()

    def test_no_fabricated_bandwidth(self):
        base_dir = os.path.dirname(os.path.dirname(__file__))
        files_to_check = [os.path.join(base_dir, "agent.py")]
        mod_dir = os.path.join(base_dir, "agent_modules")
        if os.path.isdir(mod_dir):
            for name in os.listdir(mod_dir):
                if name.endswith(".py"):
                    files_to_check.append(os.path.join(mod_dir, name))
        for path in files_to_check:
            with open(path, encoding="utf-8") as fp:
                src = fp.read()
            self.assertNotIn("random.uniform(920", src, path)
            self.assertNotIn("28.4", src, path)


class RouterNoFakeDataTests(unittest.TestCase):
    def test_unreachable_router_returns_empty_not_mock(self):
        os.environ.pop("ROUTER_AUTO_MOCK", None)
        try:
            from huawei_controller import HuaweiRouterController
        except Exception as e:
            raise unittest.SkipTest(str(e))
        r = HuaweiRouterController(ip="203.0.113.1")
        self.assertFalse(r.auto_mock)

        async def offline():
            return False
        r.check_connection = offline
        res = asyncio.run(r.get_status_and_devices())
        self.assertEqual(res["devices"], [])
        self.assertFalse(res["router_reachable"])
        self.assertNotIn("Simulasi", res["model"])

    def test_lan_port_fallback_is_unknown(self):
        from huawei_controller import HuaweiRouterController
        r = HuaweiRouterController(ip="203.0.113.1")
        r.is_logged_in = True
        r.session_cookie = ""

        class Boom:
            async def get(self, *a, **k):
                raise RuntimeError("down")
        r.session = Boom()
        ports = asyncio.run(r.get_lan_port_status())
        self.assertTrue(all(p["status"] == "Unknown" for p in ports))


class SharedAndStarlinkTests(unittest.TestCase):
    def test_shared_network_utils(self):
        from shared import unescape_js_hex, estimate_distance_from_rssi, guess_vendor
        self.assertEqual(unescape_js_hex(r"192\x2e168\x2e1\x2e1"), "192.168.1.1")
        self.assertGreater(estimate_distance_from_rssi(-75, "2.4GHz"), estimate_distance_from_rssi(-45, "2.4GHz"))
        self.assertEqual(guess_vendor("iPhone-15", "00:00:00:00:00:01"), "Apple, Inc.")

    def test_starlink_standby_when_unreachable(self):
        try:
            from controllers import StarlinkController
        except Exception as e:
            raise unittest.SkipTest(str(e))
        sc = StarlinkController(dish_ip="203.0.113.1", dish_port=9200)
        sc.is_reachable_sync = lambda timeout=0.8: False
        data = asyncio.run(sc.get_status_and_telemetry())
        self.assertFalse(data["online"])
        self.assertEqual(data["state"], "STANDBY")
        self.assertEqual(data["downlink_mbps"], 0.0)


if __name__ == "__main__":
    unittest.main()
