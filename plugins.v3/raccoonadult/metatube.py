# -*- coding: utf-8 -*-
"""Optional MetaTube aggregation source (JavBus/JAV321/FANZA/FC2...).

The plugin talks to a user-run MetaTube server over its documented
REST API instead of reimplementing dozens of site scrapers in Python.
The requester is injected; importing this module never opens a socket.

A definite search/detail miss returns NOT_FOUND. Transport, protocol,
authentication and rate-limit failures raise: an error is never treated
as a miss by the organize gate.
"""
from dataclasses import dataclass
import datetime
from email.utils import parsedate_to_datetime
from enum import Enum
import ipaddress
import math
import re
import time
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple
from urllib.parse import quote, urlsplit, urlunsplit

from .metatube_features import TRANSLATION_API_NAMES
from .metadata import COVER_DOMAINS
from .summary import clean_plot


class MetatubeError(Exception):
    """Base class for sanitized MetaTube failures."""


class MetatubeAuthError(MetatubeError):
    """MetaTube or one of its upstream providers refused the request.

    HTTP 403 is not proof that the user's own access token is wrong: a
    provider detail endpoint can return 403 even when the MetaTube gateway
    itself needs no token.  Keep the response status and whether we sent a
    token so the workbench can explain the failure without blaming a token
    the user never configured.
    """

    def __init__(self, status_code: int = 0, *, had_token: bool = False) -> None:
        self.status_code = int(status_code or 0)
        self.had_token = bool(had_token)
        super().__init__("MetaTube access denied")

    def user_message(self) -> str:
        """Plain-Chinese, actionable message safe to show and persist."""
        if self.status_code == 401 and self.had_token:
            return "MetaTube 服务拒绝了访问令牌：请到设置页核对访问令牌是否与服务端一致"
        if self.status_code == 401:
            return "MetaTube 服务要求访问令牌：请到设置页填写与服务端一致的访问令牌"
        if self.status_code == 403 and not self.had_token:
            return "MetaTube 上游来源拒绝访问（HTTP 403）：未设置访问令牌时通常无需改令牌，请稍后重试或在 MetaTube 中换一个刮削来源"
        if self.status_code == 403:
            return "MetaTube 或上游来源拒绝访问（HTTP 403）：请先核对访问令牌，仍失败请稍后重试或在 MetaTube 中换一个刮削来源"
        return "MetaTube 服务或上游来源拒绝访问：请稍后重试或在 MetaTube 中换一个刮削来源"


class MetatubeRateLimitError(MetatubeError):
    """Rate limited after bounded retries."""

    def __init__(self, retry_after: Optional[float] = None) -> None:
        super().__init__("MetaTube rate limit exceeded")
        self.retry_after = retry_after


class MetatubeNetworkError(MetatubeError):
    """Connection failure, timeout or server-side failure."""

    def __init__(self) -> None:
        super().__init__("MetaTube network or service failure")


class MetatubeProtocolError(MetatubeError):
    """The server answered outside the expected JSON protocol."""

    def __init__(self) -> None:
        super().__init__("MetaTube returned an invalid response")


class _MetatubeNotFoundError(MetatubeError):
    """HTTP 404; definitive absence for the specific request."""


class MetatubeOutcomeKind(str, Enum):
    FOUND = "found"
    NOT_FOUND = "not_found"


@dataclass(frozen=True)
class MetatubeOutcome:
    kind: MetatubeOutcomeKind
    metadata: Optional[Dict[str, Any]] = None

    @property
    def found(self) -> bool:
        return self.kind is MetatubeOutcomeKind.FOUND


MAX_JSON_BYTES = 4 * 1024 * 1024
MAX_IMAGE_BYTES = 12 * 1024 * 1024


