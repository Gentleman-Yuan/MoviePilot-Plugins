# -*- coding: utf-8 -*-
"""Organize/scrape engine for RaccoonAdult 0.3.

The download tree is never renamed or deleted.  Files are hard-linked into a
library folder, then NFO and artwork are delivered through ``artwork``.
Metadata may come from JavDB, MetaTube and ThePornDB; each source is
optional and a miss/error falls through to the next enabled source.
"""
import copy
import hashlib
import json
import logging
import os
import re
import stat
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from . import artwork
from .adult import adult_category_of, western_parse_name
from .bindings import (Binding, BindingSet, compile_bindings, effective_specs,
                       raw_specs)
from .javdb import (JavDBClient, JavDBAuthError, JavDBError,
                    JavDBNetworkError, JavDBOutcomeKind, JavDBRateLimitError)
from .mediaprofile import normalize_profile
from .metatube import (MetatubeAuthError, MetatubeClient, MetatubeError,
                       MetatubeNetworkError,
                       MetatubeOutcomeKind, MetatubeProtocolError,
                       MetatubeRateLimitError, normalize_base_url)
from .metatube_features import (has_chinese_subtitles, normalize_features,
                                apply_substitutions, feature_setup_problems,
                                provider_filter,
                                render_template, score_to_rating,
                                template_values, title_similarity,
                                translation_engine_options,
                                DEFAULT_NAME_TEMPLATE, DEFAULT_TAGLINE_TEMPLATE)
from .naming import (IGNORED_EXTS, SUBTITLE_EXTS, VIDEO_EXTS, adult_code_conflict,
                     adult_code_of, episode_assignments, episode_stem_name,
                     entry_code)
from .safety import (SafetyError, is_within, remove_path,
                     validate_directory_pair, validate_path,
                     verify_written_file)
from .store import StateStore
from .theporndb import (TpdbAuthError, TpdbClient, TpdbError,
                        TpdbNetworkError, TpdbOutcomeKind, TpdbProtocolError,
                        TpdbRateLimitError)


class EngineError(Exception):
    """An entry could not be processed; the message is operator-readable."""


class UnsupportedEntry(EngineError):
    """The entry cannot be mapped to a catalogue code without guessing."""


@dataclass(frozen=True)
class DownloadEntry:
    binding: Binding
    name: str
    path: str
    is_dir: bool
    files: Tuple[str, ...]
    key: str

    @property
    def label(self) -> str:
        return f"{self.binding.name} / {self.name}"


@dataclass(frozen=True)
class DestinationPlan:
    lib_dir: str
    dest_rels: Dict[str, str]
    stems: Tuple[str, ...]
    episode_map: Optional[Dict[str, Tuple[int, int]]]
    first_source: str


def _one_line(value: Any, limit: int = 240) -> str:
    text = " ".join(str(value or "").split())
    return text[:limit]


def _provider_list(meta: Dict[str, Any]) -> List[str]:
    """Display names of sources that contributed to the merged record."""
    result: List[str] = []
    for value in meta.get("metatube_providers") or []:
        name = str(value).split(":", 1)[0].strip()
        if name and name not in result:
            result.append(name)
    single = meta.get("metatube_provider")
    if not result and isinstance(single, str) and single.strip():
        result.append(single.strip())
    source = str(meta.get("source") or "").strip().lower()
    names = {"javdb": "JavDB", "metatube": "MetaTube", "theporndb": "ThePornDB"}
    if not result and source in names:
        result.append(names[source])
    return result


def _metatube_image_identity(meta: Dict[str, Any]) -> Tuple[str, str]:
    """Return (provider, movie id) for MetaTube's primary-image endpoint."""
    provider = str(meta.get("metatube_provider") or "").strip()
    movie_id = str(meta.get("metatube_movie_id") or "").strip()
    identity = str(meta.get("metatube_id") or "").strip()
    if not movie_id and identity:
        if ":" in identity:
            left, right = identity.split(":", 1)
            provider = provider or left.strip()
            movie_id = right.strip()
        else:
            movie_id = identity
    return provider, movie_id


def normalize_config(config: Any, directories: Iterable[Dict[str, Any]] = ()) -> Dict[str, Any]:
    cfg = config if isinstance(config, dict) else {}
    dirs = []
    for item in directories or ():
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        dl = str(item.get("download_path") or item.get("download_root") or "").strip()
        lib = str(item.get("library_path") or item.get("library_root") or "").strip()
        if not dl or not lib:
            continue
        dirs.append({"key": name or dl, "name": name, "download_path": dl,
                     "library_path": lib, "media_type": str(item.get("media_type") or "")})
    def migrated(key: str, legacy_key: str) -> Any:
        return cfg[key] if key in cfg else cfg.get(legacy_key)

    legacy_accounts = cfg.get("adult_javdb_accounts")
    legacy_account = next(
        (row for row in legacy_accounts
         if isinstance(row, dict) and str(row.get("username") or "").strip()),
        {}) if isinstance(legacy_accounts, list) else {}
    javdb_user = str(migrated("javdb_username", "adult_javdb_user")
                     or legacy_account.get("username") or "").strip()
    javdb_password = str(migrated("javdb_password", "adult_javdb_password")
                         or legacy_account.get("password") or "")
    javdb_token = str(migrated("javdb_token", "adult_javdb_token") or "").strip()
    tpdb_token = str(migrated("tpdb_token", "adult_tpdb_token") or "").strip()
    raw_url = str(migrated("metatube_url", "adult_metatube_url") or "").strip()
    url = ""
    url_error = ""
    if raw_url:
        try:
            url = normalize_base_url(raw_url)
        except Exception:
            url_error = "MetaTube 地址无效：只填写服务根地址（可带 /v1，不含账号、查询串或其他路径）"
    raw_interval = cfg.get("scan_interval")
    raw_batch = cfg.get("run_limit")

    def flag(key: str, default: bool = False) -> bool:
        value = cfg.get(key, default)
        if isinstance(value, str):
            return value.strip().lower() in ("1", "true", "yes", "on", "enabled")
        return bool(value)
    try:
        interval = int(5 if raw_interval in (None, "") else raw_interval)
    except (TypeError, ValueError):
        interval = 5
    try:
        batch = int(5 if raw_batch in (None, "") else raw_batch)
    except (TypeError, ValueError):
        batch = 5
    result = {
        "enabled": flag("enabled"),
        # MetaTube used to be the only source.  Preserve it for older
        # saved configurations that have no explicit source switch, while
        # still honouring an explicit false from the new settings dialog.
        "metatube_enabled": flag("metatube_enabled", True),
        "metatube_url": url,
        "metatube_token": str(migrated(
            "metatube_token", "adult_metatube_token") or "").strip(),
        "javdb_enabled": (flag("javdb_enabled") if "javdb_enabled" in cfg
                          else bool(javdb_token or (javdb_user and javdb_password))),
        "javdb_username": javdb_user,
        "javdb_password": javdb_password,
        "javdb_token": javdb_token,
        "tpdb_enabled": (flag("tpdb_enabled") if "tpdb_enabled" in cfg
                         else bool(tpdb_token)),
        "tpdb_token": tpdb_token,
        "url_error": url_error,
        "bindings": effective_specs(cfg, dirs),
        "directories": dirs,
        "media_profile": normalize_profile(cfg.get("media_profile")),
        "scan_interval": max(3, min(interval, 3600)),
        "run_limit": max(1, min(batch, 50)),
    }
    result.update(normalize_features(cfg))
    return result


def _is_ignored(name: str) -> bool:
    lower = name.lower()
    return lower in IGNORED_EXTS or lower.endswith(".!qb") or lower.endswith(".parts") \
        or name.startswith(".") or name.startswith("._")


