# -*- coding: utf-8 -*-
"""Offline tests for the optional MetaTube ratings/badges/templates/translation rules."""
import math
from pathlib import Path
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parents[3]
PLUGIN_DIR = ROOT / "plugins.v3" / "raccoonadult"
if "raccoonadult" not in sys.modules:
    pkg = types.ModuleType("raccoonadult")
    pkg.__path__ = [str(PLUGIN_DIR)]
    sys.modules["raccoonadult"] = pkg

from raccoonadult import metatube_features as feat
from raccoonadult import engine as engine_mod
from raccoonadult.engine import ScrapeEngine, normalize_config


class FeatureNormalizationTest(unittest.TestCase):
    def test_defaults_match_official_metatube_and_are_safe(self):
        cfg = feat.normalize_features({})
        # Official defaults: collections off, directors/ratings on,
        # badges/templates off, translation disabled with Baidu selected.
        self.assertFalse(cfg["enable_collections"])
        self.assertFalse(cfg["enable_trailers"])
        self.assertFalse(cfg["enable_real_actor_names"])
        self.assertTrue(cfg["enable_directors"])
        self.assertTrue(cfg["enable_ratings"])
        self.assertFalse(cfg["enable_badges"])
        self.assertFalse(cfg["enable_template"])
        self.assertEqual(cfg["translation_mode"], "disabled")
        self.assertEqual(cfg["translation_engine"], "baidu")
        self.assertEqual(cfg["badge_url"], "zimu.png")
        self.assertEqual(cfg["name_template"], "{number} {title}")
        self.assertEqual(cfg["tagline_template"], "配信開始日 {date}")

    def test_invalid_and_alias_values_normalize(self):
        cfg = feat.normalize_features({
            "translation_mode": "unsupported",
            "translation_engine": "Google-Free",
            "badge_url": "  ",
            "name_template": " ",
            "tagline_template": " ",
        })
        self.assertEqual(cfg["translation_mode"], "disabled")
        self.assertEqual(cfg["translation_engine"], "googlefree")
        self.assertEqual(cfg["badge_url"], "zimu.png")
        self.assertEqual(cfg["name_template"], "{number} {title}")
        self.assertEqual(cfg["tagline_template"], "配信開始日 {date}")
        self.assertEqual(feat.normalize_features({"translation_engine": "DeepL"})["translation_engine"], "deepl")
        self.assertEqual(feat.normalize_features({"translation_engine": "OpenAI"})["translation_engine"], "openai")
        self.assertEqual(feat.normalize_features({"translation_mode": "Title"})["translation_mode"], "title")
        self.assertEqual(feat.normalize_features({"translation_mode": "bogus"})["translation_mode"], "disabled")
        for mode in feat.TRANSLATION_MODES:
            self.assertEqual(feat.normalize_features({"translation_mode": mode})["translation_mode"], mode)

    def test_normalize_config_keeps_feature_fields(self):
        cfg = normalize_config({
            "metatube_url": "http://mt.local:8080",
            "enable_ratings": True,
            "enable_badges": True,
            "badge_url": "uc.png",
            "enable_template": True,
            "name_template": "{title}",
            "tagline_template": "{date}",
            "translation_mode": "both",
            "translation_engine": "openai",
            "translation_openai_api_key": "sk-test",
            "translation_openai_model": "gpt-test",
        }, [])
        self.assertTrue(cfg["enable_ratings"])
        self.assertTrue(cfg["enable_badges"])
        self.assertEqual(cfg["badge_url"], "uc.png")
        self.assertTrue(cfg["enable_template"])
        self.assertEqual(cfg["translation_mode"], "both")
        self.assertEqual(cfg["translation_engine"], "openai")
        self.assertEqual(cfg["translation_openai_model"], "gpt-test")

    def test_translation_credentials_validation(self):
        base = {"translation_mode": "title"}
        self.assertEqual(feat.translation_setup_problem({**base, "translation_engine": "googlefree"}), "")
        self.assertIn("Google", feat.translation_setup_problem({**base, "translation_engine": "google"}))
        self.assertIn("百度", feat.translation_setup_problem({**base, "translation_engine": "baidu"}))
        self.assertIn("DeepL", feat.translation_setup_problem({**base, "translation_engine": "deepl"}))
        self.assertIn("OpenAI", feat.translation_setup_problem({**base, "translation_engine": "openai"}))
        self.assertEqual(feat.translation_setup_problem({**base, "translation_engine": "google", "translation_google_api_key": "k"}), "")
        self.assertEqual(feat.translation_setup_problem({**base, "translation_engine": "baidu", "translation_baidu_app_id": "id", "translation_baidu_app_key": "key"}), "")
        self.assertEqual(feat.translation_setup_problem({"translation_mode": "disabled", "translation_engine": "openai"}), "")

    def test_engine_options_only_send_relevant_nonempty_keys(self):
        cfg = feat.normalize_features({
            "translation_engine": "openai",
            "translation_openai_api_key": "sk-1",
            "translation_openai_api_url": "",
            "translation_openai_model": "model-x",
        })
        self.assertEqual(feat.translation_engine_options(cfg), {
            "openai-api-key": "sk-1", "openai-model": "model-x"})
        cfg = feat.normalize_features({
            "translation_engine": "baidu",
            "translation_baidu_app_id": "id", "translation_baidu_app_key": "key"})
        self.assertEqual(feat.translation_engine_options(cfg), {
            "baidu-app-id": "id", "baidu-app-key": "key"})
        self.assertEqual(feat.translation_engine_options({"translation_engine": "googlefree"}), {})