def normalize_base_url(value: Any) -> str:
    """Validate a MetaTube base URL and remove a trailing ``/v1``.

    Only an origin (optionally followed by ``/v1``) is accepted.
    Credentials, queries, fragments and unrelated paths are refused so
    the bearer token is only ever sent to the configured service root.
    Private/LAN hosts are intentional: the usual deployment is a
    container on the Docker network.
    """
    if not isinstance(value, str):
        raise ValueError("MetaTube URL must be text")
    text = value.strip()
    if not text or len(text) > 2048 or "\\" in text or "#" in text \
            or "?" in text or any(
                ord(ch) <= 32 or ord(ch) == 127 for ch in text):
        raise ValueError("Invalid MetaTube URL")
    try:
        parts = urlsplit(text)
        scheme = parts.scheme.lower()
        host = (parts.hostname or "").lower()
        if scheme not in ("http", "https") or not host \
                or parts.username is not None or parts.password is not None \
                or parts.query or parts.fragment or "%" in host:
            raise ValueError("Invalid MetaTube URL")
        if ":" in host:
            ipaddress.IPv6Address(host)
            host_text = "[" + host + "]"
        else:
            if len(host) > 253 or not all(
                    re.fullmatch(
                        r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                    for label in host.split(".")):
                raise ValueError("Invalid MetaTube host")
            host_text = host
        port = parts.port
        netloc = host_text + (":" + str(port) if port is not None else "")
        if parts.netloc.lower() != netloc:
            raise ValueError("Invalid MetaTube URL authority")
        path = parts.path.rstrip("/")
        if path not in ("", "/v1"):
            raise ValueError("MetaTube URL must point to the service root")
    except ValueError:
        raise ValueError("Invalid MetaTube URL") from None
    return scheme + "://" + netloc


def _unpadded(segment: str) -> str:
    if segment.isdigit():
        return segment.lstrip("0") or "0"
    return segment


def code_key(value: Any) -> str:
    """Catalogue code comparison key (case, FC2 spelling and padding)."""
    text = str(value or "").strip().upper()
    text = re.sub(r"^FC2[-_ ]?PPV[-_ ]?", "FC2-", text)
    text = re.sub(r"[\s_]+", "-", text)
    return "-".join(_unpadded(segment) for segment in text.split("-"))


def _code_matches(item: Mapping[str, Any], code: str) -> bool:
    wanted = code_key(code)
    if not wanted:
        return False
    for field in ("number", "id"):
        candidate = code_key(item.get(field))
        if not candidate:
            continue
        if candidate == wanted:
            return True
        if wanted.startswith("FC2-") and candidate == wanted[4:]:
            return True
    return False


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _identifier(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    return ""


def _names(value: Any) -> List[str]:
    """String lists from the API (string arrays; tolerate name objects)."""
    if not isinstance(value, (list, tuple)):
        return []
    names: List[str] = []
    for entry in value:
        if isinstance(entry, dict):
            name = _text(entry.get("name"))
        else:
            name = _text(entry)
        if name and name not in names:
            names.append(name)
    return names


def _allowed_cover_host(host: str) -> bool:
    return any(host == base or host.endswith("." + base)
               for base in COVER_DOMAINS)


def cover_url(value: Any) -> str:
    """Return an HTTPS cover URL the plugin's SSRF allowlist can fetch.

    MetaTube returns HTTP/duplicate-slash DMM URLs and images on CDNs
    outside the cover allowlist. Only an allowlisted host is normalised
    to HTTPS; everything else becomes empty so a poster miss never
    aborts the whole scrape. No DNS lookup happens here.
    """
    if not isinstance(value, str):
        return ""
    text = value.strip()
    if not text or len(text) > 4096 or "\\" in text or "#" in text \
            or any(ord(ch) <= 32 or ord(ch) == 127 for ch in text):
        return ""
    try:
        parts = urlsplit(text)
        scheme = parts.scheme.lower()
        host = (parts.hostname or "").lower()
        if scheme not in ("http", "https") or not host \
                or parts.username is not None or parts.password is not None \
                or not _allowed_cover_host(host):
            return ""
        port = parts.port
        if port not in (None, 80, 443):
            return ""
        if parts.netloc.lower() not in (
                host, host + ":80", host + ":443"):
            return ""
        if not parts.path or parts.path == "/":
            return ""
        return urlunsplit(("https", host, parts.path, parts.query, ""))
    except (TypeError, ValueError):
        return ""


def _preview_urls(value: Any) -> List[str]:
    if not isinstance(value, list):
        return []
    urls: List[str] = []
    for entry in value:
        url = cover_url(entry)
        if url and url not in urls:
            urls.append(url)
        if len(urls) >= 10:
            break
    return urls


def _trailer_url(value: Any) -> str:
    """Keep a playable HTTP(S) trailer URL; credentials are rejected."""
    if not isinstance(value, str):
        return ""
    text = value.strip()
    if not text or len(text) > 4096 or any(
            ord(ch) <= 32 or ord(ch) == 127 for ch in text):
        return ""
    try:
        parts = urlsplit(text)
        if parts.scheme.lower() not in ("http", "https") \
                or not parts.hostname or parts.username is not None \
                or parts.password is not None:
            return ""
    except (TypeError, ValueError):
        return ""
    return text


def _normalize_movie(item: Any, fallback_provider: str = "",
                     fallback_id: str = "") -> Dict[str, Any]:
    if not isinstance(item, dict):
        raise MetatubeProtocolError()
    title = _text(item.get("title"))
    provider = _identifier(item.get("provider")) or fallback_provider
    movie_id = _identifier(item.get("id")) or fallback_id
    if not title or not provider or not movie_id:
        raise MetatubeProtocolError()
    release = _text(item.get("release_date"))[:10]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", release):
        release = ""
    elif release:
        try:
            datetime.date(int(release[:4]), int(release[5:7]),
                          int(release[8:10]))
        except ValueError:
            release = ""
    runtime = item.get("runtime")
    if isinstance(runtime, bool) or not isinstance(runtime, (int, float)) \
            or not math.isfinite(float(runtime)) or runtime < 0:
        duration = 0
    else:
        duration = int(runtime)
    cover = ""
    for field in ("big_cover_url", "cover_url",
                  "big_thumb_url", "thumb_url"):
        cover = cover_url(item.get(field))
        if cover:
            break
    # Keep ``cover`` as the legacy display/backdrop candidate, but remember
    # what the official MetaTube SDK actually selects for each image kind:
    # primary = big_thumb_url -> cover_url, backdrop = big_cover_url ->
    # cover_url.  The processed /images/primary endpoint is preferred by the
    # engine; these URLs are only its raw fallback.
    primary_url = ""
    for field in ("big_thumb_url", "cover_url"):
        primary_url = cover_url(item.get(field))
        if primary_url:
            break
    backdrop_url = ""
    for field in ("big_cover_url", "cover_url"):
        backdrop_url = cover_url(item.get(field))
        if backdrop_url:
            break
    raw_score = item.get("score")
    score = 0.0
    if not isinstance(raw_score, bool) and raw_score not in (None, ""):
        try:
            value = float(raw_score)
        except (TypeError, ValueError):
            value = 0.0
        if math.isfinite(value) and 0 < value <= 5:
            score = value
    return {
        "title": title,
        "original_title": "",
        "plot": _text(item.get("summary")),
        "date": release,
        "maker": _text(item.get("maker")),
        "series": _text(item.get("series")),
        "director": _text(item.get("director")),
        "label": _text(item.get("label")),
        "cover": cover,
        "metatube_primary_url": primary_url or backdrop_url,
        "metatube_backdrop_url": backdrop_url or primary_url,
        "previews": _preview_urls(item.get("preview_images")),
        "trailer": (_trailer_url(item.get("preview_video_url"))
                    or _trailer_url(item.get("preview_video_hls_url"))),
        "actors": _names(item.get("actors")),
        "tags": _names(item.get("genres")),
        "duration": duration,
        # Provider scores are not all on the plugin's 0-5 scale.
        "score": "",
        "metatube_score": score,
        "source": "metatube",
        "metatube_provider": provider,
        "metatube_movie_id": movie_id,
        "metatube_number": _text(item.get("number"))[:200],
        "metatube_id": provider + ":" + movie_id,
    }


_FILL_FIELDS = ("actors", "plot", "cover", "date", "maker", "series",
                "tags", "duration")


def _completeness(record: Mapping[str, Any]) -> int:
    score = 0
    if record.get("actors"):
        score += 4
    if record.get("cover"):
        score += 4
    # Markup-only storefront output is not a readable synopsis and must not
    # outrank a real (even brief) plot from another exact candidate.
    if clean_plot(record.get("plot") or ""):
        score += 3
    if record.get("tags"):
        score += 2
    for key in ("duration", "maker", "series", "date"):
        if record.get(key):
            score += 1
    return score


def _merge_records(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Pick the most complete exact match and fill only its empty fields.

    This lets the FC2 provider contribute its cast from FC2DB, and the
    JAV321 provider contribute the DMM cover for a JavBus hit, without
    mixing conflicting titles or inflating a cast list.
    """
    best_index = max(range(len(records)),
                     key=lambda index: _completeness(records[index]))
    merged = dict(records[best_index])
    for record in records:
        for key in _FILL_FIELDS:
            if key == "plot":
                if clean_plot(merged.get("plot") or ""):
                    continue
                if record.get("plot") and clean_plot(record.get("plot") or ""):
                    merged["plot"] = record["plot"]
                continue
            if not merged.get(key) and record.get(key):
                value = record[key]
                merged[key] = list(value) if isinstance(value, list) else value
    previews: List[str] = []
    for record in records:
        for url in record.get("previews") or ():
            if url not in previews and len(previews) < 10:
                previews.append(url)
    merged["previews"] = previews
    # Genres are additive rather than conflicting: a detail-rich source may
    # only expose broad categories while another exact candidate carries the
    # full tag list.  Keep the winning record's order first, then append any
    # unseen genres from the remaining exact candidates.
    ordered = [records[best_index]] + [
        record for index, record in enumerate(records) if index != best_index]
    merged_tags: List[str] = []
    for record in ordered:
        for tag in record.get("tags") or ():
            if tag and tag not in merged_tags:
                merged_tags.append(tag)
    if merged_tags:
        merged["tags"] = merged_tags
    merged["metatube_providers"] = [
        record["metatube_id"] for record in records
        if record.get("metatube_id")]
    if not merged.get("metatube_score"):
        for record in records:
            if record.get("metatube_score"):
                merged["metatube_score"] = record["metatube_score"]
                break
    return merged


def _provider_allow_list(providers: Any) -> Optional[List[str]]:
    """Normalize a MetaTube provider allow-list while preserving priority.

    ``None`` or an empty selection means no restriction, matching the
    official plugin when the provider filter is off or has no entries.
    """
    if providers is None:
        return []
    values = providers.split(",") if isinstance(providers, str) else providers
    if not isinstance(values, (list, tuple)):
        raise MetatubeProtocolError()
    output: List[str] = []
    seen = set()
    for value in values:
        name = _identifier(value)
        if not name or len(name) > 128:
            raise MetatubeProtocolError()
        key = name.casefold()
        if key not in seen:
            seen.add(key)
            output.append(name)
    return output


def _provider_rank(providers: Any) -> Dict[str, int]:
    allowed = _provider_allow_list(providers)
    return {name.casefold(): index for index, name in enumerate(allowed)}


def _filter_provider_order(rows: List[Tuple[str, str]], providers: Any) -> List[Tuple[str, str]]:
    """Filter and stably order ``(provider, id)`` rows by priority list."""
    allowed = _provider_rank(providers)
    if not allowed:
        return list(rows)
    selected = [row for row in rows if row[0].casefold() in allowed]
    return sorted(selected, key=lambda row: allowed[row[0].casefold()])


class MetatubeClient:
    """MetaTube REST client with injected transport, clock and sleeper."""

    HARD_MAX_RETRIES = 3
    HARD_MAX_BACKOFF = 30.0

    def __init__(self, base_url: str, requester: Callable[..., Any],
                 token: str = "", *, clock: Callable[[], float] = time.time,
                 sleeper: Callable[[float], None] = time.sleep,
                 timeout: float = 30.0, max_retries: int = 2,
                 base_backoff: float = 1.0, max_backoff: float = 8.0) -> None:
        if not callable(requester):
            raise TypeError("requester must be callable")
        self.base_url = normalize_base_url(base_url)
        self.token = str(token or "").strip()
        self.requester = requester
        self.clock = clock
        self.sleeper = sleeper
        self.timeout = max(float(timeout), 1.0)
        self.max_retries = min(max(int(max_retries), 0),
                               self.HARD_MAX_RETRIES)
        self.base_backoff = max(float(base_backoff), 0.0)
        self.max_backoff = min(max(float(max_backoff), 0.0),
                               self.HARD_MAX_BACKOFF)

    @staticmethod
    def _header(headers: Any, name: str) -> Optional[str]:
        try:
            for key, value in headers.items():
                if str(key).lower() == name.lower():
                    return str(value)
        except Exception:
            return None
        return None

    def _retry_after_seconds(self, response: Any) -> Optional[float]:
        value = self._header(
            getattr(response, "headers", None), "Retry-After")
        if value is None:
            return None
        try:
            return max(float(value.strip()), 0.0)
        except (TypeError, ValueError):
            try:
                retry_at = parsedate_to_datetime(value)
                if retry_at.tzinfo is None:
                    retry_at = retry_at.replace(tzinfo=datetime.timezone.utc)
                return max(retry_at.timestamp() - float(self.clock()), 0.0)
            except Exception:
                return None

    def _get_once(self, path: str, params: Mapping[str, Any],
                  expect: type) -> Any:
        headers = {
            "Accept": "application/json",
            "User-Agent": "MoviePilot-RaccoonAdult",
        }
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        try:
            response = self.requester(
                "GET", self.base_url + path, params=dict(params),
                headers=headers, timeout=self.timeout,
                allow_redirects=False)
        except Exception:
            # Transport exceptions may include the URL; never leak them.
            raise MetatubeNetworkError() from None
        try:
            status = int(response.status_code)
        except (AttributeError, TypeError, ValueError):
            raise MetatubeProtocolError() from None
        if status in (401, 403):
            raise MetatubeAuthError(status, had_token=bool(self.token))
        if status == 404:
            raise _MetatubeNotFoundError()
        if status == 429:
            raise MetatubeRateLimitError(self._retry_after_seconds(response))
        if status == 408 or status >= 500:
            raise MetatubeNetworkError()
        if not 200 <= status < 300:
            raise MetatubeProtocolError()
        content_type = self._header(
            getattr(response, "headers", None), "Content-Type") or ""
        media_type = content_type.split(";", 1)[0].strip().lower()
        if media_type != "application/json" \
                and not media_type.endswith("+json"):
            raise MetatubeProtocolError()
        content = getattr(response, "content", None)
        if isinstance(content, (bytes, bytearray)) \
                and len(content) > MAX_JSON_BYTES:
            raise MetatubeProtocolError()
        try:
            payload = response.json()
        except Exception:
            raise MetatubeProtocolError() from None
        if not isinstance(payload, dict) \
                or not isinstance(payload.get("data"), expect):
            raise MetatubeProtocolError()
        return payload["data"]

    def _get(self, path: str, params: Mapping[str, Any],
             expect: type) -> Any:
        for attempt in range(self.max_retries + 1):
            try:
                return self._get_once(path, params, expect)
            except MetatubeRateLimitError as exc:
                if attempt >= self.max_retries or (
                        exc.retry_after is not None
                        and exc.retry_after > self.max_backoff):
                    raise
                delay = min(
                    exc.retry_after if exc.retry_after is not None
                    else self.base_backoff * (2 ** attempt),
                    self.max_backoff)
            except MetatubeNetworkError:
                if attempt >= self.max_retries:
                    raise
                delay = min(self.base_backoff * (2 ** attempt),
                            self.max_backoff)
            if delay:
                self.sleeper(delay)
        raise MetatubeNetworkError()

    def _binary_once(self, path: str, params: Mapping[str, Any]) -> bytes:
        headers = {
            "Accept": "image/*",
            "User-Agent": "MoviePilot-RaccoonAdult",
        }
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        try:
            response = self.requester(
                "GET", self.base_url + path, params=dict(params),
                headers=headers, timeout=self.timeout,
                allow_redirects=False)
        except Exception:
            raise MetatubeNetworkError() from None
        try:
            status = int(response.status_code)
        except (AttributeError, TypeError, ValueError):
            raise MetatubeProtocolError() from None
        if status in (401, 403):
            raise MetatubeAuthError(status, had_token=bool(self.token))
        if status == 404:
            raise _MetatubeNotFoundError()
        if status == 429:
            raise MetatubeRateLimitError(self._retry_after_seconds(response))
        if status == 408 or status >= 500:
            raise MetatubeNetworkError()
        if not 200 <= status < 300:
            raise MetatubeProtocolError()
        content_type = self._header(
            getattr(response, "headers", None), "Content-Type") or ""
        if not content_type.split(";", 1)[0].strip().lower().startswith("image/"):
            raise MetatubeProtocolError()
        content = getattr(response, "content", None)
        if isinstance(content, bytearray):
            content = bytes(content)
        if not isinstance(content, bytes) or not content \
                or len(content) > MAX_IMAGE_BYTES:
            raise MetatubeProtocolError()
        return content

    def _get_binary(self, path: str, params: Mapping[str, Any]) -> bytes:
        for attempt in range(self.max_retries + 1):
            try:
                return self._binary_once(path, params)
            except MetatubeRateLimitError as exc:
                if attempt >= self.max_retries or (
                        exc.retry_after is not None
                        and exc.retry_after > self.max_backoff):
                    raise
                delay = min(
                    exc.retry_after if exc.retry_after is not None
                    else self.base_backoff * (2 ** attempt),
                    self.max_backoff)
            except MetatubeNetworkError:
                if attempt >= self.max_retries:
                    raise
                delay = min(self.base_backoff * (2 ** attempt),
                            self.max_backoff)
            if delay:
                self.sleeper(delay)
        raise MetatubeNetworkError()

    def translate(self, text: str, *, engine: str = "googlefree",
                  options: Optional[Mapping[str, Any]] = None,
                  source: str = "auto", target: str = "zh-CN") -> str:
        """Translate text through the configured MetaTube translator.

        ``options`` carries the engine-specific SDK query aliases (API key,
        optional base URL, OpenAI model). Empty values are allowed and the
        server decides whether the selected engine has enough credentials.
        """
        if not isinstance(text, str) or not text.strip() or len(text) > 8000:
            raise MetatubeProtocolError()
        key = str(engine or "").strip().lower().replace("-", "").replace("_", "")
        api_name = TRANSLATION_API_NAMES.get(key)
        if not api_name:
            raise MetatubeProtocolError()
        for label in (source, target):
            if not isinstance(label, str) or not label.strip() or len(label) > 32 \
                    or any(ord(ch) < 32 for ch in label):
                raise MetatubeProtocolError()
        params: Dict[str, str] = {}
        for option_key, option_value in dict(options or {}).items():
            if not isinstance(option_key, str) or not option_key \
                    or not isinstance(option_value, str) \
                    or len(option_key) > 128 or len(option_value) > 4096:
                raise MetatubeProtocolError()
            params[option_key] = option_value
        params.update({"q": text, "from": source.strip(),
                       "to": target.strip(), "engine": api_name})
        data = self._get("/v1/translate", params, dict)
        translated = data.get("translated_text")
        if not isinstance(translated, str) or not translated.strip():
            raise MetatubeProtocolError()
        return translated.strip()

    def fetch_primary_image(self, provider: str, movie_id: str, *,
                            badge: str = "", quality: int = 90,
                            ratio: float = -1.0) -> bytes:
        """Fetch MetaTube's processed primary image, optionally with a badge."""
        provider_text = _identifier(provider)
        id_text = _identifier(movie_id)
        if not provider_text or not id_text or len(provider_text) > 128 \
                or len(id_text) > 255 or any(
                    ord(ch) < 32 for ch in provider_text + id_text):
            raise MetatubeProtocolError()
        if not isinstance(badge, str):
            raise MetatubeProtocolError()
        badge_text = badge.strip()
        if len(badge_text) > 2048 or any(
                ord(ch) < 32 for ch in badge_text):
            raise MetatubeProtocolError()
        try:
            quality_value = max(0, min(int(quality), 100))
        except (TypeError, ValueError):
            raise MetatubeProtocolError() from None
        try:
            ratio_value = float(ratio)
        except (TypeError, ValueError):
            raise MetatubeProtocolError() from None
        # Match the official plugin/server: any finite non-zero ratio is
        # valid, and negative values mean the server default.
        if not math.isfinite(ratio_value) or ratio_value == 0:
            ratio_value = -1.0
        params: Dict[str, str] = {
            "ratio": format(ratio_value, "g"), "pos": "-1", "auto": "false",
            "quality": str(quality_value),
        }
        if badge_text:
            params["badge"] = badge_text
        path = "/v1/images/primary/" + quote(provider_text, safe="") + "/" \
            + quote(id_text, safe="")
        return self._get_binary(path, params)

    def fetch_backdrop_image(self, provider: str, movie_id: str, *,
                             quality: int = 90) -> bytes:
        """Fetch the official backdrop (not cropped by the server).

        This is a separate endpoint from the processed primary image: the
        later image must never be reused as the backdrop.
        """
        provider_text = _identifier(provider)
        id_text = _identifier(movie_id)
        if not provider_text or not id_text or len(provider_text) > 128 \
                or len(id_text) > 255 or any(
                    ord(ch) < 32 for ch in provider_text + id_text):
            raise MetatubeProtocolError()
        try:
            quality_value = max(0, min(int(quality), 100))
        except (TypeError, ValueError):
            raise MetatubeProtocolError() from None
        path = "/v1/images/backdrop/" + quote(provider_text, safe="") + "/" \
            + quote(id_text, safe="")
        return self._get_binary(path, {"quality": str(quality_value)})

    def lookup(self, code: str, *, providers: Optional[List[str]] = None) -> MetatubeOutcome:
        """Search all configured providers, verify the code, then fetch details.

        Search results are fuzzy. Only candidates whose own ``number`` or
        ``id`` equals the requested code take part; up to four exact
        candidates are resolved with ``lazy=false`` and merged.
        """
        if not isinstance(code, str) or not code.strip():
            raise MetatubeProtocolError()
        query = code.strip()
        try:
            data = self._get("/v1/movies/search", {"q": query}, list)
        except _MetatubeNotFoundError:
            return MetatubeOutcome(MetatubeOutcomeKind.NOT_FOUND)
        candidates: List[Any] = []
        seen = set()
        for item in data:
            if not isinstance(item, dict):
                raise MetatubeProtocolError()
            if not _code_matches(item, query):
                continue
            provider = _identifier(item.get("provider"))
            movie_id = _identifier(item.get("id"))
            if not provider or not movie_id:
                continue
            identity = (provider, movie_id)
            if identity not in seen:
                seen.add(identity)
                candidates.append(identity)
        candidates = _filter_provider_order(candidates, providers)
        if not candidates:
            return MetatubeOutcome(MetatubeOutcomeKind.NOT_FOUND)

        records: List[Dict[str, Any]] = []
        errors: List[MetatubeError] = []
        live_identities = set()
        for provider, movie_id in candidates[:4]:
            path = "/v1/movies/" + quote(provider, safe="") + "/" \
                + quote(movie_id, safe="")
            try:
                item = self._get(path, {"lazy": "false"}, dict)
                records.append(_normalize_movie(item, provider, movie_id))
                live_identities.add((provider, movie_id))
            except _MetatubeNotFoundError:
                continue
            except MetatubeAuthError as exc:
                # A provider's detail endpoint can reject access (for example
                # fc2hub returns 403) while its search entry is still listed
                # and other providers return usable metadata.  Do not let one
                # unavailable provider abort the whole lookup.
                errors.append(exc)
            except MetatubeRateLimitError as exc:
                # The search endpoint already succeeded; one throttled detail
                # provider must not discard details another exact candidate
                # can still supply.  Re-raised below if every candidate fails.
                errors.append(exc)
            except MetatubeProtocolError as exc:
                errors.append(exc)
            except MetatubeNetworkError as exc:
                errors.append(exc)
        if not records:
            if errors:
                raise errors[-1]
            return MetatubeOutcome(MetatubeOutcomeKind.NOT_FOUND)
        merged = _merge_records(records)
        # A live provider can fail (or return a sparse record) while its
        # already-cached detail is still usable.  A forced overwrite must not
        # replace a rich record with the empty cast/tags of a sibling source.
        # Fill only missing live candidates from MetaTube's lazy cache; this
        # keeps fresh data first and recovers fields lost to a transient 5xx.
        if not merged.get("actors") or not merged.get("tags") \
                or not clean_plot(merged.get("plot") or ""):
            for provider, movie_id in candidates[:6]:
                if (provider, movie_id) in live_identities:
                    continue
                path = "/v1/movies/" + quote(provider, safe="") + "/" \
                    + quote(movie_id, safe="")
                try:
                    item = self._get(path, {"lazy": "true"}, dict)
                    records.append(_normalize_movie(item, provider, movie_id))
                except MetatubeError:
                    continue
            merged = _merge_records(records)
        return MetatubeOutcome(MetatubeOutcomeKind.FOUND, merged)

    def lookup_cached(self, code: str, *,
                      providers: Optional[List[str]] = None) -> MetatubeOutcome:
        """Resolve exact candidates using MetaTube's cache before live fetch.

        This is the enrichment path for an existing or freshly delivered
        synopsis, not a replacement for ``lookup``'s forced refresh.  Passing
        ``lazy=true`` lets the server return already-cached detail and only
        call the provider when necessary.  All verified candidates (up to six)
        participate so a sparse primary provider can borrow a plot from a
        richer secondary provider already returned by the same search.
        """
        if not isinstance(code, str) or not code.strip():
            raise MetatubeProtocolError()
        query = code.strip()
        try:
            data = self._get("/v1/movies/search", {"q": query}, list)
        except _MetatubeNotFoundError:
            return MetatubeOutcome(MetatubeOutcomeKind.NOT_FOUND)
        candidates: List[Tuple[str, str]] = []
        seen = set()
        for item in data:
            if not isinstance(item, dict):
                raise MetatubeProtocolError()
            if not _code_matches(item, query):
                continue
            provider = _identifier(item.get("provider"))
            movie_id = _identifier(item.get("id"))
            if not provider or not movie_id or len(provider) > 128 \
                    or len(movie_id) > 255:
                continue
            identity = (provider, movie_id)
            if identity not in seen:
                seen.add(identity)
                candidates.append(identity)
        candidates = _filter_provider_order(candidates, providers)
        if not candidates:
            return MetatubeOutcome(MetatubeOutcomeKind.NOT_FOUND)
        records: List[Dict[str, Any]] = []
        errors: List[MetatubeError] = []
        for provider, movie_id in candidates[:6]:
            path = "/v1/movies/" + quote(provider, safe="") + "/" \
                + quote(movie_id, safe="")
            try:
                item = self._get(path, {"lazy": "true"}, dict)
                records.append(_normalize_movie(item, provider, movie_id))
            except _MetatubeNotFoundError:
                continue
            except (MetatubeAuthError, MetatubeRateLimitError,
                    MetatubeProtocolError, MetatubeNetworkError) as exc:
                # One rejected/unreachable provider must not discard a cached
                # synopsis from another exact candidate.
                errors.append(exc)
        if not records:
            if errors:
                raise errors[-1]
            return MetatubeOutcome(MetatubeOutcomeKind.NOT_FOUND)
        merged = _merge_records(records)
        # A cached candidate can contain only storefront markup while a
        # sibling fails transiently.  Absence is not established: surface the
        # failure so maintenance retries instead of taking the longer
        # no-source cooldown.
        if errors and not clean_plot(merged.get("plot") or ""):
            raise errors[-1]
        return MetatubeOutcome(MetatubeOutcomeKind.FOUND, merged)

    def search(self, query: str, limit: int = 12, *,
               providers: Optional[List[str]] = None) -> List[Dict[str, Any]]:
        """List candidate movies for the manual-match picker.

        Search results are intentionally kept small and sanitized.  They
        are only suggestions: the chosen candidate is fetched again by
        provider and id before anything is written to the library.
        """
        if not isinstance(query, str):
            raise MetatubeProtocolError()
        text = query.strip()
        if not text or len(text) > 200 or any(ord(ch) < 32 for ch in text):
            raise MetatubeProtocolError()
        try:
            size = max(1, min(int(limit), 20))
        except (TypeError, ValueError):
            size = 12
        try:
            data = self._get("/v1/movies/search", {"q": text}, list)
        except _MetatubeNotFoundError:
            return []
        ordered = _filter_provider_order([
            (_identifier(item.get("provider")), _identifier(item.get("id")), item)
            for item in data if isinstance(item, dict)
        ], providers)
        order_rank = _provider_rank(providers)
        ordered.sort(key=lambda row: order_rank.get(row[0].casefold(), len(order_rank)))
        results: List[Dict[str, Any]] = []
        seen = set()
        for provider, movie_id, item in ordered:
            title = _text(item.get("title"))
            if not provider or not movie_id or not title:
                continue
            if len(provider) > 128 or len(movie_id) > 255:
                continue
            identity = (provider, movie_id)
            if identity in seen:
                continue
            seen.add(identity)
            cover = ""
            for field in ("big_cover_url", "cover_url",
                          "big_thumb_url", "thumb_url"):
                cover = cover_url(item.get(field))
                if cover:
                    break
            results.append({
                "provider": provider,
                "movie_id": movie_id,
                "number": _text(item.get("number")) or movie_id,
                "title": title,
                "date": _text(item.get("release_date"))[:10],
                "cover": cover,
                "actors": _names(item.get("actors"))[:6],
            })
            if len(results) >= size:
                break
        return results

    def search_provider(self, query: str, provider: str,
                        fallback: bool = False) -> List[Dict[str, Any]]:
        """Search one explicit provider, used by the AVBASE actor-name lookup."""
        if not isinstance(query, str) or not isinstance(provider, str):
            raise MetatubeProtocolError()
        text = query.strip()
        provider_text = _identifier(provider)
        if not text or len(text) > 200 or any(ord(ch) < 32 for ch in text) \
                or not provider_text:
            raise MetatubeProtocolError()
        try:
            data = self._get("/v1/movies/search", {
                "q": text, "provider": provider_text,
                "fallback": "true" if fallback else "false",
            }, list)
        except _MetatubeNotFoundError:
            return []
        records: List[Dict[str, Any]] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            try:
                records.append(_normalize_movie(item, provider_text, text))
            except MetatubeProtocolError:
                continue
            if len(records) >= 8:
                break
        return records

    def lookup_identity(self, provider: str, movie_id: str) -> MetatubeOutcome:
        """Fetch the detail record selected by a human from search results."""
        provider_text = _identifier(provider)
        id_text = _identifier(movie_id)
        if not provider_text or not id_text or len(provider_text) > 128 \
                or len(id_text) > 255 or any(
                    ord(ch) < 32 for ch in provider_text + id_text):
            raise MetatubeProtocolError()
        path = "/v1/movies/" + quote(provider_text, safe="") + "/" \
            + quote(id_text, safe="")
        try:
            item = self._get(path, {"lazy": "false"}, dict)
        except _MetatubeNotFoundError:
            return MetatubeOutcome(MetatubeOutcomeKind.NOT_FOUND)
        meta = _normalize_movie(item, provider_text, id_text)
        return MetatubeOutcome(MetatubeOutcomeKind.FOUND, meta)
