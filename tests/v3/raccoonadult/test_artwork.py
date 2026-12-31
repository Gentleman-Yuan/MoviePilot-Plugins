# -*- coding: utf-8 -*-
"""Offline unit tests for the standalone MetaTube-only artwork module."""
import errno
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

ROOT = Path(__file__).resolve().parents[3]
PLUGIN_DIR = ROOT / "plugins.v3" / "raccoonadult"
if str(PLUGIN_DIR) not in sys.path:
    sys.path.insert(0, str(PLUGIN_DIR))

import artwork  # noqa: E402


def jpeg_bytes(size=(320, 180), color=(100, 120, 140)):
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, "JPEG", quality=90)
    return buffer.getvalue()


class TempDirCase(unittest.TestCase):
    def setUp(self):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="artwork-test-"))
        self.addCleanup(shutil.rmtree, self.root, True)

    def make_lib(self, folder="ABC-123"):
        lib_dir = os.path.join(self.root, folder)
        os.makedirs(lib_dir, exist_ok=True)
        return lib_dir


class ImportTest(unittest.TestCase):
    def test_module_imports_with_stdlib_logging_only(self):
        self.assertEqual(artwork.logger.name, "artwork")
        # Other test modules stub app.sdk.logging into this process, so check the
        # import in a clean interpreter instead of depending on test order.
        code = (
            "import sys; sys.path.insert(0, %r); import artwork; "
            "assert 'app.sdk.logging' not in sys.modules, 'artwork pulled host logging'"
        ) % str(PLUGIN_DIR)
        proc = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)


class FetchCoverTest(unittest.TestCase):
    def test_uses_pinned_safe_fetch_and_retries_network_once(self):
        calls = []

        def fake(url, requester, **kwargs):
            calls.append((url, requester, kwargs))
            if len(calls) == 1:
                raise artwork.CoverFetchError("temporary reset")
            return b"image-bytes"

        sentinel = object()
        with mock.patch.object(artwork, "safe_fetch_cover", side_effect=fake):
            result = artwork.fetch_cover("https://pics.dmm.co.jp/a.jpg", sentinel)
        self.assertEqual(result, b"image-bytes")
        self.assertEqual(len(calls), 2)
        for url, requester, kwargs in calls:
            self.assertEqual(url, "https://pics.dmm.co.jp/a.jpg")
            self.assertIs(requester, sentinel)
            self.assertEqual(kwargs["transport"], "pinned")
            self.assertIs(kwargs["allow_fake_ip"], True)
            self.assertIsNone(kwargs["proxies"])

    def test_origin_status_is_not_retried(self):
        calls = []

        def fake(*args, **kwargs):
            calls.append(1)
            raise artwork.CoverFetchError("origin 404", status=404)

        with mock.patch.object(artwork, "safe_fetch_cover", side_effect=fake):
            with self.assertRaises(artwork.CoverFetchError):
                artwork.fetch_cover("https://pics.dmm.co.jp/a.jpg", None)
        self.assertEqual(len(calls), 1)


