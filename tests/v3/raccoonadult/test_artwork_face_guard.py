# -*- coding: utf-8 -*-
"""无主图 preview/frame 分支的验脸与横版整张保留回归测试。

约定：``detect_faces`` 返回非空列表 = 有可用人脸；返回空列表 ``[]`` =
检测器可用且明确无脸（不裁切、整张保留）；返回 ``None`` = 检测器不可用
（legacy 兼容路径，仍沿用旧的居中裁切）。
"""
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


def image_size(data):
    with Image.open(io.BytesIO(data)) as image:
        return image.size


class TempDirCase(unittest.TestCase):
    def setUp(self):
        self.root = os.path.realpath(
            tempfile.mkdtemp(prefix="artwork-face-guard-"))
        self.addCleanup(shutil.rmtree, self.root, True)

    def make_lib(self, folder="ABC-123"):
        lib_dir = os.path.join(self.root, folder)
        os.makedirs(lib_dir, exist_ok=True)
        return lib_dir


class PreviewFaceGuardTest(unittest.TestCase):
    def test_faceless_preview_keeps_whole_landscape_image(self):
        preview = jpeg_bytes((1000, 500), (90, 110, 130))
        with mock.patch.object(artwork, "fetch_cover", return_value=preview), \
                mock.patch.object(artwork, "detect_faces", return_value=[]), \
                mock.patch.object(artwork, "build_poster_detail") as detail:
            result = artwork._preview_poster(
                ["https://img.example.invalid/p1.jpg"], "ABC-123", None)
        self.assertIsNotNone(result)
        poster, source, info = result
        self.assertEqual(poster, preview)
        self.assertEqual(source, "original-preview")
        self.assertEqual(image_size(poster), (1000, 500))
        self.assertEqual(info["source_size"], [1000, 500])
        detail.assert_not_called()

    def test_preview_with_face_can_be_cropped(self):
        preview = jpeg_bytes((1000, 500), (90, 110, 130))
        cropped = jpeg_bytes((350, 500), (70, 90, 110))
        face = [(400, 150, 200, 200, 0.95)]
        with mock.patch.object(artwork, "fetch_cover", return_value=preview), \
                mock.patch.object(artwork, "detect_faces",
                                  side_effect=[face, face]), \
                mock.patch.object(
                    artwork, "build_poster_detail",
                    return_value=(cropped, "face", {"window": [400, 750]})) as detail:
            result = artwork._preview_poster(
                ["https://img.example.invalid/p1.jpg"], "ABC-123", None)
        self.assertEqual(result[0], cropped)
        self.assertEqual(result[1], "face-preview")
        self.assertEqual(image_size(result[0]), (350, 500))
        detail.assert_called_once_with(preview, "ABC-123", face)

    def test_faceless_preview_skipped_for_a_face_bearing_one(self):
        faceless = jpeg_bytes((1000, 500), (90, 110, 130))
        with_face = jpeg_bytes((1000, 500), (80, 100, 120))
        cropped = jpeg_bytes((350, 500), (60, 80, 100))
        face = [(400, 150, 200, 200, 0.95)]

        def faces(data):
            # 原预览与裁切后的海报都有人脸；无脸预览返回 []。
            return face if data in (with_face, cropped) else []

        with mock.patch.object(artwork, "fetch_cover",
                               side_effect=[faceless, with_face]), \
                mock.patch.object(artwork, "detect_faces", side_effect=faces), \
                mock.patch.object(artwork, "build_poster_detail",
                                  return_value=(cropped, "face", {})):
            result = artwork._preview_poster(
                ["https://img.example.invalid/p1.jpg",
                 "https://img.example.invalid/p2.jpg"], "ABC-123", None)
        self.assertEqual(result[0], cropped)
        self.assertEqual(result[1], "face-preview")

    def test_post_crop_faceless_result_falls_back_to_whole_preview(self):
        preview = jpeg_bytes((1000, 500), (90, 110, 130))
        cropped = jpeg_bytes((350, 500), (70, 90, 110))
        face = [(400, 150, 200, 200, 0.95)]
        with mock.patch.object(artwork, "fetch_cover", return_value=preview), \
                mock.patch.object(artwork, "detect_faces",
                                  side_effect=[face, []]), \
                mock.patch.object(artwork, "build_poster_detail",
                                  return_value=(cropped, "face", {})):
            result = artwork._preview_poster(
                ["https://img.example.invalid/p1.jpg"], "ABC-123", None)
        self.assertIsNotNone(result)
        self.assertEqual(result[0], preview)
        self.assertEqual(result[1], "original-preview")
        self.assertEqual(image_size(result[0]), (1000, 500))

    def test_preview_crop_failure_never_becomes_empty(self):
        preview = jpeg_bytes((1000, 500), (90, 110, 130))
        face = [(400, 150, 200, 200, 0.95)]
        with mock.patch.object(artwork, "fetch_cover", return_value=preview), \
                mock.patch.object(artwork, "detect_faces", return_value=face), \
                mock.patch.object(artwork, "build_poster_detail",
                                  return_value=(preview, "original", {})):
            result = artwork._preview_poster(
                ["https://img.example.invalid/p1.jpg"], "ABC-123", None)
        self.assertIsNotNone(result)
        self.assertEqual(result[0], preview)
        self.assertEqual(result[1], "original-preview")
        self.assertEqual(image_size(result[0]), (1000, 500))

    def test_all_preview_downloads_failing_returns_none(self):
        with mock.patch.object(artwork, "fetch_cover",
                               side_effect=artwork.CoverFetchError("down")):
            self.assertIsNone(artwork._preview_poster(
                ["https://img.example.invalid/p1.jpg"], "ABC-123", None))


