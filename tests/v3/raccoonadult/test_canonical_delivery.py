# -*- coding: utf-8 -*-
"""规范交付文件：一份主海报、一份横版背景图、每视频一份 NFO。"""
import io
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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

    def test_canonical_images_do_not_share_inode_with_removed_aliases(self):
        first = os.path.join(self.lib, "ABC-123 - 版本1")
        second = os.path.join(self.lib, "ABC-123 - 版本2")
        poster = jpg((100, 150))
        backdrop = jpg((320, 180))
        save(first + "-poster.jpg", poster)
        save(first + ".jpg", backdrop)
        poster_path = os.path.join(self.lib, "poster.jpg")
        backdrop_path = os.path.join(self.lib, "backdrop.jpg")
        for source, canonical_path, alias in (
            (first + "-poster.jpg", poster_path, "folder.jpg"),
            (first + ".jpg", backdrop_path, "fanart.jpg"),
        ):
            os.link(source, canonical_path)
            os.link(source, os.path.join(self.lib, alias))
        # Keep one link to each old inode outside the managed aliases.  It
        # stands in for a watching plugin that still knows the old inode.
        old_poster = os.path.join(self.lib, "old-poster-inode.jpg")
        old_backdrop = os.path.join(self.lib, "old-backdrop-inode.jpg")
        os.link(first + "-poster.jpg", old_poster)
        os.link(first + ".jpg", old_backdrop)
        old_poster_inode = os.stat(poster_path).st_ino
        old_backdrop_inode = os.stat(backdrop_path).st_ino

        result = canonical.canonicalize_work_assets(
            self.lib, [first, second], self.root)

        self.assertTrue(result["poster"])
        self.assertTrue(result["backdrop"])
        self.assertNotEqual(os.stat(poster_path).st_ino, old_poster_inode)
        self.assertNotEqual(os.stat(backdrop_path).st_ino, old_backdrop_inode)
        self.assertEqual(os.stat(poster_path).st_nlink, 1)
        self.assertEqual(os.stat(backdrop_path).st_nlink, 1)
        for alias in (first + "-poster.jpg", first + ".jpg",
                      os.path.join(self.lib, "folder.jpg"),
                      os.path.join(self.lib, "fanart.jpg")):
            self.assertFalse(os.path.lexists(alias), alias)
        # A watcher cleaning up the retired inode must not erase what remains
        # published under poster.jpg/backdrop.jpg.
        os.unlink(old_poster)
        os.unlink(old_backdrop)
        self.assertEqual(Path(poster_path).read_bytes(), poster)
        self.assertEqual(Path(backdrop_path).read_bytes(), backdrop)

    def test_shared_alias_is_kept_when_canonical_image_cannot_be_detached(self):
        stem = os.path.join(self.lib, "ABC-123 - 版本1")
        save(stem + "-poster.jpg", jpg((100, 150)))
        poster_path = os.path.join(self.lib, "poster.jpg")
        folder_alias = os.path.join(self.lib, "folder.jpg")
        os.link(stem + "-poster.jpg", poster_path)
        os.link(stem + "-poster.jpg", folder_alias)
        with patch.object(canonical, "atomic_write_bytes",
                          side_effect=OSError("disk full")):
            result = canonical.canonicalize_work_assets(
                self.lib, [stem], self.root)
        self.assertTrue(result["poster"])
        self.assertTrue(os.path.isfile(poster_path))
        self.assertTrue(os.path.samefile(poster_path, folder_alias))
        self.assertTrue(os.path.samefile(poster_path, stem + "-poster.jpg"))


if __name__ == "__main__":
    unittest.main()