class PlaceMetatubeCoverTest(TempDirCase):
    def test_prefetched_cover_bytes_skips_second_download(self):
        lib_dir = self.make_lib()
        stem = os.path.join(lib_dir, "ABC-123")
        cover = jpeg_bytes((800, 438), (70, 90, 110))
        with mock.patch.object(artwork, "fetch_cover") as fetch, \
                mock.patch.object(artwork, "_official_cover_poster",
                                  return_value=(cover, "original")) as post:
            source = artwork.place_metatube_cover(
                None, lib_dir, [stem], self.root, "feiniu",
                cover_url="https://pics.dmm.co.jp/a.jpg",
                cover_bytes=cover, code="ABC-123")
        self.assertEqual(source, "original")
        fetch.assert_not_called()
        post.assert_called_once_with(cover, "ABC-123")
        with open(stem + "-poster.jpg", "rb") as fh:
            self.assertEqual(fh.read(), cover)

    def test_emby_writes_stems_and_aliases_from_metatube_url_only(self):
        lib_dir = self.make_lib()
        stem1 = os.path.join(lib_dir, "ABC-123")
        stem2 = os.path.join(lib_dir, "ABC-123-2")
        cover = jpeg_bytes((800, 438), (70, 90, 110))
        poster = jpeg_bytes((300, 430), (200, 180, 170))
        requester = object()
        with mock.patch.object(artwork, "fetch_cover", return_value=cover) as fetch, \
                mock.patch.object(artwork, "detect_faces",
                                  return_value=[]) as faces, \
                mock.patch.object(artwork, "proportion_poster") as proportion:
            source = artwork.place_metatube_cover(
                requester, lib_dir, [stem1, stem2], self.root, "emby",
                cover_url="https://pics.dmm.co.jp/digital/video/abc.jpg",
                previews=["https://pics.dmm.co.jp/never-used.jpg"],
                code="ABC-123", name="ABC-123")
        self.assertEqual(source, "original")
        faces.assert_called_once_with(cover)
        proportion.assert_not_called()
        fetch.assert_called_once_with(
            "https://pics.dmm.co.jp/digital/video/abc.jpg", requester)
        # Both stems get poster + jacket; later stems are hard links.
        # Under Emby every stem's Feiniu-named jacket is renamed to its
        # same-name fanart alias, so it is checked through the aliases below.
        for stem in (stem1, stem2):
            with open(stem + "-poster.jpg", "rb") as fh:
                self.assertEqual(fh.read(), cover)
        with open(stem2 + "-fanart.jpg", "rb") as fh:
            self.assertEqual(fh.read(), cover)
        self.assertEqual(os.stat(stem1 + "-poster.jpg").st_ino,
                         os.stat(stem2 + "-poster.jpg").st_ino)
        # Emby aliases; first stem's Feiniu-named jacket is renamed away.
        for alias in ("poster.jpg", "folder.jpg"):
            path = os.path.join(lib_dir, alias)
            self.assertTrue(os.path.isfile(path))
            self.assertEqual(os.stat(path).st_ino,
                             os.stat(stem1 + "-poster.jpg").st_ino)
        for alias in ("backdrop.jpg", "ABC-123-fanart.jpg"):
            path = os.path.join(lib_dir, alias)
            self.assertTrue(os.path.isfile(path))
            with open(path, "rb") as fh:
                self.assertEqual(fh.read(), cover)
        self.assertFalse(os.path.lexists(stem1 + ".jpg"))
        self.assertFalse(os.path.lexists(stem2 + ".jpg"))
        self.assertEqual(os.stat(stem2 + "-fanart.jpg").st_ino,
                         os.stat(stem1 + "-fanart.jpg").st_ino)

    def test_feiniu_keeps_stem_names_and_cleans_legacy_folder_jpg(self):
        lib_dir = self.make_lib()
        stem = os.path.join(lib_dir, "ABC-123")
        with open(os.path.join(lib_dir, "folder.jpg"), "wb") as fh:
            fh.write(b"stale-folder-cover")
        cover = jpeg_bytes((800, 438))
        poster = jpeg_bytes((300, 430), (10, 20, 30))
        with mock.patch.object(artwork, "fetch_cover", return_value=cover), \
                mock.patch.object(artwork, "detect_faces",
                                  return_value=[]) as faces, \
                mock.patch.object(artwork, "proportion_poster") as proportion:
            source = artwork.place_metatube_cover(
                None, lib_dir, [stem], self.root, "feiniu",
                cover_url="https://pics.dmm.co.jp/a.jpg", code="ABC-123")
        self.assertEqual(source, "original")
        faces.assert_called_once_with(cover)
        proportion.assert_not_called()
        with open(stem + "-poster.jpg", "rb") as fh:
            self.assertEqual(fh.read(), cover)
        self.assertTrue(os.path.isfile(stem + ".jpg"))
        self.assertFalse(os.path.lexists(os.path.join(lib_dir, "folder.jpg")))
        for alias in ("poster.jpg", "backdrop.jpg", "ABC-123-fanart.jpg"):
            self.assertFalse(os.path.lexists(os.path.join(lib_dir, alias)))

    def test_existing_cover_is_not_overwritten(self):
        lib_dir = self.make_lib()
        stem = os.path.join(lib_dir, "ABC-123")
        poster_target = stem + "-poster.jpg"
        with open(poster_target, "wb") as fh:
            fh.write(b"keep-existing-poster")
        cover = jpeg_bytes((800, 438))
        poster = jpeg_bytes((300, 430), (1, 2, 3))
        with mock.patch.object(artwork, "fetch_cover", return_value=cover), \
                mock.patch.object(artwork, "detect_faces", return_value=None), \
                mock.patch.object(artwork, "proportion_poster",
                                  return_value=(poster, {"reason": "ok"})):
            source = artwork.place_metatube_cover(
                None, lib_dir, [stem], self.root, "feiniu",
                cover_url="https://pics.dmm.co.jp/a.jpg")
        # 主海报已经存在且本次没有改写；只补了背景图，不能把旧主海报
        # 误报为本次新写入的官方原图。
        self.assertEqual(source, None)
        with open(poster_target, "rb") as fh:
            self.assertEqual(fh.read(), b"keep-existing-poster")
        with open(stem + ".jpg", "rb") as fh:
            self.assertEqual(fh.read(), cover)

    def test_official_primary_refresh_overwrites_jacket_and_fixes_emby_aliases(self):
        lib_dir = self.make_lib()
        stems = [os.path.join(lib_dir, "ABF-364"),
                 os.path.join(lib_dir, "ABF-364-2")]
        old_poster = jpeg_bytes((600, 700), (10, 10, 10))
        old_jacket = jpeg_bytes((1200, 700), (40, 40, 40))
        primary = jpeg_bytes((358, 538), (200, 160, 150))
        backdrop = jpeg_bytes((960, 540), (20, 30, 50))
        for stem in stems:
            with open(stem + "-poster.jpg", "wb") as fh:
                fh.write(old_poster)
            with open(stem + ".jpg", "wb") as fh:
                fh.write(old_jacket)
        for alias in ("poster.jpg", "folder.jpg", "backdrop.jpg"):
            with open(os.path.join(lib_dir, alias), "wb") as fh:
                fh.write(old_jacket)
        with mock.patch.object(artwork, "fetch_cover") as fetch, \
                mock.patch.object(artwork, "detect_faces") as faces, \
                mock.patch.object(artwork, "proportion_poster") as proportion:
            source = artwork.place_metatube_cover(
                object(), lib_dir, stems, self.root, "emby",
                cover_url="https://pics.dmm.co.jp/wrong-wide-jacket.jpg",
                cover_override=primary, backdrop_override=backdrop,
                refresh_existing=True)
        self.assertEqual(source, "primary")
        fetch.assert_not_called()
        faces.assert_not_called()
        proportion.assert_not_called()
        for stem in stems:
            with open(stem + "-poster.jpg", "rb") as fh:
                self.assertEqual(fh.read(), primary)
            with open(stem + "-fanart.jpg", "rb") as fh:
                self.assertEqual(fh.read(), backdrop)
            self.assertFalse(os.path.lexists(stem + ".jpg"))
        for alias in ("poster.jpg", "folder.jpg"):
            path = os.path.join(lib_dir, alias)
            self.assertEqual(os.stat(path).st_ino,
                             os.stat(stems[0] + "-poster.jpg").st_ino)
        self.assertEqual(os.stat(os.path.join(lib_dir, "backdrop.jpg")).st_ino,
                         os.stat(stems[0] + "-fanart.jpg").st_ino)

    def test_refresh_keeps_existing_art_when_only_primary_is_available(self):
        lib_dir = self.make_lib()
        stem = os.path.join(lib_dir, "SNOS-334")
        old = jpeg_bytes((800, 450), (70, 80, 90))
        with open(stem + "-poster.jpg", "wb") as fh:
            fh.write(old)
        with open(stem + ".jpg", "wb") as fh:
            fh.write(old)
        primary = jpeg_bytes((360, 540), (190, 180, 160))
        source = artwork.place_metatube_cover(
            None, lib_dir, [stem], self.root, "emby", cover_url=None,
            cover_override=primary, backdrop_override=None,
            refresh_existing=True)
        self.assertEqual(source, "primary")
        with open(stem + "-poster.jpg", "rb") as fh:
            self.assertEqual(fh.read(), primary)
        # The old landscape still is not destroyed, but no longer occupies
        # Emby's same-name Primary slot.
        with open(stem + "-fanart.jpg", "rb") as fh:
            self.assertEqual(fh.read(), old)
        self.assertFalse(os.path.lexists(stem + ".jpg"))

    def test_legacy_folder_cleanup_never_unlinks_live_name(self):
        lib_dir = self.make_lib()
        stem = os.path.join(lib_dir, "ABC-123")
        live = stem + ".jpg"
        legacy = os.path.join(lib_dir, "folder.jpg")
        with open(live, "wb") as fh:
            fh.write(b"live-art")
        os.link(live, legacy)
        unlinked = []
        real_unlink = os.unlink

        def record_unlink(path, *args, **kwargs):
            unlinked.append(path)
            return real_unlink(path, *args, **kwargs)

        with mock.patch.object(artwork.os, "unlink",
                               side_effect=record_unlink):
            artwork._cleanup_feiniu_folder(lib_dir, self.root, "feiniu")
        self.assertFalse(os.path.lexists(legacy))
        self.assertTrue(os.path.isfile(live))
        with open(live, "rb") as fh:
            self.assertEqual(fh.read(), b"live-art")
        self.assertEqual(len(unlinked), 1)
        self.assertNotEqual(unlinked[0], legacy)
        self.assertTrue(
            os.path.basename(unlinked[0]).startswith(".raccoon-unlink-"))
        self.assertEqual(
            [name for name in os.listdir(lib_dir)
             if name.startswith(".raccoon-unlink-")], [])

    def test_preview_refresh_replaces_existing_fallback_art(self):
        lib_dir = self.make_lib()
        stem = os.path.join(lib_dir, "ABC-123")
        with open(stem + "-poster.jpg", "wb") as fh:
            fh.write(b"old-poster")
        with open(stem + ".jpg", "wb") as fh:
            fh.write(b"old-jacket")
        for alias in ("poster.jpg", "folder.jpg"):
            with open(os.path.join(lib_dir, alias), "wb") as fh:
                fh.write(b"old-alias")
        preview = jpeg_bytes((640, 480), (150, 140, 130))
        with mock.patch.object(
                artwork, "_preview_poster",
                return_value=(preview, "original-preview", {})) as pick:
            source = artwork.place_preview_poster(
                None, lib_dir, [stem], self.root, "emby",
                previews=["https://example.invalid/preview.jpg"],
                refresh_existing=True)
        self.assertEqual(source, "original-preview")
        pick.assert_called_once()
        with open(stem + "-poster.jpg", "rb") as fh:
            self.assertEqual(fh.read(), preview)
        self.assertFalse(os.path.lexists(stem + ".jpg"))
        for alias in ("poster.jpg", "folder.jpg"):
            path = os.path.join(lib_dir, alias)
            with open(path, "rb") as fh:
                self.assertEqual(fh.read(), preview)
            self.assertEqual(os.stat(path).st_ino,
                             os.stat(stem + "-poster.jpg").st_ino)

    def test_generated_special_never_anchors_emby_folder_cover_even_when_listed_first(self):
        lib_dir = self.make_lib("FC2-PPV-4818123")
        special = os.path.join(lib_dir, "FC2-PPV-4818123 - 特典1")
        main = os.path.join(lib_dir, "FC2-PPV-4818123 - 版本1")
        primary = jpeg_bytes((360, 540), (200, 160, 150))
        backdrop = jpeg_bytes((960, 540), (20, 30, 50))
        source = artwork.place_metatube_cover(
            object(), lib_dir, [special, main], self.root, "emby",
            cover_url="https://example.invalid/cover.jpg",
            cover_override=primary, backdrop_override=backdrop)
        self.assertEqual(source, "primary")
        self.assertEqual(artwork.primary_version_stem([special, main]), main)
        for stem in (special, main):
            with open(stem + "-poster.jpg", "rb") as fh:
                self.assertEqual(fh.read(), primary)
            with open(stem + "-fanart.jpg", "rb") as fh:
                self.assertEqual(fh.read(), backdrop)
            self.assertFalse(os.path.lexists(stem + ".jpg"))
        for alias in ("poster.jpg", "folder.jpg"):
            self.assertEqual(os.stat(os.path.join(lib_dir, alias)).st_ino,
                             os.stat(main + "-poster.jpg").st_ino)
        self.assertEqual(os.stat(os.path.join(lib_dir, "backdrop.jpg")).st_ino,
                         os.stat(main + "-fanart.jpg").st_ino)

    def test_existing_special_backdrop_is_replaced_when_main_has_no_jacket(self):
        lib_dir = self.make_lib("FC2-PPV-4818123")
        special = os.path.join(lib_dir, "FC2-PPV-4818123 - 特典1")
        main = os.path.join(lib_dir, "FC2-PPV-4818123 - 版本1")
        poster = jpeg_bytes((360, 540), (200, 160, 150))
        fanart = jpeg_bytes((960, 540), (20, 30, 50))
        for stem in (special, main):
            Path(stem + "-poster.jpg").write_bytes(poster)
            Path(stem + "-fanart.jpg").write_bytes(fanart)
        for alias, source in (("poster.jpg", special + "-poster.jpg"),
                              ("folder.jpg", special + "-poster.jpg"),
                              ("backdrop.jpg", special + "-fanart.jpg")):
            os.link(source, os.path.join(lib_dir, alias))
        artwork._alias_emby_images(lib_dir, main, self.root, "emby")
        for alias in ("poster.jpg", "folder.jpg"):
            self.assertEqual(os.stat(os.path.join(lib_dir, alias)).st_ino,
                             os.stat(main + "-poster.jpg").st_ino)
        self.assertEqual(os.stat(os.path.join(lib_dir, "backdrop.jpg")).st_ino,
                         os.stat(main + "-fanart.jpg").st_ino)

    def test_alias_replace_failure_keeps_old_alias_and_cleans_temp(self):
        lib_dir = self.make_lib()
        stem = os.path.join(lib_dir, "ABC-123")
        with open(stem + "-poster.jpg", "wb") as fh:
            fh.write(b"new-poster")
        with open(stem + ".jpg", "wb") as fh:
            fh.write(b"new-jacket")
        poster_alias = os.path.join(lib_dir, "poster.jpg")
        folder_alias = os.path.join(lib_dir, "folder.jpg")
        for target in (poster_alias, folder_alias):
            with open(target, "wb") as fh:
                fh.write(b"old-alias")
        real_replace = os.replace

        def fail_poster_replace(src, dst, *args, **kwargs):
            if dst == poster_alias:
                raise OSError(errno.ENOSPC, "full")
            return real_replace(src, dst, *args, **kwargs)

        with mock.patch.object(
                artwork.os, "replace", side_effect=fail_poster_replace):
            with self.assertRaises(OSError) as caught:
                artwork._alias_emby_images(lib_dir, stem, self.root, "emby")
        self.assertEqual(caught.exception.errno, errno.ENOSPC)
        for target in (poster_alias, folder_alias):
            with open(target, "rb") as fh:
                self.assertEqual(fh.read(), b"old-alias")
        with open(stem + ".jpg", "rb") as fh:
            self.assertEqual(fh.read(), b"new-jacket")
        self.assertEqual(
            [name for name in os.listdir(lib_dir)
             if name.startswith(".raccoon-link-")], [])

    def test_refresh_refuses_non_regular_poster_target(self):
        lib_dir = self.make_lib()
        stem = os.path.join(lib_dir, "ABF-364")
        outside = os.path.join(self.root, "keep-me")
        with open(outside, "wb") as fh:
            fh.write(b"untouched")
        os.symlink(outside, stem + "-poster.jpg")
        primary = jpeg_bytes((358, 538), (200, 160, 150))
        with self.assertRaises(artwork.SafetyError):
            artwork.place_metatube_cover(
                None, lib_dir, [stem], self.root, "emby", cover_url=None,
                cover_override=primary, refresh_existing=True)
        with open(outside, "rb") as fh:
            self.assertEqual(fh.read(), b"untouched")

    def test_download_failure_returns_none_without_writing(self):
        lib_dir = self.make_lib()
        stem = os.path.join(lib_dir, "ABC-123")
        with mock.patch.object(artwork, "fetch_cover",
                               side_effect=artwork.CoverFetchError("down")):
            result = artwork.place_metatube_cover(
                None, lib_dir, [stem], self.root, "feiniu",
                cover_url="https://pics.dmm.co.jp/a.jpg")
        self.assertIsNone(result)
        self.assertEqual(os.listdir(lib_dir), [])

    def test_missing_cover_url_does_not_fetch(self):
        lib_dir = self.make_lib()
        with mock.patch.object(artwork, "fetch_cover") as fetch:
            self.assertIsNone(artwork.place_metatube_cover(
                None, lib_dir, [os.path.join(lib_dir, "x")], self.root,
                "feiniu", cover_url=None, previews=["https://pics.dmm.co.jp/p.jpg"]))
        fetch.assert_not_called()

    def test_faceless_cover_is_kept_as_official_artwork(self):
        lib_dir = self.make_lib()
        stem = os.path.join(lib_dir, "FC2-PPV-123")
        cover = jpeg_bytes((800, 438), (20, 20, 20))
        calls = []

        def fetch(url, requester):
            calls.append(url)
            return cover

        with mock.patch.object(artwork, "fetch_cover", side_effect=fetch), \
                mock.patch.object(artwork, "detect_faces",
                                  return_value=[]) as faces, \
                mock.patch.object(artwork, "proportion_poster") as proportion, \
                mock.patch.object(artwork, "build_poster_detail") as detail:
            source = artwork.place_metatube_cover(
                None, lib_dir, [stem], self.root, "feiniu",
                cover_url="https://pics.dmm.co.jp/cover.jpg",
                previews=["https://pics.dmm.co.jp/p1.jpg",
                          "https://pics.dmm.co.jp/p2.jpg"],
                code="FC2-PPV-123")
        self.assertEqual(source, "original")
        self.assertEqual(calls, ["https://pics.dmm.co.jp/cover.jpg"])
        faces.assert_called_once_with(cover)
        proportion.assert_not_called()
        detail.assert_not_called()
        for suffix in ("-poster.jpg", ".jpg"):
            with open(stem + suffix, "rb") as fh:
                self.assertEqual(fh.read(), cover)

    def test_unavailable_official_cover_does_not_extract_local_frame(self):
        lib_dir = self.make_lib()
        stem = os.path.join(lib_dir, "FC2-PPV-123")
        cover = jpeg_bytes((800, 438), (10, 10, 10))
        frame = jpeg_bytes((1280, 720), (210, 170, 150))
        with mock.patch.object(artwork, "fetch_cover", return_value=cover), \
                mock.patch.object(artwork, "detect_faces", return_value=[]), \
                mock.patch.object(artwork, "proportion_poster",
                                  return_value=(None, {"reason": "ratio_reject"})), \
                mock.patch.object(artwork, "build_poster_detail",
                                  return_value=(cover, "original",
                                                {"source_size": [800, 438]})), \
                mock.patch.object(artwork, "_frame_poster_bytes",
                                  return_value=frame) as frame_mock:
            source = artwork.place_metatube_cover(
                None, lib_dir, [stem], self.root, "feiniu",
                cover_url="https://pics.dmm.co.jp/cover.jpg",
                code="FC2-PPV-123", source_video="/downloads/source.mp4")
        self.assertEqual(source, "original")
        frame_mock.assert_not_called()
        with open(stem + "-poster.jpg", "rb") as fh:
            self.assertEqual(fh.read(), cover)
        with open(stem + ".jpg", "rb") as fh:
            self.assertEqual(fh.read(), cover)

    def test_faceless_usable_cover_is_not_replaced_by_frame(self):
        """Square/portrait or jacket-cropped covers are already posters."""
        for kind, size in (("asis", (800, 800)), ("panel", (300, 430))):
            with self.subTest(kind=kind):
                lib_dir = self.make_lib("ABC-123-" + kind)
                stem = os.path.join(lib_dir, "FC2-PPV-123")
                cover = jpeg_bytes(size, (40, 60, 80))
                frame = jpeg_bytes((1280, 720), (210, 170, 150))
                with mock.patch.object(artwork, "fetch_cover",
                                       return_value=cover), \
                        mock.patch.object(artwork, "detect_faces",
                                          return_value=[]), \
                        mock.patch.object(artwork, "proportion_poster",
                                          return_value=(None, {"reason": "ratio_reject"})), \
                        mock.patch.object(
                            artwork, "build_poster_detail",
                            return_value=(cover, kind,
                                          {"source_size": list(size)})), \
                        mock.patch.object(artwork, "_preview_poster") as preview_mock, \
                        mock.patch.object(artwork, "_frame_poster_bytes",
                                          return_value=frame) as frame_mock:
                    source = artwork.place_metatube_cover(
                        None, lib_dir, [stem], self.root, "feiniu",
                        cover_url="https://pics.dmm.co.jp/cover.jpg",
                        previews=["https://pics.dmm.co.jp/preview.jpg"],
                        code="FC2-PPV-123",
                        source_video="/downloads/source.mp4")
                self.assertEqual(source, "original")
                preview_mock.assert_not_called()
                frame_mock.assert_not_called()
                for suffix in ("-poster.jpg", ".jpg"):
                    with open(stem + suffix, "rb") as fh:
                        self.assertEqual(fh.read(), cover)

    def test_landscape_still_with_face_gets_portrait_poster_but_keeps_backdrop(self):
        lib_dir = self.make_lib()
        stem = os.path.join(lib_dir, "ABC-123")
        cover = jpeg_bytes((1600, 900), (120, 130, 140))
        poster = jpeg_bytes((630, 900), (70, 80, 90))
        faces = [(400, 180, 220, 260, 0.95)]
        with mock.patch.object(artwork, "fetch_cover", return_value=cover), \
                mock.patch.object(artwork, "detect_faces",
                                  side_effect=[faces, faces]) as detect, \
                mock.patch.object(artwork, "proportion_poster",
                                  return_value=(None, {"reason": "ratio_reject"})), \
                mock.patch.object(artwork, "build_poster_detail",
                                  return_value=(poster, "face", {
                                      "source_size": [1600, 900],
                                      "window": [0, 630],
                                      "image_class": "still",
                                  })) as detail:
            source = artwork.place_metatube_cover(
                None, lib_dir, [stem], self.root, "feiniu",
                cover_url="https://pics.dmm.co.jp/still.jpg", code="ABC-123")
        self.assertEqual(source, "face")
        self.assertEqual(detect.call_args_list, [mock.call(cover), mock.call(poster)])
        detail.assert_called_once_with(cover, "ABC-123", faces)
        with open(stem + "-poster.jpg", "rb") as fh:
            self.assertEqual(fh.read(), poster)
        with open(stem + ".jpg", "rb") as fh:
            self.assertEqual(fh.read(), cover)

    def test_target_outside_root_fails_closed(self):
        outside = os.path.join(self.root, "outside")
        os.makedirs(outside)
        other_root = os.path.realpath(tempfile.mkdtemp(prefix="artwork-root-"))
        self.addCleanup(shutil.rmtree, other_root, True)
        cover = jpeg_bytes()
        poster = jpeg_bytes((300, 430))
        with mock.patch.object(artwork, "fetch_cover", return_value=cover), \
                mock.patch.object(artwork, "detect_faces", return_value=None), \
                mock.patch.object(artwork, "proportion_poster",
                                  return_value=(poster, {"reason": "ok"})):
            with self.assertRaises(artwork.SafetyError if hasattr(artwork, "SafetyError")
                                   else Exception):
                artwork.place_metatube_cover(
                    None, outside, [os.path.join(outside, "stem")], other_root,
                    "feiniu", cover_url="https://pics.dmm.co.jp/a.jpg")
        self.assertEqual(os.listdir(outside), [])

    def test_existing_poster_is_not_reported_as_freshly_written(self):
        lib_dir = self.make_lib()
        stem = os.path.join(lib_dir, "ABC-123")
        old_poster = jpeg_bytes((1000, 562), (10, 20, 30))
        new_cover = jpeg_bytes((800, 438), (200, 100, 50))
        with open(stem + "-poster.jpg", "wb") as handle:
            handle.write(old_poster)
        with mock.patch.object(artwork, "fetch_cover", return_value=new_cover):
            source = artwork.place_metatube_cover(
                object(), lib_dir, [stem], self.root, "emby",
                cover_url="https://pics.dmm.co.jp/official.jpg", code="ABC-123")
        self.assertIsNone(source)
        with open(stem + "-poster.jpg", "rb") as handle:
            self.assertEqual(handle.read(), old_poster)


