# -*- coding: utf-8 -*-
"""Regression tests for synopsis protection, retries, stop and cover quotas."""
import io
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from PIL import Image

from tests.v3.raccoonadult import test_engine_unit as base
from tests.v3.raccoonadult import test_metatube as tb
from raccoonadult.metatube import MetatubeProtocolError as CoreProtocolError
from raccoonadult.summary import clean_plot, is_chinese_plot, needs_translation

# test_metatube loads its own package copy under a separate module name;
# the MetaTube client regression tests must catch that copy's exceptions.
mt = tb.mt


RAW_JP = "<p>これは日本語の紹介文です。</p>"


class SynopsisLanguageFixTest(unittest.TestCase):
    def test_chinese_plot_with_storefront_url_is_not_sent_to_translator(self):
        text = ("旧有的中文剧情简介，详细介绍人物与故事，"
                "官方网站：https://example.com/" + "a" * 120 + " 。")
        self.assertFalse(needs_translation(text))
        self.assertTrue(is_chinese_plot(text))
        self.assertTrue(needs_translation(
            "Plot https://example.com/abcdefghijklmnopqrstuvwxyz"))
        self.assertTrue(needs_translation(
            "これは日本語の紹介文です。 https://example.com/abcdefghijklmnopqrstuvwxyz"))
        self.assertFalse(is_chinese_plot(RAW_JP))
        self.assertFalse(is_chinese_plot(""))
        self.assertFalse(is_chinese_plot("Plain English synopsis"))

    def test_latin_heavy_but_chinese_legacy_plot_is_recognised_as_chinese(self):
        # The generic CJK/Latin ratio still classifies this short Chinese
        # plot with catalogue numbers as foreign; the positive old-plot check
        # must nevertheless protect it from replacement.
        text = "中文剧情 ABP-123 SSIS-001 FHD 官方发布"
        self.assertTrue(needs_translation(text))
        self.assertTrue(is_chinese_plot(text))

    def test_chinese_plot_with_incidental_katakana_is_still_protected(self):
        chinese = ("这是一段完整的中文剧情简介，讲述主角在偶然的机会下加入"
                   "偶像团体，与伙伴们一起追逐舞台梦想的故事。作品原名"
                   "「アイドル」在正文中只出现了一次。")
        self.assertTrue(is_chinese_plot(chinese))
        self.assertFalse(is_chinese_plot("この作品はアイドルたちの物語です。"))
        self.assertFalse(is_chinese_plot("中文里仍有完整日文：これは紹介です。"))

    def test_short_chinese_plot_with_katakana_name_is_protected(self):
        text = "女优挑战高难度企划，饰演ミカ。"
        self.assertTrue(needs_translation(text))  # the generic check is cautious
        self.assertTrue(is_chinese_plot(text))
        self.assertTrue(is_chinese_plot("女优饰演ミカ。"))

    def test_kanji_heavy_japanese_with_hiragana_is_foreign(self):
        text = "独占配信！人妻の不倫、中出し、無修正。"
        self.assertTrue(needs_translation(text))
        self.assertFalse(is_chinese_plot(text))

    def test_all_caps_english_phrase_with_subtitle_label_is_foreign(self):
        text = "BIG BAD WOLF 中文字幕版"
        self.assertTrue(needs_translation(text))
        self.assertFalse(is_chinese_plot(text))

    def test_predominantly_english_plot_with_chinese_term_needs_translation(self):
        text = "English synopsis with 中文字幕 and the story continues."
        self.assertTrue(needs_translation(text))
        self.assertFalse(is_chinese_plot(text))


class _EngineFixture:
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(os.path.realpath(self.tmp.name))
        (self.root / "downloads").mkdir()
        (self.root / "library").mkdir()
        self.now = 10000.0
        self.config = {
            "enabled": True, "metatube_url": "http://mt.local:8080",
            "metatube_token": "local-test", "scan_interval": 5,
            "run_limit": 5,
            "bindings": [{
                "id": "anime", "name": "下载", "enabled": True,
                "download_root": str(self.root / "downloads"),
                "library_root": str(self.root / "library"),
                "media_profile": "emby"}],
        }

    def tearDown(self):
        self.tmp.cleanup()

    def engine(self, client):
        return base.ScrapeEngine(
            self.config, [], str(self.root / "data" / "state-v2.json"),
            requester=lambda *a, **k: None, clock=lambda: self.now,
            sleeper=lambda *_: None,
            client_factory=lambda url, token: client)

    def completed(self, name="SSIS-001"):
        folder = self.root / "downloads" / name
        folder.mkdir(parents=True)
        (folder / "movie.mp4").write_bytes(b"video-" + name.encode())
        engine = self.engine(base.FakeClient([base.FOUND]))
        with patch.object(base.artwork, "place_metatube_cover", return_value=None), \
             patch.object(base.artwork, "extract_frame_poster", return_value=None), \
             patch.object(base.artwork, "actor_thumbs", return_value={}), \
             patch.object(base.artwork, "write_metadata_files"):
            run = engine.run_once()
        self.assertEqual(run["done"], 1)
        row = next(r for r in engine.status()["items"] if r["name"] == name)
        return engine, row["key"], self.root / "library" / name

    def seed_plot(self, engine, key, plot, source=None):
        def mutate(state):
            row = state["items"][key]
            row["meta"]["plot"] = plot
            if source is not None:
                row["meta"]["source"] = source
            # Simulate a legacy delivered row entering the backfill checks
            # for the first time, without a pass that ran during run_once.
            for field in ("summary_enriched_at", "summary_enrich_status",
                          "summary_enrich_error"):
                row.pop(field, None)
            return True

        self.assertTrue(engine.store.mutate(mutate))


