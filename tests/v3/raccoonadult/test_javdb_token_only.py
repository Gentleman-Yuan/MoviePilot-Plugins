# -*- coding: utf-8 -*-
"""Token-only (manual JWT, no username/password) tests for JavDB JD2.

Local only: every test drives JavDBClient through an in-process fake
requester. No real site is contacted and no real credential is used.

Run with:
    python3 -m unittest tests.v3.raccoonadult.test_javdb_token_only -v
"""
import importlib.util
import json
import sys
import threading
import time
import unittest
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[3]
JAVDB_PATH = ROOT / "plugins.v3" / "raccoonadult" / "javdb.py"


def _load_javdb():
    spec = importlib.util.spec_from_file_location(
        "raccoonadult_javdb_token_only_test", JAVDB_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


javdb = _load_javdb()
HOST = javdb.JAVDB_HOSTS[0]
FIXED_TS = 1784134914


class FakeResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload
        self.content = json.dumps(payload).encode("utf-8")
        self.headers = {"Content-Type": "application/json; charset=utf-8"}

    def json(self):
        return self._payload


class FakeJavDBToken:
    """In-process JD2 stand-in for the manual-token lane.

    It does not verify signatures: the JD2 signing vectors are covered by
    test_javdb_jd2.py. Here it records what was sent and lets each test
    script registration and search behaviour (429, DeviceExpired, ...).
    """

    def __init__(self, token="manual-jwt"):
        self.token = token
        self.lock = threading.Lock()
        self.calls = []
        self.registrations = []
        self.login_requests = 0
        self.device_counter = 0
        self.expired_devices = set()
        self.always_expired = False
        self.registration_delay = 0.0
        self.registration_handler = None
        self.search_handler = None
        self.movie_title = "Token Only Title"

    @staticmethod
    def _ok(data):
        return FakeResponse(200, {
            "success": 1, "action": None, "message": None, "data": data,
        })

    @staticmethod
    def _fail(action, message="failed"):
        return FakeResponse(200, {
            "success": 0, "action": action, "message": message, "data": None,
        })

    def _device_expired(self, device_id):
        with self.lock:
            return self.always_expired or device_id in self.expired_devices

    def __call__(self, method, url, **kwargs):
        parts = urlsplit(url)
        path = parts.path
        headers = {
            str(key).lower(): str(value)
            for key, value in (kwargs.get("headers") or {}).items()
        }
        with self.lock:
            self.calls.append((method, path, headers))
        if path == "/api/v2/devices":
            handler = self.registration_handler
            if handler is not None:
                result = handler(self)
                if result is not None:
                    return result
            if self.registration_delay:
                time.sleep(self.registration_delay)
            with self.lock:
                self.device_counter += 1
                index = self.device_counter
                device = {
                    "device_id": "dev-%d" % index,
                    "device_secret": "secret-%d" % index,
                }
                self.registrations.append(device)
            return self._ok(device)
        if path == "/api/v1/startup":
            return self._ok({"settings": {}})
        if path in ("/api/v1/auth/captcha", "/api/v1/sessions"):
            with self.lock:
                self.login_requests += 1
            return self._fail("InvalidCaptcha", "login must not be attempted")
        device_id = headers.get("x-jd-device", "")
        authorization = headers.get("authorization", "")
        if path == "/api/v2/search":
            handler = self.search_handler
            if handler is not None:
                result = handler(self, headers)
                if result is not None:
                    return result
            if self._device_expired(device_id):
                return self._fail("DeviceExpired", "device expired")
            if authorization != "Bearer " + self.token:
                return self._fail("JWTVerificationError", "請登錄帳號")
            return self._ok({"movies": [{"id": "abc123", "number": "ABC-123"}]})
        if path == "/api/v4/movies/abc123":
            if self._device_expired(device_id):
                return self._fail("DeviceExpired", "device expired")
            if authorization != "Bearer " + self.token:
                return self._fail("JWTVerificationError", "請登錄帳號")
            return self._ok({"movie": {"title": self.movie_title}})
        return FakeResponse(404, {
            "success": 0, "action": "NotFound", "message": "unknown path",
            "data": None,
        })


def make_client(fake, **kwargs):
    kwargs.setdefault("clock", lambda: FIXED_TS)
    kwargs.setdefault("sleeper", lambda _seconds: None)
    kwargs.setdefault("log", lambda _message: None)
    kwargs.setdefault("max_retries", 0)
    return javdb.JavDBClient("", "", fake, **kwargs)


class TokenOnlyConfiguredTest(unittest.TestCase):
    def test_search_succeeds_with_manual_token_and_no_credentials(self):
        fake = FakeJavDBToken()
        notified = []
        client = make_client(
            fake, manual_token="manual-jwt", on_token_obtained=notified.append)
        outcome = client.search("ABC-123")
        self.assertTrue(outcome.found)
        self.assertEqual(outcome.metadata["title"], "Token Only Title")
        self.assertEqual(len(fake.registrations), 1)
        self.assertEqual(fake.login_requests, 0)
        self.assertEqual(notified, [])
        search_calls = [c for c in fake.calls if c[1] == "/api/v2/search"]
        self.assertEqual(len(search_calls), 1)
        self.assertEqual(search_calls[0][2].get("authorization"),
                         "Bearer manual-jwt")
        self.assertEqual(search_calls[0][2].get("x-jd-device"), "dev-1")
        self.assertEqual(client._manual_token, "manual-jwt")

    def test_persisted_device_is_reused_without_registration(self):
        fake = FakeJavDBToken()
        client = make_client(
            fake, manual_token="manual-jwt",
            device_id="dev-persisted", device_secret="secret-persisted")
        outcome = client.search("ABC-123")
        self.assertTrue(outcome.found)
        self.assertEqual(fake.registrations, [])
        self.assertEqual(fake.login_requests, 0)
        self.assertEqual(client._device_id, "dev-persisted")
        search_calls = [c for c in fake.calls if c[1] == "/api/v2/search"]
        self.assertEqual(search_calls[0][2].get("x-jd-device"),
                         "dev-persisted")

    def test_set_credentials_without_username_or_password_is_safe(self):
        fake = FakeJavDBToken()
        client = make_client(fake, manual_token="manual-jwt")
        client.set_credentials("", "")
        client.set_credentials(None, None)
        self.assertEqual(client._get_token(HOST), "manual-jwt")
        client.set_credentials("someone", "secret")
        self.assertEqual(client._get_token(HOST), "manual-jwt")
        self.assertEqual(fake.calls, [])
        self.assertEqual(fake.login_requests, 0)

    def test_set_manual_token_updates_and_clears(self):
        fake = FakeJavDBToken(token="new-jwt")
        notified = []
        client = make_client(
            fake, manual_token="old-jwt", on_token_obtained=notified.append)
        client.set_manual_token("  new-jwt  ")
        self.assertEqual(client._get_token(HOST), "new-jwt")
        client.set_manual_token("")
        self.assertIsNone(client._manual_token)
        with self.assertRaises(javdb.JavDBAuthError):
            client._get_token(HOST)
        self.assertEqual(fake.calls, [])
        self.assertEqual(notified, [])

    def test_no_token_and_no_credentials_fails_fast_without_requests(self):
        fake = FakeJavDBToken()
        client = make_client(fake)
        with self.assertRaises(javdb.JavDBAuthError):
            client._get_token(HOST)
        self.assertEqual(fake.calls, [])
        self.assertEqual(fake.login_requests, 0)


class TokenRejectedTest(unittest.TestCase):
    def test_rejected_manual_token_is_dropped_and_does_not_login(self):
        fake = FakeJavDBToken(token="some-other-token")
        notified = []
        client = make_client(
            fake, manual_token="manual-jwt", on_token_obtained=notified.append)
        with self.assertRaises(javdb.JavDBAuthError):
            client.search("ABC-123")
        self.assertIsNone(client._manual_token)
        self.assertEqual(notified, [None])
        self.assertEqual(fake.login_requests, 0)
        search_calls = [c for c in fake.calls if c[1] == "/api/v2/search"]
        # The rejected token is not replayed.
        self.assertEqual(len(search_calls), 1)
        self.assertEqual(search_calls[0][2].get("authorization"),
                         "Bearer manual-jwt")

    def test_drop_manual_token_keeps_newer_token(self):
        fake = FakeJavDBToken(token="new-jwt")
        notified = []
        client = make_client(
            fake, manual_token="new-jwt", on_token_obtained=notified.append)
        self.assertFalse(client._drop_manual_token("old-jwt"))
        self.assertEqual(client._manual_token, "new-jwt")
        self.assertEqual(notified, [])
        self.assertEqual(
            client._get_token(HOST, force=True, rejected_token="old-jwt"),
            "new-jwt")
        self.assertEqual(client._manual_token, "new-jwt")
        self.assertEqual(notified, [])
        self.assertTrue(client._drop_manual_token("new-jwt"))
        self.assertIsNone(client._manual_token)
        self.assertEqual(notified, [None])

    def test_stale_rejection_does_not_clear_token_installed_meanwhile(self):
        fake = FakeJavDBToken(token="new-jwt")
        notified = []
        client = make_client(
            fake, manual_token="old-jwt", on_token_obtained=notified.append)

        def search_handler(fake_self, headers):
            if headers.get("authorization") == "Bearer old-jwt":
                # The host installs a fresh manual token while the
                # old-token request is in flight.
                client.set_manual_token("new-jwt")
                return fake_self._fail("JWTVerificationError", "請登錄帳號")
            return None

        fake.search_handler = search_handler
        outcome = client.search("ABC-123")
        self.assertTrue(outcome.found)
        self.assertEqual(outcome.metadata["title"], "Token Only Title")
        self.assertEqual(client._manual_token, "new-jwt")
        self.assertEqual(notified, [])
        self.assertEqual(fake.login_requests, 0)
        search_calls = [c for c in fake.calls if c[1] == "/api/v2/search"]
        self.assertEqual(
            [c[2].get("authorization") for c in search_calls],
            ["Bearer old-jwt", "Bearer new-jwt"],
        )


class DeviceExpiredTest(unittest.TestCase):
    def test_device_expired_reregisters_once_and_keeps_manual_token(self):
        fake = FakeJavDBToken()
        fake.expired_devices.add("dev-1")
        notified = []
        client = make_client(
            fake, manual_token="manual-jwt", on_token_obtained=notified.append)
        outcome = client.search("ABC-123")
        self.assertTrue(outcome.found)
        self.assertEqual(outcome.metadata["title"], "Token Only Title")
        self.assertEqual(len(fake.registrations), 2)
        self.assertEqual(client._device_id, "dev-2")
        self.assertEqual(client._manual_token, "manual-jwt")
        self.assertEqual(notified, [])
        self.assertEqual(fake.login_requests, 0)
        search_calls = [c for c in fake.calls if c[1] == "/api/v2/search"]
        self.assertEqual(len(search_calls), 2)
        self.assertTrue(all(
            c[2].get("authorization") == "Bearer manual-jwt"
            for c in search_calls))
        self.assertEqual(
            [c[2].get("x-jd-device") for c in search_calls],
            ["dev-1", "dev-2"],
        )

    def test_device_expired_twice_is_protocol_error_without_loop(self):
        fake = FakeJavDBToken()
        fake.always_expired = True
        notified = []
        client = make_client(
            fake, manual_token="manual-jwt", on_token_obtained=notified.append)
        with self.assertRaises(javdb.JavDBProtocolError):
            client._jdb_req(
                HOST, "GET", "/api/v2/search", token="manual-jwt",
                params={"q": "ABC-123", "page": "1"})
        self.assertEqual(len(fake.registrations), 2)
        search_calls = [c for c in fake.calls if c[1] == "/api/v2/search"]
        self.assertEqual(len(search_calls), 2)
        self.assertEqual(client._manual_token, "manual-jwt")
        self.assertEqual(notified, [])
        self.assertEqual(fake.login_requests, 0)

    def test_concurrent_device_expired_registers_only_once(self):
        fake = FakeJavDBToken()
        fake.expired_devices.add("dev-0")
        fake.registration_delay = 0.05
        notified = []
        client = make_client(
            fake, manual_token="manual-jwt",
            device_id="dev-0", device_secret="secret-0",
            on_token_obtained=notified.append)
        barrier = threading.Barrier(2)

        def search_handler(fake_self, headers):
            if headers.get("x-jd-device") == "dev-0":
                try:
                    barrier.wait(timeout=2.0)
                except threading.BrokenBarrierError:
                    pass
                return fake_self._fail("DeviceExpired", "device expired")
            return None

        fake.search_handler = search_handler
        results = []
        errors = []

        def worker():
            try:
                results.append(client._jdb_req(
                    HOST, "GET", "/api/v2/search", token="manual-jwt",
                    params={"q": "ABC-123", "page": "1"}))
            except Exception as exc:  # pragma: no cover - failure path
                errors.append(exc)

        threads = [threading.Thread(target=worker) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(3.0)
        self.assertEqual(errors, [])
        self.assertEqual(len(results), 2)
        for data in results:
            self.assertEqual(data["movies"][0]["number"], "ABC-123")
        self.assertEqual(len(fake.registrations), 1)
        self.assertEqual(fake.registrations[0]["device_id"], "dev-1")
        self.assertEqual(client._device_id, "dev-1")
        self.assertEqual(client._manual_token, "manual-jwt")
        self.assertEqual(notified, [])
        self.assertEqual(fake.login_requests, 0)


class DeviceRegistrationFailureTest(unittest.TestCase):
    def test_failed_registration_is_shared_and_later_call_can_retry(self):
        fake = FakeJavDBToken()
        notified = []
        client = make_client(
            fake, manual_token="manual-jwt", on_token_obtained=notified.append)
        started = threading.Event()
        release = threading.Event()
        attempts = {"count": 0}
        attempts_lock = threading.Lock()

        def registration_handler(fake_self):
            with attempts_lock:
                attempts["count"] += 1
                first = attempts["count"] == 1
            if first:
                started.set()
                release.wait(2.0)
                return FakeResponse(429, {
                    "success": 0, "action": "RateLimited",
                    "message": "slow down", "data": None,
                })
            return None

        fake.registration_handler = registration_handler
        errors = []

        def worker():
            try:
                client._ensure_device(HOST, 5.0)
            except Exception as exc:
                errors.append(exc)

        first_thread = threading.Thread(target=worker)
        first_thread.start()
        self.assertTrue(started.wait(2.0))
        second_thread = threading.Thread(target=worker)
        second_thread.start()
        time.sleep(0.15)
        release.set()
        first_thread.join(3.0)
        second_thread.join(3.0)
        self.assertEqual(len(errors), 2)
        self.assertTrue(all(
            isinstance(exc, javdb.JavDBRateLimitError) for exc in errors))
        # Both waiters shared the one failed attempt; no registration storm.
        self.assertEqual(attempts["count"], 1)
        self.assertEqual(fake.registrations, [])
        self.assertEqual(client._manual_token, "manual-jwt")
        self.assertEqual(notified, [])
        self.assertEqual(fake.login_requests, 0)

        # A later, new caller retries and succeeds.
        self.assertEqual(
            client._ensure_device(HOST, 5.0), ("dev-1", "secret-1"))
        self.assertEqual(attempts["count"], 2)
        self.assertEqual(len(fake.registrations), 1)
        self.assertEqual(client._manual_token, "manual-jwt")
        self.assertEqual(notified, [])


if __name__ == "__main__":
    unittest.main()