class OfficialCoverPosterTest(unittest.TestCase):
    """Raw MetaTube covers may yield a portrait poster without losing the backdrop."""
    def test_portrait_cover_skips_face_detection(self):
        cover = jpeg_bytes((600, 900), (30, 40, 50))
        with mock.patch.object(artwork, "detect_faces") as detect, \
                mock.patch.object(artwork, "build_poster_detail") as detail:
            result = artwork._official_cover_poster(cover, "ABC-123")
        self.assertEqual(result, (cover, "original"))
        detect.assert_not_called()
        detail.assert_not_called()

    def test_faceless_landscape_still_is_kept_without_crop(self):
        cover = jpeg_bytes((1600, 900), (30, 40, 50))
        with mock.patch.object(artwork, "detect_faces",
                               return_value=[]) as detect, \
                mock.patch.object(artwork._metadata, "jacket_layout",
                                  return_value=None), \
                mock.patch.object(artwork._metadata, "front_panel_left",
                                  return_value=None), \
                mock.patch.object(artwork, "build_poster_detail") as detail:
            result = artwork._official_cover_poster(cover, "ABC-123")
        self.assertEqual(result, (cover, "original"))
        detect.assert_called_once_with(cover)
        detail.assert_not_called()

    def test_suspect_wrap_is_never_cropped(self):
        cover = jpeg_bytes((1600, 900), (30, 40, 50))
        faces = [(400, 180, 220, 260, 0.95)]
        with mock.patch.object(artwork, "detect_faces",
                               return_value=faces), \
                mock.patch.object(
                    artwork._metadata, "jacket_layout",
                    return_value={"suspect": True, "front_left": None}), \
                mock.patch.object(artwork, "build_poster_detail") as detail:
            result = artwork._official_cover_poster(cover, "ABC-123")
        self.assertEqual(result, (cover, "original"))
        detail.assert_not_called()

    def test_face_bearing_landscape_returns_verified_portrait(self):
        cover = jpeg_bytes((1600, 900), (120, 130, 140))
        poster = jpeg_bytes((630, 900), (70, 80, 90))
        faces = [(400, 180, 220, 260, 0.95)]
        with mock.patch.object(artwork, "detect_faces",
                               side_effect=[faces, faces]) as detect, \
                mock.patch.object(artwork._metadata, "jacket_layout",
                                  return_value=None), \
                mock.patch.object(artwork._metadata, "front_panel_left",
                                  return_value=None), \
                mock.patch.object(artwork._metadata, "poster_spine_veto",
                                  return_value=None), \
                mock.patch.object(
                    artwork, "build_poster_detail",
                    return_value=(poster, "face", {"window": [0, 630]})) as detail:
            result = artwork._official_cover_poster(cover, "ABC-123")
        self.assertEqual(result, (poster, "face"))
        self.assertEqual(detect.call_args_list,
                         [mock.call(cover), mock.call(poster)])
        detail.assert_called_once_with(cover, "ABC-123", faces)

    def test_post_crop_must_keep_a_detectable_face(self):
        cover = jpeg_bytes((1600, 900), (120, 130, 140))
        poster = jpeg_bytes((630, 900), (70, 80, 90))
        faces = [(400, 180, 220, 260, 0.95)]
        for post_faces in ([], None):
            with self.subTest(post_faces=post_faces):
                with mock.patch.object(artwork, "detect_faces",
                                       side_effect=[faces, post_faces]), \
                        mock.patch.object(artwork._metadata, "jacket_layout",
                                          return_value=None), \
                        mock.patch.object(artwork._metadata, "front_panel_left",
                                          return_value=None), \
                        mock.patch.object(artwork._metadata,
                                          "poster_spine_veto",
                                          return_value=None), \
                        mock.patch.object(
                            artwork, "build_poster_detail",
                            return_value=(poster, "face",
                                          {"window": [0, 630]})):
                    result = artwork._official_cover_poster(cover, "ABC-123")
                self.assertEqual(result, (cover, "original"))

    def test_positive_wrap_may_return_a_faceless_front_panel(self):
        cover = jpeg_bytes((1600, 900), (120, 130, 140))
        poster = jpeg_bytes((630, 900), (70, 80, 90))
        with mock.patch.object(artwork, "detect_faces",
                               return_value=[]) as detect, \
                mock.patch.object(
                    artwork._metadata, "jacket_layout",
                    return_value={"suspect": False, "front_left": 700,
                                  "confident": True}), \
                mock.patch.object(artwork._metadata, "poster_spine_veto",
                                  return_value=None), \
                mock.patch.object(
                    artwork, "build_poster_detail",
                    return_value=(poster, "panel",
                                  {"window": [700, 1600]})) as detail:
            result = artwork._official_cover_poster(cover, "ABC-123")
        self.assertEqual(result, (poster, "panel"))
        detect.assert_called_once_with(cover)
        detail.assert_called_once_with(cover, "ABC-123", None)

    def test_unknown_face_state_with_positive_wrap_still_crops(self):
        """No onnxruntime means detect_faces is None, not []; a
        positively located wrap must still yield its front panel."""
        cover = jpeg_bytes((800, 565), (120, 130, 140))
        poster = jpeg_bytes((396, 565), (70, 80, 90))
        with mock.patch.object(artwork, "detect_faces",
                               return_value=None) as detect, \
                mock.patch.object(
                    artwork._metadata, "jacket_layout",
                    return_value={"suspect": False, "front_left": 404,
                                  "confident": True, "estimated": False}), \
                mock.patch.object(artwork._metadata, "front_panel_left",
                                  return_value=(404, True)), \
                mock.patch.object(
                    artwork, "build_poster_detail",
                    return_value=(poster, "wrap",
                                  {"window": [404, 800],
                                   "panel_confident": True})) as detail:
            result = artwork._official_cover_poster(cover, "START-664")
        self.assertEqual(result, (poster, "wrap"))
        detect.assert_called_once_with(cover)
        detail.assert_called_once_with(cover, "START-664", None)

    def test_confident_panel_skips_redundant_spine_veto(self):
        detail = {}
        with mock.patch.object(
                artwork._metadata, "poster_spine_veto") as veto:
            result = artwork._metadata._veto_checked(
                b"poster-bytes", "wrap", (432, 800), detail, trusted=True)
        self.assertEqual(result, (b"poster-bytes", "wrap", (432, 800)))
        self.assertIsNone(detail["veto"])
        veto.assert_not_called()


