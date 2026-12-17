# -*- coding: utf-8 -*-
"""浣熊成人刮削 0.3 —— JavDB / MetaTube / ThePornDB 多源刮削与硬链接入库。"""
import os
from typing import Any, Dict, List, Optional

from app.schemas.types import SystemConfigKey
from app.sdk.logging import logger
from app.sdk.plugin import _PluginBase

from .bindings import effective_specs, legacy_binding_spec, raw_specs
from .engine import ScrapeEngine, normalize_config
from .mediaprofile import normalize_profile
from .metatube_features import DEFAULT_FEATURES

DEFAULT_CONFIG = {
    "enabled": False,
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
    "scan_interval": 5,
    "run_limit": 5,
    **DEFAULT_FEATURES,
}


class RaccoonAdult(_PluginBase):
    plugin_name = "浣熊成人刮削"
    plugin_desc = "JavDB / MetaTube / ThePornDB 多源刮削，多下载/媒体库目录绑定，硬链接入库"
    plugin_icon = "raccoonadult.png"
    plugin_version = "0.3.1"
    plugin_author = "feng & Muse"
    author_url = "https://github.com/amufeng/MoviePilot-Plugins"
    plugin_config_prefix = "raccoonadult_"
    plugin_order = 50
    auth_level = 1

    def __init__(self) -> None:
        super().__init__()
        self._enabled = False
        self._engine: Optional[ScrapeEngine] = None
        self._view_config: Dict[str, Any] = dict(DEFAULT_CONFIG)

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
        # Host calls init_plugin again after every save: stop the old worker first.
        self.stop_service()
        raw = dict(config) if isinstance(config, dict) else {}
        directories = self._mp_directory_entries()
        normalized = normalize_config(raw, directories)
        # Upgrade the 0.1.x single directory pick on the first read.  No old
        # account, token, cookie or scraper credential is copied.
        if not raw_specs(raw):
            legacy = legacy_binding_spec(raw, directories)
            if legacy:
                normalized["bindings"] = [legacy]
        self._enabled = bool(raw.get("enabled"))
        view = {key: normalized.get(key, default)
                for key, default in DEFAULT_CONFIG.items()}
        # Keep an invalid URL visible so the user can correct it in the form.
        view["metatube_url"] = (normalized.get("metatube_url")
                                or str(raw.get("metatube_url")
                                       or raw.get("adult_metatube_url") or ""))
        view["bindings"] = effective_specs(
            {"bindings": normalized.get("bindings") or []}, directories)
        view["enabled"] = self._enabled
        self._view_config = view
        try:
            self._engine = ScrapeEngine(raw, directories, self._data_file(),
                                        requester=self._request, logger=logger,
                                        version=self.plugin_version)
        except Exception as exc:
            logger.error(f"浣熊 {self.plugin_version} 初始化失败：{type(exc).__name__}: {exc}")
            self._engine = None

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
            "id": "RaccoonAdultTick", "name": "浣熊多源刮削巡检",
            "trigger": "interval", "func": self._scheduled_tick,
            "kwargs": {"seconds": int(self._view_config.get("scan_interval") or 5)},
        }]

    def _scheduled_tick(self) -> None:
        if not self.get_state() or self._engine is None:
            return
        try:
            self._engine.run_once()
        except Exception as exc:
            logger.error(f"浣熊 定时巡检异常：{type(exc).__name__}: {exc}")

    def get_state(self) -> bool:
        return bool(self._enabled)

    def stop_service(self) -> None:
        engine = getattr(self, "_engine", None)
        if engine is not None:
            try:
                engine.stop()
            except Exception:
                pass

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
            {"path": "/items", "endpoint": self.api_delete, "methods": ["DELETE"],
             "auth": "bear", "summary": "删除刮削记录及可选的源文件或媒体库文件"},
            {"path": "/search", "endpoint": self.api_search, "methods": ["POST"],
             "auth": "bear", "summary": "搜索多源候选影片"},
            {"path": "/manual_match", "endpoint": self.api_manual_match, "methods": ["POST"],
             "auth": "bear", "summary": "按指定番号或候选条目重新匹配"},
            {"path": "/settings", "endpoint": self.api_settings, "methods": ["GET"],
             "auth": "bear", "summary": "读取前端配置初值"},
            {"path": "/self_check", "endpoint": self.api_self_check, "methods": ["GET"],
             "auth": "bear", "summary": "部署自检"},
        ]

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

    def api_run(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if self._engine is None:
            return {"started": False, "message": "引擎尚未初始化"}
        if not self.get_state():
            return {"started": False, "message": "插件未启用"}
        body = payload if isinstance(payload, dict) else {}
        limit = body.get("limit")
        try:
            limit = None if limit in (None, "") else max(1, min(int(limit), 50))
        except (TypeError, ValueError):
            return {"started": False, "message": "单轮条数必须是整数"}
        return self._engine.start_run(force=bool(body.get("force")), limit=limit)

    def api_stop(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if self._engine is None:
            return {"stopped": False, "message": "引擎尚未初始化"}
        self._engine.stop()
        return {"stopped": True, "message": "已请求停止；进行中的网络请求结束后生效"}

    def api_retry(self, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        if self._engine is None:
            return {"success": False, "message": "引擎尚未初始化"}
        if not self.get_state():
            return {"success": False, "message": "插件未启用"}
        body = payload if isinstance(payload, dict) else {}
        keys = body.get("keys")
        if not isinstance(keys, list) or not all(isinstance(key, str) for key in keys):
            keys = None
        result = self._engine.retry(keys)
        started = self._engine.start_run()
        result.update({"started": bool(started.get("started")), "message": started.get("message", "")})
        return result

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
        if not isinstance(delete_source, bool) or not isinstance(delete_destination, bool):
            return fail("是否删除文件的参数必须是布尔值")
        result = self._engine.delete(
            body.get("key") if isinstance(body.get("key"), str) else "",
            delete_source=delete_source, delete_destination=delete_destination)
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
            bindings.append({key: row.get(key) for key in
                             ("id", "name", "download_root", "library_root", "media_profile", "enabled")})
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
