import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from fastapi import HTTPException

import api.index as api


class CloudAccessTests(unittest.TestCase):
    def setUp(self):
        with api._rate_limit_lock:
            api._rate_limit.update({"count": 0, "reset_at": 0.0})

    def test_missing_server_token_fails_closed(self):
        with patch.object(api, "ACCESS_TOKEN", ""):
            with self.assertRaises(HTTPException) as raised:
                api.verify_cloud_access("Bearer " + "x" * 40)
        self.assertEqual(raised.exception.status_code, 503)

    def test_short_server_token_fails_closed(self):
        with patch.object(api, "ACCESS_TOKEN", "short"):
            with self.assertRaises(HTTPException) as raised:
                api.verify_cloud_access("Bearer short")
        self.assertEqual(raised.exception.status_code, 503)

    def test_missing_or_invalid_client_token_is_rejected(self):
        with patch.object(api, "ACCESS_TOKEN", "s" * 40):
            for supplied in (None, "Bearer " + "x" * 40):
                with self.subTest(supplied=supplied):
                    with self.assertRaises(HTTPException) as raised:
                        api.verify_cloud_access(supplied)
                    self.assertEqual(raised.exception.status_code, 401)

    def test_valid_token_is_accepted(self):
        secret = "s" * 40
        with patch.object(api, "ACCESS_TOKEN", secret):
            api.verify_cloud_access("Bearer " + secret)

    def test_provider_url_requires_https_except_loopback(self):
        with patch.dict("os.environ", {"OPENAI_BASE_URL": "http://api.example.com/v1"}):
            with self.assertRaises(HTTPException) as raised:
                api.validated_provider_base_url()
        self.assertEqual(raised.exception.status_code, 503)

    def test_provider_url_allows_loopback_http(self):
        with patch.dict("os.environ", {"OPENAI_BASE_URL": "http://127.0.0.1:1234/v1"}):
            self.assertEqual(api.validated_provider_base_url(), "http://127.0.0.1:1234/v1")

    def test_provider_url_rejects_credentials(self):
        with patch.dict("os.environ", {"OPENAI_BASE_URL": "https://user:pass@example.com/v1"}):
            with self.assertRaises(HTTPException):
                api.validated_provider_base_url()

    def test_request_limit_is_enforced(self):
        secret = "s" * 40
        with patch.object(api, "ACCESS_TOKEN", secret), patch.object(api, "RATE_LIMIT_MAX_REQUESTS", 1):
            api.verify_cloud_access("Bearer " + secret)
            with self.assertRaises(HTTPException) as raised:
                api.verify_cloud_access("Bearer " + secret)
        self.assertEqual(raised.exception.status_code, 429)
        self.assertIn("Retry-After", raised.exception.headers)

    def test_request_limit_is_atomic_under_concurrency(self):
        secret = "s" * 40
        workers = 24
        with patch.object(api, "ACCESS_TOKEN", secret), patch.object(api, "RATE_LIMIT_MAX_REQUESTS", 5):
            barrier = threading.Barrier(workers)

            def attempt():
                barrier.wait()
                try:
                    api.verify_cloud_access("Bearer " + secret)
                    return True
                except HTTPException as error:
                    if error.status_code == 429:
                        return False
                    raise

            with ThreadPoolExecutor(max_workers=workers) as pool:
                accepted = list(pool.map(lambda _: attempt(), range(workers)))

        self.assertEqual(sum(accepted), 5)
        self.assertEqual(api._rate_limit["count"], 5)


if __name__ == "__main__":
    unittest.main()
