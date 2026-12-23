# -*- coding: utf-8 -*-
"""规范交付文件：一份主海报、一份横版背景图、每视频一份 NFO。"""
import io
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
PLUGIN = ROOT / "plugins.v3" / "raccoonadult"
if str(PLUGIN) not in sys.path:
    sys.path.insert(0, str(PLUGIN))
import artwork
import artwork_canonical as canonical
import naming


def jpg(size, color=(40, 120, 160)):
    b = io.BytesIO()
    Image.new("RGB", size, color).save(b, "JPEG")
    return b.getvalue()


def save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


class CanonicalDeliveryTest(unittest.TestCase):
    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="raccoon-canonical-"))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.lib = os.path.join(self.root, "ABC-123")
        os.makedirs(self.lib)

    def test_nfo_has_single_plot_and_summary_without_outline_or_empty_fields(self):
        meta = {"title_zh": "标题", "plot": "完整简介", "actors": ["甲"], "score": "", "source": "metatube", "metatube_id": "JavBus:ABC-123"}
        xml = naming.serialize_nfo(meta, "ABC-123")
        self.assertEqual(xml.count("<plot>"), 1)
        self.assertEqual(xml.count("<summary>"), 1)
        self.assertEqual(xml.count("完整简介"), 2)
        self.assertNotIn("outline", xml.lower())
        self.assertNotIn("<score></score>", xml)

    def test_movie_only_has_same_name_nfo(self):
        stem = os.path.join(self.lib, "ABC-123")
        meta = {"title": "标题", "plot": "简介", "actors": ["甲"], "source": "metatube", "metatube_id": "JavBus:ABC-123"}
        written = artwork.write_metadata_files(self.lib, [stem], meta, "ABC-123", None, root=self.root, profile="emby")
        self.assertEqual(written, [stem + ".nfo"])
        self.assertFalse(os.path.lexists(os.path.join(self.lib, "movie.nfo")))

    def test_multi_video_is_series_with_episode_nfos_and_shared_art(self):
        a, b = os.path.join(self.lib, "ABC-123 S01E01"), os.path.join(self.lib, "ABC-123 S01E02")
        save(a + "-poster.jpg", jpg((100, 150)))
        save(a + ".jpg", jpg((320, 180)))
        save(b + "-poster.jpg", jpg((100, 150), (180, 80, 40)))
        meta = {"title": "标题", "plot": "简介", "actors": ["甲"], "source": "metatube", "metatube_id": "JavBus:ABC-123"}
        written = artwork.write_metadata_files(self.lib, [a, b], meta, "ABC-123", None, root=self.root, profile="emby")
        self.assertIn(os.path.join(self.lib, "tvshow.nfo"), written)
        self.assertIn(a + ".nfo", written)
        self.assertIn(b + ".nfo", written)
        self.assertTrue(os.path.isfile(os.path.join(self.lib, "poster.jpg")))
        self.assertTrue(os.path.isfile(os.path.join(self.lib, "backdrop.jpg")))
        for old in ("folder.jpg", "fanart.jpg", "movie.nfo", a + "-poster.jpg", a + ".jpg", b + "-poster.jpg"):
            self.assertFalse(os.path.lexists(old), old)

    def test_portrait_poster_and_landscape_backdrop_only_no_fake_backdrop(self):
        stem = os.path.join(self.lib, "ABC-123")
        save(stem + "-poster.jpg", jpg((100, 150)))
        result = canonical.canonicalize_work_assets(self.lib, [stem], self.root)
        self.assertTrue(result["poster"])
        self.assertFalse(result["backdrop"])
        self.assertFalse(os.path.lexists(os.path.join(self.lib, "backdrop.jpg")))

    def test_landscape_primary_is_kept_as_the_one_poster_and_can_be_backdrop(self):
        stem = os.path.join(self.lib, "ABC-123")
        save(stem + ".jpg", jpg((320, 180)))
        result = canonical.canonicalize_work_assets(self.lib, [stem], self.root)
        self.assertTrue(result["poster"])
        self.assertTrue(result["backdrop"])
        self.assertTrue(os.path.isfile(os.path.join(self.lib, "poster.jpg")))
        self.assertFalse(os.path.lexists(stem + ".jpg"))

    def test_video_and_unknown_files_are_never_deleted(self):
        stem = os.path.join(self.lib, "ABC-123")
        save(stem + ".mp4", b"video")
        save(os.path.join(self.lib, "notes.txt"), b"mine")
        save(stem + "-poster.jpg", jpg((100, 150)))
        canonical.canonicalize_work_assets(self.lib, [stem], self.root)
        self.assertTrue(os.path.isfile(stem + ".mp4"))
        self.assertTrue(os.path.isfile(os.path.join(self.lib, "notes.txt")))


if __name__ == "__main__":
    unittest.main()