class FrameFaceGuardTest(TempDirCase):
    def _tools(self):
        return mock.patch.object(
            artwork.shutil, "which",
            side_effect=lambda name: "/usr/bin/" + name)

    def _runner(self, probe, full):
        def runner(argv, timeout):
            if os.path.basename(argv[0]) == "ffprobe":
                return subprocess.CompletedProcess(argv, 0, b"1000.0\n", b"")
            target = argv[argv.index("-y") + 1]
            data = probe if "scale=320:-2" in argv else full
            with open(target, "wb") as fh:
                fh.write(data)
            return subprocess.CompletedProcess(argv, 0, b"", b"")
        return runner

    def test_frame_poster_without_face_keeps_whole_landscape(self):
        frame = jpeg_bytes((1000, 500), (120, 130, 140))
        with mock.patch.object(artwork, "detect_faces", return_value=[]):
            poster, fanart, has_face = artwork._frame_poster_images(frame, [])
        self.assertFalse(has_face)
        self.assertEqual(fanart, frame)
        self.assertEqual(poster, frame)
        self.assertEqual(image_size(poster), (1000, 500))

    def test_frame_poster_with_face_is_cropped_portrait(self):
        frame = jpeg_bytes((1000, 500), (120, 130, 140))
        faces = [(400, 150, 200, 200, 0.95)]
        with mock.patch.object(artwork, "detect_faces", return_value=faces):
            poster, fanart, has_face = artwork._frame_poster_images(frame, faces)
        self.assertTrue(has_face)
        self.assertEqual(fanart, frame)
        self.assertEqual(image_size(poster), (350, 500))

    def test_frame_crop_losing_face_keeps_whole_frame(self):
        frame = jpeg_bytes((1000, 500), (120, 130, 140))
        faces = [(400, 150, 200, 200, 0.95)]
        with mock.patch.object(artwork, "detect_faces", return_value=[]):
            poster, fanart, has_face = artwork._frame_poster_images(frame, faces)
        self.assertEqual(poster, frame)
        self.assertEqual(fanart, frame)
        self.assertTrue(has_face)

    def test_frame_crop_exception_keeps_whole_frame(self):
        frame = jpeg_bytes((1000, 500), (120, 130, 140))
        faces = [(400, 150, 200, 200, 0.95)]
        with mock.patch.object(artwork, "detect_faces", return_value=faces), \
                mock.patch.object(artwork._metadata, "face_window",
                                  side_effect=RuntimeError("boom")):
            poster, fanart, has_face = artwork._frame_poster_images(frame, faces)
        self.assertEqual(poster, frame)
        self.assertEqual(fanart, frame)

    def test_unknown_face_state_keeps_legacy_centre_crop(self):
        # detect_faces 不可用（None）时保留旧的居中裁切行为，兼容既有调用。
        frame = jpeg_bytes((1000, 500), (120, 130, 140))
        poster, fanart, has_face = artwork._frame_poster_images(frame, None)
        self.assertFalse(has_face)
        self.assertEqual(fanart, frame)
        self.assertEqual(image_size(poster), (350, 500))

    def test_extract_frame_poster_without_face_writes_whole_frame(self):
        lib_dir = self.make_lib()
        stem = os.path.join(lib_dir, "ABC-123")
        source_video = os.path.join(self.root, "source.mp4")
        with open(source_video, "wb") as fh:
            fh.write(b"video")
        probe = jpeg_bytes((320, 180), (100, 120, 140))
        full = jpeg_bytes((640, 360), (110, 130, 150))
        with self._tools(), \
                mock.patch.object(artwork, "detect_faces", return_value=[]):
            result = artwork.extract_frame_poster(
                source_video, lib_dir, [stem], self.root, "feiniu",
                tool_runner=self._runner(probe, full))
        self.assertEqual(result, {"face": False})
        for path in (stem + "-poster.jpg", stem + ".jpg"):
            with open(path, "rb") as fh:
                self.assertEqual(fh.read(), full)
        self.assertEqual(image_size(full), (640, 360))
        self.assertFalse(os.path.lexists(os.path.join(lib_dir, "poster.jpg")))

    def test_extract_frame_poster_with_face_still_crops(self):
        lib_dir = self.make_lib()
        stem = os.path.join(lib_dir, "ABC-123")
        source_video = os.path.join(self.root, "source.mp4")
        with open(source_video, "wb") as fh:
            fh.write(b"video")
        probe = jpeg_bytes((320, 180), (100, 120, 140))
        full = jpeg_bytes((1280, 720), (110, 130, 150))
        face = [(0.4, 0.2, 0.2, 0.2, 0.9)]

        def faces(data):
            return face if data == probe else face

        with self._tools(), \
                mock.patch.object(artwork, "detect_faces", side_effect=faces):
            result = artwork.extract_frame_poster(
                source_video, lib_dir, [stem], self.root, "feiniu",
                tool_runner=self._runner(probe, full))
        self.assertEqual(result, {"face": True})
        with Image.open(stem + "-poster.jpg") as poster:
            self.assertEqual(poster.size, (504, 720))
        with open(stem + ".jpg", "rb") as fh:
            self.assertEqual(fh.read(), full)


