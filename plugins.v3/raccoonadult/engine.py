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
import uuid
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from . import adult, artwork, naming
from .actor_profiles import ActorProfileCache, emby_service_connection, sync_actor_profiles
from .artwork_canonical import canonicalize_work_assets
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
from .naming import (IGNORED_EXTS, MAX_EMBY_VERSIONS, SUBTITLE_EXTS, VIDEO_EXTS,
                     adult_code_conflict, adult_code_of, episode_assignments,
                     episode_stem_name, entry_code, parse_episode_stem,
                     version_labels, version_stem_name)
from .safety import (SafetyError, is_within, remove_path,
                     validate_directory_pair, validate_path,
                     verify_written_file)
from .store import StateStore
from .summary import (clean_plot, is_chinese_plot, needs_translation,
                      split_for_translation)
from .theporndb import (TpdbAuthError, TpdbClient, TpdbError,
                        TpdbNetworkError, TpdbOutcomeKind, TpdbProtocolError,
                        TpdbRateLimitError)

try:  # MoviePilot 运行时提供；纯单元测试环境没有 app 包
    from app.sdk.events import eventmanager
    from app.schemas.types import EventType
except Exception:  # pragma: no cover - 测试环境降级
    eventmanager = None
    EventType = None


def _download_hashes_for_source(
        src: str, tasks: Optional[Iterable[Any]] = None) -> List[str]:
    """查询 MoviePilot 下载器中内容路径恰好等于 ``src`` 的任务 hash。

    MoviePilot v3.3.10 的 ``DownloadFileDeleted`` 事件只识别 ``hash``，旧版
    插件发送的 ``src`` 会被核心直接忽略。这里按已归一化的 ``content_path``
    精确匹配，避免把同目录下其他任务的种子误删；查询失败返回空列表，由调用
    方保留仅含 ``src`` 的兼容通知。
    """
    if tasks is None:
        try:
            from app.chain.download import DownloadChain
            tasks = DownloadChain().list_torrents(include_all_tags=True) or []
        except Exception as exc:  # 插件单测或下载器暂不可用时不影响删除流程
            logging.getLogger(__name__).warning(
                "[浣熊] 查询下载任务失败，无法匹配种子 hash：%s", type(exc).__name__)
            return []

    target = os.path.normcase(os.path.abspath(src))
    hashes: List[str] = []
    seen = set()
    for task in tasks:
        raw = getattr(task, "content_path", None) or getattr(task, "path", None)
        if not isinstance(raw, (str, os.PathLike)):
            continue
        path = os.fspath(raw)
        if not isinstance(path, str) or not path or not os.path.isabs(path):
            continue
        if os.path.normcase(os.path.abspath(path)) != target:
            continue
        hash_str = getattr(task, "hash", None)
        if not isinstance(hash_str, str) or not hash_str.strip():
            continue
        hash_str = hash_str.strip()
        if hash_str.lower() in seen:
            continue
        seen.add(hash_str.lower())
        hashes.append(hash_str)
    return hashes


def _linked_deletion_guard_plugins() -> List[str]:
    """Return enabled sibling plugins that turn media-library deletes into
    download-source deletes.

    ScrapeFileClean watches the library for deleted videos, removes every
    hardlink of the same inode, and broadcasts ``DownloadFileDeleted``.
    Our own cleanup of an unreferenced version copy then looks exactly like
    a user deleting the source, so the whole work (including its torrent)
    can be removed.  When such a plugin is active, keep our automatic video
    cleanup hands-off instead of unlinking anything in the library.
    """
    try:
        from app.sdk.plugin.manager import PluginManager
        manager = PluginManager()
    except Exception:  # 纯单元测试或插件管理器尚未装配
        return []
    active: List[str] = []
    for plugin_id in ("ScrapeFileClean",):
        try:
            if manager.get_plugin_state(plugin_id):
                active.append(plugin_id)
        except Exception:
            continue
    return active


def _notify_download_file_deleted(src: str) -> None:
    """下载源删除后通知 MoviePilot（下载器助手据此删种）。

    MoviePilot v3 的核心事件处理只识别 ``hash``；先按源路径找到对应下载
    任务，再为每个 hash 发送事件。找不到 hash 时仍发送 ``src`` 以兼容旧版，
    且任何查询/事件总线异常都不影响删除流程。
    """
    if eventmanager is None or EventType is None:
        return
    hashes = _download_hashes_for_source(src)
    payloads = ([{"hash": hash_str, "src": src} for hash_str in hashes]
                if hashes else [{"src": src}])
    for payload in payloads:
        try:
            eventmanager.send_event(EventType.DownloadFileDeleted, payload)
        except Exception as exc:  # pragma: no cover - 事件总线异常不影响删除
            logging.getLogger(__name__).warning(
                "[浣熊] 发送 DownloadFileDeleted 事件失败：%s", type(exc).__name__)

# 事件监听调度：检查的是监听器内存信号，间隔可以很短；每批处理条数只决定
# 单次运行的窗口大小，余下队列会由定时调度自动续跑。
MIN_SCAN_INTERVAL = 1
DEFAULT_SCAN_INTERVAL = 2
MAX_SCAN_INTERVAL = 3600
MIN_RUN_LIMIT = 1
DEFAULT_RUN_LIMIT = 20
MAX_RUN_LIMIT = 200

# 封面管线版本：旧版本曾把抽帧误记为 primary，且 raw 失败也会覆盖已有图。
# v4 修复重新整理后旧版本戳残留，并允许旧版非 MetaTube 原图自动重裁为竖版。
# 缺少该版本戳的历史记录由巡检分批换成官方成品图或裁剪后的竖版封面。
COVER_PIPELINE_REVISION = 4
COVER_PIPELINE_LEGACY_REVISION = 3
# 下载清单语义版本。v3 只记录实际交付的内容，不再把插件会维护的封面
# 和不会交付的源 NFO 算作作品身份；否则刷新封面就会让下一轮扫描误以为
# 原片变了。旧完成记录在已交付内容仍与媒体库同硬链接时只迁移清单。
MANIFEST_REVISION = 3
COVER_REPAIR_RETRY_SECONDS = 6 * 3600
# 每次扫描最多修复的作品数。只统计真正请求官方接口的条目；已完成、
# 冷却中或已换自定义封面的记录直接跳过，不占名额。每张交付后立即落盘，
# 中途停止时已完成的作品不会重做。
COVER_REPAIR_BATCH_SIZE = 20


def _poster_digest(stems: Iterable[str]) -> str:
    """返回作品主海报内容指纹；用于确认内置图未被用户自行替换。"""
    for stem in stems:
        stem = str(stem)
        for target in (stem + "-poster.jpg",
                       os.path.join(os.path.dirname(stem), "poster.jpg")):
            if not os.path.isfile(target):
                continue
            digest = hashlib.sha256()
            try:
                with open(target, "rb") as handle:
                    while True:
                        chunk = handle.read(128 * 1024)
                        if not chunk:
                            break
                        digest.update(chunk)
            except OSError:
                continue
            return "sha256:" + digest.hexdigest()
    return ""


def _cover_record_fields(poster: Optional[str], lib_dir: str,
                         stems: Iterable[str]) -> Dict[str, Any]:
    """返回一次成功交付应写入的封面维护标记。

    抽帧和预览只是兜底：必须显式清掉从旧记录继承的版本戳，否则重新整理
    降级后会被误判为已修复，后续巡检不再升级成竖版成品图。
    """
    if not poster:
        return {}
    fields: Dict[str, Any] = {"cover_managed_by": "raccoonadult"}
    if poster != "frame" and not str(poster).endswith("-preview"):
        fields["cover_pipeline_rev"] = COVER_PIPELINE_REVISION
        digest = _poster_digest(os.path.join(lib_dir, name) for name in stems)
        if digest:
            fields["cover_fingerprint"] = digest
    else:
        fields["cover_pipeline_rev"] = 0
        fields["cover_fingerprint"] = ""
        fields["cover_refreshed_at"] = 0
    return fields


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


_RECOVERABLE_UID_SOURCES = {
    "javdb": "javdb", "metatube": "metatube",
    "theporndb": "theporndb", "javrate": "javrate",
    "pornhub": "pornhub", "faphouse": "faphouse",
    "myfans": "myfans", "filename": "filename",
}


def _xml_tree(value):
    """Comparable XML shape, independent of entity spelling/whitespace."""
    return (value.tag, tuple(sorted(value.attrib.items())),
            (value.text or "").strip(),
            tuple(_xml_tree(child) for child in list(value)))


def recover_movie_nfo(lib_dir: str, code: str) -> Optional[Dict[str, Any]]:
    """Rebuild metadata only when the on-disk NFO is exactly our movie format.

    This is deliberately narrower than a generic Kodi importer.  A folder
    with no state row is untrusted; recovering an arbitrary hand-written
    NFO would silently bless it as plugin-owned.  We therefore parse only
    evidenced fields, reserialize with this plugin's own writer, and require
    the XML tree to be structurally identical.  No network or file writes.
    """
    if (not isinstance(code, str) or not code
            or code != os.path.basename(code) or "\x00" in code):
        return None
    path = os.path.join(lib_dir, "movie.nfo")
    try:
        mode = os.lstat(path)
        if (not stat.S_ISREG(mode.st_mode) or stat.S_ISLNK(mode.st_mode)
                or mode.st_size > 2 * 1024 * 1024):
            return None
        with open(path, "rb") as stream:
            raw = stream.read(2 * 1024 * 1024 + 1)
        if len(raw) > 2 * 1024 * 1024:
            return None
        original_tree = ET.fromstring(raw.decode("utf-8-sig"))
        if original_tree.tag != "movie":
            return None
        def texts(tag):
            return [str(node.text or "").strip() for node in
                    list(original_tree) if node.tag == tag]
        def first(tag):
            values = texts(tag)
            return values[0] if values and values[0] else ""
        title = first("title")
        uid = original_tree.find("uniqueid")
        if not title or uid is None:
            return None
        identity = str(uid.text or "").strip()
        source = _RECOVERABLE_UID_SOURCES.get(str(uid.get("type") or ""))
        if source is None or not identity:
            return None
        meta: Dict[str, Any] = {"source": source}
        if source == "metatube":
            meta["metatube_id"] = identity
        elif source == "theporndb":
            meta["tpdb_id"] = identity
        elif source == "javrate":
            meta["javrate_id"] = identity
        elif source in ("pornhub", "faphouse"):
            meta["site_id"] = identity
        elif source == "myfans":
            meta["myfans_id"] = identity
        original = first("originaltitle")
        if original:
            meta.update(title_zh=title, original_title=original, title=original)
        else:
            meta["title"] = title
        for tag, key in (("tagline", "tagline"), ("plot", "plot"),
                         ("trailer", "trailer"),
                         ("premiered", "date"), ("studio", "maker"),
                         ("set", "series")):
            value = first(tag)
            if value:
                meta[key] = value
        if texts("plot") and texts("outline") and first("plot") != first("outline"):
            return None
        directors = list(dict.fromkeys(filter(None, texts("director"))))
        if directors:
            meta["director"] = directors
        rating = first("rating")
        if rating:
            nested = original_tree.find("ratings/rating")
            provider = str(nested.get("name") or "") if nested is not None else ""
            try:
                number = float(rating)
                if not (number > 0):
                    return None
            except ValueError:
                return None
            if provider == "metatube":
                meta["metatube_rating"] = number
            else:
                meta["score"] = number
        actors: List[str] = []
        actor_thumbs: Dict[str, str] = {}
        for actor in original_tree.findall("actor"):
            name = str(actor.findtext("name") or "").strip()
            if not name:
                continue
            actors.append(name)
            thumb = str(actor.findtext("thumb") or "").strip()
            if thumb:
                actor_thumbs[name] = thumb
        if actors:
            meta["actors"] = actors
        tags = list(filter(None, texts("genre")))
        if tags:
            meta["tags"] = tags
        try:
            replay = adult.serialize_nfo(meta, code, actor_thumbs)
            if _xml_tree(ET.fromstring(replay)) != _xml_tree(original_tree):
                return None
        except (ET.ParseError, TypeError, ValueError, AttributeError):
            return None
        return {"meta": meta, "source": source, "title": title}
    except (OSError, UnicodeError, ET.ParseError):
        return None


def _scan_library_entry(binding: Binding, name: str) -> Optional[DownloadEntry]:
    """Read one direct child of a library root without following links."""
    root = binding.library_root
    path = os.path.join(root, name)
    try:
        st = os.lstat(path)
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
            return None
        validate_path(path, root, include_root=False)
        files: List[str] = []
        for directory, dirs, filenames in os.walk(path, followlinks=False):
            validate_path(directory, root, include_root=False)
            dirs[:] = sorted(d for d in dirs if not d.startswith(".")
                             and not os.path.islink(os.path.join(directory, d)))
            for filename in sorted(filenames):
                if _is_ignored(filename):
                    continue
                child = os.path.join(directory, filename)
                mode = os.lstat(child).st_mode
                if stat.S_ISREG(mode) and not stat.S_ISLNK(mode):
                    validate_path(child, root, include_root=False)
                    files.append(child)
        return DownloadEntry(binding=binding, name=name, path=path,
                             is_dir=True, files=tuple(files),
                             key=binding.id + ":" + name)
    except (OSError, SafetyError):
        return None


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


def _row_library_stems(row: Dict[str, Any], lib_dir: str, root: str) -> List[str]:
    """Derive library-relative media stems for one recorded work.

    State snapshots are local data, but a stale/corrupt row must never turn
    a cover lookup or replacement into a write outside its own work folder.
    """
    if not isinstance(lib_dir, str) or not os.path.isabs(lib_dir):
        return []
    base = os.path.abspath(lib_dir)
    if os.path.dirname(base).rstrip(os.sep) != os.path.abspath(root).rstrip(os.sep):
        return []
    validate_path(base, root, include_root=False)
    files = row.get("files")
    values: Iterable[Any] = (
        files.values() if isinstance(files, dict)
        else files if isinstance(files, (list, tuple)) else ())
    stems = set()
    for relative in values:
        if not isinstance(relative, str) or not relative.strip() or "\x00" in relative:
            continue
        normalized = os.path.normpath(relative)
        if os.path.isabs(normalized) or normalized == os.pardir \
                or normalized.startswith(os.pardir + os.sep):
            continue
        path = os.path.join(base, normalized)
        if not is_within(path, base, include_root=False):
            continue
        if os.path.splitext(path)[1].lower() in VIDEO_EXTS:
            stems.add(os.path.splitext(path)[0])
    return sorted(stems)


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
        interval = int(DEFAULT_SCAN_INTERVAL if raw_interval in (None, "") else raw_interval)
    except (TypeError, ValueError):
        interval = DEFAULT_SCAN_INTERVAL
    try:
        batch = int(DEFAULT_RUN_LIMIT if raw_batch in (None, "") else raw_batch)
    except (TypeError, ValueError):
        batch = DEFAULT_RUN_LIMIT
    javdb_ready = bool(javdb_token or (javdb_user and javdb_password))
    tpdb_ready = bool(tpdb_token)
    javdb_requested = (flag("javdb_enabled") if "javdb_enabled" in cfg
                       else javdb_ready)
    tpdb_requested = (flag("tpdb_enabled") if "tpdb_enabled" in cfg
                      else tpdb_ready)
    result = {
        "enabled": flag("enabled"),
        "delete_torrent_enabled": flag("delete_torrent_enabled"),
        # MetaTube used to be the only source.  Preserve it for older
        # saved configurations that have no explicit source switch, while
        # still honouring an explicit false from the new settings dialog.
        "metatube_enabled": flag("metatube_enabled", True),
        "metatube_url": url,
        "metatube_token": str(migrated(
            "metatube_token", "adult_metatube_token") or "").strip(),
        # A source cannot be switched on without its required credentials.
        # Keep the requested flag only as effective state; a legacy config
        # carrying a token is still allowed, while a newly enabled source
        # without a token/account is normalized to disabled.
        "javdb_enabled": javdb_requested and javdb_ready,
        "javdb_username": javdb_user,
        "javdb_password": javdb_password,
        "javdb_token": javdb_token,
        "tpdb_enabled": tpdb_requested and tpdb_ready,
        "tpdb_token": tpdb_token,
        "url_error": url_error,
        "bindings": effective_specs(cfg, dirs),
        "directories": dirs,
        "media_profile": normalize_profile(cfg.get("media_profile")),
        "scan_interval": max(MIN_SCAN_INTERVAL, min(interval, MAX_SCAN_INTERVAL)),
        "run_limit": max(MIN_RUN_LIMIT, min(batch, MAX_RUN_LIMIT)),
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


_COVER_LINK_NAMES = frozenset({"poster.jpg", "folder.jpg", "backdrop.jpg"})
_COVER_LINK_SUFFIXES = ("-poster.jpg", "-fanart.jpg")


def _is_cover_sidecar(path: str) -> bool:
    leaf = os.path.basename(path).lower()
    return leaf in _COVER_LINK_NAMES or leaf.endswith(_COVER_LINK_SUFFIXES)


def _is_manifest_ignored_sidecar(path: str) -> bool:
    """插件维护的封面和不会交付的源 NFO 不代表下载内容有没有变化。"""
    return _is_cover_sidecar(path) or os.path.splitext(path)[1].lower() == ".nfo"


def manifest_of(entry: DownloadEntry) -> str:
    rows = []
    for path in entry.files:
        if _is_manifest_ignored_sidecar(path):
            continue
        st = os.lstat(path)
        if not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode):
            raise EngineError("下载源包含非普通文件，已停止处理该条目")
        rel = os.path.relpath(path, entry.path if entry.is_dir else os.path.dirname(entry.path))
        rows.append([rel.replace(os.sep, "/"), st.st_dev, st.st_ino, st.st_size,
                     getattr(st, "st_mtime_ns", int(st.st_mtime * 1e9))])
    payload = json.dumps(sorted(rows), ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def delivered_links_intact(entry: DownloadEntry, row: Dict[str, Any]) -> bool:
    """判断旧完成记录的下载源是否仍与已交付媒体库文件完全相同。

    只用于升级历史清单格式：若用户重新下载并替换了源文件，旧媒体库仍指向
    旧 inode，此时返回 False，让引擎按正常流程重新匹配并更新媒体库。
    插件自己会改写的封面和从未交付的源 NFO 不参与判断，否则一次正常的
    封面刷新或一份旧 NFO 就会让整条完成记录被当作新下载重复刮削。
    """
    if row.get("status") != "done":
        return False
    lib_dir = row.get("lib_dir")
    files = row.get("files")
    if not isinstance(lib_dir, str) or not lib_dir or not isinstance(files, dict) or not files:
        return False
    source_base = entry.path if entry.is_dir else os.path.dirname(entry.path)
    checked = 0
    for source in entry.files:
        if _is_manifest_ignored_sidecar(source):
            continue
        rel = os.path.relpath(source, source_base)
        dest_rel = files.get(rel)
        if dest_rel is None:
            dest_rel = files.get(rel.replace(os.sep, "/"))
        safe_rel = _safe_relative_file(dest_rel)
        if safe_rel is None:
            return False
        target = os.path.abspath(os.path.join(lib_dir, safe_rel))
        if not is_within(target, os.path.abspath(lib_dir), include_root=False):
            return False
        try:
            src_st = os.lstat(source)
            dst_st = os.lstat(target)
        except OSError:
            return False
        if not stat.S_ISREG(src_st.st_mode) or stat.S_ISLNK(src_st.st_mode):
            return False
        if not stat.S_ISREG(dst_st.st_mode) or stat.S_ISLNK(dst_st.st_mode):
            return False
        if (src_st.st_dev, src_st.st_ino, src_st.st_size) != (
                dst_st.st_dev, dst_st.st_ino, dst_st.st_size):
            return False
        checked += 1
    return checked > 0


def _safe_relative_file(value: Any) -> Optional[str]:
    if not isinstance(value, str) or not value.strip():
        return None
    normal = os.path.normpath(value)
    if (os.path.isabs(normal) or normal in (".", "..")
            or normal.startswith(".." + os.sep)):
        return None
    return normal


def _row_source_paths(binding: Binding, row: Dict[str, Any],
                      files: Dict[str, Any]) -> Tuple[Dict[str, str], str]:
    """Resolve historical source paths without trusting arbitrary row paths."""
    name = row.get("name")
    if not isinstance(name, str) or not name or name in (".", "..") \
            or os.path.basename(name) != name:
        return {}, "下载时的文件或文件夹名称记录不正确，找不到原视频在哪里"
    source_is_dir = row.get("source_is_dir")
    if not isinstance(source_is_dir, bool):
        # Older rows did not persist the entry type.  A single-file entry's
        # relative map key is exactly its top-level name; otherwise the
        # historical entry was a download directory.
        source_is_dir = not (len(files) == 1 and name in files)
    source_root = (os.path.join(binding.download_root, name)
                   if source_is_dir else binding.download_root)
    try:
        validate_path(source_root, binding.download_root,
                      include_root=not source_is_dir)
    except (SafetyError, ValueError):
        return {}, "这条记录里保存的下载位置超出了当前设置的下载文件夹，无法确认原视频在哪里"
    resolved: Dict[str, str] = {}
    for relative in files:
        normal = _safe_relative_file(relative)
        if normal is None:
            continue
        candidate = os.path.join(source_root, normal)
        try:
            validate_path(candidate, binding.download_root, include_root=False)
        except (SafetyError, ValueError):
            continue
        resolved[relative] = candidate
    return resolved, ""


def _sync_cover_hardlinks(binding: Binding, lib_dir: str,
                          pairs: Iterable[Tuple[str, str, str]]) -> int:
    """Keep delivered folder artwork linked to its recorded source file.

    Artwork replacement writes an independent inode into the library.  If the
    original download also supplied a folder poster, that alias would silently
    stop being a hard link.  Publish the refreshed bytes to the recorded source
    first, then atomically rebuild the library link.  Only known artwork names
    are touched; videos, NFOs and unrelated sidecars are never modified.
    """
    repaired = 0
    for source, target, relative in pairs:
        if not isinstance(relative, str):
            continue
        normal = _safe_relative_file(relative)
        if normal is None:
            continue
        if not _is_cover_sidecar(normal):
            continue
        validate_path(source, binding.download_root, include_root=False)
        validate_path(target, binding.library_root, include_root=False)
        try:
            src_stat = os.lstat(source)
            dst_stat = os.lstat(target)
        except FileNotFoundError:
            # A deleted/absent sidecar is reported by the integrity audit; it
            # is not recreated merely because its library copy was refreshed.
            continue
        except OSError as exc:
            raise EngineError(
                f"检查封面硬链接失败（{type(exc).__name__}）：{normal}") from exc
        if (not stat.S_ISREG(src_stat.st_mode) or stat.S_ISLNK(src_stat.st_mode)
                or not stat.S_ISREG(dst_stat.st_mode) or stat.S_ISLNK(dst_stat.st_mode)):
            raise EngineError(f"记录的封面不是普通文件，无法修复硬链接：{normal}")
        if (src_stat.st_dev, src_stat.st_ino) == (dst_stat.st_dev, dst_stat.st_ino):
            continue
        try:
            with open(target, "rb") as handle:
                payload = handle.read()
        except OSError as exc:
            raise EngineError(
                f"读取刷新后的封面失败（{type(exc).__name__}）：{normal}") from exc
        if not payload:
            raise EngineError(f"刷新后的封面为空，未覆盖下载源：{normal}")
        try:
            adult.atomic_write_bytes(source, payload)
            verify_written_file(source, binding.download_root)
            artwork._link_verified(source, target, binding.library_root, replace=True)
            verify_written_file(target, binding.library_root)
        except (OSError, SafetyError) as exc:
            raise EngineError(
                f"同步封面并重建硬链接失败（{type(exc).__name__}）：{normal}") from exc
        repaired += 1
    return repaired


def _regular_file_identity(path: str) -> Tuple[str, Any]:
    try:
        mode = os.lstat(path).st_mode
    except FileNotFoundError:
        return "missing", None
    except OSError as exc:
        return "unreadable", type(exc).__name__
    if stat.S_ISLNK(mode) or not stat.S_ISREG(mode):
        return "invalid", None
    try:
        info = os.stat(path)
    except FileNotFoundError:
        return "missing", None
    except OSError as exc:
        return "unreadable", type(exc).__name__
    return "ok", (info.st_dev, info.st_ino)


def _row_file_issues(row: Dict[str, Any], binding: Optional[Binding]) -> List[Dict[str, str]]:
    """Read-only source/library presence and NFO readability report."""
    files = row.get("files")
    if not isinstance(files, dict) or not files:
        return [{"kind": "unknown", "path": "",
                 "message": "这条旧记录没有保存当时整理出的文件清单，无法确认下载的原视频和媒体库里的文件是否都在"}]
    issues: List[Dict[str, str]] = []
    source_paths: Dict[str, str] = {}
    if binding is None:
        issues.append({"kind": "binding_missing", "path": str(row.get("name") or ""),
                       "message": "原来使用的下载文件夹设置已被删除或停用，无法检查下载的原视频是否还在"})
    else:
        source_paths, problem = _row_source_paths(binding, row, files)
        if problem:
            issues.append({"kind": "source_unknown", "path": str(row.get("name") or ""),
                           "message": problem})
    lib_dir = row.get("lib_dir")
    if not isinstance(lib_dir, str) or not lib_dir:
        issues.append({"kind": "library_unknown", "path": "",
                       "message": "这条旧记录没有保存当时媒体库里的文件位置，无法确认文件是否还在"})
    for source_rel, dest_rel in sorted(files.items()):
        # 旧记录可能把已清理的封面别名也记在 files 里。按已确认规则，
        # 只有实际视频缺失才影响交付；旧图片、旧别名、NFO 的缺失不在这里
        # 判失败（NFO 是否存在和能否读取标题在下面单独检查）。
        source_ext = os.path.splitext(str(source_rel))[1].lower()
        dest_ext = os.path.splitext(str(dest_rel))[1].lower()
        if source_ext not in VIDEO_EXTS and dest_ext not in VIDEO_EXTS:
            continue
        source_state, source_id = "unknown", None
        source_path = source_paths.get(source_rel)
        if source_path:
            source_state, source_id = _regular_file_identity(source_path)
            if source_state == "missing":
                issues.append({
                    "kind": "source_missing", "path": source_path,
                    "message": f"下载的原视频不见了（可能已被删除或搬走）：{source_path}",
                })
            elif source_state == "invalid":
                issues.append({
                    "kind": "source_invalid", "path": source_path,
                    "message": f"原视频的位置上现在不是普通文件：{source_path}",
                })
            elif source_state == "unreadable":
                issues.append({
                    "kind": "source_unreadable", "path": source_path,
                    "message": f"无法查看原视频是否还在：{source_path}",
                })
        normal = _safe_relative_file(dest_rel)
        if not isinstance(lib_dir, str) or not lib_dir or normal is None:
            issues.append({
                "kind": "library_invalid", "path": str(dest_rel),
                "message": f"媒体库里的文件位置记录不正确，无法检查：{dest_rel}",
            })
            continue
        dest_path = os.path.join(lib_dir, normal)
        dest_state, dest_id = _regular_file_identity(dest_path)
        if dest_state == "missing":
            issues.append({
                "kind": "library_missing", "path": dest_path,
                "message": f"媒体库里的文件不见了（可能已被删除或搬走）：{dest_path}",
            })
        elif dest_state == "invalid":
            issues.append({
                "kind": "library_invalid", "path": dest_path,
                "message": f"媒体库里的这个位置现在不是普通文件：{dest_path}",
            })
        elif dest_state == "unreadable":
            issues.append({
                "kind": "library_unreadable", "path": dest_path,
                "message": f"无法查看媒体库里的文件是否还在：{dest_path}",
            })
    if isinstance(lib_dir, str) and os.path.isabs(lib_dir):
        stems = []
        for dest_rel in files.values():
            normal = _safe_relative_file(dest_rel)
            if normal and os.path.splitext(normal)[1].lower() in VIDEO_EXTS:
                stem = os.path.join(lib_dir, os.path.splitext(normal)[0])
                if stem not in stems:
                    stems.append(stem)
        nfo_paths = [stem + ".nfo" for stem in stems]
        if len(stems) > 1:
            nfo_paths.insert(0, os.path.join(lib_dir, "tvshow.nfo"))
        if not nfo_paths:
            issues.append({"kind": "metadata_missing", "path": "",
                           "message": "记录里没有找到媒体库视频，无法确认刮削信息"})
        for nfo_path in nfo_paths:
            label = os.path.basename(nfo_path)
            if not os.path.isfile(nfo_path):
                issues.append({"kind": "metadata_missing", "path": nfo_path,
                               "message": f"媒体库缺少刮削信息文件 {label}，无法正常显示"})
                continue
            try:
                nfo_root = ET.parse(nfo_path).getroot()
                title = (nfo_root.findtext("title") or "").strip()
                # 对齐 MoviePilot 内置媒体整理：来源没有简介或演员时，NFO
                # 仍正常保留标题，Emby/Kodi 可以显示该作品；空简介、空演员
                # 不是文件失败。只有连标题都没有时才说明刮削信息不可用。
                if not title:
                    issues.append({
                        "kind": "metadata_incomplete", "path": nfo_path,
                        "message": f"媒体库里的 {label} 缺少标题，无法正常显示",
                    })
            except (OSError, ET.ParseError) as exc:
                issues.append({
                    "kind": "metadata_unreadable", "path": nfo_path,
                    "message": f"媒体库里的 {label} 无法读取"
                               f"（{type(exc).__name__}），无法显示刮削信息",
                })
    return issues


UNVERIFIED_FILE_ISSUE_KINDS = frozenset({
    "binding_missing", "source_unknown", "library_unknown", "unknown",
})


def _display_status(status: str, issues: List[Dict[str, str]]) -> str:
    """Classify a completed row for display without changing its task state.

    A historical row whose binding or file manifest is unavailable cannot be
    called a verified success, but it is also not evidence that a file went
    missing.  Keep those two cases distinct so legacy records never flood the
    real file-integrity failures.
    """
    if status == "done":
        return "failed" if issues else "done"
    if status in ("success", "completed"):
        return "done"
    if status in ("pending", "running", "queued"):
        return status
    return "failed"


def _row_delivery_stats(row: Dict[str, Any]) -> Tuple[Optional[int], str]:
    """Return the delivered byte total and transfer mode for a history row.

    New deliveries persist both fields.  Older versions of the plugin only
    recorded the delivered file map, so sum the regular library files (hard
    links share their source file's size) as a read-only display fallback.
    The totals cover every delivered file, matching MoviePilot's transfer
    history; they are not the size of a single video file.
    """
    raw_size = row.get("total_size")
    total_size: Optional[int] = None
    if (isinstance(raw_size, (int, float)) and not isinstance(raw_size, bool)
            and raw_size >= 0):
        total_size = int(raw_size)
    elif row.get("status") == "done":
        files = row.get("files")
        lib_dir = row.get("lib_dir")
        if isinstance(files, dict) and isinstance(lib_dir, str) \
                and os.path.isabs(lib_dir):
            base = os.path.abspath(lib_dir)
            total = 0
            found = 0
            for relative in files.values():
                normal = _safe_relative_file(relative)
                if normal is None:
                    continue
                candidate = os.path.normpath(os.path.join(base, normal))
                if not is_within(candidate, base, include_root=False):
                    continue
                try:
                    info = os.lstat(candidate)
                except OSError:
                    continue
                if stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode):
                    total += int(info.st_size)
                    found += 1
            if found:
                total_size = total
    raw_mode = row.get("link_mode")
    link_mode = raw_mode if raw_mode in {
        "link", "hardlink", "copy", "move", "softlink", "reflink",
        "rclone_copy", "rclone_move",
    } else ("link" if row.get("status") == "done" else "")
    return total_size, link_mode


