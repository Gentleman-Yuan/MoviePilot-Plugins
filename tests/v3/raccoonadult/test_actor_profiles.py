# -*- coding: utf-8 -*-
"""Offline tests for actress biographies, portraits and Emby Person sync."""
import base64
import importlib
import importlib.util
import json
import logging
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
PLUGIN_DIR = ROOT / "plugins.v3" / "raccoonadult"


def _load_modules():
    if "actor_profiles_under_test" in sys.modules:
        return (sys.modules["actor_profiles_under_test"],
                sys.modules["actor_profiles_under_test.actor_profiles"])
    app = sys.modules.get("app")
    if app is None:
        app = types.ModuleType("app")
        app.__path__ = []
        sys.modules["app"] = app
    sdk = sys.modules.get("app.sdk")
    if sdk is None:
        sdk = types.ModuleType("app.sdk")
        sdk.__path__ = []
        sys.modules["app.sdk"] = sdk
    if "app.sdk.logging" not in sys.modules:
        logging_mod = types.ModuleType("app.sdk.logging")
        logging_mod.logger = logging.getLogger("raccoonadult_actor_test")
        logging_mod.logger.handlers = [logging.NullHandler()]
        logging_mod.logger.propagate = False
        sys.modules["app.sdk.logging"] = logging_mod
    package = types.ModuleType("actor_profiles_under_test")
    package.__path__ = [str(PLUGIN_DIR)]
    sys.modules["actor_profiles_under_test"] = package
    spec = importlib.util.spec_from_file_location(
        "actor_profiles_under_test.common", PLUGIN_DIR / "common.py")
    common = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = common
    spec.loader.exec_module(common)
    module = importlib.import_module(
        "actor_profiles_under_test.actor_profiles")
    return package, module


package, profiles = _load_modules()


class WikiProfileTests(unittest.TestCase):
    def test_only_exact_name_av_actress_is_accepted(self):
        self.assertTrue(profiles._possible_actress(
            "彩月七緒は日本のAV女優、東京都出身。", "彩月七緒", "彩月七緒"))
        self.assertFalse(profiles._possible_actress(
            "同名の政治家である。", "彩月七緒", "彩月七緒"))
        self.assertFalse(profiles._possible_actress(
            "日本のAV女優。", "別の人物", "彩月七緒"))

    def test_fetch_prefers_chinese_then_falls_back_to_japanese(self):
        zh = {"title": "三上悠亚", "overview": "AV女优" * 8, "image_url": None}
        with mock.patch.object(profiles, "_wiki_profile",
                               side_effect=[None, {"title": "三上悠亜"}]) as call:
            result = profiles.fetch_actor_profile("三上悠亜")
        self.assertEqual(result["title"], "三上悠亜")
        self.assertEqual([c.args[1] for c in call.call_args_list], ["zh", "ja"])

    def test_both_network_errors_are_reported_not_cached_as_miss(self):
        error = profiles.ActorProfileError("timeout")
        with mock.patch.object(profiles, "_wiki_profile", side_effect=error):
            with self.assertRaises(profiles.ActorProfileError):
                profiles.fetch_actor_profile("彩月七緒")

    def test_http_errors_do_not_expose_query_key(self):
        import urllib.error
        with mock.patch.object(profiles.urllib.request, "urlopen",
                               side_effect=urllib.error.HTTPError(
                                   "http://x?api_key=secret", 403, "x", {}, None)):
            with self.assertRaises(profiles.ActorProfileError) as caught:
                profiles._read_json("http://x?api_key=secret")
        self.assertEqual(str(caught.exception), "HTTP 403")
        self.assertNotIn("secret", str(caught.exception))

    def test_429_retries_then_stops_without_hitting_other_language(self):
        calls = []
        sleeps = []

        def throttled(actor, language):
            calls.append(language)
            raise profiles.ActorProfileError("HTTP 429")

        with mock.patch.object(profiles, "_wiki_profile", side_effect=throttled), \
                mock.patch.object(profiles.time, "sleep", side_effect=sleeps.append):
            with self.assertRaises(profiles.ActorProfileError):
                profiles.fetch_actor_profile("河北彩花")
        self.assertEqual(calls, ["zh", "zh", "zh"])
        self.assertEqual(sleeps, [2, 5])


