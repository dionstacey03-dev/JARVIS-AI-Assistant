import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import httpx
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

    def test_local_request_limit_is_enforced(self):
        with patch.object(api, "RATE_LIMIT_MAX_REQUESTS", 1):
            api.enforce_local_rate_limit()
            with self.assertRaises(HTTPException) as raised:
                api.enforce_local_rate_limit()
        self.assertEqual(raised.exception.status_code, 429)
        self.assertIn("Retry-After", raised.exception.headers)

    def test_local_request_limit_is_atomic_under_concurrency(self):
        workers = 24
        with patch.object(api, "RATE_LIMIT_MAX_REQUESTS", 5):
            barrier = threading.Barrier(workers)

            def attempt():
                barrier.wait()
                try:
                    api.enforce_local_rate_limit()
                    return True
                except HTTPException as error:
                    if error.status_code == 429:
                        return False
                    raise

            with ThreadPoolExecutor(max_workers=workers) as pool:
                accepted = list(pool.map(lambda _: attempt(), range(workers)))

        self.assertEqual(sum(accepted), 5)
        self.assertEqual(api._rate_limit["count"], 5)


class SharedRateLimitTests(unittest.IsolatedAsyncioTestCase):
    class FakeRedisClient:
        def __init__(self, result=None, error=None):
            self.result = result
            self.error = error
            self.payload = None
            self.headers = None

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, url, headers, json):
            self.payload = json
            self.headers = headers
            if self.error:
                raise self.error
            request = httpx.Request("POST", url)
            return httpx.Response(200, json={"result": self.result}, request=request)

    async def test_shared_limiter_uses_atomic_redis_eval(self):
        fake = self.FakeRedisClient([1, 850000])
        env = {
            "UPSTASH_REDIS_REST_URL": "https://redis.example.com",
            "UPSTASH_REDIS_REST_TOKEN": "private-test-token",
            "VERCEL": "1",
        }
        with patch.dict("os.environ", env, clear=True), patch.object(api.httpx, "AsyncClient", return_value=fake):
            await api.enforce_cloud_rate_limit()
        self.assertEqual(fake.payload[0], "EVAL")
        self.assertEqual(fake.payload[3], "jarvis:cloud:rate-limit:v1")
        self.assertEqual(fake.payload[4:], ["20", "900000"])
        self.assertEqual(fake.headers["Authorization"], "Bearer private-test-token")

    async def test_shared_limiter_rejects_over_limit_with_retry_after(self):
        fake = self.FakeRedisClient([0, 1250])
        env = {
            "UPSTASH_REDIS_REST_URL": "https://redis.example.com",
            "UPSTASH_REDIS_REST_TOKEN": "private-test-token",
            "VERCEL": "1",
        }
        with patch.dict("os.environ", env, clear=True), patch.object(api.httpx, "AsyncClient", return_value=fake):
            with self.assertRaises(HTTPException) as raised:
                await api.enforce_cloud_rate_limit()
        self.assertEqual(raised.exception.status_code, 429)
        self.assertEqual(raised.exception.headers["Retry-After"], "2")

    async def test_hosted_environment_fails_closed_without_shared_store(self):
        with patch.dict("os.environ", {"VERCEL": "1"}, clear=True):
            with self.assertRaises(HTTPException) as raised:
                await api.enforce_cloud_rate_limit()
        self.assertEqual(raised.exception.status_code, 503)

    async def test_partial_redis_configuration_fails_closed(self):
        env = {"UPSTASH_REDIS_REST_URL": "https://redis.example.com"}
        with patch.dict("os.environ", env, clear=True):
            with self.assertRaises(HTTPException) as raised:
                await api.enforce_cloud_rate_limit()
        self.assertEqual(raised.exception.status_code, 503)

    async def test_redis_failure_fails_closed(self):
        fake = self.FakeRedisClient(error=httpx.ConnectError("unavailable"))
        env = {
            "UPSTASH_REDIS_REST_URL": "https://redis.example.com",
            "UPSTASH_REDIS_REST_TOKEN": "private-test-token",
        }
        with patch.dict("os.environ", env, clear=True), patch.object(api.httpx, "AsyncClient", return_value=fake):
            with self.assertRaises(HTTPException) as raised:
                await api.enforce_cloud_rate_limit()
        self.assertEqual(raised.exception.status_code, 503)

    async def test_shared_redis_url_rejects_non_https(self):
        env = {
            "UPSTASH_REDIS_REST_URL": "http://redis.example.com",
            "UPSTASH_REDIS_REST_TOKEN": "private-test-token",
        }
        with patch.dict("os.environ", env, clear=True):
            with self.assertRaises(HTTPException) as raised:
                await api.enforce_cloud_rate_limit()
        self.assertEqual(raised.exception.status_code, 503)


if __name__ == "__main__":
    unittest.main()
