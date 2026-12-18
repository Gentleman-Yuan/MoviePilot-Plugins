# -*- coding: utf-8 -*-
"""Offline tests for synopsis sanitising and translation chunking."""
from pathlib import Path
import re
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parents[3]
PLUGIN_DIR = ROOT / "plugins.v3" / "raccoonadult"
if "raccoonadult" not in sys.modules:
    pkg = types.ModuleType("raccoonadult")
    pkg.__path__ = [str(PLUGIN_DIR)]
    sys.modules["raccoonadult"] = pkg

from raccoonadult.summary import clean_plot, needs_translation, split_for_translation


class SummaryTextTest(unittest.TestCase):
    def test_language_detection(self):
        self.assertFalse(needs_translation("这是一段中文简介，介绍作品内容。"))
        self.assertFalse(needs_translation("中字剧情介绍"))
        self.assertFalse(needs_translation(
            "已完成中文翻译・保留作品原名・添加可选内容。"))
        self.assertFalse(needs_translation(
            "中文标题——可选的说明。"))
        self.assertTrue(needs_translation("中文里仍有完整日文：これは紹介です。"))
        self.assertTrue(needs_translation("これは日本語の紹介文です。"))
        self.assertTrue(needs_translation("한국어 소개 문장입니다."))
        self.assertTrue(needs_translation("Plot text"))
        self.assertFalse(needs_translation("2026"))
        self.assertFalse(needs_translation(""))

    def test_clean_plot_removes_storefront_and_executable_markup(self):
        raw = (
            "<p>第一段：真正的剧情简介 &amp; 人物。</p>\n"
            "<script>alert('x')</script>\n"
            "<!-- hidden -->\n"
            "<% window.template = 'x' %>\n"
            "window['app'] = {cart: true}\n"
            "AbCdEfGhIjKlMnOp123456==\n"
            "----------\n"
            "Repeated line\n"
            "Repeated line\n"
            "<p>第二段结束。<br/>再见</p>\n"
            "商品名\n"
            "評価 4.5\n"
            "1280 ptあと3個カートに入れる\n"
            "<script>跟踪脚本</script>\n"
        )
        cleaned = clean_plot(raw)
        self.assertIn("第一段：真正的剧情简介 & 人物。", cleaned)
        self.assertIn("Repeated line", cleaned)
        self.assertEqual(cleaned.count("Repeated line"), 1)
        self.assertIn("第二段结束。", cleaned)
        self.assertIn("再见", cleaned)
        for bad in ("alert", "hidden", "window", "AbCd", "商品名", "評価",
                    "pt", "カート", "跟踪脚本", "----------"):
            self.assertNotIn(bad, cleaned)
        self.assertNotIn("<p>", cleaned)

    def test_clean_plot_handles_non_text_without_throwing(self):
        for value in (None, 123, [], {}, True):
            self.assertEqual(clean_plot(value), "")
        self.assertEqual(clean_plot("   \n\n  "), "")

    def test_cart_does_not_eat_short_synopsis(self):
        cart = "1200 ptカートに入れる"
        self.assertEqual(clean_plot("这是唯一一行剧情简介。\n" + cart),
                         "这是唯一一行剧情简介。")
        self.assertEqual(clean_plot("第一行剧情。\n第二行剧情。\n" + cart),
                         "第一行剧情。\n第二行剧情。")
        self.assertEqual(
            clean_plot("第一行剧情。\n第二行剧情。\n第三行剧情。\n" + cart
                       + "\n商品标题\n5.0"),
            "第一行剧情。\n第二行剧情。\n第三行剧情。")

    def test_long_text_is_split_at_sentence_or_hard_limit_without_loss(self):
        text = "。".join(f"第{i:03d}句简短介绍" for i in range(120)) + "。"
        parts = split_for_translation(text, max_chars=180)
        self.assertGreater(len(parts), 1)
        self.assertTrue(all(0 < len(part) <= 180 for part in parts))
        self.assertEqual(re.sub(r"\s+", "", "".join(parts)),
                         re.sub(r"\s+", "", text))
        long_one = "あ" * 731
        parts = split_for_translation(long_one, max_chars=700)
        self.assertEqual([len(part) for part in parts], [700, 31])
        self.assertEqual("".join(parts), long_one)
        self.assertEqual(split_for_translation(""), [])

    def test_short_single_chunk_and_limit_floor(self):
        self.assertEqual(split_for_translation("简介文字"), ["简介文字"])
        parts = split_for_translation("x" * 130, max_chars=1)
        self.assertEqual([len(part) for part in parts], [100, 30])


if __name__ == "__main__":
    unittest.main()
