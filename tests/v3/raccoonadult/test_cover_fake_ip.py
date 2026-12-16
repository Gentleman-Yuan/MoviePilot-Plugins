# -*- coding: utf-8 -*-
"""Regression tests for cover fetching behind a local TUN fake-IP DNS.

Run with: python3 -m unittest discover -s tests -v
"""
import importlib
import ipaddress
import logging
import socket
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
PLUGIN_DIR = ROOT / "plugins.v3" / "raccoonadult"
URL = "https://tp.mllsh.com/rhe951l4q/covers/d2/D2RqV3.jpg"
JPEG = b"\xff\xd8\xff\xe0fake-jpeg-for-signature-check"


def _install_app_logger_stub():
    """MoviePilot provides app.sdk.logging; local unit tests do not."""
    try:
        importlib.import_module("app.sdk.logging")
    except ModuleNotFoundError:
        app = types.ModuleType("app")
        app.__path__ = []
        sdk = types.ModuleType("app.sdk")
        sdk.__path__ = []
        logging_mod = types.ModuleType("app.sdk.logging")
        logger = logging.getLogger("raccoonadult_cover_test")
        logger.handlers = [logging.NullHandler()]
        logger.propagate = False
        logger.disabled = True
        logging_mod.logger = logger
        sys.modules["app"] = app
        sys.modules["app.sdk"] = sdk
        sys.modules["app.sdk.logging"] = logging_mod


def _load_cover_modules():
    _install_app_logger_stub()
    package = types.ModuleType("raccoonadult_cover_under_test")
    package.__path__ = [str(PLUGIN_DIR)]
    sys.modules[package.__name__] = package
    metadata = importlib.import_module(package.__name__ + ".metadata")
    cover = importlib.import_module(package.__name__ + ".adult_cover_mixin")
    return metadata, cover


metadata, cover = _load_cover_modules()


