# -*- coding: utf-8 -*-
"""Contained naming, catalogue-number extraction and Kodi NFO serialization.

This module is deliberately free of network, filesystem reads and MoviePilot
imports.  The 0.2.x scraper only talks to MetaTube; everything here describes
how a download entry is named locally and how the normalized metadata is
written as an NFO document.
"""
import datetime
import math
import os
import re
import tempfile
from xml.sax.saxutils import escape


VIDEO_EXTS = frozenset({
    ".avi", ".flv", ".iso", ".m2ts", ".mkv", ".mov", ".mp4",
    ".rmvb", ".ts", ".webm", ".wmv", ".mpeg", ".mpg",
})
SUBTITLE_EXTS = frozenset({
    ".srt", ".ass", ".ssa", ".vtt", ".sub", ".idx", ".sup",
})
IGNORED_EXTS = frozenset({".part", ".tmp", ".!qB", ".crdownload", ".aria2"})

_STOP_CODES = frozenset({
    "H264", "H265", "X264", "X265", "HEVC", "AVC", "AAC", "DTS",
    "WEB", "BLURAY", "DDP", "MP4", "MKV",
    # Resolution/part tags are not catalogue ids, including their common
    # glued forms (HD1080, UHD2160, PART001, DISC002, CD001, VOL003).
    "HD", "FHD", "UHD", "PART", "DISC", "CD", "VOL",
})
# Release source + resolution combinations are labels, not catalogue ids.
# They can look like ``BD-1080`` / ``DL-1080`` (from WEB-DL-1080P) after the
# standard code pattern runs, so stop prefixes alone are not sufficient.
_RELEASE_SOURCES = frozenset({
    "BD", "BR", "BDRIP", "BRRIP", "BLU", "BLURAY", "REMUX", "DVD", "DVDRIP",
    "WEB", "WEBDL", "WEBRIP", "DL", "HDTV", "HDRIP", "HD", "FHD", "UHD",
})
_RESOLUTION_NUMBERS = frozenset({
    "480", "576", "720", "1080", "1440", "2160", "4320",
})
_ASCII_BRACKET_RE = re.compile(r"\[[^\]]*\]")
_EPISODE_STEM_RE = re.compile(
    r"^(?P<base>.+?) S(?P<season>\d{1,2})E(?P<episode>\d{1,3})$")
_CD_STEM_RE = re.compile(r"^(?P<base>.+?)-CD(?P<index>\d{1,3})$", re.I)
_SPECIAL_WORD_RE = re.compile(
    r"(?:^|[ ._\-])(sp|special|bonus|extra|gift)(?:[ ._\-]?(\d{1,2}))?(?=$|[ ._\-])",
    re.I)
_PART_NUM_RE = re.compile(r"(?:cd|disc|part|vol)[ ._\-]*(\d{1,3})$", re.I)
_TAIL_NUM_RE = re.compile(r"[ ._\-](\d{1,3})$")
_FALLBACK_TECH_TOKENS = frozenset({
    "原盘压制", "压制", "中字", "中文字幕", "字幕", "无码", "有码", "破解",
    "流出", "未删减", "高清", "HD", "FHD", "UHD", "4K", "8K",
    "2160P", "1080P", "720P", "480P", "XXX",
    "X264", "X265", "H264", "H265", "HEVC", "AVC", "WEB-DL", "WEBDL",
    "MP4", "MKV", "WMV", "AVI", "MOV", "M4V",
})
_TECH_GROUP_TOKEN_RE = re.compile(
    r"(?:MP4|MKV|WMV|AVI|MOV|M4V)-[A-Za-z0-9]+", re.IGNORECASE)