class SummaryRefreshSafetyTest(_EngineFixture, unittest.TestCase):
    def summary_engine(self, client):
        self.config.update(translation_mode="summary",
                           translation_engine="googlefree")
        return self.engine(client)

    def test_force_refresh_keeps_chinese_plot_when_translation_fails(self):
        seed_engine, key, _lib = self.completed()
        old_plot = ("已有中文剧情简介，请保留这段文字。官方网站："
                    "https://example.com/" + "a" * 120 + " 。")
        self.assertFalse(needs_translation(old_plot))
        self.assertTrue(is_chinese_plot(old_plot))
        self.seed_plot(seed_engine, key, old_plot)
        client = base.SummaryClient(
            cached_plot=RAW_JP, translation=RuntimeError("translator down"))
        engine = self.summary_engine(client)
        with patch.object(base.artwork, "actor_thumbs", return_value={}), \
             patch.object(base.artwork, "write_metadata_files") as writer:
            result = engine.refresh_summaries(keys=[key], force=True)
        self.assertFalse(result["success"])
        self.assertEqual((result["attempted"], result["updated"],
                          result["failed"], result["skipped"]), (1, 0, 1, 0))
        self.assertEqual(result["results"][0]["status"], "translation_failed")
        self.assertEqual(len(client.cache_calls), 1)
        self.assertGreater(len(client.translate_calls), 0)
        writer.assert_not_called()
        row = engine.store.snapshot()["items"][key]
        self.assertEqual(row["meta"]["plot"], old_plot)
        self.assertEqual(row["summary_enriched_at"], 10000)
        self.assertEqual(row["summary_enrich_status"], "translation_failed")
        self.assertEqual(row["summary_enrich_error"],
                         "简介翻译失败，已保留原有中文简介")

    def test_force_refresh_keeps_chinese_plot_when_translator_echoes_foreign(self):
        seed_engine, key, _lib = self.completed()
        old_plot = "已有中文剧情简介，请勿用外文草稿覆盖。"
        self.seed_plot(seed_engine, key, old_plot)
        client = base.SummaryClient(
            cached_plot=RAW_JP, translation=lambda text, _kwargs: text)
        engine = self.summary_engine(client)
        with patch.object(base.artwork, "actor_thumbs", return_value={}), \
             patch.object(base.artwork, "write_metadata_files") as writer:
            result = engine.refresh_summaries(keys=[key], force=True)
        self.assertFalse(result["success"])
        self.assertEqual((result["updated"], result["failed"]), (0, 1))
        self.assertEqual(result["results"][0]["status"], "translation_failed")
        writer.assert_not_called()
        row = engine.store.snapshot()["items"][key]
        self.assertEqual(row["meta"]["plot"], old_plot)
        self.assertEqual(row["summary_enrich_status"], "translation_failed")

    def test_force_refresh_still_updates_chinese_plot_with_valid_translation(self):
        seed_engine, key, _lib = self.completed()
        self.seed_plot(seed_engine, key, "旧的中文剧情简介。")
        client = base.SummaryClient(
            cached_plot=RAW_JP, translation="重新翻译后的中文简介。")
        engine = self.summary_engine(client)
        with patch.object(base.artwork, "actor_thumbs", return_value={}), \
             patch.object(base.artwork, "write_metadata_files") as writer:
            result = engine.refresh_summaries(keys=[key], force=True)
        self.assertTrue(result["success"])
        self.assertEqual((result["updated"], result["failed"]), (1, 0))
        self.assertEqual(result["results"][0]["status"], "translated")
        self.assertEqual(writer.call_args.args[2]["plot"], "重新翻译后的中文简介。")
        row = engine.store.snapshot()["items"][key]
        self.assertEqual(row["meta"]["plot"], "重新翻译后的中文简介。")
        self.assertEqual(row["summary_enrich_status"], "translated")

    def test_normal_refresh_skips_misclassified_chinese_plot(self):
        seed_engine, key, _lib = self.completed()
        old_plot = "中文剧情 ABP-123 SSIS-001 FHD 官方发布"
        self.assertTrue(needs_translation(old_plot))
        self.assertTrue(is_chinese_plot(old_plot))
        self.seed_plot(seed_engine, key, old_plot)
        client = base.SummaryClient(
            cached_plot=RAW_JP, translation=RuntimeError("translator down"))
        engine = self.summary_engine(client)
        with patch.object(base.artwork, "actor_thumbs", return_value={}), \
             patch.object(base.artwork, "write_metadata_files") as writer:
            result = engine.refresh_summaries(keys=[key])
        self.assertTrue(result["success"])
        self.assertEqual((result["attempted"], result["updated"],
                          result["failed"], result["skipped"]), (0, 0, 0, 1))
        self.assertEqual(result["results"][0]["status"], "already_chinese")
        self.assertEqual(client.cache_calls, [])
        self.assertEqual(client.translate_calls, [])
        writer.assert_not_called()
        row = engine.store.snapshot()["items"][key]
        self.assertEqual(row["meta"]["plot"], old_plot)
        self.assertNotIn("summary_enriched_at", row)

    def test_short_chinese_plot_with_katakana_name_is_not_overwritten(self):
        seed_engine, key, _lib = self.completed()
        old_plot = "女优饰演ミカ。"
        self.assertTrue(needs_translation(old_plot))
        self.assertTrue(is_chinese_plot(old_plot))
        self.seed_plot(seed_engine, key, old_plot)
        client = base.SummaryClient(
            cached_plot=RAW_JP, translation=RuntimeError("translator down"))
        engine = self.summary_engine(client)
        with patch.object(base.artwork, "actor_thumbs", return_value={}), \
             patch.object(base.artwork, "write_metadata_files") as writer:
            normal = engine.refresh_summaries(keys=[key])
            forced = engine.refresh_summaries(keys=[key], force=True)
        self.assertTrue(normal["success"])
        self.assertEqual((normal["attempted"], normal["updated"],
                          normal["skipped"], normal["failed"]), (0, 0, 1, 0))
        self.assertEqual(normal["results"][0]["status"], "already_chinese")
        self.assertFalse(forced["success"])
        self.assertEqual((forced["attempted"], forced["updated"],
                          forced["failed"]), (1, 0, 1))
        self.assertEqual(forced["results"][0]["status"], "translation_failed")
        writer.assert_not_called()
        row = engine.store.snapshot()["items"][key]
        self.assertEqual(row["meta"]["plot"], old_plot)
        self.assertEqual(row["summary_enrich_status"], "translation_failed")

    def test_echoed_kanji_heavy_japanese_does_not_replace_english_plot(self):
        seed_engine, key, _lib = self.completed()
        old_plot = "English synopsis with 中文字幕 and the story continues."
        self.seed_plot(seed_engine, key, old_plot)
        echoed = "独占配信！人妻の不倫、中出し、無修正。"
        client = base.SummaryClient(
            cached_plot=echoed, translation=lambda text, _kwargs: text)
        engine = self.summary_engine(client)
        with patch.object(base.artwork, "actor_thumbs", return_value={}), \
             patch.object(base.artwork, "write_metadata_files") as writer:
            result = engine.refresh_summaries(keys=[key])
        self.assertFalse(result["success"])
        self.assertEqual((result["attempted"], result["updated"],
                          result["failed"], result["skipped"]), (1, 0, 1, 0))
        self.assertEqual(result["results"][0]["status"], "translation_failed")
        self.assertGreater(len(client.cache_calls), 0)
        self.assertGreater(len(client.translate_calls), 0)
        writer.assert_not_called()
        row = engine.store.snapshot()["items"][key]
        self.assertEqual(row["meta"]["plot"], old_plot)
        self.assertEqual(row["summary_enrich_status"], "translation_failed")
        self.assertEqual(row["summary_enrich_error"], "简介翻译失败，已保留原有简介")

    def test_all_caps_english_with_subtitle_label_is_translated(self):
        seed_engine, key, _lib = self.completed()
        old_plot = "BIG BAD WOLF 中文字幕版"
        self.seed_plot(seed_engine, key, old_plot)
        client = base.SummaryClient(
            cached_plot=RAW_JP, translation="完整的中文剧情简介，讲述两人的故事。")
        engine = self.summary_engine(client)
        with patch.object(base.artwork, "actor_thumbs", return_value={}), \
             patch.object(base.artwork, "write_metadata_files") as writer:
            result = engine.refresh_summaries(keys=[key])
        self.assertTrue(result["success"])
        self.assertEqual((result["attempted"], result["updated"],
                          result["failed"], result["skipped"]), (1, 1, 0, 0))
        self.assertEqual(result["results"][0]["status"], "translated")
        self.assertEqual(len(client.translate_calls), 1)
        writer.assert_called_once()
        row = engine.store.snapshot()["items"][key]
        self.assertEqual(row["meta"]["plot"], "完整的中文剧情简介，讲述两人的故事。")

    def test_english_plot_with_incidental_chinese_term_is_translated(self):
        seed_engine, key, _lib = self.completed()
        old_plot = "English synopsis with 中文字幕 and the story continues."
        self.seed_plot(seed_engine, key, old_plot)
        client = base.SummaryClient(
            cached_plot=RAW_JP, translation="完整的中文剧情简介，讲述两人的故事。")
        engine = self.summary_engine(client)
        with patch.object(base.artwork, "actor_thumbs", return_value={}), \
             patch.object(base.artwork, "write_metadata_files") as writer:
            result = engine.refresh_summaries(keys=[key])
        self.assertTrue(result["success"])
        self.assertEqual((result["attempted"], result["updated"],
                          result["skipped"], result["failed"]), (1, 1, 0, 0))
        self.assertEqual(result["results"][0]["status"], "translated")
        self.assertEqual(len(client.translate_calls), 1)
        writer.assert_called_once()
        row = engine.store.snapshot()["items"][key]
        self.assertEqual(row["meta"]["plot"], "完整的中文剧情简介，讲述两人的故事。")
        self.assertNotEqual(row["meta"]["plot"], old_plot)

    def test_new_import_preserves_source_when_translation_is_invalid(self):
        for number, response in enumerate(("<p> </p>", "Foreign reply only."),
                                             start=1):
            with self.subTest(response=response):
                name = "SSIS-%03d" % (200 + number)
                folder = self.root / "downloads" / name
                folder.mkdir(parents=True)
                (folder / "movie.mp4").write_bytes(b"video")
                metadata = dict(base.FOUND.metadata, plot=RAW_JP)
                client = base.FakeClient([
                    base.MetatubeOutcome(base.MetatubeOutcomeKind.FOUND, metadata)])
                calls = []

                def invalid_translation(text, **kwargs):
                    calls.append((text, kwargs))
                    return response

                client.translate = invalid_translation
                engine = self.summary_engine(client)
                with patch.object(base.artwork, "place_metatube_cover",
                                  return_value=None), \
                     patch.object(base.artwork, "extract_frame_poster",
                                  return_value=None), \
                     patch.object(base.artwork, "actor_thumbs", return_value={}), \
                     patch.object(base.artwork, "write_metadata_files") as writer:
                    run = engine.run_once()
                self.assertEqual(run["done"], 1)
                self.assertGreater(len(calls), 0)
                expected = clean_plot(RAW_JP)
                self.assertNotIn("<p>", expected)
                self.assertNotIn("Foreign reply", expected)
                writer.assert_called_once()
                self.assertEqual(writer.call_args.args[2]["plot"], expected)
                row = next(row for row in engine.store.snapshot()["items"].values()
                           if row["name"] == name)
                self.assertEqual(row["status"], "done")
                self.assertEqual(row["meta"]["plot"], expected)
                self.assertEqual(row["summary_enrich_status"], "translation_failed")
                self.assertEqual(row["summary_enriched_at"], int(self.now))

    def test_transient_cache_error_is_error_with_six_hour_retry(self):
        for index, error in enumerate((
                base.MetatubeRateLimitError(60), base.MetatubeNetworkError(),
                CoreProtocolError())):
            with self.subTest(error=type(error).__name__):
                name = "SSIS-%03d" % (100 + index)
                seed_engine, key, _lib = self.completed(name)
                self.seed_plot(seed_engine, key, "")
                client = base.SummaryClient(cached_plot=error)
                engine = self.summary_engine(client)
                with patch.object(base.artwork, "actor_thumbs", return_value={}), \
                     patch.object(base.artwork, "write_metadata_files") as writer:
                    first = engine.refresh_summaries(keys=[key])
                    self.assertFalse(first["success"])
                    self.assertEqual((first["attempted"], first["updated"],
                                      first["failed"], first["skipped"]),
                                     (1, 0, 1, 0))
                    self.assertEqual(first["results"][0]["status"], "error")
                    self.assertFalse(first["results"][0].get("skipped"))
                    row = engine.store.snapshot()["items"][key]
                    self.assertEqual(row["summary_enriched_at"], int(self.now))
                    self.assertEqual(row["summary_enrich_status"], "error")
                    self.assertEqual(row["meta"]["plot"], "")
                    self.assertTrue(row.get("summary_enrich_error"))

                    # Still cooling immediately; an error is not a 7-day
                    # no_source verdict.
                    again = engine.refresh_summaries(keys=[key])
                    self.assertTrue(again["success"])
                    self.assertEqual((again["attempted"], again["skipped"]),
                                     (0, 1))
                    self.assertEqual(again["results"][0]["status"], "cooldown")
                    self.assertEqual(len(client.cache_calls), 1)
                    writer.assert_not_called()

                    self.now += 6 * 3600 + 1
                    client.cached_plot = "重试后取得的中文简介。"
                    retried = engine.refresh_summaries(keys=[key])
                    self.assertTrue(retried["success"])
                    self.assertEqual((retried["attempted"], retried["updated"],
                                      retried["failed"], retried["skipped"]),
                                     (1, 1, 0, 0))
                    self.assertEqual(retried["results"][0]["status"],
                                     "translated")
                    self.assertEqual(len(client.cache_calls), 2)
                    self.assertEqual(writer.call_args.args[2]["plot"],
                                     "重试后取得的中文简介。")
                    row = engine.store.snapshot()["items"][key]
                    self.assertEqual(row["meta"]["plot"],
                                     "重试后取得的中文简介。")
                    self.assertEqual(row["summary_enrich_status"], "translated")

    def test_new_delivery_records_cache_error_for_six_hour_retry(self):
        self.config.update(translation_mode="summary",
                           translation_engine="googlefree")
        client = base.SummaryClient(
            cached_plot=base.MetatubeRateLimitError(60))
        client.lookup = lambda code, **kwargs: base.FOUND
        folder = self.root / "downloads" / "SSIS-001"
        folder.mkdir(parents=True)
        (folder / "movie.mp4").write_bytes(b"video")
        engine = self.engine(client)
        with patch.object(base.artwork, "place_metatube_cover", return_value=None), \
             patch.object(base.artwork, "extract_frame_poster", return_value=None), \
             patch.object(base.artwork, "actor_thumbs", return_value={}), \
             patch.object(base.artwork, "write_metadata_files"):
            run = engine.run_once()
        self.assertEqual((run["done"], run["failed"]), (1, 0))
        key, row = next((key, r) for key, r in engine.store.snapshot()["items"].items()
                        if r["name"] == "SSIS-001")
        # Artwork delivery succeeded, but an unavailable synopsis is an error,
        # not a definitive no-source result that hides retries for seven days.
        self.assertEqual(row["status"], "done")
        self.assertEqual(row["summary_enrich_status"], "error")
        self.assertEqual(row["summary_enriched_at"], int(self.now))
        self.assertTrue(row.get("summary_enrich_error"))
        self.assertNotIn("plot", row["meta"])
        self.assertEqual(len(client.cache_calls), 1)
        # The automatic maintenance pass already respected the failed cooldown.
        self.now += 6 * 3600 + 1
        client.cached_plot = "重试后补全的中文简介。"
        with patch.object(base.artwork, "actor_thumbs", return_value={}), \
             patch.object(base.artwork, "write_metadata_files"):
            retried = engine.refresh_summaries(keys=[key])
        self.assertTrue(retried["success"])
        self.assertEqual((retried["updated"], retried["failed"]), (1, 0))
        self.assertEqual(len(client.cache_calls), 2)
        row = engine.store.snapshot()["items"][key]
        self.assertEqual(row["summary_enrich_status"], "translated")
        self.assertNotIn("summary_enrich_error", row)

    def test_automatic_refresh_does_not_start_after_stop(self):
        seed_engine, key, _lib = self.completed()
        self.seed_plot(seed_engine, key, RAW_JP)
        client = base.SummaryClient(
            cached_plot=RAW_JP, translation="不应翻译的中文简介。")
        engine = self.summary_engine(client)
        engine._stop.set()
        with patch.object(base.artwork, "actor_thumbs", return_value={}), \
             patch.object(base.artwork, "write_metadata_files") as writer:
            result = engine.refresh_summaries(keys=[key], _automatic=True)
        self.assertTrue(result["aborted"])
        self.assertEqual((result["attempted"], result["updated"],
                          result["failed"], result["skipped"]), (0, 0, 0, 0))
        self.assertEqual(result["results"], [])
        self.assertEqual(client.cache_calls, [])
        self.assertEqual(client.translate_calls, [])
        writer.assert_not_called()
        row = engine.store.snapshot()["items"][key]
        self.assertEqual(row["meta"]["plot"], RAW_JP)
        self.assertNotIn("summary_enriched_at", row)

    def test_automatic_refresh_stops_after_cache_fetch_before_translation(self):
        seed_engine, key, _lib = self.completed()
        self.seed_plot(seed_engine, key, RAW_JP)
        stop = threading.Event()

        class StopOnFetchClient(base.SummaryClient):
            def lookup_cached(self, code, **kwargs):
                outcome = super().lookup_cached(code, **kwargs)
                stop.set()
                return outcome

        client = StopOnFetchClient(
            cached_plot=RAW_JP, translation="不应翻译的中文简介。")
        engine = self.summary_engine(client)
        engine._stop = stop
        with patch.object(base.artwork, "actor_thumbs", return_value={}), \
             patch.object(base.artwork, "write_metadata_files") as writer:
            result = engine.refresh_summaries(keys=[key], _automatic=True)
        self.assertTrue(result["aborted"])
        self.assertEqual((result["attempted"], result["updated"],
                          result["failed"], result["skipped"]), (1, 0, 0, 0))
        self.assertEqual(result["results"], [])
        self.assertEqual(len(client.cache_calls), 1)
        self.assertEqual(client.translate_calls, [])
        writer.assert_not_called()
        row = engine.store.snapshot()["items"][key]
        self.assertEqual(row["meta"]["plot"], RAW_JP)
        self.assertNotIn("summary_enriched_at", row)

    def test_automatic_refresh_stops_after_translation_before_nfo_write(self):
        seed_engine, key, _lib = self.completed()
        self.seed_plot(seed_engine, key, RAW_JP)
        holder = {}

        def translate(_text, _kwargs):
            holder["engine"]._stop.set()
            return "翻译完成但不应写入的中文简介。"

        client = base.SummaryClient(cached_plot="", translation=translate)
        engine = self.summary_engine(client)
        holder["engine"] = engine
        with patch.object(base.artwork, "actor_thumbs", return_value={}) as thumbs, \
             patch.object(base.artwork, "write_metadata_files") as writer:
            result = engine.refresh_summaries(keys=[key], _automatic=True)
        self.assertTrue(result["aborted"])
        self.assertEqual((result["attempted"], result["updated"],
                          result["failed"], result["skipped"]), (1, 0, 0, 0))
        self.assertEqual(result["results"], [])
        self.assertGreater(len(client.translate_calls), 0)
        thumbs.assert_not_called()
        writer.assert_not_called()
        row = engine.store.snapshot()["items"][key]
        self.assertEqual(row["meta"]["plot"], RAW_JP)
        self.assertNotIn("summary_enriched_at", row)

    def test_automatic_summary_stop_during_publish_is_refused_with_both_writes(self):
        seed_engine, key, _lib = self.completed()
        self.seed_plot(seed_engine, key, RAW_JP)
        client = base.SummaryClient(cached_plot="", translation="完整中文剧情简介。")
        engine = self.summary_engine(client)
        token = threading.Event()
        engine._current_cancel = token
        engine._stop = token
        stop_results = []

        def publish(*_args, **_kwargs):
            # The first write has started: the synopsis is now a protected
            # publication, so cancellation must be refused with stopped=False.
            stop_results.append(engine.stop())

        with patch.object(base.artwork, "actor_thumbs", return_value={}), \
             patch.object(base.artwork, "write_metadata_files",
                          side_effect=publish) as writer:
            result = engine.refresh_summaries(keys=[key], _automatic=True)
        self.assertEqual(stop_results, [False])
        self.assertFalse(token.is_set())
        self.assertFalse(result["aborted"])
        self.assertTrue(result["success"])
        self.assertEqual((result["attempted"], result["updated"], result["failed"]), (1, 1, 0))
        writer.assert_called_once()
        row = engine.store.snapshot()["items"][key]
        self.assertEqual(row["meta"]["plot"], "完整中文剧情简介。")
        self.assertEqual(row["summary_enrich_status"], "translated")
        self.assertEqual(row["summary_enriched_at"], 10000)

    def test_retire_during_avatar_download_leaves_no_shared_pool_file(self):
        seed_engine, key, _lib = self.completed()
        self.seed_plot(seed_engine, key, RAW_JP)
        avatar_url = "https://pics.dmm.co.jp/a.jpg"

        def seed_avatar(state):
            state["items"][key]["meta"]["actor_avatars"] = {
                "演员甲": avatar_url}
            return True

        self.assertTrue(seed_engine.store.mutate(seed_avatar))
        entered, release = threading.Event(), threading.Event()
        buffer = io.BytesIO()
        Image.new("RGB", (4, 4), (80, 120, 160)).save(buffer, "JPEG")
        image = buffer.getvalue()

        def blocked_fetch(_url, _requester):
            entered.set()
            self.assertTrue(release.wait(5))
            return image

        client = base.SummaryClient(cached_plot=RAW_JP,
                                    translation="完整中文剧情简介。")
        engine = self.summary_engine(client)
        token = threading.Event()
        engine._current_cancel = token
        engine._stop = token
        results, errors = [], []

        def refresh():
            try:
                results.append(engine.refresh_summaries(keys=[key], _automatic=True))
            except BaseException as exc:  # surfaced on the test thread
                errors.append(exc)

        with patch.object(base.artwork, "fetch_cover", side_effect=blocked_fetch), \
             patch.object(base.artwork, "write_metadata_files") as writer:
            worker = threading.Thread(target=refresh)
            worker.start()
            self.assertTrue(entered.wait(5))
            # Reload retires this working owner while its HTTP fetch is in
            # flight. The fetch has already started and may still succeed,
            # but neither the pool, NFO nor the row may be published.
            engine.retire()
            release.set()
            worker.join(5)
            self.assertFalse(worker.is_alive())
            self.assertEqual(errors, [])
            self.assertEqual(len(results), 1)
            result = results[0]
            self.assertTrue(result["aborted"])
            self.assertEqual((result["attempted"], result["updated"],
                              result["failed"], result["skipped"]), (1, 0, 0, 0))
            self.assertEqual(result["results"], [])
            writer.assert_not_called()
            self.assertTrue(token.is_set())
            self.assertFalse((self.root / ".actors").exists())
            row = engine.store.snapshot()["items"][key]
            self.assertEqual(row["meta"]["plot"], RAW_JP)
            self.assertNotIn("summary_enriched_at", row)
            self.assertNotIn("summary_enrich_status", row)

    def test_manual_refresh_ignores_lingering_stop_flag(self):
        seed_engine, key, _lib = self.completed()
        self.seed_plot(seed_engine, key, RAW_JP)
        client = base.SummaryClient(cached_plot="", translation="手动刷新的中文简介。")
        engine = self.summary_engine(client)
        engine._stop.set()
        with patch.object(base.artwork, "actor_thumbs", return_value={}), \
             patch.object(base.artwork, "write_metadata_files") as writer:
            result = engine.refresh_summaries(keys=[key])
        self.assertFalse(result["aborted"])
        self.assertTrue(result["success"])
        self.assertEqual((result["attempted"], result["updated"]), (1, 1))
        self.assertEqual(writer.call_args.args[2]["plot"], "手动刷新的中文简介。")