class RatingTemplateSubtitleTest(unittest.TestCase):
    def test_score_conversion_rejects_invalid(self):
        self.assertEqual(feat.score_to_rating({"metatube_score": 4.2}), 8.4)
        self.assertEqual(feat.score_to_rating({"metatube_score": 0.1}), 0.2)
        self.assertEqual(feat.score_to_rating({"metatube_score": 5}), 10.0)
        for bad in (0, -1, 5.1, 10, math.nan, math.inf, True, "", None, "bad"):
            with self.subTest(bad=bad):
                self.assertIsNone(feat.score_to_rating({"metatube_score": bad}))

    def test_template_values_and_rendering(self):
        meta = {
            "metatube_provider": "JavBus", "metatube_movie_id": "abc123",
            "metatube_number": "DASS-968", "title": "示例标题",
            "series": "系列", "maker": "厂商", "label": "厂牌", "director": "导演",
            "actors": ["演员甲", "演员乙"], "date": "2026-05-21", "source": "metatube",
        }
        values = feat.template_values(meta, "fallback")
        self.assertEqual(values["number"], "DASS-968")
        self.assertEqual(values["year"], "2026")
        self.assertEqual(values["month"], "05")
        self.assertEqual(values["date"], "2026-05-21")
        self.assertEqual(values["first_actor"], "演员甲")
        self.assertEqual(values["actors"], "演员甲 演员乙")
        self.assertEqual(feat.render_template("{number} {title}", values), "DASS-968 示例标题")
        self.assertEqual(feat.render_template("[{unknown}] {title}", values), "[{unknown}] 示例标题")
        self.assertEqual(feat.template_values({"metatube_provider": "FC2", "metatube_id": "FC2:12345"}, "FC2-PPV-12345")["id"], "12345")
        self.assertEqual(feat.render_template("", values), "")

    def test_chinese_subtitle_detection(self):
        cases = [
            (["/x/SSIS-001.mp4"], False),
            (["/x/SSIS-001-C.mp4"], True),
            (["/x/SSIS-001-UC.mp4"], True),
            (["/x/SSIS-001_ch.mp4"], True),
            (["/x/SSIS-001 中文字幕.mp4"], True),
            (["/x/SSIS-001.mp4", "/x/SSIS-001.chs.srt"], True),
            (["/x/SSIS-001.mp4", "/x/SSIS-001.zh-CN.ass"], True),
            (["/x/SSIS-001.mp4", "/x/SSIS-001.zh-TW.vtt"], True),
            (["/x/SSIS-001.mp4", "/x/SSIS-001.srt"], False),
            (["/x/SSIS-001.mp4", "/x/other.chs.srt"], False),
            (["/x/SSIS-001.chs.srt"], False),
            (["/x/SSIS-001.mp4", "/x/SSIS-001.chs.srt", "/x/cover.jpg"], True),
        ]
        for files, expected in cases:
            with self.subTest(files=files):
                self.assertEqual(feat.has_chinese_subtitles(files), expected)