def _entry_video_signature(entry: DownloadEntry) -> Tuple[Tuple[str, int], ...]:
    rows = []
    base = entry.path if entry.is_dir else os.path.dirname(entry.path)
    for path in sorted(entry.files):
        if os.path.splitext(path)[1].lower() not in VIDEO_EXTS:
            continue
        try:
            info = os.lstat(path)
        except OSError:
            continue
        if stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode):
            rows.append((os.path.relpath(path, base).replace(os.sep, "/"),
                         int(info.st_size)))
    return tuple(rows)


def _library_videos(lib_dir: str) -> List[Tuple[str, int]]:
    found: List[Tuple[str, int]] = []
    try:
        names = sorted(os.listdir(lib_dir))
    except OSError:
        return found
    for name in names:
        if os.path.splitext(name)[1].lower() not in VIDEO_EXTS:
            continue
        path = os.path.join(lib_dir, name)
        try:
            info = os.lstat(path)
        except OSError:
            continue
        if stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode):
            found.append((path, int(info.st_size)))
    return found


def _version_stem_parts(stem: str, code: str) -> Optional[Tuple[str, int]]:
    """Return (kind, number) for a library stem owned by ``code``.

    ``kind`` is ``main`` or ``special``.  Legacy single-file and SxxExx
    layouts count as the first main version so a later delivery can append
    instead of colliding with them.
    """
    text = str(stem or "")
    if text == code:
        return "main", 1
    for prefix, kind in ((f"{code} - 版本", "main"), (f"{code} - 特典", "special")):
        if text.startswith(prefix):
            tail = text[len(prefix):]
            if tail.isdigit():
                return kind, int(tail)
    parsed = parse_episode_stem(text)
    if parsed and parsed[0] == code:
        return ("special" if parsed[1] == 0 else "main"), max(1, parsed[2])
    return None


def _library_version_offsets(lib_dir: str, code: str,
                             profile: str) -> Tuple[int, int]:
    """Largest occupied main/special version numbers in one work folder."""
    main = special = 0
    for path, _size in _library_videos(lib_dir):
        stem = os.path.splitext(os.path.basename(path))[0]
        if profile != "emby":
            if stem == code:
                main = max(main, 1)
                continue
            parsed = parse_episode_stem(stem)
            if parsed and parsed[0] == code:
                if parsed[1] == 0:
                    special = max(special, parsed[2])
                else:
                    main = max(main, parsed[2])
            continue
        part = _version_stem_parts(stem, code)
        if part is None:
            continue
        kind, number = part
        if kind == "special":
            special = max(special, number)
        else:
            main = max(main, number)
    return main, special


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


