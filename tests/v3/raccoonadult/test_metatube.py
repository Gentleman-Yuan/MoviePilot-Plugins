# -*- coding: utf-8 -*-
"""Offline tests for the optional MetaTube aggregation source."""
import importlib
import logging
import math
import os
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PLUGIN_DIR = ROOT / "plugins.v3" / "raccoonadult"


def _install_logger_stub():
    try:
        importlib.import_module("app.sdk.logging")
    except ModuleNotFoundError:
        app = types.ModuleType("app")
        app.__path__ = []
        sdk = types.ModuleType("app.sdk")
        sdk.__path__ = []
        logmod = types.ModuleType("app.sdk.logging")
        log = logging.getLogger("raccoonadult_metatube_test")
        log.handlers = [logging.NullHandler()]
        log.propagate = False
        log.disabled = True
        logmod.logger = log
        sys.modules["app"] = app
        sys.modules["app.sdk"] = sdk
        sys.modules["app.sdk.logging"] = logmod


def _load_modules():
    _install_logger_stub()
    pkg = types.ModuleType("raccoonadult_metatube_under_test")
    pkg.__path__ = [str(PLUGIN_DIR)]
    sys.modules[pkg.__name__] = pkg
    mt = importlib.import_module(pkg.__name__ + ".metatube")
    scrape = importlib.import_module(pkg.__name__ + ".adult_scrape_mixin")
    organize = importlib.import_module(pkg.__name__ + ".adult_mixin")
    adult = importlib.import_module(pkg.__name__ + ".adult")
    return mt, scrape, organize, adult


mt, scrape, organize, adult = _load_modules()


class FakeResponse:
    def __init__(self, status=200, payload=None, headers=None, raw=None):
        self.status_code = status
        self._payload = payload
        self.headers = headers if headers is not None else {
            "Content-Type": "application/json; charset=utf-8"}
        if raw is not None:
            self.content = raw
        elif isinstance(payload, Exception):
            self.content = b"not-json"
        else:
            import json
            self.content = json.dumps(payload or {}).encode("utf-8")

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


