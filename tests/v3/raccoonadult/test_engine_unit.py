"""Tests for the 0.2 organizing engine.  No real network or ffmpeg is used."""
import copy
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
PLUGIN_DIR = ROOT / "plugins.v3" / "raccoonadult"
# Load the package directory without executing its MoviePilot-facing __init__.py.
if "raccoonadult" not in sys.modules:
    _pkg = types.ModuleType("raccoonadult")
    _pkg.__path__ = [str(PLUGIN_DIR)]
    sys.modules["raccoonadult"] = _pkg

from raccoonadult import artwork, engine as engine_mod
from raccoonadult.engine import (
    ScrapeEngine, UnsupportedEntry, code_for_entry, discover_downloads,
    normalize_config, plan_destination,
)
from raccoonadult.bindings import compile_bindings
from raccoonadult.metatube import (
    MetatubeAuthError, MetatubeNetworkError, MetatubeOutcome, MetatubeOutcomeKind,
    MetatubeRateLimitError,
)
from raccoonadult.javdb import JavDBOutcome, JavDBOutcomeKind
from raccoonadult.store import StateStore


FOUND = MetatubeOutcome(MetatubeOutcomeKind.FOUND, {
    "title": "示例作品", "cover": "", "previews": [], "actors": ["演员甲"],
    "tags": ["剧情"], "metatube_provider": "javbus", "metatube_id": "abc123",
})
NOT_FOUND = MetatubeOutcome(MetatubeOutcomeKind.NOT_FOUND)


class FakeClient:
    def __init__(self, answers):
        self.answers = list(answers)
        self.calls = []

    def lookup(self, code):
        self.calls.append(code)
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        return answer


class ManualClient(FakeClient):
    def __init__(self, answers, results=None):
        super().__init__(answers)
        self.results = list(results or [])
        self.search_calls = []
        self.identity_calls = []

    def search(self, query, limit=12):
        self.search_calls.append((query, limit))
        return self.results

    def lookup_identity(self, provider, movie_id):
        self.identity_calls.append((provider, movie_id))
        return self.answers[0]


class FeatureClient(FakeClient):
    def __init__(self, answers, image=b"\xff\xd8\xff\xe0BADGE-IMAGE", backdrop=b""):
        super().__init__(answers)
        self.image = image
        self.backdrop = backdrop
        self.image_calls = []
        self.backdrop_calls = []

    def fetch_primary_image(self, provider, movie_id, **kwargs):
        self.image_calls.append((provider, movie_id, kwargs))
        if isinstance(self.image, Exception):
            raise self.image
        return self.image

    def fetch_backdrop_image(self, provider, movie_id, **kwargs):
        self.backdrop_calls.append((provider, movie_id, kwargs))
        return self.backdrop


class EngineCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(os.path.realpath(self.tmp.name))
        (self.root / "downloads").mkdir()
        (self.root / "library").mkdir()
        self.now = 10000.0
        self.config = {
            "enabled": True, "metatube_url": "http://mt.local:8080",
            "metatube_token": "local-test", "scan_interval": 5, "run_limit": 5,
            "bindings": [{"id": "anime", "name": "下载", "enabled": True,
                          "download_root": str(self.root / "downloads"),
                          "library_root": str(self.root / "library"),
                          "media_profile": "emby"}],
        }

    def tearDown(self):
        self.tmp.cleanup()

    def engine(self, client):
        return ScrapeEngine(self.config, [], str(self.root / "data" / "state-v2.json"),
                            requester=lambda *a, **k: None, clock=lambda: self.now,
                            sleeper=lambda *_: None,
                            client_factory=lambda url, token: client)

    def download(self, name, *names):
        folder = self.root / "downloads" / name
        folder.mkdir(parents=True)
        for item in names or ("movie.mp4",):
            (folder / item).write_bytes(b"video-" + item.encode())
        return folder

    def complete(self, name="SSIS-001"):
        folder = self.download(name)
        engine = self.engine(FakeClient([FOUND]))
        with patch.object(artwork, "place_metatube_cover", return_value=None), \
             patch.object(artwork, "extract_frame_poster", return_value=None), \
             patch.object(artwork, "actor_thumbs", return_value={}), \
             patch.object(artwork, "write_metadata_files"):
            run = engine.run_once()
        self.assertEqual(run["done"], 1)
        row = next(r for r in engine.status()["items"] if r["name"] == name)
        self.assertEqual(row["status"], "done")
        return engine, folder, row["key"], self.root / "library" / name

    def test_normalize_config_clamps_and_rejects_bad_url(self):
        cfg = normalize_config({"enabled": 1, "metatube_url": "ftp://x",
                                "scan_interval": 0, "run_limit": 1000}, [])
        self.assertTrue(cfg["enabled"])
        self.assertEqual(cfg["scan_interval"], 3)
        self.assertEqual(cfg["run_limit"], 50)
        self.assertEqual(cfg["metatube_url"], "")
        self.assertIn("MetaTube", cfg["url_error"])
        good = normalize_config({"metatube_url": "https://meta.example/v1/"}, [])
        self.assertEqual(good["metatube_url"], "https://meta.example")
        self.assertEqual(good["url_error"], "")

    def test_legacy_directory_is_migrated_and_compiles(self):
        dirs = [{"name": "旧目录", "download_path": str(self.root / "downloads"),
                 "library_path": str(self.root / "library")}]
        cfg = normalize_config({"adult_directory": "旧目录", "adult_enabled": True}, dirs)
        compiled = compile_bindings(cfg["bindings"])
        self.assertEqual(len(compiled.bindings), 1)
        self.assertTrue(compiled.bindings[0].id.startswith("legacy-"))
        self.assertEqual(compiled.bindings[0].media_profile, "feiniu")

    def test_status_explains_disabled_binding_and_missing_url(self):
        self.config["bindings"][0]["enabled"] = False
        status = self.engine(FakeClient([FOUND])).status()
        self.assertEqual(status["version"], "0.3.17")
        self.assertFalse(status["configured"])
        self.assertEqual(status["bindings"], [])
        self.assertIn("尚未配置有效的下载目录与媒体库绑定", status["problems"])
        self.config["metatube_url"] = ""
        status = self.engine(FakeClient([FOUND])).status()
        self.assertIn("尚未配置 MetaTube 服务地址", status["problems"])
        self.assertEqual(len(status["problems"]), 2)

    def test_status_reports_binding_error_and_generic_problem_once(self):
        self.config["bindings"][0]["library_root"] = "relative/library"
        status = self.engine(FakeClient([FOUND])).status()
        self.assertFalse(status["configured"])
        self.assertEqual(len(status["binding_errors"]), 1)
        self.assertIn(self.config["bindings"][0]["name"] + "：", status["binding_errors"][0])
        self.assertEqual(status["problems"].count("尚未配置有效的下载目录与媒体库绑定"), 1)
        self.assertEqual(status["problems"][1], status["binding_errors"][0])

    def test_discover_ignores_hidden_incomplete_and_symlinks(self):
        self.download("SSIS-001", "a.mp4", ".hidden.mp4", "b.mp4.!qB", "cover.jpg")
        self.download("ABP-123")
        (self.root / "downloads" / "readme.txt").write_text("x")
        (self.root / "downloads" / "bad.mkv").symlink_to(
            self.root / "downloads" / "ABP-123" / "movie.mp4")
        binding = compile_bindings(self.config["bindings"]).bindings[0]
        entries, problems = discover_downloads(binding)
        self.assertEqual([e.name for e in entries], ["ABP-123", "SSIS-001"])
        self.assertEqual(problems, [])
        names = sorted(os.path.basename(p) for p in entries[1].files)
        self.assertEqual(names, ["a.mp4", "cover.jpg"])

    def test_code_conflicts_and_multi_code_folder_are_unsupported(self):
        self.download("SSIS-001 ABP-123")
        self.download("mix", "SSIS-001.mp4", "ABP-123.mp4")
        binding = compile_bindings(self.config["bindings"]).bindings[0]
        entries, _ = discover_downloads(binding)
        for entry in entries:
            with self.assertRaises(UnsupportedEntry):
                code_for_entry(entry)
        folder_with_code = self.download("SSIS-002", "part.mp4")
        (folder_with_code / "part.mp4").rename(folder_with_code / "另名.mp4")
        self.assertEqual(code_for_entry(discover_downloads(binding)[0][1]), "SSIS-002")

    def test_technical_tags_do_not_hide_second_code_at_discovery_gate(self):
        for name in ("ABP-123 CD-01 SSIS-002",
                     "ABP-123 HD-1080 SSIS-002",
                     "ABP-123 PART-02 IPX-456"):
            self.download(name)
        binding = compile_bindings(self.config["bindings"]).bindings[0]
        entries, _ = discover_downloads(binding)
        self.assertEqual(len(entries), 3)
        for entry in entries:
            with self.subTest(entry=entry.name):
                with self.assertRaises(UnsupportedEntry):
                    code_for_entry(entry)

    def test_1pondo_underscore_numeric_codes_are_recognized(self):
        self.download("092415_159 无码 轻松三连发的顶级女优：白咲碧")
        self.download("1Pondo-022418_650-HD")
        binding = compile_bindings(self.config["bindings"]).bindings[0]
        entries, _ = discover_downloads(binding)
        codes = sorted(code_for_entry(entry) for entry in entries)
        self.assertEqual(codes, ["022418_650", "092415_159"])

    def test_plan_multi_video_subtitles_and_sidecars(self):
        self.download("mix", "SSIS-001-CD1.mp4", "SSIS-001-CD2.mp4",
                      "SSIS-001-CD1.chs.srt", "SSIS-001-CD2.ass", "info.nfo", "notes.txt")
        binding = compile_bindings(self.config["bindings"]).bindings[0]
        entry = [e for e in discover_downloads(binding)[0] if e.name == "mix"][0]
        plan = plan_destination(binding, entry, "SSIS-001")
        self.assertEqual(plan.stems, ("SSIS-001 - 版本1", "SSIS-001 - 版本2"))
        self.assertIsNone(plan.episode_map)
        rels = {os.path.relpath(k, entry.path): os.path.basename(v) for k, v in plan.dest_rels.items()}
        self.assertEqual(rels["SSIS-001-CD1.mp4"], "SSIS-001 - 版本1.mp4")
        self.assertEqual(rels["SSIS-001-CD2.mp4"], "SSIS-001 - 版本2.mp4")
        self.assertEqual(rels["SSIS-001-CD1.chs.srt"], "SSIS-001 - 版本1.chs.srt")
        self.assertEqual(rels["SSIS-001-CD2.ass"], "SSIS-001 - 版本2.ass")
        self.assertEqual(rels["notes.txt"], "notes.txt")
        # NFO is generated in the library; an old download-side NFO must not
        # be hard-linked into the destination.
        self.assertNotIn("info.nfo", rels)

    def test_stale_download_nfo_does_not_block_delivery(self):
        folder = self.download("SSIS-001", "movie.mp4")
        (folder / "SSIS-001.nfo").write_text("old download nfo", encoding="utf-8")
        lib = self.root / "library" / "SSIS-001"
        lib.mkdir(parents=True)
        (lib / "SSIS-001.nfo").write_text("old library nfo", encoding="utf-8")
        engine = self.engine(FakeClient([FOUND]))
        with patch.object(artwork, "place_metatube_cover", return_value=None), \
             patch.object(artwork, "extract_frame_poster", return_value=None), \
             patch.object(artwork, "actor_thumbs", return_value={}):
            run = engine.run_once()
        self.assertEqual(run["done"], 1)
        self.assertEqual(run["failed"], 0)
        text = (lib / "SSIS-001.nfo").read_text(encoding="utf-8")
        self.assertIn("示例作品", text)
        self.assertNotIn("old library nfo", text)

    def test_replaced_feiniu_root_alias_survives_stale_delivery_cleanup(self):
        """An old owned poster.jpg must not erase its freshly bound alias."""
        self.config["bindings"][0]["media_profile"] = "feiniu"
        folder = self.download(
            "SSIS-001", "SSIS-001-CD1.mp4", "SSIS-001-CD2.mp4", "poster.jpg")
        (folder / "poster.jpg").write_bytes(b"old download cover")
        first = self.engine(FakeClient([FOUND]))
        with patch.object(artwork, "place_metatube_cover", return_value=None), \
             patch.object(artwork, "extract_frame_poster", return_value=None), \
             patch.object(artwork, "actor_thumbs", return_value={}):
            run = first.run_once()
        self.assertEqual((run["done"], run["failed"]), (1, 0))
        lib = self.root / "library" / "SSIS-001"
        poster = lib / "poster.jpg"
        self.assertEqual(poster.read_bytes(), b"old download cover")
        # The next download no longer supplies a folder poster; artwork takes
        # over the folder alias from the current primary episode poster.
        (folder / "poster.jpg").unlink()
        anchor = lib / "SSIS-001 S01E01-poster.jpg"
        anchor.write_bytes(b"fresh primary artwork")
        second = self.engine(FakeClient([FOUND]))
        with patch.object(artwork, "place_metatube_cover", return_value=None), \
             patch.object(artwork, "extract_frame_poster", return_value=None), \
             patch.object(artwork, "actor_thumbs", return_value={}):
            run = second.run_once()
        self.assertEqual((run["done"], run["failed"]), (1, 0))
        self.assertTrue(poster.is_file())
        self.assertTrue(os.path.samefile(poster, anchor))
        self.assertEqual(poster.read_bytes(), b"fresh primary artwork")
        self.assertTrue((lib / "folder.jpg").is_file())
        self.assertTrue(os.path.samefile(lib / "folder.jpg", anchor))

    def test_end_to_end_hardlink_nfo_and_skip_done(self):
        folder = self.download("SSIS-001", "movie.mp4", "movie.chs.srt", "cover.jpg")
        client = FakeClient([FOUND])
        engine = self.engine(client)
        seen = {}

        def fake_write(lib_dir, stems, meta, code, thumbs, **kwargs):
            seen.update(lib_dir=lib_dir, stems=list(stems), meta=meta, code=code,
                        thumbs=thumbs, kwargs=kwargs)
            Path(stems[0] + ".nfo").write_text("nfo")

        with patch.object(artwork, "place_metatube_cover", return_value="cover") as place, \
             patch.object(artwork, "extract_frame_poster") as extract, \
             patch.object(artwork, "actor_thumbs", return_value={"演员甲": "a.jpg"}) as thumbs, \
             patch.object(artwork, "write_metadata_files", side_effect=fake_write):
            run = engine.run_once()
            self.assertEqual(run["done"], 1)
            self.assertEqual(run["failed"], 0)
            lib = self.root / "library" / "SSIS-001"
            for src_name, dst_name in (("movie.mp4", "SSIS-001.mp4"),
                                       ("movie.chs.srt", "SSIS-001.chs.srt"),
                                       ("cover.jpg", "cover.jpg")):
                src = os.stat(folder / src_name)
                dst = os.stat(lib / dst_name)
                self.assertEqual((src.st_dev, src.st_ino), (dst.st_dev, dst.st_ino))
            self.assertTrue((folder / "movie.mp4").exists())
            place.assert_called_once()
            expected_stem = str(self.root / "library" / "SSIS-001" / "SSIS-001")
            self.assertEqual(place.call_args.args[2], [expected_stem])
            self.assertEqual(place.call_args.args[1], str(self.root / "library" / "SSIS-001"))
            self.assertEqual(place.call_args.args[3], str(self.root / "library"))
            self.assertIsNone(place.call_args.kwargs["cover_url"])
            self.assertEqual(place.call_args.kwargs["source_video"], str(folder / "movie.mp4"))
            extract.assert_not_called()
            thumbs.assert_called_once()
            self.assertEqual(seen["stems"], [expected_stem])
            self.assertTrue(Path(expected_stem + ".nfo").is_file())
            self.assertEqual(seen["code"], "SSIS-001")
            self.assertEqual(seen["kwargs"]["profile"], "emby")
            self.assertIsNone(seen["kwargs"]["episode_map"])
            self.assertEqual(seen["thumbs"], {"演员甲": "a.jpg"})
            self.assertEqual(client.calls, ["SSIS-001"])
            status = engine.status()
            self.assertEqual(status["counts"], {"done": 1})
            self.assertEqual(status["items"][0]["poster"], "cover")
            self.assertEqual(status["items"][0]["title"], "SSIS-001 示例作品")

            second = engine.run_once()
            self.assertEqual(second["processed"], 0)
            self.assertEqual(client.calls, ["SSIS-001"])

    def test_cover_fallback_to_extracted_frame(self):
        self.download("ABP-123")
        meta = dict(FOUND.metadata, cover="https://img.example.invalid/cover.jpg", previews=["https://img.example.invalid/p1.jpg"])
        client = FakeClient([MetatubeOutcome(MetatubeOutcomeKind.FOUND, meta)])
        engine = self.engine(client)
        with patch.object(artwork, "place_metatube_cover", return_value=None) as place, \
             patch.object(artwork, "extract_frame_poster", return_value={"face": True}) as extract, \
             patch.object(artwork, "actor_thumbs", return_value={}), \
             patch.object(artwork, "write_metadata_files"):
            run = engine.run_once()
            self.assertEqual(run["done"], 1)
            self.assertEqual(place.call_args.kwargs["previews"], meta["previews"])
            extract.assert_called_once()
            self.assertEqual(engine.status()["items"][0]["poster"], "frame")
            self.assertEqual(engine.status()["items"][0]["providers"], ["javbus"])

    def test_multi_video_delivery_writes_movie_nfos_for_emby_versions(self):
        """Old discs must be versions of one Emby movie, not TV episodes."""
        self.download("mix", "SSIS-001-CD1.mp4", "SSIS-001-CD2.mp4")
        engine = self.engine(FakeClient([FOUND]))
        with patch.object(artwork, "place_metatube_cover", return_value=None), \
             patch.object(artwork, "extract_frame_poster", return_value=None), \
             patch.object(artwork, "actor_thumbs", return_value={}):
            run = engine.run_once()
            self.assertEqual(run["done"], 1)
            self.assertEqual(run["failed"], 0)
            lib = self.root / "library" / "SSIS-001"
            self.assertFalse((lib / "tvshow.nfo").exists())
            first = lib / "SSIS-001 - 版本1.nfo"
            second = lib / "SSIS-001 - 版本2.nfo"
            self.assertTrue(first.is_file())
            self.assertTrue(second.is_file())
            self.assertTrue((lib / "movie.nfo").is_file())
            self.assertTrue((lib / "SSIS-001 - 版本1.mp4").is_file())
            self.assertTrue((lib / "SSIS-001 - 版本2.mp4").is_file())
            self.assertEqual(first.stat().st_ino, second.stat().st_ino)
            self.assertEqual(first.stat().st_ino, (lib / "movie.nfo").stat().st_ino)
            self.assertNotIn("<episode>", first.read_text(encoding="utf-8"))
            row = engine.status()["items"][0]
        self.assertEqual(row["status"], "done")
        self.assertEqual(row["lib_dir"], str(lib))

    def test_subtitle_name_fallback_never_overwrites_a_colliding_original(self):
        self.download("SSIS-001", "AA.chs.mp4", "AA.chs.srt", "SSIS-001.srt")
        binding = compile_bindings(self.config["bindings"]).bindings[0]
        entry = discover_downloads(binding)[0][0]
        plan = plan_destination(binding, entry, "SSIS-001")
        rels = {os.path.relpath(k, entry.path): v for k, v in plan.dest_rels.items()}
        # The video-relative subtitle is renamed to code.srt; the unrelated
        # original already carries that name.  It must fall back to a unique
        # target rather than overwrite or share the derived subtitle's path.
        self.assertEqual(rels["AA.chs.mp4"], "SSIS-001.mp4")
        self.assertEqual(rels["AA.chs.srt"], "SSIS-001.srt")
        self.assertEqual(rels["SSIS-001.srt"], "SSIS-001 (2).srt")
        self.assertEqual(len(set(plan.dest_rels.values())), 3)

    def test_subtitle_collision_preserves_trailing_language_and_markers(self):
        self.download("SSIS-001", "AA.mp4", "AA.chs.srt", "SSIS-001.chs.srt")
        binding = compile_bindings(self.config["bindings"]).bindings[0]
        entry = discover_downloads(binding)[0][0]
        plan = plan_destination(binding, entry, "SSIS-001")
        rels = {os.path.relpath(k, entry.path): v for k, v in plan.dest_rels.items()}
        self.assertEqual(rels["AA.mp4"], "SSIS-001.mp4")
        self.assertEqual(rels["AA.chs.srt"], "SSIS-001.chs.srt")
        self.assertEqual(rels["SSIS-001.chs.srt"], "SSIS-001 (2).chs.srt")
        self.assertEqual(len(set(plan.dest_rels.values())), 3)

    def test_subtitle_collision_preserves_language_and_forced_sdh_flags(self):
        self.download("SSIS-002", "BB.mp4", "BB.zh-Hans.forced.srt",
                      "SSIS-002.zh-Hans.forced.srt")
        binding = compile_bindings(self.config["bindings"]).bindings[0]
        entry = [item for item in discover_downloads(binding)[0]
                 if item.name == "SSIS-002"][0]
        plan = plan_destination(binding, entry, "SSIS-002")
        rels = {os.path.relpath(k, entry.path): v for k, v in plan.dest_rels.items()}
        self.assertEqual(rels["BB.zh-Hans.forced.srt"],
                         "SSIS-002.zh-Hans.forced.srt")
        self.assertEqual(rels["SSIS-002.zh-Hans.forced.srt"],
                         "SSIS-002 (2).zh-Hans.forced.srt")
        self.assertEqual(len(set(plan.dest_rels.values())), 3)

    def test_emby_versions_keep_numbered_parts_in_order_and_specials_labelled(self):
        self.download("mix", "SSIS-001-CD2.mp4", "SSIS-001 特典.mp4",
                      "SSIS-001-CD1.mp4", "SSIS-001-CD1.chs.srt")
        binding = compile_bindings(self.config["bindings"]).bindings[0]
        entry = [e for e in discover_downloads(binding)[0] if e.name == "mix"][0]
        plan = plan_destination(binding, entry, "SSIS-001")
        self.assertEqual(plan.stems, (
            "SSIS-001 - 特典1", "SSIS-001 - 版本1", "SSIS-001 - 版本2"))
        self.assertIsNone(plan.episode_map)
        rels = {os.path.relpath(k, entry.path): v for k, v in plan.dest_rels.items()}
        self.assertEqual(rels["SSIS-001-CD2.mp4"], "SSIS-001 - 版本2.mp4")
        self.assertEqual(rels["SSIS-001-CD1.mp4"], "SSIS-001 - 版本1.mp4")
        self.assertEqual(rels["SSIS-001 特典.mp4"], "SSIS-001 - 特典1.mp4")
        self.assertEqual(rels["SSIS-001-CD1.chs.srt"],
                         "SSIS-001 - 版本1.chs.srt")

    def test_emby_versions_over_eight_are_preserved_in_extras(self):
        self.download("many", *[f"SSIS-001-CD{i}.mp4" for i in range(1, 10)])
        binding = compile_bindings(self.config["bindings"]).bindings[0]
        entry = [e for e in discover_downloads(binding)[0] if e.name == "many"][0]
        plan = plan_destination(binding, entry, "SSIS-001")
        self.assertEqual(len(plan.stems), 8)
        self.assertEqual(plan.stems[-1], "SSIS-001 - 版本8")
        rels = {os.path.relpath(k, entry.path): v for k, v in plan.dest_rels.items()}
        self.assertEqual(rels["SSIS-001-CD9.mp4"],
                         os.path.join("extras", "SSIS-001 - 版本9.mp4"))

    def test_emby_versions_classify_gift_as_special_not_main(self):
        # Real FC2 downloads use "-gift" for an unnumbered bonus clip.  It
        # must not take 版本1 ahead of the main feature.
        self.download("gift", "FC2-PPV-4818123-gift.mp4", "FC2-PPV-4818123.mp4")
        binding = compile_bindings(self.config["bindings"]).bindings[0]
        entry = [e for e in discover_downloads(binding)[0] if e.name == "gift"][0]
        plan = plan_destination(binding, entry, "FC2-PPV-4818123")
        self.assertEqual(plan.stems, (
            "FC2-PPV-4818123 - 特典1", "FC2-PPV-4818123 - 版本1"))
        rels = {os.path.relpath(k, entry.path): v for k, v in plan.dest_rels.items()}
        self.assertEqual(rels["FC2-PPV-4818123-gift.mp4"],
                         "FC2-PPV-4818123 - 特典1.mp4")
        self.assertEqual(rels["FC2-PPV-4818123.mp4"],
                         "FC2-PPV-4818123 - 版本1.mp4")

    def test_feiniu_multi_video_stays_tv_form(self):
        self.config["bindings"][0]["media_profile"] = "feiniu"
        self.download("mix", "SSIS-001-CD1.mp4", "SSIS-001-CD2.mp4")
        binding = compile_bindings(self.config["bindings"]).bindings[0]
        entry = [e for e in discover_downloads(binding)[0] if e.name == "mix"][0]
        plan = plan_destination(binding, entry, "SSIS-001")
        self.assertEqual(plan.stems, ("SSIS-001 S01E01", "SSIS-001 S01E02"))
        self.assertEqual(plan.episode_map,
                         {"SSIS-001 S01E01": (1, 1), "SSIS-001 S01E02": (1, 2)})

    def _legacy_emby_work(self):
        folder = self.download(
            "SSIS-001", "SSIS-001-CD1.mp4", "SSIS-001-CD2.mp4")
        binding = compile_bindings(self.config["bindings"]).bindings[0]
        entry = discover_downloads(binding)[0][0]
        lib = self.root / "library" / "SSIS-001"
        lib.mkdir()
        old_stems = [str(lib / "SSIS-001 S01E01"), str(lib / "SSIS-001 S01E02")]
        os.link(folder / "SSIS-001-CD1.mp4", lib / "SSIS-001 S01E01.mp4")
        os.link(folder / "SSIS-001-CD2.mp4", lib / "SSIS-001 S01E02.mp4")
        artwork.write_metadata_files(
            str(lib), old_stems, FOUND.metadata, "SSIS-001", [],
            root=str(self.root / "library"), profile="emby",
            episode_map={old_stems[0]: (1, 1), old_stems[1]: (1, 2)})
        for index, stem in enumerate(old_stems, 1):
            Path(stem + "-poster.jpg").write_bytes(b"poster" + bytes([index]))
            Path(stem + "-fanart.jpg").write_bytes(b"fanart" + bytes([index]))
        for alias, source in (("poster.jpg", old_stems[0] + "-poster.jpg"),
                              ("folder.jpg", old_stems[0] + "-poster.jpg"),
                              ("backdrop.jpg", old_stems[0] + "-fanart.jpg")):
            os.link(source, lib / alias)
        engine = self.engine(FakeClient([]))
        engine._record(
            entry, status="done", stage="完成", code="SSIS-001",
            meta=dict(FOUND.metadata), manifest=engine_mod.manifest_of(entry),
            lib_dir=str(lib), poster="primary", attempts=0,
            files={"SSIS-001-CD1.mp4": "SSIS-001 S01E01.mp4",
                   "SSIS-001-CD2.mp4": "SSIS-001 S01E02.mp4"})
        return engine, lib, entry.key

    def test_old_emby_episode_folder_is_upgraded_in_place_without_losing_media(self):
        engine, lib, key = self._legacy_emby_work()
        before = engine.store.snapshot()["items"][key].copy()
        old_poster_inode = (lib / "poster.jpg").stat().st_ino
        self.assertEqual(old_poster_inode,
                         (lib / "SSIS-001 S01E01-poster.jpg").stat().st_ino)
        fresh = self.engine(FakeClient([]))
        with patch.object(artwork, "actor_thumbs", return_value={}):
            run = fresh.run_once()
        self.assertEqual(run["migrated_versions"], 1)
        self.assertEqual((run["processed"], run["failed"]), (0, 0))
        first = lib / "SSIS-001 - 版本1.mp4"
        second = lib / "SSIS-001 - 版本2.mp4"
        src1 = (self.root / "downloads" / "SSIS-001" / "SSIS-001-CD1.mp4").stat()
        src2 = (self.root / "downloads" / "SSIS-001" / "SSIS-001-CD2.mp4").stat()
        self.assertEqual((first.stat().st_dev, first.stat().st_ino),
                         (src1.st_dev, src1.st_ino))
        self.assertEqual((second.stat().st_dev, second.stat().st_ino),
                         (src2.st_dev, src2.st_ino))
        self.assertTrue(first.is_file() and second.is_file())
        self.assertFalse((lib / "SSIS-001 S01E01.mp4").exists())
        for old in ("SSIS-001 S01E01.nfo", "SSIS-001 S01E02.nfo", "tvshow.nfo",
                    "SSIS-001 S01E01-poster.jpg", "SSIS-001 S01E02-poster.jpg"):
            self.assertFalse((lib / old).exists(), old)
        nfo1 = lib / "SSIS-001 - 版本1.nfo"
        nfo2 = lib / "SSIS-001 - 版本2.nfo"
        self.assertEqual(nfo1.stat().st_ino, nfo2.stat().st_ino)
        self.assertEqual(nfo1.stat().st_ino, (lib / "movie.nfo").stat().st_ino)
        self.assertIn("示例作品", nfo1.read_text(encoding="utf-8"))
        self.assertNotIn("<episode>", nfo1.read_text(encoding="utf-8"))
        poster = lib / "SSIS-001 - 版本1-poster.jpg"
        fanart = lib / "SSIS-001 - 版本1-fanart.jpg"
        self.assertEqual(poster.stat().st_ino, old_poster_inode)
        for alias in ("poster.jpg", "folder.jpg"):
            self.assertEqual((lib / alias).stat().st_ino, poster.stat().st_ino)
        self.assertEqual((lib / "backdrop.jpg").stat().st_ino, fanart.stat().st_ino)
        row = fresh.store.snapshot()["items"][key]
        self.assertEqual(row["files"], {
            "SSIS-001-CD1.mp4": "SSIS-001 - 版本1.mp4",
            "SSIS-001-CD2.mp4": "SSIS-001 - 版本2.mp4"})
        self.assertEqual(row["library_layout"], "emby_multi_version_v1")
        self.assertEqual(row["meta"], before["meta"])
        # Second scan must not rename again or create duplicate records.
        with patch.object(artwork, "actor_thumbs", return_value={}):
            again = fresh.run_once()
        self.assertEqual(again["migrated_versions"], 0)
        self.assertEqual(len(fresh.status()["items"]), 1)
        self.assertEqual((lib / "SSIS-001 - 版本1-poster.jpg").stat().st_ino,
                         poster.stat().st_ino)

    def test_old_emby_migration_conflict_aborts_before_touching_work_folder(self):
        engine, lib, key = self._legacy_emby_work()
        (lib / "SSIS-001 - 版本2.mp4").write_bytes(b"someone else's file")
        fresh = self.engine(FakeClient([]))
        with patch.object(artwork, "actor_thumbs", return_value={}):
            run = fresh.run_once()
        self.assertEqual(run["migrated_versions"], 0)
        self.assertTrue((lib / "SSIS-001 S01E01.mp4").is_file())
        self.assertTrue((lib / "SSIS-001 S01E02.mp4").is_file())
        self.assertTrue((lib / "SSIS-001 S01E01.nfo").is_file())
        self.assertTrue((lib / "tvshow.nfo").is_file())
        self.assertEqual((lib / "SSIS-001 - 版本2.mp4").read_bytes(),
                         b"someone else's file")
        self.assertEqual(fresh.store.snapshot()["items"][key]["files"],
                         engine.store.snapshot()["items"][key]["files"])

    def _orphan_emby_work(self, code="SSIS-001"):
        """An old TV-form library folder whose scrape record was deleted."""
        lib = self.root / "library" / code
        lib.mkdir()
        old_stems = [str(lib / f"{code} S01E01"),
                     str(lib / f"{code} S01E02")]
        for index, stem in enumerate(old_stems, 1):
            Path(stem + ".mp4").write_bytes(b"orphan-video" + bytes([index]))
            Path(stem + "-poster.jpg").write_bytes(b"orphan-poster" + bytes([index]))
            Path(stem + "-fanart.jpg").write_bytes(b"orphan-fanart" + bytes([index]))
        Path(old_stems[0] + ".chs.srt").write_text("subtitle", encoding="utf-8")
        artwork.write_metadata_files(
            str(lib), old_stems,
            {"title": "无记录旧作品", "actors": ["演员甲"], "source": "filename"},
            code, [], root=str(self.root / "library"), profile="emby",
            episode_map={old_stems[0]: (1, 1), old_stems[1]: (1, 2)})
        for alias, source in (
                ("poster.jpg", old_stems[0] + "-poster.jpg"),
                ("folder.jpg", old_stems[0] + "-poster.jpg"),
                ("backdrop.jpg", old_stems[0] + "-fanart.jpg")):
            os.link(source, lib / alias)
        return lib

    def _recoverable_orphan_work(self, code="FC2-PPV-1234567"):
        """A plugin movie-form product whose state row was lost."""
        lib = self.root / "library" / code
        lib.mkdir()
        stem = str(lib / code)
        Path(stem + ".mp4").write_bytes(b"recoverable-video")
        artwork.write_metadata_files(
            str(lib), [stem],
            {"title": "可还原的作品", "plot": "磁盘上已有的完整简介",
             "date": "2024-05-01", "maker": "片商", "actors": ["演员乙"],
             "tags": ["剧情", "高清"], "source": "metatube",
             "metatube_id": "abc123", "metatube_provider": "javbus"},
            code, [], root=str(self.root / "library"), profile="emby")
        return lib

    def test_orphans_are_visible_read_only_and_never_rewritten_by_scan(self):
        lib = self._orphan_emby_work("CLA-285")
        fresh = self.engine(FakeClient([]))
        before = {p.name: (p.stat().st_ino, p.read_bytes()) for p in lib.iterdir()}
        run = fresh.run_once()
        self.assertEqual((run["migrated_versions"], run["processed"], run["failed"]),
                         (0, 0, 0))
        self.assertEqual(fresh.store.snapshot()["items"], {})
        listed = fresh.library_orphans()
        self.assertTrue(listed["success"])
        self.assertEqual(listed["total"], 1)
        info = listed["items"][0]
        self.assertEqual((info["code"], info["name"], info["video_count"]),
                         ("CLA-285", "CLA-285", 2))
        # 旧 TV 形态的 NFO 无法由当前 movie 序列化器精确重放：只能提示
        # 人工选择恢复区，不能猜测着为它补一条“完成”记录。
        self.assertFalse(info["recoverable"])
        self.assertEqual({p.name: (p.stat().st_ino, p.read_bytes())
                          for p in lib.iterdir()}, before)
        # 只读巡检不能把无记录目录当普通历史记录，也不能再次修改其文件。
        self.assertEqual(fresh.status()["items"], [])

    def test_disk_only_movie_artifacts_are_not_promoted_even_when_nfo_is_exact(self):
        lib = self._recoverable_orphan_work("FC2-PPV-1234567")
        (lib / ".DS_Store").write_bytes(b"nas-hidden-metadata")
        links_before = {p.name: (p.stat().st_ino, p.stat().st_nlink)
                        for p in lib.iterdir() if p.name != ".DS_Store"}
        fresh = self.engine(FakeClient([]))
        listed = fresh.library_orphans()
        self.assertEqual(listed["total"], 1)
        self.assertFalse(listed["items"][0]["recoverable"])
        result = fresh.repair_orphans(["FC2-PPV-1234567"], "adopt")
        self.assertFalse(result["success"])
        self.assertEqual(result["changed"], 0)
        self.assertIn("不能恢复成正常刮削记录", result["message"])
        self.assertEqual(fresh.store.snapshot()["items"], {})
        self.assertEqual(fresh.status()["counts"].get("done", 0), 0)
        self.assertEqual(fresh.library_orphans()["total"], 1)
        self.assertEqual((lib / ".DS_Store").read_bytes(), b"nas-hidden-metadata")
        self.assertEqual({p.name: (p.stat().st_ino, p.stat().st_nlink)
                          for p in lib.iterdir() if p.name != ".DS_Store"}, links_before)
        # 普通扫描只盘点，不应把它重新计为成功或改动产物。
        self.assertEqual(fresh.run_once()["processed"], 0)
        self.assertEqual(fresh.store.snapshot()["items"], {})
        self.assertEqual(fresh.library_orphans()["total"], 1)

    def test_orphan_adopt_is_rejected_without_touching_state_or_files(self):
        lib = self._orphan_emby_work("CLA-285")
        (lib / "movie.nfo").write_text("<movie><title>别的来源</title></movie>", encoding="utf-8")
        before = {p.name: p.read_bytes() for p in lib.iterdir()}
        fresh = self.engine(FakeClient([]))
        listed = fresh.library_orphans()
        self.assertFalse(listed["items"][0]["recoverable"])
        result = fresh.repair_orphans(["CLA-285"], "adopt")
        self.assertFalse(result["success"])
        self.assertEqual(result["changed"], 0)
        self.assertIn("不能恢复成正常刮削记录", result["message"])
        self.assertEqual(fresh.store.snapshot()["items"], {})
        self.assertTrue(lib.is_dir())
        self.assertEqual({p.name: p.read_bytes() for p in lib.iterdir()}, before)

    def test_startup_retires_stored_disk_only_recoveries_and_restores_orphan_inventory(self):
        lib = self._recoverable_orphan_work("FC2-PPV-4901295")
        before = {p.name: (p.stat().st_ino, p.stat().st_nlink, p.read_bytes())
                  for p in lib.iterdir()}
        key = "anime:FC2-PPV-4901295"
        recovered = {
            "key": key, "binding_id": "anime", "binding_name": "下载",
            "name": "FC2-PPV-4901295", "code": "FC2-PPV-4901295",
            "status": "done", "stage": "历史产物恢复", "reason": "",
            "attempts": 0, "next_retry": 0, "updated_at": 1797593913,
            "manifest": "", "retry_manifest": "", "lib_dir": str(lib),
            "files": {p.name: p.name for p in lib.iterdir()},
            "recovered_at": 1797593913, "title": "磁盘产物", "providers": ["MetaTube"],
        }
        normal = {"binding_id": "anime", "binding_name": "下载", "name": "KEEP-001",
                  "code": "KEEP-001", "status": "done", "stage": "完成",
                  "reason": "", "updated_at": 1797593913, "lib_dir": str(self.root / "library" / "KEEP-001")}
        state_path = str(self.root / "data" / "state-v2.json")
        state = StateStore(state_path)
        state.mutate(lambda raw: raw["items"].update({key: recovered, "anime:KEEP-001": normal}))

        fresh = self.engine(FakeClient([]))
        snapshot = fresh.store.snapshot()
        self.assertEqual(set(snapshot["items"]), {"anime:KEEP-001"},
                         "real scrape history must survive while disk-only recovery placeholders are retired")
        counts = fresh.status()["counts"]
        self.assertEqual(counts.get("done"), 1)
        self.assertFalse(any(counts.get(state) for state in ("failed", "pending", "unsupported")))
        archived = snapshot["retired_recoveries"]
        self.assertEqual(len(archived), 1)
        self.assertEqual((archived[0]["key"], archived[0]["code"]), (key, "FC2-PPV-4901295"))
        self.assertEqual(archived[0]["record"]["recovered_at"], 1797593913)
        self.assertEqual(archived[0]["reason"], "unverified_recovery_not_a_scrape_record")
        listed = fresh.library_orphans()
        self.assertEqual(listed["total"], 1)
        info = listed["items"][0]
        self.assertEqual((info["code"], info["video_count"], info["recoverable"]),
                         ("FC2-PPV-4901295", 1, False))
        self.assertEqual({p.name: (p.stat().st_ino, p.stat().st_nlink, p.read_bytes())
                          for p in lib.iterdir()}, before)
        self.assertEqual(fresh.run_once()["processed"], 0)
        after = fresh.store.snapshot()
        self.assertEqual(set(after["items"]), {"anime:KEEP-001"})
        self.assertEqual(len(after["retired_recoveries"]), 1)
        self.assertIn("历史产物占位记录", after["logs"][-1]["message"])
        # A second engine startup must not duplicate the audit archive.
        again = self.engine(FakeClient([]))
        self.assertEqual(len(again.store.snapshot()["retired_recoveries"]), 1)
        self.assertEqual(again.library_orphans()["total"], 1)

    def test_explicit_orphan_quarantine_moves_only_folder_and_records_path(self):
        lib = self._orphan_emby_work("CLA-285")
        expected = {p.name: p.read_bytes() for p in lib.iterdir()}
        fresh = self.engine(FakeClient([]))
        result = fresh.repair_orphans(["CLA-285"], "quarantine")
        self.assertTrue(result["success"], result)
        path = result["items"][0]["recovery_path"]
        moved = Path(path)
        self.assertFalse(lib.exists())
        self.assertTrue(moved.is_dir())
        self.assertEqual(os.path.dirname(moved), str(self.root / ".raccoonadult-recovery"))
        self.assertEqual({p.name: p.read_bytes() for p in moved.iterdir()}, expected)
        ledger = fresh.store.snapshot()["quarantine"]
        self.assertEqual(ledger[-1]["reason"], "orphan")
        self.assertEqual(ledger[-1]["recovery_path"], path)
        self.assertEqual(fresh.library_orphans()["total"], 0)

    def test_explicit_orphan_delete_removes_only_selected_folder_and_records_audit(self):
        lib = self._orphan_emby_work("CLA-285")
        other = self._orphan_emby_work("KEEP-001")
        fresh = self.engine(FakeClient([]))
        listed = {item["code"]: item for item in fresh.library_orphans()["items"]}
        expected_count = listed["CLA-285"]["file_count"]
        before_items = fresh.store.snapshot()["items"]

        result = fresh.delete_orphans(["CLA-285"])

        self.assertTrue(result["success"], result)
        self.assertEqual(result["changed"], 1)
        self.assertEqual(result["problems"], [])
        self.assertEqual(result["items"][0]["action"], "deleted")
        self.assertEqual(result["items"][0]["file_count"], expected_count)
        self.assertFalse(lib.exists())
        self.assertTrue((other / "tvshow.nfo").is_file())
        state = fresh.store.snapshot()
        self.assertEqual(state["items"], before_items)
        self.assertEqual(len(state["orphan_deletions"]), 1)
        record = state["orphan_deletions"][0]
        self.assertEqual((record["code"], record["binding_id"], record["reason"]),
                         ("CLA-285", "anime", "explicit_orphan_delete"))
        self.assertEqual((record["lib_dir"], record["file_count"]),
                         (str(lib), expected_count))
        self.assertEqual(record["at"], 10000)
        self.assertIn("永久删除", state["logs"][-1]["message"])
        self.assertEqual([item["code"] for item in fresh.library_orphans()["items"]],
                         ["KEEP-001"])

    def test_orphan_delete_rejects_bad_or_ambiguous_selection_without_touching_files(self):
        lib = self._orphan_emby_work("CLA-285")
        fresh = self.engine(FakeClient([]))
        for bad in (None, [], "CLA-285", [1], ["  "], ["CLA-285", ""]):
            result = fresh.delete_orphans(bad)
            self.assertFalse(result["success"], repr(bad))
            self.assertEqual(result["changed"], 0)
        result = fresh.delete_orphans(["../CLA-285", "CLA-285.bak"])
        self.assertFalse(result["success"])
        self.assertEqual(result["changed"], 0)
        self.assertTrue((lib / "tvshow.nfo").is_file())
        self.assertNotIn("orphan_deletions", fresh.store.snapshot())

    def test_orphan_delete_never_touches_a_referenced_library_folder(self):
        lib = self._orphan_emby_work("CLA-285")
        fresh = self.engine(FakeClient([]))
        fresh.store.mutate(lambda state: state["items"].__setitem__(
            "anime:CLA-285", {"lib_dir": str(lib), "status": "done"}) or True)
        self.assertEqual(fresh.library_orphans()["total"], 0)
        result = fresh.delete_orphans(["CLA-285"])
        self.assertFalse(result["success"])
        self.assertEqual(result["changed"], 0)
        self.assertTrue((lib / "tvshow.nfo").is_file())
        self.assertIn("anime:CLA-285", fresh.store.snapshot()["items"])
        self.assertNotIn("orphan_deletions", fresh.store.snapshot())

    def test_orphan_delete_refuses_symlink_inside_folder_and_keeps_all_files(self):
        lib = self._orphan_emby_work("CLA-285")
        outside = self.root / "outside.txt"
        outside.write_bytes(b"must survive")
        (lib / "escape-link").symlink_to(outside)
        fresh = self.engine(FakeClient([]))
        result = fresh.delete_orphans(["CLA-285"])
        self.assertFalse(result["success"])
        self.assertEqual(result["changed"], 0)
        self.assertTrue(result["problems"])
        self.assertTrue((lib / "tvshow.nfo").is_file())
        self.assertTrue((lib / "CLA-285 S01E01.mp4").is_file())
        self.assertEqual(outside.read_bytes(), b"must survive")
        self.assertNotIn("orphan_deletions", fresh.store.snapshot())

    def test_orphan_migration_conflict_leaves_every_old_file_untouched(self):
        lib = self._orphan_emby_work()
        conflict = lib / "SSIS-001 - 版本2.mp4"
        conflict.write_bytes(b"unrelated-file")
        fresh = self.engine(FakeClient([]))
        run = fresh.run_once()
        self.assertEqual(run["migrated_versions"], 0)
        for name in ("SSIS-001 S01E01.mp4", "SSIS-001 S01E02.mp4",
                     "SSIS-001 S01E01-poster.jpg", "tvshow.nfo"):
            self.assertTrue((lib / name).is_file(), name)
        self.assertEqual(conflict.read_bytes(), b"unrelated-file")

    def test_emby_migration_anchors_special_first_work_on_main_and_repairs_existing_alias(self):
        folder = self.download(
            "SSIS-002", "SSIS-002 特典.mp4", "SSIS-002-CD1.mp4")
        binding = compile_bindings(self.config["bindings"]).bindings[0]
        entry = discover_downloads(binding)[0][0]
        lib = self.root / "library" / "SSIS-002"
        lib.mkdir()
        old_special = str(lib / "SSIS-002 S00E01")
        old_main = str(lib / "SSIS-002 S01E01")
        os.link(folder / "SSIS-002 特典.mp4", old_special + ".mp4")
        os.link(folder / "SSIS-002-CD1.mp4", old_main + ".mp4")
        artwork.write_metadata_files(
            str(lib), [old_special, old_main], FOUND.metadata, "SSIS-002", [],
            root=str(self.root / "library"), profile="emby",
            episode_map={old_special: (0, 1), old_main: (1, 1)})
        for index, stem in enumerate((old_special, old_main), 1):
            Path(stem + "-poster.jpg").write_bytes(b"poster" + bytes([index]))
            Path(stem + "-fanart.jpg").write_bytes(b"fanart" + bytes([index]))
        for alias, source in (("poster.jpg", old_special + "-poster.jpg"),
                              ("folder.jpg", old_special + "-poster.jpg"),
                              ("backdrop.jpg", old_special + "-fanart.jpg")):
            os.link(source, lib / alias)
        engine = self.engine(FakeClient([]))
        engine._record(
            entry, status="done", stage="完成", code="SSIS-002",
            meta=dict(FOUND.metadata), manifest=engine_mod.manifest_of(entry),
            lib_dir=str(lib), poster="primary", attempts=0,
            files={"SSIS-002 特典.mp4": "SSIS-002 S00E01.mp4",
                   "SSIS-002-CD1.mp4": "SSIS-002 S01E01.mp4"})
        fresh = self.engine(FakeClient([]))
        with patch.object(artwork, "actor_thumbs", return_value={}):
            run = fresh.run_once()
        self.assertEqual(run["migrated_versions"], 1)
        self.assertEqual((run["processed"], run["failed"]), (0, 0))
        special = lib / "SSIS-002 - 特典1"
        main = lib / "SSIS-002 - 版本1"
        self.assertEqual(Path(str(special) + "-poster.jpg").read_bytes(),
                         b"poster\x01")
        self.assertEqual(Path(str(main) + "-poster.jpg").read_bytes(),
                         b"poster\x02")
        self.assertEqual(Path(str(special) + "-fanart.jpg").read_bytes(),
                         b"fanart\x01")
        self.assertEqual(Path(str(main) + "-fanart.jpg").read_bytes(),
                         b"fanart\x02")
        for alias in ("poster.jpg", "folder.jpg"):
            self.assertEqual((lib / alias).stat().st_ino,
                             (main.parent / (main.name + "-poster.jpg")).stat().st_ino)
        fanart = main.parent / (main.name + "-fanart.jpg")
        self.assertEqual((lib / "backdrop.jpg").stat().st_ino, fanart.stat().st_ino)

        # Reproduce an already-migrated 0.3.3 folder whose root aliases point
        # to the special.  A plain scan must repair the links in place.
        for alias, source in ((lib / "poster.jpg", special.parent / (special.name + "-poster.jpg")),
                              (lib / "folder.jpg", special.parent / (special.name + "-poster.jpg")),
                              (lib / "backdrop.jpg", special.parent / (special.name + "-fanart.jpg"))):
            alias.unlink()
            os.link(source, alias)
        main_poster_inode = (main.parent / (main.name + "-poster.jpg")).stat().st_ino
        special_poster_inode = (special.parent / (special.name + "-poster.jpg")).stat().st_ino
        again = fresh.run_once()
        self.assertEqual(again["migrated_versions"], 0)
        self.assertEqual(again["repaired_artwork"], 1)
        for alias in ("poster.jpg", "folder.jpg"):
            self.assertEqual((lib / alias).stat().st_ino, main_poster_inode)
        self.assertEqual((lib / "backdrop.jpg").stat().st_ino, fanart.stat().st_ino)
        self.assertEqual((special.parent / (special.name + "-poster.jpg")).stat().st_ino,
                         special_poster_inode)
        clean = fresh.run_once()
        self.assertEqual(clean["repaired_artwork"], 0)
        self.assertEqual((lib / "backdrop.jpg").stat().st_ino, fanart.stat().st_ino)

    def test_old_emby_migration_resumes_after_rename_before_state_commit(self):
        """A crash between rename and state commit must not strand the work."""
        engine, lib, key = self._legacy_emby_work()
        old_files = engine.store.snapshot()["items"][key]["files"]
        real_rename = os.rename
        first_target = lib / "SSIS-001 - 版本1.mp4"

        def crash_after_first_rename(src, dst, *args, **kwargs):
            real_rename(src, dst, *args, **kwargs)
            if os.path.abspath(dst) == str(first_target):
                raise OSError("simulated crash after the first rename")

        fresh = self.engine(FakeClient([]))
        with patch.object(artwork, "actor_thumbs", return_value={}), \
             patch.object(engine_mod.os, "rename", side_effect=crash_after_first_rename):
            interrupted = fresh.run_once()
        self.assertEqual(interrupted["migrated_versions"], 0)
        self.assertTrue(first_target.is_file())
        self.assertFalse((lib / "SSIS-001 S01E01.mp4").exists())
        self.assertTrue((lib / "SSIS-001 S01E02.mp4").is_file())
        self.assertEqual(fresh.store.snapshot()["items"][key]["files"], old_files)

        with patch.object(artwork, "actor_thumbs", return_value={}):
            resumed = self.engine(FakeClient([])).run_once()
        self.assertEqual(resumed["migrated_versions"], 1)
        self.assertEqual((resumed["processed"], resumed["failed"]), (0, 0))
        second_target = lib / "SSIS-001 - 版本2.mp4"
        self.assertTrue(first_target.is_file() and second_target.is_file())
        self.assertEqual(first_target.stat().st_ino,
                         (self.root / "downloads" / "SSIS-001" / "SSIS-001-CD1.mp4").stat().st_ino)
        self.assertEqual(second_target.stat().st_ino,
                         (self.root / "downloads" / "SSIS-001" / "SSIS-001-CD2.mp4").stat().st_ino)
        self.assertFalse((lib / "SSIS-001 S01E01.mp4").exists())
        self.assertFalse((lib / "SSIS-001 S01E02.mp4").exists())
        self.assertTrue((lib / "SSIS-001 - 版本1.nfo").is_file())
        self.assertTrue((lib / "SSIS-001 - 版本1-poster.jpg").is_file())

    def test_reconcile_adopts_failed_live_row_and_drops_duplicate_legacy_done(self):
        engine, lib, key = self._legacy_emby_work()
        folder = self.root / "downloads" / "SSIS-001"
        # Reuse migration fixture only as a real old work folder; the active
        # row fails before artwork while an older binding had completed it.
        row = engine.store.snapshot()["items"][key]
        engine._record(
            engine_mod.discover_downloads(
                compile_bindings(self.config["bindings"]).bindings[0])[0][0],
            status="failed", stage="整理入库", code="SSIS-001",
            reason="token expired", manifest=row["manifest"],
            lib_dir=str(lib), files=row["files"])
        legacy_id = "legacy-adult-wuma"
        legacy_key = legacy_id + ":" + key.split(":", 1)[1]

        def add_legacy(state):
            old = dict(state["items"][key])
            old["binding_id"] = legacy_id
            old.update(status="done", stage="完成", reason="", attempts=0,
                       next_retry=0, retry_manifest="")
            state["items"][legacy_key] = old
            return True

        self.assertTrue(engine.store.mutate(add_legacy))
        fresh = self.engine(FakeClient([]))
        items = fresh.status()["items"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["key"], key)
        self.assertEqual(items[0]["status"], "done")
        self.assertEqual(fresh.status()["counts"], {"done": 1})
        self.assertTrue((lib / "SSIS-001 S01E01.mp4").is_file())

    def test_not_found_backoff_and_retry(self):
        self.download("ABP-123")
        client = FakeClient([NOT_FOUND, FOUND])
        engine = self.engine(client)
        with patch.object(artwork, "place_metatube_cover", return_value=None), \
             patch.object(artwork, "extract_frame_poster", return_value=None), \
             patch.object(artwork, "actor_thumbs", return_value={}), \
             patch.object(artwork, "write_metadata_files"):
            first = engine.run_once()
            self.assertEqual(first["failed"], 1)
            row = engine.status()["items"][0]
            self.assertEqual(row["status"], "failed")
            self.assertEqual(row["stage"], "查询 MetaTube")
            self.assertEqual(row["attempts"], 1)
            self.assertEqual(row["next_retry"], self.now + 300)
            self.assertEqual(client.calls, ["ABP-123"])
            # Same manifest and within backoff: no repeated remote call.
            engine.run_once()
            self.assertEqual(client.calls, ["ABP-123"])
            # New download content is a new retry context and is tried immediately.
            (self.root / "downloads" / "ABP-123" / "movie.mp4").write_bytes(b"changed")
            self.now += 1
            run = engine.run_once()
            self.assertEqual(run["done"], 1)
            self.assertEqual(len(client.calls), 2)
            # Failed -> manual retry also resets attempts and allows immediate work.
            client.answers = [NOT_FOUND, FOUND]
            other = self.download("SSIS-222")
            client.calls.clear()
            engine.run_once()
            failed = [r for r in engine.status()["items"] if r["status"] == "failed"]
            self.assertEqual(len(failed), 1)
            self.assertEqual(failed[0]["attempts"], 1)
            retried = engine.retry()
            self.assertEqual(retried["changed"], 1)
            self.now += 1
            self.assertEqual(engine.run_once()["done"], 1)
            self.assertEqual(engine.status()["counts"].get("failed", 0), 0)

    def test_transport_failure_is_not_cached_as_not_found(self):
        self.download("SSIS-001")
        from raccoonadult.metatube import MetatubeNetworkError
        client = FakeClient([MetatubeNetworkError(), FOUND])
        engine = self.engine(client)
        with patch.object(artwork, "place_metatube_cover", return_value=None), \
             patch.object(artwork, "extract_frame_poster", return_value=None), \
             patch.object(artwork, "actor_thumbs", return_value={}), \
             patch.object(artwork, "write_metadata_files"):
            run = engine.run_once()
            self.assertEqual(run["failed"], 1)
            self.assertEqual(len(client.calls), 1)
            status = engine.status()
            failed = [r for r in status["items"] if r["status"] == "failed"]
            self.assertEqual(len(failed), 1)
            self.assertNotIn("未找到", failed[0]["reason"])
            self.now += 301
            second = engine.run_once()
            self.assertEqual(second["done"], 1)
            self.assertEqual(len(client.calls), 2)

    def test_auth_failure_aborts_remaining_entries(self):
        self.download("ABP-123")
        self.download("SSIS-001")
        client = FakeClient([MetatubeAuthError(), FOUND])
        engine = self.engine(client)
        run = engine.run_once()
        self.assertTrue(run["aborted"])
        self.assertEqual(run["processed"], 1)
        self.assertEqual(run["failed"], 1)
        self.assertEqual(len(client.calls), 1)
        self.assertEqual(engine.status()["counts"], {"failed": 1})

    def test_upstream_403_workbench_message_is_plain_and_actionable(self):
        self.download("ABP-123")
        refusal = MetatubeAuthError(403, had_token=False)

        class RefusedSearchClient(ManualClient):
            def search(self, query, limit=12):
                raise refusal

        engine = self.engine(RefusedSearchClient([refusal]))
        searched = engine.search_meta("ABP-123")
        self.assertFalse(searched["success"])
        self.assertEqual(searched["message"], refusal.user_message())
        self.assertIn("上游来源拒绝访问", searched["message"])
        self.assertIn("未设置访问令牌", searched["message"])
        self.assertNotIn("令牌被拒绝", searched["message"])

        run = engine.run_once()
        self.assertEqual(run["failed"], 1)
        row = engine.status()["items"][0]
        self.assertEqual(row["reason"], refusal.user_message())
        self.assertNotIn("令牌被拒绝", row["reason"])

    def test_existing_different_library_file_waits_for_choice(self):
        folder = self.download("SSIS-001")
        lib = self.root / "library" / "SSIS-001"
        lib.mkdir(parents=True)
        existing = lib / "SSIS-001.mp4"
        existing.write_bytes(b"another version")
        client = FakeClient([FOUND])
        engine = self.engine(client)
        with patch.object(artwork, "place_metatube_cover") as place, \
             patch.object(artwork, "extract_frame_poster") as extract, \
             patch.object(artwork, "write_metadata_files") as write:
            run = engine.run_once()
            self.assertEqual(run["failed"], 0)
            self.assertEqual(run["waiting"], 1)
            row = engine.status()["items"][0]
            self.assertEqual(row["status"], "choice_required")
            self.assertIn("无法自动判断", row["reason"])
            self.assertEqual([o["value"] for o in row["choice"]["options"]],
                             ["use_source", "keep_library"])
            self.assertEqual(row["choice"]["existing"][0]["size"], len(b"another version"))
            self.assertEqual(client.calls, [])
            self.assertEqual(existing.read_bytes(), b"another version")
            self.assertEqual((folder / "movie.mp4").read_bytes(), b"video-movie.mp4")
            place.assert_not_called(); extract.assert_not_called(); write.assert_not_called()

    def test_existing_same_inode_is_idempotent_after_partial_delivery(self):
        folder = self.download("SSIS-001")
        lib = self.root / "library" / "SSIS-001"
        lib.mkdir(parents=True)
        os.link(folder / "movie.mp4", lib / "SSIS-001.mp4")
        client = FakeClient([FOUND])
        engine = self.engine(client)

        def boom(*a, **k):
            raise OSError("disk full")

        with patch.object(artwork, "place_metatube_cover", return_value=None), \
             patch.object(artwork, "extract_frame_poster", return_value=None), \
             patch.object(artwork, "actor_thumbs", return_value={}), \
             patch.object(artwork, "write_metadata_files", side_effect=boom):
            first = engine.run_once()
            self.assertEqual(first["failed"], 1)
        self.now += 301
        client.answers = [FOUND]
        with patch.object(artwork, "place_metatube_cover", return_value=None), \
             patch.object(artwork, "extract_frame_poster", return_value=None), \
             patch.object(artwork, "actor_thumbs", return_value={}), \
             patch.object(artwork, "write_metadata_files"):
            second = engine.run_once()
            self.assertEqual(second["done"], 1)
        self.assertEqual(os.stat(folder / "movie.mp4").st_ino, os.stat(lib / "SSIS-001.mp4").st_ino)

    def test_manual_search_and_selected_provider_match(self):
        folder = self.download("MIDA-649", "movie.mp4")
        candidate = {"provider": "JavBus", "movie_id": "abc123", "number": "MIDA-649",
                     "title": "示例作品", "actors": ["演员甲"]}
        client = ManualClient([NOT_FOUND], results=[candidate])
        engine = self.engine(client)

        searched = engine.search_meta("  MIDA-649  ")
        self.assertTrue(searched["success"])
        self.assertEqual(searched["items"], [candidate])
        self.assertEqual(client.search_calls, [("MIDA-649", 12)])
        self.assertFalse(engine.search_meta("x")["success"])
        self.assertEqual(len(client.search_calls), 1)

        first = engine.run_once()
        self.assertEqual(first["failed"], 1)
        key = engine.status()["items"][0]["key"]
        self.assertFalse(engine.start_manual(key, "MIDA-649", "JavBus")["started"])
        self.assertFalse(engine.start_manual(key, "", "JavBus", "abc123")["started"])

        client.answers = [FOUND]
        with patch.object(artwork, "place_metatube_cover", return_value="cover"), \
             patch.object(artwork, "extract_frame_poster") as extract, \
             patch.object(artwork, "actor_thumbs", return_value={}), \
             patch.object(artwork, "write_metadata_files"):
            engine._run_manual_locked(key, "MIDA-649", "JavBus", "abc123")

        self.assertEqual(client.identity_calls, [("JavBus", "abc123")])
        extract.assert_not_called()
        item = engine.status()["items"][0]
        self.assertEqual(item["status"], "done")
        self.assertEqual(item["stage"], "手动匹配完成")
        self.assertEqual(item["title"], "示例作品")
        self.assertEqual(item["code"], "MIDA-649")
        self.assertFalse((folder / "unexpected").exists())
        linked = self.root / "library" / "MIDA-649" / "MIDA-649.mp4"
        self.assertEqual(os.stat(folder / "movie.mp4").st_ino, os.stat(linked).st_ino)

    def test_candidate_detail_is_read_only_and_exposes_comparison_fields(self):
        detail = MetatubeOutcome(MetatubeOutcomeKind.FOUND, {
            "metatube_provider": "JavBus", "metatube_movie_id": "abc123",
            "title": "完整的候选标题", "plot": "<p>第一行简介</p>第二行",
            "cover": "https://example.com/cover.jpg", "date": "2026-12-18",
            "duration": 172, "maker": "片商甲", "label": "厂牌甲",
            "series": "系列甲", "director": "导演甲",
            "actors": ["演员甲", "演员乙"], "tags": ["剧情", "独占"],
        })
        client = ManualClient([detail])
        engine = self.engine(client)

        result = engine.candidate_detail(" JavBus ", " abc123 ")

        self.assertTrue(result["success"])
        self.assertEqual(client.identity_calls, [("JavBus", "abc123")])
        self.assertEqual(client.search_calls, [])
        item = result["item"]
        self.assertEqual(item["title"], "完整的候选标题")
        self.assertEqual(item["plot"], "第一行简介 第二行")
        self.assertEqual(item["actors"], ["演员甲", "演员乙"])
        self.assertEqual(item["tags"], ["剧情", "独占"])
        self.assertEqual(item["duration"], 172)
        self.assertEqual(item["cover"], "https://example.com/cover.jpg")
        self.assertEqual(item["provider"], "JavBus")
        self.assertEqual(item["movie_id"], "abc123")
        self.assertFalse(engine.status()["items"])

        empty = engine.candidate_detail("", "abc123")
        self.assertFalse(empty["success"])
        self.assertEqual(len(client.identity_calls), 1)

    def test_unsupported_entries_are_reported_not_linked(self):
        self.download("SSIS-001 ABP-123")
        client = FakeClient([FOUND])
        engine = self.engine(client)
        run = engine.run_once()
        self.assertEqual(run["unsupported"], 1)
        self.assertEqual(client.calls, [])
        self.assertEqual(list((self.root / "library").iterdir()), [])
        self.assertEqual(engine.status()["items"][0]["status"], "unsupported")
        # Unsupported does not hammer MetaTube on every tick for same content.
        engine.run_once()
        self.assertEqual(client.calls, [])

    def test_store_corruption_is_quarantined(self):
        path = self.root / "state.json"
        path.write_text("{not valid json")
        store = StateStore(str(path))
        self.assertEqual(store.snapshot()["items"], {})
        backups = list(self.root.glob("state.json.corrupt-*"))
        self.assertEqual(len(backups), 1)
        store.log("恢复")
        store.save()
        self.assertEqual(StateStore(str(path)).snapshot()["logs"][-1]["message"], "恢复")

    def test_async_start_is_single_flight_and_stop(self):
        self.download("SSIS-001")
        gate = __import__("threading").Event()

        class Slow:
            def lookup(self, code):
                gate.wait(2)
                return NOT_FOUND

        engine = self.engine(Slow())
        first = engine.start_run()
        self.assertTrue(first["started"])
        second = engine.start_run()
        self.assertFalse(second["started"])
        self.assertIn("正在进行", second["message"])
        gate.set()
        engine._worker.join(3)
        self.assertFalse(engine._worker.is_alive())
        self.assertFalse(engine.running)
        self.assertTrue(engine.status()["last_run"]["finished_at"])

    def test_delete_record_only_quarantines_exclusive_library_folder(self):
        engine, folder, key, lib = self.complete()
        video = lib / "SSIS-001.mp4"
        source_inode = (folder / "movie.mp4").stat().st_ino
        video_before = video.read_bytes()
        result = engine.delete(key)
        self.assertTrue(result["success"], result)
        self.assertEqual((result["history"], result["source"], result["destination"]),
                         ("deleted", "not_requested", "quarantined"))
        self.assertNotIn("_quarantine_path", result)
        self.assertIn(".raccoonadult-recovery", result["message"])
        self.assertTrue(folder.is_dir() and (folder / "movie.mp4").is_file())
        self.assertEqual((folder / "movie.mp4").stat().st_ino, source_inode)
        self.assertFalse(lib.exists())
        ledger = engine.store.snapshot()["quarantine"]
        self.assertEqual(len(ledger), 1)
        moved = Path(ledger[0]["recovery_path"])
        self.assertEqual(os.path.dirname(moved), str(self.root / ".raccoonadult-recovery"))
        self.assertEqual((moved / "SSIS-001.mp4").read_bytes(), video_before)
        self.assertEqual(engine.status()["items"], [])

    def test_delete_record_only_keeps_library_shared_by_another_row(self):
        engine, folder, key, lib = self.complete("SSIS-001")
        snapshot = engine.store.snapshot()
        row = snapshot["items"][key]
        shared_key = "anime:共享版本"
        shared = copy.deepcopy(row)
        shared.update(name="共享版本", updated_at=row["updated_at"] + 1)
        snapshot["items"][shared_key] = shared
        self.assertTrue(engine.store.mutate(lambda state: state.update(snapshot) or True))
        result = engine.delete(key)
        self.assertTrue(result["success"], result)
        self.assertEqual((result["history"], result["destination"]), ("deleted", "shared"))
        self.assertIn("文件保留", result["message"])
        self.assertTrue((lib / "SSIS-001.mp4").is_file())
        self.assertEqual(list(engine.store.snapshot()["items"]), [shared_key])
        self.assertNotIn("quarantine", engine.store.snapshot())

    def test_delete_source_and_library_tree_together(self):
        engine, folder, key, lib = self.complete()
        source_inode = os.stat(folder / "movie.mp4").st_ino
        library_link = lib / "SSIS-001.mp4"
        # Extra files in the work directory must go with it.
        (lib / "fanart.jpg").write_bytes(b"art")
        self.assertEqual(os.stat(library_link).st_ino, source_inode)
        result = engine.delete(key, delete_source=True, delete_destination=True)
        self.assertTrue(result["success"])
        self.assertEqual(result["history"], "deleted")
        self.assertEqual(result["source"], "deleted")
        self.assertEqual(result["destination"], "deleted")
        self.assertFalse(folder.exists())
        self.assertFalse(lib.exists())
        self.assertEqual(engine.status()["items"], [])

    def test_delete_missing_files_still_clears_the_record(self):
        engine, folder, key, lib = self.complete()
        shutil.rmtree(folder)
        shutil.rmtree(lib)
        result = engine.delete(key, delete_source=True, delete_destination=True)
        self.assertTrue(result["success"])
        self.assertEqual(result["source"], "already_missing")
        self.assertEqual(result["destination"], "already_missing")
        self.assertIn("源文件已不存在", result["message"])
        self.assertIn("媒体库目录已不存在", result["message"])
        self.assertEqual(engine.status()["items"], [])

    def test_delete_refuses_shared_or_out_of_binding_library_directory(self):
        engine, folder, key, lib = self.complete()
        marker = lib / "SSIS-001.mp4"
        self.assertTrue(marker.is_file())
        state = engine.store.snapshot()
        row = state["items"][key]
        outside = self.root / "outside-work"
        outside.mkdir()
        (outside / "keep.txt").write_text("keep")
        row["lib_dir"] = str(outside)
        engine.store.mutate(lambda state: state["items"].__setitem__(key, row))
        result = engine.delete(key, delete_source=True, delete_destination=True)
        self.assertFalse(result["success"])
        self.assertEqual(result["history"], "retained")
        self.assertEqual(result["source"], "deleted")
        self.assertEqual(result["destination"], "failed")
        self.assertIn("不是该绑定下的作品目录", result["message"])
        self.assertFalse(folder.exists())
        self.assertTrue((outside / "keep.txt").is_file())
        self.assertIn(key, engine.store.snapshot()["items"])

        # A second row still pointing at the same work directory blocks it.
        shared = self.root / "library" / "shared-work"
        shared.mkdir()
        (shared / "keep.mp4").write_bytes(b"keep")
        folder2 = self.download("ABP-123")
        with patch.object(artwork, "place_metatube_cover", return_value=None), \
             patch.object(artwork, "extract_frame_poster", return_value=None), \
             patch.object(artwork, "actor_thumbs", return_value={}), \
             patch.object(artwork, "write_metadata_files"):
            self.assertEqual(engine.run_once()["done"], 1)
        row2 = next(r for r in engine.status()["items"] if r["name"] == "ABP-123")
        key2 = row2["key"]
        lib2 = self.root / "library" / "ABP-123"
        row["lib_dir"] = str(shared)
        stored2 = engine.store.snapshot()["items"][key2]
        stored2["lib_dir"] = str(shared)

        def point_shared(state):
            state["items"][key] = row
            state["items"][key2] = stored2

        engine.store.mutate(point_shared)
        result = engine.delete(key2, delete_destination=True)
        self.assertFalse(result["success"])
        self.assertIn("仍被其他刮削记录引用", result["message"])
        self.assertTrue((shared / "keep.mp4").is_file())
        self.assertIn(key2, engine.store.snapshot()["items"])
        self.assertTrue(folder2.exists())
        self.assertTrue(lib2.exists())

    def test_delete_symlink_inside_library_aborts_without_removing_files(self):
        engine, folder, key, lib = self.complete()
        outside = self.root / "outside.txt"
        outside.write_bytes(b"outside")
        escape = lib / "escape"
        escape.symlink_to(outside)
        result = engine.delete(key, delete_destination=True)
        self.assertFalse(result["success"])
        self.assertEqual(result["source"], "not_requested")
        self.assertEqual(result["destination"], "failed")
        self.assertIn("符号链接", result["message"])
        self.assertTrue(outside.is_file())
        self.assertTrue(escape.is_symlink())
        self.assertTrue((lib / "SSIS-001.mp4").is_file())
        self.assertTrue((folder / "movie.mp4").is_file())
        self.assertIn(key, engine.store.snapshot()["items"])

    def test_delete_reports_busy_and_missing_without_touching_files(self):
        engine, folder, key, lib = self.complete()
        missing = engine.delete("no-such-key")
        self.assertFalse(missing["success"])
        self.assertIn("不存在", missing["message"])
        empty = engine.delete("")
        self.assertFalse(empty["success"])
        self.assertIn("缺少", empty["message"])
        self.assertTrue(engine._active.acquire(blocking=False))
        try:
            busy = engine.delete(key, delete_source=True, delete_destination=True)
            self.assertTrue(busy["success"])
            self.assertTrue(busy["queued"])
            self.assertIn("队列", busy["message"])
            self.assertTrue((folder / "movie.mp4").is_file())
            engine.retire()
        finally:
            engine._active.release()
        self.assertTrue((folder / "movie.mp4").is_file())
        self.assertIn(key, engine.store.snapshot()["items"])

    def test_meta_features_badge_override_rating_template_and_tag_in_delivery(self):
        self.download("SSIS-001", "movie.mp4", "movie.chs.srt")
        meta = dict(FOUND.metadata)
        meta.update({"title": "Original", "plot": "Plot", "date": "2026-05-21",
                     "actors": ["演员甲"], "tags": ["剧情"],
                     "metatube_score": 4.2, "metatube_movie_id": "abc123",
                     "metatube_number": "SSIS-001", "score": 4.2})
        client = FeatureClient([MetatubeOutcome(MetatubeOutcomeKind.FOUND, meta)])
        self.config.update({
            "enable_ratings": True, "enable_badges": True, "badge_url": "zimu.png",
            "enable_template": True, "name_template": "{number} {title}",
            "tagline_template": "配信開始日 {date}",
        })
        engine = self.engine(client)
        seen = {}

        def fake_write(lib_dir, stems, metadata, code, thumbs, **kwargs):
            seen.update(metadata=metadata)
            Path(stems[0] + ".nfo").write_text("nfo", encoding="utf-8")

        with patch.object(artwork, "place_metatube_cover", return_value="cover") as place, \
             patch.object(artwork, "extract_frame_poster") as extract, \
             patch.object(artwork, "actor_thumbs", return_value={}), \
             patch.object(artwork, "write_metadata_files", side_effect=fake_write):
            run = engine.run_once()
        self.assertEqual((run["done"], run["failed"]), (1, 0))
        self.assertEqual(client.image_calls, [
            ("javbus", "abc123", {"badge": "zimu.png", "quality": 90})])
        self.assertEqual(place.call_args.kwargs["cover_override"], client.image)
        extract.assert_not_called()
        self.assertEqual(seen["metadata"]["title"], "SSIS-001 Original")
        self.assertEqual(seen["metadata"]["tagline"], "配信開始日 2026-05-21")
        self.assertEqual(seen["metadata"]["metatube_rating"], 8.4)
        self.assertIn("中文字幕", seen["metadata"]["tags"])
        row = engine.status()["items"][0]
        self.assertEqual(row["title"], "SSIS-001 Original")

    def test_badge_fetch_failure_falls_back_to_ordinary_cover_delivery(self):
        self.download("SSIS-001", "movie.mp4", "movie.chs.srt")
        meta = dict(FOUND.metadata)
        meta.update({"title": "Original", "tags": ["剧情"],
                     "metatube_movie_id": "abc123", "metatube_score": 4.2})
        client = FeatureClient(
            [MetatubeOutcome(MetatubeOutcomeKind.FOUND, meta)],
            image=MetatubeNetworkError())
        self.config.update({"enable_badges": True})
        engine = self.engine(client)
        with patch.object(artwork, "place_metatube_cover", return_value="cover") as place, \
             patch.object(artwork, "extract_frame_poster"), \
             patch.object(artwork, "actor_thumbs", return_value={}), \
             patch.object(artwork, "write_metadata_files"):
            run = engine.run_once()
        self.assertEqual((run["done"], run["failed"]), (1, 0))
        self.assertEqual(len(client.image_calls), 1)
        self.assertIsNone(place.call_args.kwargs["cover_override"])
        self.assertEqual(engine.status()["items"][0]["status"], "done")

    def test_non_image_official_artwork_falls_back_before_delivery(self):
        for name, primary, backdrop in (
                ("SSIS-001", b"<html>bad gateway</html>", b"\xff\xd8\xff\xe0backdrop"),
                ("SSIS-002", b"\xff\xd8\xff\xe0primary-payload", b"<html>bad gateway</html>")):
            with self.subTest(name=name):
                self.download(name, "movie.mp4")
                meta = dict(FOUND.metadata)
                meta.update({"title": "Original", "metatube_movie_id": "abc123",
                             "metatube_score": 4.2})
                client = FeatureClient(
                    [MetatubeOutcome(MetatubeOutcomeKind.FOUND, meta)],
                    image=primary, backdrop=backdrop)
                engine = self.engine(client)
                with patch.object(artwork, "place_metatube_cover", return_value="cover") as place, \
                     patch.object(artwork, "extract_frame_poster"), \
                     patch.object(artwork, "actor_thumbs", return_value={}), \
                     patch.object(artwork, "write_metadata_files"):
                    run = engine.run_once()
                self.assertEqual((run["done"], run["failed"]), (1, 0))
                expected_primary = primary if primary.startswith(b"\xff\xd8\xff") else None
                expected_backdrop = backdrop if backdrop.startswith(b"\xff\xd8\xff") else None
                self.assertEqual(place.call_args.kwargs["cover_override"], expected_primary)
                self.assertEqual(place.call_args.kwargs["backdrop_override"], expected_backdrop)
                self.assertEqual(engine.status()["items"][0]["status"], "done")

    def test_worker_exception_releases_active_lock_exactly_once(self):
        engine = self.engine(FakeClient([FOUND]))
        # start_run reserves the lock before starting the background worker.
        self.assertTrue(engine._active.acquire(blocking=False))
        with patch.object(engine, "_run_locked", side_effect=OSError("disk full")), \
             patch.object(engine.store, "save", side_effect=OSError("read only")):
            engine._worker_main(False, None)
        self.assertFalse(engine.running)
        self.assertTrue(engine._active.acquire(blocking=False))
        engine._active.release()

    def test_poster_path_returns_verified_local_artwork_for_done_row(self):
        engine, _folder, key, library_dir = self.complete()
        self.assertIsNone(engine.poster_path(key))
        target = library_dir / "SSIS-001-poster.jpg"
        target.write_bytes(b"\xff\xd8\xff\xe0" + b"poster" * 4)
        self.assertEqual(engine.poster_path(key), str(target))
        self.assertIsNone(engine.poster_path("missing"))