class CreditTranslationTest(_EngineFixture, unittest.TestCase):
    """Performer names and genre labels follow combined translation mode."""
    MAPPING = {
        "吉沢明歩": ("吉泽明步", "ja"),
        "中出し": ("内射", "ja"),
        "Abella Danger": ("阿贝拉·丹吉尔", "en"),
        "Tokyo": ("东京", "en"),
        "独占配信": ("独家发布", "auto"),
        "女子校生": ("女高中生", "auto"),
        "剧情": ("剧情", "auto"),
    }

    def translator(self, recorded):
        def translate(text, kwargs):
            recorded.append((text, kwargs))
            translated, source = self.MAPPING[text]
            self.assertEqual(kwargs["source"], source)
            self.assertEqual(kwargs["target"], "zh-CN")
            return translated
        return translate

    def both_engine(self, client):
        self.config.update(translation_mode="both",
                           translation_engine="googlefree")
        return self.engine(client)

    def seed_credits(self, engine, key, actors, tags):
        def mutate(state):
            row = state["items"][key]
            row["meta"]["actors"] = list(actors)
            row["meta"]["tags"] = list(tags)
            row["actors"] = list(actors)
            row["tags"] = list(tags)
            row.pop("credits_localized_at", None)
            row.pop("credits_localize_status", None)
            return True

        self.assertTrue(engine.store.mutate(mutate))

    def test_fresh_metadata_translates_names_and_tags_but_keeps_identifiers(self):
        recorded = []
        engine = self.both_engine(base.SummaryClient(translation=self.translator(recorded)))
        meta = {
            "source": "javdb", "title": "示例作品", "plot": "已有中文剧情简介。",
            "actors": ["吉沢明歩", "Abella Danger", "演员甲", "吉沢明歩"],
            "tags": ["中出し", "Tokyo", "独占配信", "女子校生",
                     "NTR", "SM", "4K", "剧情"],
        }
        out = engine._prepare_meta(
            meta, base.types.SimpleNamespace(files=()), "SSIS-001")
        self.assertEqual(out["actors"],
                         ["吉泽明步", "阿贝拉·丹吉尔", "演员甲"])
        self.assertEqual(out["tags"], ["内射", "东京", "独家发布", "女高中生",
                                       "NTR", "SM", "4K", "剧情"])
        self.assertEqual({text for text, _kwargs in recorded},
                         set(self.MAPPING))
        self.assertEqual(len(recorded), len(self.MAPPING))
        # Inputs remain untouched for callers that keep their own snapshot.
        self.assertEqual(meta["actors"][0], "吉沢明歩")

    def test_title_only_and_summary_only_modes_do_not_translate_credits(self):
        for mode in ("title", "summary"):
            with self.subTest(mode=mode):
                recorded = []
                self.config.update(translation_mode=mode,
                                   translation_engine="googlefree")
                engine = self.engine(
                    base.SummaryClient(translation=self.translator(recorded)))
                meta = {"source": "javdb", "title": "示例作品",
                        "plot": "已有中文剧情简介。", "actors": ["吉沢明歩"],
                        "tags": ["中出し", "NTR"]}
                out = engine._prepare_meta(
                    meta, base.types.SimpleNamespace(files=()), "SSIS-001")
                self.assertEqual(out["actors"], ["吉沢明歩"])
                self.assertEqual(out["tags"], ["中出し", "NTR"])
                self.assertEqual(recorded, [])

    def test_short_actor_name_and_tag_translations_are_accepted(self):
        recorded = []
        mapping = dict(self.MAPPING, かえで=("枫", "ja"), Gカップ=("G杯", "ja"))

        def short_translator(text, kwargs):
            recorded.append((text, kwargs))
            translated, source = mapping[text]
            self.assertEqual(kwargs["source"], source)
            self.assertEqual(kwargs["target"], "zh-CN")
            return translated

        engine = self.both_engine(
            base.SummaryClient(translation=short_translator))
        meta = {"source": "javdb", "title": "示例作品",
                "plot": "已有中文剧情简介。",
                "actors": ["かえで", "吉沢明歩"],
                "tags": ["Gカップ", "NTR", "4K"]}
        out = engine._prepare_meta(
            meta, base.types.SimpleNamespace(files=()), "FC2-PPV-4925066")
        self.assertEqual(out["actors"], ["枫", "吉泽明步"])
        self.assertEqual(out["tags"], ["G杯", "NTR", "4K"])
        self.assertEqual({text for text, _kwargs in recorded},
                         {"かえで", "吉沢明歩", "Gカップ"})

    def test_refresh_retroactively_translates_and_updates_dashboard_fields(self):
        seed_engine, key, _lib = self.completed()
        self.seed_plot(seed_engine, key, "已有中文剧情简介，请保留。")
        self.seed_credits(seed_engine, key,
                          ["吉沢明歩", "Abella Danger", "演员甲"],
                          ["中出し", "Tokyo", "NTR", "4K"])
        recorded = []
        engine = self.both_engine(base.SummaryClient(translation=self.translator(recorded)))
        with patch.object(base.artwork, "actor_thumbs", return_value={}), \
             patch.object(base.artwork, "write_metadata_files") as writer:
            result = engine.refresh_summaries(keys=[key])
        self.assertTrue(result["success"])
        self.assertEqual((result["attempted"], result["updated"],
                          result["failed"], result["skipped"]), (1, 1, 0, 0))
        self.assertEqual(result["results"][0]["status"], "credits_localized")
        self.assertEqual(writer.call_count, 1)
        written = writer.call_args.args[2]
        self.assertEqual(written["plot"], "已有中文剧情简介，请保留。")
        self.assertEqual(written["actors"],
                         ["吉泽明步", "阿贝拉·丹吉尔", "演员甲"])
        self.assertEqual(written["tags"], ["内射", "东京", "NTR", "4K"])
        row = engine.store.snapshot()["items"][key]
        self.assertEqual(row["meta"]["actors"], written["actors"])
        self.assertEqual(row["meta"]["tags"], written["tags"])
        self.assertEqual(row["actors"], written["actors"])
        self.assertEqual(row["tags"], written["tags"])
        # 仅补全演员/标签时，不应把页面原有标题改回带番号前缀的 meta 标题。
        self.assertEqual(row["title"], "SSIS-001 示例作品")
        self.assertEqual(row["summary_enriched_at"], 10000)
        self.assertEqual(row["credits_localized_at"], 10000)
        self.assertEqual(row["credits_localize_status"], "localized")
        self.assertEqual(len(recorded), 4)
        self.assertEqual({text for text, _kwargs in recorded},
                         {"吉沢明歩", "Abella Danger", "中出し", "Tokyo"})

    def test_legacy_kanji_tags_are_localized_once(self):
        seed_engine, key, _lib = self.completed()
        self.seed_plot(seed_engine, key, "已有中文剧情简介，请保留。")
        self.seed_credits(seed_engine, key, [], ["独占配信", "剧情", "NTR"])
        # 模拟旧版本已经做过一轮仅外文脚本翻译，但当时跳过了纯日文汉字标签。
        def mark_legacy(state):
            state["items"][key]["credits_localized_at"] = 9990
            state["items"][key]["credits_localize_status"] = "localized"
            return True

        self.assertTrue(seed_engine.store.mutate(mark_legacy))
        recorded = []
        engine = self.both_engine(base.SummaryClient(translation=self.translator(recorded)))
        with patch.object(base.artwork, "actor_thumbs", return_value={}), \
             patch.object(base.artwork, "write_metadata_files") as writer:
            first = engine.refresh_summaries(keys=[key])
        self.assertTrue(first["success"])
        self.assertEqual((first["attempted"], first["updated"]), (1, 1))
        written = writer.call_args.args[2]
        self.assertEqual(written["tags"], ["独家发布", "剧情", "NTR"])
        row = engine.store.snapshot()["items"][key]
        self.assertEqual(row["tags"], written["tags"])
        self.assertEqual(row["credits_localize_revision"], 2)
        self.assertEqual({text for text, _kwargs in recorded},
                         {"独占配信", "剧情"})
        self.assertEqual(recorded[0][1]["source"], "auto")

        # 新版本已确认过中文标签，后续常规刷新不再重复请求翻译。
        recorded.clear()
        with patch.object(base.artwork, "actor_thumbs", return_value={}), \
             patch.object(base.artwork, "write_metadata_files") as writer:
            second = engine.refresh_summaries(keys=[key])
        self.assertEqual((second["updated"], second["skipped"]), (0, 1))
        self.assertEqual(second["results"][0]["status"], "already_chinese")
        self.assertEqual(recorded, [])
        writer.assert_not_called()

    def test_failed_credit_translation_keeps_text_and_retries_after_cooldown(self):
        seed_engine, key, _lib = self.completed()
        original = "已有中文剧情简介，请勿覆盖。"
        self.seed_plot(seed_engine, key, original)
        self.seed_credits(seed_engine, key, ["吉沢明歩"], ["中出し", "NTR"])
        client = base.SummaryClient(translation=RuntimeError("translator down"))
        engine = self.both_engine(client)
        with patch.object(base.artwork, "actor_thumbs", return_value={}), \
             patch.object(base.artwork, "write_metadata_files") as writer:
            first = engine.refresh_summaries(keys=[key])
            self.assertFalse(first["success"])
            self.assertEqual((first["updated"], first["failed"]), (0, 1))
            self.assertEqual(first["results"][0]["status"], "translation_failed")
            self.assertEqual(first["results"][0]["message"],
                             "演员/标签翻译失败，已保留原文")
            writer.assert_not_called()
            row = engine.store.snapshot()["items"][key]
            self.assertEqual(row["meta"]["plot"], original)
            self.assertEqual(row["meta"]["actors"], ["吉沢明歩"])
            self.assertEqual(row["meta"]["tags"], ["中出し", "NTR"])
            self.assertEqual(row["credits_localized_at"], 10000)
            self.assertEqual(row["credits_localize_status"], "translation_failed")
            calls_after_failure = len(client.translate_calls)
            self.assertEqual(calls_after_failure, 2)

            # Still cooling down: no extra provider requests.
            self.now += 60
            second = engine.refresh_summaries(keys=[key])
            self.assertEqual(second["updated"], 0)
            self.assertEqual(len(client.translate_calls), calls_after_failure)
            writer.assert_not_called()

            # After six hours the same engine retries instead of replaying
            # a cached failure, and still preserves the original metadata.
            self.now = 10000 + 6 * 3600 + 1
            third = engine.refresh_summaries(keys=[key])
            self.assertFalse(third["success"])
            self.assertEqual(third["failed"], 1)
            self.assertEqual(len(client.translate_calls), calls_after_failure * 2)
            self.assertEqual(engine.store.snapshot()["items"][key]["meta"]["actors"],
                             ["吉沢明歩"])
            writer.assert_not_called()


