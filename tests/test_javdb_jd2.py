# -*- coding: utf-8 -*-
"""Regression tests for the RaccoonAdult JavDB JD2 client.

Local only (pyproject excludes tests/ from the plugin package). Run with:
    python3 -m unittest discover -s tests -v
"""
import hashlib
import hmac
import importlib.util
import json
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qsl, urlsplit

ROOT = Path(__file__).resolve().parents[1]
JAVDB_PATH = ROOT / "plugins.v3" / "raccoonadult" / "javdb.py"


def _load_javdb():
    spec = importlib.util.spec_from_file_location("raccoonadult_javdb_test", JAVDB_PATH)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


javdb = _load_javdb()
HOST = javdb.JAVDB_HOSTS[0]
FIXED_TS = 1784134914
FIXED_NONCE = "0123456789abcdefghijklmn"


class FakeResponse:
    def __init__(self, status_code, payload, headers=None):
        self.status_code = status_code
        self._payload = payload
        self.content = json.dumps(payload).encode("utf-8")
        self.headers = {"Content-Type": "application/json; charset=utf-8"}
        if headers:
            self.headers.update(headers)

    def json(self):
        return self._payload


class FakeJavDB:
    """In-process stand-in that verifies JD2 signatures like the server."""

    def __init__(self):
        self.device_secret = "device-secret-1"
        self.device_id = "zgderkluz0.fake-device"
        self.registrations = 0
        self.captcha_fetches = 0
        self.session_forms = []
        self.calls = []
        self.session_responses = []
        self.search_responses = {}
        self.registration_delay = 0.0
        self.lock = threading.Lock()

    def __call__(self, method, url, **kwargs):
        parts = urlsplit(url)
        path = parts.path
        query = parts.query
        body = kwargs.get("data")
        if body is None:
            body = b""
        elif isinstance(body, str):
            body = body.encode("utf-8")
        headers = {str(k).lower(): str(v) for k, v in (kwargs.get("headers") or {}).items()}
        with self.lock:
            self.calls.append((method, path, query, body, headers))
        if path == "/api/v2/devices":
            if self.registration_delay:
                time.sleep(self.registration_delay)
            self._verify(method, path, query, body, headers, key_header="x-jd-key",
                         signer=javdb.JAVDB_APP_KEY_ID,
                         secret=javdb.JAVDB_APP_SIGNING_KEY)
            self.registrations += 1
            self.last_registration_signature = headers["x-jd-sign"]
            self.registration_body = json.loads(body.decode("utf-8"))
            return FakeResponse(200, {
                "success": 1, "action": None, "message": None,
                "data": {"device_id": self.device_id,
                         "device_secret": self.device_secret,
                         "server_time": FIXED_TS},
            })
        self._verify(method, path, query, body, headers)
        if path == "/api/v1/startup":
            return FakeResponse(200, {"success": 1, "action": None,
                                      "message": None, "data": {"settings": {}}})
        if path == "/api/v1/auth/captcha":
            self.captcha_fetches += 1
            return FakeResponse(200, {
                "success": 1, "action": None, "message": None,
                "data": {"captcha_key": "key%d" % self.captcha_fetches,
                         "image": "data:image/png;base64,AAAA"},
            })
        if path == "/api/v1/sessions":
            form = dict(parse_qsl(body.decode("utf-8"), keep_blank_values=True))
            self.session_forms.append(form)
            if not self.session_responses:
                return FakeResponse(200, {
                    "success": 0, "action": "InvalidCaptcha",
                    "message": "驗證碼錯誤，請重新輸入", "data": None,
                })
            return FakeResponse(200, self.session_responses.pop(0))
        if path == "/api/v2/search":
            token = headers.get("authorization", "")
            reply = self.search_responses.get(token)
            if reply is not None:
                return FakeResponse(200, reply)
            if token != "Bearer good-token":
                return FakeResponse(200, {
                    "success": 0, "action": "JWTVerificationError",
                    "message": "請登錄帳號", "data": None,
                })
            return FakeResponse(200, {
                "success": 1, "action": None, "message": None,
                "data": {"movies": [{"id": "abc123", "number": "ABC-123"}]},
            })
        if path == "/api/v4/movies/abc123":
            return FakeResponse(200, {
                "success": 1, "action": None, "message": None,
                "data": {"movie": {
                    "title": "测试标题", "origin_title": "テスト",
                    "release_date": "2026-01-02", "duration": 120,
                    "score": "4.6", "actors": [], "tags": [],
                    "cover_url": "", "maker_name": "", "series_name": "",
                }},
            })
        raise AssertionError("unexpected request %s %s" % (method, path))

    def _verify(self, method, path, query, body, headers, key_header=None,
                signer=None, secret=None):
        signer = signer or headers.get("x-jd-device")
        secret = secret or self.device_secret
        if key_header is not None:
            signer = headers.get(key_header)
            assert signer == javdb.JAVDB_APP_KEY_ID, headers
            assert "x-jd-device" not in headers, headers
        else:
            assert signer == self.device_id, headers
            assert "x-jd-key" not in headers, headers
        assert headers.get("user-agent") == "Dart/3.14 (dart:io)", headers
        assert headers.get("accept-language") == "zh-TW", headers
        canonical = javdb._jd2_canonical(
            method, path, query, body, int(headers["x-jd-ts"]),
            headers["x-jd-nonce"], signer,
        )
        expected = javdb._jd2_sign(secret, canonical)
        if not hmac.compare_digest(expected, headers["x-jd-sign"]):
            raise AssertionError("bad JD2 signature for %s %s?%s body=%r" % (
                method, path, query, body))