class RetryAndStartTest(EngineCase):
    def _failed_engine(self, keys):
        engine = self.engine(FakeClient([NOT_FOUND]))
        def seed(state):
            items = state.setdefault("items", {})
            for key in keys:
                items[key] = {
                    "status": "unsupported", "attempts": 3, "next_retry": self.now + 3600,
                    "reason": "old reason", "stage": "old stage", "updated_at": int(self.now),
                }
        engine.store.mutate(seed)
        return engine

    def _statuses(self, engine):
        return {key: (row["status"], row["attempts"])
                for key, row in engine.store.snapshot()["items"].items()}

    def test_empty_selection_is_a_noop_instead_of_retry_all(self):
        engine = self._failed_engine(["a", "b"])
        self.assertEqual(engine.retry([])["changed"], 0)
        self.assertEqual(self._statuses(engine), {"a": ("unsupported", 3), "b": ("unsupported", 3)})
        self.assertEqual(engine.retry(["b"])["changed"], 1)
        self.assertEqual(self._statuses(engine)["a"], ("unsupported", 3))
        self.assertEqual(self._statuses(engine)["b"], ("pending", 0))

    def test_retry_starts_worker_only_after_reset_and_with_active_lock_held(self):
        engine = self._failed_engine(["a", "b"])
        started = []
        class RecordedThread:
            def __init__(self, target, args, name, daemon):
                self.target, self.args, self.name = target, args, name
                self.daemon = daemon
            def start(self):
                started.append(self)
            def is_alive(self):
                return False
        with patch("raccoonadult.engine.threading.Thread", RecordedThread):
            result = engine.retry_and_start(["a"])
        try:
            self.assertTrue(result["success"])
            self.assertTrue(result["started"])
            self.assertEqual(result["changed"], 1)
            self.assertEqual(len(started), 1)
            self.assertTrue(engine.running)
            self.assertEqual(self._statuses(engine), {"a": ("pending", 0), "b": ("unsupported", 3)})
        finally:
            engine._active.release()

    def test_busy_or_empty_selection_never_resets_backoff(self):
        engine = self._failed_engine(["a"])
        empty = engine.retry_and_start(["does-not-exist"])
        self.assertTrue(empty["success"])
        self.assertFalse(empty["started"])
        self.assertEqual(empty["changed"], 0)
        self.assertFalse(engine.running)
        self.assertEqual(self._statuses(engine)["a"], ("unsupported", 3))
        self.assertTrue(engine._active.acquire(blocking=False))
        try:
            busy = engine.retry_and_start([])
            self.assertFalse(busy["started"])
            self.assertTrue(busy["success"])
            self.assertTrue(busy["queued"])
            self.assertEqual(busy["changed"], 0)
            self.assertEqual(self._statuses(engine)["a"], ("unsupported", 3))
        finally:
            engine.retire()
            engine._active.release()
        self.assertEqual(self._statuses(engine)["a"], ("unsupported", 3))

    def test_worker_start_failure_restores_backoff_and_releases_active_lock(self):
        engine = self._failed_engine(["a", "b"])
        before = {key: engine.store.snapshot()["items"][key] for key in ("a", "b")}
        class RefusingThread:
            def __init__(self, *args, **kwargs):
                pass
            def start(self):
                raise RuntimeError("cannot start thread")
        with patch("raccoonadult.engine.threading.Thread", RefusingThread):
            result = engine.retry_and_start(["a"])
        self.assertFalse(result["success"])
        self.assertFalse(result["started"])
        self.assertEqual(result["changed"], 0)
        self.assertIn("已恢复条目状态", result["message"])
        self.assertFalse(engine.running)
        self.assertIsNone(engine._worker)
        after = engine.store.snapshot()["items"]
        self.assertEqual(after["a"], before["a"])
        self.assertEqual(after["b"], before["b"])
        reloaded = type(engine.store)(engine.store.path).snapshot()["items"]
        self.assertEqual(reloaded["a"], before["a"])

    def test_retired_owner_rejects_all_async_starts_and_keeps_backoff(self):
        engine = self._failed_engine(["a"])
        engine._current_cancel = threading.Event()
        engine.retire()
        with patch("raccoonadult.engine.threading.Thread") as thread:
            scan = engine.start_run()
            manual = engine.start_manual("a", "SSIS-001")
            retry = engine.retry_and_start(["a"])
            self.assertFalse(scan["started"])
            self.assertFalse(manual["started"])
            self.assertFalse(retry["started"])
            self.assertEqual(retry["changed"], 0)
            thread.assert_not_called()
        self.assertFalse(engine.running)
        self.assertEqual(self._statuses(engine)["a"], ("unsupported", 3))

    def test_retire_during_publication_defers_cancel_until_commit_exits(self):
        engine = self.engine(FakeClient([FOUND]))
        token = threading.Event()
        engine._current_cancel = token
        engine._stop = token
        with engine._delivery_commit() as entered:
            self.assertTrue(entered)
            engine.retire()
            self.assertTrue(engine.retired)
            self.assertFalse(token.is_set())
        self.assertTrue(token.is_set())