class CacheTests(unittest.TestCase):
    def test_cache_persists_and_obeys_ttl(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "profiles.json"
            calls = []
            data = {"name": "彩月七緒", "overview": "AV女优" * 8}

            def fetch(name):
                calls.append(name)
                return data

            now = [1000.0]
            first = profiles.ActorProfileCache(path, fetch, lambda: now[0])
            self.assertEqual(first.get("彩月七緒"), data)
            self.assertEqual(first.get("彩月七緒"), data)
            now[0] += profiles.PROFILE_TTL - 1
            self.assertEqual(first.get("彩月七緒"), data)
            self.assertEqual(len(calls), 1)
            self.assertTrue(path.exists())
            now[0] += 2
            self.assertEqual(first.get("彩月七緒"), data)
            self.assertEqual(len(calls), 2)
            reloaded = profiles.ActorProfileCache(path, fetch, lambda: now[0])
            self.assertEqual(reloaded.get("彩月七緒"), data)
            self.assertEqual(len(calls), 2)

    def test_temporary_failure_keeps_existing_profile(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "profiles.json"
            data = {"overview": "AV女优" * 8}
            now = [1000.0]
            good = profiles.ActorProfileCache(path, lambda name: data, lambda: now[0])
            good.get("彩月七緒")

            def broken(name):
                raise profiles.ActorProfileError("offline")

            now[0] += profiles.PROFILE_TTL + 1
            later = profiles.ActorProfileCache(path, broken, lambda: now[0])
            self.assertEqual(later.get("彩月七緒"), data)

    def test_confirmed_miss_uses_short_ttl(self):
        calls = []
        now = [1000.0]
        with mock.patch.object(profiles, "logger"):
            cache = profiles.ActorProfileCache(
                "/tmp/does-not-need-saving-" + str(id(self)),
                lambda name: calls.append(name), lambda: now[0])
            with mock.patch.object(cache, "_save"):
                cache.get("无此人")
                cache.get("无此人")
                self.assertEqual(len(calls), 1)
                now[0] += profiles.MISS_TTL + 1
                cache.get("无此人")
                self.assertEqual(len(calls), 2)

    def test_rate_limit_opens_circuit_breaker_for_all_actors(self):
        calls = []
        now = [1000.0]

        def throttled(name):
            calls.append(name)
            raise profiles.ActorProfileError("HTTP 429")

        with mock.patch.object(profiles, "logger"):
            cache = profiles.ActorProfileCache(
                "/tmp/does-not-need-saving-breaker-" + str(id(self)),
                throttled, lambda: now[0])
            with mock.patch.object(cache, "_save"):
                self.assertIsNone(cache.get("第一位"))
                self.assertIsNone(cache.get("第二位"))
                self.assertIsNone(cache.get("第三位"))
                self.assertEqual(len(calls), 1)
                now[0] += profiles.TRANSIENT_COOLDOWN + 1
                self.assertIsNone(cache.get("第四位"))
                self.assertEqual(len(calls), 2)


class SyncTests(unittest.TestCase):
    def _run_sync(self, dto, profiles_map, fail_image=False):
        calls = []
        users = [{"Id": "u1", "Name": "Timothy"}]
        persons = {"Items": [
            {"Id": "999", "Name": "千本木彩花"},
            {"Id": "56759", "Name": "河北彩花"},
            {"Id": "9999", "Name": "河北彩花子"},
        ]}

        def request(url, method="GET", json_payload=None, raw_body=None,
                    content_type=None):
            calls.append({"url": url, "method": method, "json": json_payload,
                          "raw": raw_body, "content_type": content_type})
            if "/emby/Users?" in url:
                return users
            if "/emby/Persons?" in url:
                return persons
            if "/Users/u1/Items/56759?" in url:
                return dict(dto)
            return None

        def image_loader(url):
            if fail_image:
                raise profiles.ActorProfileError("bad image")
            return b"\xff\xd8\xff\xe0-test-photo"

        with mock.patch.object(profiles, "_request", side_effect=request):
            result = profiles.sync_actor_profiles(
                "http://emby.local:8096/", "test-key", "Timothy",
                profiles_map, image_loader=image_loader)
        return result, calls

    def test_blank_person_gets_overview_lock_and_portrait(self):
        dto = {"Id": "56759", "Name": "河北彩花", "Overview": "",
               "ImageTags": {}, "LockedFields": [], "ProviderIds": {"A": "1"}}
        person = {"title": "河北彩花", "overview": "日本AV女优，河北彩花。",
                  "image_url": "https://upload.example/a.jpg",
                  "page_url": "https://zh.wikipedia.org/wiki/x"}
        result, calls = self._run_sync(dto, {"河北彩花": person})
        self.assertEqual(result, {"updated": 1, "skipped": 0, "failed": 0})
        writes = [c for c in calls if c["method"] == "POST"]
        self.assertEqual(len(writes), 2)
        overview_post = next(c for c in writes if "Items/56759?" in c["url"])
        payload = overview_post["json"]
        self.assertIn("日本AV女优", payload["Overview"])
        self.assertIn("资料来源：维基百科", payload["Overview"])
        self.assertIn("Overview", payload["LockedFields"])
        self.assertEqual(payload["ProviderIds"], {"A": "1"})
        image_post = next(c for c in writes if "/Images/Primary?" in c["url"])
        self.assertEqual(
            base64.b64decode(image_post["raw"]), b"\xff\xd8\xff\xe0-test-photo")
        self.assertEqual(image_post["content_type"], "image/png")

    def test_existing_overview_and_primary_are_not_overwritten(self):
        dto = {"Id": "56759", "Name": "河北彩花", "Overview": "用户写的简介",
               "ImageTags": {"Primary": "already"}, "LockedFields": []}
        person = {"title": "河北彩花", "overview": "新的简介",
                  "image_url": "https://upload.example/a.jpg", "page_url": ""}
        result, calls = self._run_sync(dto, {"河北彩花": person})
        self.assertEqual(result, {"updated": 0, "skipped": 1, "failed": 0})
        self.assertFalse([c for c in calls if c["method"] == "POST"])

    def test_broken_portrait_does_not_undo_saved_overview(self):
        dto = {"Id": "56759", "Name": "河北彩花", "Overview": "",
               "ImageTags": {}, "LockedFields": []}
        person = {"title": "河北彩花", "overview": "日本AV女优简介。",
                  "image_url": "https://upload.example/a.jpg", "page_url": ""}
        result, calls = self._run_sync(dto, {"河北彩花": person}, fail_image=True)
        self.assertEqual(result["updated"], 1)
        writes = [c for c in calls if c["method"] == "POST"]
        self.assertEqual(len(writes), 1)
        self.assertIn("Overview", writes[0]["json"])

    def test_no_matching_person_is_not_written(self):
        dto = {"Id": "56759", "Name": "河北彩花", "Overview": "",
               "ImageTags": {}, "LockedFields": []}
        person = {"title": "别的名字", "overview": "日本AV女优简介。",
                  "image_url": "", "page_url": ""}
        result, calls = self._run_sync(dto, {"别的人": person})
        self.assertEqual(result["skipped"], 1)
        self.assertFalse([c for c in calls if c["method"] == "POST"])

    def test_canonical_wikipedia_title_can_match_emby_name(self):
        calls = []
        users = [{"Id": "u1", "Name": "Timothy"}]
        persons = {"Items": [{"Id": "42", "Name": "三上悠亜"}]}
        dto = {"Id": "42", "Name": "三上悠亜", "Overview": "原简介",
               "ImageTags": {}, "LockedFields": []}

        def request(url, method="GET", json_payload=None, raw_body=None,
                    content_type=None):
            calls.append((url, method))
            if "/emby/Users?" in url:
                return users
            if "/emby/Persons?" in url:
                return persons
            return dto

        person = {"title": "三上悠亚", "overview": "日本AV女优简介。",
                  "image_url": "", "page_url": ""}
        with mock.patch.object(profiles, "_request", side_effect=request):
            result = profiles.sync_actor_profiles(
                "http://emby.local", "k", "Timothy", {"三上悠亜": person})
        self.assertEqual(result["skipped"], 1)
        self.assertFalse([m for _, m in calls if m == "POST"])

    def test_service_info_connection_uses_nested_media_server_config(self):
        conf = types.SimpleNamespace(
            name="Emby", enabled=True, type="emby",
            config={"host": "http://emby.local:8096", "apikey": "secret",
                    "username": "Timothy"})
        service = types.SimpleNamespace(
            name="Emby", config=conf, instance=None)
        self.assertEqual(profiles.emby_service_connection(service), {
            "name": "Emby", "host": "http://emby.local:8096",
            "apikey": "secret", "username": "Timothy"})

    def test_disabled_service_is_not_synced(self):
        conf = types.SimpleNamespace(
            name="Emby", enabled=False,
            config={"host": "http://emby.local", "apikey": "secret"})
        service = types.SimpleNamespace(name="Emby", config=conf)
        self.assertIsNone(profiles.emby_service_connection(service))

    def test_connection_falls_back_to_runtime_instance(self):
        service = types.SimpleNamespace(
            name="Emby", config=types.SimpleNamespace(enabled=True, config={}),
            instance=types.SimpleNamespace(
                _host="http://emby.local", _apikey="runtime-key"))
        self.assertEqual(profiles.emby_service_connection(service), {
            "name": "Emby", "host": "http://emby.local",
            "apikey": "runtime-key", "username": ""})


if __name__ == "__main__":
    unittest.main()