def resolver_for(*addresses, family=socket.AF_INET):
    """Build a getaddrinfo-compatible fake resolver with several answers."""
    def resolver(host, port, **kwargs):
        answers = []
        for address in addresses:
            sockaddr = (address, port) if family == socket.AF_INET else (address, port, 0, 0)
            answers.append((family, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", sockaddr))
        return answers
    return resolver


class FakeTLSResponse:
    status = 200

    def __init__(self, body):
        self._body = body

    def getheaders(self):
        return [("Content-Type", "image/jpeg"), ("Content-Length", str(len(self._body)))]

    def read(self, limit):
        return self._body[:limit]


class FakeTLSConnection:
    def __init__(self, body):
        self.body = body
        self.calls = []
        self.closed = False

    def request(self, method, path, headers=None):
        self.calls.append((method, path, dict(headers or {})))

    def getresponse(self):
        return FakeTLSResponse(self.body)

    def close(self):
        self.closed = True


class RedirectResponse:
    history = ()

    def __init__(self, location, status=302):
        self.status_code = status
        self.headers = {"Location": location}
        self.closed = False

    def close(self):
        self.closed = True


class CoverFakeIPTest(unittest.TestCase):
    def test_default_public_ip_check_stays_strict(self):
        self.assertFalse(metadata._public_ip("198.18.48.143"))
        self.assertFalse(metadata._public_ip("198.19.255.255"))
        with self.assertRaises(metadata.CoverFetchError) as raised:
            metadata._validated_cover_url(
                URL, resolver_for("198.18.48.143"))
        self.assertIn("exclusively to public IPs", str(raised.exception))
        self.assertIsNone(raised.exception.status)

    def test_default_safe_fetch_rejects_fake_ip_before_network(self):
        requester = mock.Mock(side_effect=AssertionError("must not send the request"))
        with mock.patch.object(metadata, "_open_tls_connection",
                               side_effect=AssertionError("must not connect")) as opened:
            with self.assertRaises(metadata.CoverFetchError):
                metadata.safe_fetch_cover(
                    URL, requester, resolver=resolver_for("198.18.48.143"),
                    transport="pinned")
        opened.assert_not_called()
        requester.assert_not_called()

    def test_fake_ip_opt_in_pins_original_ip_and_sends_real_hostname(self):
        connection = FakeTLSConnection(JPEG)
        opened = []

        def fake_open(address, host, connect_timeout, read_timeout):
            opened.append((address, host, connect_timeout, read_timeout))
            return connection

        requester = mock.Mock(side_effect=AssertionError("pinned path must not use requester"))
        with mock.patch.object(metadata, "_open_tls_connection", side_effect=fake_open):
            body = metadata.safe_fetch_cover(
                URL, requester, resolver=resolver_for("198.18.48.143"),
                transport="pinned", allow_fake_ip=True)

        self.assertEqual(body, JPEG)
        self.assertEqual(opened, [("198.18.48.143", "tp.mllsh.com", 5, 20)])
        requester.assert_not_called()
        self.assertEqual(connection.calls, [(
            "GET", "/rhe951l4q/covers/d2/D2RqV3.jpg",
            {"User-Agent": "Mozilla/5.0",
             "Accept": "image/jpeg,image/png,image/gif,image/webp",
             "Host": "tp.mllsh.com"},
        )])
        self.assertTrue(connection.closed)

    def test_javbus_cover_sends_site_referer_on_pinned_path(self):
        connection = FakeTLSConnection(JPEG)
        with mock.patch.object(metadata, "_open_tls_connection", return_value=connection):
            body = metadata.safe_fetch_cover(
                "https://www.javbus.com/pics/cover/cct4_b.jpg",
                mock.Mock(side_effect=AssertionError("pinned path must not use requester")),
                resolver=resolver_for("198.18.48.143"), transport="pinned",
                allow_fake_ip=True)
        self.assertEqual(body, JPEG)
        headers = connection.calls[0][2]
        self.assertEqual(headers["Host"], "www.javbus.com")
        self.assertEqual(headers["Referer"], "https://www.javbus.com/")

    def test_opt_in_accepts_only_rfc2544_ipv4_answers(self):
        for address in ("198.18.0.1", "198.19.255.255"):
            with self.subTest(address=address):
                _, host, addresses = metadata._validated_cover_url(
                    URL, resolver_for(address), allow_fake_ip=True)
                self.assertEqual(host, "tp.mllsh.com")
                self.assertEqual(addresses, [address])
        self.assertTrue(metadata._is_tun_fake_ipv4(ipaddress.ip_address("198.18.0.0")))
        self.assertFalse(metadata._is_tun_fake_ipv4(ipaddress.ip_address("198.20.0.1")))

    def test_opt_in_still_rejects_private_loopback_cgnat_and_ipv6(self):
        blocked_v4 = ("127.0.0.1", "10.0.0.1", "172.16.0.1", "192.168.1.10",
                      "169.254.1.1", "100.64.0.1", "0.0.0.0", "224.0.0.1",
                      "240.0.0.1", "192.0.2.1")
        for address in blocked_v4:
            with self.subTest(address=address), self.assertRaises(metadata.CoverFetchError):
                metadata._validated_cover_url(
                    URL, resolver_for(address), allow_fake_ip=True)
        blocked_v6 = ("::1", "fd00::1", "fe80::1", "::ffff:198.18.0.1", "2001:db8::1")
        for address in blocked_v6:
            with self.subTest(address=address), self.assertRaises(metadata.CoverFetchError):
                metadata._validated_cover_url(
                    URL, resolver_for(address, family=socket.AF_INET6),
                    allow_fake_ip=True)

    def test_all_answers_must_pass_including_private_answer_next_to_fake_ip(self):
        both = resolver_for("198.18.48.143", "192.168.1.10")
        with self.assertRaises(metadata.CoverFetchError):
            metadata._validated_cover_url(URL, both, allow_fake_ip=True)

    def test_redirect_host_is_revalidated_and_cannot_target_private_ip(self):
        def resolver(host, port, **kwargs):
            address = {"tp.mllsh.com": "198.18.48.143", "jdbstatic.com": "10.0.0.5"}[host]
            return resolver_for(address)(host, port, **kwargs)

        requester = mock.Mock(return_value=RedirectResponse("https://jdbstatic.com/cover.jpg"))
        with self.assertRaises(metadata.CoverFetchError) as raised:
            metadata.safe_fetch_cover(URL, requester, resolver=resolver, allow_fake_ip=True)
        self.assertIn("exclusively to public IPs", str(raised.exception))
        requester.assert_called_once()
        requester.return_value.close()

    def test_redirect_to_disallowed_host_is_rejected_even_with_fake_ip_opt_in(self):
        requester = mock.Mock(return_value=RedirectResponse("https://evil.example/cover.jpg"))
        with self.assertRaises(metadata.CoverFetchError) as raised:
            metadata.safe_fetch_cover(
                URL, requester, resolver=resolver_for("198.18.48.143"),
                allow_fake_ip=True)
        self.assertIn("not allowed", str(raised.exception))
        requester.assert_called_once()
        requester.return_value.close()

    def test_mixin_opts_in_on_both_retry_attempts_and_propagates_cover_error(self):
        class Probe(cover.AdultCoverMixin):
            def _jdb_request(self, *args, **kwargs):
                raise AssertionError("pinned path must not use requester")

            def _side_effects_allowed(self):
                return True

            def _jdb_proxies(self):
                return None

        probe = Probe()
        failure = metadata.CoverFetchError("Cover DNS did not resolve exclusively to public IPs")
        with mock.patch.object(cover, "safe_fetch_cover", side_effect=failure) as fetched:
            with self.assertRaises(metadata.CoverFetchError) as raised:
                probe._adult_fetch_cover(URL)
        self.assertIs(raised.exception, failure)
        self.assertNotEqual(type(raised.exception).__name__, "JavDBProtocolError")
        self.assertEqual(fetched.call_count, 2)
        for call in fetched.call_args_list:
            self.assertEqual(call.kwargs["transport"], "pinned")
            self.assertIs(call.kwargs["allow_fake_ip"], True)
            self.assertIsNone(call.kwargs["proxies"])

    def test_mixin_retry_can_succeed_with_fake_ip_opt_in(self):
        class Probe(cover.AdultCoverMixin):
            def _jdb_request(self, *args, **kwargs):
                raise AssertionError("pinned path must not use requester")

            def _side_effects_allowed(self):
                return True

            def _jdb_proxies(self):
                return None

        probe = Probe()
        failure = metadata.CoverFetchError("Cover request failed")
        with mock.patch.object(cover, "safe_fetch_cover", side_effect=[failure, JPEG]) as fetched:
            self.assertEqual(probe._adult_fetch_cover(URL), JPEG)
        self.assertEqual(fetched.call_count, 2)
        self.assertTrue(all(call.kwargs["allow_fake_ip"] is True for call in fetched.call_args_list))


if __name__ == "__main__":
    unittest.main()