class PrepareMetaTest(unittest.TestCase):
    def _engine(self, **features):
        config = {"metatube_url": "http://mt.local:8080", **features}
        engine = ScrapeEngine(config, [], "/tmp/raccoon-never-written.json",
                              requester=lambda *a, **k: None, client_factory=lambda u, t: None)
        return engine

    def _meta(self):
        return {
            "title": "Original", "plot": "Plot text", "original_title": "",
            "metatube_provider": "JavBus", "metatube_movie_id": "abc123",
            "metatube_id": "JavBus:abc123", "metatube_number": "DASS-968",
            "metatube_score": 4.2, "tags": ["剧情"], "actors": ["演员甲"],
            "date": "2026-05-21", "source": "metatube", "tagline": "old",
        }

    def test_disabled_features_keep_existing_metadata(self):
        engine = self._engine(enable_ratings=False, enable_directors=False)
        entry = types.SimpleNamespace(files=("C:/dl/DASS-968-C.mp4",))
        meta = self._meta()
        out = engine._prepare_meta(meta, entry, "DASS-968")
        # Official MetaTube still renders its default templates when the
        # custom-template switch is off; optional enrichments stay off.
        self.assertEqual(out["title"], "DASS-968 Original")
        self.assertEqual(out["original_title"], "Original")
        self.assertEqual(out["plot"], "Plot text")
        self.assertEqual(out["tagline"], "配信開始日 2026-05-21")
        self.assertNotIn("metatube_rating", out)
        self.assertEqual(out["tags"], ["剧情"])

    def test_translation_runs_before_template_and_all_features_compose(self):
        calls = []
        class Translator:
            def translate(self, text, **kwargs):
                calls.append((text, kwargs))
                return {"Original": "原创标题", "Plot text": "中文剧情简介",
                        "剧情": "剧情"}[text]
        engine = self._engine(
            enable_ratings=True, enable_badges=True,
            enable_template=True,
            name_template="{number} {title}",
            tagline_template="配信開始日 {date}",
            translation_mode="both", translation_engine="googlefree",
        )
        engine._client_for_config = lambda: Translator()
        entry = types.SimpleNamespace(files=("/dl/DASS-968.mp4", "/dl/DASS-968.chs.srt"))
        meta = self._meta()
        out = engine._prepare_meta(meta, entry, "DASS-968")
        # Even an already-Chinese tag is checked once with automatic language
        # detection; the translator returns it unchanged.
        self.assertEqual([c[0] for c in calls], ["剧情", "Original", "Plot text"])
        call_kwargs = {text: kwargs for text, kwargs in calls}
        self.assertEqual(call_kwargs["剧情"]["source"], "auto")
        self.assertEqual(call_kwargs["Original"]["target"], "zh-CN")
        self.assertEqual(out["title"], "DASS-968 原创标题")
        self.assertEqual(out["original_title"], "Original")
        self.assertEqual(out["plot"], "中文剧情简介")
        self.assertEqual(out["tagline"], "配信開始日 2026-05-21")
        self.assertEqual(out["metatube_rating"], 8.4)
        self.assertIn("中文字幕", out["tags"])
        # Source metadata must not be mutated by preparation.
        self.assertEqual(meta["title"], "Original")
        self.assertEqual(meta["plot"], "Plot text")
        self.assertEqual(meta["tags"], ["剧情"])

    def test_translation_failure_keeps_original_and_still_delivers(self):
        class BrokenTranslator:
            def translate(self, text, **kwargs):
                raise RuntimeError("translator unavailable")

        engine = self._engine(
            enable_ratings=True, enable_badges=True,
            enable_template=True,
            name_template="{number} {title}",
            tagline_template="配信開始日 {date}",
            translation_mode="both", translation_engine="googlefree",
        )
        engine._client_for_config = lambda: BrokenTranslator()
        entry = types.SimpleNamespace(files=("/dl/DASS-968.mp4", "/dl/DASS-968.chs.srt"))
        meta = self._meta()
        out = engine._prepare_meta(meta, entry, "DASS-968")
        # Failed translation must not fail the scrape or drop other features.
        self.assertEqual(out["title"], "DASS-968 Original")
        self.assertEqual(out["plot"], "Plot text")
        self.assertEqual(out["original_title"], "Original")
        self.assertEqual(out["tagline"], "配信開始日 2026-05-21")
        self.assertEqual(out["metatube_rating"], 8.4)
        self.assertIn("中文字幕", out["tags"])

    def test_ratings_template_and_badge_can_be_enabled_independently(self):
        engine = self._engine(enable_ratings=True)
        out = engine._prepare_meta(self._meta(), types.SimpleNamespace(files=("/dl/DASS-968-C.mp4",)), "DASS-968")
        self.assertEqual(out["metatube_rating"], 8.4)
        self.assertEqual(out["title"], "DASS-968 Original")
        self.assertEqual(out["tagline"], "配信開始日 2026-05-21")
        self.assertNotIn("中文字幕", out["tags"])

        engine = self._engine(enable_badges=True, enable_ratings=False, badge_url="uc.png")
        out = engine._prepare_meta(self._meta(), types.SimpleNamespace(files=("/dl/DASS-968-C.mp4",)), "DASS-968")
        self.assertIn("中文字幕", out["tags"])
        self.assertNotIn("metatube_rating", out)

    def test_invalid_rating_does_not_invent_one(self):
        engine = self._engine(enable_ratings=True)
        meta = self._meta()
        meta["metatube_score"] = 0.0
        out = engine._prepare_meta(meta, types.SimpleNamespace(files=()), "DASS-968")
        self.assertNotIn("metatube_rating", out)

    def test_badges_need_subtitle_or_tag_is_not_added(self):
        engine = self._engine(enable_badges=True)
        out = engine._prepare_meta(self._meta(), types.SimpleNamespace(files=("/dl/DASS-968.mp4",)), "DASS-968")
        self.assertEqual(out["tags"], ["剧情"])

    def test_image_identity_prefers_fields_and_falls_back_to_id(self):
        self.assertEqual(engine_mod._metatube_image_identity({
            "metatube_provider": "FC2", "metatube_movie_id": "12345",
            "metatube_id": "Other:x"}), ("FC2", "12345"))
        self.assertEqual(engine_mod._metatube_image_identity({"metatube_id": "JavBus:abc123"}), ("JavBus", "abc123"))
        self.assertEqual(engine_mod._metatube_image_identity({"metatube_id": "lonely"}), ("", "lonely"))
        self.assertEqual(engine_mod._metatube_image_identity({}), ("", ""))


if __name__ == "__main__":
    unittest.main()