class CoverRefreshQuotaTest(_EngineFixture, unittest.TestCase):
    PRIMARY = b"\xff\xd8\xff\xe0" + b"official-primary" * 2
    BACKDROP = b"\xff\xd8\xff\xe0" + b"official-backdrop" * 2

    def test_non_metatube_rows_do_not_consume_cover_limit(self):
        self.completed("SSIS-001")
        self.completed("SSIS-002")
        seed_engine, third_key, _lib = self.completed("SSIS-003")
        # Mark the first two completed rows as non-MetaTube catalogue entries.
        def mark_non_metatube(state):
            for row in state["items"].values():
                if row.get("name") in ("SSIS-001", "SSIS-002"):
                    row["meta"]["source"] = "javdb"
            return True

        self.assertTrue(seed_engine.store.mutate(mark_non_metatube))
        client = base.OfficialClient(self.PRIMARY, self.BACKDROP)
        engine = self.engine(client)
        with patch.object(base.artwork, "place_metatube_cover",
                          return_value="primary") as place:
            result = engine.refresh_covers(limit=1)
        self.assertTrue(result["success"])
        self.assertEqual((result["attempted"], result["updated"],
                          result["skipped"], result["failed"],
                          result["total"]), (1, 1, 2, 0, 3))
        self.assertEqual([call[:3] for call in client.calls], [
            ("primary", "javbus", "abc123"),
            ("backdrop", "javbus", "abc123")])
        self.assertEqual(place.call_count, 1)
        self.assertEqual(place.call_args.args[1],
                         str(self.root / "library" / "SSIS-003"))

    def test_cover_limit_counts_only_actual_provider_requests(self):
        seed_engine, first_key, _lib = self.completed("SSIS-010")
        seed_engine, second_key, _lib = self.completed("SSIS-011")
        client = base.OfficialClient(self.PRIMARY, self.BACKDROP)
        engine = self.engine(client)
        with patch.object(base.artwork, "place_metatube_cover",
                          return_value="primary") as place:
            result = engine.refresh_covers(limit=1)
        self.assertTrue(result["success"])
        self.assertEqual((result["attempted"], result["updated"],
                          result["failed"], result["total"]), (1, 1, 0, 1))
        self.assertEqual(len(client.calls), 2)
        self.assertEqual(place.call_count, 1)

    def test_locally_rejected_row_does_not_consume_cover_limit(self):
        seed_engine, broken_key, _lib = self.completed("SSIS-020")

        def break_binding(state):
            row = state["items"][broken_key]
            row["binding_id"] = "legacy-removed"
            row["lib_dir"] = str(self.root / "former-library" / "SSIS-020")
            return True

        self.assertTrue(seed_engine.store.mutate(break_binding))
        seed_engine, valid_key, _lib = self.completed("SSIS-021")
        client = base.OfficialClient(self.PRIMARY, self.BACKDROP)
        engine = self.engine(client)
        with patch.object(base.artwork, "place_metatube_cover",
                          return_value="primary") as place:
            result = engine.refresh_covers(limit=1)
        self.assertFalse(result["success"])
        self.assertEqual((result["attempted"], result["updated"],
                          result["failed"], result["total"]), (1, 1, 1, 2))
        self.assertEqual(len(client.calls), 2)
        self.assertEqual(place.call_count, 1)
        self.assertEqual(place.call_args.args[1],
                         str(self.root / "library" / "SSIS-021"))