def plan_destination(binding: Binding, entry: DownloadEntry, code: str,
                     *, version_offsets: Tuple[int, int] = (0, 0),
                     force_episodes: bool = False) -> DestinationPlan:
    """Map source files to normalized library names for one code.

    ``version_offsets`` lets a later download append versions after files
    already present in the work folder.  ``force_episodes`` keeps a
    single-video Feiniu/other-profile delivery in episode form when an
    existing work is already a multi-episode folder.
    """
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
    if len(ordered_videos) == 1 and not force_episodes and not (
            binding.media_profile == "emby" and any(version_offsets)):
        new_stems[ordered_videos[0]] = code
        stems = (code,)
    elif binding.media_profile == "emby":
        # Emby groups multiple versions only inside a Movie folder whose
        # every video starts with the folder name followed by " - ".  Keep
        # Feiniu's established TV-form behaviour untouched.  Anything past
        # Emby's eight-version limit goes to Extras so no downloaded video
        # is dropped or promoted to an unrelated separate movie.
        names = [os.path.splitext(os.path.basename(p))[0] for p in ordered_videos]
        labels = version_labels(names)
        version_stems: List[str] = []
        main_offset, special_offset = version_offsets
        for path, label in zip(ordered_videos, labels):
            if label.startswith("版本"):
                number = int(label[2:]) + main_offset
                label = f"版本{number}"
                if number > MAX_EMBY_VERSIONS:
                    new_stems[path] = os.path.join(
                        "extras", version_stem_name(code, label))
                    continue
            elif label.startswith("特典"):
                label = f"特典{int(label[2:]) + special_offset}"
            stem = version_stem_name(code, label)
            version_stems.append(stem)
            new_stems[path] = stem
        stems = tuple(version_stems)
        episode_map = None
    else:
        names = [os.path.splitext(os.path.basename(p))[0] for p in ordered_videos]
        assignments = episode_assignments(names)
        main_offset, special_offset = version_offsets
        episode_map = {}
        for path, (season, episode) in zip(ordered_videos, assignments):
            episode += main_offset if season == 1 else special_offset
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
            candidate = os.path.normpath(src_rel(source))
        if candidate in taken:
            # A derived name (for example a renamed subtitle) may already
            # occupy the original sidecar's name as well.  Never map two
            # different source files to one path: delivery would either fail
            # halfway or silently replace the first file with the second.
            base, ext = os.path.splitext(candidate)
            index = 2
            while candidate in taken:
                if ext.lower() in naming.SUBTITLE_EXTS:
                    candidate = naming.numbered_sidecar_name(
                        f"{base}{ext}", index)
                else:
                    candidate = f"{base} ({index}){ext}"
                index += 1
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
                 version: str = "0.3.17",
                 javdb_factory: Optional[Callable[..., Any]] = None,
                 tpdb_factory: Optional[Callable[..., Any]] = None,
                 javdb_token_callback: Optional[Callable[[Optional[str]], None]] = None) -> None:
        self.config = normalize_config(config, directories)
        self.version = version
        self.store = StateStore(state_path)
        self._actor_profiles = ActorProfileCache(
            os.path.join(os.path.dirname(os.path.abspath(state_path)),
                         "raccoon-actor-profiles.json"),
            clock=clock)
        self.requester = requester
        self.logger = logger or logging.getLogger(__name__)
        self.clock = clock
        self.sleeper = sleeper
        self.tool_runner = tool_runner
        self._client_factory = client_factory or (lambda url, token: MetatubeClient(
            url, self.requester, token, clock=self.clock, sleeper=self.sleeper))
        self._javdb_factory = javdb_factory
        self._tpdb_factory = tpdb_factory
        self._javdb_token_callback = javdb_token_callback
        self._clients: Dict[str, Any] = {}
        self._active = threading.Lock()
        self._start_lock = threading.Lock()
        self._run_state_lock = threading.Lock()
        self._stop = threading.Event()
        self._current_cancel: Optional[threading.Event] = None
        self._task_kind = ""
        self._commit_depth = 0
        self._retired = False
        self._worker: Optional[threading.Thread] = None
        # Mutating actions are accepted even while a scan is running.  A
        # single dispatcher drains them in arrival order; it never takes the
        # active lock away from a committing scan and never runs file I/O
        # concurrently with the scan worker.
        self._queued_actions: List[Tuple[int, str, Dict[str, Any]]] = []
        self._action_cond = threading.Condition()
        self._action_thread: Optional[threading.Thread] = None
        self._action_generation = 0
        self._pending_action_count = 0
        self._client = None
        self._retire_unverified_recoveries()
        self._reconcile_legacy_records()

    def _retire_unverified_recoveries(self) -> None:
        """Move disk-only recovery placeholders out of normal scrape history.

        Older releases allowed an explicit orphan repair to insert a ``done``
        row reconstructed solely from files in the media library.  Such a row
        has no download entry, carries a self-mapping ``files`` table and was
        never scraped into that destination.  Counting it as a successful
        scrape makes a missing record look healthy and hides the folder from
        the orphan inventory.  Keep the evidence in an internal retirement
        ledger, but never touch the files; the folder must be reported as an
        untracked library leftover and may only be quarantined explicitly.
        """
        now = int(self.clock())
        message = "已将历史产物占位记录移出正常刮削历史；文件未改动，目录按未登记残留重新检查"

        def mutate(state):
            items = state.get("items") or {}
            retired = []
            for key, row in list(items.items()):
                if not isinstance(row, dict):
                    continue
                if row.get("stage") != "历史产物恢复" and not row.get("recovered_at"):
                    continue
                items.pop(key, None)
                retired.append({
                    "key": key, "binding_id": str(row.get("binding_id") or ""),
                    "name": str(row.get("name") or ""),
                    "code": str(row.get("code") or ""),
                    "lib_dir": str(row.get("lib_dir") or ""),
                    "reason": "unverified_recovery_not_a_scrape_record",
                    "retired_at": now, "record": copy.deepcopy(row),
                })
            if not retired:
                return 0
            archive = state.setdefault("retired_recoveries", [])
            if not isinstance(archive, list):
                archive = []
                state["retired_recoveries"] = archive
            archive.extend(retired)
            del archive[:-200]
            logs = state.setdefault("logs", [])
            if isinstance(logs, list):
                logs.append({"ts": now, "level": "warning",
                             "message": f"{message}（{len(retired)} 条）"})
                del logs[:-StateStore.MAX_LOGS]
            return len(retired)

        self.store.mutate(mutate)

    def _reconcile_legacy_records(self) -> None:
        """Fold old ``legacy-*`` history into the live binding's records.

        Older releases could keep both a legacy completed row and a rebuilt
        binding's row for the same work folder.  A legacy completion was
        also sometimes left beside a newer failed row (for example after a
        renewed token), making a healthy library file look like a failure.
        A lone completed row is rebound to the one active binding that owns
        its direct-child library folder.  Leaving it under the retired id
        would make a real, finished work look like unattached history and
        would also prevent later deletion from retiring its folder safely.
        Rows whose folder is outside every current root are left alone.
        This is a metadata-only reconciliation: source and library files
        are never renamed or removed here.
        """
        compiled, _errors = self._binding_view()
        active = {binding.id: binding for binding in compiled.bindings}
        if not active:
            return
        now = int(self.clock())

        def norm(path):
            return os.path.normcase(os.path.normpath(path))

        def mutate(state):
            items = state.get("items") or {}
            changes = {"deduplicated": 0, "adopted": 0}
            done_dirs: Dict[str, set] = {}
            pending: Dict[Tuple[str, str], List[str]] = {}
            roots = {
                binding.id: norm(binding.library_root) for binding in active.values()
            }
            for key, row in list(items.items()):
                if not isinstance(row, dict):
                    continue
                binding = active.get(row.get("binding_id"))
                if binding is None:
                    continue
                if row.get("status") == "done":
                    lib_dir = row.get("lib_dir")
                    if isinstance(lib_dir, str) and lib_dir:
                        done_dirs.setdefault(norm(lib_dir), set()).add(key)
                elif row.get("status") not in ("archived",):
                    code = str(row.get("code") or "").strip().upper()
                    if code:
                        pending.setdefault((binding.id, code), []).append(key)
            # Do not let a new row adopt a legacy directory unless it is the
            # direct, catalogued child of that binding's own library root.
            for key in list(items):
                row = items.get(key)
                if not isinstance(row, dict) or row.get("status") != "done":
                    continue
                if row.get("binding_id") in active:
                    continue
                lib_dir = row.get("lib_dir")
                if not isinstance(lib_dir, str) or not os.path.isabs(lib_dir):
                    continue
                location = norm(lib_dir)
                binding = next(
                    (binding for binding in active.values()
                     if roots[binding.id] == norm(os.path.dirname(location))),
                    None)
                if binding is None:
                    continue
                code = str(row.get("code") or "").strip().upper()
                same_dir = {
                    other for other in done_dirs.get(location, set())
                    if other != key and isinstance(items.get(other), dict)
                    and items[other].get("status") == "done"
                }
                if same_dir:
                    items.pop(key, None)
                    changes["deduplicated"] += 1
                    continue
                candidates = [
                    other for other in pending.get((binding.id, code), [])
                    if isinstance(items.get(other), dict)
                    and items[other].get("status") not in ("done", "archived")
                    and (not items[other].get("lib_dir")
                         or norm(items[other]["lib_dir"]) == location)
                ]
                if code and os.path.basename(location) == code and len(candidates) == 1:
                    pending_key = candidates[0]
                    target = items[pending_key]
                    adopted = copy.deepcopy(row)
                    adopted.update({
                        "binding_id": target.get("binding_id", binding.id),
                        "binding_name": target.get("binding_name", binding.name),
                        "name": target.get("name", adopted.get("name", "")),
                        "status": "done", "stage": "完成", "reason": "",
                        "attempts": 0, "next_retry": 0, "updated_at": now,
                        "manifest": target.get("manifest", ""),
                        "retry_manifest": "",
                    })
                    items[pending_key] = adopted
                    items.pop(key, None)
                    done_dirs.setdefault(location, set()).add(pending_key)
                    changes["adopted"] += 1
                    continue
                # A lone finished legacy row is not history: the work still
                # lives directly under this active binding.  Rebind it (and
                # canonicalise its key when free) so it is listed normally
                # and future scans/deletes reach the same row.
                if not code or os.path.basename(location) != code:
                    continue
                name = row.get("name")
                if not isinstance(name, str) or not name:
                    name = code
                canonical = binding.id + ":" + name
                if canonical != key and canonical in items:
                    continue
                rebound = copy.deepcopy(row)
                rebound.update({
                    "binding_id": binding.id,
                    "binding_name": binding.name,
                    "name": name,
                })
                if canonical != key:
                    items.pop(key, None)
                    items[canonical] = rebound
                    done_dirs.setdefault(location, set()).discard(key)
                else:
                    items[key] = rebound
                done_dirs.setdefault(location, set()).add(canonical)
                changes["rebound"] = changes.get("rebound", 0) + 1
            return changes

        changes = self.store.mutate(mutate, save=False)
        if any(changes.values()):
            self.store.save()

    # ---------------------------- lifecycle ----------------------------
    @property
    def running(self) -> bool:
        return self._active.locked()

    @property
    def task_kind(self) -> str:
        """Kind of the currently owned task (``scan`` or ``manual``)."""
        with self._run_state_lock:
            return self._task_kind

    @property
    def retired(self) -> bool:
        with self._run_state_lock:
            return self._retired

    def retire(self) -> None:
        """Permanently fence this owner off from accepting new work.

        The plugin keeps its task cancellation token separate from ownership.
        Retirement is installed before the asynchronous reload starts, so
        even the gap in which the old worker has exited but the replacement
        is not installed yet cannot be used to launch work on this owner.
        Already-publishing work is allowed to finish; its commit cannot be
        rolled back by a stop or a reload.
        """
        with self._run_state_lock:
            self._retired = True
            with self._action_cond:
                self._action_generation += 1
                self._queued_actions.clear()
                self._pending_action_count = 0
                self._action_cond.notify_all()
            token = self._current_cancel
            if token is not None and not self._commit_depth:
                token.set()
                self._stop = token

    def _queue_action(self, kind: str, **payload: Any) -> Dict[str, Any]:
        """Accept a mutating command to run as soon as the active scan ends."""
        with self._run_state_lock:
            if self._retired:
                return {"queued": False, "reason": "retired"}
            with self._action_cond:
                self._queued_actions.append((self._action_generation, kind, payload))
                self._pending_action_count = len(self._queued_actions)
                thread = self._action_thread
                if thread is None or not thread.is_alive():
                    thread = threading.Thread(target=self._action_loop,
                                              name="RaccoonAdultActions", daemon=True)
                    self._action_thread = thread
                    thread.start()
                self._action_cond.notify_all()
        return {"queued": True, "position": len(self._queued_actions)}

    def _action_loop(self) -> None:
        """Run queued mutations and follow-up scans one at a time.

        The condition lock is never held while touching the task-state lock:
        retirement takes those two locks in the opposite order, and users
        must be able to stop/reload while a command is queued.
        """
        want_scan = False
        while True:
            scan_now = False
            with self._action_cond:
                while not self._queued_actions and not want_scan:
                    self._action_cond.wait(timeout=1.0)
                if not self._queued_actions and want_scan:
                    want_scan = False
                    scan_now = True
                elif not self._queued_actions:
                    continue
                else:
                    item = self._queued_actions[0]
            if self.retired:
                return
            if scan_now:
                if self.running:
                    want_scan = True
                    time.sleep(0.05)
                    continue
                with self._start_lock:
                    if self.retired:
                        return
                    if self.running:
                        want_scan = True
                        continue
                    token = self._begin_task("scan")
                    if token is None:
                        continue
                    self._worker = threading.current_thread()
                try:
                    self.run_once(force=False, limit=None, _acquired=True)
                except Exception as exc:
                    self._log(f"排队后的整理任务异常：{type(exc).__name__}: {_one_line(exc)}",
                              "error")
                    try:
                        self.store.save()
                    except Exception:
                        pass
                finally:
                    self._worker = None
                    self._end_task()
                continue
            generation, kind, payload = item
            if generation != self._action_generation:
                with self._action_cond:
                    if self._queued_actions and self._queued_actions[0] is item:
                        self._queued_actions.pop(0)
                        self._pending_action_count = len(self._queued_actions)
                continue
            if self.running:
                time.sleep(0.05)
                continue
            with self._start_lock:
                if self.running or self.retired:
                    continue
                token = self._begin_task("manual" if kind == "manual" else "action")
                if token is None:
                    continue
                accepted = False
                with self._action_cond:
                    if self._queued_actions and self._queued_actions[0] is item:
                        self._queued_actions.pop(0)
                        self._pending_action_count = len(self._queued_actions)
                        accepted = True
                if not accepted:
                    self._end_task()
                    continue
            try:
                if kind == "delete":
                    result = self.delete(payload["key"],
                                         delete_source=bool(payload.get("delete_source")),
                                         delete_destination=bool(payload.get("delete_destination")),
                                         delete_shared_destination=bool(payload.get("delete_shared_destination")),
                                         record_only=bool(payload.get("record_only")),
                                         _preacquired=True)
                    if result.get("success"):
                        self._log("已执行排队中的删除：" + str(result.get("message") or ""))
                elif kind == "batch_delete":
                    result = self.delete_many(
                        payload.get("keys") or [],
                        delete_source=bool(payload.get("delete_source")),
                        delete_destination=bool(payload.get("delete_destination")),
                        delete_shared_destination=bool(payload.get("delete_shared_destination")),
                        record_only=bool(payload.get("record_only")),
                        _preacquired=True)
                    if result.get("deleted") or result.get("failed"):
                        self._log("已执行排队中的批量删除：" +
                                  str(result.get("message") or ""),
                                  "warning" if result.get("failed") else "info")
                elif kind == "choose":
                    result = self.choose(payload["key"], payload["action"], _preacquired=True)
                    if result.get("success") and result.get("saved"):
                        want_scan = True
                        self._log("已执行排队中的处理选择，准备继续整理")
                elif kind == "retry":
                    result = self.retry(payload.get("keys"))
                    changed = int(result.get("changed") or 0)
                    if changed:
                        want_scan = True
                        self._log(f"已执行排队中的重试：重置 {changed} 条记录")
                elif kind == "reprocess":
                    keys = list(payload.get("keys") or [])
                    result = self.reprocess(keys)
                    changed = int(result.get("changed") or 0)
                    if changed:
                        self._run_reprocess_keys(keys)
                        self._log(f"已执行排队中的重新整理：处理 {changed} 条记录")
                elif kind == "manual":
                    self._run_manual_locked(payload["key"], payload["code"],
                                            str(payload.get("provider") or ""),
                                            str(payload.get("movie_id") or ""))
                elif kind == "orphan_repair":
                    result = self.repair_orphans(
                        payload.get("codes") or [], str(payload.get("action") or ""),
                        _preacquired=True)
                    if result.get("success"):
                        self._log("已执行排队中的孤立目录隔离：" +
                                  str(result.get("message") or ""))
                elif kind == "orphan_delete":
                    result = self.delete_orphans(
                        payload.get("codes") or [], _preacquired=True)
                    if result.get("success"):
                        self._log("已执行排队中的孤立目录删除：" +
                                  str(result.get("message") or ""))
                else:
                    self._log(f"忽略未知的排队操作：{kind}", "warning")
            except Exception as exc:
                self._log(f"排队操作 {kind} 执行异常：{type(exc).__name__}: {_one_line(exc)}",
                          "error")
                if kind == "reprocess":
                    try:
                        changed = self._fail_unresolved_reprocess(
                            payload.get("keys") or [],
                            f"重新整理异常（{type(exc).__name__}），请检查下载源后重试",
                        )
                        if changed:
                            self._log(f"排队重新整理异常，已将 {changed} 条未完成记录标为失败",
                                      "warning")
                        self.store.save()
                    except Exception:
                        pass
            finally:
                self._end_task()

    def _acquire_sync(self) -> bool:
        """Acquire the single-flight lock for a synchronous writer."""
        with self._run_state_lock:
            if self._retired or not self._active.acquire(blocking=False):
                return False
            return True

    def _begin_task(self, kind: str) -> Optional[threading.Event]:
        """Acquire the single-flight lock and install a fresh cancel token."""
        with self._run_state_lock:
            if self._retired or not self._active.acquire(blocking=False):
                return None
            token = threading.Event()
            self._current_cancel = token
            # ``_stop`` is kept as the loop-visible name for existing callers.
            self._stop = token
            self._task_kind = kind
            self._commit_depth = 0
            return token

    def _end_task(self) -> None:
        with self._run_state_lock:
            if self._active.locked():
                self._active.release()
            self._current_cancel = None
            self._task_kind = ""
            self._commit_depth = 0
            self._stop = threading.Event()

    @contextmanager
    def _delivery_commit(self, *, ignore_stop=False):
        """Atomically close the cancel window before publishing library files.

        Linking videos, writing NFO/art and recording ``done`` are one
        non-cancellable commit.  ``stop`` and this transition share the state
        lock: either stop wins and no delivery starts, or the commit wins and
        stop reports that it cannot interrupt the write.  Merely testing the
        Event and then writing would leave a race in which ``/stop`` says it
        was accepted while the work still completes.
        """
        with self._run_state_lock:
            entered = bool((ignore_stop or not self._stop.is_set())
                           and not self._commit_depth)
            if entered:
                self._commit_depth += 1
        try:
            yield entered
        finally:
            if entered:
                with self._run_state_lock:
                    self._commit_depth -= 1
                    if self._retired and not self._commit_depth:
                        token = self._current_cancel
                        if token is not None:
                            token.set()
                            self._stop = token

    def stop(self) -> bool:
        """Request cancellation of the currently owned task.

        Returns False when the active work has no cooperative token (for
        example an explicitly-invoked synchronous maintenance call or a test
        holding the active lock directly).  A new task always gets a new
        Event; an earlier stop request can therefore never poison it.
        """
        with self._run_state_lock:
            token = self._current_cancel
            if token is None or self._commit_depth:
                return False
            token.set()
            self._stop = token
        # A stop also cancels commands that have not started yet.  The
        # currently running command already received the cancellation token.
        with self._action_cond:
            self._action_generation += 1
            self._queued_actions.clear()
            self._pending_action_count = 0
            self._action_cond.notify_all()
        worker = self._worker
        if worker is not None and worker.is_alive() and worker is not threading.current_thread():
            worker.join(timeout=2.0)
        return True

    def start_run(self, force: bool = False, limit: Optional[int] = None) -> Dict[str, Any]:
        if not self.config.get("enabled"):
            return {"started": False, "message": "插件未启用"}
        problem = self._config_problem()
        if problem:
            return {"started": False, "message": problem}
        with self._start_lock:
            if self.running:
                return {"started": False, "message": "已有整理任务正在进行"}
            if self._pending_action_count:
                return {"started": False,
                        "message": "有排队中的用户操作，完成后会自动继续整理"}
            if self.retired:
                return {"started": False, "message": "插件配置正在重新加载，请稍后重试"}
            token = self._begin_task("scan")
            if token is None:
                return {"started": False, "message": "已有整理任务正在进行"}
            worker = threading.Thread(target=self._worker_main, args=(bool(force), limit),
                                      name="RaccoonAdultWorker", daemon=True)
            self._worker = worker
            try:
                worker.start()
            except Exception as exc:
                self._worker = None
                self._end_task()
                self._log(f"整理任务启动失败：{type(exc).__name__}: {_one_line(exc)}", "error")
                return {"started": False, "message": "后台任务启动失败，请稍后重试"}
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
        finally:
            # ``running`` stays true until the last fallback save finishes.
            # A reload waits on this ownership boundary, never merely on the
            # scan result having been computed.
            self._end_task()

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
        except MetatubeAuthError as exc:
            message = exc.user_message()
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

    def candidate_detail(self, provider: str, movie_id: str) -> Dict[str, Any]:
        """Read one selected candidate's full metadata without writing files.

        Search intentionally keeps its small, fast card payload.  The picker
        fills each card from this read-only endpoint so users can compare the
        complete title, synopsis, performers and tags before choosing it.
        Displayed metadata follows the same localisation switches as normal
        matching so the picker reflects what a future scrape will write.  The
        lookup stays read-only: nothing is committed to the store or disk.
        """
        provider_text = provider.strip() if isinstance(provider, str) else ""
        id_text = movie_id.strip() if isinstance(movie_id, str) else ""
        if not provider_text or not id_text or len(provider_text) > 128 \
                or len(id_text) > 255:
            return {"success": False, "item": None,
                    "message": "候选缺少有效的来源或影片 ID"}
        if not self.config.get("metatube_enabled"):
            return {"success": False, "item": None,
                    "message": "未启用 MetaTube 刮削源"}
        if self.config.get("url_error") or not self.config.get("metatube_url"):
            return {"success": False, "item": None,
                    "message": self.config.get("url_error")
                    or "尚未配置 MetaTube 服务地址"}
        try:
            outcome = self._client_for_config().lookup_identity(
                provider_text, id_text)
        except MetatubeAuthError as exc:
            message = exc.user_message()
        except MetatubeRateLimitError:
            message = "MetaTube 限流，请稍后再试"
        except MetatubeNetworkError:
            message = "MetaTube 网络或服务异常"
        except MetatubeProtocolError:
            message = "MetaTube 返回了无法识别的数据"
        except Exception as exc:
            self._log(
                f"候选详情异常：{type(exc).__name__}: {_one_line(exc)}",
                "warning")
            message = "MetaTube 查询异常"
        else:
            if outcome.kind is MetatubeOutcomeKind.NOT_FOUND:
                return {"success": False, "item": None,
                        "message": "该来源没有找到此候选的详情"}
            meta = outcome.metadata if isinstance(outcome.metadata, dict) else {}

            def text(key: str, limit: int) -> str:
                value = meta.get(key)
                return str(value).strip()[:limit] if value is not None else ""

            def names(key: str) -> List[str]:
                value = meta.get(key)
                if not isinstance(value, (list, tuple)):
                    return []
                return [str(name).strip()[:120] for name in value
                        if str(name or "").strip()][:40]

            clean_summary = clean_plot(text("plot", 16000))[:12000]
            try:
                duration = max(0, int(meta.get("duration") or 0))
            except (TypeError, ValueError):
                duration = 0
            item = {
                "provider": text("metatube_provider", 128) or provider_text,
                "movie_id": text("metatube_movie_id", 255) or id_text,
                "title": text("title", 800),
                "plot": clean_summary,
                "cover": text("cover", 2048),
                "date": text("date", 20),
                "duration": duration,
                "maker": text("maker", 200),
                "label": text("label", 200),
                "series": text("series", 200),
                "director": text("director", 200),
                "actors": names("actors"),
                "tags": names("tags"),
                "source": "metatube",
            }
            self._localize_candidate(item)
            return {"success": True, "item": item, "message": ""}
        return {"success": False, "item": None, "message": message}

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
            if self.retired:
                return {"started": False, "message": "插件配置正在重新加载，请稍后重试"}
            if self.running or self._pending_action_count:
                queued = self._queue_action(
                    "manual", key=key, code=normalized,
                    provider=provider_text, movie_id=movie_text)
                if queued.get("queued"):
                    return {"started": True, "queued": True,
                            "message": f"已加入队列，{normalized} 将在当前任务结束后自动匹配"}
                return {"started": False, "message": "插件配置正在重新加载，请稍后重试"}
            token = self._begin_task("manual")
            if token is None:
                return {"started": False, "message": "已有任务正在进行，请稍后再试"}
            worker = threading.Thread(
                target=self._manual_worker_main,
                args=(key, normalized, provider_text, movie_text),
                name="RaccoonAdultManual", daemon=True)
            self._worker = worker
            try:
                worker.start()
            except Exception as exc:
                self._worker = None
                self._end_task()
                self._log(f"手动匹配启动失败：{type(exc).__name__}: {_one_line(exc)}", "error")
                return {"started": False, "message": "后台任务启动失败，原记录未修改"}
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
            self._end_task()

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
        if self._stop.is_set():
            self._log("手动匹配已停止，原记录保持不变")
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
                reason = (exc.user_message() if isinstance(exc, MetatubeAuthError)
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
                reason = (exc.user_message() if isinstance(exc, MetatubeAuthError)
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
        if self._stop.is_set():
            self._log("手动匹配已停止，原记录保持不变")
            return
        if not isinstance(meta, dict) or not meta.get("title"):
            self._fail(entry, "手动匹配", "MetaTube 返回结果缺少标题", attempts,
                       code=code, manifest=manifest)
            return
        plan = None
        summary_diagnostics: Dict[str, str] = {}
        try:
            meta = self._prepare_meta(meta, entry, code,
                                      diagnostics=summary_diagnostics)
            if self._stop.is_set():
                self._log("手动匹配已停止，原记录保持不变")
                return
            plan = plan_destination(binding, entry, code)
            if manifest_of(entry) != manifest:
                raise EngineError("匹配期间下载内容发生变化，已放弃本次整理")
        except Exception as exc:
            self._fail(entry, "整理入库",
                       str(exc) if isinstance(exc, EngineError)
                       else f"{type(exc).__name__}: {_one_line(exc)}",
                       attempts, code=code, manifest=manifest, meta=meta,
                       lib_dir=plan.lib_dir if plan is not None else "")
            return
        with self._delivery_commit() as commit:
            if not commit:
                self._log("手动匹配已停止，原记录保持不变")
                return
            try:
                poster = self._deliver(
                    entry, plan, code, meta, attempts, manifest,
                    owned_rels=row.get("files") or {},
                    refresh_artwork=bool(row.get("refresh_artwork")))
            except Exception as exc:
                self._fail(entry, "整理入库",
                           str(exc) if isinstance(exc, EngineError)
                           else f"{type(exc).__name__}: {_one_line(exc)}",
                           attempts, code=code, manifest=manifest, meta=meta,
                           lib_dir=plan.lib_dir)
                return
            rel_files = {os.path.relpath(src, entry.path if entry.is_dir
                                         else os.path.dirname(entry.path)): rel
                         for src, rel in plan.dest_rels.items()}
            self._record(entry, status="done", stage="手动匹配完成", code=code,
                         meta=meta, manifest=manifest, lib_dir=plan.lib_dir,
                         poster=poster or "", attempts=0, files=rel_files,
                         summary_cache_error=summary_diagnostics.get(
                             "summary_cache_error", ""),
                         extra={**_cover_record_fields(poster, plan.lib_dir,
                                                       plan.stems),
                                **self._delivered_stats(plan),
                                "refresh_artwork": False})
            self._log(f"{entry.label} → {code}：手动匹配入库，标题《"
                      f"{_one_line(meta.get('title'), 80)}》"
                      + (f"，海报 {poster}" if poster else ""))

    def _translate_text(self, text: str, source: str = "auto") -> str:
        features = normalize_features(self.config)
        translated_parts = []
        for part in split_for_translation(text):
            last_error: Optional[Exception] = None
            for attempt in range(2):
                try:
                    translated = self._client_for_config().translate(
                        part, engine=features["translation_engine"],
                        options=translation_engine_options(self.config),
                        source=source, target="zh-CN")
                    translated = translated.strip() if isinstance(translated, str) else ""
                    if not translated:
                        raise MetatubeProtocolError("MetaTube 翻译返回空文本")
                    translated_parts.append(translated)
                    last_error = None
                    break
                except MetatubeAuthError as exc:
                    # A rejected key cannot recover on a retry.
                    raise EngineError("MetaTube 翻译认证失败，请检查翻译引擎凭据") from exc
                except (MetatubeRateLimitError, MetatubeNetworkError,
                        MetatubeProtocolError) as exc:
                    # The client retries transport failures too; one additional
                    # delayed attempt makes long synopses resilient to a single
                    # transient public translation gateway failure.
                    last_error = exc
                    if attempt == 0:
                        self.sleeper(1.0)
                        continue
                except Exception as exc:
                    raise EngineError(f"MetaTube 翻译失败（{type(exc).__name__}）") from exc
            if last_error is not None:
                if isinstance(last_error, MetatubeRateLimitError):
                    raise EngineError("MetaTube 翻译被限流，请稍后重试") from last_error
                if isinstance(last_error, MetatubeNetworkError):
                    raise EngineError("MetaTube 翻译网络或服务异常") from last_error
                raise EngineError("MetaTube 翻译返回了无法识别的数据") from last_error
        return "\n".join(translated_parts)

    def _localize_title(self, text: str) -> str:
        """Translate title prose without asking a translator to re-language names.

        Mixed Chinese/foreign titles are common in the catalogue.  Sending the
        whole title to a free translator can silently turn a Japanese name
        written in kanji into a different Chinese name.  Keep the CJK name
        intact and translate only isolated Latin prose spans.  For two-word
        Latin names, prefer the given-name part of the full translated name
        for a later standalone mention (Arina Hashimoto -> 桥本有菜, Arina ->
        有菜).  Pure foreign titles still use the normal whole-text path.
        """
        original = str(text or "").strip()
        if not original:
            return original
        cjk = re.compile(r"[\u3400-\u9fff]")
        kana = re.compile(r"[\u3041-\u3096\u30a1-\u30fa\u30fd-\u30ff]")
        latin = re.compile(
            r"(?<![A-Za-z0-9-])[A-Za-z][A-Za-z'’]*"
            r"(?:[ \t]+[A-Za-z][A-Za-z'’]*)*(?![A-Za-z0-9-])")
        spans = list(dict.fromkeys(
            match.group(0).strip() for match in latin.finditer(original)))
        spans = [span for span in spans
                 if len(span) >= 2 and re.search(r"[AEIOUYaeiouy]", span)]

        def normalize(value: str) -> str:
            # The Japanese iteration mark belongs to the same family name in
            # this catalogue (吉高宁々); render its repeated Chinese character.
            value = re.sub(r"(.)々", r"\1\1", value)
            return re.sub(r"[ \t]{2,}", " ", value).strip()

        if kana.search(original) or not cjk.search(original) or not spans:
            if cjk.search(original) and not kana.search(original):
                return normalize(original)
            # A title that still contains kana should be sent as Japanese.
            # Auto-detection often treats the Chinese part as the source and
            # returns a partial translation with Japanese still embedded.
            # Never accept such a result just because it also contains CJK.
            sources = ("ja", "auto", "en") if kana.search(original) else ("auto", "en")
            for source in sources:
                translated = self._translate_text(original, source=source).strip()
                if (translated and translated != original and cjk.search(translated)
                        and not kana.search(translated)):
                    localized = normalize(translated)
                    # A clean Japanese translation can still leave a romanized
                    # performer name or stray Latin prose.  Run the Latin-span
                    # pass on that result so those pieces are localized too.
                    return self._localize_title(localized)
            return normalize(original)

        candidates = list(spans)
        standalone = set(spans)
        for span in spans:
            words = span.split()
            # A two-word Latin name is often introduced in full and then
            # mentioned again by its given name.  Only resolve its parts when
            # that shorter mention actually occurs; all-caps prose such as
            # "WELCOME BACK" must not trigger two redundant translations.
            if len(words) == 2 and any(word in standalone for word in words):
                candidates.extend(word for word in words if len(word) >= 2)
        candidates = list(dict.fromkeys(candidates))
        candidates.sort(key=lambda value: (-len(value.split()), -len(value), value))
        translated_spans: Dict[str, str] = {}
        for span in candidates:
            translated = self._translate_text(span, source="en").strip()
            if translated and translated != span and cjk.search(translated):
                translated_spans[span] = translated
        for span in spans:
            words = span.split()
            if len(words) != 2:
                continue
            full = translated_spans.get(span)
            surname = translated_spans.get(words[-1])
            if full and surname and full.startswith(surname) and len(full) > len(surname):
                given = full[len(surname):]
                if cjk.search(given):
                    translated_spans[words[0]] = given
        localized = latin.sub(
            lambda match: translated_spans.get(match.group(0).strip(), match.group(0)),
            original)
        return normalize(localized)

    def _title_needs_localization(self, title: str) -> bool:
        """Whether a stored MetaTube title still needs the title workflow.

        The leading catalogue code is deliberately ignored: ordinary titles
        such as ``ROE-587 我...`` or an already-localized title must not call
        the translation gateway again on every scheduled scan.
        """
        text = re.sub(r"^\s*[A-Za-z0-9]+-\d+\b\s*", "", str(title or "")).strip()
        if not text:
            return False
        if "々" in text:
            return True
        cjk = re.compile(r"[\u3400-\u9fff]")
        kana = re.compile(r"[\u3041-\u3096\u30a1-\u30fa\u30fd-\u30ff]")
        if kana.search(text):
            return True
        spans = re.findall(
            r"(?<![A-Za-z0-9-])[A-Za-z][A-Za-z'’]*"
            r"(?:[ \t]+[A-Za-z][A-Za-z'’]*)*(?![A-Za-z0-9-])", text)
        return any(len(span) >= 2 and re.search(r"[AEIOUYaeiouy]", span)
                   for span in spans)

    def _fill_plot_from_cache(self, out: Dict[str, Any], code: str,
                              diagnostics: Optional[Dict[str, str]] = None) -> bool:
        """Recover a missing synopsis from MetaTube's already-cached providers.

        Some providers only return metadata after a detail request populates
        their cache.  The normal lookup keeps its forced-refresh behaviour;
        this read-only fallback runs only when the delivered plot is empty.
        """
        if not self._source_ready("metatube"):
            return False
        client = self._client_for_config()
        fetch = getattr(client, "lookup_cached", None)
        if not callable(fetch):
            return False
        try:
            providers = provider_filter(self.config)
            kwargs = {"providers": providers} if providers else {}
            outcome = fetch(code, **kwargs)
            if outcome.kind is not MetatubeOutcomeKind.FOUND \
                    or not isinstance(outcome.metadata, dict):
                return False
            plot = clean_plot(outcome.metadata.get("plot") or "")
            if not plot:
                return False
            out["plot"] = plot
            return True
        except Exception as exc:
            label = (self._source_error("metatube", exc)
                     if isinstance(exc, MetatubeError) else type(exc).__name__)
            if diagnostics is not None:
                diagnostics["summary_cache_error"] = label
            self._log(f"{code}：MetaTube 缓存来源未补齐简介，保留现有元数据（{label}）",
                      "warning")
            return False

    def _prepare_plot(self, out: Dict[str, Any], code: str) -> bool:
        """Clean and optionally translate ``out['plot']`` in place.

        Returns False when a non-Chinese plot was sent to translation but the
        request failed (the original cleaned text is retained).  Otherwise
        returns True, including when no plot was available.
        """
        features = normalize_features(self.config)
        plot = clean_plot(out.get("plot") or "")
        if plot:
            out["plot"] = plot
        else:
            out.pop("plot", None)
            return True
        mode = features["translation_mode"]
        if mode not in ("summary", "both") or not needs_translation(plot):
            return True
        try:
            translated = self._translate_text(plot).strip()
        except EngineError as exc:
            self._log(f"{code}：简介翻译失败，保留原文（{exc}）", "warning")
            return False
        # A translator can report HTTP success while returning markup that
        # cleans to nothing, the foreign draft unchanged, or another
        # non-Chinese string.  Validate in a temporary value and only then
        # replace the cleaned source.  On failure the caller keeps the original
        # plot (including its already-sanitised metadata) and retries later.
        cleaned_translation = clean_plot(translated)
        if cleaned_translation and is_chinese_plot(cleaned_translation):
            out["plot"] = cleaned_translation
            return True
        return False

    @staticmethod
    def _has_unlocalized_title_name(text: str) -> bool:
        """Whether Han runs still contain characters outside simplified GB2312."""
        for run in re.findall(r"[\u3400-\u9fff々]+", str(text or "")):
            for char in run:
                try:
                    char.encode("gb2312")
                except UnicodeEncodeError:
                    return True
        return False

    def _localize_candidate_title(self, text: str,
                                  code: str = "候选") -> str:
        """Localize a search-result title as a whole.

        Mixed titles such as ``WELCOME BACK 吉高寧々`` contain an actor name
        that is deliberately left alone by the library title helper.  A
        candidate card is display-only, so it can safely ask for a complete
        Japanese translation instead.  If that fails, the guarded library
        path still localizes whatever Latin prose it can.
        """
        raw = " ".join(str(text or "").split())
        if not raw:
            return raw
        kana = r"[\u3041-\u3096\u30a1-\u30fa\u30fd-\u30ff]"
        japanese_han = bool(
            re.search(kana, raw) or "々" in raw
            or self._has_unlocalized_title_name(raw))
        if not japanese_han:
            return self._localize_title(raw)
        for source in ("ja", "auto", "en"):
            try:
                candidate = self._translate_text(raw, source=source)
            except EngineError:
                continue
            candidate = " ".join(str(candidate or "").split()).strip(
                " \t\r\n\"“”『』「」")
            if (not candidate or candidate == raw
                    or not re.search(r"[\u3400-\u9fff]", candidate)
                    or re.search(kana, candidate)):
                continue
            try:
                return self._localize_title(candidate)
            except EngineError:
                return candidate
        return self._localize_title(raw)

    def _localize_candidate(self, item: Dict[str, Any],
                            code: str = "候选") -> Dict[str, Any]:
        """只翻译展示用的标题和简介；其他字段保留来源原文。"""
        features = normalize_features(self.config)
        mode = features["translation_mode"]
        if mode == "disabled":
            item["localization"] = "disabled"
            return item
        pending = False
        if mode in ("title", "both"):
            title = str(item.get("title") or "").strip()
            if title and self._title_needs_localization(title):
                try:
                    localized = self._localize_candidate_title(
                        title, code).strip()
                except EngineError as exc:
                    self._log(f"{code}：候选标题翻译失败，保留原文（{exc}）",
                              "warning")
                else:
                    if localized and not re.search(
                            r"[\u3041-\u3096\u30a1-\u30fa\u30fd-\u30ff]",
                            localized):
                        item["title"] = localized
                if (self._title_needs_localization(item.get("title") or "")
                        or self._has_unlocalized_title_name(
                            item.get("title") or "")):
                    pending = True
        if mode in ("summary", "both") and item.get("plot") \
                and needs_translation(item.get("plot") or ""):
            if not self._prepare_plot(item, code):
                pending = True
        item["localization"] = "partial" if pending else "complete"
        return item

    @staticmethod
    def _title_number_pattern(number: str):
        """Compile a tolerant leading-number pattern for a catalogue code."""
        tokens = [token for token in re.split(r"[^A-Za-z0-9]+", str(number or ""))
                  if token]
        if not tokens:
            return None
        return re.compile(
            r"^\s*" + r"[\s._-]*".join(re.escape(token) for token in tokens)
            + r"(?![A-Za-z0-9])", re.IGNORECASE)

    @classmethod
    def _strip_title_number(cls, title: Any, *numbers: Any) -> str:
        """Remove one or more leading code aliases without touching the title."""
        value = str(title or "").strip()
        patterns = []
        seen = set()
        for number in numbers:
            raw = str(number or "").strip()
            key = "".join(char for char in raw.casefold() if char.isalnum())
            if not raw or not key or key in seen:
                continue
            seen.add(key)
            pattern = cls._title_number_pattern(raw)
            if pattern is not None:
                patterns.append((len(key), pattern))
        patterns.sort(key=lambda item: item[0], reverse=True)
        changed = True
        while value and changed:
            changed = False
            for _length, pattern in patterns:
                match = pattern.match(value)
                if match is None:
                    continue
                value = value[match.end():].lstrip(" \t\r\n\u3000:：-–—_|/")
                changed = True
                break
        return value.strip()

    def _render_title(self, title: Any, meta: Dict[str, Any], code: str,
                      features: Dict[str, Any]) -> str:
        """Render a number-first title for every catalogue source.

        The catalogue code is the identity shown to the user.  A provider can
        return a shorter alias (``LUXU-891`` for ``259LUXU-891``, or
        ``FC2-5030655`` for ``FC2-PPV-5030655``); use the full stored code as
        the prefix and strip those aliases to avoid duplicating a number.
        """
        stored_code = str(code or "").strip()
        number = stored_code or str(
            template_values(meta, code).get("number") or "").strip()
        aliases = (number, stored_code, meta.get("metatube_number"),
                   meta.get("metatube_movie_id"))
        base = self._strip_title_number(title, *aliases)
        values_meta = dict(meta)
        values_meta["title"] = base
        values = template_values(values_meta, code)
        values["number"] = number
        template = (features["name_template"] if features["enable_template"]
                    else DEFAULT_NAME_TEMPLATE)
        rendered = str(render_template(template, values) or "").strip()
        if not number:
            return self._strip_title_number(rendered, *aliases)
        if not rendered:
            return number
        starts_with_number = any(
            pattern is not None and pattern.match(rendered)
            for pattern in (self._title_number_pattern(alias) for alias in aliases))
        if starts_with_number:
            return rendered
        return f"{number} {rendered}".strip()

    def _prepare_meta(self, meta: Dict[str, Any], entry: DownloadEntry,
                      code: str, *,
                      diagnostics: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
        """Prepare catalogue metadata before NFO/artwork delivery.

        Synopsis hygiene and configured translation are provider-independent:
        every source uses them for newly scraped works and later maintenance.
        Translation only ever changes the title and synopsis; performer,
        studio, label, series, director and genre fields remain verbatim.
        Title translation and number-first templates apply to every source.
        The remaining provider-specific feature switches stay MetaTube-only.
        """
        out = copy.deepcopy(dict(meta or {}))
        cache_state: Optional[Dict[str, str]] = {} if diagnostics is not None else None
        features = normalize_features(self.config)
        source = str(out.get("source") or "").strip().lower()
        # Sanitise before deciding whether a synopsis is missing: a provider
        # can return markup, a storefront card, or whitespace that cleans to
        # nothing.  Only then reuse MetaTube's already-cached exact candidates,
        # without changing the record's source or any of its other fields.
        cleaned = clean_plot(out.get("plot") or "")
        if cleaned:
            out["plot"] = cleaned
        else:
            out.pop("plot", None)
            self._fill_plot_from_cache(out, code, cache_state)
        if diagnostics is not None:
            diagnostics["summary_cache_error"] = str(
                (cache_state or {}).get("summary_cache_error") or "")
        original_title = str(out.get("original_title") or "").strip()
        raw_title = str(out.get("title") or "").strip()
        if not raw_title and original_title:
            raw_title = original_title
        raw_title = self._strip_title_number(
            raw_title, code, out.get("metatube_number"))
        out["title"] = raw_title
        if source == "metatube":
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

        # Performer names and tags are displayed verbatim on the dashboard.
        # Localize the final values after real-name/substitution features so
        # those user overrides always take precedence over machine output.

        mode = features["translation_mode"]
        if mode in ("title", "both"):
            current = str(out.get("title") or "").strip()
            if current:
                try:
                    translated = self._localize_title(current).strip()
                except EngineError as exc:
                    # Translation is optional enrichment.  Match MetaTube's
                    # official provider: keep the original text and continue
                    # the scrape when a translation engine is unavailable.
                    self._log(f"{code}：标题翻译失败，保留原文（{exc}）", "warning")
                    translated = ""
                if translated:
                    translated = self._strip_title_number(
                        translated, code, out.get("metatube_number")).strip()
                if translated and translated != current:
                    if not original_title:
                        original_title = current
                    out["title"] = translated
                    # A retired bilingual field must not shadow the new title.
                    out.pop("title_zh", None)

        self._prepare_plot(out, code)

        # Mirror the official MetaTube provider: templates are always
        # rendered; EnableTemplate selects custom templates versus the
        # official defaults, rather than disabling templating altogether.
        rendered_name = self._render_title(
            str(out.get("title") or "").strip(), out, code, features)
        current = str(out.get("title") or "").strip()
        if rendered_name and rendered_name != current:
            if not original_title and current:
                original_title = current
            out["title"] = rendered_name
            out.pop("title_zh", None)
        if source == "metatube":
            values = template_values(out, code)
            tagline_template = (features["tagline_template"]
                                if features["enable_template"]
                                else DEFAULT_TAGLINE_TEMPLATE)
            rendered_tagline = render_template(tagline_template, values)
            if rendered_tagline:
                out["tagline"] = rendered_tagline
            else:
                out.pop("tagline", None)

        if original_title:
            out["original_title"] = original_title

        if source != "metatube":
            return out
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

    @staticmethod
    def _binding_for_row(compiled: BindingSet,
                         row: Dict[str, Any]) -> Optional[Any]:
        """Resolve the live, verified root for a historical work row.

        Binding ids can change when a configuration is migrated (for example,
        the 0.1.x ``legacy-*`` id or a rebuilt binding).  Keep using the exact
        binding when it still exists.  Otherwise, an old work folder may use a
        *currently configured* binding whose library root contains that
        folder and whose recorded video files validate inside it.  This is
        only a lookup fallback: the old id is not rewritten, and no root from
        the row itself is trusted.
        """
        wanted = row.get("binding_id")
        for binding in compiled.bindings:
            if binding.id == wanted:
                return binding
        lib_dir = row.get("lib_dir")
        if not isinstance(lib_dir, str) or not lib_dir:
            return None
        for binding in compiled.bindings:
            try:
                if _row_library_stems(row, lib_dir, binding.library_root):
                    return binding
            except (OSError, SafetyError, ValueError):
                continue
        return None

    def status(self, include_items: bool = True) -> Dict[str, Any]:
        snapshot = self.store.snapshot()
        compiled, binding_errors = self._binding_view()
        items = []
        counts: Dict[str, int] = {}
        display_counts: Dict[str, int] = {}
        for key, row in snapshot.get("items", {}).items():
            if not isinstance(row, dict):
                continue
            status = str(row.get("status") or "pending")
            counts[status] = counts.get(status, 0) + 1
            display_status = _display_status(status, [])
            if include_items:
                file_issues: List[Dict[str, str]] = []
                if status == "done":
                    binding = self._binding_for_row(compiled, row)
                    file_issues = _row_file_issues(row, binding)
                    display_status = _display_status(status, file_issues)
                display_counts[display_status] = display_counts.get(display_status, 0) + 1
                total_size, link_mode = _row_delivery_stats(row)
                issue_message = "；".join(
                    str(issue.get("message") or "").strip()
                    for issue in file_issues if issue.get("message"))
                visible_reason = issue_message or row.get("reason", "")
                visible_stage = (row.get("stage", "") if status != "done"
                                 else ("刮削信息校验" if file_issues
                                       else (row.get("stage") or "完成")))
                items.append({
                    "key": key, "binding_id": row.get("binding_id", ""),
                    "binding_name": row.get("binding_name", ""),
                    "name": row.get("name", ""), "code": row.get("code") or "",
                    "status": status, "stage": visible_stage,
                    "display_status": display_status,
                    "title": row.get("title", ""), "reason": visible_reason,
                    "attempts": int(row.get("attempts") or 0),
                    "retry_limit": 3 if display_status == "failed" else 0,
                    "next_step": ("检查并补齐上述缺失文件或刮削信息后重试"
                                  if file_issues else
                                  (row.get("next_step", "") or
                                   ("稍后重试或检查刮削源配置"
                                    if display_status == "failed" else ""))),
                    "next_retry": row.get("next_retry") or 0,
                    "updated_at": row.get("updated_at") or 0,
                    "lib_dir": row.get("lib_dir", ""),
                    "poster": row.get("poster", ""),
                    "cover_refreshed_at": row.get("cover_refreshed_at") or 0,
                    "providers": row.get("providers", []),
                    "actors": row.get("actors", []),
                    "tags": row.get("tags", []),
                    "files": row.get("files", {}),
                    "file_issues": file_issues,
                    "integrity": ("warning" if file_issues else "ok") if status == "done" else "",
                    "total_size": total_size,
                    "link_mode": link_mode,
                    "choice": row.get("choice") if isinstance(row.get("choice"), dict) else {},
                    "decision": row.get("decision") if isinstance(row.get("decision"), dict) else {},
                })
        items.sort(key=lambda row: (-float(row["updated_at"] or 0), row["name"]))
        problems = self._config_problems() + list(binding_errors)
        return {
            "version": self.version, "enabled": bool(self.config.get("enabled")),
            "running": self.running,
            "stop_requested": bool(self.running and self._stop.is_set()),
            "task_kind": self.task_kind,
            "queued_actions": self._pending_action_count,
            "configured": bool(compiled.bindings) and not self._config_problems(),
            "metatube_enabled": bool(self.config.get("metatube_enabled")),
            "javdb_enabled": bool(self.config.get("javdb_enabled")),
            "tpdb_enabled": bool(self.config.get("tpdb_enabled")),
            "sources": [name for name in ("javdb", "metatube", "tpdb")
                        if self._source_ready(name)],
            "metatube_url": self.config.get("metatube_url", ""),
            "token_configured": bool(self.config.get("metatube_token")),
            "scan_interval": self.config.get("scan_interval", DEFAULT_SCAN_INTERVAL),
            "run_limit": self.config.get("run_limit", DEFAULT_RUN_LIMIT),
            "bindings": [{"id": b.id, "name": b.name, "download_root": b.download_root,
                          "library_root": b.library_root, "media_profile": b.media_profile}
                         for b in compiled.bindings],
            "binding_errors": binding_errors, "problems": problems,
            "items": items, "counts": counts,
            "display_counts": display_counts if include_items else counts,
            "stats": snapshot.get("stats", {}),
            "last_run": snapshot.get("last_run", {}),
            "logs": snapshot.get("logs", [])[-80:],
        }

    # ---------------------------- artwork ----------------------------
    def poster_path(self, key: str) -> Optional[str]:
        """Return a verified local cover path for one done history row.

        This is a read-only lookup for the plugin UI.  It never accepts a
        caller-supplied path and never follows links outside the binding.
        """
        if not isinstance(key, str) or not key:
            return None
        snapshot = self.store.snapshot()
        row = (snapshot.get("items") or {}).get(key)
        if not isinstance(row, dict) or row.get("status") != "done":
            return None
        compiled, _errors = self._binding_view()
        binding = self._binding_for_row(compiled, row)
        lib_dir = row.get("lib_dir")
        if binding is None:
            return self._historical_poster_path(row, lib_dir)
        if not isinstance(lib_dir, str) or not lib_dir:
            return None
        try:
            stems = _row_library_stems(row, lib_dir, binding.library_root)
            candidates = []
            for stem in stems:
                candidates.extend([stem + "-poster.jpg", stem + ".jpg"])
            candidates.extend([
                os.path.join(lib_dir, "poster.jpg"),
                os.path.join(lib_dir, "folder.jpg"),
            ])
            for candidate in candidates:
                try:
                    validate_path(candidate, binding.library_root,
                                  include_root=False)
                except SafetyError:
                    continue
                if os.path.isfile(candidate):
                    return candidate
        except (OSError, SafetyError, ValueError):
            return None
        return None

    @staticmethod
    def _historical_poster_path(row: Dict[str, Any],
                                 lib_dir: Any) -> Optional[str]:
        """Read a completed old work's cover when its binding was removed.

        An explicit refresh still requires a current binding, so this never
        authorizes writes to an old root.  For display only, require a real
        recorded video inside the recorded folder and return an existing
        cover whose resolved target stays inside that same folder.
        """
        if not isinstance(lib_dir, str) or not os.path.isabs(lib_dir):
            return None
        try:
            base = os.path.realpath(lib_dir)
            if not os.path.isdir(base):
                return None
            files = row.get("files")
            values: Iterable[Any] = (
                files.values() if isinstance(files, dict)
                else files if isinstance(files, (list, tuple)) else ())
            stems = set()
            for relative in values:
                if not isinstance(relative, str) or not relative.strip() \
                        or "\x00" in relative:
                    continue
                normalized = os.path.normpath(relative)
                if os.path.isabs(normalized) or normalized == os.pardir \
                        or normalized.startswith(os.pardir + os.sep):
                    continue
                video = os.path.join(base, normalized)
                if os.path.splitext(video)[1].lower() not in VIDEO_EXTS:
                    continue
                real_video = os.path.realpath(video)
                if is_within(real_video, base, include_root=False) \
                        and os.path.isfile(real_video):
                    stems.add(os.path.splitext(video)[0])
            if not stems:
                return None
            candidates = []
            for stem in sorted(stems):
                candidates.extend([stem + "-poster.jpg", stem + ".jpg"])
            candidates.extend([
                os.path.join(base, "poster.jpg"),
                os.path.join(base, "folder.jpg"),
            ])
            for candidate in candidates:
                try:
                    real_cover = os.path.realpath(candidate)
                    if is_within(real_cover, base, include_root=False) \
                            and os.path.isfile(real_cover):
                        return candidate
                except (OSError, ValueError):
                    continue
        except (OSError, ValueError):
            return None
        return None

    @staticmethod
    def _image_payload(value: Any) -> bytes:
        if not isinstance(value, (bytes, bytearray)):
            return b""
        data = bytes(value)
        if len(data) >= 12 and (
                data[:3] == b"\xff\xd8\xff"
                or data[:8] == b"\x89PNG\r\n\x1a\n"
                or (data[:4] == b"RIFF" and data[8:12] == b"WEBP")):
            return data
        return b""

    def refresh_covers(self, keys: Optional[List[str]] = None,
                       limit: int = 200, *, force: bool = False,
                       _acquired: bool = False,
                       _automatic: bool = False) -> Dict[str, Any]:
        """Repair artwork previously delivered by this plugin.

        For MetaTube rows this asks the official primary/backdrop endpoints
        for the finished artwork and falls back to the untouched official raw
        cover; it never crops a frame from the video.  Only
        recorded library folders under their current binding are touched;
        every replacement is checked again by the artwork/safety layer.
        """
        if not _acquired and not self._acquire_sync():
            return {"success": False, "busy": True,
                    "message": "正在整理或刷新，请稍后再试"}
        try:
            snapshot = self.store.snapshot()
            compiled, _errors = self._binding_view()
            bindings = {item.id: item for item in compiled.bindings}
            features = normalize_features(self.config)
            requested = ({key for key in keys if isinstance(key, str) and key}
                         if isinstance(keys, list) else None)
            try:
                max_rows = max(1, min(int(limit), 500))
            except (TypeError, ValueError):
                max_rows = 200
            results: List[Dict[str, Any]] = []
            updated = failed = skipped = 0
            attempted = 0
            processed = 0
            local_processed = 0
            stopped = bool(_automatic and self._stop.is_set())
            client = None
            for key, row in (snapshot.get("items") or {}).items():
                if _automatic and self._stop.is_set():
                    stopped = True
                    break
                if requested is not None and key not in requested:
                    continue
                if not isinstance(row, dict) or row.get("status") != "done":
                    continue
                # MetaTube provider requests and local re-wraps each get their
                # own bounded budget.  Without a total cap, a large legacy
                # library could make one automatic pass write without limit.
                if processed >= max_rows * 2:
                    break
                name = str(row.get("name") or row.get("code") or key)
                try:
                    meta = row.get("meta") if isinstance(row.get("meta"), dict) else {}
                    source = str(meta.get("source") or "").lower()
                    metatube_source = source == "metatube"
                    if metatube_source and attempted >= max_rows:
                        # The batch quota only limits actual MetaTube provider
                        # requests.  Local re-wraps later in the snapshot must
                        # still be reachable after the quota is exhausted.
                        continue
                    raw_cover = meta.get("cover")
                    raw_cover = raw_cover.strip() if isinstance(raw_cover, str) else ""
                    if not metatube_source and not raw_cover:
                        if _automatic:
                            continue
                        skipped += 1
                        results.append({"key": key, "success": False,
                                        "skipped": True, "message": "非 MetaTube 且无原始封面，保持原封面"})
                        continue
                    if not metatube_source and local_processed >= max_rows:
                        continue
                    if _automatic and not force:
                        if row.get("cover_managed_by") not in (None, "", "raccoonadult"):
                            continue
                        try:
                            revision = int(row.get("cover_pipeline_rev") or 0)
                            failed_at = int(row.get("cover_refresh_failed_at") or 0)
                        except (TypeError, ValueError):
                            revision, failed_at = 0, 0
                        poster = str(row.get("poster") or "")
                        transient_fallback = (
                            poster in ("frame", "preview")
                            or poster.endswith("-preview")
                        )
                        legacy_rewrap = (
                            revision >= COVER_PIPELINE_LEGACY_REVISION
                            and not metatube_source
                            and poster == "original"
                        )
                        if revision >= COVER_PIPELINE_REVISION:
                            continue
                        if (revision >= COVER_PIPELINE_LEGACY_REVISION
                                and not transient_fallback and not legacy_rewrap):
                            continue
                        if failed_at and int(self.clock()) - failed_at < COVER_REPAIR_RETRY_SECONDS:
                            continue
                    binding = self._binding_for_row(compiled, row)
                    lib_dir = row.get("lib_dir")
                    if binding is None or not isinstance(lib_dir, str) or not lib_dir:
                        raise EngineError("当前配置中没有可验证该历史记录目录的绑定")
                    stems = _row_library_stems(row, lib_dir, binding.library_root)
                    if not stems:
                        raise EngineError("记录中缺少可验证的视频文件名")
                    if (_automatic and not force and row.get("cover_fingerprint")):
                        if row.get("cover_fingerprint") != _poster_digest(stems):
                            # 用户替换过内置海报：不再自动覆盖。
                            continue
                    files = row.get("files")
                    labels = (list(files.values()) if isinstance(files, dict)
                              else list(files) if isinstance(files, list) else [])
                    add_badge = bool(metatube_source and features["enable_badges"]
                                     and has_chinese_subtitles(labels))
                    processed += 1
                    if not metatube_source:
                        local_processed += 1
                    primary = b""
                    backdrop = b""
                    raw_cover_bytes = b""
                    if metatube_source:
                        provider, movie_id = _metatube_image_identity(meta)
                        if not provider or not movie_id:
                            raise EngineError("记录缺少 MetaTube 图像来源标识")
                        if client is None:
                            client = self._client_for_config()
                        if not hasattr(client, "fetch_primary_image"):
                            raise EngineError("当前 MetaTube 客户端不支持官方封面")
                        options: Dict[str, Any] = {
                            "quality": features["default_image_quality"],
                        }
                        if add_badge:
                            options["badge"] = features["badge_url"]
                        if features["primary_image_ratio"] != -1.0:
                            options["ratio"] = features["primary_image_ratio"]
                        # Only an actual MetaTube provider request consumes
                        # the batch quota.  Local re-wraps must not starve
                        # later MetaTube rows out of the same pass.
                        attempted += 1
                        try:
                            primary = self._image_payload(
                                client.fetch_primary_image(
                                    provider, movie_id,
                                    **options))
                        except Exception as exc:
                            self._log(
                                f"{name}：官方竖版主图获取失败，回退官方原始封面"
                                f"（{type(exc).__name__}）", "warning")
                        if hasattr(client, "fetch_backdrop_image"):
                            try:
                                backdrop = self._image_payload(
                                    client.fetch_backdrop_image(
                                        provider, movie_id,
                                        quality=features["default_image_quality"]))
                            except Exception:
                                backdrop = b""
                    if not backdrop:
                        raw_backdrop = meta.get("metatube_backdrop_url") or meta.get("cover")
                        if isinstance(raw_backdrop, str) and raw_backdrop.strip():
                            raw_backdrop = raw_backdrop.strip()
                            try:
                                backdrop = self._image_payload(artwork.fetch_cover(
                                    raw_backdrop, self.requester))
                            except Exception:
                                backdrop = b""
                            # Only this fallback path fetched the backdrop
                            # from the raw-cover URL itself.  A backdrop
                            # returned by fetch_backdrop_image is a separate
                            # landscape asset and must not be reused as the
                            # raw poster source.
                            if backdrop and raw_cover and raw_backdrop == raw_cover:
                                raw_cover_bytes = backdrop
                    with self._delivery_commit(ignore_stop=not _automatic) as accepted:
                        if not accepted:
                            stopped = True
                            break
                        poster = artwork.place_metatube_cover(
                            self.requester, lib_dir, stems, binding.library_root,
                            binding.media_profile, cover_url=meta.get("cover") or None,
                            cover_bytes=raw_cover_bytes or None,
                            code=row.get("code") or None, name=meta.get("title"),
                            cover_override=primary or None,
                            backdrop_override=backdrop or None,
                            refresh_existing=True)
                        if poster is None:
                            raise EngineError("没有可用的官方封面，保留现有封面")
                        # 刷新也要收敛为独立的规范主图；只写别名会让后续任何
                        # 一次别名清理通过共享 inode 波及主图。
                        artwork.canonicalize_work_assets(
                            lib_dir, stems, binding.library_root)
                        if isinstance(files, dict):
                            source_paths, source_problem = _row_source_paths(
                                binding, row, files)
                            if source_problem:
                                raise EngineError(source_problem)
                            _sync_cover_hardlinks(
                                binding, lib_dir,
                                ((source_paths[source_rel],
                                  os.path.join(lib_dir, _safe_relative_file(dest_rel)),
                                  dest_rel)
                                 for source_rel, dest_rel in files.items()
                                 if source_rel in source_paths
                                 and _safe_relative_file(dest_rel) is not None))
                        digest = _poster_digest(stems)
                        now = int(self.clock())

                        def commit(state, _key=key, _poster=poster, _now=now,
                                   _digest=digest):
                            current = (state.get("items") or {}).get(_key)
                            if not isinstance(current, dict):
                                return False
                            current["poster"] = _poster
                            current["cover_refreshed_at"] = _now
                            current["cover_pipeline_rev"] = COVER_PIPELINE_REVISION
                            current["cover_managed_by"] = "raccoonadult"
                            if _digest:
                                current["cover_fingerprint"] = _digest
                            current.pop("cover_refresh_failed_at", None)
                            current.pop("cover_refresh_error", None)
                            return True

                        if not self.store.mutate(commit):
                            raise EngineError("刮削记录在刷新期间已删除")
                    updated += 1
                    results.append({"key": key, "success": True, "poster": poster,
                                    "backdrop": bool(backdrop), "message": "已更新"})
                except Exception as exc:
                    if _automatic and self._stop.is_set():
                        stopped = True
                        break
                    failed += 1
                    reason = _one_line(
                        str(exc) if isinstance(exc, EngineError)
                        else f"{type(exc).__name__}: {exc}", 180)
                    results.append({"key": key, "success": False, "message": reason})
                    self.logger.warning("[浣熊] 更新封面失败 %s：%s", name, reason)
                    if _automatic:
                        def stamp_failure(state, _key=key, _reason=reason):
                            current = (state.get("items") or {}).get(_key)
                            if not isinstance(current, dict):
                                return False
                            current["cover_refresh_failed_at"] = int(self.clock())
                            current["cover_refresh_error"] = _reason
                            return True
                        try:
                            with self._delivery_commit(ignore_stop=False) as accepted:
                                if accepted:
                                    self.store.mutate(stamp_failure)
                        except Exception as stamp_exc:
                            self.logger.warning(
                                "[浣熊] 封面失败冷却写入异常 %s：%s",
                                name, type(stamp_exc).__name__)
            message = f"封面更新完成：成功 {updated}，跳过 {skipped}，失败 {failed}"
            if stopped:
                message += "（任务已停止）"
            if not _automatic or updated or failed:
                self._log(message, "info" if failed == 0 else "warning")
            return {"success": failed == 0, "message": message,
                    "updated": updated, "skipped": skipped,
                    "failed": failed, "attempted": attempted,
                    "processed": processed, "stopped": stopped,
                    "total": len(results), "results": results}
        finally:
            if not _acquired:
                self._active.release()

    def refresh_summaries(self, keys: Optional[List[str]] = None,
                          limit: int = 200, force: bool = False, *,
                          _acquired: bool = False,
                          _automatic: bool = False) -> Dict[str, Any]:
        """Backfill clean, translated synopses for every catalogue source.

        Existing NFO files are rewritten in place; videos, artwork and the
        history's display order are untouched.  A per-row timestamp keeps
        normal scans from retrying providers that genuinely have no plot.
        ``force`` bypasses that cooldown and re-checks rows including ones
        whose legacy synopsis may contain translated storefront junk.

        The scan loop calls this while already holding ``_active``, with one
        row per pass.  Only rows that actually need provider work consume the
        limit; already-Chinese rows and cooling failures do not starve it.
        """
        if not _acquired and not self._acquire_sync():
            return {"success": False, "busy": True,
                    "message": "正在整理或刷新，请稍后再试"}
        try:
            features = normalize_features(self.config)
            if features["translation_mode"] not in ("title", "summary", "both"):
                return {"success": False, "updated": 0, "failed": 0,
                        "skipped": 0, "attempted": 0, "results": [],
                        "message": "当前翻译模式未启用标题或简介翻译"}
            snapshot = self.store.snapshot()
            compiled, _errors = self._binding_view()
            requested = ({key for key in keys if isinstance(key, str) and key}
                         if isinstance(keys, list) else None)
            try:
                max_rows = max(1, min(int(limit), 500))
            except (TypeError, ValueError):
                max_rows = 200
            now = int(self.clock())
            results: List[Dict[str, Any]] = []
            updated = failed = skipped = attempted = 0
            stopped = bool(_automatic and self._stop.is_set())

            def record_attempt(attempt_key, attempt_stamp, attempt_status, reason=""):
                """Stamp a no-result/failure under the delivery stop gate.

                A successful stop must not be followed by a late cooldown or
                error stamp.  Manual refreshes have no worker token, so the
                gate is always granted for them.
                """
                if _automatic:
                    with self._delivery_commit(ignore_stop=not _automatic) as accepted:
                        if not accepted:
                            return False
                        self._mark_summary_attempt(
                            attempt_key, attempt_stamp, attempt_status, reason)
                        return True
                self._mark_summary_attempt(
                    attempt_key, attempt_stamp, attempt_status, reason)
                return True

            for key, row in (snapshot.get("items") or {}).items():
                if requested is not None and key not in requested:
                    continue
                if not isinstance(row, dict) or row.get("status") != "done":
                    continue
                if _automatic and self._stop.is_set():
                    stopped = True
                    break
                old_meta = row.get("meta") if isinstance(row.get("meta"), dict) else {}
                old_source = str(old_meta.get("source") or "").strip().lower()
                name = str(row.get("name") or row.get("code") or key)
                old_plot = clean_plot(old_meta.get("plot") or "")
                old_is_chinese = bool(old_plot) and is_chinese_plot(old_plot)
                old_plot_ready = (bool(old_plot) and not needs_translation(old_plot)
                                  and old_is_chinese)
                code = str(row.get("code") or "").strip()
                old_title = str(old_meta.get("title") or "").strip()
                title_mode = features["translation_mode"] in ("title", "both")
                title_base = self._strip_title_number(
                    old_title, code, old_meta.get("metatube_number"))
                title_translation_needed = bool(
                    old_title and title_base and title_mode
                    and self._title_needs_localization(title_base))
                title_repair_needed = bool(
                    old_title and self._render_title(
                        title_base, old_meta, code, features) != old_title)
                full_number_pattern = self._title_number_pattern(code)
                has_full_number = bool(
                    old_title and full_number_pattern is not None
                    and full_number_pattern.match(old_title))
                title_pending = title_translation_needed or title_repair_needed
                # Adding/replacing the stored catalogue code is a local,
                # deterministic rewrite.  It must not be held back for days
                # by a successfully refreshed synopsis or a translation
                # cooldown left on the old title.  A provider alias containing
                # Latin words can still need translation, but the missing
                # final prefix is independent of that translation and should
                # be repaired in the same pass.
                local_title_repair = title_repair_needed and (
                    not title_translation_needed or not has_full_number)
                title_only = features["translation_mode"] == "title"
                if title_only and not title_pending:
                    skipped += 1
                    results.append({"key": key, "name": name, "success": False,
                                    "skipped": True, "status": "title_only",
                                    "message": "仅标题模式，不处理简介"})
                    continue
                # Avoid a forced/misclassified refresh touching a plot that
                # is positively Chinese.  Force still re-checks it, but its
                # existing Chinese text is protected below if translation
                # fails or the translator merely echoes a foreign draft.
                if not force and not title_pending and old_plot and (
                        not needs_translation(old_plot) or old_is_chinese):
                    skipped += 1
                    results.append({"key": key, "name": name, "success": False,
                                    "skipped": True, "status": "already_chinese",
                                    "message": "简介已是中文，保留原文"})
                    continue
                checked_at = int(row.get("summary_enriched_at") or 0)
                if not force and checked_at and not local_title_repair:
                    bad = row.get("summary_enrich_status") in (
                        "translation_failed", "error")
                    if now - checked_at < (6 * 3600 if bad else 7 * 86400):
                        skipped += 1
                        results.append({"key": key, "name": name, "success": False,
                                        "skipped": True, "status": "cooldown",
                                        "message": "仍在重试冷却期，保留当前简介"})
                        continue
                if _automatic and self._stop.is_set():
                    stopped = True
                    break
                if attempted >= max_rows:
                    break
                attempted += 1
                try:
                    binding = self._binding_for_row(compiled, row)
                    lib_dir = row.get("lib_dir")
                    if not code:
                        raise EngineError("记录缺少番号")
                    if binding is None or not isinstance(lib_dir, str) or not lib_dir:
                        raise EngineError("当前配置中没有可验证该历史记录目录的绑定")
                    stems = _row_library_stems(row, lib_dir, binding.library_root)
                    if not stems:
                        raise EngineError("记录中缺少可验证的视频文件名")
                    title_error: Optional[EngineError] = None
                    candidate = copy.deepcopy(old_meta)
                    normalized_title = title_base
                    if title_translation_needed:
                        try:
                            localized = self._localize_title(title_base).strip()
                        except EngineError as exc:
                            title_error = exc
                            localized = ""
                        localized = self._strip_title_number(
                            localized, code, candidate.get("metatube_number")).strip()
                        if localized:
                            normalized_title = localized
                    candidate["title"] = self._render_title(
                        normalized_title, candidate, code, features)
                    title_changed = candidate["title"] != old_title
                    if title_changed:
                        if not str(candidate.get("original_title") or "").strip():
                            candidate["original_title"] = old_title
                        candidate.pop("title_zh", None)
                    metadata_changed = title_changed

                    if title_only and not metadata_changed:
                        reason = ("标题翻译失败，已保留原标题（%s）" % title_error
                                  if title_error is not None else
                                  "标题未能完整本地化，已保留原标题")
                        if not record_attempt(
                                key, int(self.clock()), "translation_failed", reason):
                            stopped = True
                            break
                        failed += 1
                        results.append({
                            "key": key, "name": name, "success": False,
                            "status": "translation_failed", "message": reason})
                        continue
                    if old_plot_ready and not force and not metadata_changed:
                        reason = ("标题翻译失败，已保留原标题（%s）" % title_error
                                  if title_error is not None else
                                  "标题未能完整本地化，已保留原标题")
                        if not record_attempt(
                                key, int(self.clock()), "translation_failed", reason):
                            stopped = True
                            break
                        failed += 1
                        results.append({
                            "key": key, "name": name, "success": False,
                            "status": "translation_failed", "message": reason})
                        continue
                    raw = ""
                    cache_note = ""
                    cache_error: Optional[Exception] = None
                    fetch = None
                    # MetaTube rows still re-check the cache when forced (to
                    # pick up a newly cached provider).  Other sources keep
                    # their own synopsis; MetaTube's cache is only a source of
                    # missing text, never a replacement for their own plot.
                    if not title_only and (old_source == "metatube" or not old_plot) \
                            and self._source_ready("metatube"):
                        client = self._client_for_config()
                        fetch = getattr(client, "lookup_cached", None)
                    if callable(fetch):
                        providers = provider_filter(self.config)
                        kwargs = {"providers": providers} if providers else {}
                        try:
                            outcome = fetch(code, **kwargs)
                            if outcome.kind is MetatubeOutcomeKind.FOUND \
                                    and isinstance(outcome.metadata, dict):
                                raw = clean_plot(outcome.metadata.get("plot") or "")
                            if not raw:
                                cache_note = "缓存来源均无简介"
                        except MetatubeError as exc:
                            cache_error = exc
                            cache_note = self._source_error("metatube", exc)
                    elif not old_plot and old_source != "metatube":
                        cache_note = "MetaTube 未配置或未启用，无法补全空简介"
                    if _automatic and self._stop.is_set():
                        stopped = True
                        break
                    if not raw and not title_only:
                        raw = old_plot
                    if not raw and metadata_changed:
                        root = binding.library_root
                        profile = binding.media_profile
                        episode_map = None
                        if profile != "emby" and len(stems) > 1:
                            parsed_map: Dict[str, Tuple[int, int]] = {}
                            for stem in stems:
                                parsed = parse_episode_stem(os.path.basename(stem))
                                if parsed is not None and parsed[0] == code:
                                    parsed_map[stem] = (parsed[1], parsed[2])
                            if len(parsed_map) == len(stems):
                                episode_map = parsed_map
                        thumbs, pending_actor_thumbs = artwork.prepare_actor_thumbs(
                            self.requester, candidate, lib_dir, root)
                        if _automatic and self._stop.is_set():
                            stopped = True
                            break
                        with self._delivery_commit(ignore_stop=not _automatic) as accepted:
                            if not accepted:
                                stopped = True
                                break
                            artwork.commit_actor_thumbs(root, thumbs, pending_actor_thumbs)
                            artwork.write_metadata_files(
                                lib_dir, stems, candidate, code, thumbs, root=root,
                                profile=profile, episode_map=episode_map)
                            stamp = int(self.clock())

                            def commit_title(state, _key=key, _meta=candidate,
                                             _stamp=stamp,
                                             _title=title_changed):
                                current = (state.get("items") or {}).get(_key)
                                if not isinstance(current, dict):
                                    return False
                                current["meta"] = copy.deepcopy(_meta)
                                if _title:
                                    current["title"] = str(
                                        _meta.get("title") or current.get("title") or "")
                                elif not current.get("title"):
                                    current["title"] = str(_meta.get("title") or "")
                                current["actors"] = list(_meta.get("actors") or [])
                                current["tags"] = list(_meta.get("tags") or [])
                                if _title:
                                    current["title_localized_at"] = _stamp
                                return True

                            if not self.store.mutate(commit_title):
                                raise EngineError("刮削记录在标题本地化期间已删除")
                        updated += 1
                        results.append({"key": key, "name": name, "success": True,
                                        "status": "title_localized",
                                        "message": "标题已本地化并重写 NFO"})
                        continue
                    if not raw:
                        stamp = int(self.clock())
                        if cache_error is not None:
                            # A transient MetaTube failure (rate limit,
                            # network, auth, malformed response) is not
                            # evidence that the catalogue has no synopsis.
                            # Record it as an error so it retries in 6h, not
                            # as no_source with a 7-day cooldown.
                            failed += 1
                            reason = cache_note or "MetaTube 缓存读取失败"
                            if not record_attempt(key, stamp, "error", reason):
                                failed -= 1
                                stopped = True
                                break
                            results.append({
                                "key": key, "name": name, "success": False,
                                "status": "error", "message": reason})
                            continue
                        if not record_attempt(key, stamp, "no_source",
                                              cache_note or "来源无简介"):
                            stopped = True
                            break
                        skipped += 1
                        results.append({"key": key, "name": name,
                                        "success": False, "skipped": True,
                                        "status": "no_source",
                                    "message": cache_note or "各来源均无简介"})
                        continue
                    # `candidate` was prepared above with localized title,
                    # actors.  Keep those translations; only the
                    # synopsis is filled in on this path.
                    candidate["plot"] = raw
                    candidate_ok = self._prepare_plot(candidate, code)
                    candidate_plot = clean_plot(candidate.get("plot") or "")
                    if not candidate_plot:
                        raise EngineError("清洗后简介为空")
                    if _automatic and self._stop.is_set():
                        stopped = True
                        break
                    if not candidate_ok and old_plot:
                        # Existing synopsis: a failed translation or an
                        # invalid/echoed foreign draft must leave both the
                        # stored plot and the existing NFO untouched.  This
                        # protects Chinese legacy text and also avoids
                        # replacing one foreign draft with another merely
                        # because the second one was returned by the source.
                        # A genuinely fresh delivery has no old_plot and still
                        # falls through to the sanitised original fallback.
                        reason = ("简介翻译失败，已保留原有中文简介"
                                  if old_is_chinese else
                                  "简介翻译失败，已保留原有简介")
                        if not record_attempt(
                                key, int(self.clock()), "translation_failed", reason):
                            stopped = True
                            break
                        failed += 1
                        results.append({
                            "key": key, "name": name, "success": False,
                            "status": "translation_failed", "message": reason})
                        continue
                    meta = candidate
                    translated_ok = candidate_ok
                    final_plot = candidate_plot
                    root = binding.library_root
                    profile = binding.media_profile
                    episode_map = None
                    if profile != "emby" and len(stems) > 1:
                        parsed_map: Dict[str, Tuple[int, int]] = {}
                        for stem in stems:
                            parsed = parse_episode_stem(os.path.basename(stem))
                            if parsed is not None and parsed[0] == code:
                                parsed_map[stem] = (parsed[1], parsed[2])
                        if len(parsed_map) == len(stems):
                            episode_map = parsed_map
                    # Download outside the gate, publish avatar bytes inside
                    # it.  A successful stop during this HTTP wait must not
                    # leave a newly written shared-pool file behind.
                    thumbs, pending_actor_thumbs = artwork.prepare_actor_thumbs(
                        self.requester, meta, lib_dir, root)
                    if _automatic and self._stop.is_set():
                        stopped = True
                        break
                    # Translation is cooperatively cancellable.  Publishing
                    # the prepared synopsis is not: stop either wins before
                    # both writes, or refuses and lets this pair complete.
                    with self._delivery_commit(ignore_stop=not _automatic) as accepted:
                        if not accepted:
                            stopped = True
                            break
                        artwork.commit_actor_thumbs(
                            root, thumbs, pending_actor_thumbs)
                        artwork.write_metadata_files(
                            lib_dir, stems, meta, code, thumbs, root=root,
                            profile=profile, episode_map=episode_map)
                        status = ("translation_failed" if not translated_ok
                                  and needs_translation(final_plot) else "translated")
                        if title_changed and raw == old_plot and old_plot_ready \
                                and not force:
                            status = "title_localized"
                        stamp = int(self.clock())

                        def commit(state, _key=key, _meta=meta, _stamp=stamp,
                                   _status=status, _title=title_changed):
                            current = (state.get("items") or {}).get(_key)
                            if not isinstance(current, dict):
                                return False
                            current["meta"] = copy.deepcopy(_meta)
                            # 状态页直接读取记录顶层的 title，不能只更新
                            # meta；否则 NFO 已经是中文标题，刮削页面仍会
                            # 一直显示刷新前的英文/外文标题。
                            if _title:
                                current["title"] = str(
                                    _meta.get("title") or current.get("title") or "")
                            elif not current.get("title"):
                                current["title"] = str(_meta.get("title") or "")
                            current["actors"] = list(_meta.get("actors") or [])
                            current["tags"] = list(_meta.get("tags") or [])
                            if _title:
                                current["title_localized_at"] = _stamp
                            current["summary_enriched_at"] = _stamp
                            current["summary_enrich_status"] = _status
                            current.pop("summary_enrich_error", None)
                            return True

                        if not self.store.mutate(commit):
                            raise EngineError("刮削记录在补全期间已删除")
                    if status == "translation_failed":
                        failed += 1
                        results.append({"key": key, "name": name,
                                        "success": False, "status": status,
                                        "message": "简介翻译失败，已保留清洗后的原文"})
                    elif status == "title_localized":
                        updated += 1
                        results.append({"key": key, "name": name,
                                        "success": True, "status": status,
                                        "message": "标题已本地化并重写 NFO"})
                    else:
                        updated += 1
                        results.append({"key": key, "name": name,
                                        "success": True, "status": status,
                                        "message": "简介已补全并重写 NFO"})
                except Exception as exc:
                    reason = _one_line(
                        str(exc) if isinstance(exc, EngineError)
                        else f"{type(exc).__name__}: {exc}", 180)
                    if not record_attempt(key, int(self.clock()), "error", reason):
                        stopped = True
                        break
                    failed += 1
                    results.append({"key": key, "name": name,
                                    "success": False, "status": "error",
                                    "message": reason})
                    self.logger.warning("[浣熊] 补全简介失败 %s：%s", name, reason)
            message = (f"简介更新完成：成功 {updated}，跳过 {skipped}，"
                       f"失败 {failed}")
            # Automatic maintenance runs on every scan.  Do not append a log
            # line when the pass only inspected already-Chinese/cooling rows.
            if not _automatic or attempted:
                self._log(message, "info" if failed == 0 else "warning")
            return {"success": failed == 0, "message": message,
                    "updated": updated, "failed": failed, "skipped": skipped,
                    "attempted": attempted, "total": len(results),
                    "aborted": stopped, "results": results}
        finally:
            if not _acquired:
                self._active.release()

    def _mark_summary_attempt(self, key: str, stamp: int,
                              status: str, reason: str = "") -> None:
        """Remember a no-result/failed backfill without touching plot data."""
        def commit(state):
            current = (state.get("items") or {}).get(key)
            if not isinstance(current, dict):
                return False
            current["summary_enriched_at"] = int(stamp)
            current["summary_enrich_status"] = status
            if reason:
                current["summary_enrich_error"] = _one_line(reason, 180)
            return True

        try:
            self.store.mutate(commit)
        except Exception as exc:
            self.logger.warning("[浣熊] 记录简介补全状态失败：%s", type(exc).__name__)

    # ---------------------------- actions ----------------------------
    def retry(self, keys: Optional[Iterable[str]] = None) -> Dict[str, Any]:
        # None means every retryable row; an explicit empty collection means none.
        wanted = set(keys) if keys is not None else None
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

    def retry_and_start(self, keys: Optional[Iterable[str]] = None) -> Dict[str, Any]:
        """Reset the requested retryable rows and start a round atomically.

        The active lock is taken before touching history, so a running scan or
        manual match cannot cause either a false "started" response or a reset
        of backoff without a worker to consume it.  A valid selection with no
        matching rows is a successful no-op and does not start an empty round.
        """
        if not self.config.get("enabled"):
            return {"success": False, "changed": 0, "started": False, "message": "插件未启用"}
        problem = self._config_problem()
        if problem:
            return {"success": False, "changed": 0, "started": False, "message": problem}
        with self._start_lock:
            if self.retired:
                return {"success": False, "changed": 0, "started": False,
                        "message": "插件配置正在重新加载，请稍后重试"}
            if self.running or self._pending_action_count:
                queued = self._queue_action(
                    "retry", keys=None if keys is None else list(keys))
                if queued.get("queued"):
                    return {"success": True, "queued": True, "changed": 0,
                            "started": False,
                            "message": "已加入队列，当前任务结束后自动重试失败条目"}
                return {"success": False, "changed": 0, "started": False,
                        "message": "插件配置正在重新加载，请稍后重试"}
            token = self._begin_task("scan")
            if token is None:
                return {"success": False, "changed": 0, "started": False,
                        "message": "已有任务正在进行，未重置任何条目，请稍后再试"}
            wanted = set(keys) if keys is not None else None
            previous = {
                key: copy.deepcopy(row)
                for key, row in self.store.snapshot().get("items", {}).items()
                if isinstance(row, dict) and row.get("status") in ("failed", "unsupported")
                and (wanted is None or key in wanted)
            }
            try:
                result = self.retry(keys)
                changed = int(result.get("changed") or 0)
                if not changed:
                    self._end_task()
                    return {"success": True, "changed": 0, "started": False,
                            "message": "没有需要重试的失败或无法识别条目"}
                worker = threading.Thread(target=self._worker_main, args=(False, None),
                                          name="RaccoonAdultRetry", daemon=True)
                self._worker = worker
                worker.start()
            except Exception as exc:
                restored = False
                if previous:
                    def restore(state):
                        items = state.setdefault("items", {})
                        for key, row in previous.items():
                            items[key] = row
                    try:
                        self.store.mutate(restore)
                        restored = True
                    except Exception as restore_exc:
                        self._log(f"重试启动失败后恢复条目失败：{type(restore_exc).__name__}",
                                  "error")
                self._worker = None
                self._end_task()
                self._log(f"重试启动失败：{type(exc).__name__}: {_one_line(exc)}", "error")
                return {
                    "success": False, "changed": 0, "started": False,
                    "message": ("后台任务启动失败，已恢复条目状态" if restored or not previous
                                else "后台任务启动失败，条目状态未能恢复，请刷新后重试"),
                }
        return {"success": True, "changed": changed, "started": True,
                "message": f"已重置 {changed} 条记录，正在重试"}

    def reprocess(self, keys: Optional[Iterable[str]] = None) -> Dict[str, Any]:
        """把选中的历史记录放回正常整理流程，包括已经完成的记录。"""
        wanted = {key for key in (keys or []) if isinstance(key, str) and key}
        if not wanted:
            return {"success": True, "changed": 0}
        changed = 0
        now = int(self.clock())

        def mutate(state):
            nonlocal changed
            for key, row in state.get("items", {}).items():
                if key not in wanted or not isinstance(row, dict):
                    continue
                row["status"] = "pending"
                row["attempts"] = 0
                row["next_retry"] = 0
                row["reason"] = ""
                row["stage"] = "等待重新整理"
                row["updated_at"] = now
                row["retryable"] = False
                row["retry_manifest"] = ""
                row["refresh_artwork"] = True
                changed += 1
            return changed

        self.store.mutate(mutate)
        return {"success": True, "changed": changed}

    def reprocess_and_start(self, keys: Optional[Iterable[str]] = None) -> Dict[str, Any]:
        """只重新整理选中的记录；已有文件由正常整理提交阶段替换或复用。"""
        if not self.config.get("enabled"):
            return {"success": False, "changed": 0, "started": False,
                    "message": "插件未启用"}
        problem = self._config_problem()
        if problem:
            return {"success": False, "changed": 0, "started": False,
                    "message": problem}
        wanted = list(dict.fromkeys(
            key for key in (keys or []) if isinstance(key, str) and key))
        if not wanted:
            return {"success": False, "changed": 0, "started": False,
                    "message": "请选择要重新整理的记录"}
        with self._start_lock:
            if self.retired:
                return {"success": False, "changed": 0, "started": False,
                        "message": "插件配置正在重新加载，请稍后重试"}
            if self.running or self._pending_action_count:
                queued = self._queue_action("reprocess", keys=wanted)
                if queued.get("queued"):
                    return {"success": True, "queued": True, "changed": 0,
                            "started": False,
                            "message": "已加入队列，当前任务结束后自动重新整理选中的记录"}
                return {"success": False, "changed": 0, "started": False,
                        "message": "插件配置正在重新加载，请稍后重试"}
            token = self._begin_task("scan")
            if token is None:
                return {"success": False, "changed": 0, "started": False,
                        "message": "已有任务正在进行，请稍后再试"}
            snapshot_items = self.store.snapshot().get("items", {})
            previous = {
                key: copy.deepcopy(snapshot_items[key])
                for key in wanted
                if isinstance(snapshot_items.get(key), dict)
            }
            try:
                result = self.reprocess(wanted)
                changed = int(result.get("changed") or 0)
                if not changed:
                    self._end_task()
                    return {"success": True, "changed": 0, "started": False,
                            "message": "没有找到要重新整理的记录，请刷新列表后重试"}
                worker = threading.Thread(
                    target=self._reprocess_worker_main,
                    args=(wanted,),
                    name="RaccoonAdultReprocess",
                    daemon=True,
                )
                self._worker = worker
                worker.start()
            except Exception as exc:
                restored = False
                if previous:
                    def restore(state):
                        items = state.setdefault("items", {})
                        for key, row in previous.items():
                            items[key] = row
                    try:
                        self.store.mutate(restore)
                        restored = True
                    except Exception as restore_exc:
                        self._log(
                            "重新整理启动失败后恢复条目失败："
                            f"{type(restore_exc).__name__}",
                            "error",
                        )
                self._worker = None
                self._end_task()
                self._log(
                    f"重新整理启动失败：{type(exc).__name__}: {_one_line(exc)}",
                    "error",
                )
                return {
                    "success": False, "changed": 0, "started": False,
                    "message": (
                        "后台任务启动失败，已恢复条目状态"
                        if restored or not previous
                        else "后台任务启动失败，条目状态未能恢复，请刷新后重试"
                    ),
                }
        return {"success": True, "changed": changed, "started": True,
                "message": f"已提交 {changed} 条记录，正在重新整理"}

    def _reprocess_worker_main(self, keys: List[str]) -> None:
        try:
            self._run_reprocess_keys(keys)
        except Exception as exc:  # background boundary
            self._log(
                f"重新整理任务异常：{type(exc).__name__}: {_one_line(exc)}",
                "error",
            )
            try:
                self._fail_unresolved_reprocess(
                    keys,
                    f"重新整理异常（{type(exc).__name__}），请检查下载源后重试",
                )
            except Exception:
                pass
            try:
                self.store.save()
            except Exception:
                pass
        finally:
            self._end_task()

    def _fail_unresolved_reprocess(self, keys: Iterable[str], reason: str) -> int:
        """把已经尝试过、但不在下载源中的待整理记录明确标成失败。"""
        wanted = {key for key in keys if isinstance(key, str) and key}
        if not wanted:
            return 0
        now = int(self.clock())

        def mutate(state):
            changed = 0
            for key, row in state.get("items", {}).items():
                if key not in wanted or not isinstance(row, dict) \
                        or row.get("status") != "pending":
                    continue
                row.update({
                    "status": "failed",
                    "stage": "重新整理",
                    "reason": reason,
                    "attempts": int(row.get("attempts") or 0) + 1,
                    "next_retry": 0,
                    "next_step": "请检查下载源是否仍在，然后重新整理。",
                    "updated_at": now,
                    "retryable": False,
                    "retry_manifest": "",
                })
                changed += 1
            return changed

        return int(self.store.mutate(mutate) or 0)

    def _defer_unresolved_reprocess(self, keys: Iterable[str], reason: str) -> int:
        """扫描范围无法确认时保留等待状态，不把仍可能存在的源误判成已删除。"""
        wanted = {key for key in keys if isinstance(key, str) and key}
        if not wanted:
            return 0
        now = int(self.clock())

        def mutate(state):
            changed = 0
            for key, row in state.get("items", {}).items():
                if key not in wanted or not isinstance(row, dict) \
                        or row.get("status") != "pending":
                    continue
                if row.get("stage") == "等待下载文件夹恢复" and row.get("reason") == reason:
                    continue
                row.update({
                    "stage": "等待下载文件夹恢复",
                    "reason": reason,
                    "next_step": "请检查该记录对应的下载文件夹是否启用且路径可读，修好后重新整理。",
                    "updated_at": now,
                })
                changed += 1
            return changed

        return int(self.store.mutate(mutate) or 0)

    def _run_reprocess_keys(self, keys: Iterable[str]) -> Dict[str, Any]:
        """分批执行选中的重新整理；源已消失的条目明确失败，不再永久等待。"""
        wanted = list(dict.fromkeys(
            key for key in keys if isinstance(key, str) and key))
        last: Dict[str, Any] = {}
        while wanted:
            snapshot_items = self.store.snapshot().get("items", {})
            pending = [
                key for key in wanted
                if isinstance(snapshot_items.get(key), dict)
                and snapshot_items[key].get("status") == "pending"
            ]
            if not pending:
                break
            before_count = len(pending)
            last = self.run_once(
                force=True,
                limit=min(before_count, MAX_RUN_LIMIT),
                only_keys=pending,
                _acquired=True,
            )
            if last.get("started") is False:
                break
            if last.get("aborted") or self._stop.is_set():
                break
            remaining_items = self.store.snapshot().get("items", {})
            remaining = [
                key for key in pending
                if isinstance(remaining_items.get(key), dict)
                and remaining_items[key].get("status") == "pending"
            ]
            if len(remaining) == before_count:
                # run_once 会在选中的待整理项中按 key 排序后最多处理
                # MAX_RUN_LIMIT 条。只有本轮完整扫描过的下载文件夹才能
                # 判定缺源；未启用、无效或暂时读不到的绑定保留等待状态。
                attempted = sorted(pending)[:min(before_count, MAX_RUN_LIMIT)]
                scanned_ids = last.get("scanned_binding_ids")
                if not isinstance(scanned_ids, list):
                    break
                scanned = {str(item) for item in scanned_ids if item}
                missing = []
                unresolved = []
                for key in attempted:
                    row = snapshot_items.get(key) or {}
                    binding_id = row.get("binding_id") if isinstance(row, dict) else ""
                    if isinstance(binding_id, str) and binding_id in scanned:
                        missing.append(key)
                    else:
                        unresolved.append(key)
                failed = self._fail_unresolved_reprocess(
                    missing,
                    "未找到对应的下载源，文件可能已移动或删除，请检查后重试。",
                )
                deferred = self._defer_unresolved_reprocess(
                    unresolved,
                    "对应的下载文件夹未启用、配置无效或暂时无法读取，这条记录还没有重新整理。",
                )
                if failed:
                    self._log(
                        f"重新整理有 {failed} 条未找到下载源，已标记为失败",
                        "warning",
                    )
                if deferred:
                    self._log(
                        f"重新整理有 {deferred} 条无法检查下载文件夹，已保留等待状态",
                        "warning",
                    )
                if not failed and not deferred:
                    break
                handled = set(attempted)
                wanted = [key for key in remaining if key not in handled]
                continue
            wanted = remaining
        return last

    def delete(self, key: str, *, delete_source: bool = False,
               delete_destination: bool = False,
               delete_shared_destination: bool = False,
               record_only: bool = False,
               _preacquired: bool = False) -> Dict[str, Any]:
        """Delete one history row and optionally its source/library files.

        ``record_only=True`` is the explicit zero-file-touch mode: it removes
        only the history row and never reads, moves or deletes either path.
        It cannot be combined with any file deletion flag. Without that flag
        the legacy behaviour below is preserved exactly.

        Only one path is ever deleted per side: the recorded download entry
        (``download_root/name``) and the recorded work directory
        (``lib_dir``).  Both are revalidated against their configured roots.
        A failed file deletion keeps the history row. A missing path counts
        as already deleted. Source-only deletion leaves every library file and
        folder in place, exactly as the button says. For legacy callers that
        pass neither file flag, an exclusive library folder is still moved to
        a hidden recovery area; a folder shared by another row is never moved.
        The engine lock is held for the whole operation, so nothing can race
        it.
        """
        result = {
            "success": False, "message": "", "history": "retained",
            "source": "not_requested", "destination": "not_requested",
        }
        if not isinstance(key, str) or not key:
            result["message"] = "缺少要删除的刮削记录"
            return result
        if record_only and (delete_source or delete_destination
                            or delete_shared_destination):
            result["message"] = "仅删除转移记录不能同时删除源文件或媒体库文件"
            return result
        if not _preacquired and not self._acquire_sync():
            queued = self._queue_action(
                "delete", key=key, delete_source=bool(delete_source),
                delete_destination=bool(delete_destination),
                delete_shared_destination=bool(delete_shared_destination),
                record_only=bool(record_only))
            if queued.get("queued"):
                result.update({"success": True, "queued": True,
                               "message": "已加入待处理队列，当前任务结束后自动删除"})
            else:
                result["message"] = "插件配置正在重新加载，请稍后重试"
            return result
        try:
            self._quarantine_path = ""
            snapshot = self.store.snapshot()
            items = snapshot.get("items") or {}
            row = items.get(key)
            if not isinstance(row, dict):
                result["message"] = "刮削记录不存在，可能已被删除"
                return result
            if record_only:
                # This branch deliberately does no filesystem operation:
                # no lstat, quarantine move, unlink or destination lookup.
                self.store.mutate(
                    lambda state: bool((state.get("items") or {}).pop(key, None)))
                result.update({
                    "success": True, "history": "deleted",
                    "source": "untouched", "destination": "untouched",
                    "removed_keys": [key], "cascaded": 0,
                    "message": "已移除刮削记录，未改动任何文件",
                })
                self._log(f"{result['message']}：{_one_line(row.get('name'), 120)}")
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
                    snapshot, key, row, binding,
                    allow_shared=bool(delete_shared_destination))
                if problem:
                    problems.append(f"媒体库：{problem}")
            elif not delete_source and not problems:
                result["destination"], problem = self._quarantine_destination(
                    snapshot, key, row, binding)
                if self._quarantine_path:
                    result["_quarantine_path"] = self._quarantine_path
                if problem:
                    problems.append(f"媒体库：{problem}")
            if problems:
                result["message"] = "；".join(problems) + "。刮削记录已保留"
                self._log(f"删除未完成（已保留记录）：{result['message']}", "warning")
                return result

            shared_keys: List[str] = []
            if (delete_destination and delete_shared_destination
                    and result["destination"] in ("deleted", "already_missing")):
                shared_keys = self._shared_destination_keys(snapshot, key, row)

            recovered_to = result.pop("_quarantine_path", "")
            removed_keys = [key] + shared_keys

            def mutate(state):
                for removed_key in removed_keys:
                    (state.get("items") or {}).pop(removed_key, None)
                if recovered_to:
                    ledger = state.setdefault("quarantine", [])
                    if isinstance(ledger, list):
                        ledger.append({
                            "key": key, "code": str(row.get("code") or ""),
                            "name": str(row.get("name") or ""),
                            "binding_id": str(row.get("binding_id") or ""),
                            "original_path": str(row.get("lib_dir") or ""),
                            "recovery_path": recovered_to, "at": int(self.clock()),
                        })
                        del ledger[:-200]
                return True

            self.store.mutate(mutate)
            parts = []
            if delete_source:
                parts.append("下载的原视频已删除" if result["source"] == "deleted"
                             else "下载的原视频本来就不存在")
            if delete_destination:
                parts.append("媒体库里的文件已删除" if result["destination"] == "deleted"
                             else "媒体库里的文件本来就不存在")
            elif result["destination"] == "quarantined":
                parts.append(f"媒体库文件夹已移到回收文件夹（需要时可在 {recovered_to} 找到）")
            elif result["destination"] == "shared":
                parts.append("媒体库文件夹还有其他记录在用，文件保持原位")
            elif result["destination"] == "already_missing":
                parts.append("媒体库文件夹已经不存在")
            elif delete_source:
                parts.append("媒体库文件保持原位")
            result["success"] = True
            result["history"] = "deleted"
            result["removed_keys"] = removed_keys
            result["cascaded"] = len(shared_keys)
            result["message"] = ("；".join(parts) + "，已删除刮削记录"
                                 if parts else "已删除刮削记录")
            if shared_keys:
                result["message"] += f"，并同时清理了 {len(shared_keys)} 条共用这个媒体库文件夹的记录"
            self._log(f"{result['message']}：{_one_line(row.get('name'), 120)}")
            return result
        finally:
            if not _preacquired:
                self._active.release()

    def delete_many(self, keys: List[str], *, delete_source: bool = False,
                    delete_destination: bool = False,
                    delete_shared_destination: bool = False,
                    record_only: bool = False,
                    _preacquired: bool = False) -> Dict[str, Any]:
        """Delete several history rows under one engine lock.

        With ``record_only=True`` each row is removed without touching any
        file, and all file deletion flags must be false.

        The same file-safety rules as :meth:`delete` apply to every key. Each
        row is committed independently: a failure on one key keeps that row
        and its files, while other rows can still be deleted. Unknown or
        already removed keys are reported as failures so the UI can keep only
        the rows that still need attention selected.
        """
        result: Dict[str, Any] = {
            "success": False, "queued": False, "message": "", "total": 0,
            "deleted": 0, "failed": 0, "deleted_keys": [], "failures": [],
        }
        clean: List[str] = []
        seen = set()
        if isinstance(keys, (list, tuple)):
            for key in keys:
                if isinstance(key, str) and key and key not in seen:
                    seen.add(key)
                    clean.append(key)
        if not clean:
            result["message"] = "请选择要删除的刮削记录"
            return result
        if record_only and (delete_source or delete_destination
                            or delete_shared_destination):
            result["message"] = "仅删除转移记录不能同时删除源文件或媒体库文件"
            return result
        result["total"] = len(clean)
        if not _preacquired and not self._acquire_sync():
            queued = self._queue_action(
                "batch_delete", keys=clean,
                delete_source=bool(delete_source),
                delete_destination=bool(delete_destination),
                delete_shared_destination=bool(delete_shared_destination),
                record_only=bool(record_only))
            if queued.get("queued"):
                result.update({
                    "success": True, "queued": True,
                    "message": f"已加入待处理队列，当前任务结束后自动批量删除 {len(clean)} 条记录",
                })
            else:
                result["message"] = "插件配置正在重新加载，请稍后重试"
            return result
        try:
            removed_keys: List[str] = []
            removed_set = set()
            initial_snapshot = self.store.snapshot()
            initial_items = initial_snapshot.get("items") or {}
            compiled, _ = self._binding_view()
            bindings_by_id = {item.id: item for item in compiled.bindings}
            for key in clean:
                if key in removed_set:
                    if delete_source:
                        row = initial_items.get(key)
                        if isinstance(row, dict):
                            binding = bindings_by_id.get(row.get("binding_id"))
                            _, source_problem = self._delete_source(row, binding)
                            if source_problem:
                                self._log(
                                    f"共用目录记录的源文件未删除（{key}）：{source_problem}",
                                    "warning")
                    continue
                item = self.delete(
                    key, delete_source=delete_source,
                    delete_destination=delete_destination,
                    delete_shared_destination=delete_shared_destination,
                    record_only=record_only,
                    _preacquired=True)
                if item.get("success"):
                    for removed_key in item.get("removed_keys") or [key]:
                        if removed_key not in removed_set:
                            removed_set.add(removed_key)
                            removed_keys.append(removed_key)
                else:
                    result["failures"].append({
                        "key": key,
                        "message": str(item.get("message") or "删除失败"),
                    })
            result["deleted_keys"] = removed_keys
            result["deleted"] = len(result["deleted_keys"])
            result["failed"] = len(result["failures"])
            verb = "移除" if record_only else "删除"
            suffix = "，未改动任何文件" if record_only else ""
            if not result["failed"]:
                result["success"] = True
                result["message"] = f"已{verb} {result['deleted']} 条刮削记录{suffix}"
            elif not result["deleted"]:
                if result["total"] == 1:
                    result["message"] = f"{verb}失败：" + result["failures"][0]["message"]
                else:
                    result["message"] = f"未{verb}任何记录（{result['failed']} 条失败）"
            else:
                # 部分成功仍返回 success=True，让调用方拿到 deleted_keys 与
                # failures；failed>0 明确表示还有记录需要用户处理。
                result["success"] = True
                result["message"] = (
                    f"已{verb} {result['deleted']} 条{suffix}，{result['failed']} 条失败；失败记录已保留")
            return result
        finally:
            if not _preacquired:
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
            source = os.path.join(binding.download_root, name)
            existed = remove_path(source, binding.download_root)
        except SafetyError as exc:
            return "failed", str(exc)
        except OSError as exc:
            return "failed", f"无法删除源文件（{type(exc).__name__}）"
        if existed:
            # 源文件确实被删掉了；仅在用户显式开启联动删种时通知下载器助手。
            if self.config.get("delete_torrent_enabled", False):
                _notify_download_file_deleted(source)
        return ("deleted" if existed else "already_missing"), ""

    @staticmethod
    def _shared_destination_keys(snapshot: Dict[str, Any], key: str,
                                 row: Dict[str, Any]) -> List[str]:
        lib_dir = row.get("lib_dir")
        if not isinstance(lib_dir, str) or not lib_dir.strip():
            return []
        target = os.path.normcase(os.path.abspath(lib_dir))
        keys: List[str] = []
        for other_key, other in (snapshot.get("items") or {}).items():
            if other_key == key or not isinstance(other, dict):
                continue
            other_dir = other.get("lib_dir")
            if (isinstance(other_dir, str) and other_dir
                    and os.path.normcase(os.path.abspath(other_dir)) == target):
                keys.append(other_key)
        return keys

    def _delete_destination(self, snapshot: Dict[str, Any], key: str,
                            row: Dict[str, Any],
                            binding: Optional[Binding],
                            *, allow_shared: bool = False) -> Tuple[str, str]:
        lib_dir = row.get("lib_dir")
        if not isinstance(lib_dir, str) or not lib_dir.strip():
            return "already_missing", ""
        if not os.path.isabs(lib_dir):
            return "failed", "登记的媒体库目录不是绝对路径，拒绝删除"
        target = os.path.normcase(os.path.abspath(lib_dir))
        try:
            mode = os.lstat(target)
        except FileNotFoundError:
            # 目录可能已随用户移动/改名而消失；此时仍应允许清理悬空记录。
            return "already_missing", ""
        except OSError as exc:
            return "failed", f"无法检查媒体库目录（{type(exc).__name__}）"
        if binding is None:
            return "failed", "所属目录绑定已移除或停用，无法验证媒体库目录"
        # Never let a corrupt/old row nominate an arbitrary subdirectory of
        # the library (or a different binding's work directory).
        root = binding.library_root
        base = os.path.normcase(os.path.abspath(root))
        if os.path.dirname(target) != base:
            return "failed", "登记的媒体库目录不是该绑定下的作品目录，拒绝删除"
        if not allow_shared and self._shared_destination_keys(snapshot, key, row):
            return "failed", ("媒体库目录仍被其他刮削记录引用，未删除；"
                              "如需连同共用该目录的其他记录一并清理，请勾选“同时清理共用目录的其他记录”")
        try:
            existed = remove_path(lib_dir, root)
        except SafetyError as exc:
            return "failed", str(exc)
        except OSError as exc:
            return "failed", f"无法删除媒体库目录（{type(exc).__name__}）"
        return ("deleted" if existed else "already_missing"), ""

    def _quarantine_destination(self, snapshot: Dict[str, Any], key: str,
                                row: Dict[str, Any],
                                binding: Optional[Binding]) -> Tuple[str, str]:
        """Retire an exclusive library folder without destroying its bytes."""
        lib_dir = row.get("lib_dir")
        if not isinstance(lib_dir, str) or not lib_dir.strip():
            return "already_missing", ""
        if not os.path.isabs(lib_dir):
            return "failed", "登记的媒体库目录不是绝对路径，拒绝移动"
        target = os.path.abspath(lib_dir)
        try:
            mode = os.lstat(target)
        except FileNotFoundError:
            return "already_missing", ""
        except OSError as exc:
            return "failed", f"无法检查媒体库目录（{type(exc).__name__}）"
        if binding is None:
            return "failed", "所属目录绑定已移除或停用，无法验证媒体库目录"
        root = binding.library_root
        if os.path.dirname(target) != os.path.abspath(root):
            return "failed", "登记的媒体库目录不是该绑定下的作品目录，拒绝移动"
        for other_key, other in (snapshot.get("items") or {}).items():
            if other_key == key or not isinstance(other, dict):
                continue
            other_dir = other.get("lib_dir")
            if (isinstance(other_dir, str) and other_dir
                    and os.path.normcase(os.path.abspath(other_dir))
                    == os.path.normcase(target)):
                return "shared", ""
        if stat.S_ISLNK(mode.st_mode) or not stat.S_ISDIR(mode.st_mode):
            return "failed", "登记的媒体库路径不是普通作品目录，拒绝移动"
        try:
            validate_path(target, root, include_root=False)
            parent = os.path.dirname(os.path.abspath(root))
            recovery_root = os.path.join(parent, ".raccoonadult-recovery")
            try:
                os.mkdir(recovery_root, 0o700)
            except FileExistsError:
                pass
            recovered_mode = os.lstat(recovery_root)
            if (stat.S_ISLNK(recovered_mode.st_mode)
                    or not stat.S_ISDIR(recovered_mode.st_mode)):
                return "failed", "恢复区不是普通目录，拒绝移动"
            validate_path(recovery_root, parent, include_root=False)
            label = re.sub(r"[^A-Za-z0-9_-]+", "_", str(row.get("code") or ""))[:48]
            label = label or "work"
            destination = os.path.join(
                recovery_root,
                f"{int(self.clock())}-{label}-{uuid.uuid4().hex[:8]}")
            if os.path.lexists(destination):
                return "failed", "恢复区目标名称冲突，未移动媒体库目录"
            os.rename(target, destination)
        except SafetyError as exc:
            return "failed", str(exc)
        except OSError as exc:
            return "failed", f"无法移动媒体库目录到恢复区（{type(exc).__name__}）"
        self._quarantine_path = destination
        return "quarantined", ""

    def _orphan_findings(self, snapshot: Dict[str, Any],
                         compiled: BindingSet) -> List[Tuple[Dict[str, Any], DownloadEntry,
                                                              Optional[Dict[str, Any]]]]:
        """Read-only inventory of library folders not referenced by any row."""
        managed = set()
        for row in (snapshot.get("items") or {}).values():
            if isinstance(row, dict) and isinstance(row.get("lib_dir"), str) \
                    and row["lib_dir"].strip():
                managed.add(os.path.normcase(os.path.abspath(row["lib_dir"])))
        findings = []
        seen_paths = set()
        for binding in compiled.bindings:
            root = binding.library_root
            try:
                if os.path.islink(root) or not os.path.isdir(root):
                    continue
                names = sorted(os.listdir(root))
            except OSError:
                continue
            for name in names:
                if _is_ignored(name):
                    continue
                path = os.path.join(root, name)
                normalized = os.path.normcase(os.path.abspath(path))
                if normalized in managed or normalized in seen_paths:
                    continue
                entry = _scan_library_entry(binding, name)
                if entry is None or not entry.files:
                    continue
                seen_paths.add(normalized)
                videos = [item for item in entry.files
                          if os.path.splitext(item)[1].lower() in VIDEO_EXTS]
                if not videos:
                    continue
                code = entry_code(name)
                recovery = None
                try:
                    manifest = manifest_of(entry)
                except (OSError, EngineError, SafetyError):
                    manifest = ""
                if code and manifest and adult_code_conflict(name) is None:
                    # Read-only metadata preview only.  It never authorizes a
                    # recovered row: a library leftover has no normal scrape
                    # record and must not be counted as a successful job.
                    recovery = recover_movie_nfo(entry.path, code)
                info = {
                    "code": code or name, "name": name, "title": (
                        recovery["title"] if recovery else ""),
                    "binding_id": binding.id, "binding_name": binding.name,
                    "lib_dir": entry.path, "video_count": len(videos),
                    "file_count": len(entry.files),
                    "recoverable": False,
                    "source": recovery["source"] if recovery else "",
                }
                findings.append((info, entry, recovery))
        return findings

    def library_orphans(self) -> Dict[str, Any]:
        """List, but never modify, direct library folders absent from state."""
        snapshot = self.store.snapshot()
        compiled, _errors = self._binding_view()
        findings = self._orphan_findings(snapshot, compiled)
        items = [item[0] for item in findings]
        return {"success": True, "items": items, "total": len(items),
                "recoverable": 0,
                "message": (f"发现 {len(items)} 个未登记的媒体库残留目录"
                            if items else "没有发现未登记的媒体库残留目录")}

    def repair_orphans(self, codes: List[str], action: str, *,
                       _preacquired: bool = False) -> Dict[str, Any]:
        """Explicitly retire an untracked folder without destroying its bytes.

        Disk artifacts are evidence, not a successful scrape.  They are never
        promoted to ``items`` (including the retired ``adopt`` action, which
        now fails with an explanation).  ``quarantine`` moves the folder to
        the same recoverable area used by history deletion.  Other rows and
        files are never touched.
        """
        if action == "adopt":
            return {"success": False, "changed": 0, "items": [],
                    "message": "磁盘产物不能恢复成正常刮削记录；请重新从下载源刮削，或移入恢复区"}
        if action != "quarantine":
            return {"success": False, "changed": 0, "items": [],
                    "message": "action 必须是 quarantine"}
        if (not isinstance(codes, list) or not codes
                or not all(isinstance(code, str) and code.strip() for code in codes)):
            return {"success": False, "changed": 0, "items": [],
                    "message": "codes 必须是非空的孤立目录名称列表"}
        wanted = set(code.strip() for code in codes)
        if not _preacquired and not self._acquire_sync():
            queued = self._queue_action(
                "orphan_repair", codes=list(codes), action=action)
            if queued.get("queued"):
                return {"success": True, "changed": 0, "items": [],
                        "queued": True, "position": queued.get("position", 0),
                        "message": "已加入队列，将在当前整理完成后隔离所选孤立目录"}
            return {"success": False, "changed": 0, "items": [],
                    "message": "正在整理或匹配，请稍后再处理孤立目录"}
        done = []
        problems = []
        try:
            compiled, _errors = self._binding_view()
            findings = self._orphan_findings(self.store.snapshot(), compiled)
            by_code = {info["code"]: (info, entry, recovery)
                       for info, entry, recovery in findings}
            # A folder can repeat across two overlapping roots; refuse an
            # ambiguous repair instead of choosing one root arbitrarily.
            for info, _entry, _recovery in findings:
                if sum(1 for item, _, _ in findings if item["code"] == info["code"]) > 1:
                    by_code.pop(info["code"], None)
            for code in sorted(wanted):
                found = by_code.get(code)
                if not found:
                    problems.append(f"{code}：目录已变化、不存在或目标不唯一")
                    continue
                _info, entry, _recovery = found
                self._quarantine_path = ""
                fake = {"lib_dir": entry.path, "code": code, "name": entry.name}
                status, problem = self._quarantine_destination(
                    {"items": {}}, "__orphan__", fake, entry.binding)
                if status != "quarantined" or problem:
                    problems.append(f"{code}：{problem or '目录未移动'}")
                    continue
                recovery_path = self._quarantine_path

                def commit_quarantine(state):
                    ledger = state.setdefault("quarantine", [])
                    if isinstance(ledger, list):
                        ledger.append({
                            "key": "", "code": code, "name": entry.name,
                            "binding_id": entry.binding.id,
                            "original_path": entry.path,
                            "recovery_path": recovery_path,
                            "reason": "orphan", "at": int(self.clock()),
                        })
                        del ledger[:-200]
                    return True

                self.store.mutate(commit_quarantine)
                done.append({"code": code, "action": "quarantined",
                             "recovery_path": recovery_path})
                self._log(f"{code}：未登记残留目录已移入恢复区（{recovery_path}）", "info")
        finally:
            if not _preacquired:
                self._active.release()
        return {
            "success": bool(done) and not problems,
            "changed": len(done), "items": done,
            "message": ("；".join(problems) if problems else
                         "已隔离未登记残留目录"
                         + f" {len(done)} 个"),
            "problems": problems,
        }

    def delete_orphans(self, codes: List[str], *,
                       _preacquired: bool = False) -> Dict[str, Any]:
        """Permanently delete explicitly selected, untracked library folders.

        The selection is resolved again from the live inventory: only direct
        children of a configured library root which have no state reference,
        contain at least one video, and map unambiguously to a requested code
        are eligible.  ``remove_path`` refuses symlinks and special files.
        Download sources, other library folders and scrape history are never
        modified.  This is irreversible; it never falls back to quarantine.
        """
        if (not isinstance(codes, list) or not codes
                or not all(isinstance(code, str) and code.strip() for code in codes)):
            return {"success": False, "changed": 0, "items": [],
                    "message": "codes 必须是非空的孤立目录名称列表"}
        wanted = set(code.strip() for code in codes)
        if not _preacquired and not self._acquire_sync():
            queued = self._queue_action("orphan_delete", codes=list(codes))
            if queued.get("queued"):
                return {"success": True, "changed": 0, "items": [],
                        "queued": True, "position": queued.get("position", 0),
                        "message": "已加入队列，将在当前整理完成后永久删除所选孤立目录"}
            return {"success": False, "changed": 0, "items": [],
                    "message": "正在整理或匹配，请稍后再处理孤立目录"}
        done = []
        problems = []
        try:
            compiled, _errors = self._binding_view()
            findings = self._orphan_findings(self.store.snapshot(), compiled)
            by_code = {info["code"]: (info, entry, recovery)
                       for info, entry, recovery in findings}
            # Overlapping bindings can expose the same code more than once.
            # Never pick a folder arbitrarily when the target is ambiguous.
            for info, _entry, _recovery in findings:
                if sum(1 for item, _, _ in findings if item["code"] == info["code"]) > 1:
                    by_code.pop(info["code"], None)
            for code in sorted(wanted):
                found = by_code.get(code)
                if not found:
                    problems.append(f"{code}：目录已变化、不存在或目标不唯一")
                    continue
                info, entry, _recovery = found
                try:
                    existed = remove_path(entry.path, entry.binding.library_root)
                except SafetyError as exc:
                    problems.append(f"{code}：{exc}")
                    continue
                except OSError as exc:
                    problems.append(f"{code}：删除失败（{type(exc).__name__}）")
                    continue
                if not existed:
                    problems.append(f"{code}：目录已不存在")
                    continue
                record = {
                    "code": code, "name": entry.name,
                    "binding_id": entry.binding.id, "lib_dir": entry.path,
                    "file_count": info.get("file_count", 0),
                    "reason": "explicit_orphan_delete", "at": int(self.clock()),
                }

                def commit_deletion(state, item=record):
                    ledger = state.get("orphan_deletions")
                    if not isinstance(ledger, list):
                        ledger = []
                        state["orphan_deletions"] = ledger
                    ledger.append(dict(item))
                    del ledger[:-200]
                    return True

                done.append({"code": code, "action": "deleted",
                             "lib_dir": entry.path,
                             "file_count": info.get("file_count", 0)})
                try:
                    self.store.mutate(commit_deletion)
                except Exception as exc:
                    # The filesystem deletion already happened.  Report it
                    # truthfully and do not claim that it was rolled back.
                    problems.append(
                        f"{code}：目录已永久删除，但审计记录写入失败（{type(exc).__name__}）")
                    self.logger.error(f"[浣熊] {code} 永久删除后审计记录写入失败: {exc}")
                    continue
                self._log(
                    f"{code}：未登记残留目录已永久删除（{entry.path}，"
                    f"{info.get('file_count', 0)} 个文件）", "info")
        finally:
            if not _preacquired:
                self._active.release()
        return {
            "success": bool(done) and not problems,
            "changed": len(done), "items": done,
            "message": ("；".join(problems) if problems else
                         f"已永久删除未登记残留目录 {len(done)} 个"),
            "problems": problems,
        }

    def _record(self, entry: DownloadEntry, *, status: str, stage: str = "",
                reason: str = "", code: str = "", meta: Optional[Dict[str, Any]] = None,
                manifest: str = "", lib_dir: str = "", poster: str = "",
                attempts: int = 0, next_retry: float = 0, files: Optional[Dict[str, str]] = None,
                summary_cache_error: str = "",
                extra: Optional[Dict[str, Any]] = None) -> None:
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
                "manifest_revision": MANIFEST_REVISION if manifest
                else int(old.get("manifest_revision") or 0),
                "retry_manifest": manifest if status == "failed" else "",
                "lib_dir": lib_dir or old.get("lib_dir", ""), "poster": poster or old.get("poster", ""),
                "source_is_dir": bool(entry.is_dir),
            }
            if meta is not None:
                row.update({
                    "title": _one_line(meta.get("title"), 200),
                    "providers": _provider_list(meta),
                    "actors": list(meta.get("actors") or []),
                    "tags": list(meta.get("tags") or []),
                    "meta": copy.deepcopy(meta),
                })
                # This scrape already cleaned and (when configured) attempted
                # to translate the synopsis for *any* catalogue source.  Stamp
                # it so the incremental scan maintenance neither ignores a
                # failed attempt nor repeats a translated/Chinese one.  With
                # translation disabled no stamp is written; enabling it later
                # lets the next ordinary scan pick the row up.
                features = normalize_features(self.config)
                if status == "done" and features["translation_mode"] in (
                        "summary", "both"):
                    plot = clean_plot(meta.get("plot") or "")
                    row["summary_enriched_at"] = int(now)
                    if not plot:
                        if summary_cache_error:
                            row["summary_enrich_status"] = "error"
                            row["summary_enrich_error"] = _one_line(
                                summary_cache_error, 180)
                        else:
                            row["summary_enrich_status"] = "no_source"
                    elif needs_translation(plot):
                        row["summary_enrich_status"] = "translation_failed"
                    else:
                        row["summary_enrich_status"] = "translated"
                    if plot or not summary_cache_error:
                        row.pop("summary_enrich_error", None)
            elif old.get("meta") is not None:
                for field in ("title", "providers", "actors", "tags", "meta"):
                    if field in old:
                        row[field] = old[field]
            if files is not None:
                row["files"] = files
            elif isinstance(old.get("files"), dict):
                row["files"] = copy.deepcopy(old["files"])
            # A retry must not erase maintenance state belonging to the same
            # completed delivery.  These fields are not derivable from the
            # download manifest, so preserve them until a successful scrape,
            # cover refresh or explicit artwork reset replaces them.  The
            # cover revision/fingerprint are the maintenance checkpoint: losing
            # them makes the next scan refresh the newly delivered poster,
            # rewriting its source alias and producing a fresh manifest.
            for field in ("library_layout", "cover_refreshed_at", "cover_source",
                          "cover_managed_by", "cover_pipeline_rev",
                          "cover_fingerprint", "refresh_artwork",
                          "summary_enriched_at", "summary_enrich_status",
                          "summary_enrich_error"):
                if field in old and field not in row:
                    row[field] = copy.deepcopy(old[field])
            if extra:
                row.update(copy.deepcopy(extra))
            items[entry.key] = row

        self.store.mutate(mutate)

    def _fail(self, entry: DownloadEntry, stage: str, reason: str, attempts: int,
              *, code: str = "", manifest: str = "", lib_dir: str = "", meta: Optional[Dict[str, Any]] = None) -> None:
        text = f"{stage} {reason}".casefold()
        transient = any(token in text for token in (
            "timeout", "timed out", "超时", "connection", "连接断开",
            "connectionreset", "connectionrefused", "网络异常", "网络或服务",
            "network", "服务暂时", "临时", "限流", "429", "502", "503", "504",
            "disk full", "no space left", "enospc", "稍后自动重试",
        ))
        auto_retry = transient and attempts < 3
        delay = (2.0 if attempts <= 1 else 5.0) if auto_retry else 0.0
        if transient and attempts >= 3:
            reason = f"{reason}（已自动尝试 3 次仍失败）"
        self._record(entry, status="failed", stage=stage, reason=reason, attempts=attempts,
                     next_retry=(self.clock() + delay) if auto_retry else 0, code=code, manifest=manifest,
                     lib_dir=lib_dir, meta=meta,
                     extra={"failure_stage": stage, "failure_reason": _one_line(reason),
                            "auto_retried": max(0, attempts - 1),
                            "retryable": bool(auto_retry),
                            "next_step": ("已安排自动重试" if auto_retry else
                                          "不会自动重试，请核对源或文件后手动重试")})
        self._log(f"{entry.label} 失败（{stage}）：{_one_line(reason)}", "warning")

    @staticmethod
    def _entry_video_rows(entry: DownloadEntry) -> List[Dict[str, Any]]:
        base = entry.path if entry.is_dir else os.path.dirname(entry.path)
        rows: List[Dict[str, Any]] = []
        for path in sorted(entry.files):
            if os.path.splitext(path)[1].lower() not in VIDEO_EXTS:
                continue
            try:
                info = os.lstat(path)
            except OSError:
                continue
            if stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode):
                rows.append({
                    "name": os.path.relpath(path, base).replace(os.sep, "/"),
                    "path": path,
                    "size": int(info.st_size),
                    "identity": (info.st_dev, info.st_ino, int(info.st_size)),
                })
        return rows

    def _ensure_version_layout(self, plan: DestinationPlan, code: str,
                               profile: str = "emby") -> bool:
        """Upgrade a legacy single-file/SxxExx Emby work before appending.

        Emby only groups versions when every video in the movie folder uses
        ``<code> - 版本N`` / ``<code> - 特典N``.  A library created by older
        builds (``<code>.mp4``) is renamed in place, together with its sidecar
        and artwork files, and every completed state row is rebound to the new
        relative paths.  The operation is preflighted and idempotent; a
        conflicting target aborts before anything is moved.
        """
        # Only Emby needs the movie-version layout.  Other profiles keep
        # their established episode naming and are handled by plan offsets.
        if profile != "emby":
            return True
        return self._ensure_emby_version_layout(plan, code)

    @staticmethod
    def _plan_is_already_delivered(plan: DestinationPlan) -> bool:
        """Return True when every planned file is already the same inode.

        A retry or artwork-only reprocess of an existing delivery adds no new
        version.  Such runs must not trigger the legacy-to-multi-version
        layout migration, otherwise a single-file work is renamed to
        ``<code> - 版本1`` merely because its cover is being refreshed.
        """
        if not plan.dest_rels:
            return False
        for source, rel in plan.dest_rels.items():
            try:
                if not os.path.samefile(
                        source, os.path.join(plan.lib_dir, rel)):
                    return False
            except OSError:
                return False
        return True

    def _ensure_emby_version_layout(self, plan: DestinationPlan, code: str) -> bool:
        lib_dir = plan.lib_dir
        if not os.path.isdir(lib_dir):
            return True
        profile = "emby"
        videos = _library_videos(lib_dir)
        legacy: List[Tuple[str, str, str, Tuple[str, int]]] = []
        occupied_main = occupied_special = 0
        for path, _size in videos:
            stem = os.path.splitext(os.path.basename(path))[0]
            ext = os.path.splitext(path)[1]
            part = _version_stem_parts(stem, code)
            if part is None:
                continue
            parsed = parse_episode_stem(stem)
            is_legacy = stem == code or bool(parsed and parsed[0] == code)
            if is_legacy:
                legacy.append((path, stem, ext, part))
            elif part[0] == "special":
                occupied_special = max(occupied_special, part[1])
            else:
                occupied_main = max(occupied_main, part[1])
        if not legacy:
            return True
        legacy.sort(key=lambda item: (
            item[3][0] != "main", item[3][1],
            os.path.basename(item[0])))
        renames: List[Tuple[str, str]] = []
        old_to_new: Dict[str, str] = {}
        next_main, next_special = occupied_main, occupied_special
        for path, old_stem, ext, part in legacy:
            kind, _number = part
            if kind == "special":
                next_special += 1
                label = f"特典{next_special}"
                new_stem = version_stem_name(code, label)
                target_dir = lib_dir
            else:
                next_main += 1
                label = f"版本{next_main}"
                new_stem = version_stem_name(code, label)
                target_dir = (os.path.join(lib_dir, "extras")
                              if next_main > MAX_EMBY_VERSIONS else lib_dir)
            new_path = os.path.join(target_dir, new_stem + ext)
            if os.path.lexists(new_path) and not os.path.samefile(path, new_path):
                self._log(f"{code}：多版本迁移目标已存在不同文件 "
                          f"{os.path.relpath(new_path, lib_dir)}，已跳过", "warning")
                return False
            old_rel = os.path.relpath(path, lib_dir).replace(os.sep, "/")
            new_rel = os.path.relpath(new_path, lib_dir).replace(os.sep, "/")
            old_to_new[old_rel] = new_rel
            renames.append((path, new_path))
            # Move the per-version sidecars and artwork with the video.
            for suffix in (".nfo", "-poster.jpg", "-fanart.jpg", "-thumb.jpg",
                           "-thumb.png"):
                old_extra = os.path.join(os.path.dirname(path), old_stem + suffix)
                new_extra = os.path.join(target_dir, new_stem + suffix)
                if not os.path.lexists(old_extra):
                    continue
                if os.path.lexists(new_extra) and not os.path.samefile(
                        old_extra, new_extra):
                    self._log(f"{code}：多版本迁移目标已存在不同文件 "
                              f"{os.path.relpath(new_extra, lib_dir)}，已跳过", "warning")
                    return False
                old_to_new[os.path.relpath(old_extra, lib_dir).replace(os.sep, "/")] = \
                    os.path.relpath(new_extra, lib_dir).replace(os.sep, "/")
                renames.append((old_extra, new_extra))
        for old, new in renames:
            if os.path.lexists(new) and os.path.samefile(old, new):
                continue
            try:
                os.makedirs(os.path.dirname(new), exist_ok=True)
                os.rename(old, new)
            except OSError as exc:
                self._log(f"{code}：多版本迁移失败（{type(exc).__name__}），"
                          "状态保留，下次扫描会继续", "warning")
                return False
        if old_to_new:
            target = os.path.normcase(os.path.abspath(lib_dir))

            def commit(state):
                for row in (state.get("items") or {}).values():
                    if not isinstance(row, dict) or row.get("status") != "done":
                        continue
                    row_dir = row.get("lib_dir")
                    if not isinstance(row_dir, str) or \
                            os.path.normcase(os.path.abspath(row_dir)) != target:
                        continue
                    files = row.get("files")
                    if isinstance(files, dict):
                        for source, relative in list(files.items()):
                            if not isinstance(relative, str):
                                continue
                            normal = os.path.normpath(relative).replace(os.sep, "/")
                            if normal in old_to_new:
                                files[source] = old_to_new[normal]
                    row["library_layout"] = "emby_multi_version_v1"
            self.store.mutate(commit)
        return True

    def _existing_plan_for_entry(self, entry: DownloadEntry, code: str
                                 ) -> Optional[DestinationPlan]:
        """If every incoming video is already linked, reuse its version names."""
        lib_dir = os.path.join(entry.binding.library_root, code)
        existing: Dict[Tuple[int, int, int], str] = {}
        for path, size in _library_videos(lib_dir):
            try:
                info = os.lstat(path)
            except OSError:
                continue
            existing[(info.st_dev, info.st_ino, int(info.st_size))] = \
                os.path.relpath(path, lib_dir)
        incoming = self._entry_video_rows(entry)
        if not incoming or not all(row["identity"] in existing for row in incoming):
            return None
        base = plan_destination(entry.binding, entry, code)
        base_videos = [source for source in base.dest_rels
                       if os.path.splitext(source)[1].lower() in VIDEO_EXTS]
        new_stems: Dict[str, str] = {}
        for source in base_videos:
            row = next(item for item in incoming if item["path"] == source)
            new_stems[source] = os.path.splitext(existing[row["identity"]])[0]
        dest_rels: Dict[str, str] = {}
        for source, relative in base.dest_rels.items():
            if source in new_stems:
                ext = os.path.splitext(source)[1]
                dest_rels[source] = new_stems[source] + ext
                continue
            new_relative = relative
            for video in base_videos:
                base_stem = os.path.splitext(base.dest_rels[video])[0]
                if relative == base.dest_rels[video] or relative.startswith(
                        base_stem + ".") or relative.startswith(base_stem + "-"):
                    new_relative = new_stems[video] + relative[len(base_stem):]
                    break
            dest_rels[source] = new_relative
        stems = tuple(new_stems[source] for source in base_videos)
        episode_map = None
        if base.episode_map:
            episode_map = {}
            for stem, value in base.episode_map.items():
                for video in base_videos:
                    if stem == os.path.splitext(base.dest_rels[video])[0]:
                        episode_map[new_stems[video]] = value
                        break
        return DestinationPlan(lib_dir=lib_dir, dest_rels=dest_rels,
                               stems=stems, episode_map=episode_map,
                               first_source=base.first_source)

    def _plan_for_entry(self, entry: DownloadEntry, code: str) -> DestinationPlan:
        existing = self._existing_plan_for_entry(entry, code)
        if existing is not None:
            return existing
        lib_dir = os.path.join(entry.binding.library_root, code)
        profile = entry.binding.media_profile
        offsets = _library_version_offsets(lib_dir, code, profile)
        force_episodes = profile != "emby" and bool(offsets[0] or offsets[1])
        return plan_destination(entry.binding, entry, code,
                                version_offsets=offsets,
                                force_episodes=force_episodes)

    def _build_choice(self, entry: DownloadEntry, code: str,
                      items: Dict[str, Any], peers: List[DownloadEntry]
                      ) -> Tuple[Optional[Dict[str, Any]], Optional[DestinationPlan], str]:
        """Describe an ambiguous same-code delivery without choosing for the user."""
        try:
            plan = plan_destination(entry.binding, entry, code)
        except Exception:
            return None, None, ""
        target = os.path.abspath(plan.lib_dir)
        target_key = os.path.normcase(target)
        incoming = self._entry_video_rows(entry)
        if not incoming:
            return None, plan, ""
        existing_rows = []
        for key, row in items.items():
            if not isinstance(row, dict) or row.get("status") != "done":
                continue
            if str(row.get("code") or "") != code:
                continue
            lib_dir = row.get("lib_dir")
            if not isinstance(lib_dir, str) or not lib_dir:
                continue
            if os.path.normcase(os.path.abspath(lib_dir)) == target_key:
                existing_rows.append((key, row))
        existing: List[Dict[str, Any]] = []
        for path, size in _library_videos(target):
            existing.append({"name": os.path.basename(path), "path": path, "size": size})
        active_peers = [peer for peer in peers if peer.key != entry.key]
        foreign_rows = [(key, row) for key, row in existing_rows if key != entry.key]
        # A download folder may contain several videos of the same release.
        # Appending them as versions 1..N is the normal multi-version import.
        # Existing library files without any recorded source, or files from
        # this very download folder, are not a source conflict.  Only another
        # active download source or a done row from a different source key
        # creates the explicit use_source/keep_library choice.
        if not active_peers and not foreign_rows:
            return None, plan, ""
        options: List[Dict[str, str]] = [{
            "value": "use_source",
            "label": "使用此下载源替换媒体库",
            "description": "把当前媒体库文件夹整个移到回收文件夹，再按这里的下载文件重新整理；下载的原视频不会被删除。",
        }]
        if existing:
            options.append({
                "value": "keep_library",
                "label": "保留媒体库现有版本（跳过此下载）",
                "description": "不修改媒体库现有文件，将本条下载标记为已跳过。",
            })
        incoming_sizes = "、".join(f"{row['name']}（{row['size']} 字节）" for row in incoming)
        if active_peers and not foreign_rows:
            peer_names = "、".join(peer.name for peer in active_peers)
            reason = (f"番号 {code} 同时发现多个下载源（{entry.name}、{peer_names}），"
                      f"当前下载源视频为：{incoming_sizes}。文件大小可能不同，"
                      "无法自动判断应使用哪一个，请选择要使用此下载源或保留其他来源。")
        elif existing:
            existing_sizes = "、".join(f"{row['name']}（{row['size']} 字节）" for row in existing)
            reason = (f"番号 {code} 的媒体库已有视频：{existing_sizes}；"
                      f"新下载源为：{incoming_sizes}。文件大小或文件身份不同，"
                      "无法自动判断应保留哪一个，请选择“使用此下载源替换媒体库”或“保留媒体库现有版本”。")
        else:
            peer_names = "、".join(peer.name for peer in active_peers)
            reason = (f"番号 {code} 同时发现多个下载源（{entry.name}、{peer_names}），"
                      f"当前下载源视频为：{incoming_sizes}。文件大小可能不同，"
                      "无法自动判断应使用哪一个，请选择要使用此下载源或保留其他来源。")
        choice = {
            "code": code,
            "lib_dir": target,
            "reason": reason,
            "incoming": [{key: row[key] for key in ("name", "path", "size")}
                         for row in incoming],
            "existing": existing,
            "existing_keys": [key for key, _row in existing_rows],
            "peers": [{"key": peer.key, "name": peer.name,
                       "videos": [{key: row[key] for key in ("name", "size")}
                                  for row in self._entry_video_rows(peer)]}
                      for peer in active_peers],
            "options": options,
        }
        return choice, plan, reason

    def _mark_choice(self, entry: DownloadEntry, manifest: str, code: str,
                     choice: Dict[str, Any], reason: str) -> None:
        self._record(entry, status="choice_required", stage="等待选择",
                     reason=reason, code=code, manifest=manifest,
                     extra={"choice": choice})

    def choose(self, key: str, action: str,
               _preacquired: bool = False) -> Dict[str, Any]:
        """Persist a user's explicit choice for an ambiguous same-code delivery."""
        result = {"success": False, "saved": False, "started": False, "message": ""}
        if not isinstance(key, str) or not key:
            result["message"] = "缺少要处理的刮削记录"
            return result
        if action not in ("use_source", "keep_library"):
            result["message"] = "不支持的处理方式，请选择使用下载源或保留媒体库现有版本"
            return result
        if not self.config.get("enabled"):
            result["message"] = "插件未启用"
            return result
        problem = self._config_problem()
        if problem:
            result["message"] = problem
            return result
        if not _preacquired and not self._acquire_sync():
            queued = self._queue_action("choose", key=key, action=action)
            if queued.get("queued"):
                result.update({"success": True, "queued": True,
                               "message": "已加入待处理队列，当前任务结束后自动按选择处理"})
            else:
                result["message"] = "插件配置正在重新加载，请稍后重试"
            return result
        try:
            snapshot = self.store.snapshot()
            row = (snapshot.get("items") or {}).get(key)
            if not isinstance(row, dict):
                result["message"] = "刮削记录不存在，可能已被删除"
                return result
            if row.get("status") != "choice_required":
                result["message"] = "该记录当前不在等待选择状态，请刷新后重试"
                return result
            choice = row.get("choice") if isinstance(row.get("choice"), dict) else {}
            allowed = {item.get("value") for item in choice.get("options") or []
                       if isinstance(item, dict)}
            if action not in allowed:
                result["message"] = "该处理方式当前不可用，请刷新后重试"
                return result
            if action == "keep_library":
                lib_dir = choice.get("lib_dir") or row.get("lib_dir")
                if not isinstance(lib_dir, str) or not _library_videos(lib_dir):
                    result["message"] = "媒体库现有视频已不存在，不能再保留，请刷新后选择使用下载源"
                    return result
            decision = {
                "action": action,
                "manifest": str(row.get("manifest") or ""),
                "code": str(row.get("code") or ""),
                "at": int(self.clock()),
            }

            def commit(state):
                items = state.setdefault("items", {})
                current = items.get(key)
                if not isinstance(current, dict) or current.get("status") != "choice_required":
                    return False
                if str(current.get("manifest") or "") != decision["manifest"]:
                    return False
                current["decision"] = decision
                current["stage"] = "已选择，等待处理"
                current["reason"] = (
                    "已选择：使用此下载源替换媒体库，旧目录将移至恢复区"
                    if action == "use_source"
                    else "已选择：保留媒体库现有版本，跳过此下载"
                )
                current["updated_at"] = int(self.clock())
                return True

            if not self.store.mutate(commit):
                result["message"] = "记录已变化，请刷新后重新选择"
                return result
            result["saved"] = True
        finally:
            if not _preacquired:
                self._active.release()
        if _preacquired:
            result["success"] = True
            result["started"] = False
            result["message"] = "已保存选择，将在当前队列操作完成后继续处理"
            return result
        started = self.start_run()
        result["success"] = True
        result["started"] = bool(started.get("started"))
        result["message"] = (
            "已保存选择，正在按选择处理"
            if result["started"]
            else "已保存选择，但后台任务当前无法启动；下次扫描将按选择处理"
        )
        return result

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
                    manual_token=self.config.get("javdb_token") or None,
                    on_token_obtained=self._javdb_token_callback)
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
        # MetaTube is primary whenever it is enabled and ready. JavDB and
        # ThePornDB are backup catalogue checks only when MetaTube misses,
        # fails, or is disabled. ThePornDB also owns western filename lookup.
        return [name for name in ("metatube", "javdb", "tpdb")
                if self._source_ready(name)]

    @staticmethod
    def _source_error(source: str, exc: Exception) -> str:
        label = {"javdb": "JavDB", "metatube": "MetaTube",
                 "tpdb": "ThePornDB"}.get(source, source)
        if isinstance(exc, MetatubeAuthError):
            return exc.user_message()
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
                 _acquired: bool = False,
                 only_keys: Optional[Iterable[str]] = None) -> Dict[str, Any]:
        if not _acquired:
            if self._begin_task("scan") is None:
                return {"busy": True, "message": "已有整理任务正在进行"}
        try:
            started = self.clock()
            return self._run_locked(
                force=force, limit=limit, started=started,
                only_keys=only_keys,
            )
        finally:
            # A threaded scan owns its lock until _worker_main has logged the
            # exception and finished its final state save.  Synchronous
            # callers (including maintenance's _acquired reuse) end here.
            if not _acquired:
                self._end_task()

    def prepare_canonical_asset_normalization(self) -> None:
        """Queue the one-time v1 artwork/NFO normalization without touching tests' fresh states."""
        snapshot = self.store.snapshot()
        if "canonical_asset_revision" in snapshot:
            return

        def mutate(state):
            if "canonical_asset_revision" not in state:
                state["canonical_asset_revision"] = 0
            return True

        self.store.mutate(mutate)

    def _actor_profiles_for_meta(self, meta):
        """Fetch (or reuse) actress profiles for the actors on one work."""
        if not isinstance(meta, dict):
            return {}
        profiles = {}
        for actor in meta.get("actors") or []:
            if self._stop.is_set():
                break
            if not isinstance(actor, str) or not actor.strip():
                continue
            try:
                profile = self._actor_profiles.get(actor)
            except Exception as exc:
                self._log(f"{actor} 女优资料读取失败：{type(exc).__name__}", "warning")
                continue
            if isinstance(profile, dict):
                profiles[actor] = profile
        return profiles

    def _sync_actor_profiles(self, meta, profiles=None):
        """Best-effort sync to existing, exactly-named Emby Person entries.

        This is deliberately independent from work success: an unavailable
        Wiki/Emby person never changes a movie's state or its files.
        """
        profiles = profiles if isinstance(profiles, dict) else self._actor_profiles_for_meta(meta)
        if not profiles:
            return {"updated": 0, "skipped": 0, "failed": 0}
        totals = {"updated": 0, "skipped": 0, "failed": 0}
        try:
            from app.sdk.services import MediaServerHelper
            services = MediaServerHelper().get_services(type_filter="emby") or {}
        except Exception as exc:
            self._log(f"女优资料同步跳过：无法读取 Emby 服务（{type(exc).__name__}）", "warning")
            return totals
        for service in services.values():
            connection = emby_service_connection(service)
            if not connection:
                continue
            result = sync_actor_profiles(
                connection["host"], connection["apikey"], connection["username"], profiles)
            for field in totals:
                totals[field] += int(result.get(field) or 0)
        if any(totals.values()):
            self._log(
                f"女优资料同步到 Emby：更新 {totals['updated']}，"
                f"跳过/未匹配 {totals['skipped']}，失败 {totals['failed']}")
        return totals

    def normalize_existing_assets(self, compiled) -> int:
        """One-time rewrite/cleanup for previously delivered adult records.

        Only paths recorded by this plugin are touched.  Each record keeps its
        video; its stored metadata is rewritten in the single canonical shape
        and artwork is consolidated before legacy aliases are removed.
        """
        snapshot = self.store.snapshot()
        if snapshot.get("canonical_asset_revision") == 2:
            return 0
        changed = 0
        for key, row in (snapshot.get("items") or {}).items():
            if not isinstance(row, dict) or row.get("status") != "done":
                continue
            binding = self._binding_for_row(compiled, row)
            lib_dir = row.get("lib_dir")
            files = row.get("files")
            if binding is None or not isinstance(lib_dir, str) or not isinstance(files, dict):
                continue
            try:
                if not os.path.isabs(lib_dir):
                    continue
                root = os.path.realpath(binding.library_root)
                actual = os.path.realpath(lib_dir)
                if os.path.commonpath([root, actual]) != root:
                    continue
                stems = []
                for rel in files.values():
                    normal = _safe_relative_file(rel)
                    if normal and os.path.splitext(normal)[1].lower() in VIDEO_EXTS:
                        stem = os.path.join(actual, os.path.splitext(normal)[0])
                        if stem not in stems:
                            stems.append(stem)
                if not stems:
                    continue
                primary = artwork.primary_version_stem(stems)
                if primary in stems:
                    stems = [primary] + [stem for stem in stems if stem != primary]
                meta = row.get("meta") if isinstance(row.get("meta"), dict) else None
                code = str(row.get("code") or "")
                profiles = self._actor_profiles_for_meta(meta) if meta else {}
                if meta and meta.get("title") and code:
                    try:
                        thumbs = artwork.actor_thumbs(
                            self.requester, meta, actual, root, profiles=profiles)
                    except Exception:
                        thumbs = {}
                    artwork.write_metadata_files(
                        actual, stems, meta, code, thumbs,
                        root=root, profile="emby", episode_map=None)
                else:
                    canonicalize_work_assets(actual, stems, root)
                if profiles:
                    self._sync_actor_profiles(meta, profiles)
                changed += 1
            except Exception as exc:
                self._log(f"{row.get('name') or key} 历史文件规范整理失败：{type(exc).__name__}", "warning")
        def mark(state):
            state["canonical_asset_revision"] = 2
            return True
        self.store.mutate(mark)
        if changed:
            self._log(f"历史刮削文件已按新规范整理 {changed} 条，媒体库视频未改动")
        return changed

    def _run_locked(self, *, force: bool, limit: Optional[int], started: float,
                    only_keys: Optional[Iterable[str]] = None) -> Dict[str, Any]:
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
        try:
            migrated_versions = self._migrate_emby_versions(compiled)
        except Exception as exc:
            migrated_versions = 0
            self._log(f"旧多集目录升级中止（{type(exc).__name__}），下次扫描将继续",
                      "warning")
        try:
            repaired_artwork = self._repair_emby_folder_artwork(compiled)
        except Exception as exc:
            repaired_artwork = 0
            self._log(f"多版本封面别名修复中止（{type(exc).__name__}），下次扫描将继续",
                      "warning")
        try:
            normalized_assets = self.normalize_existing_assets(compiled)
        except Exception as exc:
            normalized_assets = 0
            self._log(f"历史文件规范整理中止（{type(exc).__name__}）", "warning")
        entries: List[DownloadEntry] = []
        scanned_binding_ids: List[str] = []
        incomplete_binding_ids: List[str] = []
        for binding in compiled.bindings:
            found, problems = discover_downloads(binding)
            entries.extend(found)
            if problems:
                incomplete_binding_ids.append(binding.id)
            else:
                scanned_binding_ids.append(binding.id)
            for item in problems:
                self._log(item, "warning")
        snapshot = self.store.snapshot()
        items = snapshot.get("items", {})
        now = self.clock()
        manifest_by_key: Dict[str, str] = {}
        migrated_manifests: Dict[str, Tuple[str, str]] = {}
        for entry in entries:
            try:
                manifest_by_key[entry.key] = manifest_of(entry)
            except Exception as exc:
                self._log(f"{entry.label} 无法计算清单：{_one_line(exc)}", "warning")
        active: Dict[str, Tuple[DownloadEntry, str, Dict[str, Any]]] = {}
        for entry in entries:
            manifest = manifest_by_key.get(entry.key)
            if manifest is None:
                continue
            old = items.get(entry.key) or {}
            old_status = old.get("status")
            try:
                stored_revision = int(old.get("manifest_revision") or 0)
            except (TypeError, ValueError):
                stored_revision = 0
            if old.get("manifest") == manifest and old_status in (
                    "done", "unsupported", "skipped"):
                if old_status == "done" and stored_revision < MANIFEST_REVISION:
                    migrated_manifests[entry.key] = (manifest, manifest)
                if old_status == "done" and isinstance(old.get("files"), dict):
                    binding = next((item for item in compiled.bindings
                                    if item.id == old.get("binding_id")), None)
                    if binding is not None and old.get("lib_dir") and old.get("code"):
                        try:
                            self._remove_orphan_version_copies(
                                binding, str(old["lib_dir"]), str(old["code"]),
                                old["files"].values())
                        except Exception as exc:
                            self._log(
                                f"{entry.label}：重复版本清理中止（{type(exc).__name__}），下次扫描将继续",
                                "warning")
                continue
            # 旧版本的完成清单还把插件维护的封面、源 NFO 算进身份，或没有
            # 清单版本。内容清单失配，但实际交付内容与媒体库仍是同一硬链接
            # 时，说明作品没有变化，只是历史清单需要迁移；绝不能让这些旧片
            # 挤占新增文件的名额或触发整库重复刮削。视频被替换（不同 inode）
            # 时检查失败，仍会进入正常变更流程，不会借迁移吞掉新下载。
            if old_status == "done" and stored_revision < MANIFEST_REVISION \
                    and delivered_links_intact(entry, old):
                migrated_manifests[entry.key] = (str(old.get("manifest") or ""), manifest)
                continue
            # Stored failed rows belong to an older manifest unless retry_manifest matches.
            if not force and old_status == "failed" and old.get("retry_manifest") == manifest:
                # ``retryable`` is set by _fail.  Explicit misses and bad paths
                # stay failed until the user presses retry or the download changes.
                if not old.get("retryable", False) or float(old.get("next_retry") or 0) > now:
                    continue
            if old_status == "choice_required" and old.get("manifest") == manifest:
                decision = old.get("decision") if isinstance(old.get("decision"), dict) else {}
                if decision.get("manifest") == manifest and decision.get("action") == "keep_library":
                    self._record(entry, status="skipped", stage="已跳过",
                                 reason="已选择保留媒体库现有版本，跳过此下载源",
                                 code=str(old.get("code") or ""), manifest=manifest,
                                 extra={"decision": decision})
                    continue
            active[entry.key] = (entry, manifest, old)

        if migrated_manifests:
            def commit_manifests(state):
                stored = state.setdefault("items", {})
                for key, (previous, current) in migrated_manifests.items():
                    row = stored.get(key)
                    if isinstance(row, dict) and row.get("status") == "done" \
                            and str(row.get("manifest") or "") == previous:
                        row["manifest"] = current
                        row["manifest_revision"] = MANIFEST_REVISION
            self.store.mutate(commit_manifests)

        # A same download folder may contain several videos and they are
        # appended as versions 1..N.  Only different download sources that
        # resolve to the same library work folder require an explicit choice.
        # Rows with an already accepted use_source decision retain their
        # replace behaviour.
        peer_groups: Dict[Tuple[str, str], List[DownloadEntry]] = {}
        known_groups: Dict[str, Tuple[str, str]] = {}
        for key, (entry, _manifest, _old) in active.items():
            try:
                group_code = code_for_entry(entry)
                group_lib = os.path.abspath(
                    plan_destination(entry.binding, entry, group_code).lib_dir)
            except Exception:
                # ThePornDB derives its synthetic code after metadata lookup.
                continue
            group_key = (os.path.normcase(group_lib), group_code)
            known_groups[key] = group_key
            peer_groups.setdefault(group_key, []).append(entry)

        wanted = set(only_keys) if only_keys is not None else None
        todo = []
        waiting = 0
        for key, (entry, manifest, old) in active.items():
            if wanted is not None and key not in wanted:
                continue
            try:
                code = code_for_entry(entry)
            except Exception:
                # ThePornDB derives its synthetic code after metadata lookup;
                # its conflict check runs again once the code is known.
                todo.append((entry, manifest, old))
                continue
            decision = old.get("decision") if isinstance(old.get("decision"), dict) else {}
            if old.get("status") == "choice_required" \
                    and decision.get("manifest") == manifest \
                    and decision.get("action") == "use_source":
                todo.append((entry, manifest, old))
                continue
            group_key = known_groups.get(key)
            if group_key is not None:
                choice, _plan, reason = self._build_choice(
                    entry, code, items, peer_groups.get(group_key, []))
                if choice is not None:
                    self._mark_choice(entry, manifest, code, choice, reason)
                    waiting += 1
                    continue
            todo.append((entry, manifest, old))
        def _scan_order(item):
            entry, manifest, old = item
            # 新文件优先于待重试和历史条目，避免历史积压把刚下载的文件
            # 永远挡在每轮 run_limit 的窗口之外。
            if not old.get("manifest") or old.get("status") == "pending":
                priority = 0
            elif old.get("retry_manifest") == manifest \
                    or old.get("status") == "choice_required":
                priority = 1
            else:
                priority = 2
            retry_at = float(old.get("next_retry") or 0) \
                if old.get("retry_manifest") == manifest else 0
            return (priority, retry_at, entry.key)

        todo.sort(key=_scan_order)
        max_items = self.config["run_limit"] if limit is None else max(
            MIN_RUN_LIMIT, min(int(limit), MAX_RUN_LIMIT))
        batch = todo[:max_items]
        summary = {"processed": 0, "done": 0, "failed": 0, "unsupported": 0,
                   "not_found": 0, "scanned": len(entries), "busy": False,
                   "waiting": waiting,
                   "migrated_versions": migrated_versions,
                   "repaired_artwork": repaired_artwork,
                   "normalized_assets": normalized_assets,
                   "scanned_binding_ids": scanned_binding_ids,
                   "incomplete_binding_ids": incomplete_binding_ids}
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
                try:
                    group_lib = os.path.abspath(
                        plan_destination(entry.binding, entry, code).lib_dir)
                    group_key = (os.path.normcase(group_lib), code)
                    choice, _plan, reason = self._build_choice(
                        entry, code, items, peer_groups.get(group_key, []))
                    if choice is not None:
                        self._mark_choice(entry, manifest, code, choice, reason)
                        summary["waiting"] += 1
                        continue
                except Exception:
                    # A plan error is handled by the normal delivery failure
                    # path below; it must not hide an actual source conflict.
                    pass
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
                        reason = (exc.user_message() if isinstance(exc, MetatubeAuthError)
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
            plan = None
            summary_diagnostics = {}
            try:
                meta = self._prepare_meta(meta, entry, code,
                                          diagnostics=summary_diagnostics)
                plan = plan_destination(entry.binding, entry, code)
                if manifest_of(entry) != manifest:
                    raise EngineError("刮削期间下载内容发生变化，已放弃本次整理")
            except Exception as exc:
                summary["failed"] += 1
                self._fail(entry, "整理入库", str(exc) if isinstance(exc, EngineError) else
                           f"{type(exc).__name__}: {_one_line(exc)}", attempts,
                           code=code, manifest=manifest, meta=meta,
                           lib_dir=plan.lib_dir if plan is not None else "")
                continue
            with self._delivery_commit() as commit:
                if not commit:
                    break
                decision = old.get("decision") if isinstance(old.get("decision"), dict) else {}
                replace_library = (
                    old.get("status") == "choice_required"
                    and decision.get("manifest") == manifest
                    and decision.get("action") == "use_source"
                )
                if replace_library:
                    target = os.path.abspath(plan.lib_dir)
                    source_base = os.path.abspath(
                        entry.path if entry.is_dir else os.path.dirname(entry.path))
                    if source_base == target or source_base.startswith(target + os.sep):
                        summary["failed"] += 1
                        self._fail(entry, "替换媒体库",
                                   "下载源位于媒体库作品目录内，不能将整个作品目录移入恢复区",
                                   attempts, code=code, manifest=manifest, meta=meta,
                                   lib_dir=plan.lib_dir)
                        continue
                    compiled_binding = next(
                        (item for item in compiled.bindings
                         if item.id == entry.binding.id), None)
                    status, problem = self._quarantine_destination(
                        snapshot, entry.key,
                        {"lib_dir": plan.lib_dir, "code": code},
                        compiled_binding)
                    if status == "failed":
                        summary["failed"] += 1
                        self._fail(entry, "替换媒体库",
                                   problem or "无法将旧作品目录移入恢复区",
                                   attempts, code=code, manifest=manifest, meta=meta,
                                   lib_dir=plan.lib_dir)
                        continue
                try:
                    reuse_existing = self._plan_is_already_delivered(plan)
                    if not reuse_existing:
                        if not self._ensure_version_layout(
                                plan, code, entry.binding.media_profile):
                            raise EngineError("旧版作品目录无法安全升级为多版本布局")
                        plan = self._plan_for_entry(entry, code)
                except Exception as exc:
                    summary["failed"] += 1
                    self._fail(entry, "整理入库",
                               str(exc) if isinstance(exc, EngineError) else
                               f"{type(exc).__name__}: {_one_line(exc)}",
                               attempts, code=code, manifest=manifest, meta=meta,
                               lib_dir=plan.lib_dir)
                    continue
                try:
                    poster = self._deliver(
                        entry, plan, code, meta, attempts, manifest,
                        owned_rels=old.get("files") or {},
                        refresh_artwork=bool(old.get("refresh_artwork")))
                except Exception as exc:
                    summary["failed"] += 1
                    self._fail(entry, "整理入库", str(exc) if isinstance(exc, EngineError) else
                               f"{type(exc).__name__}: {_one_line(exc)}", attempts,
                               code=code, manifest=manifest, meta=meta,
                               lib_dir=plan.lib_dir)
                    continue
                summary["done"] += 1
                rel_files = {os.path.relpath(src, entry.path if entry.is_dir else os.path.dirname(entry.path)):
                             rel for src, rel in plan.dest_rels.items()}
                cover_extra: Dict[str, Any] = _cover_record_fields(
                    poster, plan.lib_dir, plan.stems)
                cover_extra.update(self._delivered_stats(plan))
                cover_extra["refresh_artwork"] = False
                if entry.binding.media_profile == "emby":
                    cover_extra["library_layout"] = "emby_multi_version_v1"
                self._record(entry, status="done", stage="完成", code=code, meta=meta, manifest=manifest,
                             lib_dir=plan.lib_dir, poster=poster or "", attempts=0,
                             files=rel_files, summary_cache_error=summary_diagnostics.get(
                                 "summary_cache_error", ""), extra=cover_extra)
                self._log(f"{entry.label} → {code}：已入库，标题《{_one_line(meta.get('title'), 80)}》"
                          + (f"，海报 {poster}" if poster else ""))

        # 旧版本封面（含被误标成 primary 的抽帧）分批替换为官方成品图。
        # 每批逐张落盘，失败记录冷却；下一轮先处理未修复的作品；
        # 已修复条目不再重复请求，也不阻塞本轮的摘要维护。
        cover_maintained = {"attempted": 0, "updated": 0, "failed": 0}
        if not self._stop.is_set() and not abort:
            try:
                cover_maintained = self.refresh_covers(
                    limit=COVER_REPAIR_BATCH_SIZE, _acquired=True, _automatic=True)
            except Exception as exc:
                self._log(f"自动修复旧封面中止（{type(exc).__name__}），下次扫描将继续",
                          "warning")

        # Complete synopsis maintenance is part of the normal scheduled scan,
        # not a separate manual operation.  We still hold ``_active`` here;
        # refresh_summaries reuses it and processes at most one row which
        # actually needs provider work.  A translation failure is recorded on
        # the row and cooled down, and must never roll back a completed link.
        maintained = {"attempted": 0, "updated": 0, "failed": 0, "skipped": 0}
        if not self._stop.is_set() and not abort:
            try:
                maintained = self.refresh_summaries(
                    limit=1, _acquired=True, _automatic=True)
            except Exception as exc:
                self._log(f"自动补全简介中止（{type(exc).__name__}），下次扫描将继续",
                          "warning")

        finished = self.clock()

        def commit(state):
            run = {"started_at": int(started), "finished_at": int(finished),
                   "force": bool(force), **summary, "todo": len(todo),
                   "aborted": bool(self._stop.is_set() or abort),
                   "summary_attempted": int(maintained.get("attempted") or 0),
                   "summary_updated": int(maintained.get("updated") or 0),
                   "summary_failed": int(maintained.get("failed") or 0),
                   "summary_skipped": int(maintained.get("skipped") or 0),
                   "cover_attempted": int(cover_maintained.get("attempted") or 0),
                   "cover_updated": int(cover_maintained.get("updated") or 0),
                   "cover_failed": int(cover_maintained.get("failed") or 0)}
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

    def _migrate_emby_versions(self, compiled) -> int:
        """Upgrade completed SKU/multi-disc works from old SxxExx to versions.

        Earlier builds wrote every multi-video download as an Emby TV show.
        That makes the discs/episodes appear in a separate series instead of
        as versions of one movie.  This in-place migration only renames
        files inside catalogued, currently configured Emby work folders,
        rebuilds the NFOs as movie metadata, rebinds folder artwork to the
        first real version, and finally commits the new ``files`` mapping.

        It is idempotent and crash-resumable: a later scan recomputes the
        same mapping; files already renamed to their target or still
        present as hard links are accepted.  A conflicting file aborts that
        work before any rename, leaving its library files and state intact.
        """
        compiled_bindings = {
            binding.id: binding for binding in compiled.bindings
            if binding.media_profile == "emby"
        }
        if not compiled_bindings:
            return 0
        snapshot = self.store.snapshot()
        updates: Dict[str, Dict[str, Any]] = {}
        for key, row in (snapshot.get("items") or {}).items():
            if not isinstance(row, dict) or row.get("status") != "done":
                continue
            binding = compiled_bindings.get(row.get("binding_id"))
            if binding is None:
                continue
            lib_dir = row.get("lib_dir")
            files = row.get("files")
            if not isinstance(lib_dir, str) or not isinstance(files, dict) \
                    or not files:
                continue
            try:
                validate_path(lib_dir, binding.library_root, include_root=False)
                if os.path.islink(lib_dir) or not os.path.isdir(lib_dir):
                    continue
            except (OSError, SafetyError):
                continue
            code = str(row.get("code") or "").strip()
            # The library directory itself is the authoritative Emby prefix.
            if not code or code != os.path.basename(lib_dir):
                continue
            video_files = []
            for original, relative in files.items():
                if not isinstance(relative, str):
                    continue
                relative = os.path.normpath(relative)
                if os.path.splitext(relative)[1].lower() not in VIDEO_EXTS:
                    continue
                old_stem_name = os.path.splitext(os.path.basename(relative))[0]
                parsed = parse_episode_stem(old_stem_name)
                if parsed is None or parsed[0] != code:
                    continue
                old_path = os.path.join(lib_dir, relative)
                try:
                    validate_path(old_path, binding.library_root,
                                  include_root=False)
                except (OSError, SafetyError):
                    continue
                video_files.append((original, relative, parsed, old_path))
            if not video_files:
                continue
            video_files.sort(key=lambda item: (item[2][1], item[2][2], item[1]))
            names = [os.path.splitext(os.path.basename(str(item[0])))[0]
                     for item in video_files]
            labels = version_labels(names)
            old_to_new_stem: Dict[str, str] = {}
            new_files: Dict[str, str] = {}
            stems_abs: List[str] = []
            video_rel_plan: List[Tuple[str, str]] = []
            video_new_rel: Dict[str, str] = {}
            for index, ((_original, _relative, _parsed, old_path), label) in enumerate(
                    zip(video_files, labels)):
                old_stem = os.path.splitext(os.path.basename(old_path))[0]
                rel_stem = version_stem_name(code, label)
                if index >= MAX_EMBY_VERSIONS:
                    rel_stem = os.path.join("extras", rel_stem)
                new_video = os.path.join(
                    os.path.dirname(_relative),
                    rel_stem + os.path.splitext(old_path)[1])
                new_path = os.path.join(lib_dir, new_video)
                old_to_new_stem[old_stem] = rel_stem
                stems_abs.append(os.path.join(lib_dir, rel_stem))
                video_rel_plan.append((_relative, new_video))
                video_new_rel[_relative] = new_video
            # Older SxxExx order puts a special before the main feature.  The
            # label order stays unchanged, but folder artwork must anchor to
            # the main feature so root aliases never expose a special's art.
            main_stem = artwork.primary_version_stem(stems_abs)
            if main_stem and stems_abs[0] != main_stem:
                stems_abs.remove(main_stem)
                stems_abs.insert(0, main_stem)
            for original, relative in files.items():
                if not isinstance(relative, str):
                    continue
                relative = os.path.normpath(relative)
                ext = os.path.splitext(relative)[1]
                base_name = os.path.basename(relative)
                stem_name = os.path.splitext(base_name)[0]
                parent = os.path.dirname(relative)
                if ext.lower() in VIDEO_EXTS and stem_name in old_to_new_stem:
                    # Map the committed state to the new version filenames.
                    # The rename itself was already queued in video_rel_plan.
                    new_rel = video_new_rel.get(relative, relative)
                elif ext.lower() in SUBTITLE_EXTS:
                    new_rel = relative
                    for old_stem, new_stem in old_to_new_stem.items():
                        if stem_name == old_stem or (
                                stem_name.startswith(old_stem)
                                and stem_name[len(old_stem):len(old_stem) + 1]
                                in (".", "_", "-", " ")):
                            tail = stem_name[len(old_stem):]
                            new_rel = os.path.join(
                                parent, new_stem + tail + ext)
                            break
                else:
                    new_rel = relative
                new_files[original] = new_rel
            # Preflight every rename and every old TV artefact BEFORE changing
            # the work folder.  Different target files are never overwritten.
            renames: List[Tuple[str, str]] = []
            old_artefacts: List[str] = []
            conflict = ""

            def plan_move(old: str, new: str, *, required: bool = False):
                if os.path.lexists(new):
                    if os.path.lexists(old):
                        if os.path.samefile(old, new):
                            return True  # completed hard-link re-alias
                        return False
                    # A previous attempt may have renamed old -> new and
                    # crashed before committing state.  The target then is
                    # the only copy of that part; never treat it as a
                    # conflict and never overwrite it on the resume pass.
                    return True
                if os.path.lexists(old):
                    renames.append((old, new))
                    return True
                return not required

            for old_rel, new_rel in video_rel_plan:
                old = os.path.join(lib_dir, old_rel)
                new = os.path.join(lib_dir, new_rel)
                if not plan_move(old, new, required=True):
                    conflict = os.path.basename(new_rel)
                    break
            if not conflict:
                for old_rel, new_rel in new_files.items():
                    if not isinstance(old_rel, str) or old_rel == new_rel:
                        continue
                    old_rel = os.path.normpath(files[old_rel])
                    # Videos were already planned from video_rel_plan.  Do
                    # not enqueue the same old->new rename twice: a second
                    # os.rename after the first succeeds would raise
                    # FileNotFoundError and roll back the state commit while
                    # leaving renamed library files behind.
                    if os.path.splitext(old_rel)[1].lower() in SUBTITLE_EXTS:
                        old = os.path.join(lib_dir, old_rel)
                        new = os.path.join(lib_dir, new_rel)
                        if not plan_move(old, new):
                            conflict = os.path.basename(new_rel)
                            break
            if conflict:
                self._log(f"{code}：旧多集目录存在不同文件 {conflict}，"
                          "已跳过无损迁移", "warning")
                continue
            for old_stem, new_stem in old_to_new_stem.items():
                old_abs = os.path.join(lib_dir, old_stem)
                new_abs = os.path.join(lib_dir, new_stem)
                for suffix in ("-poster.jpg", "-fanart.jpg", "-thumb.jpg"):
                    old = old_abs + suffix
                    new = new_abs + suffix
                    if not plan_move(old, new):
                        conflict = os.path.basename(new)
                        break
                    if os.path.lexists(old):
                        old_artefacts.append(old)
                for suffix in (".nfo",):
                    old = old_abs + suffix
                    if os.path.lexists(old):
                        old_artefacts.append(old)
                if conflict:
                    break
            if conflict:
                self._log(f"{code}：旧封面目标存在不同文件 {conflict}，"
                          "已跳过无损迁移", "warning")
                continue
            for old_name in ("tvshow.nfo",):
                old = os.path.join(lib_dir, old_name)
                if os.path.lexists(old):
                    old_artefacts.append(old)
            try:
                for old, new in renames:
                    os.makedirs(os.path.dirname(new), exist_ok=True)
                    os.rename(old, new)
                for old in old_artefacts:
                    try:
                        os.unlink(old)
                    except FileNotFoundError:
                        pass
                meta = row.get("meta") if isinstance(row.get("meta"), dict) else {}
                thumbs = []
                try:
                    thumbs = artwork.actor_thumbs(
                        self.requester, meta, lib_dir, binding.library_root)
                except Exception:
                    thumbs = []
                artwork.write_metadata_files(
                    lib_dir, stems_abs, meta, code, thumbs,
                    root=binding.library_root, profile="emby", episode_map=None)
                artwork._alias_emby_images(
                    lib_dir, stems_abs[0], binding.library_root, "emby")
            except (OSError, SafetyError, ValueError) as exc:
                self._log(f"{code}：旧多集目录升级失败（{type(exc).__name__}），"
                          "状态保留，下次扫描会继续", "warning")
                continue
            updates[key] = {
                "files": new_files, "updated_at": int(self.clock()),
                "stage": "完成", "reason": "",
                "library_layout": "emby_multi_version_v1",
            }
        if not updates:
            return 0

        def commit(state):
            items = state.get("items") or {}
            for key, changes in updates.items():
                if isinstance(items.get(key), dict):
                    items[key].update(changes)
            return len(updates)

        migrated = int(self.store.mutate(commit) or 0)
        for key in updates:
            code = (snapshot.get("items") or {}).get(key, {}).get("code", "")
            self._log(f"{code}：已把旧 SxxExx 分集目录无损升级为 Emby 同一电影多版本")
        return migrated

    @staticmethod
    def _read_legacy_tv_nfo(lib_dir: str, code: str):
        """Recover movie metadata from a TV-form NFO left by an older build.

        New documents carry an explicit XML ownership comment.  Pre-marker
        documents are accepted when the legacy ``filename`` uniqueid names
        this work, or when the complete document has the canonical shape
        produced by one of this plugin's legacy TV serializers.  The latter
        is a compatibility heuristic for unmarked files (which cannot carry
        unforgeable provenance), not proof; a provider id on its own —
        including MetaTube — is never accepted.
        """
        tvshow = os.path.join(lib_dir, "tvshow.nfo")
        try:
            if not os.path.isfile(tvshow) or os.path.islink(tvshow):
                return None
            root = ET.parse(tvshow).getroot()
        except (OSError, ET.ParseError):
            return None
        if root.tag != "tvshow":
            return None
        try:
            with open(tvshow, "r", encoding="utf-8") as handle:
                raw_document = handle.read()
        except (OSError, UnicodeError):
            return None
        ids = {(node.text or "").strip() for node in root.findall("uniqueid")
               if node.get("type") == "filename"}
        ids.discard("")
        # An explicit filename identity is authoritative.  The presence of a
        # plugin marker in a copied/edited document never makes an unrelated
        # folder ours.  The marker is only a fallback for marked documents
        # which carry no filename identity at all.
        if ids and code not in ids:
            return None
        owned_by_filename = code in ids
        owned_by_marker = "<!-- raccoonadult:tvshow:v1 -->" in raw_document

        def text(tag: str) -> str:
            node = root.find(tag)
            return (node.text or "").strip() if node is not None else ""

        meta: Dict[str, Any] = {}
        for tag, key in (("title", "title"),
                         ("originaltitle", "original_title"),
                         ("tagline", "tagline"),
                         ("plot", "plot"), ("trailer", "trailer"),
                         ("premiered", "date"),
                         ("studio", "maker"), ("set", "series"),
                         ("label", "label")):
            value = text(tag)
            if value:
                meta[key] = value
        # The adult serializer emits one <director> per name.  Keep all of
        # them for the byte-for-byte legacy fingerprint; collapsing to the
        # first element would reject every genuine multi-director document.
        directors = [(node.text or "").strip()
                     for node in root.findall("director")]
        directors = [name for name in directors if name]
        if len(directors) == 1:
            meta["director"] = directors[0]
        elif directors:
            meta["director"] = directors
        rating = text("rating")
        if rating:
            meta["score"] = rating
            nested = root.find("ratings/rating")
            if nested is not None and nested.get("name") == "metatube":
                meta["metatube_rating"] = rating
        tags = [(node.text or "").strip() for node in root.findall("genre")]
        tags = [tag for tag in tags if tag]
        if tags:
            meta["tags"] = tags
        actors: List[str] = []
        actor_thumbs: Dict[str, str] = {}
        for node in root.findall("actor"):
            name = (node.findtext("name") or "").strip()
            if not name:
                continue
            if name not in actors:
                actors.append(name)
            thumb = (node.findtext("thumb") or "").strip()
            if thumb:
                actor_thumbs[name] = thumb
        if actors:
            meta["actors"] = actors
        for node in root.findall("uniqueid"):
            kind = str(node.get("type") or "")
            identity = (node.text or "").strip()
            if not kind or not identity or kind == "filename":
                continue
            meta["source"] = kind
            key = {"theporndb": "tpdb_id", "javrate": "javrate_id",
                   "pornhub": "site_id", "faphouse": "site_id",
                   "myfans": "myfans_id"}.get(kind, kind + "_id")
            meta[key] = identity
            break
        if not meta.get("title"):
            meta["title"] = code
        if not (owned_by_filename or owned_by_marker):
            # Legacy MetaTube documents stored only the provider UUID, so
            # a provider id cannot establish ownership.  Reproduce the two
            # serializers that older builds used (without the new marker)
            # and require a complete document match.  A normal media-server
            # NFO carrying the same provider id has different fields/order
            # and therefore stays untouched.
            if meta.get("source") not in ("metatube", "javdb", "theporndb",
                                          "javrate", "pornhub", "faphouse",
                                          "myfans"):
                return None
            legacy_forms = []
            for serializer in (adult.serialize_tvshow_nfo,
                               naming.serialize_tvshow_nfo):
                try:
                    legacy_forms.append(serializer(
                        meta, code, actor_thumbs, ownership_marker=False))
                except (TypeError, ValueError):
                    continue
            if not any(raw_document.strip() == candidate.strip()
                       for candidate in legacy_forms):
                return None
        return meta, actor_thumbs

    def _migrate_orphan_emby_versions(self, compiled) -> int:
        """Retained compatibility shim: scheduled scans never rewrite orphans.

        A folder with no state row is not proof of plugin ownership or of a
        safe conversion target.  Silently rewriting it left an Emby-playable
        product that was still absent from history and impossible to manage.
        Untracked folders are surfaced read-only by :meth:`library_orphans`
        and change only through an explicit repair request.
        """
        return 0

    def _migrate_orphan_emby_folder(self, lib_dir: str, binding) -> bool:
        """In-place, idempotent conversion of one uncatalogued TV-form work."""
        code = os.path.basename(lib_dir)
        recovered = self._read_legacy_tv_nfo(lib_dir, code)
        if recovered is None:
            return False
        meta, thumbs = recovered
        root = binding.library_root
        final_re = re.compile(
            r"^" + re.escape(code) + r" - (版本|特典)(\d+)$")
        try:
            entries = sorted(os.scandir(lib_dir), key=lambda entry: entry.name)
        except OSError:
            return False
        old_mains: List[Tuple[int, int, str, str]] = []
        old_specials: List[Tuple[int, int, str, str]] = []
        existing: Dict[Tuple[str, int], str] = {}
        legacy_nfos: List[str] = []
        for entry in entries:
            if not entry.is_file(follow_symlinks=False):
                continue
            stem, ext = os.path.splitext(entry.name)
            ext = ext.lower()
            if ext == ".nfo":
                parsed_nfo = parse_episode_stem(stem)
                if parsed_nfo is not None and parsed_nfo[0] == code:
                    legacy_nfos.append(entry.path)
                continue
            if ext in VIDEO_EXTS:
                parsed = parse_episode_stem(stem)
                if parsed is not None and parsed[0] == code:
                    season, episode = parsed[1], parsed[2]
                    item = (season, episode, stem, ext)
                    (old_specials if season == 0 else old_mains).append(item)
                    continue
                final = final_re.match(stem)
                if final:
                    kind, number = final.group(1), int(final.group(2))
                    if (kind, number) in existing:
                        return False
                    existing[(kind, number)] = entry.name
                    continue
                # An unexpected video means this is not the uniform old
                # plugin layout; leave the folder untouched.
                return False
        # A crash may have moved some/all videos before this method could
        # finish.  Existing final names are then accepted only as a complete
        # prefix of their kind (版本1..N / 特典1..N).
        extras = os.path.join(lib_dir, "extras")
        if os.path.isdir(extras) and not os.path.islink(extras):
            try:
                validate_path(extras, root, include_root=False)
                extra_entries = sorted(
                    os.scandir(extras), key=lambda entry: entry.name)
            except (OSError, SafetyError):
                return False
            for entry in extra_entries:
                if not entry.is_file(follow_symlinks=False):
                    continue
                stem, ext = os.path.splitext(entry.name)
                final = final_re.match(stem)
                if ext.lower() not in VIDEO_EXTS or not final:
                    return False
                kind, number = final.group(1), int(final.group(2))
                if (kind, number) in existing:
                    return False
                existing[(kind, number)] = os.path.join("extras", entry.name)
        if not old_mains and not old_specials and not existing:
            return False

        def prefix(numbers: List[int]) -> bool:
            return sorted(numbers) == list(range(1, len(numbers) + 1))

        existing_mains = [number for kind, number in existing if kind == "版本"]
        existing_specials = [number for kind, number in existing if kind == "特典"]
        if not prefix(existing_mains) or not prefix(existing_specials):
            return False
        old_mains.sort(key=lambda item: (item[0], item[1], item[2]))
        old_specials.sort(key=lambda item: (item[1], item[2]))
        planned: List[Tuple[str, str, str]] = []
        for offset, (_season, _episode, stem, ext) in enumerate(
                old_mains, len(existing_mains) + 1):
            label = f"版本{offset}"
            base = version_stem_name(code, label)
            if offset > MAX_EMBY_VERSIONS:
                base = os.path.join("extras", base)
            planned.append((stem, base, ext))
        for offset, (_season, _episode, stem, ext) in enumerate(
                old_specials, len(existing_specials) + 1):
            base = version_stem_name(code, f"特典{offset}")
            if len(existing_mains) + len(old_mains) + offset > MAX_EMBY_VERSIONS:
                base = os.path.join("extras", base)
            planned.append((stem, base, ext))

        moves: List[Tuple[str, str]] = []

        def plan_move(old: str, new: str, *, required: bool = False) -> bool:
            if os.path.lexists(new):
                if os.path.lexists(old):
                    if not os.path.samefile(old, new):
                        return False
                return True
            if os.path.lexists(old):
                moves.append((old, new))
                return True
            return not required

        stems_abs = [
            os.path.join(lib_dir, os.path.splitext(relative)[0])
            for relative in existing.values()
        ]
        old_nfos: List[str] = []
        for old_stem, base, ext in planned:
            old_video = os.path.join(lib_dir, old_stem + ext)
            new_video = os.path.join(lib_dir, base + ext)
            stems_abs.append(os.path.join(lib_dir, base))
            old_nfos.append(os.path.join(lib_dir, old_stem + ".nfo"))
            # Move artwork and subtitles before the video.  If a crash
            # happens between two renames, the video still marks the part as
            # pending; a moved sidecar is accepted as already complete.
            for suffix in ("-poster.jpg", "-fanart.jpg", "-thumb.jpg", ".jpg"):
                old_art = os.path.join(lib_dir, old_stem + suffix)
                new_art = os.path.join(lib_dir, base + suffix)
                if not plan_move(old_art, new_art):
                    return False
            # Subtitle sidecars carry a tail such as .chs.srt; move them
            # with the same tail under the new version stem.
            for entry in entries:
                if not entry.is_file(follow_symlinks=False):
                    continue
                sub_stem, sub_ext = os.path.splitext(entry.name)
                if sub_ext.lower() not in SUBTITLE_EXTS:
                    continue
                if sub_stem == old_stem:
                    tail = ""
                elif sub_stem.startswith(old_stem) and sub_stem[len(old_stem):len(old_stem) + 1] in (".", "_", "-", " "):
                    tail = sub_stem[len(old_stem):]
                else:
                    continue
                new_sub = os.path.join(
                    os.path.dirname(base),
                    os.path.basename(base) + tail + sub_ext)
                if not plan_move(entry.path,
                                 os.path.join(lib_dir, new_sub)):
                    return False
            if not plan_move(old_video, new_video, required=True):
                return False
        if not stems_abs:
            return False
        # Validate every destination before the first rename.
        for _old, new in moves:
            validate_path(new, root, include_root=False)
            if os.path.lexists(new):
                return False
        for old, new in moves:
            os.makedirs(os.path.dirname(new), exist_ok=True)
            os.rename(old, new)
        artwork.write_metadata_files(
            lib_dir, stems_abs, meta, code, thumbs,
            root=root, profile="emby", episode_map=None)
        anchor = artwork.primary_version_stem(stems_abs)
        if anchor:
            artwork._alias_emby_images(lib_dir, anchor, root, "emby")
        for old in old_nfos + legacy_nfos + [os.path.join(lib_dir, "tvshow.nfo")]:
            try:
                if os.path.lexists(old) and not os.path.islink(old):
                    os.unlink(old)
            except FileNotFoundError:
                pass
        return True

    def _repair_emby_folder_artwork(self, compiled) -> int:
        """Re-anchor folder aliases of already migrated Emby version groups.

        Earlier 0.3.x migrations used the state's display order, so a work
        whose special sorted first exposed the special's poster/backdrop as
        the movie folder cover.  This is a hard-link-only, idempotent repair:
        no video, NFO or per-version image is rewritten.  Only managed Emby
        multi-version rows whose root aliases do not match the main version
        are touched.
        """
        compiled_bindings = {
            binding.id: binding for binding in compiled.bindings
            if binding.media_profile == "emby"
        }
        if not compiled_bindings:
            return 0

        def is_hardlink(source, target):
            try:
                left = os.lstat(source)
                right = os.lstat(target)
            except OSError:
                return False
            return (stat.S_ISREG(left.st_mode) and stat.S_ISREG(right.st_mode)
                    and left.st_dev == right.st_dev and left.st_ino == right.st_ino)

        snapshot = self.store.snapshot()
        repaired = 0
        for row in (snapshot.get("items") or {}).values():
            if not isinstance(row, dict) or row.get("status") != "done" \
                    or row.get("library_layout") != "emby_multi_version_v1":
                continue
            binding = compiled_bindings.get(row.get("binding_id"))
            lib_dir = row.get("lib_dir")
            files = row.get("files")
            if binding is None or not isinstance(lib_dir, str) \
                    or not isinstance(files, dict) or not files:
                continue
            root = binding.library_root
            try:
                validate_path(lib_dir, root, include_root=False)
                if os.path.islink(lib_dir) or not os.path.isdir(lib_dir):
                    continue
                stems = []
                versioned = False
                code = str(row.get("code") or "")
                for relative in files.values():
                    if not isinstance(relative, str):
                        continue
                    relative = os.path.normpath(relative)
                    if os.path.splitext(relative)[1].lower() not in VIDEO_EXTS:
                        continue
                    base_stem = os.path.splitext(relative)[0]
                    # ``_version_stem_parts`` also classifies a legacy
                    # single-file ``<code>.mp4`` as main version 1.  That is
                    # useful for append planning, but it is not a version
                    # group whose folder alias should be re-anchored.
                    if base_stem != code and _version_stem_parts(base_stem, code) is not None:
                        versioned = True
                    stem = os.path.join(lib_dir, os.path.splitext(relative)[0])
                    validate_path(stem, root, include_root=False)
                    stems.append(stem)
                # A fresh single-file Emby work still has the legacy
                # ``<code>.mp4`` name.  It is not a version group yet, and
                # re-anchoring its folder alias would replace the source
                # poster hard link with the generated per-version cover.
                if not stems or not versioned:
                    continue
                anchor = artwork.primary_version_stem(stems)
                poster = anchor + "-poster.jpg" if anchor else ""
                if not poster or not os.path.isfile(poster):
                    continue
                jacket = anchor + ".jpg"
                fanart = anchor + "-fanart.jpg"
                has_image = os.path.isfile(jacket) or os.path.isfile(fanart)
                expected_backdrop = fanart if has_image else ""
                poster_ok = all(is_hardlink(
                    poster, os.path.join(lib_dir, alias))
                    for alias in ("poster.jpg", "folder.jpg"))
                backdrop_ok = (not expected_backdrop or is_hardlink(
                    expected_backdrop, os.path.join(lib_dir, "backdrop.jpg")))
                if poster_ok and backdrop_ok:
                    continue
                artwork._alias_emby_images(lib_dir, anchor, root, "emby")
                if not all(is_hardlink(
                        poster, os.path.join(lib_dir, alias))
                        for alias in ("poster.jpg", "folder.jpg")):
                    continue
                if expected_backdrop and not is_hardlink(
                        expected_backdrop, os.path.join(lib_dir, "backdrop.jpg")):
                    continue
                repaired += 1
            except (OSError, SafetyError, ValueError) as exc:
                self._log(
                    f"{row.get('code') or os.path.basename(lib_dir)}：多版本封面别名修复失败"
                    f"（{type(exc).__name__}），下次扫描将继续", "warning")
                continue
        if repaired:
            self._log(f"已把 {repaired} 部多版本 Emby 作品的文件夹封面/背景重新绑定到正片",
                      "info")
        return repaired

    def _deliver(self, entry: DownloadEntry, plan: DestinationPlan, code: str,
                 meta: Dict[str, Any], attempts: int, manifest: str, *,
                 owned_rels: Optional[Dict[str, str]] = None,
                 refresh_artwork: bool = False) -> Optional[str]:
        binding = entry.binding
        root = binding.library_root
        _mkdir_safe(plan.lib_dir, root)
        owned = {value for value in (owned_rels or {}).values()
                 if isinstance(value, str) and value}
        # Hard-link videos and sidecars. Existing links are accepted only when
        # they are the exact same inode.  A file recorded as this entry's own
        # previous delivery may be atomically rebound when a download is
        # replaced or a retry reuses its library folder; unrelated files are
        # never overwritten.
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
                    if rel not in owned:
                        raise EngineError(f"媒体库目标已存在不同文件，未覆盖：{rel}")
                    temp = f"{target}.raccoon-relink-{uuid.uuid4().hex}"
                    try:
                        os.link(source, temp)
                        verify_written_file(temp, root, identity=(
                            src_stat.st_dev, src_stat.st_ino))
                        os.replace(temp, target)
                    except OSError as exc:
                        raise EngineError(
                            f"更新本人已交付文件失败（{type(exc).__name__}）：{rel}") from exc
                    finally:
                        if os.path.lexists(temp):
                            try:
                                os.unlink(temp)
                            except OSError:
                                pass
                    verify_written_file(target, root, identity=(
                        src_stat.st_dev, src_stat.st_ino))
                    continue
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
        # For new MetaTube results, prefer the official primary source URL
        # over the legacy ``cover`` field as the raw download fallback.
        official_cover = meta.get("metatube_primary_url")
        if str(meta.get("source") or "") == "metatube" \
                and isinstance(official_cover, str) and official_cover.strip():
            cover = official_cover
        features = normalize_features(self.config)
        cover_override = None
        backdrop_override = None
        # Image post-processing is a MetaTube provider capability; other
        # scrapers keep their own artwork and never produce the warnings for
        # a missing MetaTube identity.
        metatube_artwork = str(meta.get("source") or "") == "metatube"
        add_badge = bool(metatube_artwork and features["enable_badges"]
                         and has_chinese_subtitles(entry.files))
        custom_image = bool(metatube_artwork and (
            features["primary_image_ratio"] != -1.0
            or features["default_image_quality"] != 90))
        if metatube_artwork:
            provider, movie_id = _metatube_image_identity(meta)
            if provider and movie_id:
                client = None
                try:
                    client = self._client_for_config()
                except Exception as exc:
                    self._log(
                        f"{code}：MetaTube 主图获取失败，回退普通封面"
                        f"（{type(exc).__name__}）", "warning")
                if client is not None and hasattr(client, "fetch_primary_image"):
                    try:
                        options = {
                            "quality": features["default_image_quality"],
                        }
                        if add_badge:
                            options["badge"] = features["badge_url"]
                        if features["primary_image_ratio"] != -1.0:
                            options["ratio"] = features["primary_image_ratio"]
                        primary = self._image_payload(
                            client.fetch_primary_image(provider, movie_id, **options))
                        if primary:
                            cover_override = primary
                        else:
                            self._log(
                                f"{code}：MetaTube 主图返回的不是有效图片，回退普通封面",
                                "warning")
                    except Exception as exc:
                        self._log(
                            f"{code}：MetaTube 主图获取失败，回退普通封面"
                            f"（{type(exc).__name__}）", "warning")
                # A backdrop is a different official endpoint/resource.  Its
                # failure must not discard a successfully fetched poster.
                if client is not None and hasattr(client, "fetch_backdrop_image"):
                    try:
                        backdrop = self._image_payload(
                            client.fetch_backdrop_image(
                                provider, movie_id,
                                quality=features["default_image_quality"]))
                        if backdrop:
                            backdrop_override = backdrop
                        else:
                            self._log(
                                f"{code}：MetaTube 背景图返回的不是有效图片，仅使用海报",
                                "warning")
                    except Exception as exc:
                        self._log(
                            f"{code}：MetaTube 背景图获取失败，仅使用海报"
                            f"（{type(exc).__name__}）", "warning")
            else:
                self._log(f"{code}：缺少 MetaTube 来源标识，跳过主图增强",
                          "warning")
        # Folder artwork aliases are derived artifacts, not download sidecars.
        # Remember which ones this run published so stale-delivery cleanup
        # cannot immediately delete the replacement it just created.
        artwork_aliases: List[str] = []
        has_official_art = bool(cover_override or backdrop_override or cover)
        # 重新整理时官方封面刷新失败，绝不能退而用预览图/抽帧覆盖旧官方图。
        allow_fallback_refresh = not (refresh_artwork and has_official_art)
        poster = artwork.place_metatube_cover(
            self.requester, plan.lib_dir, stems, root, profile,
            cover_url=cover if isinstance(cover, str) and cover else None,
            previews=meta.get("previews") or [], code=code, name=meta.get("title"),
            source_video=plan.first_source, tool_runner=self.tool_runner,
            cover_override=cover_override, backdrop_override=backdrop_override,
            refresh_existing=refresh_artwork, alias_out=artwork_aliases)
        if poster is None and not cover_override and allow_fallback_refresh:
            # Only the no-primary-artwork branch: use a preview still when
            # available, with face-guarded cropping and whole-image fallback.
            poster = artwork.place_preview_poster(
                self.requester, plan.lib_dir, stems, root, profile,
                previews=meta.get("previews") or [], code=code,
                alias_out=artwork_aliases,
                refresh_existing=refresh_artwork)
        if poster is None and allow_fallback_refresh:
            extracted = artwork.extract_frame_poster(
                plan.first_source, plan.lib_dir, stems, root, profile,
                tool_runner=self.tool_runner, alias_out=artwork_aliases,
                refresh_existing=refresh_artwork)
            if extracted:
                poster = "frame"
        profiles = self._actor_profiles_for_meta(meta)
        thumbs = artwork.actor_thumbs(
            self.requester, meta, plan.lib_dir, root, profiles=profiles)
        # plan.episode_map is keyed by bare stems, while artwork expects the
        # same absolute stems it receives in ``stems`` (otherwise TV-form NFO
        # targets are relative paths and fail the library-root safety check).
        episode_map = (
            {os.path.join(plan.lib_dir, name): season_episode
             for name, season_episode in plan.episode_map.items()}
            if plan.episode_map else None)
        stale_owned = owned - set(plan.dest_rels.values())
        replace_root_aliases = {
            os.path.abspath(os.path.join(plan.lib_dir, os.path.normpath(rel)))
            for rel in stale_owned
            if isinstance(rel, str) and os.path.normpath(rel) in {
                "poster.jpg", "folder.jpg", "backdrop.jpg"}
        }
        written = artwork.write_metadata_files(
            plan.lib_dir, stems, meta, code, thumbs, root=root, profile=profile,
            episode_map=episode_map, replace_root_aliases=replace_root_aliases)
        artwork_aliases.extend(written or ())
        if profiles:
            self._sync_actor_profiles(meta, profiles)
        _sync_cover_hardlinks(
            binding, plan.lib_dir,
            ((source, os.path.join(plan.lib_dir, normal), normal)
             for source, relative in plan.dest_rels.items()
             if (normal := _safe_relative_file(relative)) is not None))
        self._remove_stale_delivery(
            plan, root, stale_owned, extra_protected=artwork_aliases, code=code)
        self._remove_orphan_version_copies(
            binding, plan.lib_dir, code, plan.dest_rels.values(),
            extra_protected=artwork_aliases)
        return poster

    @staticmethod
    def _delivered_stats(plan: DestinationPlan) -> Dict[str, Any]:
        """Describe the hard-link delivery that just completed in this plan."""
        total_size = 0
        for relative in sorted(set(plan.dest_rels.values())):
            normal = _safe_relative_file(relative)
            if normal is None:
                return {}
            target = os.path.normpath(os.path.join(plan.lib_dir, normal))
            if not is_within(target, plan.lib_dir, include_root=False):
                return {}
            try:
                info = os.lstat(target)
            except OSError:
                return {}
            if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):
                return {}
            total_size += int(info.st_size)
        return {"total_size": total_size, "link_mode": "link"}

    def _remove_stale_delivery(self, plan: DestinationPlan, root: str,
                               stale_rels: Iterable[str], *,
                               extra_protected: Iterable[str] = (),
                               code: str = "") -> None:
        """Remove only this entry's superseded delivery after a full commit.

        A manifest change (single -> multi version, or the reverse) otherwise
        leaves an older hard link and its NFO in the same library folder,
        which Emby/Feiniu present as an extra or duplicate movie.  Never follow
        links, never leave the work folder, and keep going on individual
        cleanup failures: the new delivery is already complete.
        """
        removed_video = False
        retained_video = 0
        guard_plugins = _linked_deletion_guard_plugins()
        lib_dir = os.path.normpath(plan.lib_dir)
        # Companion cleanup is based on the *old* video stem.  When only the
        # container changes (mp4 -> mkv) that is also the new stem, so guard
        # every path written by the current plan before removing anything.
        protected = {os.path.abspath(os.path.join(lib_dir, os.path.normpath(rel)))
                     for rel in plan.dest_rels.values()}
        for stem in plan.stems:
            for suffix in (".nfo", "-poster.jpg", ".jpg", "-fanart.jpg",
                           "-thumb.jpg", "-thumb.png"):
                protected.add(os.path.abspath(os.path.join(lib_dir, stem + suffix)))
        for path in extra_protected:
            if isinstance(path, str) and path:
                if os.path.isabs(path):
                    protected.add(os.path.abspath(path))
                else:
                    protected.add(os.path.abspath(os.path.join(lib_dir, path)))

        def unlink_owned(path: str) -> bool:
            try:
                validate_path(path, root, include_root=False)
                if not is_within(path, lib_dir, include_root=False):
                    return False
                st = os.lstat(path)
                if not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode):
                    return False
                os.unlink(path)
                return True
            except FileNotFoundError:
                return False
            except (OSError, SafetyError) as exc:
                self._log(f"{os.path.basename(lib_dir)}：旧交付清理失败"
                          f"（{type(exc).__name__}），已保留原文件", "warning")
                return False

        for rel in sorted(stale_rels):
            if not isinstance(rel, str) or not rel:
                continue
            normal = os.path.normpath(rel)
            if (os.path.isabs(normal) or normal in (".", "..")
                    or normal.startswith(".." + os.sep)):
                continue
            # Older versions are historical deliveries of the same work.
            # Appending a new version must never delete them as "stale"
            # just because the new plan only contains the incoming version.
            if code:
                stem_name = os.path.splitext(os.path.basename(normal))[0]
                if _version_stem_parts(stem_name, code) is not None:
                    continue
            target = os.path.join(lib_dir, normal)
            if os.path.abspath(target) in protected:
                continue
            ext = os.path.splitext(target)[1].lower()
            if ext in VIDEO_EXTS and guard_plugins:
                # Never unlink library videos while a sibling plugin turns
                # that unlink into a source-file deletion cascade.
                retained_video += 1
                continue
            if not unlink_owned(target):
                continue
            if ext in VIDEO_EXTS:
                removed_video = True
                stem = target[:-len(ext)]
                # These are the exact companion names produced by artwork.py.
                for suffix in (".nfo", "-poster.jpg", ".jpg", "-fanart.jpg",
                               "-thumb.jpg", "-thumb.png"):
                    companion = stem + suffix
                    if os.path.abspath(companion) not in protected:
                        unlink_owned(companion)
        if removed_video and not plan.episode_map:
            # Leaving a series descriptor next to a now-single movie makes
            # scanners keep interpreting the folder as a TV show.
            unlink_owned(os.path.join(lib_dir, "tvshow.nfo"))
        if retained_video:
            self._log(
                f"{code or os.path.basename(lib_dir)}：检测到 "
                f"{'、'.join(guard_plugins)} 已启用，保留 {retained_video} 个"
                "被新交付替换的旧视频，跳过会触发源文件联动清理的自动删除",
                "warning")

    def _remove_orphan_version_copies(self, binding: Binding, lib_dir: str,
                                      code: str, referenced_rels: Iterable[str],
                                      *, extra_protected: Iterable[str] = ()) -> int:
        """Delete unreferenced plugin version files that duplicate live links."""
        if not code or not lib_dir:
            return 0
        root = binding.library_root
        lib_dir = os.path.normpath(lib_dir)
        version_re = re.compile(
            r"^" + re.escape(code) + r" - (版本|特典)\d+$")
        referenced = set()

        def add_reference(rel: Any) -> None:
            if isinstance(rel, str) and rel:
                candidate = os.path.abspath(
                    os.path.join(lib_dir, os.path.normpath(rel)))
                if is_within(candidate, lib_dir, include_root=False):
                    referenced.add(candidate)

        for rel in referenced_rels:
            add_reference(rel)
        for path in extra_protected:
            if isinstance(path, str) and path:
                if os.path.isabs(path):
                    referenced.add(os.path.abspath(path))
                else:
                    add_reference(path)
        snapshot = self.store.snapshot()
        for row in (snapshot.get("items") or {}).values():
            if not isinstance(row, dict) or row.get("status") != "done":
                continue
            if str(row.get("code") or "") != code:
                continue
            row_lib = row.get("lib_dir")
            if not isinstance(row_lib, str) or os.path.normcase(
                    os.path.abspath(row_lib)) != os.path.normcase(os.path.abspath(lib_dir)):
                continue
            files = row.get("files")
            if isinstance(files, dict):
                for rel in files.values():
                    add_reference(rel)
        if not referenced:
            return 0
        live_ids = set()
        for path in referenced:
            try:
                info = os.lstat(path)
            except OSError:
                continue
            if stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode):
                live_ids.add((info.st_dev, info.st_ino))
        if not live_ids:
            return 0
        removed = 0
        retained_linked = 0
        guard_plugins = _linked_deletion_guard_plugins()
        for path, _size in _library_videos(lib_dir):
            stem = os.path.splitext(os.path.basename(path))[0]
            if version_re.match(stem) is None:
                continue
            absolute = os.path.abspath(path)
            if absolute in referenced:
                continue
            if guard_plugins:
                retained_linked += 1
                continue
            try:
                info = os.lstat(path)
                if (info.st_dev, info.st_ino) not in live_ids:
                    continue
                validate_path(path, root, include_root=False)
                if not is_within(path, lib_dir, include_root=False):
                    continue
                os.unlink(path)
            except (OSError, SafetyError) as exc:
                self._log(f"{code}：重复版本副本清理失败（{type(exc).__name__}），已保留",
                          "warning")
                continue
            removed += 1
            base = os.path.splitext(path)[0]
            for suffix in (".nfo", "-poster.jpg", ".jpg", "-fanart.jpg",
                           "-thumb.jpg", "-thumb.png"):
                companion = os.path.abspath(base + suffix)
                if companion in referenced:
                    continue
                try:
                    validate_path(companion, root, include_root=False)
                    if not is_within(companion, lib_dir, include_root=False):
                        continue
                    info = os.lstat(companion)
                    if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):
                        continue
                    os.unlink(companion)
                except FileNotFoundError:
                    continue
                except (OSError, SafetyError) as exc:
                    self._log(f"{code}：重复版本附属文件清理失败（{type(exc).__name__}），已保留",
                              "warning")
        if removed:
            self._log(f"{code}：已清理 {removed} 个未引用的同内容重复版本副本", "info")
        if retained_linked:
            self._log(
                f"{code}：检测到 {'、'.join(guard_plugins)} 已启用，保留 "
                f"{retained_linked} 个同内容重复版本副本，跳过会触发源文件"
                "联动清理的自动删除", "warning")
        return removed