class FrameExtractionTest(TempDirCase):
    def _tools(self):
        return mock.patch.object(
            artwork.shutil, "which",
            side_effect=lambda name: "/usr/bin/" + name)

    def test_face_frame_writes_artwork_and_emby_aliases(self):
        lib_dir = self.make_lib()
        stem = os.path.join(lib_dir, "ABC-123")
        source_video = os.path.join(self.root, "source.mp4")
        with open(source_video, "wb") as fh:
            fh.write(b"video")
        probe = jpeg_bytes((320, 180), (100, 120, 140))
        full = jpeg_bytes((1280, 720), (110, 130, 150))
        ffmpeg_calls = []

        def runner(argv, timeout):
            if os.path.basename(argv[0]) == "ffprobe":
                return subprocess.CompletedProcess(argv, 0, b"1000.0\n", b"")
            ffmpeg_calls.append(argv)
            target = argv[argv.index("-y") + 1]
            data = probe if "scale=320:-2" in argv else full
            with open(target, "wb") as fh:
                fh.write(data)
            return subprocess.CompletedProcess(argv, 0, b"", b"")

        def faces(data):
            return [(0.4, 0.2, 0.2, 0.2, 0.9)] if data == probe else None

        with self._tools(), mock.patch.object(artwork, "detect_faces", side_effect=faces):
            result = artwork.extract_frame_poster(
                source_video, lib_dir, [stem], self.root, "emby",
                tool_runner=runner)
        self.assertEqual(result, {"face": True})
        # First candidate carried a face: one probe + one full-size grab.
        self.assertEqual(len(ffmpeg_calls), 2)
        for alias in ("poster.jpg", "folder.jpg"):
            path = os.path.join(lib_dir, alias)
            self.assertTrue(os.path.isfile(path), alias)
            with Image.open(path) as poster:
                self.assertEqual(poster.size, (504, 720), alias)
        for alias in ("backdrop.jpg", "ABC-123-fanart.jpg"):
            path = os.path.join(lib_dir, alias)
            self.assertTrue(os.path.isfile(path), alias)
            with open(path, "rb") as fh:
                self.assertEqual(fh.read(), full)
        # Emby keeps the native -poster.jpg but renames the jacket away.
        self.assertFalse(os.path.lexists(stem + ".jpg"))
        with Image.open(stem + "-poster.jpg") as poster:
            self.assertEqual(poster.size, (504, 720))

    def test_no_face_uses_first_non_black_probe_and_marks_face_false(self):
        lib_dir = self.make_lib()
        stem = os.path.join(lib_dir, "ABC-123")
        source_video = os.path.join(self.root, "source.mp4")
        with open(source_video, "wb") as fh:
            fh.write(b"video")
        dark = jpeg_bytes((320, 180), (0, 0, 0))
        bright = jpeg_bytes((320, 180), (210, 210, 210))
        full = jpeg_bytes((640, 360), (200, 200, 200))
        full_grabs = []

        def runner(argv, timeout):
            if os.path.basename(argv[0]) == "ffprobe":
                return subprocess.CompletedProcess(argv, 0, b"1000.0\n", b"")
            target = argv[argv.index("-y") + 1]
            ts = argv[argv.index("-ss") + 1]
            if "scale=320:-2" in argv:
                data = dark if ts == "150.00" else bright
            else:
                full_grabs.append(ts)
                data = full
            with open(target, "wb") as fh:
                fh.write(data)
            return subprocess.CompletedProcess(argv, 0, b"", b"")

        with self._tools(), \
                mock.patch.object(artwork, "detect_faces", return_value=None):
            result = artwork.extract_frame_poster(
                source_video, lib_dir, [stem], self.root, "feiniu",
                tool_runner=runner)
        self.assertEqual(result, {"face": False})
        self.assertEqual(full_grabs, ["300.00"])
        with Image.open(stem + "-poster.jpg") as poster:
            self.assertEqual(poster.size, (252, 360))
        with open(stem + ".jpg", "rb") as fh:
            self.assertEqual(fh.read(), full)
        self.assertFalse(os.path.lexists(os.path.join(lib_dir, "poster.jpg")))

    def test_frame_poster_centres_faces_or_falls_back_to_middle(self):
        frame = jpeg_bytes((1000, 500), (120, 130, 140))
        # Union width 400 exceeds the 350 px poster window, and the right
        # edge is not at the frame border, so the largest face wins.
        faces = [(0.10, 0.20, 0.10, 0.10, 0.9),
                 (0.70, 0.20, 0.10, 0.10, 0.8)]
        with mock.patch.object(artwork, "detect_faces", return_value=faces):
            poster, fanart, has_face = artwork._frame_poster_images(
                frame, faces)
        self.assertTrue(has_face)
        self.assertEqual(fanart, frame)
        with Image.open(io.BytesIO(poster)) as cropped:
            self.assertEqual(cropped.size, (350, 500))
        # No reported faces: still produce a portrait poster rather than
        # putting the full landscape frame into the poster slot.
        poster, fanart, has_face = artwork._frame_poster_images(frame, None)
        self.assertFalse(has_face)
        self.assertEqual(fanart, frame)
        with Image.open(io.BytesIO(poster)) as cropped:
            self.assertEqual(cropped.size, (350, 500))

    def test_extract_does_not_overwrite_existing_poster(self):
        lib_dir = self.make_lib()
        stem = os.path.join(lib_dir, "ABC-123")
        source_video = os.path.join(self.root, "source.mp4")
        with open(source_video, "wb") as fh:
            fh.write(b"video")
        with open(stem + "-poster.jpg", "wb") as fh:
            fh.write(b"existing-poster")
        frame = jpeg_bytes((640, 360), (150, 150, 150))

        def runner(argv, timeout):
            if os.path.basename(argv[0]) == "ffprobe":
                return subprocess.CompletedProcess(argv, 0, b"1000.0\n", b"")
            target = argv[argv.index("-y") + 1]
            with open(target, "wb") as fh:
                fh.write(frame)
            return subprocess.CompletedProcess(argv, 0, b"", b"")

        with self._tools(), \
                mock.patch.object(artwork, "detect_faces", return_value=None):
            result = artwork.extract_frame_poster(
                source_video, lib_dir, [stem], self.root, "feiniu",
                tool_runner=runner)
        self.assertEqual(result, {"face": False})
        with open(stem + "-poster.jpg", "rb") as fh:
            self.assertEqual(fh.read(), b"existing-poster")
        with open(stem + ".jpg", "rb") as fh:
            self.assertEqual(fh.read(), frame)

    def test_frame_refresh_overwrites_existing_fallback_art(self):
        lib_dir = self.make_lib()
        stem = os.path.join(lib_dir, "ABC-123")
        source_video = os.path.join(self.root, "source.mp4")
        with open(source_video, "wb") as fh:
            fh.write(b"video")
        with open(stem + "-poster.jpg", "wb") as fh:
            fh.write(b"old-poster")
        frame = jpeg_bytes((640, 360), (150, 150, 150))

        def runner(argv, timeout):
            if os.path.basename(argv[0]) == "ffprobe":
                return subprocess.CompletedProcess(argv, 0, b"1000.0\n", b"")
            target = argv[argv.index("-y") + 1]
            with open(target, "wb") as fh:
                fh.write(frame)
            return subprocess.CompletedProcess(argv, 0, b"", b"")

        with self._tools(), \
                mock.patch.object(artwork, "detect_faces", return_value=None):
            result = artwork.extract_frame_poster(
                source_video, lib_dir, [stem], self.root, "emby",
                tool_runner=runner, refresh_existing=True)
        self.assertEqual(result, {"face": False})
        with open(stem + "-poster.jpg", "rb") as fh:
            poster = fh.read()
        self.assertNotEqual(poster, b"old-poster")
        with mock.patch.object(artwork, "detect_faces", return_value=None):
            expected = artwork._frame_poster_images(frame, None)
        self.assertEqual(poster, expected[0])
        self.assertFalse(os.path.lexists(stem + ".jpg"))
        for alias in ("poster.jpg", "folder.jpg"):
            path = os.path.join(lib_dir, alias)
            with open(path, "rb") as fh:
                self.assertEqual(fh.read(), poster)
            self.assertEqual(os.stat(path).st_ino,
                             os.stat(stem + "-poster.jpg").st_ino)
        with open(stem + "-fanart.jpg", "rb") as fh:
            self.assertEqual(fh.read(), frame)

    def test_missing_tools_or_source_returns_none(self):
        lib_dir = self.make_lib()
        stem = os.path.join(lib_dir, "ABC-123")
        source_video = os.path.join(self.root, "source.mp4")
        with open(source_video, "wb") as fh:
            fh.write(b"video")
        with mock.patch.object(artwork.shutil, "which", return_value=None):
            self.assertIsNone(artwork.extract_frame_poster(
                source_video, lib_dir, [stem], self.root, "feiniu"))
        self.assertIsNone(artwork.extract_frame_poster(
            os.path.join(self.root, "missing.mp4"), lib_dir, [stem],
            self.root, "feiniu"))
        self.assertEqual(os.listdir(lib_dir), [])

    def test_ffmpeg_exceptions_do_not_propagate(self):
        lib_dir = self.make_lib()
        stem = os.path.join(lib_dir, "ABC-123")
        source_video = os.path.join(self.root, "source.mp4")
        with open(source_video, "wb") as fh:
            fh.write(b"video")

        def runner(argv, timeout):
            raise RuntimeError("ffmpeg exploded")

        with self._tools():
            self.assertIsNone(artwork.extract_frame_poster(
                source_video, lib_dir, [stem], self.root, "feiniu",
                tool_runner=runner))
        self.assertEqual(os.listdir(lib_dir), [])


