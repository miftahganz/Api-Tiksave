import io
import json
import unittest
import urllib.error
from unittest.mock import patch

from tiksave import PREMIUM_ENDPOINTS, TikSaveClient, TikSaveError


class FakeResponse:
    def __init__(self, body, headers=None):
        self._raw = json.dumps(body).encode("utf-8")
        self.headers = headers or {}

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class MarketplaceClientTest(unittest.TestCase):
    def test_sends_api_key_and_skips_handshake(self):
        calls = []

        def fake_urlopen(req, timeout=None):
            calls.append(req)
            return FakeResponse({"code": 0, "status": "success", "data": {"ok": True}})

        client = TikSaveClient(api_key="test-key")
        with patch("tiksave.client.urllib.request.urlopen", fake_urlopen):
            res = client.creator_analytics("mrbeast", sample_size=30)

        self.assertEqual(res["code"], 0)
        self.assertEqual(len(calls), 1)
        self.assertTrue(
            calls[0].full_url.endswith(
                "prod.api.market/api/v1/mxltic/tiktok-data-api/api/analytics/creator"
            )
        )
        self.assertEqual(calls[0].headers.get("X-api-market-key"), "test-key")
        self.assertEqual(
            json.loads(calls[0].data.decode("utf-8")),
            {"username": "mrbeast", "sample_size": 30, "fresh": False},
        )

    def test_premium_error_fields(self):
        body = {
            "code": -1,
            "status": "error",
            "error_code": "PREMIUM_ENDPOINT",
            "message": "Premium endpoint.",
            "marketplace_url": "https://api.market/store/mxltic/tiktok-data-api",
        }

        def fake_urlopen(req, timeout=None):
            raise urllib.error.HTTPError(
                req.full_url, 403, "Forbidden", {}, io.BytesIO(json.dumps(body).encode())
            )

        client = TikSaveClient(api_key="test-key")
        with patch("tiksave.client.urllib.request.urlopen", fake_urlopen):
            with self.assertRaises(TikSaveError) as ctx:
                client.live_feed()

        err = ctx.exception
        self.assertEqual(err.status, 403)
        self.assertEqual(err.code, "PREMIUM_ENDPOINT")
        self.assertTrue(err.is_premium_endpoint)
        self.assertIn("api.market", err.marketplace_url)

    def test_quota_headers_and_error_fields(self):
        body = {
            "code": -1,
            "status": "error",
            "error_code": "FREE_QUOTA_EXCEEDED",
            "message": "Daily quota exceeded.",
            "retry_after": 3600,
            "quota_limit": 50,
            "quota_reset_at": 1797600000,
        }
        headers = {
            "retry-after": "3600",
            "x-free-quota-limit": "50",
            "x-free-quota-remaining": "0",
            "x-free-quota-reset": "1797600000",
        }

        def fake_urlopen(req, timeout=None):
            raise urllib.error.HTTPError(
                req.full_url, 429, "Too Many", headers, io.BytesIO(json.dumps(body).encode())
            )

        client = TikSaveClient(api_key="test-key")
        with patch("tiksave.client.urllib.request.urlopen", fake_urlopen):
            with self.assertRaises(TikSaveError) as ctx:
                client.search_video("kucing", count=5)

        err = ctx.exception
        self.assertTrue(err.is_quota_exceeded)
        self.assertEqual(err.retry_after, 3600)
        self.assertEqual(err.quota_limit, 50)
        self.assertEqual(err.quota_reset_at, 1797600000)

    def test_premium_endpoint_count(self):
        self.assertEqual(len(PREMIUM_ENDPOINTS), 16)


if __name__ == "__main__":
    unittest.main()
