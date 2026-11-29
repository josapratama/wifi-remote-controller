import unittest
from transparent_interceptor import extract_tls_sni, extract_http_host
from app_activity_tracker import AppActivityTracker, APP_CATALOG

class TestTransparentInterceptor(unittest.TestCase):
    def test_extract_http_host(self):
        req = b"GET /watch?v=123 HTTP/1.1\r\nHost: www.youtube.com\r\nUser-Agent: Mozilla\r\n\r\n"
        host = extract_http_host(req)
        self.assertEqual(host, "www.youtube.com")

    def test_extract_http_host_with_port(self):
        req = b"POST /api/v1/auth HTTP/1.1\r\nHost: api.instagram.com:443\r\n\r\n"
        host = extract_http_host(req)
        self.assertEqual(host, "api.instagram.com")

    def test_classify_indonesian_apps(self):
        tracker = AppActivityTracker()
        self.assertEqual(tracker.classify_domain("api.gojek.com")["id"], "gojek")
        self.assertEqual(tracker.classify_domain("m.dana.id")["id"], "dana")
        self.assertEqual(tracker.classify_domain("klikbca.com")["id"], "bca")
        self.assertEqual(tracker.classify_domain("news.detik.com")["id"], "berita")
        self.assertEqual(tracker.classify_domain("www.youtube.com")["id"], "youtube")
        self.assertEqual(tracker.classify_domain("i.instagram.com")["id"], "instagram")
        self.assertEqual(tracker.classify_domain("api-va.tiktokv.com")["id"], "tiktok")

    def test_device_detail_is_standby_false_when_has_activity(self):
        tracker = AppActivityTracker()
        mac = "B6:46:B4:67:BE:84"
        tracker.record_event(mac, "192.168.100.17", "www.youtube.com", data_mb=1.5)
        detail = tracker.get_device_detail(mac)
        self.assertFalse(detail["is_standby"])
        self.assertEqual(detail["total_queries"], 1)
        self.assertEqual(detail["app_breakdown"][0]["name"], "YouTube")
        self.assertEqual(detail["recent_logs"][0]["domain"], "www.youtube.com")

if __name__ == "__main__":
    unittest.main()