class ActorThumbsTest(TempDirCase):
    def setUp(self):
        super().setUp()
        self.lib_dir = self.make_lib()
        self.pool = os.path.join(self.root, ".actors")
        os.makedirs(self.pool, exist_ok=True)

    def test_reuses_valid_pool_avatar_without_fetching(self):
        pooled = os.path.join(self.pool, "甲.jpg")
        with open(pooled, "wb") as fh:
            fh.write(jpeg_bytes((4, 4)))
        meta = {"actors": ["甲"], "actor_avatars": {"甲": "https://pics.dmm.co.jp/a.jpg"}}
        with mock.patch.object(artwork, "fetch_cover") as fetch:
            thumbs = artwork.actor_thumbs(None, meta, self.lib_dir, self.root)
        self.assertEqual(thumbs, {"甲": pooled})
        fetch.assert_not_called()

    def test_downloads_avatar_into_sanitized_pool_path(self):
        data = jpeg_bytes((4, 4))
        requested = []
        requester = object()

        def fetch(url, req):
            requested.append((url, req))
            return data

        meta = {"actors": ["乙/Test"], "actor_avatars": {"乙/Test": "https://avking.xyz/a.jpg"}}
        with mock.patch.object(artwork, "fetch_cover", side_effect=fetch):
            thumbs = artwork.actor_thumbs(requester, meta, self.lib_dir, self.root)
        target = os.path.join(self.pool, "乙_Test.jpg")
        self.assertEqual(thumbs, {"乙/Test": target})
        self.assertEqual(requested, [("https://avking.xyz/a.jpg", requester)])
        with open(target, "rb") as fh:
            self.assertEqual(fh.read(), data)

    def test_missing_invalid_or_failed_avatar_is_skipped(self):
        meta = {
            "actors": ["丙", "丁", "戊"],
            "actor_avatars": {
                "丙": "javascript:alert(1)",
                "丁": "https://avking.xyz/fail.jpg",
            },
        }
        calls = []

        def fetch(url, req):
            calls.append(url)
            raise artwork.CoverFetchError("network down")

        with mock.patch.object(artwork, "fetch_cover", side_effect=fetch):
            thumbs = artwork.actor_thumbs(None, meta, self.lib_dir, self.root)
        self.assertEqual(thumbs, {})
        self.assertEqual(calls, ["https://avking.xyz/fail.jpg"])
        self.assertEqual(os.listdir(self.pool), [])

    def test_bad_pool_signature_triggers_download(self):
        target = os.path.join(self.pool, "己.jpg")
        with open(target, "wb") as fh:
            fh.write(b"not-an-image")
        data = jpeg_bytes((4, 4))
        meta = {"actors": ["己"], "actor_avatars": {"己": "https://avking.xyz/a.png"}}
        with mock.patch.object(artwork, "fetch_cover", return_value=data):
            thumbs = artwork.actor_thumbs(None, meta, self.lib_dir, self.root)
        self.assertEqual(thumbs, {"己": target})
        with open(target, "rb") as fh:
            self.assertEqual(fh.read(), data)

    def test_corrupt_pool_avatar_is_discarded_and_downloaded_again(self):
        target = os.path.join(self.pool, "庚.jpg")
        with open(target, "wb") as fh:
            fh.write(b"\xff\xd8\xff\xe0" + b"\0" * 32)
        data = jpeg_bytes((4, 4))
        meta = {"actors": ["庚"], "actor_avatars": {"庚": "https://avking.xyz/a.jpg"}}
        with mock.patch.object(artwork, "fetch_cover", return_value=data) as fetch:
            thumbs = artwork.actor_thumbs(object(), meta, self.lib_dir, self.root)
        self.assertEqual(thumbs, {"庚": target})
        fetch.assert_called_once()
        self.assertEqual(open(target, "rb").read(), data)

    def test_truncated_avatar_download_is_not_written_or_returned(self):
        corrupt = b"\xff\xd8\xff\xe0" + b"\0" * 32
        meta = {"actors": ["辛"], "actor_avatars": {"辛": "https://avking.xyz/a.jpg"}}
        with mock.patch.object(artwork, "fetch_cover", return_value=corrupt):
            thumbs = artwork.actor_thumbs(object(), meta, self.lib_dir, self.root)
        self.assertEqual(thumbs, {})
        self.assertFalse(os.path.exists(os.path.join(self.pool, "辛.jpg")))


