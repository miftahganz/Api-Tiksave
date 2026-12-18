import io
import json
import unittest
import warnings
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


class CreditClientTest(unittest.TestCase):
    def test_sends_x_api_key_and_skips_handshake(self):
        calls = []

        def fake_urlopen(req, timeout=None):
            calls.append(req)
            return FakeResponse({"code": 0, "status": "success", "data": {"ok": True}})

        client = TikSaveClient(api_key="ts_live_testkey")
        self.assertEqual(client.mode, "credit")
        self.assertTrue(client.credit)
        self.assertFalse(client.marketplace)
        with patch("tiksave.client.urllib.request.urlopen", fake_urlopen):
            res = client.creator_analytics("mrbeast", sample_size=30)

        self.assertEqual(res["code"], 0)
        self.assertEqual(len(calls), 1)
        self.assertEqual(
            calls[0].full_url, "https://api.tiksave.web.id/api/analytics/creator"
        )
        self.assertEqual(calls[0].headers.get("X-api-key"), "ts_live_testkey")
        self.assertIsNone(calls[0].headers.get("X-api-market-key"))
        self.assertIsNone(calls[0].headers.get("X-tiksave-session"))

    def test_legacy_bare_api_key_stays_marketplace(self):
        self.assertEqual(TikSaveClient(api_key="market-key").mode, "marketplace")
        self.assertEqual(
            TikSaveClient(marketplace_key="market-key").mode, "marketplace"
        )
        with self.assertRaises(TikSaveError) as ctx:
            TikSaveClient(api_key="ts_live_x", marketplace_key="y")
        self.assertEqual(ctx.exception.code, "AMBIGUOUS_API_KEY")

    def test_handshake_mode_warns_with_migration_message(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            client = TikSaveClient()
        self.assertEqual(client.mode, "handshake")
        self.assertEqual(len(caught), 1)
        self.assertTrue(issubclass(caught[0].category, DeprecationWarning))
        self.assertIn("deprecated and will be retired", str(caught[0].message))
        self.assertIn("tiksave.web.id/akun", str(caught[0].message))

    def test_download_audio_returns_bytes_with_key_header(self):
        calls = []

        class RawResponse(FakeResponse):
            def __init__(self, raw):
                self._raw = raw
                self.headers = {}

        def fake_urlopen(req, timeout=None):
            calls.append(req)
            return RawResponse(b"ID3fake-mp3")

        client = TikSaveClient(api_key="ts_live_testkey")
        with patch("tiksave.client.urllib.request.urlopen", fake_urlopen):
            data = client.download_audio("https://vt.tiktok.com/ZSGAgYpyv/")

        self.assertEqual(data, b"ID3fake-mp3")
        self.assertIn("/api/download/audio?url=", calls[0].full_url)
        self.assertEqual(calls[0].headers.get("X-api-key"), "ts_live_testkey")

    def test_signed_url_refuses_credit_mode(self):
        client = TikSaveClient(api_key="ts_live_testkey")
        with self.assertRaises(TikSaveError) as ctx:
            client.download_audio_url("x")
        self.assertEqual(ctx.exception.code, "SIGNED_URL_HANDSHAKE_ONLY")
        self.assertIn("download_audio", str(ctx.exception))

    def test_invalid_api_key_error_is_branchable(self):
        body = {
            "code": -1,
            "status": "error",
            "error_code": "INVALID_API_KEY",
            "message": "Invalid, disabled, or expired API key.",
        }

        def fake_urlopen(req, timeout=None):
            raise urllib.error.HTTPError(
                req.full_url, 401, "Unauthorized", {}, io.BytesIO(json.dumps(body).encode())
            )

        client = TikSaveClient(api_key="ts_live_bad")
        with patch("tiksave.client.urllib.request.urlopen", fake_urlopen):
            with self.assertRaises(TikSaveError) as ctx:
                client.user_detail("mrbeast")
        self.assertEqual(ctx.exception.status, 401)
        self.assertTrue(ctx.exception.is_invalid_api_key)



if __name__ == "__main__":
    unittest.main()
