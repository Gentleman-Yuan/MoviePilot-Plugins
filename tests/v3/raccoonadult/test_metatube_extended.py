# -*- coding: utf-8 -*-
"""Offline coverage for the 0.3 MetaTube feature parity and source routing."""
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
PLUGIN_DIR = ROOT / "plugins.v3" / "raccoonadult"
if "raccoonadult" not in sys.modules:
    pkg = types.ModuleType("raccoonadult")
    pkg.__path__ = [str(PLUGIN_DIR)]
    sys.modules["raccoonadult"] = pkg

from raccoonadult import adult, metatube_features as feat
from raccoonadult.engine import ScrapeEngine, normalize_config
from raccoonadult.javdb import (JavDBOutcome, JavDBOutcomeKind, JavDBNetworkError)
from raccoonadult.metatube import (MetatubeOutcome, MetatubeOutcomeKind,
                                  MetatubeNetworkError)
from raccoonadult.theporndb import TpdbOutcome, TpdbOutcomeKind


class ExtendedFeatureRulesTest(unittest.TestCase):
    def test_normalizes_official_options_and_validation(self):
        cfg = normalize_config({
            "metatube_url": "http://mt.local:8080",
            "enable_collections": "false", "enable_directors": False,
            "enable_ratings": "0", "enable_trailers": True,
            "enable_badges": True, "badge_url": " uc.png ",
            "primary_image_ratio": "0.7", "default_image_quality": "81",
            "enable_movie_provider_filter": True,
            "movie_provider_filter": "JavBus, javbus, ,FC2",
            "enable_template": True, "name_template": "{number} {title}",
            "tagline_template": "{date}",
            "translation_mode": "summary", "translation_engine": "Deepl",
            "translation_deepl_api_key": "key", "translation_deepl_api_url": "https://d.local",
            "enable_title_substitution": True, "title_substitution_table": "旧=新",
            "enable_actor_substitution": True, "actor_substitution_table": "甲=",
            "enable_genre_substitution": True, "genre_substitution_table": "剧情=悬疑",
        }, [])
        self.assertFalse(cfg["enable_collections"])
        self.assertFalse(cfg["enable_directors"])
        self.assertFalse(cfg["enable_ratings"])
        self.assertTrue(cfg["enable_trailers"])
        self.assertEqual(cfg["badge_url"], "uc.png")
        self.assertAlmostEqual(cfg["primary_image_ratio"], 0.7)
        self.assertEqual(cfg["default_image_quality"], 81)
        self.assertEqual(cfg["movie_provider_filter"], "JavBus,FC2")
        self.assertEqual(feat.provider_filter(cfg), ["JavBus", "FC2"])
        self.assertEqual(cfg["translation_engine"], "deepl")
        self.assertEqual(feat.translation_engine_options(cfg), {
            "deepl-api-key": "key", "deepl-api-url": "https://d.local"})

    def test_invalid_values_are_clamped_or_fall_back(self):
        cfg = feat.normalize_features({
            "primary_image_ratio": "nan", "default_image_quality": 101,
            "translation_engine": "nonsense", "badge_url": " x " * 1000,
        })
        self.assertEqual(cfg["primary_image_ratio"], -1.0)
        self.assertEqual(cfg["default_image_quality"], 100)
        self.assertEqual(cfg["translation_engine"], "baidu")
        self.assertEqual(len(cfg["badge_url"]), 2048)
        self.assertEqual(feat.normalize_features({"primary_image_ratio": 2000})["primary_image_ratio"], 2000.0)
        self.assertEqual(feat.normalize_features({"primary_image_ratio": -0.25})["primary_image_ratio"], -0.25)
        self.assertEqual(feat.normalize_features({"primary_image_ratio": 0})["primary_image_ratio"], -1.0)

    def test_substitution_rules_and_setup_problems(self):
        self.assertEqual(feat.parse_substitutions("甲=乙=丙\n空=\n无效\n  多词 = 替换 "), [
            ("甲", "乙=丙"), ("空", ""), ("多词", "替换")])
        self.assertEqual(feat.apply_substitutions("甲空无效", "甲=A\n空=\n无效="), "A")
        self.assertEqual(feat.apply_substitutions("keep", "bad line"), "keep")
        self.assertEqual(feat.title_similarity(
            {"metatube_number": "ABC-123", "title": "Sample [Title]"},
            {"metatube_number": "abc-123", "title": "Sample （Title）"}), 1.0)
        self.assertEqual(feat.title_similarity({}, {"title": "x"}), 0.0)
        problems = feat.feature_setup_problems({
            "translation_mode": "title", "translation_engine": "openai",
            "enable_movie_provider_filter": True, "movie_provider_filter": " , ",
            "enable_title_substitution": True, "title_substitution_table": "no equals",
        })
        self.assertTrue(any("OpenAI" in p for p in problems))
        self.assertTrue(any("提供方" in p for p in problems))
        self.assertTrue(any("标题替换" in p for p in problems))

    def test_nfo_director_trailer_and_metatube_rating(self):
        doc = adult._serialize_nfo_doc({
            "title": "片名", "source": "metatube", "metatube_id": "JavBus:abc",
            "metatube_rating": 8.4, "director": ["导演甲", "导演甲", "导演乙", " "],
            "trailer": "https://video.example.invalid/t.mp4", "actors": ["演员甲"],
            "tags": ["剧情"],
        }, "ABC-123", {}, "movie")
        root = ET.fromstring(doc)
        self.assertEqual([n.text for n in root.findall("director")], ["导演甲", "导演乙"])
        self.assertEqual(root.findtext("trailer"), "https://video.example.invalid/t.mp4")
        self.assertEqual(root.findtext("rating"), "8.4")
        rating = root.find("ratings/rating")
        self.assertEqual((rating.attrib["name"], rating.attrib["max"], rating.text),
                         ("metatube", "10", "8.4"))


