# -*- coding: utf-8 -*-
"""Offline tests for plugin-side auto persistence of JavDB login tokens."""
import importlib.util
import json
import logging
import sys
import threading
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PLUGIN_DIR = ROOT / "plugins.v3" / "raccoonadult"

# The plugin entrypoint imports MoviePilot host modules. Provide the minimal
# host surface it needs so the persistence callback can be tested offline.
if "raccoonadult" not in sys.modules:
    pkg = types.ModuleType("raccoonadult")
    pkg.__path__ = [str(PLUGIN_DIR)]
    sys.modules["raccoonadult"] = pkg
app = types.ModuleType("app")
app.__path__ = []
schemas = types.ModuleType("app.schemas")
schemas.__path__ = []
types_mod = types.ModuleType("app.schemas.types")
types_mod.SystemConfigKey = types.SimpleNamespace(Directories="Directories")
sdk = types.ModuleType("app.sdk")
sdk.__path__ = []
log_mod = types.ModuleType("app.sdk.logging")
log_mod.logger = logging.getLogger("raccoonadult-test")
base_mod = types.ModuleType("app.sdk.plugin")
base_mod._PluginBase = object
app.schemas = schemas
app.sdk = sdk
schemas.types = types_mod
sdk.logging = log_mod
sdk.plugin = base_mod
sys.modules.update({
    "app": app, "app.schemas": schemas, "app.schemas.types": types_mod,
    "app.sdk": sdk, "app.sdk.logging": log_mod, "app.sdk.plugin": base_mod,
})
if "starlette" not in sys.modules:
    starlette = types.ModuleType("starlette")
    starlette.__path__ = []
    responses = types.ModuleType("starlette.responses")
    responses.Response = object
    sys.modules.update({"starlette": starlette, "starlette.responses": responses})

_spec = importlib.util.spec_from_file_location(
    "raccoonadult.__init__", PLUGIN_DIR / "__init__.py",
    submodule_search_locations=[str(PLUGIN_DIR)])
plugin_mod = importlib.util.module_from_spec(_spec)
sys.modules["raccoonadult.__init__"] = plugin_mod
_spec.loader.exec_module(plugin_mod)

from raccoonadult.engine import ScrapeEngine, normalize_config


class JavdbTokenPersistenceTest(unittest.TestCase):
    def _plugin(self, stored):
        plugin = object.__new__(plugin_mod.RaccoonAdult)
        plugin._view_config = dict(plugin_mod.DEFAULT_CONFIG)
        plugin._view_config.update(stored)
        plugin._view_config.update({"javdb_username": "user", "javdb_password": "pass"})
        plugin._engine = None
        plugin._config_write_lock = threading.Lock()
        plugin.writes = []
        plugin.get_config = lambda: dict(stored)
        def update(config):
            plugin.writes.append(dict(config))
            stored.clear()
            stored.update(config)
            return True
        plugin.update_config = update
        return plugin

    def test_generated_token_is_written_without_touching_other_settings(self):
        stored = dict(plugin_mod.DEFAULT_CONFIG)
        stored.update({"enabled": True, "javdb_enabled": True,
                       "javdb_username": "user", "javdb_password": "pass", "run_limit": 9})
        plugin = self._plugin(stored)
        plugin._persist_javdb_token(" fresh-token ")
        self.assertEqual(stored["javdb_token"], "fresh-token")
        self.assertEqual(stored["javdb_password"], "pass")
        self.assertEqual(stored["run_limit"], 9)
        self.assertEqual(plugin._view_config["javdb_token"], "fresh-token")
        self.assertEqual(len(plugin.writes), 1)
        # Replaying the same token must not rewrite the host config.
        plugin._persist_javdb_token("fresh-token")
        self.assertEqual(len(plugin.writes), 1)

    def test_rejected_token_is_cleared_and_next_token_updates_again(self):
        stored = dict(plugin_mod.DEFAULT_CONFIG)
        stored["javdb_token"] = "expired"
        plugin = self._plugin(stored)
        plugin._persist_javdb_token(None)
        self.assertEqual(stored["javdb_token"], "")
        plugin._persist_javdb_token("new-token")
        self.assertEqual(stored["javdb_token"], "new-token")
        self.assertEqual(len(plugin.writes), 2)

    def test_failed_persist_does_not_lie_in_cached_view(self):
        stored = dict(plugin_mod.DEFAULT_CONFIG)
        plugin = self._plugin(stored)
        def fail(_config):
            raise RuntimeError("host unavailable")
        plugin.update_config = fail
        plugin._persist_javdb_token("token")
        self.assertEqual(stored["javdb_token"], "")
        self.assertEqual(plugin._view_config["javdb_token"], "")

    def test_engine_wires_callback_into_real_javdb_client(self):
        seen = []
        engine = ScrapeEngine(normalize_config({
            "javdb_enabled": True, "javdb_username": "user", "javdb_password": "pass",
        }, []), [], "/tmp/raccoon-never-written.json", requester=lambda *a, **k: None,
            client_factory=lambda u, t: None, javdb_token_callback=seen.append)
        client = engine._javdb_client()
        client._notify_token_obtained("auto-token")
        client._notify_token_obtained(None)
        self.assertEqual(seen, ["auto-token", None])