class QueueRequester:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.calls = []

    def __call__(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        if not self.answers:
            raise AssertionError("unexpected HTTP request")
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def search_item(provider="JavBus", movie_id="DASS-968", number="DASS-968"):
    return {"provider": provider, "id": movie_id, "number": number}


def detail_item(provider="JavBus", movie_id="DASS-968", **extra):
    item = {
        "title": "MetaTube 测试标题",
        "provider": provider,
        "id": movie_id,
        "number": "DASS-968",
        "release_date": "2026-05-21T00:00:00Z",
        "runtime": 119,
        "summary": "测试简介",
        "maker": "Maker",
        "series": "Series",
        "director": "Director",
        "label": "Label",
        "actors": ["演员甲", "演员乙"],
        "genres": ["剧情"],
        "big_cover_url": "https://pics.dmm.co.jp/digital/video/x/xpl.jpg",
        "preview_images": [
            "https://awsimgsrc.dmm.co.jp/pics_dig/x/x-1.jpg"],
        "score": 4.2,
    }
    item.update(extra)
    return item


def make_client(requester, **kwargs):
    return mt.MetatubeClient("http://metatube.local:8080/v1/", requester,
                             token="top-secret-token", **kwargs)


class UrlAndNormalizationTest(unittest.TestCase):
    def test_normalize_base_url_accepts_root_v1_and_ip_literals(self):
        self.assertEqual(mt.normalize_base_url("http://172.17.0.5:8080/v1/"),
                         "http://172.17.0.5:8080")
        self.assertEqual(mt.normalize_base_url("HTTPS://Meta.Tube.Example/"),
                         "https://meta.tube.example")
        self.assertEqual(mt.normalize_base_url("http://[::1]:8080/v1"),
                         "http://[::1]:8080")
        for bad in ("", "ftp://host", "http://user:pw@host", "http://host/a",
                    "http://host/v1/extra", "http://host/?token=x",
                    "http://host/#frag", "http://host\\evil", "http://host:99999",
                    "http://bad_host:8080", None):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    mt.normalize_base_url(bad)

    def test_cover_url_only_returns_allowlisted_https_images(self):
        dmm = "http://awsimgsrc.dmm.co.jp//pics_dig/x/xpl.jpg"
        self.assertEqual(mt.cover_url(dmm),
                         "https://awsimgsrc.dmm.co.jp//pics_dig/x/xpl.jpg")
        self.assertTrue(mt.cover_url(
            "https://www.mgstage.com/images/x.jpg"))
        self.assertTrue(mt.cover_url(
            "https://pics.dmm.co.jp:443/x.jpg"))
        # MetaTube providers serve their covers from provider-owned CDNs.
        for good in ("https://www.javbus.com/pics/cover/x.jpg",
                     "https://contents-thumbnail2.fc2.com/w276/x.png",
                     "https://storage201000.contents.fc2.com/file/x.png",
                     "https://img.fc2db.net/wp-content/uploads/x.webp",
                     "https://pic.duga.jp/x.jpg",
                     "https://www.jav321.com/x.jpg",
                     "https://www.heyzo.com/x.jpg"):
            with self.subTest(good=good):
                self.assertTrue(mt.cover_url(good).startswith("https://"))
        for bad in ("", "https://evil.example/x.jpg",
                    "javascript:alert(1)", "https://dmm.co.jp.evil/x.jpg",
                    "https://user:pw@pics.dmm.co.jp/x.jpg",
                    "https://pics.dmm.co.jp:8443/x.jpg",
                    "https://pics.dmm.co.jp/", "ftp://pics.dmm.co.jp/x.jpg",
                    "https://pics.dmm.co.jp/x.jpg\\evil", 123, None):
            with self.subTest(bad=bad):
                self.assertEqual(mt.cover_url(bad), "")

    def test_code_key_and_exact_match(self):
        self.assertEqual(mt.code_key("dass-968"), "DASS-968")
        self.assertEqual(mt.code_key("FC2-PPV-0012345"), "FC2-12345")
        self.assertEqual(mt.code_key("fc2_ppv_3456789"), "FC2-3456789")
        self.assertEqual(mt.code_key("000123"), "123")
        self.assertTrue(mt._code_matches(
            {"id": "dass00968", "number": "DASS-968"}, "dass-968"))
        self.assertTrue(mt._code_matches({"id": "3456789"}, "FC2-PPV-3456789"))
        self.assertFalse(mt._code_matches(
            {"id": "DASS-9681", "number": "DASS-969"}, "DASS-968"))

    def test_normalize_movie_fields_and_bad_runtime_values(self):
        meta = mt._normalize_movie(detail_item(runtime=math.inf,
                                               actors=["A", {"name": "A"},
                                                       {"name": "B"}, ""],
                                               release_date="2026-02-30T00:00:00Z"))
        self.assertEqual(meta["source"], "metatube")
        self.assertEqual(meta["metatube_provider"], "JavBus")
        self.assertEqual(meta["metatube_id"], "JavBus:DASS-968")
        self.assertEqual(meta["title"], "MetaTube 测试标题")
        self.assertEqual(meta["date"], "")
        self.assertEqual(meta["duration"], 0)
        self.assertEqual(meta["score"], "")
        self.assertEqual(meta["actors"], ["A", "B"])
        self.assertEqual(meta["tags"], ["剧情"])
        self.assertTrue(meta["cover"].startswith("https://pics.dmm.co.jp/"))
        self.assertEqual(len(meta["previews"]), 1)

    def test_normalize_requires_title_provider_and_id(self):
        for bad in ({}, {"title": "x", "provider": "JavBus"},
                    {"title": "", "provider": "JavBus", "id": "1"},
                    {"title": "x", "provider": "JavBus", "id": True}):
            with self.subTest(bad=bad):
                with self.assertRaises(mt.MetatubeProtocolError):
                    mt._normalize_movie(bad)


class ClientLookupTest(unittest.TestCase):
    def test_search_only_auth_and_request_shape(self):
        req = QueueRequester(FakeResponse(payload={"data": []}))
        client = make_client(req)
        result = client.lookup("DASS-968")
        self.assertIs(result.kind, mt.MetatubeOutcomeKind.NOT_FOUND)
        self.assertEqual(len(req.calls), 1)
        method, url, kwargs = req.calls[0]
        self.assertEqual((method, url), ("GET", "http://metatube.local:8080/v1/movies/search"))
        self.assertEqual(kwargs["params"], {"q": "DASS-968"})
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer top-secret-token")
        self.assertIn("application/json", kwargs["headers"]["Accept"])
        self.assertFalse(kwargs["allow_redirects"])
        self.assertEqual(kwargs["timeout"], 30.0)

    def test_fuzzy_search_results_do_not_cause_detail_requests(self):
        fuzzy = [{"provider": "JavBus", "id": "DASS-9689", "number": "DASS-969"},
                 {"provider": "JAV321", "id": "dass00969", "number": "DASS-969"}]
        req = QueueRequester(FakeResponse(payload={"data": fuzzy}))
        result = make_client(req).lookup("DASS-968")
        self.assertFalse(result.found)
        self.assertEqual(len(req.calls), 1)

    def test_lazy_false_details_merge_into_most_complete_candidate(self):
        first = detail_item(summary="", big_cover_url="https://www.javbus.com/x.jpg")
        second = detail_item(provider="JAV321", movie_id="dass00968",
                             title="另一标题", actors=["不同演员"],
                             summary="来自 JAV321 的简介",
                             maker="", big_cover_url="https://pics.dmm.co.jp/good.jpg",
                             preview_images=["https://awsimgsrc.dmm.co.jp/a.jpg",
                                             "https://awsimgsrc.dmm.co.jp/b.jpg"])
        req = QueueRequester(
            FakeResponse(payload={"data": [search_item(), search_item("JAV321", "dass00968")]}),
            FakeResponse(payload={"data": first}),
            FakeResponse(payload={"data": second}),
        )
        result = make_client(req).lookup("dass-968")
        self.assertTrue(result.found)
        meta = result.metadata
        # JAV321 的记录更完整（封面+简介），所以它是主记录；冲突的
        # 标题和演员不会被拼接，只从其他候选补齐空字段和预览图。
        self.assertEqual(meta["title"], "另一标题")
        self.assertEqual(meta["actors"], ["不同演员"])
        self.assertEqual(meta["plot"], "来自 JAV321 的简介")
        self.assertEqual(meta["cover"], "https://pics.dmm.co.jp/good.jpg")
        self.assertEqual(meta["maker"], "Maker")
        self.assertEqual(meta["metatube_provider"], "JAV321")
        self.assertEqual(meta["metatube_id"], "JAV321:dass00968")
        self.assertEqual(meta["metatube_providers"],
                         ["JavBus:DASS-968", "JAV321:dass00968"])
        self.assertEqual(len(meta["previews"]), 3)
        self.assertEqual(req.calls[1][1], "http://metatube.local:8080/v1/movies/JavBus/DASS-968")
        self.assertEqual(req.calls[2][1], "http://metatube.local:8080/v1/movies/JAV321/dass00968")
        self.assertEqual(req.calls[1][2]["params"], {"lazy": "false"})

    def test_missing_detail_can_fall_back_to_another_candidate(self):
        req = QueueRequester(
            FakeResponse(payload={"data": [
                search_item(), search_item("JAV321", "dass00968")]}),
            FakeResponse(status=404, payload={"error": "not found"}),
            FakeResponse(payload={"data": detail_item("JAV321", "dass00968")}),
        )
        result = make_client(req).lookup("DASS-968")
        self.assertTrue(result.found)
        self.assertEqual(result.metadata["metatube_provider"], "JAV321")

    def test_failed_live_provider_is_filled_from_lazy_cache_before_overwrite(self):
        search = [search_item("AVE", "125978", "PT-186"),
                  search_item("JAV321", "pt-186", "PT-186")]
        sparse_live = detail_item(
            "JAV321", "pt-186", number="PT-186",
            title="Model Collection : 姫川ゆうな",
            actors=[], genres=[], summary="")
        rich_cache = detail_item(
            "AVE", "125978", number="PT-186",
            title="Model Collection : 姫川ゆうな",
            actors=["姫川ゆうな"], genres=["店長推薦作品", "完全無修正"],
            summary="来自缓存的完整简介")
        req = QueueRequester(
            FakeResponse(payload={"data": search}),
            FakeResponse(status=500, payload={"error": {"code": 500}}),
            FakeResponse(payload={"data": sparse_live}),
            FakeResponse(payload={"data": rich_cache}),
        )
        result = make_client(req, max_retries=0).lookup("PT-186")
        self.assertTrue(result.found)
        meta = result.metadata
        self.assertEqual(meta["actors"], ["姫川ゆうな"])
        self.assertEqual(meta["tags"], ["店長推薦作品", "完全無修正"])
        self.assertEqual(meta["plot"], "来自缓存的完整简介")
        self.assertEqual(meta["metatube_providers"],
                         ["JAV321:pt-186", "AVE:125978"])
        self.assertEqual(req.calls[3][2]["params"], {"lazy": "true"})

    def test_exact_candidates_union_genres_without_overwriting_richer_fields(self):
        duga = detail_item(
            "DUGA", "sodcreate-9375", number="START-538",
            actors=["新川空"], genres=["アダルト", "女優"],
            summary="DUGA 简介")
        javbus = detail_item(
            "JavBus", "START-538", number="START-538",
            actors=["新川空"],
            genres=["ハメ撮り", "カップル", "ドラマ", "顔射",
                    "単体作品", "フルハイビジョン(FHD)"],
            summary="")
        req = QueueRequester(
            FakeResponse(payload={"data": [
                search_item("DUGA", "sodcreate-9375", "START-538"),
                search_item("JavBus", "START-538", "START-538")]}),
            FakeResponse(payload={"data": duga}),
            FakeResponse(payload={"data": javbus}),
        )
        result = make_client(req).lookup("START-538")
        self.assertTrue(result.found)
        meta = result.metadata
        self.assertEqual(meta["metatube_provider"], "DUGA")
        self.assertEqual(meta["actors"], ["新川空"])
        self.assertEqual(meta["plot"], "DUGA 简介")
        self.assertEqual(meta["tags"], [
            "アダルト", "女優", "ハメ撮り", "カップル", "ドラマ",
            "顔射", "単体作品", "フルハイビジョン(FHD)"])

    def test_forbidden_detail_provider_is_skipped_when_another_succeeds(self):
        req = QueueRequester(
            FakeResponse(payload={"data": [
                search_item("fc2hub", "2097082-4930744", "FC2-4930744"),
                search_item("FC2", "4930744", "FC2-4930744")]}),
            FakeResponse(status=403, payload={"error": {"code": 403, "message": "Forbidden"}}),
            FakeResponse(payload={"data": detail_item("FC2", "4930744", number="FC2-4930744")}),
        )
        result = make_client(req).lookup("FC2-PPV-4930744")
        self.assertTrue(result.found)
        self.assertEqual(result.metadata["metatube_provider"], "FC2")
        self.assertEqual(len(req.calls), 3)

    def test_all_detail_providers_forbidden_reports_auth_error(self):
        req = QueueRequester(
            FakeResponse(payload={"data": [
                search_item("fc2hub", "2097082-4930744", "FC2-4930744")]}),
            FakeResponse(status=403, payload={"error": {"code": 403, "message": "Forbidden"}}),
        )
        with self.assertRaises(mt.MetatubeAuthError):
            make_client(req).lookup("FC2-PPV-4930744")

    def test_detail_404_only_is_definite_miss_but_network_error_is_unresolved(self):
        for answer, expected in (
                (FakeResponse(status=404, payload={}), mt.MetatubeOutcomeKind.NOT_FOUND),
                (FakeResponse(status=502, payload={}), mt.MetatubeNetworkError),
                (FakeResponse(payload={"data": {"oops": True}}), mt.MetatubeProtocolError)):
            with self.subTest(expected=expected):
                req = QueueRequester(
                    FakeResponse(payload={"data": [search_item()]}),
                    answer, answer, answer)
                client = make_client(req, max_retries=0)
                if isinstance(expected, type):
                    with self.assertRaises(expected):
                        client.lookup("DASS-968")
                else:
                    self.assertIs(client.lookup("DASS-968").kind, expected)

    def test_provider_and_id_are_quoted_in_detail_url(self):
        req = QueueRequester(
            FakeResponse(payload={"data": [{"provider": "A/B", "id": "x y", "number": "AB-1"}]}),
            FakeResponse(payload={"data": detail_item("A/B", "x y", number="AB-1")}),
        )
        self.assertTrue(make_client(req).lookup("AB-1").found)
        self.assertEqual(req.calls[1][1],
                         "http://metatube.local:8080/v1/movies/A%2FB/x%20y")


class ClientFailureAndRetryTest(unittest.TestCase):
    def test_auth_and_redirect_and_bad_json_are_not_retried(self):
        cases = (
            (FakeResponse(status=401, payload={}), mt.MetatubeAuthError),
            (FakeResponse(status=403, payload={}), mt.MetatubeAuthError),
            (FakeResponse(status=302, payload={}), mt.MetatubeProtocolError),
            (FakeResponse(status=200, payload={}, headers={"Content-Type": "text/html"}), mt.MetatubeProtocolError),
            (FakeResponse(status=200, payload=ValueError("bad json")), mt.MetatubeProtocolError),
            (FakeResponse(status=200, payload={"data": {}}), mt.MetatubeProtocolError),
            (FakeResponse(status=400, payload={}), mt.MetatubeProtocolError),
        )
        for response, error in cases:
            with self.subTest(error=error, status=response.status_code):
                req = QueueRequester(response)
                sleeps = []
                client = make_client(req, max_retries=2, sleeper=sleeps.append)
                with self.assertRaises(error):
                    client.lookup("DASS-968")
                self.assertEqual(len(req.calls), 1)
                self.assertEqual(sleeps, [])

    def test_access_denied_message_distinguishes_token_from_upstream_403(self):
        # Whether a token was configured changes the advice, but an upstream
        # detail-provider 403 is never presented as "token rejected".
        cases = (
            (401, True, "拒绝了访问令牌"),
            (401, False, "要求访问令牌"),
            (403, True, "MetaTube 或上游来源拒绝访问"),
            (403, False, "上游来源拒绝访问"),
        )
        for status, token, expected in cases:
            with self.subTest(status=status, token=token):
                client = mt.MetatubeClient(
                    "http://metatube.local:8080", QueueRequester(FakeResponse(status=status)),
                    token="top-secret-token" if token else "", max_retries=0)
                with self.assertRaises(mt.MetatubeAuthError) as caught:
                    client.search("FC2-PPV-4331233")
                error = caught.exception
                self.assertEqual(error.status_code, status)
                self.assertEqual(error.had_token, token)
                self.assertIn(expected, error.user_message())
                self.assertNotIn("令牌被拒绝", error.user_message())
                self.assertNotIn("top-secret-token", error.user_message())

    def test_upstream_detail_403_without_token_is_plain_chinese_explanation(self):
        requester = QueueRequester(
            FakeResponse(payload={"data": [
                search_item("fc2hub", "1799903-4331233", "FC2-4331233")]}),
            FakeResponse(status=403, payload={"error": {"code": 403, "message": "Forbidden"}}),
        )
        client = mt.MetatubeClient(
            "http://metatube.local:8080", requester, token="", max_retries=0)
        with self.assertRaises(mt.MetatubeAuthError) as caught:
            client.lookup("FC2-PPV-4331233")
        message = caught.exception.user_message()
        self.assertIn("未设置访问令牌", message)
        self.assertIn("稍后重试", message)
        self.assertNotIn("被拒绝", message)

    def test_transport_exception_is_sanitized(self):
        req = QueueRequester(RuntimeError("leaked http://host?token=top-secret-token"))
        client = make_client(req, max_retries=0)
        with self.assertRaises(mt.MetatubeNetworkError) as caught:
            client.lookup("DASS-968")
        self.assertNotIn("top-secret-token", str(caught.exception))

    def test_rate_limit_honors_retry_after_then_succeeds(self):
        req = QueueRequester(
            FakeResponse(status=429, payload={}, headers={"Retry-After": "1"}),
            FakeResponse(payload={"data": []}))
        sleeps = []
        result = make_client(req, sleeper=sleeps.append).lookup("DASS-968")
        self.assertFalse(result.found)
        self.assertEqual(sleeps, [1.0])
        self.assertEqual(len(req.calls), 2)

    def test_excessive_retry_after_is_not_slept(self):
        req = QueueRequester(FakeResponse(status=429, payload={}, headers={"Retry-After": "120"}))
        sleeps = []
        with self.assertRaises(mt.MetatubeRateLimitError) as caught:
            make_client(req, sleeper=sleeps.append).lookup("DASS-968")
        self.assertEqual(caught.exception.retry_after, 120.0)
        self.assertEqual(sleeps, [])
        self.assertEqual(len(req.calls), 1)

    def test_server_error_retries_are_bounded_and_back_off(self):
        req = QueueRequester(FakeResponse(status=503, payload={}),
                             FakeResponse(status=503, payload={}),
                             FakeResponse(status=503, payload={}))
        sleeps = []
        client = make_client(req, max_retries=2, base_backoff=1, max_backoff=8,
                             sleeper=sleeps.append)
        with self.assertRaises(mt.MetatubeNetworkError):
            client.lookup("DASS-968")
        self.assertEqual(sleeps, [1.0, 2.0])
        self.assertEqual(len(req.calls), 3)

    def test_hard_retry_cap_and_normalised_constructor(self):
        req = QueueRequester()
        client = mt.MetatubeClient("http://host:8080/v1", req, max_retries=99,
                                   base_backoff=100, max_backoff=100)
        self.assertEqual(client.base_url, "http://host:8080")
        self.assertEqual(client.max_retries, 3)
        self.assertEqual(client.max_backoff, 30.0)
        self.assertEqual(len(client.token), 0)


class RoutingAndGateTest(unittest.TestCase):
    def test_metatube_enabled_requires_valid_nonempty_url(self):
        obj = scrape.AdultScrapeMixin()
        obj._adult_metatube_url = ""
        self.assertFalse(obj._adult_metatube_enabled())
        obj._adult_metatube_url = "http://host:8080/v1"
        self.assertTrue(obj._adult_metatube_enabled())
        obj._adult_metatube_url = "http://host/not-root"
        self.assertFalse(obj._adult_metatube_enabled())

    def _route_obj(self, configured=True, category="jav"):
        obj = scrape.AdultScrapeMixin()
        obj.calls = []
        obj._adult_scrape_configured = lambda: configured
        obj._adult_category = lambda name, code: category
        obj._jdb_meta = None
        obj._jr_meta = None
        obj._tpdb_meta = None
        obj._mt_meta = None
        obj._mt_error = None
        obj._adult_scrape = lambda code: (obj.calls.append("javdb"), obj._jdb_meta)[1]
        obj._adult_javrate = lambda code: (obj.calls.append("javrate"), obj._jr_meta)[1]
        obj._adult_tpdb_jav = lambda code: (obj.calls.append("tpdb"), obj._tpdb_meta)[1]
        obj._audit = lambda *a: None
        obj._adult_metatube_url = "http://host:8080"
        obj._adult_metatube_token = ""
        obj._metatube_client = None
        obj._metatube_client_key = None

        def fake_lookup(code):
            obj.calls.append("metatube")
            if obj._mt_error is not None:
                raise obj._mt_error
            return obj._mt_meta
        obj._adult_metatube_lookup = fake_lookup
        return obj

    def test_primary_javdb_hit_never_queries_backups(self):
        obj = self._route_obj()
        obj._jdb_meta = {"title": "JavDB"}
        self.assertEqual(obj._adult_scrape_routed("n", "DASS-968"), {"title": "JavDB"})
        self.assertEqual(obj.calls, ["javdb"])

    def test_javdb_miss_then_metatube_hit_then_tpdb(self):
        obj = self._route_obj()
        obj._mt_meta = {"title": "MT", "source": "metatube"}
        result = obj._adult_scrape_routed("n", "DASS-968")
        self.assertEqual(result["_source"], "metatube")
        self.assertEqual(obj.calls, ["javdb", "metatube"])
        obj = self._route_obj()
        obj._tpdb_meta = {"title": "TPDB"}
        result = obj._adult_scrape_routed("n", "DASS-968")
        self.assertEqual(result, {"title": "TPDB", "_source": "theporndb"})
        self.assertEqual(obj.calls, ["javdb", "metatube", "tpdb"])

    def test_metatube_outage_is_skipped_when_primary_is_configured(self):
        obj = self._route_obj()
        obj._mt_error = mt.MetatubeNetworkError()
        obj._tpdb_meta = {"title": "TPDB"}
        result = obj._adult_scrape_routed("n", "DASS-968")
        self.assertEqual(result["title"], "TPDB")
        self.assertEqual(obj.calls, ["javdb", "metatube", "tpdb"])

    def test_javdb_error_falls_back_to_metatube(self):
        obj = self._route_obj()
        failed = []
        obj._adult_current_user = "tester"
        obj._adult_note_scrape_failure = lambda user: failed.append(user)

        def javdb_down(code):
            obj.calls.append("javdb")
            raise scrape.JavDBError("UpgradeRequired")

        obj._adult_scrape = javdb_down
        obj._mt_meta = {"title": "MetaTube rescue", "source": "metatube"}
        result = obj._adult_scrape_routed("n", "DASS-968")
        self.assertEqual(result["title"], "MetaTube rescue")
        self.assertEqual(result["_source"], "metatube")
        self.assertEqual(obj.calls, ["javdb", "metatube"])
        self.assertEqual(failed, ["tester"])

    def test_javdb_error_without_metatube_rescue_stays_unresolved(self):
        obj = self._route_obj()

        def javdb_down(code):
            obj.calls.append("javdb")
            raise scrape.JavDBError("UpgradeRequired")

        obj._adult_scrape = javdb_down
        with self.assertRaises(scrape.JavDBError):
            obj._adult_scrape_routed("n", "DASS-968")
        self.assertEqual(obj.calls, ["javdb", "metatube", "tpdb"])

    def test_global_cooldown_skips_javdb_but_uses_metatube(self):
        obj = self._route_obj()
        obj._state = {"adult_scrape_global_retry_at": time.time() + 600}
        obj._mt_meta = {"title": "MetaTube during pause", "source": "metatube"}
        result = obj._adult_scrape_routed("n", "DASS-968")
        self.assertEqual(result["title"], "MetaTube during pause")
        self.assertEqual(result["_source"], "metatube")
        self.assertEqual(obj.calls, ["metatube"])

    def test_global_cooldown_without_metatube_rescue_stays_rate_limited(self):
        obj = self._route_obj()
        obj._state = {"adult_scrape_global_retry_at": time.time() + 600}
        with self.assertRaises(scrape.JavDBRateLimitError):
            obj._adult_scrape_routed("n", "DASS-968")
        self.assertEqual(obj.calls, ["metatube", "tpdb"])

    def test_metatube_only_outage_is_unresolved(self):
        obj = self._route_obj(configured=False)
        obj._mt_error = mt.MetatubeNetworkError()
        with self.assertRaises(mt.MetatubeNetworkError):
            obj._adult_scrape_routed("n", "DASS-968")
        self.assertEqual(obj.calls, ["metatube"])

    def test_metatube_auth_rejection_is_treated_as_disabled(self):
        obj = self._route_obj(configured=False)
        obj._mt_error = mt.MetatubeAuthError()
        obj._audit = lambda *a: None
        obj._adult_metatube_lookup = lambda code: (_ for _ in ()).throw(mt.MetatubeAuthError())
        # Exercise the real lookup wrapper's auth mapping via a fake client.
        class AuthClient:
            def lookup(self, code):
                raise mt.MetatubeAuthError()
        obj._adult_metatube_client = lambda: AuthClient()
        obj._adult_metatube_lookup = scrape.AdultScrapeMixin._adult_metatube_lookup.__get__(obj)
        self.assertIsNone(obj._adult_scrape_routed("n", "DASS-968"))

    def test_domestic_javrate_then_metatube_only(self):
        obj = self._route_obj(category="domestic")
        obj._jr_meta = {"title": "国产原站"}
        self.assertEqual(obj._adult_scrape_routed("n", "MD-1")["title"], "国产原站")
        self.assertEqual(obj.calls, ["javrate"])
        obj = self._route_obj(category="domestic")
        obj._mt_meta = {"title": "MetaTube 国产", "source": "metatube"}
        self.assertEqual(obj._adult_scrape_routed("n", "MD-1")["title"], "MetaTube 国产")
        self.assertEqual(obj.calls, ["javrate", "metatube"])

    def test_domestic_javrate_error_falls_back_to_metatube(self):
        obj = self._route_obj(category="domestic")

        def javrate_down(code):
            obj.calls.append("javrate")
            raise RuntimeError("javrate down")

        obj._adult_javrate = javrate_down
        obj._mt_meta = {"title": "MetaTube 国产", "source": "metatube"}
        result = obj._adult_scrape_routed("n", "MD-1")
        self.assertEqual(result["title"], "MetaTube 国产")
        self.assertEqual(result["_source"], "metatube")
        self.assertEqual(obj.calls, ["javrate", "metatube"])

    def test_domestic_javrate_error_without_metatube_stays_unresolved(self):
        obj = self._route_obj(category="domestic", configured=False)

        def javrate_down(code):
            obj.calls.append("javrate")
            raise RuntimeError("javrate down")

        obj._adult_javrate = javrate_down
        obj._mt_error = mt.MetatubeNetworkError()
        with self.assertRaises(mt.MetatubeNetworkError):
            obj._adult_scrape_routed("n", "MD-1")
        self.assertEqual(obj.calls, ["javrate", "metatube"])


class GateTest(unittest.TestCase):
    def _gate_obj(self, javdb=False, url="http://host:8080"):
        obj = organize.AdultMixin()
        obj._state = {}
        obj._adult_metatube_url = url
        obj._adult_scrape_configured = lambda: javdb
        obj.events = []
        obj._adult_peek_user = lambda: (obj.events.append("peek"), "primary")[1]
        obj._adult_wait_title_slot = lambda user: obj.events.append(("wait", user))
        obj._adult_note_scrape_success = lambda user: obj.events.append(("success", user))
        obj._adult_note_scrape_failure = lambda user: obj.events.append(("failure", user))
        obj._adult_rotate_account = lambda: obj.events.append("rotate")
        obj._notify = lambda *a: obj.events.append("notify")
        return obj

    def test_metatube_only_gate_needs_no_javdb_account_and_ignores_javdb_cooldown(self):
        obj = self._gate_obj(javdb=False)
        obj._state["adult_scrape_global_retry_at"] = 10**18
        outcome, payload = obj._adult_gate_lookup(lambda: {"title": "MT"})
        self.assertEqual((outcome, payload), ("meta", {"title": "MT"}))
        self.assertEqual(obj.events, [])

    def test_metatube_only_gate_failure_is_deferred_without_account_accounting(self):
        obj = self._gate_obj(javdb=False)

        def fail():
            raise mt.MetatubeNetworkError()
        outcome, reason = obj._adult_gate_lookup(fail)
        self.assertEqual(outcome, "deferred")
        self.assertIn("MetatubeNetworkError", reason)
        self.assertEqual(obj.events, [])

    def test_javdb_gate_keeps_title_slot_and_account_accounting(self):
        obj = self._gate_obj(javdb=True)
        outcome, payload = obj._adult_gate_lookup(lambda: {"title": "J"})
        self.assertEqual((outcome, payload), ("meta", {"title": "J"}))
        self.assertEqual(obj.events,
                         ["peek", ("wait", "primary"), ("success", "primary"), "rotate"])

    def test_javdb_gate_failure_still_counts_against_the_account(self):
        obj = self._gate_obj(javdb=True)

        def fail():
            raise RuntimeError("x")
        outcome, _ = obj._adult_gate_lookup(fail)
        self.assertEqual(outcome, "deferred")
        self.assertEqual(obj.events,
                         ["peek", ("wait", "primary"), ("failure", "primary"), "rotate"])

    def test_javdb_pool_cooling_still_defers_even_with_metatube_enabled(self):
        obj = self._gate_obj(javdb=True)
        obj._adult_peek_user = lambda: None
        outcome, reason = obj._adult_gate_lookup(lambda: {"title": "MT"})
        self.assertEqual(outcome, "deferred")
        self.assertIn("冷却", reason)

    def test_javdb_global_rate_limit_still_defers_with_metatube_enabled(self):
        obj = self._gate_obj(javdb=True)
        obj._state["adult_scrape_global_retry_at"] = 10**18
        outcome, reason = obj._adult_gate_lookup(lambda: {"title": "MT"})
        self.assertEqual(outcome, "deferred")
        self.assertIn("限流", reason)


class NfoTest(unittest.TestCase):
    def test_metatube_source_declares_its_own_uniqueid(self):
        meta = {"title": "Test", "date": "2026-05-21", "source": "metatube",
                "metatube_id": "JavBus:DASS-968", "metatube_provider": "JavBus",
                "actors": [], "tags": []}
        text = adult.serialize_nfo(meta, "DASS-968")
        self.assertIn('<uniqueid type="metatube">JavBus:DASS-968</uniqueid>', text)
        self.assertNotIn('<uniqueid type="javdb">', text)

    def test_javdb_nfo_remains_javdb(self):
        text = adult.serialize_nfo({"title": "T", "source": "javdb"}, "DASS-968")
        self.assertIn('<uniqueid type="javdb">DASS-968</uniqueid>', text)


class ExplicitMetaTubeOnlyModeTest(unittest.TestCase):
    """New explicit switch: only MetaTube may be contacted."""

    def test_only_mode_routes_every_category_straight_to_metatube(self):
        for category in ("jav", "amateur", "domestic", "western"):
            obj = RoutingAndGateTest._route_obj(
                self, configured=True, category=category)
            obj._adult_metatube_only_enabled = True
            obj._mt_meta = {"title": "仅源命中", "source": "metatube"}
            result = obj._adult_scrape_routed("n", "DASS-968")
            self.assertEqual(result["_source"], "metatube")
            self.assertEqual(obj.calls, ["metatube"], category)

    def test_only_mode_propagates_outage_without_trying_other_sources(self):
        obj = RoutingAndGateTest._route_obj(self, configured=True)
        obj._adult_metatube_only_enabled = True
        obj._mt_error = mt.MetatubeNetworkError()
        with self.assertRaises(mt.MetatubeNetworkError):
            obj._adult_scrape_routed("n", "DASS-968")
        self.assertEqual(obj.calls, ["metatube"])

    def test_only_mode_auth_rejection_stays_unresolved_even_with_javdb_set(self):
        obj = RoutingAndGateTest._route_obj(self, configured=True)
        obj._adult_metatube_only_enabled = True

        class AuthClient:
            def lookup(self, code):
                obj.calls.append("metatube")
                raise mt.MetatubeAuthError()

        obj._adult_metatube_client = lambda: AuthClient()
        obj._adult_metatube_lookup = scrape.AdultScrapeMixin._adult_metatube_lookup.__get__(obj)
        with self.assertRaises(mt.MetatubeAuthError):
            obj._adult_scrape_routed("n", "DASS-968")
        self.assertEqual(obj.calls, ["metatube"])

    def test_schedule_speeds_up_with_metatube_and_only_mode(self):
        obj = scrape.AdultScrapeMixin()
        obj._adult_metatube_url = ""
        obj._adult_metatube_only_enabled = False
        self.assertEqual(obj._adult_scrape_schedule(), (900.0, 3))
        obj._adult_metatube_url = "http://host:8080"
        self.assertEqual(obj._adult_scrape_schedule(), (120.0, 10))
        obj._adult_metatube_only_enabled = True
        self.assertEqual(obj._adult_scrape_schedule(), (60.0, 20))
        obj._adult_metatube_url = ""
        self.assertEqual(obj._adult_scrape_schedule(), (900.0, 3))

    def test_gate_in_only_mode_ignores_javdb_pool_and_cooldown(self):
        obj = GateTest()._gate_obj(javdb=True)
        obj._adult_metatube_only_enabled = True
        obj._adult_metatube_only_mode = lambda: True
        obj._state["adult_scrape_global_retry_at"] = 10**18
        obj._adult_peek_user = lambda: (obj.events.append("peek"), None)[1]
        outcome, payload = obj._adult_gate_lookup(lambda: {"title": "MT"})
        self.assertEqual((outcome, payload), ("meta", {"title": "MT"}))
        self.assertEqual(obj.events, [])

    def _only_scrape_obj(self):
        obj = scrape.AdultScrapeMixin()
        obj._adult_metatube_url = "http://host:8080"
        obj._adult_metatube_only_enabled = True
        obj._state = {"adult_done": {}}
        obj._side_effects_allowed = lambda: True
        obj._audit = lambda *a: None
        obj._adult_category = lambda name, code: "jav"
        return obj

    def test_only_mode_skips_codeless_titles_before_any_route(self):
        obj = self._only_scrape_obj()
        obj._state["adult_done"]["FC2-PPV something"] = {"meta": {"title": "x"}}
        self.assertEqual(obj._adult_apply_scrape("FC2-PPV something"), "skip")

    def test_only_mode_definite_miss_uses_fallback_not_ave(self):
        obj = self._only_scrape_obj()
        obj._state["adult_done"]["ABC-123"] = {"code": "ABC-123"}
        obj._adult_library_root = "/virtual/lib"
        calls = []
        obj._adult_current_lib_dir = lambda *a, **k: "/virtual/lib"
        obj._adult_apply_ave = lambda *a, **k: calls.append("ave") or "fallback"
        obj._adult_apply_fallback = lambda *a, **k: calls.append("fallback") or "fallback"
        obj._adult_rename_to_identity = lambda *a, **k: "/virtual/lib"
        obj._adult_reconcile_delivered = lambda *a, **k: calls.append("reconcile")
        result = obj._adult_apply_scrape("ABC-123", prefetched=("miss", None))
        self.assertEqual(result, "fallback")
        self.assertEqual(calls, ["fallback", "reconcile"])

    def test_only_mode_meta_skips_javtxt_and_forces_metatube_cover_pipeline(self):
        obj = self._only_scrape_obj()
        obj._state["adult_done"]["ABC-123"] = {"code": "ABC-123"}
        calls = []
        meta = {
            "title": "MetaTube 标题", "actors": ["甲"], "source": "metatube",
            "cover": "https://img.example/cover.jpg", "previews": [],
            "metatube_provider": "JavBus", "metatube_id": "JavBus:ABC-123",
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.realpath(tmp)
            lib_dir = os.path.join(root, "ABC-123")
            os.makedirs(lib_dir)
            stem = os.path.join(lib_dir, "stem")
            obj._adult_library_root = root
            obj._adult_current_lib_dir = lambda *a, **k: lib_dir
            obj._adult_effective_stems = lambda *a, **k: [stem]
            obj._adult_javtxt = lambda code: self.fail("javtxt must not be queried")
            obj._adult_cover_stems = lambda lib_dir, stems: stems

            def place_cover(stems, cover_url, **kwargs):
                calls.append(("cover", cover_url, kwargs))
                return "original"

            obj._adult_place_cover_images = place_cover
            obj._adult_actor_thumbs = lambda m, d: calls.append(("thumbs",)) or {}
            obj._adult_write_metadata = lambda *a, **k: calls.append(("write",))
            obj._adult_rename_to_identity = lambda *a, **k: lib_dir
            obj._adult_reconcile_delivered = lambda *a, **k: None
            result = obj._adult_apply_scrape(
                "ABC-123", prefetched=("meta", meta))
        self.assertEqual(result, "ok")
        self.assertEqual(calls[0][0], "cover")
        self.assertEqual(calls[0][1], "https://img.example/cover.jpg")
        self.assertTrue(calls[0][2]["metatube_only"])
        self.assertEqual([c[0] for c in calls], ["cover", "thumbs", "write"])
        entry = obj._state["adult_done"]["ABC-123"]
        self.assertEqual(entry["meta"]["source"], "metatube")
        self.assertNotIn("plot_retry", entry)

    def test_only_mode_guards_actor_helpers_plot_retry_and_ave(self):
        obj = self._only_scrape_obj()
        obj._adult_direct_client = lambda: self.fail("direct JavDB client must not be used")
        obj._adult_pool = lambda: self.fail("JavDB pool must not be used")
        self.assertIsNone(obj._adult_search_actors("甲"))
        self.assertEqual(obj._adult_actor_titles("甲"), [])
        self.assertEqual(obj._adult_javtxt("ABC-123"), ("skip", None))
        obj._state["adult_done"]["ABC-123"] = {
            "code": "ABC-123", "meta": {"title": "T"},
            "plot_retry": {"count": 0},
        }
        obj._adult_javtxt = lambda code: self.fail("plot retry must not query javtxt")
        self.assertEqual(obj._adult_retry_plot("ABC-123"), "skip")
        self.assertNotIn("plot_retry", obj._state["adult_done"]["ABC-123"])
        obj._adult_ave_meta = lambda code: self.fail("AVEntertainments must not be queried")
        self.assertIsNone(obj._adult_apply_ave("ABC-123"))


class MetaTubeOnlyCoverAndFormTest(unittest.TestCase):
    def test_only_cover_pipeline_skips_dmm_mgstage_and_ave(self):
        cover_mod = importlib.import_module(
            "raccoonadult_metatube_under_test.adult_cover_mixin")
        obj = cover_mod.AdultCoverMixin()

        def forbidden(*args, **kwargs):
            raise AssertionError("other cover source must not be touched")

        obj._adult_dmm_image = forbidden
        obj._adult_mgs_image = forbidden
        obj._adult_ave_jacket = forbidden
        fetched = []

        def fake_fetch(url):
            fetched.append(url)
            raise cover_mod.CoverFetchError("reached MetaTube cover URL")

        obj._adult_fetch_cover = fake_fetch
        with self.assertRaises(cover_mod.CoverFetchError):
            obj._adult_place_cover_images(
                ["/virtual/stem"], "https://img.example/cover.jpg",
                code="ABC-123", previews=[], name="ABC-123",
                metatube_only=True)
        self.assertEqual(fetched, ["https://img.example/cover.jpg"])

    def test_settings_form_puts_both_tokens_and_both_metatube_fields_in_rows(self):
        ui_mod = importlib.import_module(
            "raccoonadult_metatube_under_test.ui_mixin")
        obj = ui_mod.UIMixin()
        obj._directory_options = lambda: []
        obj._adult_account_rows = lambda config: [("", "")]
        obj.get_config = lambda: {}
        forms, defaults = obj.get_form()
        form = forms[0]
        rows = []
        for child in form["content"]:
            if child.get("component") != "VRow":
                continue
            models = []
            for col_def in child.get("content", []):
                for control in col_def.get("content", []) or []:
                    props = control.get("props") or {}
                    if props.get("model"):
                        models.append(props["model"])
            rows.append(models)
        token_row = next(r for r in rows if "adult_tpdb_token" in r)
        self.assertIn("adult_javdb_token", token_row)
        mt_row = next(r for r in rows if "adult_metatube_url" in r)
        self.assertIn("adult_metatube_token", mt_row)
        self.assertIn("adult_metatube_only", [m for r in rows for m in r])
        self.assertIs(defaults["adult_metatube_only"], False)



class MetaTubeEnhancementClientTest(unittest.TestCase):
    def test_translate_queries_meta_route_and_unwraps_data(self):
        req = QueueRequester(FakeResponse(payload={
            "data": {"from": "auto", "to": "zh-CN", "translated_text": " 你好世界 "}}))
        client = make_client(req)
        result = client.translate("Hello", engine="google", source="auto",
                                  target="zh-CN", options={"google-api-key": "key-1"})
        self.assertEqual(result, "你好世界")
        method, url, kwargs = req.calls[0]
        self.assertEqual((method, url), ("GET", "http://metatube.local:8080/v1/translate"))
        self.assertEqual(kwargs["params"], {
            "google-api-key": "key-1", "q": "Hello", "from": "auto",
            "to": "zh-CN", "engine": "Google"})
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer top-secret-token")
        self.assertEqual(kwargs["headers"]["Accept"], "application/json")
        self.assertFalse(kwargs["allow_redirects"])

    def test_translate_accepts_each_engine_alias_and_rejects_bad_input(self):
        for engine, api_name in (("googlefree", "GoogleFree"), ("google", "Google"),
                                 ("baidu", "Baidu"), ("deepl", "DeepL"),
                                 ("openai", "OpenAI")):
            with self.subTest(engine=engine):
                req = QueueRequester(FakeResponse(payload={"data": {"translated_text": "译文"}}))
                self.assertEqual(make_client(req).translate("Hello", engine=engine), "译文")
                self.assertEqual(req.calls[0][2]["params"]["engine"], api_name)
        for text, engine in (("", "googlefree"), ("x", "unknown"), ("x" * 8001, "googlefree")):
            with self.subTest(text_len=len(text), engine=engine):
                req = QueueRequester()
                with self.assertRaises(mt.MetatubeProtocolError):
                    make_client(req).translate(text, engine=engine)
                self.assertEqual(req.calls, [])

    def test_translate_rejects_non_string_result(self):
        req = QueueRequester(FakeResponse(payload={"data": {"translated_text": 123}}))
        with self.assertRaises(mt.MetatubeProtocolError):
            make_client(req).translate("Hello")

    def test_primary_image_builds_badge_request_and_returns_bytes(self):
        raw = b"\xff\xd8\xff\xe0fake-jpeg"
        req = QueueRequester(FakeResponse(raw=raw, headers={"Content-Type": "image/jpeg"}))
        client = make_client(req)
        result = client.fetch_primary_image("FC2 DB", "123 45", badge="zimu.png", quality=101)
        self.assertEqual(result, raw)
        method, url, kwargs = req.calls[0]
        self.assertEqual(method, "GET")
        self.assertEqual(url, "http://metatube.local:8080/v1/images/primary/FC2%20DB/123%2045")
        self.assertEqual(kwargs["params"], {
            "ratio": "-1", "pos": "-1", "auto": "false", "quality": "100", "badge": "zimu.png"})
        self.assertEqual(kwargs["headers"]["Accept"], "image/*")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer top-secret-token")

    def test_primary_image_without_badge_and_rejects_bad_response(self):
        raw = b"\x89PNG\r\n\x1a\nfake"
        req = QueueRequester(FakeResponse(raw=raw, headers={"Content-Type": "image/png"}))
        result = make_client(req).fetch_primary_image("JavBus", "abc")
        self.assertEqual(result, raw)
        self.assertNotIn("badge", req.calls[0][2]["params"])

        # Official image options are not artificially limited to +/-1000 or
        # a 1024-character badge URL; zero still falls back to the default.
        long_badge = "https://badge.example/" + "a" * 1500
        req = QueueRequester(FakeResponse(raw=raw, headers={"Content-Type": "image/png"}))
        result = make_client(req).fetch_primary_image(
            "JavBus", "abc", badge=long_badge, ratio=2000, quality=80)
        self.assertEqual(result, raw)
        self.assertEqual(req.calls[0][2]["params"]["badge"], long_badge)
        self.assertEqual(req.calls[0][2]["params"]["ratio"], "2000")
        self.assertEqual(req.calls[0][2]["params"]["quality"], "80")
        req = QueueRequester(FakeResponse(raw=raw, headers={"Content-Type": "image/png"}))
        make_client(req).fetch_primary_image("JavBus", "abc", ratio=0, quality=80)
        self.assertEqual(req.calls[0][2]["params"]["ratio"], "-1")

        for responder in (
            FakeResponse(raw=raw, headers={"Content-Type": "text/html"}),
            FakeResponse(raw=b"", headers={"Content-Type": "image/jpeg"}),
            FakeResponse(status=500, raw=b"", headers={"Content-Type": "image/jpeg"}),
        ):
            with self.subTest(status=responder.status_code, ctype=responder.headers["Content-Type"]):
                req = QueueRequester(responder)
                with self.assertRaises((mt.MetatubeProtocolError, mt.MetatubeNetworkError)):
                    make_client(req, max_retries=0).fetch_primary_image("JavBus", "abc")

    def test_primary_image_rejects_bad_identity_and_badge(self):
        for provider, movie_id, badge in (("", "1", ""), ("prov", "", ""), ("prov", "1", 123)):
            with self.subTest(provider=provider, movie_id=movie_id, badge=badge):
                req = QueueRequester()
                with self.assertRaises(mt.MetatubeProtocolError):
                    make_client(req).fetch_primary_image(provider, movie_id, badge=badge)
                self.assertEqual(req.calls, [])


class NfoFeatureOutputTest(unittest.TestCase):
    def test_metatube_rating_and_tagline_are_written(self):
        meta = {"title": "T", "source": "metatube", "metatube_rating": 8.4,
                "tagline": "配信開始日 2026-05-21"}
        text = adult.serialize_nfo(meta, "DASS-968")
        self.assertIn("<tagline>配信開始日 2026-05-21</tagline>", text)
        self.assertIn("<rating>8.4</rating>", text)
        self.assertIn('<ratings><rating name="metatube" max="10" default="true">8.4</rating></ratings>', text)
        self.assertNotIn('name="javdb"', text)

    def test_invalid_metatube_rating_falls_back_to_old_score(self):
        for bad in (11, -1, float("nan"), float("inf"), "bad", True):
            with self.subTest(bad=bad):
                text = adult.serialize_nfo(
                    {"title": "T", "score": 4.2, "metatube_rating": bad}, "DASS-968")
                self.assertIn("<rating>4.2</rating>", text)
                self.assertIn('name="javdb" max="5"', text)
                self.assertNotIn('name="metatube"', text)

    def test_without_enable_ratings_old_nfo_is_unchanged(self):
        text = adult.serialize_nfo({"title": "T", "score": 4.2}, "DASS-968")
        self.assertIn("<rating>4.2</rating>", text)
        self.assertIn('name="javdb" max="5"', text)
        self.assertNotIn("<tagline>", text)


class CachedSynopsisLookupTest(unittest.TestCase):
    def test_exact_candidates_use_lazy_cache_and_merge_richer_summary(self):
        first = detail_item(summary="")
        second = detail_item("JAV321", "dass00968",
                             summary="<p>来自缓存的完整剧情 &amp; 结局</p>"
                                     "<script>track()</script>")
        req = QueueRequester(
            FakeResponse(payload={"data": [
                search_item("Other", "diff-1", "DASS-9689"),
                search_item(),
                search_item("JAV321", "dass00968"),
                search_item("JAV321", "dass00968"),
            ]}),
            FakeResponse(payload={"data": first}),
            FakeResponse(payload={"data": second}),
        )
        result = make_client(req).lookup_cached("dass-968")
        self.assertTrue(result.found)
        self.assertEqual(len(req.calls), 3)
        self.assertEqual(req.calls[0][2]["params"], {"q": "dass-968"})
        self.assertEqual(req.calls[1][1],
                         "http://metatube.local:8080/v1/movies/JavBus/DASS-968")
        self.assertEqual(req.calls[2][1],
                         "http://metatube.local:8080/v1/movies/JAV321/dass00968")
        for call in req.calls[1:]:
            self.assertEqual(call[2]["params"], {"lazy": "true"})
        # The client preserves the provider's raw summary; the engine's
        # synopsis preparation stage is responsible for sanitising it.
        self.assertIn("来自缓存的完整剧情 &amp; 结局", result.metadata["plot"])
        self.assertEqual(result.metadata["metatube_provider"], "JAV321")

    def test_one_rejected_source_does_not_discard_another_cached_summary(self):
        req = QueueRequester(
            FakeResponse(payload={"data": [search_item(), search_item("JAV321", "dass00968")]}),
            FakeResponse(status=401, payload={"error": "unauthorized"}),
            FakeResponse(payload={"data": detail_item("JAV321", "dass00968",
                                                       summary="备用来源简介")}),
        )
        result = make_client(req).lookup_cached("DASS-968")
        self.assertTrue(result.found)
        self.assertEqual(result.metadata["plot"], "备用来源简介")
        self.assertEqual(len(req.calls), 3)

    def test_no_exact_candidate_never_requests_cached_details(self):
        req = QueueRequester(FakeResponse(payload={"data": [
            search_item("JavBus", "fuzzy", "DASS-9689")]}))
        result = make_client(req).lookup_cached("DASS-968")
        self.assertIs(result.kind, mt.MetatubeOutcomeKind.NOT_FOUND)
        self.assertEqual(len(req.calls), 1)

    def test_empty_query_is_protocol_error_before_network(self):
        req = QueueRequester()
        with self.assertRaises(mt.MetatubeProtocolError):
            make_client(req).lookup_cached("  ")
        self.assertEqual(req.calls, [])


if __name__ == "__main__":
    unittest.main()
