# -*- coding: utf-8 -*-
"""浣熊成人刮削增强版 0.3 —— JavDB / MetaTube / ThePornDB 多源刮削与硬链接入库。"""
import os
import threading
from typing import Any, Dict, List, Optional

from app.schemas.types import SystemConfigKey
from app.sdk.logging import logger
from app.sdk.plugin import _PluginBase
from starlette.responses import Response

from .bindings import effective_specs, legacy_binding_spec, raw_specs
from .engine import (DEFAULT_RUN_LIMIT, DEFAULT_SCAN_INTERVAL, MAX_RUN_LIMIT,
                     MIN_RUN_LIMIT, ScrapeEngine, normalize_config)
from .mediaprofile import normalize_profile
from .metatube_features import DEFAULT_FEATURES
from .watch import DirectoryWatcher

DEFAULT_CONFIG = {
    "enabled": False,
    "delete_torrent_enabled": False,
    "metatube_enabled": True,
    "metatube_url": "",
    "metatube_token": "",
    "javdb_enabled": False,
    "javdb_username": "",
    "javdb_password": "",
    "javdb_token": "",
    "tpdb_enabled": False,
    "tpdb_token": "",
    "bindings": [],
    "media_profile": "feiniu",
    "scan_interval": DEFAULT_SCAN_INTERVAL,
    "run_limit": DEFAULT_RUN_LIMIT,
    **DEFAULT_FEATURES,
}