class PluginActionContractsTest(unittest.TestCase):
    class StubEngine:
        def __init__(self, running=False, stop_accepted=True):
            self.running = running
            self.stop_accepted = stop_accepted
            self.retry_calls = []
            self.reprocess_calls = []
            self.stop_calls = []
            self.repair_calls = []
            self.delete_orphan_calls = []

        def retry_and_start(self, keys):
            self.retry_calls.append(keys)
            return {"success": True, "changed": len(keys or []), "started": bool(keys), "message": "ok"}

        def reprocess_and_start(self, keys):
            self.reprocess_calls.append(list(keys or []))
            return {"success": True, "changed": len(keys or []), "started": bool(keys), "message": "ok"}

        def stop(self):
            self.stop_calls.append(True)
            return self.stop_accepted

        def repair_orphans(self, codes, action):
            self.repair_calls.append((list(codes), action))
            return {"success": True, "changed": len(codes), "items": [],
                    "message": "已移入恢复区，可随时从恢复区找回"}

        def delete_orphans(self, codes):
            self.delete_orphan_calls.append(list(codes))
            return {"success": True, "changed": len(codes),
                    "items": [{"code": code, "action": "deleted"} for code in codes],
                    "message": "已永久删除未登记残留目录"}

    def _plugin(self, running=False):
        plugin = object.__new__(plugin_mod.RaccoonAdult)
        plugin._view_config = dict(plugin_mod.DEFAULT_CONFIG)
        plugin._engine = self.StubEngine(running)
        plugin.get_state = lambda: True
        return plugin

    def test_retry_rejects_malformed_keys_without_resetting_anything(self):
        plugin = self._plugin()
        for bad in ("abc", 123, {"a": 1}, [1], [None], [""], ["   "]):
            result = plugin.api_retry({"keys": bad})
            self.assertFalse(result["success"], repr(bad))
            self.assertEqual(result["changed"], 0)
            self.assertFalse(result["started"])
        self.assertEqual(plugin._engine.retry_calls, [])

    def test_orphan_repair_only_accepts_quarantine_with_explicit_directory_names(self):
        plugin = self._plugin()
        for bad in (
            {}, {"codes": ["CLA-285"]}, {"codes": ["CLA-285"], "action": "adopt"},
            {"codes": ["CLA-285"], "action": "restore"}, {"codes": [], "action": "quarantine"},
            {"codes": "CLA-285", "action": "quarantine"}, {"codes": [1], "action": "quarantine"},
            {"codes": ["  "], "action": "quarantine"},
        ):
            result = plugin.api_repair_orphans(bad)
            self.assertFalse(result["success"], repr(bad))
            self.assertEqual(result["changed"], 0)
            self.assertIn("不能恢复为正常刮削记录", result["message"])
        self.assertEqual(plugin._engine.repair_calls, [])

    def test_orphan_repair_forwards_only_quarantine_to_engine(self):
        plugin = self._plugin()
        result = plugin.api_repair_orphans({"codes": ["CLA-285"], "action": "quarantine"})
        self.assertTrue(result["success"])
        self.assertIn("恢复区", result["message"])
        self.assertEqual(plugin._engine.repair_calls, [(["CLA-285"], "quarantine")])

    def test_api_manifest_no_longer_advertises_disk_adoption(self):
        plugin = self._plugin()
        routes = {row["path"]: row["summary"] for row in plugin.get_api()}
        self.assertIn("磁盘产物不能恢复为正常刮削记录", routes["/orphans/repair"])
        self.assertIn("永久删除", routes["/orphans/delete"])
        self.assertIn("不可恢复", routes["/orphans/delete"])

    def test_orphan_delete_rejects_malformed_codes_without_calling_engine(self):
        plugin = self._plugin()
        for bad in (None, {}, {"codes": []}, {"codes": "CLA-285"},
                    {"codes": [1]}, {"codes": ["  "]}, {"codes": ["CLA-285", ""]}):
            result = plugin.api_delete_orphans(bad)
            self.assertFalse(result["success"], repr(bad))
            self.assertEqual(result["changed"], 0)
            self.assertEqual(result["items"], [])
        self.assertEqual(plugin._engine.delete_orphan_calls, [])

    def test_orphan_delete_forwards_explicit_directory_names_to_engine(self):
        plugin = self._plugin()
        result = plugin.api_delete_orphans({"codes": ["CLA-285"]})
        self.assertTrue(result["success"])
        self.assertIn("永久删除", result["message"])
        self.assertEqual(plugin._engine.delete_orphan_calls, [["CLA-285"]])
        self.assertEqual(plugin._engine.repair_calls, [])

    def test_dashboard_offers_quarantine_and_explicit_permanent_delete_for_orphans(self):
        dashboard = (PLUGIN_DIR / "src" / "components" / "ScrapeDashboard.vue").read_text(
            encoding="utf-8")
        self.assertIn("codes: [item.code], action: 'quarantine'", dashboard)
        self.assertIn("`${base.value}/orphans/delete`", dashboard)
        self.assertIn("codes: [item.code],", dashboard)
        self.assertIn("永久删除", dashboard)
        self.assertIn("确认永久删除", dashboard)
        self.assertIn("删除后无法恢复", dashboard)
        self.assertIn("媒体库里有文件、但插件没有记录的文件夹", dashboard)
        self.assertIn("磁盘产物不能恢复成正常刮削记录", (PLUGIN_DIR / "README.md").read_text(
            encoding="utf-8"))
        self.assertNotIn("item.recoverable", dashboard)
        self.assertNotIn("restoreLabel", dashboard)

    def test_retry_preserves_none_empty_and_named_selection(self):
        plugin = self._plugin()
        plugin.api_retry({})
        plugin.api_retry({"keys": []})
        plugin.api_retry({"keys": ["a", "b"]})
        self.assertEqual(plugin._engine.retry_calls, [None, [], ["a", "b"]])

    def test_reprocess_requires_nonempty_explicit_key_list(self):
        plugin = self._plugin()
        for bad in (None, {}, {"keys": None}, {"keys": []}, {"keys": "abc"},
                    {"keys": [1]}, {"keys": [""]}, {"keys": ["   "]},
                    {"keys": ["a", None]}):
            result = plugin.api_reprocess(bad)
            self.assertFalse(result["success"], repr(bad))
            self.assertEqual(result["changed"], 0)
            self.assertFalse(result["started"])
        self.assertEqual(plugin._engine.reprocess_calls, [])
        result = plugin.api_reprocess({"keys": ["a", "b"]})
        self.assertTrue(result["success"])
        self.assertEqual(plugin._engine.reprocess_calls, [["a", "b"]])
        routes = {route["path"]: route for route in plugin.get_api()}
        self.assertEqual(routes["/reprocess"]["endpoint"], plugin.api_reprocess)
        self.assertEqual(routes["/reprocess"]["methods"], ["POST"])

    def test_stop_reports_idle_and_only_signals_a_running_engine(self):
        idle = self._plugin(running=False)
        result = idle.api_stop()
        self.assertFalse(result["stopped"])
        self.assertIn("没有正在运行", result["message"])
        self.assertEqual(idle._engine.stop_calls, [])
        busy = self._plugin(running=True)
        result = busy.api_stop()
        self.assertTrue(result["stopped"])
        self.assertEqual(busy._engine.stop_calls, [True])
        missing = object.__new__(plugin_mod.RaccoonAdult)
        missing._engine = None
        self.assertFalse(missing.api_stop()["stopped"])

    def test_stop_is_not_reported_as_accepted_during_atomic_publication(self):
        publishing = self._plugin(running=True)
        publishing._engine.stop_accepted = False
        result = publishing.api_stop()
        self.assertFalse(result["stopped"])
        self.assertIn("正在写入", result["message"])
        self.assertNotIn("已请求停止", result["message"])
        self.assertEqual(publishing._engine.stop_calls, [True])

    def test_settings_view_derives_name_like_runtime_binding(self):
        plugin = object.__new__(plugin_mod.RaccoonAdult)
        plugin._view_config = dict(plugin_mod.DEFAULT_CONFIG)
        plugin._view_config["bindings"] = [
            {"id": "b1", "name": "", "download_root": "/downloads/Adult/", "library_root": "/library", "enabled": True},
            {"id": "named", "name": "保留名称", "download_root": "/downloads/Other", "library_root": "/library", "enabled": True},
        ]
        view = plugin._settings_view()
        self.assertEqual([row["name"] for row in view["bindings"]], ["Adult", "保留名称"])
        self.assertEqual(view["bindings"][0]["id"], "b1")
        self.assertEqual(view["version"], plugin_mod.RaccoonAdult.plugin_version)

    def test_stop_service_retires_owner_before_requesting_stop(self):
        plugin = object.__new__(plugin_mod.RaccoonAdult)
        calls = []

        class Owner:
            running = False
            def retire(self):
                calls.append("retire")
            def stop(self):
                calls.append("stop")

        plugin._engine = Owner()
        self.assertTrue(plugin.stop_service())
        self.assertEqual(calls, ["retire", "stop"])

    def test_stale_init_cannot_stop_a_newer_generation(self):
        plugin = object.__new__(plugin_mod.RaccoonAdult)
        plugin._reload_lock = threading.Lock()
        plugin._reload_generation = 0
        plugin._reload_pending = False
        plugin._mp_directory_entries = lambda: []

        class Owner:
            def __init__(self, name):
                self.name, self.running = name, True
                self.calls = []

            def retire(self):
                self.calls.append("retire")
                self.running = False

            def stop(self):
                self.calls.append("stop")
                self.running = False

        old, new = Owner("old"), Owner("new")
        new.running = False  # idle successor, still fully usable
        plugin._engine = old

        def install(raw, _directories):
            self.assertEqual(raw["run_limit"], 2)
            plugin._engine = new

        plugin._install_config = install
        # Freeze the older init after it captured old, before it stops that
        # captured owner. The second save then completes fully, including
        # installation of its successor engine.
        original_stop = plugin._stop_owned_engine
        entered, release = threading.Event(), threading.Event()
        captured = [False]

        def pause_first_owner(engine):
            if engine is old and not captured[0]:
                captured[0] = True
                entered.set()
                self.assertTrue(release.wait(5))
            return original_stop(engine)

        plugin._stop_owned_engine = pause_first_owner
        errors = []

        def older_save():
            try:
                plugin.init_plugin({"enabled": True, "run_limit": 1})
            except BaseException as exc:
                errors.append(exc)

        worker = threading.Thread(target=older_save)
        worker.start()
        self.assertTrue(entered.wait(5))
        plugin.init_plugin({"enabled": True, "run_limit": 2})
        self.assertIs(plugin._engine, new)
        self.assertEqual(plugin._reload_generation, 2)
        self.assertFalse(plugin._reload_pending)
        release.set()
        worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(errors, [])
        # The outdated save only touched the engine it captured. The newer
        # idle owner was not retired or stopped and can accept work.
        self.assertIs(plugin._engine, new)
        self.assertEqual(new.calls, [])
        self.assertFalse(new.running)
        self.assertEqual(plugin._reload_generation, 2)
        self.assertFalse(plugin._reload_pending)