def atomic_write_bytes(path, content):
    """Atomically replace a file with a fresh, fsynced inode."""
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".raccoon-meta-", dir=parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        try:
            dir_fd = os.open(parent, os.O_RDONLY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def _screen_value(text):
    value = (text or "").upper()
    return re.sub(r"^[A-Z0-9.-]+\.(?:COM|NET|ORG|CC|XYZ|TV)@", "", value)


def _code_match(value):
    match = re.search(r"FC2[- ]?(?:PPV[- ]?)?(\d{5,7})(?!\d)(?![A-Z])", value)
    if match:
        return "FC2-PPV-" + match.group(1), match.start(), match.end(), "fc2"
    # 1Pondo/Caribbeancom-style numeric ids (e.g. 022418_650 or
    # 092415_159, also when prefixed as "1Pondo-022418_650-HD").
    match = re.search(r"(?<![A-Z0-9])(\d{6})_(\d{2,3})(?![A-Z0-9])", value)
    if match:
        return (f"{match.group(1)}_{match.group(2)}",
                match.start(), match.end(), "numeric")
    # A leading technical token such as ``CD-01`` must not mask a real code
    # later in the same title.  Keep scanning within each rule, preserving
    # the rule priority (standard before hybrid before glued).
    for match in re.finditer(
            r"(?<![A-Z0-9])([A-Z]{2,6})[-_](\d{2,5})(?![0-9])", value):
        tag, number = match.group(1), match.group(2)
        if tag not in _STOP_CODES and not (
                tag in _RELEASE_SOURCES and number in _RESOLUTION_NUMBERS):
            return (f"{match.group(1)}-{match.group(2)}",
                    match.start(), match.end(), "standard")
    for match in re.finditer(
            r"(?<![A-Z0-9])(\d{2,3})([A-Z]{3,5})[-_](\d{2,5})(?![0-9])", value):
        if match.group(2) not in _STOP_CODES:
            return (f"{match.group(1)}{match.group(2)}-{match.group(3)}",
                    match.start(), match.end(), "hybrid")
    for match in re.finditer(
            r"(?<![A-Z0-9])([A-Z]{2,6})(\d{3,5})(?![0-9])(?!\.COM)", value):
        tag, number = match.group(1), match.group(2)
        if tag not in _STOP_CODES and not (
                tag in _RELEASE_SOURCES and number in _RESOLUTION_NUMBERS):
            return (f"{match.group(1)}-{match.group(2)}",
                    match.start(), match.end(), "glued")
    return None


def adult_code_of(text):
    """Extract a normalized catalogue number from a title/path component."""
    value = _screen_value(text)
    hit = _code_match(value)
    if hit:
        return hit[0]
    rescued = _ASCII_BRACKET_RE.sub("", value)
    if rescued != value:
        hit = _code_match(rescued)
        if hit:
            return hit[0]
    return None


def adult_code_conflict(text):
    """Return a second, different code carried by the same name, else None."""
    value = _screen_value(text)
    hit = _code_match(value)
    if hit is None:
        rescued = _ASCII_BRACKET_RE.sub("", value)
        if rescued == value:
            return None
        hit = _code_match(rescued)
        value = rescued
        if hit is None:
            return None
    first_code = hit[0]
    masked = value
    while True:
        found = _code_match(masked)
        if found is None:
            return None
        code, start, end, _rule = found
        if code != first_code:
            return code
        # Blank the whole matched span (keeping offsets stable) so the next
        # pass can discover another code of any type supported by _code_match:
        # FC2, numeric/1Pondo, standard, hybrid and glued.
        masked = masked[:start] + " " * (end - start) + masked[end:]


def entry_code(name):
    """Best catalogue number for a download entry name.

    For a top-level directory the directory name is authoritative.  A single
    bare video uses its stem.  Callers that feed one of several videos from a
    folder should call ``adult_code_of`` on the folder name first.
    """
    text = str(name or "")
    stem, ext = os.path.splitext(text)
    if ext.lower() in VIDEO_EXTS:
        text = stem
    return adult_code_of(text)


def episode_stem_name(base, season, episode):
    return f"{base} S{int(season):02d}E{int(episode):02d}"


# Subtitle consumers locate the language and flags from the *trailing* dot
# segments.  Inserting a collision number after those segments would turn
# ``film.chs.srt`` into ``film.chs (2).srt`` and hide the language, so
# deduplication inserts the number before the whole sidecar tail.
_SIDECAR_LANGUAGES = frozenset({
    "ar", "ara", "arabic", "ch", "chi", "chinese", "chs", "cht", "cn",
    "cs", "cze", "ces", "da", "dan", "de", "deu", "ger", "german", "dut",
    "el", "ell", "gre", "en", "eng", "english", "es", "spa", "spanish",
    "fi", "fin", "fr", "fra", "fre", "french", "he", "heb", "hi", "hin",
    "hu", "hun", "id", "ind", "it", "ita", "italian", "ja", "jap", "jpn",
    "japanese", "ko", "kor", "korean", "ms", "may", "nl", "nld", "no",
    "nor", "pl", "pol", "pt", "por", "portuguese", "ro", "rum", "ru",
    "rus", "russian", "sc", "sv", "swe", "tc", "th", "tha", "tr", "tur",
    "uk", "ukr", "vi", "vie", "zh", "zh-cn", "zh-hans", "zh-hant",
    "zh-hk", "zh-tw", "zho", "zh_cn", "zh_hans", "zh_hant", "zh_hk",
    "zh_tw",
})
_SIDECAR_MARKERS = frozenset({
    "cc", "captions", "commentary", "default", "dubtitle", "foreign",
    "forced", "full", "sdh", "signs", "songs",
})


def _is_sidecar_tail_tag(token):
    value = token.casefold()
    if value in _SIDECAR_MARKERS:
        return True
    if value in _SIDECAR_LANGUAGES:
        return True
    # Combined language selections such as ``chs&eng`` or ``zh+en``.
    parts = re.split(r"[&+,]", value)
    return len(parts) > 1 and all(part in _SIDECAR_LANGUAGES for part in parts)


def numbered_sidecar_name(name, index):
    """Add a collision number before trailing subtitle language/flag tags."""
    folder, filename = os.path.split(name)
    stem, ext = os.path.splitext(filename)
    parts = stem.split(".")
    tail = []
    while len(parts) > 1 and _is_sidecar_tail_tag(parts[-1]):
        tail.insert(0, parts.pop())
    numbered = "%s (%s)" % (".".join(parts), int(index))
    if tail:
        numbered += "." + ".".join(tail)
    result = numbered + ext
    return os.path.join(folder, result) if folder else result


def parse_episode_stem(stem):
    match = _EPISODE_STEM_RE.match(str(stem or ""))
    if not match:
        return None
    return match.group("base"), int(match.group("season")), int(match.group("episode"))


# Emby exposes at most eight video versions in one movie group.  A multi-part
# download saved with SxxExx is a TV series to Emby, so its episodes never
# appear as switchable versions of the same film.  These helpers describe the
# movie-folder form documented in Emby's Movie Naming guide:
#   <code> - 版本1.mp4, <code> - 版本2.mp4, ...
MAX_EMBY_VERSIONS = 8


def version_stem_name(base, label):
    """Movie-folder stem for one Emby version (``code - 版本1``)."""
    return f"{base} - {label}"


def version_labels(names):
    """Parallel list of stable Chinese labels for a multi-video work.

    Main parts are numbered first (版本1, 版本2, ...), followed by specials
    (特典1, 特典2, ...).  The input order is retained in the returned list;
    the labels themselves describe each part's position within its group.
    """
    classified = [classify_part_name(name) for name in names]

    def order_key(item):
        index, (_kind, num) = item
        return (num is None, num or 0, index)

    result = [None] * len(names)
    mains = [(i, classified[i]) for i in range(len(names))
             if classified[i][0] == "main"]
    specials = [(i, classified[i]) for i in range(len(names))
                if classified[i][0] == "special"]
    for number, (index, _c) in enumerate(sorted(mains, key=order_key), 1):
        result[index] = f"版本{number}"
    for number, (index, _c) in enumerate(sorted(specials, key=order_key), 1):
        result[index] = f"特典{number}"
    return result


def classify_part_name(stem):
    """("special"|"main", ordinal|None) for one part of a multi-part work."""
    text = str(stem or "")
    match = _SPECIAL_WORD_RE.search(text)
    if match:
        return "special", int(match.group(2)) if match.group(2) else None
    if any(token in text for token in ("特典", "番外")):
        return "special", None
    match = _PART_NUM_RE.search(text)
    if match:
        return "main", int(match.group(1))
    match = _TAIL_NUM_RE.search(text)
    if match:
        return "main", int(match.group(1))
    return "main", None


def episode_assignments(names):
    """Parallel list of (season, episode) for multi-part works."""
    classified = [classify_part_name(name) for name in names]

    def order_key(item):
        index, (_kind, num) = item
        return (num is None, num or 0, index)

    result = [None] * len(names)
    mains = [(i, classified[i]) for i in range(len(names)) if classified[i][0] == "main"]
    specials = [(i, classified[i]) for i in range(len(names)) if classified[i][0] == "special"]
    for episode, (index, _c) in enumerate(sorted(mains, key=order_key), 1):
        result[index] = (1, episode)
    for episode, (index, _c) in enumerate(sorted(specials, key=order_key), 1):
        result[index] = (0, episode)
    return result


def fallback_meta_from_name(name, code):
    """Best-effort metadata built only from the local entry name."""
    text = str(name or "")
    stem, ext = os.path.splitext(text)
    if ext.lower() in VIDEO_EXTS:
        text = stem
    text = re.sub(r"【[^】]*】|\[[^\]]*\]|（[^）]*）|\([^)]*\)", " ", text)
    if code:
        spellings = "|".join(re.escape(s) for s in sorted(
            {code, code.replace("-", "")}, key=len, reverse=True))
        text = re.sub("(" + spellings + r")[-_](?:UC|C|U)(?![A-Z0-9])", r"\1",
                      text, flags=re.IGNORECASE)
        text = re.sub(re.escape(code), " ", text, flags=re.IGNORECASE)
        text = re.sub(re.escape(code.replace("-", "")), " ", text, flags=re.IGNORECASE)
    text = re.sub(r"(?i)\bvol\.?\s*(\d+)", "Vol\x00\\1", text)
    tokens = [tok.replace("\x00", ".") for tok in re.split(r"[\s._·・]+", text) if tok]
    kept = [tok for tok in tokens
            if tok.upper() not in _FALLBACK_TECH_TOKENS
            and not _TECH_GROUP_TOKEN_RE.fullmatch(tok)
            and tok not in ("-", "—", "|")]
    if len(kept) >= 3 and kept[-1] == kept[0]:
        kept.pop()
    title = " ".join(kept).strip() or code
    actors = []
    if len(kept) >= 2:
        first = kept[0]
        if 2 <= len(first) <= 6 and re.fullmatch(r"[぀-ヿ一-鿿]+", first):
            actors = [first]
    return {"title": title, "actors": actors, "source": "filename"}


def _xml_safe(value):
    text = str(value or "")
    text = "".join(ch for ch in text if ch in "\t\n\r" or " " <= ch <= "\ud7ff"
                   or "\ue000" <= ch <= "\ufffd")
    return escape(text)


def _as_list(value):
    if isinstance(value, str):
        return [value] if value else []
    if isinstance(value, (list, tuple)):
        return list(value)
    return []


def serialize_nfo(meta, code, actor_thumbs=None):
    return _serialize_nfo_doc(meta, code, actor_thumbs, "movie")


def serialize_tvshow_nfo(meta, code, actor_thumbs=None, *,
                         ownership_marker=True):
    return _serialize_nfo_doc(meta, code, actor_thumbs, "tvshow",
                              ownership_marker=ownership_marker)


def serialize_episode_nfo(meta, code, season, episode, actor_thumbs=None):
    return _serialize_nfo_doc(meta, code, actor_thumbs, "episodedetails", (season, episode))


def _serialize_nfo_doc(meta, code, actor_thumbs, root, episode=None,
                       ownership_marker=False):
    meta = meta or {}
    title = _xml_safe(meta.get("title") or code)
    parts = ['<?xml version="1.0" encoding="UTF-8"?>', f"<{root}>"]
    if ownership_marker:
        parts.append("<!-- raccoonadult:tvshow:v1 -->")
    parts.append(f"<title>{title}</title>")
    original = str(meta.get("original_title") or "").strip()
    if original and original != str(meta.get("title") or ""):
        parts.append(f"<originaltitle>{_xml_safe(original)}</originaltitle>")
    if episode is not None:
        parts.append(f"<season>{int(episode[0])}</season>")
        parts.append(f"<episode>{int(episode[1])}</episode>")
    plot = str(meta.get("plot") or "").strip()
    if plot:
        parts.append(f"<plot>{_xml_safe(plot)}</plot><outline>{_xml_safe(plot)}</outline>")
    date = str(meta.get("date") or "")
    date_ok = False
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        try:
            datetime.date(int(date[0:4]), int(date[5:7]), int(date[8:10]))
            date_ok = True
        except ValueError:
            pass
    if date_ok and episode is not None:
        parts.append(f"<aired>{_xml_safe(date)}</aired>")
    elif date_ok:
        parts.append(f"<premiered>{_xml_safe(date)}</premiered><year>{_xml_safe(date[:4])}</year>")
    for key, tag in (("maker", "studio"), ("series", "set"), ("director", "director"), ("label", "label")):
        if meta.get(key):
            parts.append(f"<{tag}>{_xml_safe(meta[key])}</{tag}>")
    try:
        score = float(meta.get("score") or 0)
    except (TypeError, ValueError):
        score = 0.0
    if math.isfinite(score) and 0 < score <= 10:
        rating = f"{score:.2f}".rstrip("0").rstrip(".")
        parts.append(f"<rating>{rating}</rating>")
    if episode is None:
        source = str(meta.get("source") or "")
        if source == "metatube":
            identity = str(meta.get("metatube_id") or code).strip()
            parts.append(f'<uniqueid type="metatube">{_xml_safe(identity)}</uniqueid>')
        else:
            parts.append(f'<uniqueid type="filename">{_xml_safe(code)}</uniqueid>')
    for actor in _as_list(meta.get("actors")):
        thumb = (actor_thumbs or {}).get(actor)
        if thumb:
            parts.append(f"<actor><name>{_xml_safe(actor)}</name><type>Actor</type>"
                         f"<thumb>{_xml_safe(thumb)}</thumb></actor>")
        else:
            parts.append(f"<actor><name>{_xml_safe(actor)}</name><type>Actor</type></actor>")
    for genre in _as_list(meta.get("tags")):
        parts.append(f"<genre>{_xml_safe(genre)}</genre>")
    parts.append(f"</{root}>")
    return "\n".join(parts)