class RaccoonAdult(_PluginBase):
    plugin_name = "浣熊成人刮削增强版"
    plugin_desc = "JavDB / MetaTube / ThePornDB 多源刮削，多下载/媒体库目录绑定，硬链接入库"
    plugin_icon = "raccoonadult.png"
    plugin_version = "0.3.85"
    plugin_author = "Gentleman-Yuan"
    author_url = "https://github.com/Gentleman-Yuan/MoviePilot-Plugins"
    plugin_config_prefix = "raccoonadult_"
    plugin_order = 50
    auth_level = 1

    def __init__(self) -> None:
        super().__init__()
        self._enabled = False
        self._engine: Optional[ScrapeEngine] = None
        self._watcher: Optional[DirectoryWatcher] = None
        self._view_config: Dict[str, Any] = dict(DEFAULT_CONFIG)
        self._config_write_lock = threading.Lock()
        self._reload_lock = threading.RLock()
        self._reload_generation = 0
        self._reload_pending = False

    # ------------------------- host configuration -------------------------
    def _mp_directory_entries(self) -> List[Dict[str, Any]]:
        try:
            raw = self.systemconfig.get(SystemConfigKey.Directories) or []
        except Exception:
            return []
        entries: List[Dict[str, Any]] = []
        for item in raw if isinstance(raw, list) else []:
            if not isinstance(item, dict):
                continue
            dl = str(item.get("download_path") or "").strip().rstrip("/")
            lib = str(item.get("library_path") or "").strip().rstrip("/")
            if not dl or not lib:
                continue
            name = str(item.get("name") or "").strip()
            key = name or dl
            used = {entry["key"] for entry in entries}
            if key in used:
                suffix = 2
                while f"{key} #{suffix}" in used:
                    suffix += 1
                key = f"{key} #{suffix}"
            entries.append({"key": key, "name": name, "download_path": dl,
                            "library_path": lib,
                            "media_type": str(item.get("media_type") or "").strip()})
        return entries

    @staticmethod
    def _request(method: str, url: str, **kwargs: Any):
        import requests
        return requests.request(method, url, **kwargs)

    def _data_file(self) -> str:
        getter = getattr(self, "get_data_path", None)
        if callable(getter):
            directory = str(getter())
        else:  # unusual host stubs
            directory = os.path.join(os.path.expanduser("~"), ".raccoonadult")
        os.makedirs(directory, exist_ok=True)
        return os.path.join(directory, "state-v2.json")

    def init_plugin(self, config: Optional[Dict[str, Any]] = None) -> None:
        raw = dict(config) if isinstance(config, dict) else {}
        directories = self._mp_directory_entries()
        with self._reload_lock:
            self._reload_generation = int(getattr(self, "_reload_generation", 0)) + 1
            generation = self._reload_generation
            old_engine = getattr(self, "_engine", None)
            old_watcher = getattr(self, "_watcher", None)
            self._watcher = None
        self._stop_owned_watcher(old_watcher)
        # Host calls init_plugin again after every save.  A slow scrape may
        # outlive the short join in stop(); never replace its StateStore with
        # a second engine while that work is still alive.  Remember only the
        # latest saved configuration and install it once the old owner exits.
        # Only the owner captured above may be stopped here.  A newer save
        # may already have replaced it with an active engine; the public
        # ``stop_service`` acts on *current* state and would retire that
        # unrelated successor when this older call resumes.
        self._stop_owned_engine(old_engine)
        if old_engine is not None and bool(getattr(old_engine, "running", False)):
            self._schedule_reload(generation, old_engine, raw, directories)
            return
        with self._reload_lock:
            if generation != self._reload_generation:
                return
            self._install_config(raw, directories)
            self._reload_pending = False

    def _schedule_reload(self, generation: int, old_engine: Any,
                         raw: Dict[str, Any], directories: List[Dict[str, Any]]) -> None:
        with self._reload_lock:
            if generation != self._reload_generation:
                return
            self._reload_pending = True

        def finish_when_idle() -> None:
            while bool(getattr(old_engine, "running", False)):
                threading.Event().wait(0.05)
            with self._reload_lock:
                if generation != self._reload_generation:
                    return
                # The old worker has released its active lock.  Its final
                # state save is on disk, so the replacement loads fresh state.
                try:
                    self._install_config(raw, directories)
                finally:
                    # A stale waiter never owns the newest pending flag.
                    if generation == self._reload_generation:
                        self._reload_pending = False
                logger.info("浣熊：旧任务已结束，新保存的配置已生效")

        threading.Thread(target=finish_when_idle, name="RaccoonAdultReload",
                         daemon=True).start()

    def _install_config(self, raw: Dict[str, Any],
                        directories: List[Dict[str, Any]]) -> None:
        normalized = normalize_config(raw, directories)
        # Upgrade the 0.1.x single directory pick on the first read.  No old
        # account, token, cookie or scraper credential is copied.
        if not raw_specs(raw):
            legacy = legacy_binding_spec(raw, directories)
            if legacy:
                normalized["bindings"] = [legacy]
        enabled = bool(raw.get("enabled"))
        view = {key: normalized.get(key, default)
                for key, default in DEFAULT_CONFIG.items()}
        # Keep an invalid URL visible so the user can correct it in the form.
        view["metatube_url"] = (normalized.get("metatube_url")
                                or str(raw.get("metatube_url")
                                       or raw.get("adult_metatube_url") or ""))
        view["bindings"] = effective_specs(
            {"bindings": normalized.get("bindings") or []}, directories)
        view["enabled"] = enabled
        try:
            engine = ScrapeEngine(raw, directories, self._data_file(),
                                  requester=self._request, logger=logger,
                                  version=self.plugin_version,
                                  javdb_token_callback=self._persist_javdb_token)
        except Exception as exc:
            logger.error(f"浣熊 {self.plugin_version} 初始化失败：{type(exc).__name__}: {exc}")
            engine = None
        self._enabled = enabled
        self._view_config = view
        self._engine = engine
        if engine is not None and enabled:
            try:
                engine.prepare_canonical_asset_normalization()
            except Exception as exc:
                logger.warning(f"浣熊 历史文件规范整理排队失败：{type(exc).__name__}: {exc}")
        self._stop_owned_watcher(getattr(self, "_watcher", None))
        roots: List[str] = []
        for binding in view.get("bindings") or []:
            if not isinstance(binding, dict) or not binding.get("enabled", True):
                continue
            root = str(binding.get("download_root")
                       or binding.get("download_path") or "").strip()
            if root and root not in roots:
                roots.append(root)
        watcher: Optional[DirectoryWatcher] = None
        if engine is not None and enabled and roots:
            watcher = DirectoryWatcher(roots, logger=logger)
            try:
                watcher.start()
            except Exception as exc:
                logger.warning(f"浣熊 目录事件监听启动失败：{type(exc).__name__}: {exc}")
        self._watcher = watcher
        # 插件重载/容器重启期间落盘的文件不会产生 watcher 事件；启动后补一次
        # 扫描，已有且清单未变的完成记录会被直接跳过。
        self._startup_scan_pending = watcher is not None

    def _persist_javdb_token(self, token: Optional[str]) -> None:
        """Persist a JavDB token generated (or invalidated) by the client.

        The settings UI only collects the account/password.  JavDBClient logs
        in through its captcha flow and hands the fresh token (or ``None``
        after the API rejects an old token) to this callback.  Writing it to
        the host config keeps the field current across plugin reloads without
        asking the user to copy a token by hand.
        """
        new = token.strip() if isinstance(token, str) else ""
        current = str(self._view_config.get("javdb_token") or "").strip()
        if new == current:
            return
        with self._config_write_lock:
            current = str(self._view_config.get("javdb_token") or "").strip()
            if new == current:
                return
            try:
                stored = self.get_config()
                config = dict(stored) if isinstance(stored, dict) else dict(self._view_config)
                config["javdb_token"] = new
                written = self.update_config(config)
                if written is False:
                    raise RuntimeError("宿主未接受配置写入")
            except Exception as exc:
                logger.warning(f"浣熊 保存 JavDB 自动登录令牌失败：{type(exc).__name__}: {exc}")
                return
            self._view_config["javdb_token"] = new
            if self._engine is not None:
                self._engine.config["javdb_token"] = new
            logger.info("浣熊 JavDB 登录令牌已自动更新并保存" if new
                        else "浣熊 JavDB 旧登录令牌已失效并清除，将尝试重新自动登录")

    # ------------------------- Vue Federation contract -------------------------
    @staticmethod
    def get_render_mode():
        return "vue", "dist/assets"

    def get_form(self):
        return [], dict(self._view_config)

    def get_page(self):
        return []

    def get_sidebar_nav(self) -> List[Dict[str, Any]]:
        if not self.get_state():
            return []
        return [{
            "nav_key": "main",
            "title": "浣熊刮削",
            "icon": "mdi-movie-open-cog",
            "section": "organize",
            "permission": "manage",
            "order": 62,
        }]

    def get_service(self) -> List[Dict[str, Any]]:
        if not self.get_state() or self._engine is None:
            return []
        if not self._engine.status(include_items=False).get("configured"):
            return []
        return [{
            "id": "RaccoonAdultTick", "name": "浣熊多源刮削新增监听触发",
            "trigger": "interval", "func": self._scheduled_tick,
            "kwargs": {"seconds": int(
                self._view_config.get("scan_interval") or DEFAULT_SCAN_INTERVAL)},
        }]

    def _scheduled_tick(self) -> None:
        if not self.get_state() or self._engine is None:
            return
        try:
            if self._engine.running:
                return
            watcher = self._watcher
            if watcher is None:
                return
            last_run = self._engine.status(include_items=False).get("last_run") or {}
            try:
                backlog = not bool(last_run.get("aborted")) and (
                    int(last_run.get("todo") or 0) > int(last_run.get("processed") or 0))
            except (TypeError, ValueError):
                backlog = False
            startup = bool(getattr(self, "_startup_scan_pending", False))
            if not watcher.changed() and not backlog and not startup:
                return
            started = self._engine.start_run()
            if started.get("started"):
                self._startup_scan_pending = False
                watcher.acknowledge()
            elif self._engine.retired:
                return
            else:
                logger.info(f"浣熊 检测到待扫描视频或未完成批次，但暂未启动整理：{started.get('message')}")
        except Exception as exc:
            logger.error(f"浣熊 新增监听调度异常：{type(exc).__name__}: {exc}")

    def get_state(self) -> bool:
        return bool(self._enabled)

    def stop_service(self) -> bool:
        self._stop_owned_watcher(getattr(self, "_watcher", None))
        self._watcher = None
        return self._stop_owned_engine(getattr(self, "_engine", None))

    @staticmethod
    def _stop_owned_watcher(watcher: Any) -> None:
        if watcher is None:
            return
        try:
            watcher.stop()
        except Exception:
            pass

    def _stop_owned_engine(self, engine: Any) -> bool:
        """Retire exactly the given owner, never whichever engine is current."""
        if engine is None:
            return True
        # Fence first: a save can be waiting for this owner's final save to
        # finish, and no API or scheduled scan may start it again meanwhile.
        retire = getattr(engine, "retire", None)
        if callable(retire):
            retire()
        try:
            engine.stop()
        except Exception:
            pass
        return not bool(getattr(engine, "running", False))

    # ------------------------- authenticated host API -------------------------
    def get_api(self) -> List[Dict[str, Any]]:
        # auth=bear accepts the browser's logged-in JWT as well as X-API-KEY.
        return [
            {"path": "/status", "endpoint": self.api_status, "methods": ["GET"],
             "auth": "bear", "summary": "浣熊刮削状态与明细"},
            {"path": "/run", "endpoint": self.api_run, "methods": ["POST"],
             "auth": "bear", "summary": "立即执行一轮整理"},
            {"path": "/stop", "endpoint": self.api_stop, "methods": ["POST"],
             "auth": "bear", "summary": "停止当前整理"},
            {"path": "/retry", "endpoint": self.api_retry, "methods": ["POST"],
             "auth": "bear", "summary": "重试失败条目"},
            {"path": "/reprocess", "endpoint": self.api_reprocess, "methods": ["POST"],
             "auth": "bear", "summary": "重新整理选中的记录（包括已完成条目）"},
            {"path": "/choice", "endpoint": self.api_choice, "methods": ["POST"],
             "auth": "bear", "summary": "处理同番号待选择记录：使用下载源或保留媒体库"},
            {"path": "/items", "endpoint": self.api_delete, "methods": ["DELETE"],
             "auth": "bear", "summary": "删除刮削记录；独占媒体库目录默认移入恢复区"},
            {"path": "/items/batch-delete", "endpoint": self.api_batch_delete, "methods": ["POST"],
             "auth": "bear", "summary": "批量删除刮削记录；独占媒体库目录默认移入恢复区"},
            {"path": "/orphans", "endpoint": self.api_orphans, "methods": ["GET"],
             "auth": "bear", "summary": "只读检查无刮削记录的媒体库目录"},
            {"path": "/orphans/repair", "endpoint": self.api_repair_orphans, "methods": ["POST"],
             "auth": "bear", "summary": "将未登记的媒体库残留目录移入恢复区；磁盘产物不能恢复为正常刮削记录"},
            {"path": "/orphans/delete", "endpoint": self.api_delete_orphans, "methods": ["POST"],
             "auth": "bear", "summary": "永久删除明确选中的未登记媒体库残留目录，不可恢复"},
            {"path": "/search", "endpoint": self.api_search, "methods": ["POST"],
             "auth": "bear", "summary": "搜索多源候选影片"},
            {"path": "/candidate", "endpoint": self.api_candidate, "methods": ["POST"],
            "auth": "bear", "summary": "只读获取候选影片详情以比较标题与简介"},
            {"path": "/manual_match", "endpoint": self.api_manual_match, "methods": ["POST"],
             "auth": "bear", "summary": "按指定番号或候选条目重新匹配"},
            {"path": "/settings", "endpoint": self.api_settings, "methods": ["GET"],
             "auth": "bear", "summary": "读取前端配置初值"},
            {"path": "/self_check", "endpoint": self.api_self_check, "methods": ["GET"],
             "auth": "bear", "summary": "部署自检"},
            {"path": "/poster", "endpoint": self.api_poster, "methods": ["GET"],
             "auth": "bear", "summary": "读取已入库条目的封面缩略图",
             "response_model": None, "response_class": Response,
             "responses": {200: {"content": {"image/jpeg": {"schema": {"type": "string", "format": "binary"}}}}}},
            {"path": "/covers/refresh", "endpoint": self.api_refresh_covers, "methods": ["POST"],
             "auth": "bear", "summary": "重新获取已入库条目的 MetaTube 官方海报与背景图"},
            {"path": "/summaries/refresh", "endpoint": self.api_refresh_summaries, "methods": ["POST"],
             "auth": "bear", "summary": "清洗并翻译已入库条目的 MetaTube 简介，写回 NFO"},
        ]

    def api_poster(self, key: str = "") -> Response:
        """Serve a recorded work's local poster as a native image response."""
        if self._engine is None or not self.get_state():
            return Response(status_code=404)
        path = self._engine.poster_path(key)
        if path is None:
            return Response(status_code=404)
        try:
            with open(path, "rb") as fh:
                data = fh.read(24 * 1024 * 1024 + 1)
        except OSError:
            return Response(status_code=404)
        if not data or len(data) > 24 * 1024 * 1024:
            return Response(status_code=404)
        if data[:3] == b"\xff\xd8\xff":
            media_type = "image/jpeg"
        elif data[:8] == b"\x89PNG\r\n\x1a\n":
            media_type = "image/png"
        elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            media_type = "image/webp"
        else:
            return Response(status_code=404)
        return Response(content=data, media_type=media_type, headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        })

    def api_refresh_covers(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if self._engine is None:
            return {"success": False, "message": "引擎尚未初始化", "data": None}
        if not self.get_state():
            return {"success": False, "message": "插件未启用", "data": None}
        body = payload if isinstance(payload, dict) else {}
        keys = body.get("keys")
        if keys is not None and (
                not isinstance(keys, list)
                or not all(isinstance(key, str) and key for key in keys)):
            return {"success": False, "message": "keys 必须是记录键列表", "data": None}
        result = self._engine.refresh_covers(
            keys, body.get("limit", 200))
        return {"success": bool(result.get("success")),
                "message": str(result.get("message") or ""), "data": result}

    def api_refresh_summaries(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Backfill readable synopses for existing works (explicit, not a scan)."""
        if self._engine is None:
            return {"success": False, "message": "引擎尚未初始化", "data": None}
        if not self.get_state():
            return {"success": False, "message": "插件未启用", "data": None}
        body = payload if isinstance(payload, dict) else {}
        keys = body.get("keys")
        if keys is not None and (
                not isinstance(keys, list)
                or not all(isinstance(key, str) and key for key in keys)):
            return {"success": False, "message": "keys 必须是记录键列表", "data": None}
        force = body.get("force", False)
        if not isinstance(force, bool):
            return {"success": False, "message": "force 必须是布尔值", "data": None}
        result = self._engine.refresh_summaries(
            keys, body.get("limit", 200), force)
        return {"success": bool(result.get("success")),
                "message": str(result.get("message") or ""), "data": result}

    def api_status(self, summary: int = 0) -> Dict[str, Any]:
        if self._engine is None:
            return {"version": self.plugin_version, "enabled": self.get_state(),
                    "running": False, "items": [], "logs": [], "counts": {},
                    "problems": ["引擎尚未初始化"], "configured": False}
        status = self._engine.status(include_items=not bool(summary))
        status["enabled"] = self.get_state()
        if not self.get_state():
            status["problems"] = list(status.get("problems") or []) + ["插件未启用"]
        return status

    def api_orphans(self) -> Dict[str, Any]:
        if self._engine is None:
            return {"success": False, "items": [], "total": 0,
                    "message": "引擎尚未初始化"}
        if not self.get_state():
            return {"success": False, "items": [], "total": 0,
                    "message": "插件未启用"}
        return self._engine.library_orphans()

    def api_repair_orphans(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if self._engine is None:
            return {"success": False, "changed": 0, "items": [],
                    "message": "引擎尚未初始化"}
        if not self.get_state():
            return {"success": False, "changed": 0, "items": [],
                    "message": "插件未启用"}
        body = payload if isinstance(payload, dict) else {}
        action = body.get("action")
        codes = body.get("codes")
        if action != "quarantine" or not isinstance(codes, list) \
                or not codes or not all(
                    isinstance(code, str) and code.strip() for code in codes):
            return {"success": False, "changed": 0, "items": [],
                    "message": "只能将未登记残留目录移入恢复区（action=quarantine）；磁盘产物不能恢复为正常刮削记录，codes 必须是非空目录名称列表"}
        result = self._engine.repair_orphans(codes, action)
        return {"success": bool(result.get("success")),
                "message": str(result.get("message") or ""),
                "data": result}

    def api_delete_orphans(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if self._engine is None:
            return {"success": False, "changed": 0, "items": [],
                    "message": "引擎尚未初始化"}
        if not self.get_state():
            return {"success": False, "changed": 0, "items": [],
                    "message": "插件未启用"}
        body = payload if isinstance(payload, dict) else {}
        codes = body.get("codes")
        if not isinstance(codes, list) or not codes or not all(
                isinstance(code, str) and code.strip() for code in codes):
            return {"success": False, "changed": 0, "items": [],
                    "message": "codes 必须是非空的孤立目录名称列表"}
        result = self._engine.delete_orphans(codes)
        return {"success": bool(result.get("success")),
                "message": str(result.get("message") or ""),
                "data": result}

    def api_run(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if self._engine is None:
            return {"started": False, "message": "引擎尚未初始化"}
        if not self.get_state():
            return {"started": False, "message": "插件未启用"}
        body = payload if isinstance(payload, dict) else {}
        limit = body.get("limit")
        try:
            limit = None if limit in (None, "") else max(
                MIN_RUN_LIMIT, min(int(limit), MAX_RUN_LIMIT))
        except (TypeError, ValueError):
            return {"started": False, "message": "单轮条数必须是整数"}
        return self._engine.start_run(force=bool(body.get("force")), limit=limit)

    def api_stop(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if self._engine is None:
            return {"stopped": False, "message": "引擎尚未初始化"}
        if not self._engine.running:
            return {"stopped": False, "message": "当前没有正在运行的任务"}
        accepted = self._engine.stop()
        if accepted is False:
            return {"stopped": False,
                    "message": "当前任务正在写入或执行同步操作，暂不能中止，请等待本轮结束"}
        return {"stopped": True, "message": "已请求停止；进行中的网络请求结束后生效"}

    def api_retry(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if self._engine is None:
            return {"success": False, "message": "引擎尚未初始化"}
        if not self.get_state():
            return {"success": False, "changed": 0, "started": False, "message": "插件未启用"}
        body = payload if isinstance(payload, dict) else {}
        keys = body.get("keys")
        # 省略 keys 才表示全部；显式传入的列表必须严格合法，空列表不重置任何项。
        if keys is not None and (
                not isinstance(keys, list)
                or not all(isinstance(key, str) and key.strip() for key in keys)):
            return {"success": False, "changed": 0, "started": False,
                    "message": "keys 必须是由非空字符串组成的记录键列表"}
        return self._engine.retry_and_start(keys)

    def api_reprocess(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if self._engine is None:
            return {"success": False, "changed": 0, "started": False,
                    "message": "引擎尚未初始化"}
        if not self.get_state():
            return {"success": False, "changed": 0, "started": False, "message": "插件未启用"}
        body = payload if isinstance(payload, dict) else {}
        keys = body.get("keys")
        if (not isinstance(keys, list) or not keys
                or not all(isinstance(key, str) and key.strip() for key in keys)):
            return {"success": False, "changed": 0, "started": False,
                    "message": "keys 必须是由非空字符串组成的记录键列表"}
        return self._engine.reprocess_and_start(keys)

    def api_choice(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if self._engine is None:
            return {"success": False, "message": "引擎尚未初始化"}
        if not self.get_state():
            return {"success": False, "message": "插件未启用"}
        if not isinstance(payload, dict):
            return {"success": False, "message": "请选择要处理的记录与处理方式"}
        return self._engine.choose(
            str(payload.get("key") or ""), str(payload.get("action") or ""))

    def api_delete(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        def fail(message: str) -> Dict[str, Any]:
            return {"success": False, "message": message,
                    "data": {"success": False, "message": message,
                             "history": "retained", "source": "not_requested",
                             "destination": "not_requested"}}

        if self._engine is None:
            return fail("引擎尚未初始化")
        if payload is not None and not isinstance(payload, dict):
            return fail("删除参数格式无效")
        body = payload or {}
        delete_source = body.get("delete_source", False)
        delete_destination = body.get("delete_destination", False)
        delete_shared_destination = body.get("delete_shared_destination", False)
        record_only = body.get("record_only", False)
        if (not isinstance(delete_source, bool)
                or not isinstance(delete_destination, bool)
                or not isinstance(delete_shared_destination, bool)
                or not isinstance(record_only, bool)):
            return fail("是否删除文件的参数必须是布尔值")
        if record_only and (delete_source or delete_destination
                            or delete_shared_destination):
            return fail("仅删除转移记录不能同时删除源文件或媒体库文件")
        result = self._engine.delete(
            body.get("key") if isinstance(body.get("key"), str) else "",
            delete_source=delete_source, delete_destination=delete_destination,
            delete_shared_destination=delete_shared_destination,
            record_only=record_only)
        return {"success": bool(result.get("success")),
                "message": str(result.get("message") or ""), "data": result}

    def api_batch_delete(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        def fail(message: str) -> Dict[str, Any]:
            return {"success": False, "message": message,
                    "data": {"success": False, "queued": False, "message": message,
                             "total": 0, "deleted": 0, "failed": 0,
                             "deleted_keys": [], "failures": []}}

        if self._engine is None:
            return fail("引擎尚未初始化")
        if not isinstance(payload, dict):
            return fail("批量删除参数格式无效")
        keys = payload.get("keys")
        if (not isinstance(keys, list) or not keys
                or not all(isinstance(key, str) and key.strip() for key in keys)):
            return fail("keys 必须是由非空字符串组成的记录键列表")
        delete_source = payload.get("delete_source", False)
        delete_destination = payload.get("delete_destination", False)
        delete_shared_destination = payload.get("delete_shared_destination", False)
        record_only = payload.get("record_only", False)
        if (not isinstance(delete_source, bool)
                or not isinstance(delete_destination, bool)
                or not isinstance(delete_shared_destination, bool)
                or not isinstance(record_only, bool)):
            return fail("是否删除文件的参数必须是布尔值")
        if record_only and (delete_source or delete_destination
                            or delete_shared_destination):
            return fail("仅删除转移记录不能同时删除源文件或媒体库文件")
        result = self._engine.delete_many(
            keys, delete_source=delete_source, delete_destination=delete_destination,
            delete_shared_destination=delete_shared_destination,
            record_only=record_only)
        return {"success": bool(result.get("success")),
                "message": str(result.get("message") or ""), "data": result}

    def api_search(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if self._engine is None:
            return {"success": False, "items": [], "message": "引擎尚未初始化"}
        body = payload if isinstance(payload, dict) else {}
        query = body.get("query")
        if not isinstance(query, str):
            return {"success": False, "items": [], "message": "请输入要搜索的番号或标题"}
        return self._engine.search_meta(query)

    def api_candidate(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if self._engine is None:
            return {"success": False, "item": None, "message": "引擎尚未初始化"}
        if not self.get_state():
            return {"success": False, "item": None, "message": "插件未启用"}
        body = payload if isinstance(payload, dict) else {}
        return self._engine.candidate_detail(
            body.get("provider"), body.get("movie_id"))

    def api_manual_match(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if self._engine is None:
            return {"started": False, "message": "引擎尚未初始化"}
        if not self.get_state():
            return {"started": False, "message": "插件未启用"}
        body = payload if isinstance(payload, dict) else {}
        return self._engine.start_manual(
            body.get("key") or "", body.get("code") or "",
            body.get("provider") or "", body.get("movie_id") or "")

    def api_settings(self) -> Dict[str, Any]:
        return self._settings_view()

    def _settings_view(self) -> Dict[str, Any]:
        view = dict(self._view_config)
        bindings = []
        for row in raw_specs(view):
            item = {key: row.get(key) for key in
                    ("id", "name", "download_root", "library_root", "media_profile", "enabled")}
            # 名称可留空；回读时与运行期 Binding 使用同一推导规则，避免用户
            # 通过目录添加或 API 保存的空名绑定在下次保存时被前端误拦。
            if not item["name"]:
                download = item.get("download_root") or ""
                item["name"] = (os.path.basename(download.rstrip("/\\"))
                                or item.get("id") or "")
            bindings.append(item)
        view["bindings"] = bindings
        view["directories"] = self._mp_directory_entries()
        view["version"] = self.plugin_version
        return view

    def api_self_check(self) -> Dict[str, Any]:
        status = self.api_status()
        problems = list(status.get("problems") or [])
        return {"success": True, "version": self.plugin_version,
                "enabled": status.get("enabled", False),
                "configured": status.get("configured", False),
                "providers": status.get("providers", {}),
                "healthy": not problems, "problems": problems,
                "counts": status.get("counts", {}), "last_run": status.get("last_run", {}),
                "data": status}