class PluginIdentityTest(unittest.TestCase):
    def test_display_name_and_version_are_consistent_across_release_metadata(self):
        plugin = plugin_mod.RaccoonAdult
        registry = json.loads(
            (ROOT / "package.v3.json").read_text(encoding="utf-8"))["RaccoonAdult"]
        package = json.loads(
            (PLUGIN_DIR / "package.json").read_text(encoding="utf-8"))
        lock = json.loads(
            (PLUGIN_DIR / "package-lock.json").read_text(encoding="utf-8"))
        panel = (PLUGIN_DIR / "src" / "components" / "SettingsPanel.vue").read_text(
            encoding="utf-8")
        plugin_readme = (PLUGIN_DIR / "README.md").read_text(encoding="utf-8")
        repo_readme = (ROOT / "README.md").read_text(encoding="utf-8")

        self.assertEqual(plugin.plugin_name, "浣熊成人刮削增强版")
        self.assertEqual(plugin.plugin_version, "0.3.64")
        self.assertEqual(registry["name"], plugin.plugin_name)
        self.assertEqual(registry["version"], plugin.plugin_version)
        self.assertEqual(package["version"], plugin.plugin_version)
        self.assertEqual(lock["version"], plugin.plugin_version)
        self.assertEqual(lock["packages"][""]["version"], plugin.plugin_version)
        self.assertIn(f'<div class="ra-title">{plugin.plugin_name}</div>', panel)
        self.assertTrue(plugin_readme.startswith(
            f"# {plugin.plugin_name} RaccoonAdult {plugin.plugin_version}"))
        self.assertIn(f"[{plugin.plugin_name}](plugins.v3/raccoonadult/README.md) | v{plugin.plugin_version}",
                      repo_readme)
        # 只改展示名称与版本，不改变插件身份或已有配置的命名空间。
        self.assertEqual(plugin.plugin_config_prefix, "raccoonadult_")