def _scan_entry_files(binding: Binding, name: str) -> Optional[DownloadEntry]:
    root = binding.download_root
    entry_path = os.path.join(root, name)
    try:
        st = os.lstat(entry_path)
    except OSError:
        return None
    if stat.S_ISLNK(st.st_mode):
        return None
    files: List[str] = []
    if stat.S_ISDIR(st.st_mode):
        for directory, dirs, filenames in os.walk(entry_path, followlinks=False):
            validate_path(directory, root, include_root=False)
            dirs[:] = sorted(d for d in dirs if not os.path.islink(os.path.join(directory, d))
                             and not d.startswith("."))
            for filename in sorted(filenames):
                if _is_ignored(filename):
                    continue
                path = os.path.join(directory, filename)
                mode = os.lstat(path).st_mode
                if stat.S_ISLNK(mode) or not stat.S_ISREG(mode):
                    continue
                validate_path(path, root, include_root=False)
                files.append(path)
        is_dir = True
    elif stat.S_ISREG(st.st_mode):
        if os.path.splitext(name)[1].lower() not in VIDEO_EXTS:
            return None
        files = [entry_path]
        is_dir = False
    else:
        return None
    if not any(os.path.splitext(path)[1].lower() in VIDEO_EXTS for path in files):
        return None
    return DownloadEntry(binding=binding, name=name, path=entry_path, is_dir=is_dir,
                         files=tuple(files), key=binding.id + ":" + name)


def discover_downloads(binding: Binding) -> Tuple[List[DownloadEntry], List[str]]:
    """List top-level files/folders in one download root without following links."""
    entries: List[DownloadEntry] = []
    problems: List[str] = []
    try:
        names = sorted(os.listdir(binding.download_root))
    except OSError as exc:
        return entries, [f"{binding.name}：无法读取下载目录（{type(exc).__name__}）"]
    for name in names:
        if _is_ignored(name):
            continue
        try:
            entry = _scan_entry_files(binding, name)
        except (OSError, SafetyError) as exc:
            problems.append(f"{binding.name} / {name}：{_one_line(exc, 120)}")
            continue
        if entry is not None:
            entries.append(entry)
    return entries, problems


