# -*- coding: utf-8 -*-
"""女优个人资料：维基百科简介与头像，以及 Emby Person 后端同步。

本模块只处理元数据，不涉及插件页面布局。生产调用方传入
MediaServerHelper 中已启用的 Emby 服务；测试可直接调用同步函数。
"""
import base64
import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Mapping

from .common import logger


PROFILE_CACHE_VERSION = 1
PROFILE_TTL = 30 * 24 * 3600
MISS_TTL = 24 * 3600
REQUEST_TIMEOUT = 10
MAX_IMAGE_BYTES = 8 * 1024 * 1024
USER_AGENT = "RaccoonAdultProfileSync/1.0 (local media metadata)"
WIKI_MIN_INTERVAL = 1.0
TRANSIENT_COOLDOWN = 300
_WIKI_SCHEDULE_LOCK = threading.Lock()
_WIKI_NEXT_AT = 0.0


class ActorProfileError(Exception):
    """资料站或 Emby 请求失败（不包含带密钥的 URL）。"""


def _read_json(resource, timeout=REQUEST_TIMEOUT):
    """读取 JSON；异常只保留类型和 HTTP 状态，避免泄漏查询串里的密钥。"""
    request = urllib.request.Request(
        resource, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise ActorProfileError(f"HTTP {exc.code}") from None
    except (OSError, ValueError, TypeError) as exc:
        raise ActorProfileError(type(exc).__name__) from None


def _possible_actress(overview, page_title, actor):
    """只接受与搜索名一致、且摘要明确是 AV 女优的百科条目。"""
    title = str(page_title or "").strip()
    if _clean_name(title) != _clean_name(actor):
        return False
    text = str(overview or "").strip()
    if len(text) < 12:
        return False
    marks = ("AV女优", "AV女優", "AV actress", "AV actress", "成人视频女演员",
             "成人影片女演員", "成人影片女演员")
    return any(mark.casefold() in text.casefold() for mark in marks)


def _clean_name(name):
    """只做全半角与大小写归一，不做会误配不同姓名的模糊替换。"""
    import unicodedata
    return unicodedata.normalize("NFKC", str(name or "")).strip().casefold()


def _wait_wiki_slot():
    """Space real Wikipedia calls to stay below anonymous rate limits.

    Tests patch ``_wiki_profile`` and therefore never pay this delay.
    """
    global _WIKI_NEXT_AT
    with _WIKI_SCHEDULE_LOCK:
        now = time.monotonic()
        wait = max(0.0, _WIKI_NEXT_AT - now)
        _WIKI_NEXT_AT = max(now, _WIKI_NEXT_AT) + WIKI_MIN_INTERVAL
    if wait:
        time.sleep(wait)


def _wiki_profile(actor, language):
    """查询一个语言版本的维基百科；未命中返回 None，网络失败抛异常。"""
    _wait_wiki_slot()
    params = {
        "action": "query", "format": "json", "formatversion": "2",
        "prop": "extracts|pageimages|info", "exintro": "1",
        "explaintext": "1", "redirects": "1", "titles": actor,
        "piprop": "thumbnail", "pithumbsize": "800", "inprop": "url",
    }
    if language == "zh":
        params["variant"] = "zh-cn"
    url = f"https://{language}.wikipedia.org/w/api.php?" + \
        urllib.parse.urlencode(params)
    data = _read_json(url)
    pages = ((data or {}).get("query") or {}).get("pages") or []
    if not pages or pages[0].get("missing"):
        return None
    page = pages[0]
    overview = str(page.get("extract") or "").strip()
    if not _possible_actress(overview, page.get("title"), actor):
        return None
    image_url = ((page.get("thumbnail") or {}).get("source") or "").strip()
    if image_url and not image_url.startswith("https://"):
        image_url = ""
    return {
        "name": actor,
        "title": str(page.get("title") or actor),
        "overview": overview,
        "image_url": image_url or None,
        "page_url": str(page.get("fullurl") or ""),
        "language": language,
    }


def fetch_actor_profile(actor):
    """先查中文维基，再查日文维基；只接受 AV 女优条目。"""
    actor = str(actor or "").strip()
    if not actor:
        return None
    failures = []
    for language in ("zh", "ja"):
        profile = None
        for attempt in range(3):
            try:
                profile = _wiki_profile(actor, language)
                break
            except ActorProfileError as exc:
                failures.append(str(exc))
                if "HTTP 429" in str(exc) and attempt < 2:
                    # Anonymous Wikipedia endpoints throttle bursts; honour a
                    # short back-off before giving up on this language.
                    time.sleep((2, 5)[attempt])
                    continue
                if "HTTP 429" in str(exc):
                    # Do not immediately hammer the other-language endpoint
                    # with the same address when it is already throttling us.
                    raise ActorProfileError("维基百科限流，稍后重试：" +
                                            " / ".join(failures)) from None
                break
        if profile:
            return profile
    if failures:
        raise ActorProfileError("维基百科不可达：" + " / ".join(failures))
    return None


class ActorProfileCache:
    """资料缓存：成功 30 天，确认无条目 1 天；临时失败保留旧资料。"""

    def __init__(self, path, fetcher=None, clock=time.time):
        self.path = str(path)
        self._fetcher = fetcher
        self._clock = clock
        self._lock = threading.Lock()
        self._memory = {}
        self._memory_expires = {}
        self._blocked_until = 0.0
        self._data = {"version": PROFILE_CACHE_VERSION, "actors": {}}
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
            if isinstance(loaded, dict) and isinstance(loaded.get("actors"), dict):
                self._data = loaded
        except (OSError, ValueError, TypeError):
            pass

    def _save(self):
        folder = os.path.dirname(self.path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        temporary = self.path + ".tmp"
        with open(temporary, "w", encoding="utf-8") as handle:
            json.dump(self._data, handle, ensure_ascii=False, indent=2, sort_keys=True)
        os.replace(temporary, self.path)

    def get(self, actor):
        actor = str(actor or "").strip()
        if not actor:
            return None
        with self._lock:
            now = self._clock()
            if actor in self._memory and self._memory_expires.get(actor, 0) > now:
                return self._memory[actor]
            entry = (self._data.get("actors") or {}).get(actor) or {}
            profile = entry.get("profile") if isinstance(entry, dict) else None
            if entry and float(entry.get("expires_at", 0)) > now:
                self._memory[actor] = profile
                self._memory_expires[actor] = float(entry.get("expires_at", 0))
                return profile
            if now < self._blocked_until:
                stale = entry.get("profile") if isinstance(entry, dict) else None
                self._memory[actor] = stale
                self._memory_expires[actor] = self._blocked_until
                return stale
            try:
                fetcher = self._fetcher or fetch_actor_profile
                profile = fetcher(actor)
            except Exception as exc:
                self._blocked_until = now + TRANSIENT_COOLDOWN
                logger.warning(f"浣熊 女优资料抓取暂不可用 {actor}: "
                               f"{type(exc).__name__} {exc}；暂停资料抓取 "
                               f"{TRANSIENT_COOLDOWN} 秒，避免连续请求")
                profile = entry.get("profile") if isinstance(entry, dict) else None
                self._memory[actor] = profile
                # 临时失败只在本进程内短暂退让；冷却结束后重试。
                self._memory_expires[actor] = self._blocked_until
                return profile
            ttl = PROFILE_TTL if profile else MISS_TTL
            self._data.setdefault("actors", {})[actor] = {
                "profile": profile, "expires_at": now + ttl,
                "checked_at": now,
            }
            try:
                self._save()
            except OSError as exc:
                logger.warning(f"浣熊 女优资料缓存保存失败 {actor}: {type(exc).__name__}")
            self._memory[actor] = profile
            self._memory_expires[actor] = now + ttl
            return profile


def _request(url, method="GET", json_payload=None, raw_body=None,
             content_type=None):
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    body = None
    if json_payload is not None:
        body = json.dumps(json_payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    elif raw_body is not None:
        body = raw_body
        headers["Content-Type"] = content_type or "application/octet-stream"
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            payload = response.read()
            if payload:
                return json.loads(payload.decode("utf-8"))
            return None
    except urllib.error.HTTPError as exc:
        raise ActorProfileError(f"Emby HTTP {exc.code}") from None
    except (OSError, ValueError, TypeError) as exc:
        raise ActorProfileError(type(exc).__name__) from None


def fetch_profile_image(resource):
    """下载并验证图片字节，供 Emby 头像上传和本地头像池共用。"""
    request = urllib.request.Request(resource, headers={
        "User-Agent": USER_AGENT, "Accept": "image/*"})
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT) as response:
            ctype = str(response.headers.get("Content-Type") or "").lower()
            data = response.read(MAX_IMAGE_BYTES + 1)
    except (OSError, ValueError) as exc:
        raise ActorProfileError(type(exc).__name__) from None
    if len(data) > MAX_IMAGE_BYTES or not ctype.startswith("image/"):
        raise ActorProfileError("不是有效图片")
    if data[:2] == b"\xff\xd8" or data[:4] == b"\x89PNG" \
            or data[:4] == b"GIF8" \
            or (data[:4] == b"RIFF" and data[8:12] == b"WEBP"):
        return data
    raise ActorProfileError("图片头无效")


def _overview_text(profile):
    overview = str(profile.get("overview") or "").strip()
    page_url = str(profile.get("page_url") or "").strip()
    if overview and page_url:
        overview += f"\n\n资料来源：维基百科 {page_url}"
    return overview


def _emby_user_id(host, apikey, username):
    base = host.rstrip("/")
    users = _request(base + "/emby/Users?" + urllib.parse.urlencode(
        {"api_key": apikey})) or []
    if username:
        for user in users:
            if _clean_name(user.get("Name")) == _clean_name(username):
                return user.get("Id")
    if len(users) == 1:
        return users[0].get("Id")
    raise ActorProfileError("找不到 Emby 用户")


def _find_person_id(base, apikey, actor):
    """Resolve only an already-existing Person with the exact same name."""
    name = _clean_name(actor)
    query = urllib.parse.urlencode({
        "SearchTerm": actor, "Limit": 20, "Fields": "Overview",
        "api_key": apikey})
    items = _request(base + "/emby/Persons?" + query) or {}
    for person in items.get("Items") or []:
        if _clean_name(person.get("Name")) == name:
            return str(person.get("Id"))
    return None


def emby_service_connection(service):
    """从 MoviePilot 的 ServiceInfo 中取出 Emby 连接参数。

    ServiceInfo.config 是 MediaServerConf，真正的连接字典位于它的
    .config 字段。同时兼容测试/旧插件里直接挂字段的简单对象。
    """
    conf = getattr(service, "config", None)
    if conf is None or getattr(conf, "enabled", True) is False:
        return None
    raw = conf.get("config") if isinstance(conf, Mapping) else \
        getattr(conf, "config", None)
    if not isinstance(raw, Mapping):
        raw = {}
    instance = getattr(service, "instance", None)
    host = raw.get("host") or getattr(conf, "host", None) or \
        getattr(instance, "_host", None)
    apikey = raw.get("apikey") or getattr(conf, "apikey", None) or \
        getattr(instance, "_apikey", None)
    username = raw.get("username") or getattr(conf, "username", None) or ""
    if not host or not apikey:
        return None
    return {
        "name": getattr(conf, "name", None) or getattr(service, "name", None),
        "host": str(host),
        "apikey": str(apikey),
        "username": str(username),
    }


def sync_actor_profiles(host, apikey, username, profiles, image_loader=fetch_profile_image,
                        write_state=None):
    """把已命中的资料写入 Emby 现有 Person。

    仅补空白简介与缺失头像；已有简介不覆盖。每个条目独立的失败不影响
    其他条目。``profiles`` 是 actor→profile 字典。返回更新/跳过/失败计数。
    """
    host = str(host or "").strip()
    apikey = str(apikey or "").strip()
    if not host or not apikey or not profiles:
        return {"updated": 0, "skipped": 0, "failed": 0}
    base = host.rstrip("/")
    uid = _emby_user_id(base, apikey, username)
    result = {"updated": 0, "skipped": 0, "failed": 0}
    for actor, profile in profiles.items():
        try:
            person_id = _find_person_id(base, apikey, actor)
            if not person_id:
                result["skipped"] += 1
                continue
            query = urllib.parse.urlencode({"api_key": apikey})
            dto_url = f"{base}/emby/Users/{uid}/Items/{person_id}?{query}"
            dto = _request(dto_url) or {}
            changed = False
            overview = _overview_text(profile)
            if overview and not str(dto.get("Overview") or "").strip():
                dto["Overview"] = overview
                locked = list(dto.get("LockedFields") or [])
                if "Overview" not in locked:
                    locked.append("Overview")
                dto["LockedFields"] = locked
                changed = True
            need_image = bool(profile.get("image_url")) \
                and not ((dto.get("ImageTags") or {}).get("Primary"))
            image_data = None
            if need_image:
                try:
                    image_data = image_loader(profile["image_url"])
                except Exception as exc:
                    logger.warning(f"浣熊 女优头像下载失败 {actor}: {type(exc).__name__}")
            if changed:
                _request(f"{base}/emby/Items/{person_id}?{query}&reqformat=json",
                         method="POST", json_payload=dto)
            if image_data:
                encoded = base64.b64encode(image_data).decode("ascii")
                _request(
                    f"{base}/emby/Items/{person_id}/Images/Primary?{query}",
                    method="POST", raw_body=encoded.encode("ascii"),
                    content_type="image/png")
                changed = True
            if changed:
                result["updated"] += 1
                logger.info(f"浣熊 女优资料已同步到 Emby: {actor}")
                if callable(write_state):
                    try:
                        write_state(actor, {
                            "emby_person_id": person_id,
                            "overview_sha256": hashlib.sha256(
                                overview.encode("utf-8")).hexdigest()
                            if overview else "",
                        })
                    except Exception:
                        pass
            else:
                result["skipped"] += 1
        except Exception as exc:
            result["failed"] += 1
            logger.warning(f"浣熊 女优资料同步失败 {actor}: "
                           f"{type(exc).__name__} {exc}")
    return result