class PluginSavedToastTest(unittest.TestCase):
    def test_host_toast_is_called_only_after_confirmed_save(self):
        panel = (PLUGIN_DIR / "src" / "components" / "SettingsPanel.vue").read_text(
            encoding="utf-8")

        self.assertIn("inject('moviepilot:toast', null)", panel)
        self.assertNotIn("<v-snackbar", panel)
        try:
            branch = panel.split(
                "if (ok && loadedSnapshot.value === wantedSignature) {", 1
            )[1].split("} else {", 1)[0]
        except IndexError:
            self.fail("未能定位保存回读确认成功的分支")
        toast_call = "hostToast.success('插件 浣熊成人刮削增强版 配置已保存')"
        self.assertEqual(panel.count(toast_call), 1)
        self.assertIn(toast_call, branch)
        self.assertIn(
            "if (hostToast && typeof hostToast.success === 'function')", branch)
        self.assertLess(
            branch.index("notice.value = savedNotice"),
            branch.index(toast_call),
        )
        self.assertLess(branch.index(toast_call), branch.index("emit('close')"))
        # 没有宿主 Toast 时不能立即关闭，否则唯一的页内成功反馈会消失。
        # 因此整个成功分支中有且仅有一个条件内的 close 调用。
        self.assertEqual(branch.count("emit('close')"), 1)