class MetatubeRateLimitIsolationTest(unittest.TestCase):
    def test_empty_cached_synopsis_with_throttled_sibling_is_not_no_source(self):
        req = tb.QueueRequester(
            tb.FakeResponse(payload={"data": [
                tb.search_item(), tb.search_item("JAV321", "dass00968")]}),
            tb.FakeResponse(payload={"data": tb.detail_item(summary="")}),
            tb.FakeResponse(status=429, payload={}),
        )
        with self.assertRaises(mt.MetatubeRateLimitError):
            tb.make_client(req, max_retries=0).lookup_cached("DASS-968")
        self.assertEqual(len(req.calls), 3)

    def test_markup_only_cached_synopsis_does_not_hide_sparse_real_plot(self):
        sparse = tb.detail_item(
            "JAV321", "dass00968", summary="<b>来自备用来源的真实剧情</b>",
            actors=[], genres=[], big_cover_url="", preview_images=[],
            runtime=0, maker="", series="", director="", label="", score=None)
        req = tb.QueueRequester(
            tb.FakeResponse(payload={"data": [
                tb.search_item(), tb.search_item("JAV321", "dass00968")]}),
            tb.FakeResponse(payload={"data": tb.detail_item(
                summary="<p> </p><script>track()</script>")}),
            tb.FakeResponse(payload={"data": sparse}),
        )
        result = tb.make_client(req, max_retries=0).lookup_cached("DASS-968")
        self.assertTrue(result.found)
        self.assertEqual(result.metadata["plot"],
                         "<b>来自备用来源的真实剧情</b>")
        # The raw provider text is retained for the engine to sanitise; the
        # higher-completeness candidate still supplies the other metadata.
        self.assertEqual(result.metadata["metatube_provider"], "JavBus")

    def test_lookup_continues_to_other_exact_candidate_after_detail_429(self):
        req = tb.QueueRequester(
            tb.FakeResponse(payload={"data": [
                tb.search_item(), tb.search_item("JAV321", "dass00968")]}),
            tb.FakeResponse(status=429, payload={}),
            tb.FakeResponse(payload={"data": tb.detail_item(
                "JAV321", "dass00968", summary="备用来源简介")}),
        )
        result = tb.make_client(req, max_retries=0).lookup("DASS-968")
        self.assertTrue(result.found)
        self.assertEqual(result.metadata["plot"], "备用来源简介")
        self.assertEqual(result.metadata["metatube_provider"], "JAV321")
        self.assertEqual(len(req.calls), 3)
        self.assertEqual(req.calls[1][2]["params"], {"lazy": "false"})

    def test_cached_lookup_continues_to_other_exact_candidate_after_detail_429(self):
        req = tb.QueueRequester(
            tb.FakeResponse(payload={"data": [
                tb.search_item(), tb.search_item("JAV321", "dass00968")]}),
            tb.FakeResponse(status=429, payload={}),
            tb.FakeResponse(payload={"data": tb.detail_item(
                "JAV321", "dass00968", summary="缓存备用来源简介")}),
        )
        result = tb.make_client(req, max_retries=0).lookup_cached("DASS-968")
        self.assertTrue(result.found)
        self.assertEqual(result.metadata["plot"], "缓存备用来源简介")
        self.assertEqual(result.metadata["metatube_provider"], "JAV321")
        self.assertEqual(len(req.calls), 3)
        self.assertEqual(req.calls[1][2]["params"], {"lazy": "true"})

    def test_all_detail_candidates_throttled_still_raise_rate_limit(self):
        for method in ("lookup", "lookup_cached"):
            with self.subTest(method=method):
                req = tb.QueueRequester(
                    tb.FakeResponse(payload={"data": [
                        tb.search_item(),
                        tb.search_item("JAV321", "dass00968")]}),
                    tb.FakeResponse(status=429, payload={}),
                    tb.FakeResponse(status=429, payload={}),
                )
                client = tb.make_client(req, max_retries=0)
                with self.assertRaises(mt.MetatubeRateLimitError):
                    getattr(client, method)("DASS-968")
                self.assertEqual(len(req.calls), 3)


if __name__ == "__main__":
    unittest.main()