class ExtendedPrepareMetaTest(unittest.TestCase):
    def _engine(self, **features):
        return ScrapeEngine({"metatube_url": "http://mt.local:8080", **features}, [],
                            "/tmp/raccoon-never-written.json", requester=lambda *a, **k: None,
                            client_factory=lambda u, t: None)

    def _meta(self):
        return {
            "title": "Original", "plot": "Plot", "original_title": "",
            "metatube_provider": "JavBus", "metatube_movie_id": "abc123",
            "metatube_id": "JavBus:abc123", "metatube_number": "DASS-968",
            "metatube_score": 4.2, "series": "系列", "maker": "厂商", "label": "厂牌",
            "director": "导演", "trailer": "https://video.example.invalid/t.mp4",
            "actors": ["演员甲"], "tags": ["剧情"], "date": "2026-05-21",
            "source": "metatube",
        }

    def test_official_defaults_keep_directors_and_ratings(self):
        out = self._engine()._prepare_meta(self._meta(), types.SimpleNamespace(files=("/dl/DASS-968.mp4",)), "DASS-968")
        self.assertEqual(out["director"], "导演")
        self.assertEqual(out["metatube_rating"], 8.4)
        self.assertNotIn("series", out)  # official default: collections off
        self.assertNotIn("trailer", out)  # official default: trailers off
        self.assertEqual(out["title"], "DASS-968 Original")
        self.assertEqual(out["tagline"], "配信開始日 2026-05-21")

    def test_optional_context_is_removed_when_disabled(self):
        engine = self._engine(enable_collections=False, enable_directors=False,
                              enable_ratings=False, enable_trailers=False)
        out = engine._prepare_meta(self._meta(), types.SimpleNamespace(files=("/dl/DASS-968.mp4",)), "DASS-968")
        for key in ("series", "director", "metatube_rating", "trailer"):
            self.assertNotIn(key, out)

    def test_substitutions_real_names_and_trailers_flow_in_order(self):
        engine = self._engine(enable_real_actor_names=True,
                              enable_title_substitution=True,
                              title_substitution_table="Original=原始标题",
                              enable_actor_substitution=True,
                              actor_substitution_table="真名=公开名",
                              enable_genre_substitution=True,
                              genre_substitution_table="剧情=悬疑\n悬疑=",
                              enable_trailers=True)
        engine._real_actor_names = lambda meta: ["真名"]
        out = engine._prepare_meta(self._meta(), types.SimpleNamespace(files=("/dl/DASS-968.mp4",)), "DASS-968")
        # title substitution applies before the default name template
        self.assertEqual(out["title"], "DASS-968 原始标题")
        self.assertEqual(out["original_title"], "Original")
        self.assertEqual(out["actors"], ["公开名"])
        self.assertEqual(out["tags"], [])  # sequential rules remove the renamed value
        self.assertEqual(out["trailer"], "https://video.example.invalid/t.mp4")

    def test_real_actor_names_use_avbase_and_require_similar_title(self):
        class Client:
            def __init__(self):
                self.calls = []

            def search_provider(self, query, provider):
                self.calls.append((query, provider))
                return [
                    {"number": "OTHER-1", "title": "完全不同的标题", "actors": ["错误演员"]},
                    {"number": "dass-968", "title": "Original", "actors": ["真名甲", " ", "真名乙"]},
                ]

        meta = self._meta()
        meta["metatube_provider"] = "FANZA"
        engine = self._engine(metatube_enabled=True, enable_real_actor_names=True)
        client = Client()
        engine._client = client
        self.assertEqual(engine._real_actor_names(meta), ["真名甲", "真名乙"])
        self.assertEqual(client.calls, [("abc123", "AVBASE")])
        # JavBus is not one of the official AVBASE-capable providers.
        meta["metatube_provider"] = "JavBus"
        self.assertEqual(engine._real_actor_names(meta), [])
        self.assertEqual(client.calls, [("abc123", "AVBASE")])

    def test_non_metatube_sources_keep_fields_but_receive_universal_synopsis_hygiene(self):
        # Title templates, actor remapping and MetaTube feature switches stay
        # provider-specific.  Cleaning and configured synopsis translation are
        # universal, including rows scraped before those options were enabled.
        class Translator:
            def translate(self, text, **kwargs):
                return "翻译后的中文简介。"

        engine = self._engine(enable_template=True, translation_mode="both",
                              translation_engine="googlefree",
                              enable_directors=False)
        engine._client = Translator()
        meta = {"title": "Original", "source": "javdb", "director": "导演",
                "plot": "<p>日本語の紹介です。</p><script>junk()</script>"}
        out = engine._prepare_meta(
            meta, types.SimpleNamespace(files=("/dl/ABC-123.mp4",)), "ABC-123")
        self.assertEqual(out["title"], "Original")
        self.assertEqual(out["source"], "javdb")
        self.assertEqual(out["director"], "导演")
        self.assertEqual(out["plot"], "翻译后的中文简介。")
        self.assertNotIn("<p>", out["plot"])
        # With translation disabled the same source is still cleaned in place.
        cleaned = self._engine(enable_template=True)._prepare_meta(
            meta, types.SimpleNamespace(files=("/dl/ABC-123.mp4",)), "ABC-123")
        self.assertEqual(cleaned["plot"], "日本語の紹介です。")
        self.assertEqual(cleaned["title"], "Original")