class MetadataFilesTest(TempDirCase):
    META = {
        "title": "MetaTube 原标题",
        "title_zh": "中文标题",
        "plot": "剧情简介",
        "date": "2026-05-21",
        "maker": "Maker",
        "series": "Series",
        "score": "",
        "source": "metatube",
        "metatube_id": "JavBus:ABC-123",
        "actors": ["甲"],
        "tags": ["剧情"],
    }

    def _obsolete_test_movie_feiniu_replaces_stem_nfo_and_removes_legacy(self):
        lib_dir = self.make_lib()
        stem1 = os.path.join(lib_dir, "ABC-123")
        stem2 = os.path.join(lib_dir, "ABC-123-2")
        with open(stem1 + ".nfo", "wb") as fh:
            fh.write(b"old-nfo")
        legacy = os.path.join(lib_dir, "movie.nfo")
        with open(legacy, "wb") as fh:
            fh.write(b"old-legacy")
        thumb = os.path.join(self.root, ".actors", "甲.jpg")
        written = artwork.write_metadata_files(
            lib_dir, [stem1, stem2], self.META, "ABC-123", {"甲": thumb},
            root=self.root, profile="feiniu")
        self.assertEqual(set(written), {stem1 + ".nfo", stem2 + ".nfo"})
        with open(stem1 + ".nfo", encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("<movie>", text)
        self.assertIn("<title>中文标题</title>", text)
        self.assertIn('<uniqueid type="metatube">JavBus:ABC-123</uniqueid>', text)
        self.assertIn(f"<thumb>{thumb}</thumb>", text)
        self.assertNotIn("old-nfo", text)
        self.assertEqual(os.stat(stem1 + ".nfo").st_ino,
                         os.stat(stem2 + ".nfo").st_ino)
        self.assertFalse(os.path.lexists(legacy))

    def _obsolete_test_movie_emby_links_movie_nfo_to_first_stem(self):
        lib_dir = self.make_lib()
        stem1 = os.path.join(lib_dir, "ABC-123")
        stem2 = os.path.join(lib_dir, "ABC-123-2")
        legacy = os.path.join(lib_dir, "movie.nfo")
        with open(legacy, "wb") as fh:
            fh.write(b"old-legacy")
        written = artwork.write_metadata_files(
            lib_dir, [stem1, stem2], self.META, "ABC-123", None,
            root=self.root, profile="emby")
        self.assertIn(legacy, written)
        self.assertEqual(os.stat(legacy).st_ino, os.stat(stem1 + ".nfo").st_ino)
        self.assertEqual(os.stat(legacy).st_ino, os.stat(stem2 + ".nfo").st_ino)
        with open(legacy, encoding="utf-8") as fh:
            self.assertIn('<uniqueid type="metatube">JavBus:ABC-123</uniqueid>',
                          fh.read())

    def _obsolete_test_tv_form_writes_tvshow_episodes_and_missing_series_aliases(self):
        lib_dir = self.make_lib()
        stem1 = os.path.join(lib_dir, "ABC-123 S01E01")
        stem2 = os.path.join(lib_dir, "ABC-123 S01E02")
        legacy = os.path.join(lib_dir, "movie.nfo")
        with open(legacy, "wb") as fh:
            fh.write(b"old-legacy")
        # Feiniu writes artwork beside each actual episode stem, not beside
        # the bare folder name.
        portrait = stem1 + "-poster.jpg"
        jacket = stem1 + ".jpg"
        with open(portrait, "wb") as fh:
            fh.write(b"portrait")
        with open(jacket, "wb") as fh:
            fh.write(b"jacket")
        # Existing folder-level alias must be kept (create-if-missing).
        poster_alias = os.path.join(lib_dir, "poster.jpg")
        with open(poster_alias, "wb") as fh:
            fh.write(b"custom")
        written = artwork.write_metadata_files(
            lib_dir, [stem1, stem2], self.META, "ABC-123", None,
            root=self.root, profile="feiniu",
            episode_map={stem1: (1, 1), stem2: (1, 2)})
        tvshow = os.path.join(lib_dir, "tvshow.nfo")
        self.assertIn(tvshow, written)
        with open(tvshow, encoding="utf-8") as fh:
            tv_text = fh.read()
        self.assertIn("<tvshow>", tv_text)
        self.assertIn('<uniqueid type="metatube">JavBus:ABC-123</uniqueid>',
                      tv_text)
        for stem, episode in ((stem1, 1), (stem2, 2)):
            self.assertIn(stem + ".nfo", written)
            with open(stem + ".nfo", encoding="utf-8") as fh:
                ep_text = fh.read()
            self.assertIn("<episodedetails>", ep_text)
            self.assertIn(f"<episode>{episode}</episode>", ep_text)
            self.assertNotIn("<uniqueid", ep_text)
        self.assertFalse(os.path.lexists(legacy))
        with open(poster_alias, "rb") as fh:
            self.assertEqual(fh.read(), b"custom")
        folder_alias = os.path.join(lib_dir, "folder.jpg")
        backdrop = os.path.join(lib_dir, "backdrop.jpg")
        self.assertEqual(os.stat(folder_alias).st_ino, os.stat(portrait).st_ino)
        self.assertEqual(os.stat(backdrop).st_ino, os.stat(jacket).st_ino)
        self.assertIn(folder_alias, written)
        self.assertIn(backdrop, written)

    def _obsolete_test_tv_feiniu_aliases_use_main_episode_stem_not_special(self):
        lib_dir = self.make_lib("FC2-PPV-4818123")
        special = os.path.join(lib_dir, "FC2-PPV-4818123 S00E01")
        main = os.path.join(lib_dir, "FC2-PPV-4818123 S01E01")
        for stem, payload in ((special, b"special-art"), (main, b"main-art")):
            with open(stem + "-poster.jpg", "wb") as fh:
                fh.write(payload + b"-poster")
            with open(stem + ".jpg", "wb") as fh:
                fh.write(payload + b"-backdrop")
        written = artwork.write_metadata_files(
            lib_dir, [special, main], self.META, "FC2-PPV-4818123", None,
            root=self.root, profile="feiniu",
            episode_map={special: (0, 1), main: (1, 1)})
        for alias in ("poster.jpg", "folder.jpg"):
            target = os.path.join(lib_dir, alias)
            self.assertIn(target, written)
            self.assertTrue(os.path.samefile(target, main + "-poster.jpg"))
            self.assertFalse(os.path.samefile(target, special + "-poster.jpg"))
        backdrop = os.path.join(lib_dir, "backdrop.jpg")
        self.assertIn(backdrop, written)
        self.assertTrue(os.path.samefile(backdrop, main + ".jpg"))
        self.assertFalse(os.path.samefile(backdrop, special + ".jpg"))

    def _obsolete_test_movie_extra_nfo_link_failure_keeps_old_target_and_cleans_temp(self):
        lib_dir = self.make_lib()
        stem1 = os.path.join(lib_dir, "ABC-123")
        stem2 = os.path.join(lib_dir, "ABC-123-2")
        legacy = os.path.join(lib_dir, "movie.nfo")
        for target, payload in ((stem1 + ".nfo", b"old-first"),
                                (stem2 + ".nfo", b"old-second"),
                                (legacy, b"old-legacy")):
            with open(target, "wb") as fh:
                fh.write(payload)
        with mock.patch.object(
                artwork.os, "link", side_effect=OSError(errno.ENOSPC, "full")):
            with self.assertRaises(OSError) as caught:
                artwork.write_movie_nfos(
                    lib_dir, [stem1, stem2], "<movie>new</movie>",
                    self.root, profile="emby")
        self.assertEqual(caught.exception.errno, errno.ENOSPC)
        with open(stem2 + ".nfo", "rb") as fh:
            self.assertEqual(fh.read(), b"old-second")
        with open(legacy, "rb") as fh:
            self.assertEqual(fh.read(), b"old-legacy")
        self.assertEqual(
            [name for name in os.listdir(lib_dir)
             if name.startswith(".raccoon-link-")], [])

    def _obsolete_test_movie_legacy_nfo_replace_failure_keeps_old_target_and_cleans_temp(self):
        lib_dir = self.make_lib()
        stem1 = os.path.join(lib_dir, "ABC-123")
        stem2 = os.path.join(lib_dir, "ABC-123-2")
        legacy = os.path.join(lib_dir, "movie.nfo")
        for target, payload in ((stem1 + ".nfo", b"old-first"),
                                (stem2 + ".nfo", b"old-second"),
                                (legacy, b"old-legacy")):
            with open(target, "wb") as fh:
                fh.write(payload)
        real_replace = os.replace

        def fail_legacy_replace(src, dst, *args, **kwargs):
            if dst == legacy:
                raise OSError(errno.ENOSPC, "full")
            return real_replace(src, dst, *args, **kwargs)

        with mock.patch.object(
                artwork.os, "replace", side_effect=fail_legacy_replace):
            with self.assertRaises(OSError) as caught:
                artwork.write_movie_nfos(
                    lib_dir, [stem1, stem2], "<movie>new</movie>",
                    self.root, profile="emby")
        self.assertEqual(caught.exception.errno, errno.ENOSPC)
        self.assertTrue(os.path.samefile(stem1 + ".nfo", stem2 + ".nfo"))
        with open(legacy, "rb") as fh:
            self.assertEqual(fh.read(), b"old-legacy")
        self.assertEqual(
            [name for name in os.listdir(lib_dir)
             if name.startswith(".raccoon-link-")], [])

    def test_write_outside_root_fails_closed(self):
        other = os.path.realpath(tempfile.mkdtemp(prefix="artwork-other-"))
        self.addCleanup(shutil.rmtree, other, True)
        target_stem = os.path.join(other, "ABC-123")
        with self.assertRaises(Exception):
            artwork.write_metadata_files(
                other, [target_stem], self.META, "ABC-123", None,
                root=self.root, profile="feiniu")
        self.assertFalse(os.path.lexists(target_stem + ".nfo"))


if __name__ == "__main__":
    unittest.main()