class DeleteApiContractTest(unittest.TestCase):
    class Engine:
        def __init__(self):
            self.calls = []

        def delete(self, key, **kwargs):
            self.calls.append(("delete", key, kwargs))
            return {"success": True, "message": "ok"}

        def delete_many(self, keys, **kwargs):
            self.calls.append(("delete_many", list(keys), kwargs))
            return {"success": True, "message": "ok"}

    def _plugin(self):
        plugin = object.__new__(plugin_mod.RaccoonAdult)
        plugin._engine = self.Engine()
        return plugin

    def test_single_record_only_reaches_engine_without_file_flags(self):
        plugin = self._plugin()
        result = plugin.api_delete({"key": "SSIS-001", "record_only": True})
        self.assertTrue(result["success"])
        self.assertEqual(plugin._engine.calls, [(
            "delete", "SSIS-001",
            {"delete_source": False, "delete_destination": False,
             "delete_shared_destination": False, "record_only": True},
        )])

    def test_single_rejects_any_file_flag_or_non_boolean_record_only(self):
        plugin = self._plugin()
        for payload in (
            {"key": "SSIS-001", "record_only": True, "delete_source": True},
            {"key": "SSIS-001", "record_only": True, "delete_destination": True},
            {"key": "SSIS-001", "record_only": True,
             "delete_shared_destination": True},
            {"key": "SSIS-001", "record_only": "true"},
            {"key": "SSIS-001", "record_only": 1},
        ):
            result = plugin.api_delete(payload)
            self.assertFalse(result["success"], payload)
            self.assertFalse(result["data"]["success"], payload)
        self.assertEqual(plugin._engine.calls, [])

    def test_batch_record_only_reaches_engine_and_conflicts_are_rejected(self):
        plugin = self._plugin()
        result = plugin.api_batch_delete({"keys": ["a", "b"], "record_only": True})
        self.assertTrue(result["success"])
        self.assertEqual(plugin._engine.calls, [(
            "delete_many", ["a", "b"],
            {"delete_source": False, "delete_destination": False,
             "delete_shared_destination": False, "record_only": True},
        )])
        for payload in (
            {"keys": ["a"], "record_only": True, "delete_source": True},
            {"keys": ["a"], "record_only": True, "delete_destination": True},
            {"keys": ["a"], "record_only": True,
             "delete_shared_destination": True},
            {"keys": ["a"], "record_only": "yes"},
        ):
            result = plugin.api_batch_delete(payload)
            self.assertFalse(result["success"], payload)
            self.assertIn("message", result["data"])
        self.assertEqual(len(plugin._engine.calls), 1)