class _FakeMeta:
    def __init__(self, answer, providers=None):
        self.answer = answer
        self.providers = providers
        self.calls = []

    def lookup(self, code, **kwargs):
        self.calls.append((code, kwargs))
        if self.providers is not None:
            self.providers.extend(kwargs.get("providers") or [])
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


class _FakeJav:
    def __init__(self, answer=None, error=None):
        self.answer, self.error, self.calls = answer, error, []

    def search(self, code):
        self.calls.append(code)
        if self.error:
            raise self.error
        return self.answer


class _FakeTp:
    def __init__(self, answer):
        self.answer, self.calls = answer, []

    def lookup_jav(self, code):
        self.calls.append(code)
        return self.answer


class SourceRoutingTest(unittest.TestCase):
    def _engine(self, config, jav=None, meta=None, tp=None):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        return ScrapeEngine(normalize_config(config, []), [],
            os.path.join(self.tmp.name, "state.json"), requester=lambda *a, **k: None,
            client_factory=lambda u, t: meta or object(),
            javdb_factory=lambda u, p, tok: jav or object(),
            tpdb_factory=lambda tok: tp or object())

    def _all(self):
        return {"enabled": True, "metatube_enabled": True,
                "metatube_url": "http://mt.local:8080", "javdb_enabled": True,
                "javdb_token": "jtoken", "tpdb_enabled": True, "tpdb_token": "ttoken",
                "enable_movie_provider_filter": True, "movie_provider_filter": "JavBus,FC2"}

    def test_metatube_primary_and_source_marker(self):
        jav = _FakeJav(answer=JavDBOutcome(JavDBOutcomeKind.FOUND, {"title": "Jav 标题"}))
        seen = []
        meta = _FakeMeta(MetatubeOutcome(MetatubeOutcomeKind.FOUND, {"title": "M"}), seen)
        tp = _FakeTp(TpdbOutcome(TpdbOutcomeKind.FOUND, {"title": "T", "source": "theporndb"}))
        engine = self._engine(self._all(), jav, meta, tp)
        result = engine._lookup_code("ABC-123")
        self.assertEqual(result[1], "metatube")
        self.assertEqual(result[0]["title"], "M")
        self.assertEqual(result[0]["source"], "metatube")
        self.assertEqual(meta.calls, [("ABC-123", {"providers": ["JavBus", "FC2"]})])
        self.assertEqual(seen, ["JavBus", "FC2"])
        self.assertEqual(jav.calls, [])
        self.assertEqual(tp.calls, [])
        self.assertEqual(engine._code_sources(), ["metatube", "javdb", "tpdb"])

    def test_javdb_then_tpdb_are_backups_when_metatube_misses_or_fails(self):
        jav = _FakeJav(answer=JavDBOutcome(JavDBOutcomeKind.FOUND, {"title": "Jav 标题"}))
        meta = _FakeMeta(MetatubeOutcome(MetatubeOutcomeKind.NOT_FOUND))
        tp = _FakeTp(TpdbOutcome(TpdbOutcomeKind.FOUND, {"title": "T", "source": "theporndb"}))
        result = self._engine(self._all(), jav, meta, tp)._lookup_code("ABC-123")
        self.assertEqual((result[1], result[0]["title"], result[0]["source"]),
                         ("javdb", "Jav 标题", "javdb"))
        self.assertEqual(meta.calls, [("ABC-123", {"providers": ["JavBus", "FC2"]})])
        self.assertEqual(jav.calls, ["ABC-123"])
        self.assertEqual(tp.calls, [])

        jav = _FakeJav(answer=JavDBOutcome(JavDBOutcomeKind.NOT_FOUND))
        meta = _FakeMeta(MetatubeNetworkError())
        tp = _FakeTp(TpdbOutcome(TpdbOutcomeKind.FOUND, {"title": "T", "source": "theporndb"}))
        result = self._engine(self._all(), jav, meta, tp)._lookup_code("ABC-123")
        self.assertEqual((result[1], result[0]["title"]), ("tpdb", "T"))
        self.assertEqual(tp.calls, ["ABC-123"])

    def test_metatube_switch_explicit_false_and_no_source_problem(self):
        cfg = normalize_config({"enabled": True, "metatube_url": "http://mt.local:8080",
                                "metatube_enabled": False}, [])
        self.assertFalse(cfg["metatube_enabled"])
        engine = self._engine(cfg)
        self.assertIn("至少启用一个刮削源", engine._config_problems())
        meta, source, problem = engine._lookup_code("ABC-123")
        self.assertIsNone(meta)
        self.assertEqual(source, "")
        self.assertIn("未启用可用的刮削源", problem)

    def test_javdb_primary_only_when_metatube_is_disabled(self):
        cfg = self._all()
        cfg["metatube_enabled"] = False
        jav = _FakeJav(answer=JavDBOutcome(JavDBOutcomeKind.FOUND, {"title": "Jav 标题"}))
        meta = _FakeMeta(MetatubeOutcome(MetatubeOutcomeKind.FOUND, {"title": "M"}))
        tp = _FakeTp(TpdbOutcome(TpdbOutcomeKind.FOUND, {"title": "T", "source": "theporndb"}))
        engine = self._engine(cfg, jav, meta, tp)
        result = engine._lookup_code("ABC-123")
        self.assertEqual((result[1], result[0]["source"]), ("javdb", "javdb"))
        self.assertEqual(engine._code_sources(), ["javdb", "tpdb"])
        self.assertEqual(meta.calls, [])
        self.assertEqual(tp.calls, [])

    def test_missing_credentials_cannot_enable_javdb_or_tpdb(self):
        cfg = normalize_config({"enabled": True, "metatube_enabled": False,
                                "javdb_enabled": True, "tpdb_enabled": True}, [])
        self.assertFalse(cfg["javdb_enabled"])
        self.assertFalse(cfg["tpdb_enabled"])
        self.assertIn("未启用可用的刮削源", self._engine(cfg)._lookup_code("ABC-123")[2])

        partial = normalize_config({"enabled": True, "metatube_enabled": False,
                                    "javdb_enabled": True, "javdb_username": "user",
                                    "tpdb_enabled": True, "tpdb_token": "   "}, [])
        self.assertFalse(partial["javdb_enabled"])
        self.assertFalse(partial["tpdb_enabled"])

        account = normalize_config({"javdb_enabled": True, "javdb_username": "user",
                                    "javdb_password": "pass"}, [])
        self.assertTrue(account["javdb_enabled"])
        self.assertEqual(account["javdb_token"], "")

        legacy = normalize_config({"javdb_enabled": True, "javdb_token": "saved-token",
                                   "tpdb_enabled": True, "tpdb_token": "tpdb-token"}, [])
        self.assertTrue(legacy["javdb_enabled"])
        self.assertTrue(legacy["tpdb_enabled"])

    def test_legacy_config_without_switch_keeps_metatube_enabled(self):
        cfg = normalize_config({"metatube_url": "http://mt.local:8080"}, [])
        self.assertTrue(cfg["metatube_enabled"])
        self.assertEqual(cfg["javdb_enabled"], False)
        self.assertEqual(cfg["tpdb_enabled"], False)


if __name__ == "__main__":
    unittest.main()
