"""Tests for the 0.2 organizing engine.  No real network or ffmpeg is used."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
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
)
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
    def __init__(self, answers, image=b"BADGE-IMAGE"):
        super().__init__(answers)
        self.image = image
        self.image_calls = []

    def fetch_primary_image(self, provider, movie_id, **kwargs):
        self.image_calls.append((provider, movie_id, kwargs))
        if isinstance(self.image, Exception):
            raise self.image
        return self.image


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
        self.assertEqual(status["version"], "0.3.1")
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
        self.assertEqual(plan.stems, ("SSIS-001 S01E01", "SSIS-001 S01E02"))
        self.assertEqual(plan.episode_map, {"SSIS-001 S01E01": (1, 1), "SSIS-001 S01E02": (1, 2)})
        rels = {os.path.relpath(k, entry.path): os.path.basename(v) for k, v in plan.dest_rels.items()}
        self.assertEqual(rels["SSIS-001-CD1.chs.srt"], "SSIS-001 S01E01.chs.srt")
        self.assertEqual(rels["SSIS-001-CD2.ass"], "SSIS-001 S01E02.ass")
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

    def test_multi_video_delivery_writes_episode_nfos_under_library(self):
        """Regression: TV-form episode_map keys must be absolute stems.

        The bare plan keys made artwork target relative ``*.nfo`` paths,
        which failed the library-root safety check during 整理入库.
        """
        self.download("mix", "SSIS-001-CD1.mp4", "SSIS-001-CD2.mp4")
        engine = self.engine(FakeClient([FOUND]))
        with patch.object(artwork, "place_metatube_cover", return_value=None), \
             patch.object(artwork, "extract_frame_poster", return_value=None), \
             patch.object(artwork, "actor_thumbs", return_value={}):
            run = engine.run_once()
            self.assertEqual(run["done"], 1)
            self.assertEqual(run["failed"], 0)
            lib = self.root / "library" / "SSIS-001"
            self.assertTrue((lib / "tvshow.nfo").is_file())
            self.assertTrue((lib / "SSIS-001 S01E01.nfo").is_file())
            self.assertTrue((lib / "SSIS-001 S01E02.nfo").is_file())
            self.assertFalse((lib / "movie.nfo").exists())
            row = engine.status()["items"][0]
            self.assertEqual(row["status"], "done")
            self.assertEqual(row["lib_dir"], str(lib))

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
        self.download("SSIS-001-copy")
        # Both directory names map to the same unique code only if the extra
        # text is not a second code; use two bindings instead would be overkill.
        # Rename second to a same-code alias that resolves equal.
        (self.root / "downloads" / "SSIS-001-copy").rename(self.root / "downloads" / "SSIS-001 副本")
        # "副本" has no code letters, so both resolve SSIS-001.
        binding = compile_bindings(self.config["bindings"]).bindings[0]
        self.assertEqual([code_for_entry(e) for e in discover_downloads(binding)[0]],
                         ["SSIS-001", "SSIS-001"])
        from raccoonadult.metatube import MetatubeNetworkError
        client = FakeClient([MetatubeNetworkError(), FOUND])
        engine = self.engine(client)
        with patch.object(artwork, "place_metatube_cover", return_value=None), \
             patch.object(artwork, "extract_frame_poster", return_value=None), \
             patch.object(artwork, "actor_thumbs", return_value={}), \
             patch.object(artwork, "write_metadata_files"):
            run = engine.run_once()
            self.assertEqual(run["failed"], 1)
            self.assertEqual(run["done"], 1)
            self.assertEqual(len(client.calls), 2)
        status = engine.status()
        failed = [r for r in status["items"] if r["status"] == "failed"]
        self.assertEqual(len(failed), 1)
        self.assertNotIn("未找到", failed[0]["reason"])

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

    def test_existing_different_library_file_is_not_overwritten(self):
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
            self.assertEqual(run["failed"], 1)
            self.assertIn("已存在不同文件", engine.status()["items"][0]["reason"])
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

    def test_delete_record_only_keeps_source_and_library(self):
        engine, folder, key, lib = self.complete()
        result = engine.delete(key)
        self.assertTrue(result["success"])
        self.assertEqual(result["history"], "deleted")
        self.assertEqual(result["source"], "not_requested")
        self.assertEqual(result["destination"], "not_requested")
        self.assertIn("未删除文件", result["message"])
        self.assertTrue((folder / "movie.mp4").is_file())
        self.assertTrue((lib / "SSIS-001.mp4").is_file())
        self.assertEqual(engine.status()["items"], [])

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
        self.assertTrue(engine._active.acquire(blocking=False))
        try:
            busy = engine.delete(key, delete_source=True, delete_destination=True)
        finally:
            engine._active.release()
        self.assertFalse(busy["success"])
        self.assertIn("稍后再删除", busy["message"])
        self.assertTrue((folder / "movie.mp4").is_file())
        missing = engine.delete("no-such-key")
        self.assertFalse(missing["success"])
        self.assertIn("不存在", missing["message"])
        empty = engine.delete("")
        self.assertFalse(empty["success"])
        self.assertIn("缺少", empty["message"])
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
        self.assertEqual(place.call_args.kwargs["cover_override"], b"BADGE-IMAGE")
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


if __name__ == "__main__":
    unittest.main()