class ScheduledTickTest(unittest.TestCase):
    class Watcher:
        def __init__(self, changed=False):
            self.dirty = changed
            self.acked = 0

        def changed(self):
            return self.dirty

        def acknowledge(self):
            self.acked += 1

    class Engine:
        def __init__(self, last_run=None, started=True):
            self.running = False
            self.retired = False
            self.last_run = last_run or {"todo": 0, "processed": 0, "aborted": False}
            self.start_result = {"started": started, "message": "busy"}
            self.starts = 0

        def status(self, include_items=True):
            return {"last_run": dict(self.last_run)}

        def start_run(self):
            self.starts += 1
            return dict(self.start_result)

    def _plugin(self, watcher=None, engine=None, startup=False):
        plugin = object.__new__(plugin_mod.RaccoonAdult)
        plugin.get_state = lambda: True
        plugin._watcher = watcher if watcher is not None else self.Watcher()
        plugin._engine = engine if engine is not None else self.Engine()
        plugin._startup_scan_pending = startup
        return plugin

    def test_tick_is_noop_without_change_backlog_or_startup(self):
        watcher, engine = self.Watcher(), self.Engine()
        plugin = self._plugin(watcher, engine)
        plugin._scheduled_tick()
        self.assertEqual(engine.starts, 0)
        self.assertEqual(watcher.acked, 0)

    def test_changed_watcher_starts_and_acknowledges_once(self):
        watcher, engine = self.Watcher(True), self.Engine()
        plugin = self._plugin(watcher, engine)
        plugin._scheduled_tick()
        self.assertEqual(engine.starts, 1)
        self.assertEqual(watcher.acked, 1)

    def test_unfinished_batch_restarts_without_new_filesystem_event(self):
        watcher = self.Watcher(False)
        engine = self.Engine({"todo": 66, "processed": 5, "aborted": False})
        plugin = self._plugin(watcher, engine)
        plugin._scheduled_tick()
        self.assertEqual(engine.starts, 1)
        self.assertEqual(watcher.acked, 1)

    def test_aborted_batch_does_not_auto_resume(self):
        engine = self.Engine({"todo": 66, "processed": 5, "aborted": True})
        plugin = self._plugin(self.Watcher(False), engine)
        plugin._scheduled_tick()
        self.assertEqual(engine.starts, 0)

    def test_startup_scan_runs_once_even_without_events(self):
        watcher, engine = self.Watcher(False), self.Engine()
        plugin = self._plugin(watcher, engine, startup=True)
        plugin._scheduled_tick()
        self.assertEqual(engine.starts, 1)
        self.assertEqual(watcher.acked, 1)
        self.assertFalse(plugin._startup_scan_pending)
        plugin._scheduled_tick()
        self.assertEqual(engine.starts, 1)

    def test_busy_start_keeps_startup_and_dirty_signal_pending(self):
        watcher = self.Watcher(True)
        engine = self.Engine(started=False)
        plugin = self._plugin(watcher, engine, startup=True)
        plugin._scheduled_tick()
        self.assertEqual(engine.starts, 1)
        self.assertEqual(watcher.acked, 0)
        self.assertTrue(plugin._startup_scan_pending)

    def test_running_engine_is_never_started_again(self):
        watcher, engine = self.Watcher(True), self.Engine()
        engine.running = True
        plugin = self._plugin(watcher, engine, startup=True)
        plugin._scheduled_tick()
        self.assertEqual(engine.starts, 0)
        self.assertEqual(watcher.acked, 0)
        self.assertTrue(plugin._startup_scan_pending)


if __name__ == "__main__":
    unittest.main()