def manifest_of(entry: DownloadEntry) -> str:
    rows = []
    for path in entry.files:
        st = os.lstat(path)
        if not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode):
            raise EngineError("下载源包含非普通文件，已停止处理该条目")
        rel = os.path.relpath(path, entry.path if entry.is_dir else os.path.dirname(entry.path))
        rows.append([rel.replace(os.sep, "/"), st.st_dev, st.st_ino, st.st_size,
                     getattr(st, "st_mtime_ns", int(st.st_mtime * 1e9))])
    payload = json.dumps(sorted(rows), ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def code_for_entry(entry: DownloadEntry) -> str:
    """Resolve exactly one catalogue code; never guess between conflicting codes."""
    conflict = adult_code_conflict(entry.name)
    if conflict:
        raise UnsupportedEntry(f"名称里出现多个番号（含 {conflict}）")
    code = entry_code(entry.name)
    if code:
        return code
    if entry.is_dir:
        found = set()
        for path in entry.files:
            if os.path.splitext(path)[1].lower() not in VIDEO_EXTS:
                continue
            stem = os.path.splitext(os.path.basename(path))[0]
            if adult_code_conflict(stem):
                raise UnsupportedEntry("视频文件名里出现多个番号")
            hit = adult_code_of(stem)
            if hit:
                found.add(hit)
        if len(found) == 1:
            return next(iter(found))
        if len(found) > 1:
            raise UnsupportedEntry("目录内视频指向多个番号，无法确定作品边界")
    raise UnsupportedEntry("未能从名称识别番号；请在下载侧名称中包含番号")


def _mkdir_safe(path: str, root: str) -> None:
    target = os.path.abspath(path)
    base = os.path.abspath(root)
    if not is_within(target, base, include_root=False):
        raise EngineError("目标目录越出媒体库范围")
    rel = os.path.relpath(target, base)
    current = base
    for part in rel.split(os.sep):
        if not part or part == os.curdir:
            continue
        current = os.path.join(current, part)
        try:
            mode = os.lstat(current).st_mode
        except FileNotFoundError:
            os.mkdir(current)
            continue
        if stat.S_ISLNK(mode) or not stat.S_ISDIR(mode):
            raise EngineError("媒体库目标路径包含符号链接或非目录")
    validate_path(target, base, include_root=False)


def plan_destination(binding: Binding, entry: DownloadEntry, code: str) -> DestinationPlan:
    """Map source files to normalized library names for one code."""
    root = binding.library_root
    if not code or any(ch in code for ch in "/\\\x00"):
        raise EngineError("番号含有不允许的路径字符")
    lib_dir = os.path.join(root, code)
    validate_path(lib_dir, root, include_root=False)
    videos = sorted(p for p in entry.files if os.path.splitext(p)[1].lower() in VIDEO_EXTS)
    if not videos:
        raise UnsupportedEntry("条目内没有视频文件")

    def src_rel(path: str) -> str:
        return os.path.relpath(path, entry.path if entry.is_dir else os.path.dirname(entry.path))

    new_stems: Dict[str, str] = {}
    episode_map: Optional[Dict[str, Tuple[int, int]]] = None
    ordered_videos = sorted(videos, key=lambda p: src_rel(p).replace(os.sep, "/"))
    if len(ordered_videos) == 1:
        new_stems[ordered_videos[0]] = code
        stems = (code,)
    else:
        names = [os.path.splitext(os.path.basename(p))[0] for p in ordered_videos]
        assignments = episode_assignments(names)
        episode_map = {}
        for path, (season, episode) in zip(ordered_videos, assignments):
            stem = episode_stem_name(code, season, episode)
            if stem in episode_map:
                raise EngineError("多视频分集命名发生冲突")
            new_stems[path] = stem
            episode_map[stem] = (season, episode)
        stems = tuple(new_stems[p] for p in ordered_videos)

    match_order = sorted(
        ((p, os.path.splitext(os.path.basename(p))[0]) for p in ordered_videos),
        key=lambda pair: -len(pair[1]))
    dest_rels: Dict[str, str] = {}
    for source in sorted(entry.files, key=lambda p: src_rel(p).replace(os.sep, "/")):
        rel = src_rel(source)
        folder = os.path.dirname(rel)
        ext = os.path.splitext(source)[1]
        # NFO is plugin-managed metadata, never a source sidecar. Hard-linking
        # an old download-side NFO would collide with an existing library NFO
        # and abort delivery before artwork and the fresh NFO are written.
        if ext.lower() == ".nfo":
            continue
        if source in new_stems:
            new_name = new_stems[source] + ext
        else:
            stem = os.path.splitext(os.path.basename(source))[0]
            new_name = None
            if ext.lower() in SUBTITLE_EXTS:
                for video, video_stem in match_order:
                    if stem == video_stem or (stem.startswith(video_stem)
                                              and stem[len(video_stem):len(video_stem) + 1]
                                              in (".", "_", "-", " ")):
                        new_name = new_stems[video] + stem[len(video_stem):] + ext
                        break
                if new_name is None and len(ordered_videos) == 1:
                    tail = stem[stem.index("."):] if "." in stem else ""
                    new_name = code + tail + ext
            if new_name is None:
                new_name = os.path.basename(source)
        dest_rels[source] = os.path.join(folder, new_name) if folder else new_name

    taken = set()
    for source in sorted(entry.files, key=lambda p: src_rel(p).replace(os.sep, "/")):
        if source not in dest_rels:
            continue
        candidate = dest_rels[source]
        if candidate in taken:
            candidate = src_rel(source)
        dest_rels[source] = candidate
        taken.add(candidate)
    return DestinationPlan(lib_dir=lib_dir, dest_rels=dest_rels, stems=stems,
                           episode_map=episode_map, first_source=ordered_videos[0])


class ScrapeEngine:
    """Serialized background engine backed by one durable state file."""

    def __init__(self, config: Dict[str, Any], directories: Iterable[Dict[str, Any]],
                 state_path: str, *, requester: Optional[Callable[..., Any]] = None,
                 logger: Optional[logging.Logger] = None, clock: Callable[[], float] = time.time,
                 sleeper: Callable[[float], None] = time.sleep,
                 tool_runner: Optional[Callable[..., Any]] = None,
                 client_factory: Optional[Callable[..., Any]] = None,
                 version: str = "0.3.0",
                 javdb_factory: Optional[Callable[..., Any]] = None,
                 tpdb_factory: Optional[Callable[..., Any]] = None) -> None:
        self.config = normalize_config(config, directories)
        self.version = version
        self.store = StateStore(state_path)
        self.requester = requester
        self.logger = logger or logging.getLogger(__name__)
        self.clock = clock
        self.sleeper = sleeper
        self.tool_runner = tool_runner
        self._client_factory = client_factory or (lambda url, token: MetatubeClient(
            url, self.requester, token, clock=self.clock, sleeper=self.sleeper))
        self._javdb_factory = javdb_factory
        self._tpdb_factory = tpdb_factory
        self._clients: Dict[str, Any] = {}
        self._active = threading.Lock()
        self._start_lock = threading.Lock()
        self._stop = threading.Event()
        self._worker: Optional[threading.Thread] = None
        self._client = None

    # ---------------------------- lifecycle ----------------------------
    @property
    def running(self) -> bool:
        return self._active.locked()

    def stop(self) -> None:
        self._stop.set()
        worker = self._worker
        if worker is not None and worker.is_alive() and worker is not threading.current_thread():
            worker.join(timeout=2.0)

    def start_run(self, force: bool = False, limit: Optional[int] = None) -> Dict[str, Any]:
        if not self.config.get("enabled"):
            return {"started": False, "message": "插件未启用"}
        problem = self._config_problem()
        if problem:
            return {"started": False, "message": problem}
        with self._start_lock:
            if self.running:
                return {"started": False, "message": "已有整理任务正在进行"}
            self._stop.clear()
            worker = threading.Thread(target=self._worker_main, args=(bool(force), limit),
                                      name="RaccoonAdultWorker", daemon=True)
            self._worker = worker
            # Mark active before returning so back-to-back POSTs cannot double start.
            if not self._active.acquire(blocking=False):
                return {"started": False, "message": "已有整理任务正在进行"}
            worker.start()
        return {"started": True, "message": "整理任务已启动"}

    def _worker_main(self, force: bool, limit: Optional[int]) -> None:
        try:
            self.run_once(force=force, limit=limit, _acquired=True)
        except Exception as exc:  # background boundary
            self._log(f"后台任务异常：{type(exc).__name__}: {_one_line(exc)}", "error")
            try:
                self.store.save()
            except Exception:
                pass
            self._active.release()

    def search_meta(self, query: str, limit: int = 12) -> Dict[str, Any]:
        """Search MetaTube for manual matching without changing any files."""
        text = query.strip() if isinstance(query, str) else ""
        if len(text) < 2:
            return {"success": False, "items": [], "message": "请至少输入 2 个字符的番号或标题"}
        if len(text) > 200:
            return {"success": False, "items": [], "message": "搜索内容不能超过 200 个字符"}
        if not self.config.get("metatube_enabled"):
            return {"success": False, "items": [],
                    "message": "未启用 MetaTube 刮削源"}
        if self.config.get("url_error") or not self.config.get("metatube_url"):
            return {"success": False, "items": [],
                    "message": self.config.get("url_error") or "尚未配置 MetaTube 服务地址"}
        try:
            providers = provider_filter(self.config)
            client = self._client_for_config()
            items = (client.search(text, limit=limit, providers=providers)
                     if providers else client.search(text, limit=limit))
        except MetatubeAuthError:
            message = "MetaTube 令牌被拒绝"
        except MetatubeRateLimitError:
            message = "MetaTube 限流，请稍后再试"
        except MetatubeNetworkError:
            message = "MetaTube 网络或服务异常"
        except MetatubeProtocolError:
            message = "MetaTube 返回了无法识别的数据"
        except Exception as exc:
            self._log(f"手动匹配搜索异常：{type(exc).__name__}: {_one_line(exc)}", "warning")
            message = "MetaTube 查询异常"
        else:
            return {"success": True, "items": items, "count": len(items),
                    "message": "" if items else "没有找到候选结果，可更换关键词或直接填写番号"}
        return {"success": False, "items": [], "message": message}

    def start_manual(self, key: str, code: str, provider: str = "",
                     movie_id: str = "") -> Dict[str, Any]:
        """Queue one explicit human-selected match in the serialized worker."""
        if not self.config.get("enabled"):
            return {"started": False, "message": "插件未启用"}
        problem = self._config_problem()
        if problem:
            return {"started": False, "message": problem}
        if not isinstance(key, str) or not key:
            return {"started": False, "message": "缺少要匹配的下载条目"}
        normalized = adult_code_of(str(code or "").strip())
        if not normalized:
            return {"started": False,
                    "message": "请输入标准番号，例如 ABC-123 或 FC2-PPV-1234567"}
        provider_text = "" if provider is None else provider
        movie_text = "" if movie_id is None else movie_id
        if not isinstance(provider_text, str) or not isinstance(movie_text, str):
            return {"started": False, "message": "候选来源信息格式不正确"}
        provider_text = provider_text.strip()
        movie_text = movie_text.strip()
        if bool(provider_text) != bool(movie_text):
            return {"started": False, "message": "候选来源与条目 ID 必须同时提供"}
        if len(provider_text) > 128 or len(movie_text) > 255:
            return {"started": False, "message": "候选来源信息过长"}
        if any(ord(ch) < 32 for ch in provider_text + movie_text):
            return {"started": False, "message": "候选来源信息包含非法字符"}
        row = self.store.snapshot().get("items", {}).get(key)
        if not isinstance(row, dict):
            return {"started": False, "message": "找不到该下载条目，请先刷新列表"}
        # An explicit manual match may also refresh metadata for a completed
        # row.  Delivery still refuses to overwrite unrelated library files.
        with self._start_lock:
            if self.running:
                return {"started": False, "message": "已有任务正在进行，请稍后再试"}
            self._stop.clear()
            worker = threading.Thread(
                target=self._manual_worker_main,
                args=(key, normalized, provider_text, movie_text),
                name="RaccoonAdultManual", daemon=True)
            self._worker = worker
            if not self._active.acquire(blocking=False):
                return {"started": False, "message": "已有任务正在进行，请稍后再试"}
            worker.start()
        return {"started": True, "message": f"正在手动匹配 {normalized}，完成后会自动刷新状态"}

    def _manual_worker_main(self, key: str, code: str, provider: str,
                            movie_id: str) -> None:
        try:
            self._run_manual_locked(key, code, provider, movie_id)
        except Exception as exc:  # background boundary
            self._log(f"手动匹配任务异常：{type(exc).__name__}: {_one_line(exc)}", "error")
            try:
                self.store.save()
            except Exception:
                pass
        finally:
            self._active.release()

    def _manual_row_failure(self, key: str, stage: str, reason: str, code: str) -> None:
        now = self.clock()

        def mutate(state):
            row = state.setdefault("items", {}).get(key)
            if not isinstance(row, dict):
                return
            row.update({"status": "failed", "stage": stage,
                        "reason": _one_line(reason), "code": code,
                        "attempts": int(row.get("attempts") or 0) + 1,
                        "updated_at": int(now), "next_retry": 0})
        self.store.mutate(mutate)
        self._log(f"{key} 手动匹配失败（{stage}）：{_one_line(reason)}", "warning")

    def _run_manual_locked(self, key: str, code: str, provider: str,
                           movie_id: str) -> None:
        row = self.store.snapshot().get("items", {}).get(key)
        if not isinstance(row, dict):
            self._log("手动匹配的条目已不存在", "warning")
            return
        compiled = compile_bindings(self.config.get("bindings") or [])
        binding = next((item for item in compiled.bindings
                        if item.id == row.get("binding_id")), None)
        name = str(row.get("name") or "")
        if binding is None:
            self._manual_row_failure(key, "读取下载条目", "所属目录绑定已移除或已停用", code)
            return
        if not name or name in (".", "..") or os.path.basename(name) != name:
            self._manual_row_failure(key, "读取下载条目", "下载条目名称无效", code)
            return
        try:
            entry = _scan_entry_files(binding, name)
            if entry is None:
                raise EngineError("下载条目已不存在或没有视频文件")
            manifest = manifest_of(entry)
        except Exception as exc:
            self._manual_row_failure(key, "读取下载条目", str(exc), code)
            return
        attempts = int(row.get("attempts") or 0) + 1
        meta = None
        if provider:
            if not self._source_ready("metatube"):
                self._fail(entry, "查询 MetaTube", "未启用或未配置 MetaTube 刮削源",
                           attempts, code=code, manifest=manifest)
                return
            try:
                outcome = self._client_for_config().lookup_identity(provider, movie_id)
            except (MetatubeAuthError, MetatubeRateLimitError) as exc:
                reason = ("MetaTube 令牌被拒绝" if isinstance(exc, MetatubeAuthError)
                          else "MetaTube 限流，稍后重试")
                self._fail(entry, "查询 MetaTube", reason, attempts, code=code,
                           manifest=manifest)
                return
            except (MetatubeNetworkError, MetatubeProtocolError) as exc:
                reason = ("MetaTube 网络或服务异常" if isinstance(exc, MetatubeNetworkError)
                          else "MetaTube 返回了无法识别的数据")
                self._fail(entry, "查询 MetaTube", reason, attempts, code=code,
                           manifest=manifest)
                return
            except Exception as exc:
                self._fail(entry, "查询 MetaTube", f"手动匹配查询异常（{type(exc).__name__}）",
                           attempts, code=code, manifest=manifest)
                return
            if outcome.kind is MetatubeOutcomeKind.NOT_FOUND:
                self._fail(entry, "手动匹配", "MetaTube 未找到所选番号或来源的详情",
                           attempts, code=code, manifest=manifest)
                return
            meta = outcome.metadata
        else:
            try:
                meta, source, lookup_error = self._lookup_code(code)
            except (MetatubeAuthError, MetatubeRateLimitError) as exc:
                reason = ("MetaTube 令牌被拒绝" if isinstance(exc, MetatubeAuthError)
                          else "MetaTube 限流，稍后重试")
                self._fail(entry, "查询 MetaTube", reason, attempts, code=code,
                           manifest=manifest)
                return
            except Exception as exc:
                self._fail(entry, "查询刮削源", f"手动匹配查询异常（{type(exc).__name__}）",
                           attempts, code=code, manifest=manifest)
                return
            if meta is None:
                stage = ("查询 " + {"metatube": "MetaTube", "javdb": "JavDB",
                                     "tpdb": "ThePornDB"}.get(source, "刮削源"))
                self._fail(entry, "手动匹配", lookup_error, attempts, code=code,
                           manifest=manifest)
                return
        if not isinstance(meta, dict) or not meta.get("title"):
            self._fail(entry, "手动匹配", "MetaTube 返回结果缺少标题", attempts,
                       code=code, manifest=manifest)
            return
        try:
            meta = self._prepare_meta(meta, entry, code)
            plan = plan_destination(binding, entry, code)
            if manifest_of(entry) != manifest:
                raise EngineError("匹配期间下载内容发生变化，已放弃本次整理")
            poster = self._deliver(entry, plan, code, meta, attempts, manifest)
        except Exception as exc:
            self._fail(entry, "整理入库",
                       str(exc) if isinstance(exc, EngineError)
                       else f"{type(exc).__name__}: {_one_line(exc)}",
                       attempts, code=code, manifest=manifest, meta=meta)
            return
        rel_files = {os.path.relpath(src, entry.path if entry.is_dir
                                     else os.path.dirname(entry.path)): rel
                     for src, rel in plan.dest_rels.items()}
        self._record(entry, status="done", stage="手动匹配完成", code=code,
                     meta=meta, manifest=manifest, lib_dir=plan.lib_dir,
                     poster=poster or "", attempts=0, files=rel_files)
        self._log(f"{entry.label} → {code}：手动匹配入库，标题《"
                  f"{_one_line(meta.get('title'), 80)}》"
                  + (f"，海报 {poster}" if poster else ""))

    def _translate_text(self, text: str) -> str:
        features = normalize_features(self.config)
        try:
            return self._client_for_config().translate(
                text, engine=features["translation_engine"],
                options=translation_engine_options(self.config),
                source="auto", target="zh-CN")
        except MetatubeAuthError as exc:
            raise EngineError("MetaTube 翻译认证失败，请检查翻译引擎凭据") from exc
        except MetatubeRateLimitError as exc:
            raise EngineError("MetaTube 翻译被限流，请稍后重试") from exc
        except MetatubeNetworkError as exc:
            raise EngineError("MetaTube 翻译网络或服务异常") from exc
        except MetatubeProtocolError as exc:
            raise EngineError("MetaTube 翻译返回了无法识别的数据") from exc
        except Exception as exc:
            raise EngineError(f"MetaTube 翻译失败（{type(exc).__name__}）") from exc

    def _prepare_meta(self, meta: Dict[str, Any], entry: DownloadEntry,
                      code: str) -> Dict[str, Any]:
        """Apply optional MetaTube capabilities before NFO/artwork delivery."""
        out = copy.deepcopy(dict(meta or {}))
        features = normalize_features(self.config)
        # These switches belong to the MetaTube provider.  JavDB and TPDB
        # keep the metadata as returned by their own scrapers rather than
        # being translated, retitled or purged by MetaTube-only options.
        if str(out.get("source") or "") != "metatube":
            return out
        original_title = str(out.get("original_title") or "").strip()
        raw_title = str(out.get("title") or "").strip()
        if features["enable_real_actor_names"]:
            real_names = self._real_actor_names(out)
            if real_names:
                out["actors"] = real_names
        if features["enable_title_substitution"] and raw_title:
            replaced_title = apply_substitutions(
                raw_title, features["title_substitution_table"]) or raw_title
            out["title"] = replaced_title
            if replaced_title != raw_title and not original_title:
                original_title = raw_title
        if features["enable_actor_substitution"]:
            actors = out.get("actors")
            if isinstance(actors, str):
                actors = [actors]
            if isinstance(actors, (list, tuple)):
                out["actors"] = [
                    replaced for actor in actors
                    for replaced in [apply_substitutions(
                        actor, features["actor_substitution_table"])]
                    if replaced
                ]
        if features["enable_genre_substitution"]:
            genres = out.get("tags")
            if isinstance(genres, str):
                genres = [genres]
            if isinstance(genres, (list, tuple)):
                replaced = [
                    value for genre in genres
                    for value in [apply_substitutions(
                        genre, features["genre_substitution_table"])]
                    if value
                ]
                # Preserve order while avoiding duplicate genre tags.
                out["tags"] = list(dict.fromkeys(replaced))

        mode = features["translation_mode"]
        if mode in ("title", "both"):
            current = str(out.get("title") or "").strip()
            if current:
                try:
                    translated = self._translate_text(current).strip()
                except EngineError as exc:
                    # Translation is optional enrichment.  Match MetaTube's
                    # official provider: keep the original text and continue
                    # the scrape when a translation engine is unavailable.
                    self._log(f"{code}：标题翻译失败，保留原文（{exc}）", "warning")
                    translated = ""
                if translated and translated != current:
                    if not original_title:
                        original_title = current
                    out["title"] = translated
                    # A retired bilingual field must not shadow the new title.
                    out.pop("title_zh", None)

        if mode in ("summary", "both"):
            plot = str(out.get("plot") or "").strip()
            if plot:
                try:
                    translated = self._translate_text(plot).strip()
                except EngineError as exc:
                    self._log(f"{code}：简介翻译失败，保留原文（{exc}）", "warning")
                    translated = ""
                if translated:
                    out["plot"] = translated

        # Mirror the official MetaTube provider: templates are always
        # rendered; EnableTemplate selects custom templates versus the
        # official defaults, rather than disabling templating altogether.
        values = template_values(out, code)
        name_template = (features["name_template"] if features["enable_template"]
                         else DEFAULT_NAME_TEMPLATE)
        tagline_template = (features["tagline_template"] if features["enable_template"]
                            else DEFAULT_TAGLINE_TEMPLATE)
        rendered_name = render_template(name_template, values)
        current = str(out.get("title") or "").strip()
        if rendered_name and rendered_name != current:
            if not original_title and current:
                original_title = current
            out["title"] = rendered_name
            out.pop("title_zh", None)
        rendered_tagline = render_template(tagline_template, values)
        if rendered_tagline:
            out["tagline"] = rendered_tagline
        else:
            out.pop("tagline", None)

        if original_title:
            out["original_title"] = original_title

        if not features["enable_collections"]:
            out.pop("series", None)
        if not features["enable_trailers"]:
            out.pop("trailer", None)

        director = out.get("director")
        if not features["enable_directors"]:
            out.pop("director", None)
        elif isinstance(director, str):
            out["director"] = director.strip()
        elif isinstance(director, (list, tuple)):
            cleaned = [str(value).strip() for value in director
                       if str(value).strip()]
            out["director"] = cleaned[0] if len(cleaned) == 1 else cleaned

        if features["enable_ratings"]:
            rating = score_to_rating(out)
            if rating is not None:
                out["metatube_rating"] = rating
            else:
                out.pop("metatube_rating", None)
        else:
            out.pop("metatube_rating", None)

        if features["enable_badges"] and has_chinese_subtitles(entry.files):
            raw_tags = out.get("tags")
            if isinstance(raw_tags, str):
                tags = [raw_tags] if raw_tags.strip() else []
            elif isinstance(raw_tags, (list, tuple)):
                tags = [str(tag) for tag in raw_tags if str(tag).strip()]
            else:
                tags = []
            if "中文字幕" not in tags:
                tags.append("中文字幕")
            out["tags"] = tags
        return out

    def _real_actor_names(self, meta: Dict[str, Any]) -> List[str]:
        """Best-effort official AVBASE conversion, never blocking a scrape."""
        provider = str(meta.get("metatube_provider") or "").strip()
        if provider.casefold() not in ("duga", "fanza", "getchu", "mgs"):
            return []
        query = str(meta.get("metatube_movie_id") or "").strip()
        if not query or not self._source_ready("metatube"):
            return []
        try:
            rows = self._client_for_config().search_provider(query, "AVBASE")
        except Exception as exc:
            label = ("MetaTube 未配置 AVBASE 能力" if isinstance(exc, MetatubeError)
                     else type(exc).__name__)
            self._log(f"AVBASE 真人演员名查询跳过，保留原名（{label}）", "warning")
            return []
        if not isinstance(rows, list) or not rows:
            return []
        source = {"number": meta.get("metatube_number") or query,
                  "title": meta.get("title") or ""}
        for row in rows:
            if not isinstance(row, dict):
                continue
            if title_similarity(source, row) < 0.8:
                continue
            actors = row.get("actors")
            if not isinstance(actors, list):
                continue
            names = [str(name).strip() for name in actors if str(name).strip()]
            if names:
                return names
        return []

    def _config_problems(self) -> List[str]:
        problems: List[str] = []
        if not any(self.config.get(key) for key in
                   ("metatube_enabled", "javdb_enabled", "tpdb_enabled")):
            problems.append("至少启用一个刮削源")
        if self.config.get("javdb_enabled") and not self._source_ready("javdb"):
            problems.append("已启用 JavDB，但未填写令牌或账号密码")
        if self.config.get("tpdb_enabled") and not self._source_ready("tpdb"):
            problems.append("已启用 ThePornDB，但未填写令牌")
        if self.config.get("metatube_enabled"):
            if self.config.get("url_error"):
                problems.append(self.config["url_error"])
            elif not self.config.get("metatube_url"):
                problems.append("尚未配置 MetaTube 服务地址")
            elif self._source_ready("metatube"):
                problems.extend(feature_setup_problems(self.config))
        bindings = compile_bindings(self.config.get("bindings") or [])
        if not bindings.bindings:
            problems.append("尚未配置有效的下载目录与媒体库绑定")
        return problems

    def _config_problem(self) -> str:
        problems = self._config_problems()
        return problems[0] if problems else ""

    # ---------------------------- logging/status ----------------------------
    def _log(self, message: str, level: str = "info") -> None:
        self.store.log(message, level)
        log = getattr(self.logger, level, self.logger.info)
        log("[浣熊] " + message)

    def _binding_view(self) -> Tuple[BindingSet, List[str]]:
        compiled = compile_bindings(self.config.get("bindings") or [])
        problems = []
        for err in compiled.errors:
            who = err.name or err.binding_id or f"第 {err.index + 1} 条"
            problems.append(f"{who}：{err.reason}")
        return compiled, problems

    def status(self, include_items: bool = True) -> Dict[str, Any]:
        snapshot = self.store.snapshot()
        compiled, binding_errors = self._binding_view()
        items = []
        counts: Dict[str, int] = {}
        for key, row in snapshot.get("items", {}).items():
            if not isinstance(row, dict):
                continue
            status = str(row.get("status") or "pending")
            counts[status] = counts.get(status, 0) + 1
            if include_items:
                items.append({
                    "key": key, "binding_id": row.get("binding_id", ""),
                    "binding_name": row.get("binding_name", ""),
                    "name": row.get("name", ""), "code": row.get("code") or "",
                    "status": status, "stage": row.get("stage", ""),
                    "title": row.get("title", ""), "reason": row.get("reason", ""),
                    "attempts": int(row.get("attempts") or 0),
                    "next_retry": row.get("next_retry") or 0,
                    "updated_at": row.get("updated_at") or 0,
                    "lib_dir": row.get("lib_dir", ""),
                    "poster": row.get("poster", ""),
                    "providers": row.get("providers", []),
                    "actors": row.get("actors", []),
                    "tags": row.get("tags", []),
                })
        items.sort(key=lambda row: (-float(row["updated_at"] or 0), row["name"]))
        problems = self._config_problems() + list(binding_errors)
        return {
            "version": self.version, "enabled": bool(self.config.get("enabled")),
            "running": self.running, "stop_requested": self._stop.is_set(),
            "configured": bool(compiled.bindings) and not self._config_problems(),
            "metatube_enabled": bool(self.config.get("metatube_enabled")),
            "javdb_enabled": bool(self.config.get("javdb_enabled")),
            "tpdb_enabled": bool(self.config.get("tpdb_enabled")),
            "sources": [name for name in ("javdb", "metatube", "tpdb")
                        if self._source_ready(name)],
            "metatube_url": self.config.get("metatube_url", ""),
            "token_configured": bool(self.config.get("metatube_token")),
            "scan_interval": self.config.get("scan_interval", 5),
            "run_limit": self.config.get("run_limit", 5),
            "bindings": [{"id": b.id, "name": b.name, "download_root": b.download_root,
                          "library_root": b.library_root, "media_profile": b.media_profile}
                         for b in compiled.bindings],
            "binding_errors": binding_errors, "problems": problems,
            "items": items, "counts": counts, "stats": snapshot.get("stats", {}),
            "last_run": snapshot.get("last_run", {}),
            "logs": snapshot.get("logs", [])[-80:],
        }

    # ---------------------------- actions ----------------------------
    def retry(self, keys: Optional[Iterable[str]] = None) -> Dict[str, Any]:
        wanted = set(keys) if keys else None
        changed = 0

        def mutate(state):
            nonlocal changed
            for key, row in state.get("items", {}).items():
                if wanted is not None and key not in wanted:
                    continue
                if row.get("status") in ("failed", "unsupported"):
                    row["status"] = "pending"
                    row["attempts"] = 0
                    row["next_retry"] = 0
                    row["reason"] = ""
                    row["stage"] = ""
                    changed += 1
            return changed

        self.store.mutate(mutate)
        return {"success": True, "changed": changed}

    def delete(self, key: str, *, delete_source: bool = False,
               delete_destination: bool = False) -> Dict[str, Any]:
        """Delete one history row and optionally its source/library files.

        Only one path is ever deleted per side: the recorded download entry
        (``download_root/name``) and the recorded work directory
        (``lib_dir``).  Both are revalidated against their configured roots.
        A failed file deletion keeps the history row so no orphan is left
        untracked; a missing path counts as already deleted.  The engine lock
        is held for the whole operation, so scans/matches cannot race it.
        """
        result = {
            "success": False, "message": "", "history": "retained",
            "source": "not_requested", "destination": "not_requested",
        }
        if not isinstance(key, str) or not key:
            result["message"] = "缺少要删除的刮削记录"
            return result
        if not self._active.acquire(blocking=False):
            result["message"] = "正在整理或匹配，请稍后再删除"
            return result
        try:
            snapshot = self.store.snapshot()
            items = snapshot.get("items") or {}
            row = items.get(key)
            if not isinstance(row, dict):
                result["message"] = "刮削记录不存在，可能已被删除"
                return result
            compiled, _errors = self._binding_view()
            binding = next((item for item in compiled.bindings
                            if item.id == row.get("binding_id")), None)
            problems = []
            if delete_source:
                result["source"], problem = self._delete_source(row, binding)
                if problem:
                    problems.append(f"源文件：{problem}")
            if delete_destination:
                result["destination"], problem = self._delete_destination(
                    snapshot, key, row, binding)
                if problem:
                    problems.append(f"媒体库：{problem}")
            if problems:
                result["message"] = "；".join(problems) + "。刮削记录已保留"
                self._log(f"删除未完成（已保留记录）：{result['message']}", "warning")
                return result

            def mutate(state):
                (state.get("items") or {}).pop(key, None)
                return True

            self.store.mutate(mutate)
            parts = []
            if delete_source:
                parts.append("源文件已删除" if result["source"] == "deleted"
                             else "源文件已不存在")
            if delete_destination:
                parts.append("媒体库目录已删除" if result["destination"] == "deleted"
                             else "媒体库目录已不存在")
            result["success"] = True
            result["history"] = "deleted"
            result["message"] = ("；".join(parts) + "，已删除刮削记录"
                                 if parts else "已删除刮削记录（未删除文件）")
            self._log(f"{result['message']}：{_one_line(row.get('name'), 120)}")
            return result
        finally:
            self._active.release()

    def _delete_source(self, row: Dict[str, Any],
                       binding: Optional[Binding]) -> Tuple[str, str]:
        if binding is None:
            return "failed", "所属目录绑定已移除或停用，无法定位下载源"
        name = row.get("name")
        if (not isinstance(name, str) or not name or name in (".", "..")
                or name != os.path.basename(name) or "\x00" in name):
            return "failed", "下载源名称无效，拒绝删除"
        try:
            existed = remove_path(os.path.join(binding.download_root, name),
                                  binding.download_root)
        except SafetyError as exc:
            return "failed", str(exc)
        except OSError as exc:
            return "failed", f"无法删除源文件（{type(exc).__name__}）"
        return ("deleted" if existed else "already_missing"), ""

    def _delete_destination(self, snapshot: Dict[str, Any], key: str,
                            row: Dict[str, Any],
                            binding: Optional[Binding]) -> Tuple[str, str]:
        lib_dir = row.get("lib_dir")
        if not isinstance(lib_dir, str) or not lib_dir.strip():
            return "already_missing", ""
        if binding is None:
            return "failed", "所属目录绑定已移除或停用，无法验证媒体库目录"
        # Never let a corrupt/old row nominate an arbitrary subdirectory of
        # the library (or a different binding's work directory).
        root = binding.library_root
        target = os.path.normcase(os.path.abspath(lib_dir))
        base = os.path.normcase(os.path.abspath(root))
        if os.path.dirname(target) != base:
            return "failed", "登记的媒体库目录不是该绑定下的作品目录，拒绝删除"
        for other_key, other in (snapshot.get("items") or {}).items():
            if other_key == key or not isinstance(other, dict):
                continue
            other_dir = other.get("lib_dir")
            if (isinstance(other_dir, str) and other_dir
                    and os.path.normcase(os.path.abspath(other_dir)) == target):
                return "failed", "媒体库目录仍被其他刮削记录引用，未删除"
        try:
            existed = remove_path(lib_dir, root)
        except SafetyError as exc:
            return "failed", str(exc)
        except OSError as exc:
            return "failed", f"无法删除媒体库目录（{type(exc).__name__}）"
        return ("deleted" if existed else "already_missing"), ""

    def _record(self, entry: DownloadEntry, *, status: str, stage: str = "",
                reason: str = "", code: str = "", meta: Optional[Dict[str, Any]] = None,
                manifest: str = "", lib_dir: str = "", poster: str = "",
                attempts: int = 0, next_retry: float = 0, files: Optional[Dict[str, str]] = None) -> None:
        now = self.clock()

        def mutate(state):
            items = state.setdefault("items", {})
            old = items.get(entry.key) or {}
            row = {
                "binding_id": entry.binding.id, "binding_name": entry.binding.name,
                "name": entry.name, "code": code or old.get("code", ""),
                "status": status, "stage": stage, "reason": _one_line(reason),
                "attempts": attempts, "next_retry": next_retry,
                "updated_at": int(now), "manifest": manifest,
                "retry_manifest": manifest if status == "failed" else "",
                "lib_dir": lib_dir or old.get("lib_dir", ""), "poster": poster or old.get("poster", ""),
            }
            if meta is not None:
                row.update({
                    "title": _one_line(meta.get("title"), 200),
                    "providers": _provider_list(meta),
                    "actors": list(meta.get("actors") or []),
                    "tags": list(meta.get("tags") or []),
                    "meta": copy.deepcopy(meta),
                })
            elif old.get("meta") is not None:
                for field in ("title", "providers", "actors", "tags", "meta"):
                    if field in old:
                        row[field] = old[field]
            if files is not None:
                row["files"] = files
            items[entry.key] = row

        self.store.mutate(mutate)

    def _fail(self, entry: DownloadEntry, stage: str, reason: str, attempts: int,
              *, code: str = "", manifest: str = "", lib_dir: str = "", meta: Optional[Dict[str, Any]] = None) -> None:
        delay = min(300.0 * (2 ** max(attempts - 1, 0)), 86400.0)
        self._record(entry, status="failed", stage=stage, reason=reason, attempts=attempts,
                     next_retry=self.clock() + delay, code=code, manifest=manifest,
                     lib_dir=lib_dir, meta=meta)
        self._log(f"{entry.label} 失败（{stage}）：{_one_line(reason)}", "warning")

    # ---------------------------- run loop ----------------------------
    def _client_for_config(self):
        if self._client is None:
            self._client = self._client_factory(self.config["metatube_url"],
                                                self.config.get("metatube_token", ""))
        return self._client

    def _javdb_client(self):
        if "javdb" not in self._clients:
            if self._javdb_factory:
                self._clients["javdb"] = self._javdb_factory(
                    self.config["javdb_username"],
                    self.config["javdb_password"],
                    self.config["javdb_token"])
            else:
                self._clients["javdb"] = JavDBClient(
                    self.config["javdb_username"], self.config["javdb_password"],
                    self.requester, clock=self.clock, sleeper=self.sleeper,
                    manual_token=self.config.get("javdb_token") or None)
        return self._clients["javdb"]

    def _tpdb_client(self):
        if "tpdb" not in self._clients:
            if self._tpdb_factory:
                self._clients["tpdb"] = self._tpdb_factory(self.config["tpdb_token"])
            else:
                self._clients["tpdb"] = TpdbClient(
                    self.config["tpdb_token"], self.requester,
                    clock=self.clock, sleeper=self.sleeper)
        return self._clients["tpdb"]

    def _source_ready(self, name: str) -> bool:
        if name == "metatube":
            return bool(self.config.get("metatube_enabled")
                        and self.config.get("metatube_url")
                        and not self.config.get("url_error"))
        if name == "javdb":
            return bool(self.config.get("javdb_enabled")
                        and (self.config.get("javdb_token")
                             or (self.config.get("javdb_username")
                                 and self.config.get("javdb_password"))))
        if name == "tpdb":
            return bool(self.config.get("tpdb_enabled")
                        and self.config.get("tpdb_token"))
        return False

    def _code_sources(self) -> List[str]:
        # JavDB is the primary catalogue source when credentials are present;
        # MetaTube enriches/falls back; ThePornDB is the last catalogue check.
        return [name for name in ("javdb", "metatube", "tpdb")
                if self._source_ready(name)]

    @staticmethod
    def _source_error(source: str, exc: Exception) -> str:
        label = {"javdb": "JavDB", "metatube": "MetaTube",
                 "tpdb": "ThePornDB"}.get(source, source)
        auth = isinstance(exc, (JavDBAuthError, TpdbAuthError, MetatubeAuthError))
        rate = isinstance(exc, (JavDBRateLimitError, TpdbRateLimitError,
                                MetatubeRateLimitError))
        network = isinstance(exc, (JavDBNetworkError, TpdbNetworkError,
                                   MetatubeNetworkError))
        if auth:
            return f"{label} 认证失败"
        if rate:
            return f"{label} 限流"
        if network:
            return f"{label} 网络或服务异常"
        return f"{label} 返回异常数据"

    def _lookup_code(self, code: str) -> Tuple[Optional[Dict[str, Any]], str, str]:
        """Try enabled sources in order. Return (metadata, source, error)."""
        notes: List[str] = []
        sources = self._code_sources()
        label_map = {"javdb": "JavDB", "metatube": "MetaTube",
                     "tpdb": "ThePornDB"}
        for index, source in enumerate(sources):
            try:
                if source == "javdb":
                    outcome = self._javdb_client().search(code)
                    found = outcome.kind is JavDBOutcomeKind.FOUND
                elif source == "metatube":
                    providers = provider_filter(self.config)
                    client = self._client_for_config()
                    outcome = (client.lookup(code, providers=providers)
                               if providers else client.lookup(code))
                    found = outcome.kind is MetatubeOutcomeKind.FOUND
                else:
                    outcome = self._tpdb_client().lookup_jav(code)
                    found = outcome.kind is TpdbOutcomeKind.FOUND
            except Exception as exc:
                if not isinstance(exc, (JavDBError, TpdbError, MetatubeError)):
                    raise
                notes.append(self._source_error(source, exc))
                # Preserve the established MetaTube-only failure contract.
                if source == "metatube" and index == 0 and len(sources) == 1 \
                        and isinstance(exc, (MetatubeAuthError, MetatubeRateLimitError)):
                    raise
                continue
            if not found or not isinstance(outcome.metadata, dict):
                notes.append(f"{label_map[source]} 未找到")
                continue
            meta = copy.deepcopy(outcome.metadata)
            if source == "javdb":
                meta["source"] = "javdb"
                meta["javdb_id"] = code
            elif source == "metatube":
                # All bundled MetaTube clients set this already.  Keep the
                # routing marker valid for injected/fake clients and for
                # cached payloads produced by the earlier MetaTube-only engine.
                meta.setdefault("source", "metatube")
            if not meta.get("title"):
                notes.append(f"{label_map[source]} 结果缺少标题")
                continue
            return meta, source, ""
        if len(sources) == 1 and len(notes) == 1 \
                and notes[0].endswith(" 未找到"):
            return None, sources[0], f"{label_map[sources[0]]} 未找到匹配番号"
        return None, "", "；".join(notes) or "未启用可用的刮削源"

    @staticmethod
    def _definitive_lookup(result: Tuple[Optional[Dict[str, Any]], str, str]) -> bool:
        """Only definite hits/misses may be reused for another download row.

        A transport/auth/rate error must be retried for the next entry instead
        of poisoning the cache for every alias of the same code.
        """
        if result[0] is not None:
            return True
        parts = [part for part in str(result[2] or "").split("；") if part]
        return bool(parts) and all(
            part.endswith("未找到匹配番号") or part.endswith(" 未找到")
            or part.endswith("结果缺少标题") for part in parts)

    def run_once(self, force: bool = False, limit: Optional[int] = None,
                 _acquired: bool = False) -> Dict[str, Any]:
        if not _acquired:
            if not self._active.acquire(blocking=False):
                return {"busy": True, "message": "已有整理任务正在进行"}
        started = self.clock()
        try:
            return self._run_locked(force=force, limit=limit, started=started)
        finally:
            self._active.release()

    def _run_locked(self, *, force: bool, limit: Optional[int], started: float) -> Dict[str, Any]:
        if not self.config.get("enabled"):
            return {"started": False, "message": "插件未启用"}
        problem = self._config_problem()
        if problem:
            self._log(problem, "warning")
            self.store.save()
            return {"started": False, "message": problem}
        compiled = compile_bindings(self.config.get("bindings") or [])
        for err in compiled.errors:
            self._log(f"绑定「{err.name or err.binding_id or err.index + 1}」未启用：{err.reason}", "warning")
        entries: List[DownloadEntry] = []
        for binding in compiled.bindings:
            found, problems = discover_downloads(binding)
            entries.extend(found)
            for item in problems:
                self._log(item, "warning")
        snapshot = self.store.snapshot()
        items = snapshot.get("items", {})
        now = self.clock()
        todo = []
        for entry in entries:
            try:
                manifest = manifest_of(entry)
            except Exception as exc:
                self._log(f"{entry.label} 无法计算清单：{_one_line(exc)}", "warning")
                continue
            old = items.get(entry.key) or {}
            if not force and old.get("manifest") == manifest and old.get("status") in ("done", "unsupported"):
                continue
            # Stored failed rows belong to an older manifest unless retry_manifest matches.
            if not force and old.get("status") == "failed" and old.get("retry_manifest") == manifest \
                    and float(old.get("next_retry") or 0) > now:
                continue
            todo.append((entry, manifest, old))
        todo.sort(key=lambda item: (float(item[2].get("next_retry") or 0)
                                    if item[2].get("retry_manifest") == item[1] else 0, item[0].key))
        max_items = self.config["run_limit"] if limit is None else max(1, min(int(limit), 50))
        batch = todo[:max_items]
        summary = {"processed": 0, "done": 0, "failed": 0, "unsupported": 0,
                   "not_found": 0, "scanned": len(entries), "busy": False}
        lookup_cache: Dict[str, Any] = {}
        abort = False
        for entry, manifest, old in batch:
            if self._stop.is_set():
                break
            attempts = int(old.get("attempts") or 0) + 1 if old.get("retry_manifest") == manifest else 1
            summary["processed"] += 1
            meta: Optional[Dict[str, Any]] = None
            source_name = ""
            lookup_error = ""
            try:
                code = code_for_entry(entry)
            except UnsupportedEntry as exc:
                # ThePornDB's native route is filename based for western
                # releases that deliberately carry no catalogue code.
                if not (self._source_ready("tpdb") and
                        adult_category_of(entry.name, "") == "western"):
                    summary["unsupported"] += 1
                    self._record(entry, status="unsupported", stage="识别番号", reason=str(exc),
                                 manifest=manifest, attempts=0)
                    continue
                videos = sorted(p for p in entry.files
                                if os.path.splitext(p)[1].lower() in VIDEO_EXTS)
                if not videos:
                    summary["unsupported"] += 1
                    self._record(entry, status="unsupported", stage="识别番号", reason=str(exc),
                                 manifest=manifest, attempts=0)
                    continue
                scene_outcome = None
                scene_error = ""
                try:
                    for video in videos[:1]:
                        candidate = self._tpdb_client().lookup_scene(
                            western_parse_name(os.path.basename(video)))
                        if candidate.kind is TpdbOutcomeKind.FOUND:
                            scene_outcome = candidate
                            break
                except TpdbAuthError:
                    scene_error = "ThePornDB 令牌被拒绝"
                except TpdbRateLimitError:
                    scene_error = "ThePornDB 限流，稍后自动重试"
                except TpdbNetworkError:
                    scene_error = "ThePornDB 网络或服务异常"
                except TpdbError:
                    scene_error = "ThePornDB 返回异常数据"
                if scene_outcome is None:
                    summary["not_found"] += 1
                    summary["failed"] += 1
                    self._fail(entry, "查询 ThePornDB",
                               scene_error or "ThePornDB 未找到匹配场景",
                               attempts, manifest=manifest)
                    continue
                meta = copy.deepcopy(scene_outcome.metadata)
                source_name = "tpdb"
                raw_scene_id = str(meta.get("tpdb_id") or "").strip()
                safe_scene_id = re.sub(r"[^A-Za-z0-9._-]+", "-",
                                       raw_scene_id)[:48].strip("-")
                if not safe_scene_id:
                    safe_scene_id = hashlib.sha1(
                        "|".join(videos).encode("utf-8")).hexdigest()[:12]
                code = "TPDB-" + safe_scene_id
            except Exception as exc:
                summary["failed"] += 1
                self._fail(entry, "识别番号", str(exc), attempts, manifest=manifest)
                continue

            if meta is None:
                cached = lookup_cache.get(code)
                if cached is None:
                    try:
                        cached = self._lookup_code(code)
                    except (MetatubeAuthError, MetatubeRateLimitError) as exc:
                        summary["failed"] += 1
                        reason = ("MetaTube 令牌被拒绝" if isinstance(exc, MetatubeAuthError)
                                  else "MetaTube 限流，稍后自动重试")
                        self._fail(entry, "查询 MetaTube", reason, attempts,
                                   code=code, manifest=manifest)
                        abort = True
                        break
                    except Exception as exc:
                        summary["failed"] += 1
                        self._fail(entry, "查询刮削源",
                                   f"查询异常（{type(exc).__name__}）",
                                   attempts, code=code, manifest=manifest)
                        continue
                    if self._definitive_lookup(cached):
                        lookup_cache[code] = cached
                meta, source_name, lookup_error = cached
                if meta is None:
                    summary["failed"] += 1
                    if "未找到" in lookup_error:
                        summary["not_found"] += 1
                    single = len(self._code_sources()) == 1
                    display = {"javdb": "JavDB", "metatube": "MetaTube",
                               "tpdb": "ThePornDB"}.get(source_name, "刮削源")
                    stage = ("查询 " + display) if single else "查询刮削源"
                    self._fail(entry, stage, lookup_error or "未找到匹配结果",
                               attempts, code=code, manifest=manifest)
                    continue
            if not isinstance(meta, dict) or not meta.get("title"):
                summary["failed"] += 1
                self._fail(entry, "查询刮削源", "返回结果缺少标题", attempts,
                           code=code, manifest=manifest)
                continue
            # Validate batch ordering and target before writing anything.
            try:
                meta = self._prepare_meta(meta, entry, code)
                plan = plan_destination(entry.binding, entry, code)
                if manifest_of(entry) != manifest:
                    raise EngineError("刮削期间下载内容发生变化，已放弃本次整理")
                poster = self._deliver(entry, plan, code, meta, attempts, manifest)
            except Exception as exc:
                summary["failed"] += 1
                self._fail(entry, "整理入库", str(exc) if isinstance(exc, EngineError) else
                           f"{type(exc).__name__}: {_one_line(exc)}", attempts,
                           code=code, manifest=manifest, meta=meta)
                continue
            summary["done"] += 1
            rel_files = {os.path.relpath(src, entry.path if entry.is_dir else os.path.dirname(entry.path)):
                         rel for src, rel in plan.dest_rels.items()}
            self._record(entry, status="done", stage="完成", code=code, meta=meta, manifest=manifest,
                         lib_dir=plan.lib_dir, poster=poster or "", attempts=0, files=rel_files)
            self._log(f"{entry.label} → {code}：已入库，标题《{_one_line(meta.get('title'), 80)}》"
                      + (f"，海报 {poster}" if poster else ""))

        finished = self.clock()

        def commit(state):
            run = {"started_at": int(started), "finished_at": int(finished),
                   "force": bool(force), **summary, "todo": len(todo),
                   "aborted": bool(self._stop.is_set() or abort)}
            state["last_run"] = run
            stats = state.setdefault("stats", {"runs": 0, "linked": 0, "failed": 0})
            stats["runs"] = int(stats.get("runs") or 0) + 1
            stats["linked"] = int(stats.get("linked") or 0) + summary["done"]
            stats["failed"] = int(stats.get("failed") or 0) + summary["failed"]
            if summary["processed"] and not summary["done"] and not summary["failed"] \
                    and not summary["unsupported"]:
                pass
            if summary["processed"]:
                state.setdefault("logs", []).append({
                    "ts": int(finished), "level": "info" if summary["failed"] == 0 else "warning",
                    "message": f"本轮扫描 {summary['scanned']} 条，处理 {summary['processed']} 条："
                               f"入库 {summary['done']}，失败 {summary['failed']}",
                })
            return run

        run = self.store.mutate(commit)
        return run

    def _deliver(self, entry: DownloadEntry, plan: DestinationPlan, code: str,
                 meta: Dict[str, Any], attempts: int, manifest: str) -> Optional[str]:
        binding = entry.binding
        root = binding.library_root
        _mkdir_safe(plan.lib_dir, root)
        # Hard-link videos and sidecars. Existing links are accepted only when
        # they are the exact same inode; unrelated library files are never overwritten.
        for source in sorted(plan.dest_rels):
            rel = plan.dest_rels[source]
            target = os.path.join(plan.lib_dir, rel)
            if not is_within(target, plan.lib_dir, include_root=False):
                raise EngineError("目标文件名越出作品目录")
            validate_path(source, binding.download_root, include_root=False)
            parent = os.path.dirname(target)
            if parent != plan.lib_dir:
                _mkdir_safe(parent, root)
            validate_path(target, root, include_root=False)
            try:
                src_stat = os.lstat(source)
            except OSError as exc:
                raise EngineError("读取下载源失败") from exc
            if not stat.S_ISREG(src_stat.st_mode) or stat.S_ISLNK(src_stat.st_mode):
                raise EngineError("下载源不是普通文件")
            try:
                dst_stat = os.lstat(target)
            except FileNotFoundError:
                dst_stat = None
            except OSError as exc:
                raise EngineError("无法检查媒体库目标文件") from exc
            if dst_stat is not None:
                if not stat.S_ISREG(dst_stat.st_mode) or stat.S_ISLNK(dst_stat.st_mode):
                    raise EngineError(f"媒体库目标已存在且不是普通文件：{rel}")
                if (dst_stat.st_dev, dst_stat.st_ino) != (src_stat.st_dev, src_stat.st_ino):
                    raise EngineError(f"媒体库目标已存在不同文件，未覆盖：{rel}")
                verify_written_file(target, root, identity=(src_stat.st_dev, src_stat.st_ino))
                continue
            try:
                os.link(source, target)
            except OSError as exc:
                raise EngineError(f"硬链接失败（{type(exc).__name__}）：{rel}") from exc
            verify_written_file(target, root, identity=(src_stat.st_dev, src_stat.st_ino))

        # ``plan.stems`` are library-relative media basenames (used to build
        # destination names above).  The artwork/NFO module expects absolute
        # paths without extension, so resolve them against this work's folder.
        stems = [os.path.join(plan.lib_dir, name) for name in plan.stems]
        profile = binding.media_profile
        poster: Optional[str] = None
        cover = meta.get("cover")
        features = normalize_features(self.config)
        cover_override = None
        # Image post-processing is a MetaTube provider capability; other
        # scrapers keep their own artwork and never produce the warnings for
        # a missing MetaTube identity.
        metatube_artwork = str(meta.get("source") or "") == "metatube"
        add_badge = bool(metatube_artwork and features["enable_badges"]
                         and has_chinese_subtitles(entry.files))
        custom_image = bool(metatube_artwork and (
            features["primary_image_ratio"] != -1.0
            or features["default_image_quality"] != 90))
        if add_badge or custom_image:
            provider, movie_id = _metatube_image_identity(meta)
            if provider and movie_id:
                try:
                    options = {
                        "quality": features["default_image_quality"],
                    }
                    if add_badge:
                        options["badge"] = features["badge_url"]
                    if features["primary_image_ratio"] != -1.0:
                        options["ratio"] = features["primary_image_ratio"]
                    cover_override = self._client_for_config().fetch_primary_image(
                        provider, movie_id, **options)
                except Exception as exc:
                    self._log(
                        f"{code}：MetaTube 主图获取失败，回退普通封面"
                        f"（{type(exc).__name__}）", "warning")
            else:
                self._log(f"{code}：缺少 MetaTube 来源标识，跳过主图增强",
                          "warning")
        poster = artwork.place_metatube_cover(
            self.requester, plan.lib_dir, stems, root, profile,
            cover_url=cover if isinstance(cover, str) and cover else None,
            previews=meta.get("previews") or [], code=code, name=meta.get("title"),
            source_video=plan.first_source, tool_runner=self.tool_runner,
            cover_override=cover_override)
        if poster is None:
            extracted = artwork.extract_frame_poster(
                plan.first_source, plan.lib_dir, stems, root, profile, tool_runner=self.tool_runner)
            if extracted:
                poster = "frame"
        thumbs = artwork.actor_thumbs(self.requester, meta, plan.lib_dir, root)
        # plan.episode_map is keyed by bare stems, while artwork expects the
        # same absolute stems it receives in ``stems`` (otherwise TV-form NFO
        # targets are relative paths and fail the library-root safety check).
        episode_map = (
            {os.path.join(plan.lib_dir, name): season_episode
             for name, season_episode in plan.episode_map.items()}
            if plan.episode_map else None)
        artwork.write_metadata_files(
            plan.lib_dir, stems, meta, code, thumbs, root=root, profile=profile,
            episode_map=episode_map)
        return poster