class Jd2ProtocolTest(unittest.TestCase):
    def test_registration_golden_vector(self):
        body = b'{"platform":"android","app_version":"official","app_version_number":"1.9.44"}'
        canonical = javdb._jd2_canonical(
            "POST", "/api/v2/devices", "", body, 1784134914,
            "0123456789abcdefghijklmn", "zgderkluz0",
        )
        self.assertEqual(
            canonical,
            "JD2\nPOST\n/api/v2/devices\n\n"
            + hashlib.sha256(body).hexdigest()
            + "\n1784134914\n0123456789abcdefghijklmn\nzgderkluz0",
        )
        self.assertEqual(
            canonical,
            "JD2\nPOST\n/api/v2/devices\n\n"
            "aadcd3048b21493b2dc194ff06e5add1cea71cf0c18a84faaf2176c3ba4d7cdb\n"
            "1784134914\n0123456789abcdefghijklmn\nzgderkluz0",
        )
        self.assertEqual(
            javdb._jd2_sign(javdb.JAVDB_APP_SIGNING_KEY, canonical),
            "3b98dcf61b600e67ed2c1c2a98517262b0838d9929a8fb2861ff03d43a7244b7",
        )

    def test_device_request_golden_vector(self):
        query = "filter_by=%3At%3Am%3A%3A%3A%3A&limit=20&order_by=desc&page=1&sort_by=update"
        canonical = javdb._jd2_canonical(
            "GET", "/api/v1/movies/tags", query, b"", 1784134914,
            "0123456789abcdefghijklmn", "device-1",
        )
        self.assertEqual(
            canonical,
            "JD2\nGET\n/api/v1/movies/tags\n" + query + "\n"
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855\n"
            "1784134914\n0123456789abcdefghijklmn\n"
            "device-1",
        )
        self.assertEqual(
            javdb._jd2_sign("device-secret-1", canonical),
            "dac5f8513752312c916a2075e7bba65879cf0547b57a09b008524639234612bb",
        )

    def test_public_params_use_jd2_version_pair(self):
        client = javdb.JavDBClient("u", "p", lambda *a, **k: None)
        params = client._public_params()
        self.assertEqual(params["app_version"], "official")
        self.assertEqual(params["app_version_number"], "1.9.44")

    def test_nonce_shape(self):
        for _ in range(20):
            nonce = javdb._jd2_nonce()
            self.assertEqual(len(nonce), 24)
            self.assertRegex(nonce, r"^[A-Za-z0-9]{24}$")