class PrimaryCoverUnaffectedTest(TempDirCase):
    def test_raw_faceless_cover_kept_untouched_after_face_detection(self):
        lib_dir = self.make_lib()
        stem = os.path.join(lib_dir, "ABC-123")
        cover = jpeg_bytes((1000, 500), (20, 20, 20))
        with mock.patch.object(artwork, "fetch_cover", return_value=cover), \
                mock.patch.object(artwork, "detect_faces", return_value=[]) as faces:
            source = artwork.place_metatube_cover(
                None, lib_dir, [stem], self.root, "feiniu",
                cover_url="https://img.example.invalid/cover.jpg",
                previews=["https://img.example.invalid/p1.jpg"], code="ABC-123")
        self.assertEqual(source, "original")
        faces.assert_called_once_with(cover)
        for suffix in ("-poster.jpg", ".jpg"):
            with open(stem + suffix, "rb") as fh:
                self.assertEqual(fh.read(), cover)

    def test_primary_override_kept_untouched(self):
        lib_dir = self.make_lib()
        stem = os.path.join(lib_dir, "ABC-123")
        primary = jpeg_bytes((400, 600), (30, 40, 50))
        with mock.patch.object(artwork, "detect_faces") as faces, \
                mock.patch.object(artwork, "build_poster_detail") as detail:
            source = artwork.place_metatube_cover(
                None, lib_dir, [stem], self.root, "emby",
                cover_override=primary)
        self.assertEqual(source, "primary")
        faces.assert_not_called()
        detail.assert_not_called()
        with open(stem + "-poster.jpg", "rb") as fh:
            self.assertEqual(fh.read(), primary)


if __name__ == "__main__":
    unittest.main()