class DeliveryCommitTest(EngineCase):
    """Stopping is cooperative until publication, then explicitly refused."""

    def _artwork_patches(self, poster="cover"):
        return (patch.object(artwork, "place_metatube_cover", return_value=poster),
                patch.object(artwork, "extract_frame_poster", return_value=None),
                patch.object(artwork, "actor_thumbs", return_value={}),
                patch.object(artwork, "write_metadata_files"))

    def test_stop_and_delivery_commit_are_atomic_at_the_boundary(self):
        engine = self.engine(FakeClient([FOUND]))
        # If cancellation wins, delivery is not entered and the Event remains
        # set for the worker's earlier cooperative checks.
        self.assertIsNotNone(engine._begin_task("scan"))
        try:
            self.assertTrue(engine.stop())
            with engine._delivery_commit() as commit:
                self.assertFalse(commit)
            self.assertTrue(engine._stop.is_set())
        finally:
            engine._end_task()
        # If the commit wins, the same lock makes stop report that it cannot
        # interrupt the write instead of accepting a no-op cancellation.
        self.assertIsNotNone(engine._begin_task("manual"))
        entered, release = threading.Event(), threading.Event()
        results = []
        def worker():
            with engine._delivery_commit() as commit:
                results.append(commit)
                entered.set()
                release.wait(3)
        thread = threading.Thread(target=worker)
        try:
            thread.start()
            self.assertTrue(entered.wait(3))
            self.assertEqual(results, [True])
            self.assertFalse(engine.stop())
            self.assertFalse(engine._stop.is_set())
        finally:
            release.set()
            thread.join(3)
            engine._end_task()
        self.assertFalse(thread.is_alive())
        self.assertEqual(results, [True])

    def test_scan_stop_during_publication_is_refused_and_delivery_completes(self):
        self.download("SSIS-001", "movie.mp4")
        engine = self.engine(FakeClient([FOUND]))
        original_deliver = engine._deliver
        entered, release = threading.Event(), threading.Event()
        outcome = []
        def blocked_deliver(*args, **kwargs):
            entered.set()
            if not release.wait(3):
                raise RuntimeError("test did not release publication")
            return original_deliver(*args, **kwargs)
        def worker():
            try:
                outcome.append(engine.run_once())
            except Exception as exc:
                outcome.append(exc)
        patches = self._artwork_patches()
        with patches[0], patches[1], patches[2], patches[3], \
             patch.object(engine, "_deliver", side_effect=blocked_deliver):
            thread = threading.Thread(target=worker)
            thread.start()
            try:
                self.assertTrue(entered.wait(3))
                self.assertTrue(engine.running)
                # /stop must not claim cancellation while the non-cancellable
                # publication is in flight.
                self.assertFalse(engine.stop())
                self.assertFalse(engine._stop.is_set())
            finally:
                release.set()
                thread.join(3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(len(outcome), 1)
        self.assertIsInstance(outcome[0], dict)
        self.assertEqual(outcome[0]["done"], 1)
        row = engine.status()["items"][0]
        self.assertEqual((row["status"], row["code"]), ("done", "SSIS-001"))
        self.assertTrue((self.root / "library" / "SSIS-001" / "SSIS-001.mp4").is_file())
        self.assertFalse(engine.running)

    def test_manual_stop_during_publication_is_refused_and_record_is_not_failed(self):
        self.download("MIDA-649", "movie.mp4")
        client = ManualClient([NOT_FOUND])
        engine = self.engine(client)
        self.assertEqual(engine.run_once()["failed"], 1)
        key = engine.status()["items"][0]["key"]
        client.answers = [FOUND]
        original_deliver = engine._deliver
        entered, release = threading.Event(), threading.Event()
        def blocked_deliver(*args, **kwargs):
            entered.set()
            if not release.wait(3):
                raise RuntimeError("test did not release publication")
            return original_deliver(*args, **kwargs)
        patches = self._artwork_patches()
        with patches[0], patches[1], patches[2], patches[3], \
             patch.object(engine, "_deliver", side_effect=blocked_deliver):
            queued = engine.start_manual(key, "MIDA-649", "JavBus", "abc123")
            self.assertTrue(queued["started"], queued.get("message"))
            try:
                self.assertTrue(entered.wait(3))
                self.assertEqual(engine.task_kind, "manual")
                self.assertFalse(engine.stop())
                self.assertFalse(engine._stop.is_set())
            finally:
                release.set()
                engine._worker.join(3)
        self.assertFalse(engine._worker.is_alive())
        row = engine.status()["items"][0]
        self.assertEqual((row["status"], row["stage"], row["code"]),
                         ("done", "手动匹配完成", "MIDA-649"))
        self.assertTrue((self.root / "library" / "MIDA-649" / "MIDA-649.mp4").is_file())
        self.assertFalse(engine.running)


class OfficialClient:
    def __init__(self, primary=b"", backdrop=b"", *, primary_error=None):
        self.primary = primary
        self.backdrop = backdrop
        self.primary_error = primary_error
        self.calls = []

    def fetch_primary_image(self, provider, movie_id, **kwargs):
        self.calls.append(("primary", provider, movie_id, kwargs))
        if self.primary_error is not None:
            raise self.primary_error
        return self.primary

    def fetch_backdrop_image(self, provider, movie_id, **kwargs):
        self.calls.append(("backdrop", provider, movie_id, kwargs))
        return self.backdrop


class CoverRefreshTest(EngineCase):
    PRIMARY = b"\xff\xd8\xff\xe0" + b"official-primary" * 2
    BACKDROP = b"\xff\xd8\xff\xe0" + b"official-backdrop" * 2

    def test_refresh_done_row_replaces_artwork_with_official_endpoints(self):
        _engine, _folder, key, library_dir = self.complete()
        client = OfficialClient(self.PRIMARY, self.BACKDROP)
        engine = self.engine(client)
        with patch.object(artwork, "place_metatube_cover",
                          return_value="primary") as place:
            result = engine.refresh_covers(keys=[key])
        self.assertTrue(result["success"])
        self.assertEqual((result["updated"], result["failed"]), (1, 0))
        self.assertEqual(client.calls, [
            ("primary", "javbus", "abc123", {"quality": 90}),
            ("backdrop", "javbus", "abc123", {"quality": 90}),
        ])
        kwargs = place.call_args.kwargs
        self.assertEqual(kwargs["cover_override"], self.PRIMARY)
        self.assertEqual(kwargs["backdrop_override"], self.BACKDROP)
        self.assertTrue(kwargs["refresh_existing"])
        self.assertEqual(place.call_args.args[4], "emby")
        row = engine.status()["items"][0]
        self.assertEqual(row["poster"], "primary")
        self.assertEqual(engine.store.snapshot()["items"][key]["cover_refreshed_at"],
                         10000)
        # The repair endpoint is only for explicit selection; normal scans
        # and the fixture's prior delivery remain untouched.
        self.assertEqual(os.listdir(str(library_dir)), ["SSIS-001.mp4"])

    def test_refresh_failure_keeps_row_poster_and_reports_failure(self):
        engine, _folder, key, _library_dir = self.complete()
        before = engine.store.snapshot()["items"][key].copy()
        client = OfficialClient(primary_error=RuntimeError("provider down"))
        engine = self.engine(client)
        with patch.object(artwork, "fetch_cover",
                          side_effect=artwork.CoverFetchError("raw down")) as fetch, \
                patch.object(artwork, "place_metatube_cover",
                             return_value=None) as place:
            result = engine.refresh_covers(keys=[key])
        self.assertFalse(result["success"])
        self.assertEqual((result["updated"], result["failed"]), (0, 1))
        self.assertIn("没有可用的官方封面", result["results"][0]["message"])
        place.assert_called_once()
        fetch.assert_not_called()
        after = engine.store.snapshot()["items"][key]
        self.assertEqual(after["poster"], before["poster"])
        self.assertNotIn("cover_refreshed_at", after)

    def test_refresh_primary_missing_uses_raw_official_cover_without_frame(self):
        engine, _folder, key, _library_dir = self.complete()
        raw_url = "https://pics.dmm.co.jp/raw-cover.jpg"

        def set_raw_cover(state):
            state["items"][key]["meta"]["cover"] = raw_url
            return True

        self.assertTrue(engine.store.mutate(set_raw_cover))
        client = OfficialClient(primary_error=RuntimeError("primary 404"))
        engine = self.engine(client)
        with patch.object(artwork, "fetch_cover",
                          return_value=b"\xff\xd8\xff\xe0raw-cover") as fetch, \
                patch.object(artwork, "place_metatube_cover",
                             return_value="original") as place:
            result = engine.refresh_covers(keys=[key])
        self.assertTrue(result["success"], result)
        self.assertEqual((result["updated"], result["failed"]), (1, 0))
        # Primary fails, then the raw cover supplies the official backdrop;
        # no face detection, poster guess or local video frame is requested.
        self.assertEqual(client.calls[0][0], "primary")
        self.assertEqual([call[0] for call in client.calls].count("primary"), 1)
        fetch.assert_called_once_with(raw_url, engine.requester)
        kwargs = place.call_args.kwargs
        self.assertIsNone(kwargs["cover_override"])
        self.assertEqual(kwargs["cover_url"], raw_url)
        self.assertTrue(kwargs["refresh_existing"])
        self.assertEqual(kwargs["backdrop_override"],
                         b"\xff\xd8\xff\xe0raw-cover")
        row = engine.store.snapshot()["items"][key]
        self.assertEqual(row["poster"], "original")
        self.assertIn("cover_refreshed_at", row)

    def test_refresh_skips_non_metatube_and_honours_key_filter(self):
        engine, _folder, key, _library_dir = self.complete()

        def alter(state):
            state["items"][key]["meta"]["source"] = "manual"
            return True

        self.assertTrue(engine.store.mutate(alter))
        engine = self.engine(OfficialClient(self.PRIMARY, self.BACKDROP))
        with patch.object(artwork, "place_metatube_cover") as place:
            skipped = engine.refresh_covers(keys=[key])
            unrelated = engine.refresh_covers(keys=["other"])
        self.assertTrue(unrelated["success"])
        self.assertEqual((unrelated["updated"], unrelated["failed"],
                          unrelated["total"]), (0, 0, 0))
        self.assertEqual((skipped["updated"], skipped["skipped"],
                          skipped["failed"]), (0, 1, 0))
        self.assertTrue(skipped["results"][0]["skipped"])
        place.assert_not_called()

    def test_legacy_binding_row_is_rebound_and_uses_matching_root_for_cover(self):
        engine, _folder, key, library_dir = self.complete()
        legacy_id = "legacy-adult-wuma"
        legacy_key = legacy_id + ":" + key.split(":", 1)[1]
        old_row = None

        def migrate(state):
            nonlocal old_row
            old_row = state["items"].pop(key)
            old_row["binding_id"] = legacy_id
            old_row["binding_name"] = "旧下载目录"
            # Records from older releases identified MetaTube only here.
            old_row["meta"].pop("metatube_provider", None)
            old_row["meta"].pop("metatube_movie_id", None)
            old_row["meta"]["metatube_id"] = "javbus:abc123"
            state["items"][legacy_key] = old_row
            return True

        self.assertTrue(engine.store.mutate(migrate))
        # 已完成的历史产物属于与当时目录完全一致的当前唯一绑定，不能继续
        # 挂在已移除的 legacy binding 或分到“未绑定”历史组。
        client = OfficialClient(self.PRIMARY, self.BACKDROP)
        engine = self.engine(client)
        self.assertEqual(len(engine.status()["items"]), 1)
        self.assertEqual(engine.status()["items"][0]["binding_id"], "anime")
        target = library_dir / "SSIS-001-poster.jpg"
        target.write_bytes(b"\xff\xd8\xff\xe0old")
        self.assertEqual(engine.poster_path(key), str(target))
        with patch.object(artwork, "place_metatube_cover",
                          return_value="primary") as place:
            result = engine.refresh_covers(keys=[key])
        self.assertTrue(result["success"])
        self.assertEqual((result["updated"], result["failed"]), (1, 0))
        self.assertEqual(client.calls, [
            ("primary", "javbus", "abc123", {"quality": 90}),
            ("backdrop", "javbus", "abc123", {"quality": 90}),
        ])
        self.assertEqual(place.call_args.args[4], "emby")
        self.assertTrue(place.call_args.kwargs["refresh_existing"])
        row = engine.store.snapshot()["items"][key]
        self.assertEqual(row["binding_id"], "anime")
        self.assertEqual(row["poster"], "primary")

    def test_removed_binding_row_cannot_use_unconfigured_root_for_cover(self):
        engine, _folder, key, _library_dir = self.complete()

        def move_to_unknown_root(state):
            row = state["items"][key]
            row["binding_id"] = "legacy-removed"
            row["lib_dir"] = str(self.root / "former-library" / "SSIS-001")
            return True

        self.assertTrue(engine.store.mutate(move_to_unknown_root))
        self.assertIsNone(engine.poster_path(key))
        client = OfficialClient(self.PRIMARY, self.BACKDROP)
        engine = self.engine(client)
        with patch.object(artwork, "place_metatube_cover") as place:
            result = engine.refresh_covers(keys=[key])
        self.assertEqual((result["updated"], result["failed"]), (0, 1))
        self.assertIn("当前配置中没有可验证", result["results"][0]["message"])
        place.assert_not_called()

    def test_removed_binding_completed_row_can_display_only_verified_local_art(self):
        engine, _folder, key, library_dir = self.complete()
        old_lib = self.root / "former-library" / "SSIS-001"
        old_lib.mkdir(parents=True)
        (library_dir / "SSIS-001.mp4").rename(old_lib / "SSIS-001.mp4")
        cover = old_lib / "SSIS-001-poster.jpg"
        cover.write_bytes(b"\xff\xd8\xff\xe0old")

        def move_to_removed_binding(state):
            row = state["items"][key]
            row["binding_id"] = "b-removed"
            row["lib_dir"] = str(old_lib)
            return True

        self.assertTrue(engine.store.mutate(move_to_removed_binding))
        self.assertEqual(engine.poster_path(key), str(cover))
        # The compatibility read does not authorize an update to the old root.
        client = OfficialClient(self.PRIMARY, self.BACKDROP)
        with patch.object(artwork, "place_metatube_cover") as place:
            result = self.engine(client).refresh_covers(keys=[key])
        self.assertEqual((result["updated"], result["failed"]), (0, 1))
        place.assert_not_called()


class SummaryClient:
    """Cached MetaTube reader plus a deterministic translating endpoint."""

    def __init__(self, cached_plot="", translation=None):
        self.cached_plot = cached_plot
        self.translation = translation
        self.cache_calls = []
        self.translate_calls = []

    def lookup_cached(self, code, **kwargs):
        self.cache_calls.append((code, kwargs))
        if isinstance(self.cached_plot, Exception):
            raise self.cached_plot
        return MetatubeOutcome(MetatubeOutcomeKind.FOUND,
                               {"plot": self.cached_plot, "source": "metatube"})

    def translate(self, text, **kwargs):
        self.translate_calls.append((text, kwargs))
        if isinstance(self.translation, Exception):
            raise self.translation
        if callable(self.translation):
            return self.translation(text, kwargs)
        return self.translation if self.translation is not None else "中文译文：" + text


class SummaryEnrichmentTest(EngineCase):
    RAW_JP = (
        "<p>この作品は東京の街を舞台に、二人の出会いを描く物語です。</p>"
        "<script>window.track = 'secret';</script>"
        "<p>彼らは雨の夜に小さな喫茶店で再会し、"
        "失われた時間を取り戻していきます。"
        "</p><% hiddenTemplate %>"
        "AbCdEfGhIjKlMnOp123456=="
        "<p>ラストシーンまで目が離せない。</p>"
        "1280 ptあと3個カートに入れる"
    )

    def _long_synopsis(self):
        return "".join(
            f"<p>第{i}段落：これは日本語の説明文です。"
            "人物たちの選択と長い旅路が、静かに描かれていきます。</p>"
            for i in range(1, 48))

    def test_prepare_plot_cleans_markup_and_translates_in_bounded_chunks(self):
        def translate(_text, _kwargs):
            translate.calls += 1
            return f"中文译文：第{translate.calls}段"
        translate.calls = 0
        client = SummaryClient(translation=translate)
        self.config.update(translation_mode="summary",
                           translation_engine="googlefree")
        engine = self.engine(client)
        meta = {"source": "metatube", "title": "Original", "plot": self._long_synopsis()}
        out = engine._prepare_meta(meta, types.SimpleNamespace(files=()), "SSIS-001")
        self.assertGreater(len(client.translate_calls), 1)
        self.assertTrue(all(0 < len(text) <= 700
                            for text, _kwargs in client.translate_calls))
        for text, kwargs in client.translate_calls:
            self.assertEqual((kwargs["source"], kwargs["target"]), ("auto", "zh-CN"))
            for bad in ("<p>", "<script>", "AbCd", "カート", "ptあと"):
                self.assertNotIn(bad, text)
        self.assertTrue(out["plot"].startswith("中文译文："))
        self.assertEqual(out["plot"].count("中文译文："), len(client.translate_calls))
        # Preparation never mutates the delivered provider metadata.
        self.assertIn("<p>", meta["plot"])

    def test_translation_retries_once_for_a_transient_failure(self):
        client = SummaryClient(translation=MetatubeNetworkError())
        self.config.update(translation_mode="summary",
                           translation_engine="googlefree")
        engine = self.engine(client)
        sleeps = []
        engine.sleeper = sleeps.append
        # First call fails, retry call also fails -> readable EngineError.
        with self.assertRaises(engine_mod.EngineError) as caught:
            engine._translate_text("日本語の説明です。")
        self.assertIn("网络或服务异常", str(caught.exception))
        self.assertEqual(len(client.translate_calls), 2)
        self.assertEqual(sleeps, [1.0])

        flaky = SummaryClient(translation=MetatubeRateLimitError(1.0))
        def second_works(text, kwargs):
            return "重试后成功"
        flaky.translate_calls = []
        original = flaky.translate
        calls = {"n": 0}
        def translate(text, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                return original(text, **kwargs)
            flaky.translate_calls.append((text, kwargs))
            return second_works(text, kwargs)
        flaky.translate = translate
        engine = self.engine(flaky)
        sleeps = []
        engine.sleeper = sleeps.append
        self.assertEqual(engine._translate_text("日本語の説明です。"), "重试后成功")
        self.assertEqual(calls["n"], 2)
        self.assertEqual(sleeps, [1.0])

    def test_prepare_meta_recovers_missing_plot_from_cached_candidates(self):
        cached = ("幸せな家族の物語。\n\n突然の出来事がすべてを変える。\n"
                  "二人は新しい道を歩み始める。")
        client = SummaryClient(cached_plot=cached, translation="完整的中文剧情简介。")
        self.config.update(translation_mode="summary",
                           translation_engine="googlefree")
        engine = self.engine(client)
        meta = {"source": "metatube", "title": "Original", "plot": ""}
        out = engine._prepare_meta(meta, types.SimpleNamespace(files=()), "SSIS-001")
        self.assertEqual(out["plot"], "完整的中文剧情简介。")
        self.assertEqual(len(client.cache_calls), 1)
        self.assertEqual(client.cache_calls[0][0], "SSIS-001")
        self.assertEqual(client.cache_calls[0][1], {})

    def test_backfill_updates_meta_and_rewrites_nfo_with_sanitised_translation(self):
        initial_engine, _folder, key, library_dir = self.complete()

        def seed_legacy_plot(state):
            state["items"][key]["meta"]["plot"] = self.RAW_JP
            return True

        self.assertTrue(initial_engine.store.mutate(seed_legacy_plot))
        original_title = initial_engine.store.snapshot()["items"][key]["title"]
        self.config.update(translation_mode="summary",
                           translation_engine="googlefree")
        client = SummaryClient(self._long_synopsis(), translation="译文段落。")
        engine = self.engine(client)
        with patch.object(artwork, "prepare_actor_thumbs",
                          return_value=({"甲": "/safe/a.jpg"}, [])) as thumbs, \
             patch.object(artwork, "commit_actor_thumbs") as actor_writer, \
             patch.object(artwork, "write_metadata_files") as writer:
            result = engine.refresh_summaries(keys=[key], limit=10)
        self.assertTrue(result["success"])
        self.assertEqual((result["updated"], result["failed"],
                          result["skipped"], result["total"]), (1, 0, 0, 1))
        self.assertEqual(len(client.cache_calls), 1)
        self.assertGreater(len(client.translate_calls), 1)
        self.assertEqual(writer.call_count, 1)
        args = writer.call_args
        self.assertEqual(args.args[0], str(library_dir))
        self.assertEqual(args.args[1], [str(library_dir / "SSIS-001")])
        self.assertEqual(args.args[2]["plot"], "译文段落。")
        self.assertEqual(args.args[3], "SSIS-001")
        self.assertEqual(args.kwargs["root"], str(self.root / "library"))
        self.assertEqual(args.kwargs["profile"], "emby")
        self.assertIsNone(args.kwargs["episode_map"])
        self.assertEqual(thumbs.call_count, 1)
        actor_writer.assert_called_once_with(
            str(self.root / "library"), {"甲": "/safe/a.jpg"}, [])
        row = engine.store.snapshot()["items"][key]
        self.assertEqual(row["meta"]["plot"], "译文段落。")
        self.assertEqual(row["summary_enriched_at"], 10000)
        self.assertEqual(row["summary_enrich_status"], "translated")
        self.assertEqual(row["title"], original_title)

        # Already-Chinese rows are idempotently skipped in normal mode.
        idle = SummaryClient(cached_plot="should not be read")
        again = self.engine(idle).refresh_summaries(keys=[key])
        self.assertTrue(again["success"])
        self.assertEqual((again["updated"], again["skipped"], again["total"]), (0, 1, 1))
        self.assertEqual(again["results"][0]["status"], "already_chinese")
        self.assertEqual(idle.cache_calls, [])

    def test_backfill_force_rechecks_chinese_row_and_keeps_cleaned_fallback(self):
        engine, _folder, key, _library_dir = self.complete()

        def seed_chinese(state):
            state["items"][key]["meta"]["plot"] = "<p>已有中文剧情。</p>"
            return True

        self.assertTrue(engine.store.mutate(seed_chinese))
        self.config.update(translation_mode="summary",
                           translation_engine="googlefree")
        client = SummaryClient(cached_plot="")
        engine = self.engine(client)
        with patch.object(artwork, "actor_thumbs", return_value={}), \
             patch.object(artwork, "write_metadata_files") as writer:
            result = engine.refresh_summaries(keys=[key], force=True)
        self.assertTrue(result["success"])
        self.assertEqual((result["updated"], result["failed"]), (1, 0))
        self.assertEqual(len(client.cache_calls), 1)
        self.assertEqual(client.translate_calls, [])
        self.assertEqual(writer.call_args.args[2]["plot"], "已有中文剧情。")
        row = engine.store.snapshot()["items"][key]
        self.assertEqual(row["summary_enriched_at"], 10000)
        self.assertEqual(row["summary_enrich_status"], "translated")

    def test_force_rechecks_foreign_legacy_plot_and_uses_cleaned_fallback(self):
        engine, _folder, key, _library_dir = self.complete()

        def seed_foreign(state):
            state["items"][key]["meta"]["plot"] = self.RAW_JP
            return True

        self.assertTrue(engine.store.mutate(seed_foreign))
        self.config.update(translation_mode="summary",
                           translation_engine="googlefree")
        client = SummaryClient(cached_plot="", translation="清洗后翻译的中文。")
        engine = self.engine(client)
        with patch.object(artwork, "actor_thumbs", return_value={}), \
             patch.object(artwork, "write_metadata_files") as writer:
            result = engine.refresh_summaries(keys=[key], force=True)
        self.assertTrue(result["success"])
        self.assertEqual(result["updated"], 1)
        self.assertEqual(len(client.cache_calls), 1)
        self.assertEqual(client.translate_calls[0][0].count("カート"), 0)
        self.assertEqual(writer.call_args.args[2]["plot"], "清洗后翻译的中文。")

    def test_no_source_marks_cooldown_without_rewriting_nfo(self):
        engine, _folder, key, _library_dir = self.complete()

        def empty_plot(state):
            state["items"][key]["meta"]["plot"] = ""
            return True

        self.assertTrue(engine.store.mutate(empty_plot))
        self.config.update(translation_mode="summary",
                           translation_engine="googlefree")
        client = SummaryClient(cached_plot="<p> </p>")
        engine = self.engine(client)
        with patch.object(artwork, "actor_thumbs", return_value={}), \
             patch.object(artwork, "write_metadata_files") as writer:
            first = engine.refresh_summaries(keys=[key])
            second = engine.refresh_summaries(keys=[key])
            self.now += 7 * 86401
            third = engine.refresh_summaries(keys=[key])
        for result in (first, second, third):
            self.assertTrue(result["success"])
            self.assertEqual((result["updated"], result["failed"]), (0, 0))
            self.assertEqual(result["skipped"], 1)
        self.assertEqual(first["results"][0]["status"], "no_source")
        self.assertEqual(len(client.cache_calls), 2)  # second was in cooldown
        writer.assert_not_called()
        row = engine.store.snapshot()["items"][key]
        self.assertEqual(row["summary_enrich_status"], "no_source")
        self.assertEqual(row["meta"]["plot"], "")

    def test_translation_failure_writes_fresh_fallback_once_and_schedules_retry(self):
        initial_engine, _folder, key, _library_dir = self.complete()

        def seed(state):
            state["items"][key]["meta"]["plot"] = ""
            return True

        self.assertTrue(initial_engine.store.mutate(seed))
        self.config.update(translation_mode="summary",
                           translation_engine="googlefree")
        client = SummaryClient(cached_plot=self.RAW_JP,
                               translation=RuntimeError("translator unavailable"))
        engine = self.engine(client)
        with patch.object(artwork, "actor_thumbs", return_value={}), \
             patch.object(artwork, "write_metadata_files") as writer:
            failed = engine.refresh_summaries(keys=[key])
            self.now += 6 * 3600 + 1
            retry_due = engine.refresh_summaries(keys=[key])
            self.now += 3600
            still_cooling = engine.refresh_summaries(keys=[key])
        self.assertFalse(failed["success"])
        self.assertEqual((failed["updated"], failed["failed"]), (0, 1))
        self.assertEqual(failed["results"][0]["status"], "translation_failed")
        # Only the fresh fallback is written.  The 6-hour retry must not rewrite
        # that same untranslated draft into the existing NFO.
        self.assertEqual(writer.call_count, 1)
        plot = writer.call_args.args[2]["plot"]
        self.assertIn("この作品は東京の街を舞台に", plot)
        for bad in ("<p>", "<script>", "AbCd", "カート", "ptあと", "translator unavailable"):
            self.assertNotIn(bad, plot)
        self.assertFalse(retry_due["success"])
        self.assertEqual((still_cooling["updated"], still_cooling["failed"],
                          still_cooling["skipped"], still_cooling["total"]), (0, 0, 1, 1))
        self.assertEqual(still_cooling["results"][0]["status"], "cooldown")
        row = engine.store.snapshot()["items"][key]
        self.assertEqual(row["summary_enrich_status"], "translation_failed")
        self.assertEqual(row["meta"]["plot"], plot)
        self.assertEqual(len(client.cache_calls), 2)

    def test_backfill_requires_translation_mode_and_accepts_non_metatube_source(self):
        engine, _folder, key, _library_dir = self.complete()
        self.config.update(translation_mode="summary",
                           translation_engine="googlefree")
        client = SummaryClient(cached_plot="日本語の紹介",
                               translation="已有中文译文。")
        engine = self.engine(client)
        engine.config["translation_mode"] = "disabled"
        disabled = engine.refresh_summaries(keys=[key], force=True)
        self.assertFalse(disabled["success"])
        self.assertIn("翻译模式", disabled["message"])
        engine.config["translation_mode"] = "summary"

        def make_manual(state):
            state["items"][key]["meta"]["source"] = "javdb"
            state["items"][key]["meta"]["plot"] = "日本語の紹介"
            return True

        self.assertTrue(engine.store.mutate(make_manual))
        # A completed JavDB row is now maintained just like a MetaTube row.
        converted = engine.refresh_summaries(keys=[key], force=True)
        self.assertEqual((converted["attempted"], converted["updated"]), (1, 1))
        self.assertEqual(converted["results"][0]["status"], "translated")
        self.assertEqual(len(client.cache_calls), 0)
        self.assertGreater(len(client.translate_calls), 0)
        self.assertEqual(engine.store.snapshot()["items"][key]["meta"]["source"], "javdb")
        self.assertEqual(engine.refresh_summaries(keys=["missing"], force=True)["total"], 0)
        self.assertEqual(client.cache_calls, [])

    def test_prepare_meta_translates_non_metatube_plot_but_keeps_its_fields(self):
        self.config.update(translation_mode="summary",
                           translation_engine="googlefree")
        client = SummaryClient(translation="统一清洗翻译后的中文简介。")
        engine = self.engine(client)
        meta = {"source": "javdb", "title": "Original Title",
                "plot": self.RAW_JP, "actors": ["演员甲"], "director": "导演",
                "javdb_id": "SSIS-001"}
        out = engine._prepare_meta(
            meta, types.SimpleNamespace(files=("/dl/SSIS-001.mp4",)), "SSIS-001")
        self.assertEqual(out["plot"], "统一清洗翻译后的中文简介。")
        self.assertEqual((out["title"], out["source"], out["director"]),
                         ("Original Title", "javdb", "导演"))
        self.assertEqual(out["actors"], ["演员甲"])
        self.assertEqual(client.cache_calls, [])
        self.assertGreater(len(client.translate_calls), 0)
        for bad in ("<p>", "<script>", "AbCd", "カート"):
            self.assertNotIn(bad, client.translate_calls[0][0])

    def test_non_metatube_empty_plot_can_use_cached_metatube_synopsis(self):
        self.config.update(translation_mode="summary",
                           translation_engine="googlefree")
        client = SummaryClient(cached_plot="日本語のあらすじです。",
                               translation="缓存补全并翻译的中文简介。")
        engine = self.engine(client)
        meta = {"source": "javdb", "title": "Original Title", "plot": "<p> </p>"}
        out = engine._prepare_meta(
            meta, types.SimpleNamespace(files=("/dl/SSIS-001.mp4",)), "SSIS-001")
        self.assertEqual(out["plot"], "缓存补全并翻译的中文简介。")
        self.assertEqual((out["source"], out["title"]), ("javdb", "Original Title"))
        self.assertEqual(len(client.cache_calls), 1)
        self.assertEqual(client.cache_calls[0][0], "SSIS-001")
        self.assertEqual(len(client.translate_calls), 1)

    def test_ordinary_scan_automatically_translates_existing_javdb_nfo(self):
        initial_engine, _folder, key, _library_dir = self.complete()

        def seed(state):
            state["items"][key]["meta"]["source"] = "javdb"
            state["items"][key]["meta"]["plot"] = self.RAW_JP
            state["items"][key]["meta"]["title"] = "Original Title"
            state["items"][key]["title"] = "Original Title"
            return True

        self.assertTrue(initial_engine.store.mutate(seed))
        self.config.update(translation_mode="summary",
                           translation_engine="googlefree")
        client = SummaryClient(translation="普通巡检自动补全的中文简介。")
        engine = self.engine(client)
        with patch.object(artwork, "actor_thumbs", return_value={}), \
             patch.object(artwork, "write_metadata_files") as writer:
            run = engine.run_once()
            again = engine.run_once()
        self.assertEqual((run["summary_attempted"], run["summary_updated"],
                          run["summary_failed"]), (1, 1, 0))
        self.assertEqual(writer.call_count, 1)
        written = writer.call_args.args[2]
        self.assertEqual(written["plot"], "普通巡检自动补全的中文简介。")
        self.assertEqual(written["title"], "Original Title")
        self.assertGreater(len(client.translate_calls), 0)
        self.assertEqual(client.cache_calls, [])
        row = engine.store.snapshot()["items"][key]
        self.assertEqual((row["status"], row["meta"]["source"]), ("done", "javdb"))
        self.assertEqual(row["meta"]["plot"], "普通巡检自动补全的中文简介。")
        self.assertEqual(row["summary_enrich_status"], "translated")
        self.assertEqual(row["summary_enriched_at"], 10000)
        self.assertEqual((again["summary_attempted"], again["summary_updated"]),
                         (0, 0))
        self.assertEqual(writer.call_count, 1)

    def test_auto_maintenance_limit_is_not_starved_by_already_chinese_rows(self):
        initial_engine, _folder, key, _library_dir = self.complete()

        def seed(state):
            original = state["items"][key]
            original["meta"]["source"] = "javdb"
            original["meta"]["plot"] = "已有中文简介，普通巡检必须跳过。"
            for suffix in ("-second", "-third"):
                extra = copy.deepcopy(original)
                extra["name"] = "额外作品" + suffix
                extra["meta"]["source"] = "javdb"
                extra["meta"]["plot"] = self.RAW_JP
                state["items"][key + suffix] = extra
            return True

        self.assertTrue(initial_engine.store.mutate(seed))
        self.config.update(translation_mode="summary",
                           translation_engine="googlefree")
        client = SummaryClient(translation="自动补全的中文简介。")
        engine = self.engine(client)
        with patch.object(artwork, "actor_thumbs", return_value={}), \
             patch.object(artwork, "write_metadata_files") as writer:
            first = engine.run_once()
            second = engine.run_once()
            third = engine.run_once()
        self.assertEqual((first["summary_attempted"], first["summary_updated"]),
                         (1, 1))
        self.assertEqual((second["summary_attempted"], second["summary_updated"]),
                         (1, 1))
        self.assertEqual((third["summary_attempted"], third["summary_updated"]),
                         (0, 0))
        self.assertEqual(third["summary_skipped"], 3)
        self.assertEqual(writer.call_count, 2)
        rows = engine.store.snapshot()["items"]
        self.assertEqual(rows[key]["meta"]["plot"], "已有中文简介，普通巡检必须跳过。")
        for suffix in ("-second", "-third"):
            row = rows[key + suffix]
            self.assertEqual(row["meta"]["plot"], "自动补全的中文简介。")
            self.assertEqual(row["summary_enrich_status"], "translated")
        self.assertEqual(client.cache_calls, [])

    def test_echoed_foreign_translation_is_not_recorded_as_translated(self):
        initial_engine, _folder, key, _library_dir = self.complete()

        def seed(state):
            state["items"][key]["meta"]["plot"] = self.RAW_JP
            return True

        self.assertTrue(initial_engine.store.mutate(seed))
        self.config.update(translation_mode="summary",
                           translation_engine="googlefree")
        client = SummaryClient(translation=lambda text, _kwargs: text)
        engine = self.engine(client)
        with patch.object(artwork, "actor_thumbs", return_value={}), \
             patch.object(artwork, "write_metadata_files") as writer:
            result = engine.refresh_summaries(keys=[key], force=True)
        self.assertFalse(result["success"])
        self.assertEqual((result["updated"], result["failed"]), (0, 1))
        self.assertEqual(result["results"][0]["status"], "translation_failed")
        writer.assert_not_called()
        row = engine.store.snapshot()["items"][key]
        self.assertEqual(row["summary_enrich_status"], "translation_failed")
        self.assertEqual(row["meta"]["plot"], self.RAW_JP)
        self.assertIn("この作品は東京の街を舞台に", row["meta"]["plot"])
        self.assertEqual(row["summary_enrich_error"], "简介翻译失败，已保留原有简介")

    def test_chinese_translation_with_japanese_punctuation_counts_as_translated(self):
        initial_engine, _folder, key, _library_dir = self.complete()

        def seed(state):
            state["items"][key]["meta"]["plot"] = self.RAW_JP
            return True

        self.assertTrue(initial_engine.store.mutate(seed))
        self.config.update(translation_mode="summary",
                           translation_engine="googlefree")
        client = SummaryClient(
            translation=lambda _text, _kwargs: "中文译文・保留作品原名，已翻译完成。")
        engine = self.engine(client)
        with patch.object(artwork, "actor_thumbs", return_value={}), \
             patch.object(artwork, "write_metadata_files"):
            result = engine.refresh_summaries(keys=[key], force=True)
        self.assertTrue(result["success"])
        self.assertEqual((result["updated"], result["failed"]), (1, 0))
        self.assertEqual(result["results"][0]["status"], "translated")
        row = engine.store.snapshot()["items"][key]
        self.assertEqual(row["summary_enrich_status"], "translated")
        self.assertEqual(row["meta"]["plot"], "中文译文・保留作品原名，已翻译完成。")

    def _javdb_engine(self, client):
        self.config.update(translation_mode="summary",
                           translation_engine="googlefree",
                           metatube_enabled=False,
                           javdb_enabled=True, javdb_token="test-token")
        engine = self.engine(client)
        engine._javdb_factory = lambda *_args, **_kwargs: client
        return engine

    def test_new_javdb_scrape_translates_before_writing_nfo(self):
        class Client:
            def __init__(self):
                self.translate_calls = []

            def search(self, code):
                return JavDBOutcome(JavDBOutcomeKind.FOUND, {
                    "title": "Original JavDB Title", "plot": self.raw_jp,
                    "actors": ["演员甲"], "tags": ["剧情"]})

            raw_jp = SummaryEnrichmentTest.RAW_JP

            def translate(self, text, **kwargs):
                self.translate_calls.append((text, kwargs))
                return "新刮削即翻译的中文简介。"

        client = Client()
        engine = self._javdb_engine(client)
        self.download("SSIS-001")
        with patch.object(artwork, "place_metatube_cover", return_value=None), \
             patch.object(artwork, "extract_frame_poster", return_value=None), \
             patch.object(artwork, "actor_thumbs", return_value={}), \
             patch.object(artwork, "write_metadata_files") as writer:
            run = engine.run_once()
        self.assertEqual(run["done"], 1)
        self.assertEqual((run["summary_attempted"], run["summary_updated"]), (0, 0))
        written = writer.call_args.args[2]
        self.assertEqual(written["plot"], "新刮削即翻译的中文简介。")
        self.assertEqual(written["title"], "Original JavDB Title")
        self.assertGreater(len(client.translate_calls), 0)
        for bad in ("<p>", "<script>", "AbCd", "カート"):
            self.assertNotIn(bad, client.translate_calls[0][0])
        row = engine.status()["items"][0]
        stored = engine.store.snapshot()["items"][row["key"]]
        self.assertEqual((stored["meta"]["source"], stored["title"]),
                         ("javdb", "Original JavDB Title"))
        self.assertEqual(stored["summary_enrich_status"], "translated")
        self.assertEqual(stored["summary_enriched_at"], 10000)
        self.assertEqual(stored["meta"]["plot"], "新刮削即翻译的中文简介。")

    def test_new_javdb_translation_failure_is_cooled_and_retried_by_scan(self):
        class Client:
            def __init__(self):
                self.translate_calls = []
                self.raw_jp = SummaryEnrichmentTest.RAW_JP

            def search(self, code):
                return JavDBOutcome(JavDBOutcomeKind.FOUND, {
                    "title": "Original JavDB Title", "plot": self.raw_jp,
                    "actors": ["演员甲"], "tags": ["剧情"]})

            def translate(self, text, **kwargs):
                self.translate_calls.append((text, kwargs))
                raise RuntimeError("translator unavailable")

        client = Client()
        engine = self._javdb_engine(client)
        self.download("SSIS-001")
        with patch.object(artwork, "place_metatube_cover", return_value=None), \
             patch.object(artwork, "extract_frame_poster", return_value=None), \
             patch.object(artwork, "actor_thumbs", return_value={}), \
             patch.object(artwork, "write_metadata_files") as writer:
            first = engine.run_once()
            stored = engine.store.snapshot()["items"][next(iter(engine.store.snapshot()["items"]))]
            self.now += 6 * 3600 + 1
            second = engine.run_once()
        self.assertEqual(first["done"], 1)
        self.assertEqual((first["summary_attempted"], first["summary_failed"]),
                         (0, 0))  # fresh failure is stamped and not retried at once
        self.assertEqual(stored["status"], "done")
        self.assertEqual(stored["summary_enrich_status"], "translation_failed")
        self.assertEqual(stored["summary_enriched_at"], 10000)
        fallback = writer.call_args_list[0].args[2]["plot"]
        self.assertEqual(stored["meta"]["plot"], fallback)
        self.assertIn("この作品は東京の街を舞台に", fallback)
        for bad in ("<p>", "<script>", "AbCd", "カート"):
            self.assertNotIn(bad, fallback)
        self.assertEqual((second["summary_attempted"], second["summary_updated"],
                          second["summary_failed"]), (1, 0, 1))
        # The fresh import writes the cleaned original fallback once.  Its
        # cooldown retry still fails translation, so the existing NFO and
        # stored plot stay untouched rather than being rewritten with the
        # same untranslated draft.
        self.assertEqual(writer.call_count, 1)
        self.assertEqual(writer.call_args_list[0].args[2]["plot"], fallback)
        self.assertEqual(len(client.translate_calls), 2)  # one attempt per scan
        after = engine.store.snapshot()["items"][next(iter(engine.store.snapshot()["items"]))]
        self.assertEqual(after["summary_enrich_status"], "translation_failed")
        self.assertEqual(after["summary_enriched_at"], 10000 + 6 * 3600 + 1)

    def test_new_javdb_empty_plot_is_stamped_no_source_and_waits_for_cooldown(self):
        class Client:
            def __init__(self):
                self.translate_calls = []

            def search(self, code):
                return JavDBOutcome(JavDBOutcomeKind.FOUND, {
                    "title": "Original JavDB Title", "plot": "<p> </p>"})

            def translate(self, text, **kwargs):
                self.translate_calls.append((text, kwargs))
                return "不应调用翻译。"

        client = Client()
        engine = self._javdb_engine(client)
        self.download("SSIS-001")
        with patch.object(artwork, "place_metatube_cover", return_value=None), \
             patch.object(artwork, "extract_frame_poster", return_value=None), \
             patch.object(artwork, "actor_thumbs", return_value={}), \
             patch.object(artwork, "write_metadata_files") as writer:
            first = engine.run_once()
            row = next(iter(engine.store.snapshot()["items"].values()))
            self.now += 7 * 86400
            second = engine.run_once()
            still_cooling = engine.run_once()
        self.assertEqual(first["done"], 1)
        self.assertEqual((first["summary_attempted"], first["summary_failed"]), (0, 0))
        key = next(iter(engine.store.snapshot()["items"]))
        self.assertEqual((row["summary_enrich_status"], row["summary_enriched_at"]),
                         ("no_source", 10000))
        self.assertNotIn("plot", row["meta"])
        self.assertEqual((second["summary_attempted"], second["summary_updated"],
                          second["summary_failed"]), (1, 0, 0))
        self.assertEqual((still_cooling["summary_attempted"],
                          still_cooling["summary_skipped"]), (0, 1))
        self.assertEqual(writer.call_count, 1)
        self.assertEqual(client.translate_calls, [])
        final = engine.store.snapshot()["items"][key]
        self.assertEqual(final["summary_enrich_status"], "no_source")
        self.assertEqual(final["summary_enriched_at"], 10000 + 7 * 86400)


class TitleLocalizationTest(EngineCase):
    SNOS = "SNOS-491 WELCOME BACK 吉高宁々"
    SNIS = ("SNIS-778 让我们在学校里和Arina偷偷地发生令人兴奋的性爱吧 "
            "Arina Hashimoto")

    def _engine(self, mapping, default="错误机器翻译"):
        class Translator:
            def __init__(self):
                self.calls = []

            def translate(self, text, **kwargs):
                self.calls.append((text, kwargs["source"]))
                if kwargs["source"] == "en":
                    return mapping.get(text, text)
                return default

        translator = Translator()
        self.config.update(translation_mode="both",
                           translation_engine="googlefree")
        engine = self.engine(translator)
        engine._client_for_config = lambda: translator
        return engine, translator

    def test_mixed_title_translates_only_latin_prose_and_normalizes_repeated_character(self):
        mapping = {"WELCOME BACK": "欢迎回来"}
        engine, translator = self._engine(mapping)
        localized = engine._localize_title(self.SNOS)
        self.assertEqual(localized, "SNOS-491 欢迎回来 吉高宁宁")
        self.assertEqual(translator.calls, [("WELCOME BACK", "en")])
        # The whole mixed sentence is deliberately never sent to the machine
        # translator: it turns the Japanese name into a different Chinese name.
        self.assertFalse(any(text == self.SNOS for text, _source in translator.calls))

    def test_candidate_detail_localizes_all_display_fields_read_only(self):
        class Translator:
            def __init__(self):
                self.calls = []
                self.mapping = {
                    "WELCOME BACK": "欢迎回来",
                    "WELCOME BACK 吉高寧々": "欢迎回来 吉高宁宁",
                    "吉高寧寧": "吉高宁宁",
                    "吉高寧々": "吉高宁宁",
                    "この作品は東京が舞台です。": "这部作品以东京为舞台。",
                    "エスワン ナンバーワンスタイル": "S1 NO.1风格",
                    "S1 NO.1 STYLE": "S1 NO.1 风格",
                    "新人シリーズ": "新人系列",
                    "監督テスト": "导演测试",
                    "フェラ": "口交",
                    "潮吹き": "潮吹",
                    "独占配信": "独家发布",
                }

            def lookup_identity(self, provider, movie_id):
                return MetatubeOutcome(MetatubeOutcomeKind.FOUND, {
                    "metatube_provider": provider,
                    "metatube_movie_id": movie_id,
                    "title": "WELCOME BACK 吉高寧々",
                    "plot": "この作品は東京が舞台です。",
                    "cover": "https://example.com/cover.jpg",
                    "date": "2026-12-18", "duration": 120,
                    "maker": "エスワン ナンバーワンスタイル",
                    "label": "S1 NO.1 STYLE",
                    "series": "新人シリーズ",
                    "director": "監督テスト",
                    "actors": ["吉高寧々", "三上悠亚"],
                    "tags": ["フェラ", "潮吹き", "独占配信", "4K"],
                })

            def translate(self, text, **kwargs):
                self.calls.append((text, kwargs["source"]))
                return self.mapping.get(text, text)

        client = Translator()
        self.config.update(translation_mode="both",
                           translation_engine="googlefree")
        engine = self.engine(client)
        engine._client_for_config = lambda: client

        result = engine.candidate_detail("JavBus", "abc123")

        self.assertTrue(result["success"])
        item = result["item"]
        self.assertEqual(item["title"], "欢迎回来 吉高宁宁")
        self.assertEqual(item["plot"], "这部作品以东京为舞台。")
        self.assertEqual(item["maker"], "S1 NO.1风格")
        self.assertEqual(item["label"], "S1 NO.1 风格")
        self.assertEqual(item["series"], "新人系列")
        self.assertEqual(item["director"], "导演测试")
        self.assertEqual(item["actors"], ["吉高宁宁", "三上悠亚"])
        self.assertEqual(item["tags"], ["口交", "潮吹", "独家发布", "4K"])
        self.assertEqual(item["localization"], "complete")
        self.assertNotIn("三上悠亚", [text for text, _source in client.calls])
        self.assertNotIn("4K", [text for text, _source in client.calls])
        self.assertFalse(engine.status()["items"])

    def test_candidate_translation_failure_keeps_source_and_reports_partial(self):
        class Translator:
            def lookup_identity(self, provider, movie_id):
                return MetatubeOutcome(MetatubeOutcomeKind.FOUND, {
                    "metatube_provider": provider,
                    "metatube_movie_id": movie_id,
                    "title": "WELCOME BACK 吉高寧々",
                    "plot": "この作品は東京が舞台です。",
                    "maker": "エスワン ナンバーワンスタイル",
                    "actors": ["吉高寧々"], "tags": ["フェラ"],
                })

            def translate(self, text, **kwargs):
                raise MetatubeNetworkError("offline")

        client = Translator()
        self.config.update(translation_mode="both",
                           translation_engine="googlefree")
        engine = self.engine(client)
        engine._client_for_config = lambda: client

        item = engine.candidate_detail("JavBus", "abc123")["item"]

        self.assertEqual(item["title"], "WELCOME BACK 吉高寧々")
        self.assertEqual(item["plot"], "この作品は東京が舞台です。")
        self.assertEqual(item["maker"], "エスワン ナンバーワンスタイル")
        self.assertEqual(item["actors"], ["吉高寧々"])
        self.assertEqual(item["tags"], ["フェラ"])
        self.assertEqual(item["localization"], "partial")

    def test_repeated_latin_name_uses_translated_given_name_from_full_name(self):
        mapping = {
            "Arina Hashimoto": "桥本有菜",
            "Arina": "阿瑞娜",
            "Hashimoto": "桥本",
        }
        engine, translator = self._engine(mapping)
        localized = engine._localize_title(self.SNIS)
        self.assertEqual(
            localized,
            "SNIS-778 让我们在学校里和有菜偷偷地发生令人兴奋的性爱吧 桥本有菜")
        self.assertTrue(all(source == "en" for _text, source in translator.calls))
        self.assertIn("Arina Hashimoto", [text for text, _source in translator.calls])
        self.assertNotIn(self.SNIS, [text for text, _source in translator.calls])

    def test_chinese_title_without_latin_prose_needs_no_translation(self):
        engine, translator = self._engine({})
        original = "ROE-587 我与我心爱的女儿的男朋友进行了大规模的痉挛性行为。"
        self.assertEqual(engine._localize_title(original), original)
        self.assertEqual(translator.calls, [])

    def test_pure_latin_title_uses_normal_whole_text_flow(self):
        engine, translator = self._engine({}, default="原创标题")
        self.assertEqual(engine._localize_title("Original"), "原创标题")
        self.assertEqual(translator.calls, [("Original", "auto")])

    def test_kana_title_prefers_japanese_source(self):
        original = ("MIDV-248 创造了新肥皂社的学生会长澪，穿着调皮的服装大显身手！"
                    "発射无制限サービsu石川澪")
        clean = "MIDV-248 创造了新肥皂社的学生会长澪，穿着调皮的服装大显身手！发射无限制服务石川澪"

        class Translator:
            def __init__(self):
                self.calls = []

            def translate(self, text, **kwargs):
                self.calls.append((text, kwargs["source"]))
                return clean if kwargs["source"] == "ja" else original

        translator = Translator()
        self.config.update(translation_mode="both", translation_engine="googlefree")
        engine = self.engine(translator)
        engine._client_for_config = lambda: translator
        self.assertEqual(engine._localize_title(original), clean)
        self.assertEqual(translator.calls, [(original, "ja")])

    def test_whole_title_translation_rejects_residual_kana(self):
        original = "発射無制限サービス"
        residual = "发射无制限サービsu"
        clean = "发射无限制服务"

        class Translator:
            def __init__(self):
                self.calls = []

            def translate(self, text, **kwargs):
                self.calls.append((text, kwargs["source"]))
                if kwargs["source"] == "en":
                    return clean
                if kwargs["source"] == "auto":
                    return residual
                return original

        translator = Translator()
        self.config.update(translation_mode="both", translation_engine="googlefree")
        engine = self.engine(translator)
        engine._client_for_config = lambda: translator
        self.assertEqual(engine._localize_title(original), clean)
        self.assertEqual([source for _text, source in translator.calls], ["ja", "auto", "en"])

    def test_whole_title_translation_also_localizes_remaining_latin_names(self):
        original = "発射無制限サービス Mio Ishikawa"
        japanese = "发射无限制服务 Mio Ishikawa"
        clean = "发射无限制服务 石川澪"

        class Translator:
            def __init__(self):
                self.calls = []

            def translate(self, text, **kwargs):
                self.calls.append((text, kwargs["source"]))
                if kwargs["source"] == "ja":
                    return japanese
                if kwargs["source"] == "en" and text == "Mio Ishikawa":
                    return "石川澪"
                return text

        translator = Translator()
        self.config.update(translation_mode="both", translation_engine="googlefree")
        engine = self.engine(translator)
        engine._client_for_config = lambda: translator
        self.assertEqual(engine._localize_title(original), clean)
        self.assertEqual(translator.calls, [
            (original, "ja"), ("Mio Ishikawa", "en"),
        ])

    def test_title_only_refresh_localizes_legacy_title_without_rewriting_plot(self):
        initial, _folder, key, _library = self.complete("SNOS-491")

        def seed(state):
            row = state["items"][key]
            row["title"] = self.SNOS
            row["meta"].update(title=self.SNOS, plot="English original plot.",
                               source="javbus")
            return True

        self.assertTrue(initial.store.mutate(seed))
        self.config.update(translation_mode="title",
                           translation_engine="googlefree")

        class Translator:
            def __init__(self):
                self.calls = []

            def translate(self, text, **kwargs):
                self.calls.append((text, kwargs["source"]))
                mapping = {"WELCOME BACK": "欢迎回来"}
                return mapping.get(text, text) if kwargs["source"] == "en" else text

        translator = Translator()
        engine = self.engine(translator)
        with patch.object(artwork, "prepare_actor_thumbs", return_value=({}, [])), \
             patch.object(artwork, "write_metadata_files") as writer:
            result = engine.refresh_summaries(keys=[key], force=True)
        self.assertEqual((result["updated"], result["failed"], result["skipped"]),
                         (1, 0, 0))
        self.assertEqual(result["results"][0]["status"], "title_localized")
        row = engine.store.snapshot()["items"][key]
        self.assertEqual(row["meta"]["title"],
                         "SNOS-491 欢迎回来 吉高宁宁")
        self.assertEqual(row["title"], "SNOS-491 欢迎回来 吉高宁宁")
        status_item = next(item for item in engine.status()["items"]
                           if item["key"] == key)
        self.assertEqual(status_item["title"],
                         "SNOS-491 欢迎回来 吉高宁宁")
        self.assertEqual(row["meta"]["plot"], "English original plot.")
        self.assertNotIn("summary_enriched_at", row)
        self.assertEqual(row["title_localized_at"], 10000)
        self.assertTrue(translator.calls)
        self.assertTrue(all(source == "en" for _text, source in translator.calls))
        written = writer.call_args.args[2]
        self.assertEqual(written["title"], "SNOS-491 欢迎回来 吉高宁宁")
        self.assertEqual(written["plot"], "English original plot.")

    def test_title_only_refresh_skips_other_rows_without_touching_foreign_plot(self):
        initial, _folder, key, _library = self.complete()

        def seed(state):
            state["items"][key]["meta"].update(
                title="已有中文标题", plot="English original plot.",
                source="javbus")
            return True

        self.assertTrue(initial.store.mutate(seed))
        self.config.update(translation_mode="title",
                           translation_engine="googlefree")

        class Translator:
            def translate(self, text, **kwargs):
                raise AssertionError("不需要维护标题时不应调用翻译")

        engine = self.engine(Translator())
        with patch.object(artwork, "write_metadata_files") as writer:
            result = engine.refresh_summaries(keys=[key], force=True)
        self.assertTrue(result["success"])
        self.assertEqual((result["updated"], result["failed"], result["skipped"],
                          result["attempted"]), (0, 0, 1, 0))
        self.assertEqual(result["results"][0]["status"], "title_only")
        row = engine.store.snapshot()["items"][key]
        self.assertEqual(row["meta"]["title"], "已有中文标题")
        self.assertEqual(row["meta"]["plot"], "English original plot.")
        self.assertNotIn("summary_enriched_at", row)
        writer.assert_not_called()


class ChoiceFlowTest(unittest.TestCase):
    setUp = EngineCase.setUp
    tearDown = EngineCase.tearDown
    engine = EngineCase.engine
    download = EngineCase.download
    complete = EngineCase.complete

    def _artwork(self):
        return (
            patch.object(artwork, "place_metatube_cover", return_value=None),
            patch.object(artwork, "extract_frame_poster", return_value=None),
            patch.object(artwork, "actor_thumbs", return_value={}),
            patch.object(artwork, "write_metadata_files"),
        )

    def _replace_source(self, folder, payload):
        shutil.rmtree(folder)
        folder.mkdir(parents=True)
        (folder / "movie.mp4").write_bytes(payload)

    def test_keep_library_skips_new_source_without_touching_files(self):
        engine, folder, key, lib = self.complete()
        old_library = (lib / "SSIS-001.mp4").read_bytes()
        self._replace_source(folder, b"new-version-bytes")
        run = engine.run_once()
        self.assertEqual((run["waiting"], run["done"]), (1, 0))
        row = next(r for r in engine.status()["items"] if r["key"] == key)
        self.assertEqual(row["status"], "choice_required")
        self.assertIn("无法自动判断", row["reason"])
        with patch.object(engine, "start_run", return_value={"started": False}):
            chosen = engine.choose(key, "keep_library")
        self.assertTrue(chosen["success"])
        self.assertTrue(chosen["saved"])
        with patch.object(engine, "start_run", return_value={"started": False}):
            result = engine.run_once()
        row = next(r for r in engine.status()["items"] if r["key"] == key)
        self.assertEqual(result["done"], 0)
        self.assertEqual(row["status"], "skipped")
        self.assertIn("已选择", row["reason"])
        self.assertEqual((lib / "SSIS-001.mp4").read_bytes(), old_library)
        self.assertEqual((folder / "movie.mp4").read_bytes(), b"new-version-bytes")

    def test_use_source_quarantines_old_library_and_delivers_new_hardlink(self):
        engine, folder, key, lib = self.complete()
        old_library = (lib / "SSIS-001.mp4").read_bytes()
        self._replace_source(folder, b"new-version-bytes-longer")
        engine.run_once()
        with patch.object(engine, "start_run", return_value={"started": False}):
            chosen = engine.choose(key, "use_source")
        self.assertTrue(chosen["success"])
        patches = self._artwork()
        with patches[0], patches[1], patches[2], patches[3]:
            result = engine.run_once()
        row = next(r for r in engine.status()["items"] if r["key"] == key)
        self.assertEqual(result["done"], 1)
        self.assertEqual(row["status"], "done")
        self.assertEqual((lib / "SSIS-001.mp4").read_bytes(), b"new-version-bytes-longer")
        self.assertEqual(os.stat(folder / "movie.mp4").st_ino,
                         os.stat(lib / "SSIS-001.mp4").st_ino)
        recovery = self.root / ".raccoonadult-recovery"
        recovered = list(recovery.glob("*-SSIS-001-*"))
        self.assertEqual(len(recovered), 1)
        self.assertEqual((recovered[0] / "SSIS-001.mp4").read_bytes(), old_library)

    def test_same_code_multiple_sources_wait_before_network_or_write(self):
        first = self.download("SSIS-001", "movie.mp4")
        second = self.download("SSIS-001 副本", "movie.mp4")
        (first / "movie.mp4").write_bytes(b"first-source")
        (second / "movie.mp4").write_bytes(b"second-source-is-longer")
        client = FakeClient([FOUND])
        engine = self.engine(client)
        run = engine.run_once()
        self.assertEqual((run["waiting"], run["done"], run["failed"]), (2, 0, 0))
        self.assertEqual(client.calls, [])
        rows = engine.status()["items"]
        self.assertEqual({r["status"] for r in rows}, {"choice_required"})
        self.assertTrue(all([o["value"] for o in r["choice"]["options"]] == ["use_source"]
                            for r in rows))
        self.assertTrue(all(len(r["choice"]["peers"]) == 1 for r in rows))
        self.assertFalse((self.root / "library" / "SSIS-001").exists())


class ActionQueueTest(EngineCase):
    """Mutating UI commands are serialized behind an active scan."""

    def _wait_for(self, predicate, timeout=4.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return True
            time.sleep(0.03)
        return predicate()

    def test_queued_delete_waits_and_runs_after_active_task_releases(self):
        engine, folder, key, lib = self.complete()
        self.addCleanup(engine.retire)
        self.assertIsNotNone(engine._begin_task("scan"))
        queued = engine.delete(key, delete_source=True, delete_destination=True)
        self.assertTrue(queued["success"])
        self.assertTrue(queued["queued"])
        self.assertEqual(engine.status()["queued_actions"], 1)
        time.sleep(0.18)
        self.assertTrue((folder / "movie.mp4").is_file())
        self.assertIn(key, engine.store.snapshot()["items"])
        engine._end_task()
        self.assertTrue(self._wait_for(lambda: key not in engine.store.snapshot()["items"]))
        self.assertEqual(engine.status()["queued_actions"], 0)
        self.assertFalse((folder / "movie.mp4").exists())
        self.assertFalse(lib.exists())
        self.assertFalse(engine.running)

    def test_queued_retry_does_not_reset_backoff_until_it_runs(self):
        engine = self.engine(FakeClient([FOUND]))
        self.addCleanup(engine.retire)

        def seed(state):
            state.setdefault("items", {})["a"] = {
                "status": "failed", "attempts": 3, "next_retry": 99,
                "reason": "temporary", "stage": "delivery", "name": "a",
            }

        engine.store.mutate(seed)
        self.assertIsNotNone(engine._begin_task("scan"))
        queued = engine.retry_and_start(["a"])
        self.assertTrue(queued["success"])
        self.assertTrue(queued["queued"])
        self.assertEqual(engine.store.snapshot()["items"]["a"]["status"], "failed")
        self.assertEqual(engine.store.snapshot()["items"]["a"]["attempts"], 3)
        engine._end_task()
        self.assertTrue(self._wait_for(
            lambda: engine.store.snapshot()["items"]["a"]["status"] == "pending"))
        self.assertEqual(engine.store.snapshot()["items"]["a"]["attempts"], 0)
        self.assertTrue(self._wait_for(lambda: not engine.running))
        self.assertEqual(engine.status()["queued_actions"], 0)

    def test_retire_cancels_queued_delete_before_it_touches_files(self):
        engine, folder, key, lib = self.complete()
        self.assertIsNotNone(engine._begin_task("scan"))
        queued = engine.delete(key, delete_source=True, delete_destination=True)
        self.assertTrue(queued["queued"])
        engine.retire()
        self.assertEqual(engine.status()["queued_actions"], 0)
        engine._end_task()
        time.sleep(0.18)
        self.assertTrue((folder / "movie.mp4").is_file())
        self.assertTrue(lib.exists())
        self.assertIn(key, engine.store.snapshot()["items"])


class DirectoryWatcherTest(EngineCase):
    def test_fallback_ignores_existing_video_content_writes(self):
        from raccoonadult.watch import DirectoryWatcher

        root = self.root / "watch"
        work = root / "SSIS-001"
        work.mkdir(parents=True)
        video = work / "movie.mp4"
        video.write_bytes(b"v1")
        watcher = DirectoryWatcher([root], reconcile_interval=10)
        self.addCleanup(watcher.stop)
        self.assertFalse(watcher.changed(1000))  # baseline is silent
        self.assertFalse(watcher.changed(1001))
        video.write_bytes(b"a larger video payload")
        self.assertFalse(watcher.changed(1012))
        (root / "NEW-002").mkdir()
        self.assertFalse(watcher.changed(1024))
        (root / "NEW-002" / "note.txt").write_text("not a video")
        self.assertFalse(watcher.changed(1025))
        new_video = root / "NEW-002" / "new.mp4"
        new_video.write_bytes(b"new video")
        self.assertTrue(watcher.changed(1036))
        watcher.acknowledge()
        self.assertFalse(watcher.changed(1047))
        renamed = root / "NEW-002" / "renamed.mp4"
        new_video.rename(renamed)
        self.assertFalse(watcher.changed(1058))
        renamed.write_bytes(b"continuing write")
        self.assertFalse(watcher.changed(1069))
        renamed.unlink()
        self.assertFalse(watcher.changed(1080))
        (root / "NEW-002" / "after-delete.mp4").write_bytes(b"another addition")
        self.assertTrue(watcher.changed(1091))

    def test_watchdog_events_only_mark_newly_added_video_paths(self):
        from raccoonadult.watch import DirectoryWatcher

        root = self.root / "watch-events"
        root.mkdir()
        old = root / "old.mp4"
        old.write_bytes(b"old")
        watcher = DirectoryWatcher([root], debounce=0.2)
        self.addCleanup(watcher.stop)
        watcher._known_entries = watcher._scan_entries([str(root)])
        marks = []
        watcher._mark_dirty = lambda: marks.append(1)

        watcher._on_created(str(old), False)              # existing path
        watcher._on_moved(str(old), str(root / "renamed.mp4"), False)
        watcher._on_deleted(str(root / "renamed.mp4"), False)
        self.assertEqual(marks, [])

        part = root / "incoming.part"
        part.write_bytes(b"downloading")
        final = root / "incoming.mp4"
        part.rename(final)
        watcher._on_moved(str(part), str(final), False)
        self.assertEqual(marks, [1])

        marks.clear()
        new_dir = root / "batch"
        nested = new_dir / "nested"
        nested.mkdir(parents=True)
        (nested / "new.mkv").write_bytes(b"new")
        watcher._on_created(str(new_dir), True)
        self.assertEqual(marks, [1])
        marks.clear()
        # A later duplicate event for the same path is ignored.
        watcher._on_created(str(nested / "new.mkv"), False)
        self.assertEqual(marks, [])

    def test_debounced_dirty_signal_keeps_latest_change(self):
        from raccoonadult.watch import DirectoryWatcher

        root = self.root / "dirty"
        root.mkdir()
        watcher = DirectoryWatcher([root], debounce=0.2)
        watcher.available = True
        self.addCleanup(watcher.stop)
        watcher._mark_dirty()
        time.sleep(0.08)
        self.assertFalse(watcher.changed())
        watcher._mark_dirty()
        time.sleep(0.08)
        self.assertFalse(watcher.changed())
        time.sleep(0.18)
        self.assertTrue(watcher.changed())
        watcher.acknowledge()
        self.assertFalse(watcher.changed())


if __name__ == "__main__":
    unittest.main()