class Jd2ClientFlowTest(unittest.TestCase):
    def _client(self, fake=None, **kwargs):
        fake = fake or FakeJavDB()
        client = javdb.JavDBClient(
            "tester", "secret", fake, clock=lambda: FIXED_TS,
            sleeper=lambda _s: None, log=lambda _m: None, max_retries=0,
            **kwargs
        )
        return client, fake

    def test_first_request_registers_device_then_signs(self):
        client, fake = self._client()
        seen = []
        client._on_device_obtained = seen.append
        with mock.patch.object(javdb, "_jd2_nonce", return_value=FIXED_NONCE):
            data = client._request_with_retry(HOST, "GET", "/api/v1/startup")
        self.assertEqual(data, {"settings": {}})
        self.assertEqual(fake.registrations, 1)
        self.assertEqual(fake.registration_body, {
            "platform": "android", "app_version": "official",
            "app_version_number": "1.9.44",
        })
        self.assertEqual(
            fake.last_registration_signature,
            "3b98dcf61b600e67ed2c1c2a98517262b0838d9929a8fb2861ff03d43a7244b7",
        )
        self.assertEqual(client._device_id, fake.device_id)
        self.assertEqual(client._device_secret, fake.device_secret)
        self.assertEqual(seen, [{"device_id": fake.device_id,
                                 "device_secret": fake.device_secret}])
        # next requests reuse the registered device
        client._request_with_retry(HOST, "GET", "/api/v1/startup")
        self.assertEqual(fake.registrations, 1)

    def test_persisted_device_credentials_skip_registration(self):
        fake = FakeJavDB()
        client, _ = self._client(
            fake, device_id=fake.device_id, device_secret=fake.device_secret,
        )
        data = client._request_with_retry(HOST, "GET", "/api/v1/startup")
        self.assertEqual(fake.registrations, 0)
        self.assertEqual(data, {"settings": {}})
        self.assertTrue(any(call[1] == "/api/v1/startup" for call in fake.calls))

    def test_concurrent_first_requests_register_once(self):
        fake = FakeJavDB()
        fake.registration_delay = 0.15
        client, _ = self._client(fake)
        results = []
        errors = []

        def worker():
            try:
                results.append(client._request_with_retry(
                    HOST, "GET", "/api/v1/startup",
                ))
            except Exception as exc:  # pragma: no cover - diagnostic aid
                errors.append(exc)

        threads = [threading.Thread(target=worker) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=5)
        self.assertEqual(errors, [])
        self.assertEqual(len(results), 2)
        self.assertEqual(fake.registrations, 1)

    def test_query_string_is_encoded_signed_and_sent_verbatim(self):
        fake = FakeJavDB()
        client, _ = self._client(
            fake, device_id=fake.device_id, device_secret=fake.device_secret,
        )
        params = {"q": "中文 空格:/&=", "page": "1"}
        # bad bearer token -> JWTVerificationError -> JavDBAuthError
        with self.assertRaises(javdb.JavDBAuthError):
            client._request_with_retry(
                HOST, "GET", "/api/v2/search", token="bad", params=params,
            )
        call = [c for c in fake.calls if c[1] == "/api/v2/search"][0]
        method, path, query, body, headers = call
        pairs = dict(parse_qsl(query, keep_blank_values=True))
        self.assertEqual(pairs["q"], "中文 空格:/&=")
        self.assertEqual(pairs["page"], "1")
        self.assertEqual(pairs["app_version"], "official")
        self.assertEqual(pairs["app_version_number"], "1.9.44")
        self.assertIn("q=%E4%B8%AD%E6%96%87+%E7%A9%BA%E6%A0%BC%3A%2F%26%3D", query)
        self.assertEqual(body, b"")
        self.assertEqual(headers["authorization"], "Bearer bad")

    def test_post_form_bytes_and_content_type_are_signed(self):
        fake = FakeJavDB()
        client, _ = self._client(
            fake, device_id=fake.device_id, device_secret=fake.device_secret,
        )
        form = {"username": "张三", "password": "p a&b=c",
                "captcha_key": "key-1", "captcha": "abcde"}
        with self.assertRaises(javdb.JavDBAuthError):
            client._request_with_retry(HOST, "POST", "/api/v1/sessions", form=form)
        call = [c for c in fake.calls if c[1] == "/api/v1/sessions"][0]
        method, path, query, body, headers = call
        self.assertEqual(headers["content-type"],
                         "application/x-www-form-urlencoded")
        self.assertEqual(
            body,
            b"captcha=abcde&captcha_key=key-1&password=p+a%26b%3Dc"
            b"&username=%E5%BC%A0%E4%B8%89",
        )
        self.assertEqual(fake.session_forms[-1], form)

    def test_auth_failure_detection_covers_jd2_actions(self):
        self.assertTrue(javdb.JavDBClient._auth_failure_payload({
            "success": 0, "action": "JWTVerificationError",
            "message": "請登錄帳號", "data": None}))
        self.assertTrue(javdb.JavDBClient._auth_failure_payload({
            "success": 0, "action": "InvalidCaptcha",
            "message": "驗證碼錯誤，請重新輸入", "data": None}))
        self.assertTrue(javdb.JavDBClient._auth_failure_payload({
            "success": 0, "code": 401}))
        self.assertFalse(javdb.JavDBClient._auth_failure_payload({
            "success": 0, "action": "UpgradeRequired",
            "message": "请更新 App 到最新版本后再试", "data": None}))

    def test_invalid_captcha_retries_with_a_fresh_captcha(self):
        fake = FakeJavDB()
        fake.session_responses = [
            {"success": 0, "action": "InvalidCaptcha",
             "message": "驗證碼錯誤，請重新輸入", "data": None},
            {"success": 1, "action": None, "message": None,
             "data": {"token": "good-token"}},
        ]
        client, _ = self._client(
            fake, device_id=fake.device_id, device_secret=fake.device_secret,
        )
        client._solve_captcha = lambda image: "abcde"
        token = client._login_with_captcha(HOST)
        self.assertEqual(token, "good-token")
        self.assertEqual(fake.captcha_fetches, 2)
        self.assertEqual([f["captcha_key"] for f in fake.session_forms],
                         ["key1", "key2"])
        self.assertEqual(len(fake.session_forms), 2)

    def test_stale_token_relogins_and_search_succeeds(self):
        fake = FakeJavDB()
        fake.session_responses = [
            {"success": 1, "action": None, "message": None,
             "data": {"token": "expired-token"}},
            {"success": 1, "action": None, "message": None,
             "data": {"token": "good-token"}},
        ]
        client, _ = self._client(
            fake, device_id=fake.device_id, device_secret=fake.device_secret,
        )
        client._solve_captcha = lambda image: "abcde"
        outcome = client.search("ABC-123")
        self.assertTrue(outcome.found)
        self.assertEqual(outcome.metadata["title"], "测试标题")
        self.assertEqual(fake.captcha_fetches, 2)
        auth_headers = [c[4].get("authorization") for c in fake.calls
                        if c[1] == "/api/v2/search"]
        self.assertEqual(auth_headers, ["Bearer expired-token", "Bearer good-token"])

    def test_upgrade_required_is_not_an_auth_failure(self):
        fake = FakeJavDB()
        fake.search_responses["Bearer whatever"] = {
            "success": 0, "action": "UpgradeRequired",
            "message": "请更新 App 到最新版本后再试", "data": None,
        }
        client, _ = self._client(
            fake, device_id=fake.device_id, device_secret=fake.device_secret,
            manual_token="whatever",
        )
        with self.assertRaises(javdb.JavDBProtocolError):
            client._request_with_retry(
                HOST, "GET", "/api/v2/search", token="whatever",
                params={"q": "ABC-123", "page": "1"},
            )


if __name__ == "__main__":
    unittest.main()
