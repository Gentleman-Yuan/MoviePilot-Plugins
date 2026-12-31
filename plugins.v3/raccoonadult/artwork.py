# -*- coding: utf-8 -*-
"""Artwork and NFO delivery for the MetaTube-only adult pipeline.

This module is deliberately standalone: it takes every dependency as an
explicit argument, uses only stdlib logging, and never imports the old
scraper mixins or any non-MetaTube metadata source.  The only images it
ever fetches are the URLs handed to it by the caller (MetaTube's cover,
previews and optional actor avatar URLs), all through the shared
``metadata.safe_fetch_cover`` safety gate.

Public entry points
-------------------
fetch_cover(url, requester)
place_metatube_cover(requester, lib_dir, stems, root, profile, ...)
extract_frame_poster(source_video, lib_dir, stems, root, profile)
actor_thumbs / prepare_actor_thumbs / commit_actor_thumbs
write_metadata_files(lib_dir, stems, meta, code, actor_thumbs=None, ...)
write_movie_nfos / write_tv_nfos / alias_series_images
"""
import io
import logging
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from urllib.parse import urlsplit

try:  # package import
    from . import metadata as _metadata
    from .adult import (atomic_write_bytes, frame_candidate_timestamps,
                        serialize_episode_nfo, serialize_nfo,
                        serialize_tvshow_nfo)
    from .facedetect import detect_faces
    from .safety import SafetyError, validate_path, verify_written_file
    from .artwork_canonical import canonicalize_work_assets
except ImportError:  # standalone import for offline unit tests
    import metadata as _metadata
    from adult import (atomic_write_bytes, frame_candidate_timestamps,
                       serialize_episode_nfo, serialize_nfo,
                       serialize_tvshow_nfo)
    from facedetect import detect_faces
    from safety import SafetyError, validate_path, verify_written_file
    from artwork_canonical import canonicalize_work_assets

logger = logging.getLogger(__name__)

CoverFetchError = _metadata.CoverFetchError
build_poster_detail = _metadata.build_poster_detail
safe_fetch_cover = _metadata.safe_fetch_cover

FRAME_NEAR_BLACK_LUMA = 12.0
_EMBY = "emby"
_FEINIU = "feiniu"

__all__ = [
    "fetch_cover", "place_metatube_cover", "extract_frame_poster",
    "actor_thumbs", "write_metadata_files", "write_movie_nfos",
    "write_tv_nfos", "alias_series_images", "proportion_poster",
    "primary_version_stem", "FRAME_NEAR_BLACK_LUMA",
]


def _profile(value):
    return _EMBY if str(value or "").strip().lower() == _EMBY else _FEINIU


# ---------------------------------------------------------------------------
# Cover download
# ---------------------------------------------------------------------------

def fetch_cover(url, requester, *, proxies=None):
    """Fetch one allowlisted cover with the shared SSRF-safe fetcher.

    Same retry rule as the old ``_adult_fetch_cover``: a network-class
    failure (``CoverFetchError.status is None``) is retried once on the
    same route; a definitive origin HTTP answer is never retried.
    """
    transport = None if proxies else "pinned"
    for attempt in range(2):
        try:
            return safe_fetch_cover(
                url, requester, proxies=proxies, transport=transport,
                allow_fake_ip=True)
        except CoverFetchError as exc:
            if exc.status is not None or attempt:
                raise


def _fetch_or_none(url, requester):
    """Best-effort image fetch: logs and returns None on any failure."""
    try:
        return fetch_cover(url, requester)
    except Exception as exc:  # CoverFetchError and transport failures
        logger.warning("封面下载失败 (%s): %s", type(exc).__name__, exc)
        return None


# ---------------------------------------------------------------------------
# Proportion-first jacket crop (pure helpers, moved from the old cover mixin)
# ---------------------------------------------------------------------------

def _proportion_cover_box(rgb):
    """Peel only near-uniform strips continuous with their edge colour."""
    import numpy as np

    height, width = rgb.shape[:2]
    full = (0, 0, width, height)

    def strip_count(lines):
        seed = lines[0].mean(axis=0)
        count = 0
        for line in lines:
            if np.max(line.std(axis=0)) > 2.0 \
                    or np.max(np.abs(line.mean(axis=0) - seed)) > 4.0:
                break
            count += 1
        return count

    top = strip_count(rgb)
    if top == height:
        return full
    bottom = height - strip_count(rgb[top:][::-1])
    if top >= bottom:
        return full
    middle = rgb[top:bottom].transpose(1, 0, 2)
    left = strip_count(middle)
    if left == width:
        return full
    right = width - strip_count(middle[left:][::-1])
    if left >= right or top >= bottom:
        return full
    return left, top, right, bottom


def _proportion_black_edge(gray):
    """Leading shadow-ramp columns at one edge, capped at 8% width."""
    import numpy as np

    height, width = gray.shape
    limit = int(width * 0.08)
    if limit <= 0:
        return 0
    means = gray.mean(axis=0)

    def _third_band(rows):
        if rows.size == 0:
            return None
        t_means = rows.mean(axis=0)
        t_median = float(np.median(t_means[width // 4:3 * width // 4]))
        return (t_means < t_median * 0.55) & ((rows > 150).mean(axis=0) < 0.05)

    thirds = [gray[:height // 3], gray[height // 3:2 * height // 3],
              gray[2 * height // 3:]]
    masks = [_third_band(t) for t in thirds]
    masks = [m for m in masks if m is not None]
    if masks:
        black = masks[0].copy()
        for mask in masks[1:]:
            black &= mask
    else:
        median = float(np.median(means[width // 4:3 * width // 4]))
        black = (means < median * 0.55) & ((gray > 150).mean(axis=0) < 0.05)
    ok = np.zeros(width, dtype=bool)
    for i in range(width):
        if not black[i]:
            continue
        if i < 3 or (i + 2 < width and means[i + 2] > means[i] + 2.0):
            ok[i] = True
    start = 0
    while start < min(2, limit) and not ok[start]:
        start += 1
    if start >= limit or not ok[start]:
        return 0
    end = start
    while end < limit and ok[end]:
        end += 1
    return end


def proportion_poster(data):
    """RT63 jacket v3: ``(poster_bytes, detail)`` or ``(None, detail)``.

    The box must measure as a DVD/Blu-ray jacket and the predicted spine
    neighbourhood (0.524 origin) must carry enough gradient evidence;
    otherwise the caller falls back to ``build_poster_detail``.
    """
    detail = {"source_size": None, "box": None, "family": None,
              "ratio": None, "confirmation": None, "window": None,
              "crop_box": None, "trim": None, "black_trim": None,
              "reason": "error"}
    try:
        import numpy as np
        from PIL import Image, JpegImagePlugin

        with Image.open(io.BytesIO(data)) as image:
            width, height = image.size
            detail["source_size"] = [width, height]
            if width * height > 50_000_000 or width < 3 or height < 1:
                return None, detail
            image.load()
            rgb = image.convert("RGB")
            box = _proportion_cover_box(np.asarray(rgb, dtype=np.float32))
            detail["box"] = list(box)
            bx, by, right, bottom = box
            bw, bh = right - bx, bottom - by
            ratio = bw / bh
            detail["ratio"] = ratio
            if 1.45 <= ratio <= 1.52:
                detail["family"] = "dvd"
            elif 1.75 <= ratio <= 1.85:
                detail["family"] = "bluray"
            else:
                detail["reason"] = "ratio_reject"
                return None, detail

            gray = np.asarray(rgb.crop(box).convert("L"), dtype=np.float32)
            gradient = np.abs(np.diff(gray, axis=1)).mean(axis=0)
            gradient = np.convolve(gradient, np.ones(3) / 3, mode="same")
            margin = int(bw * 0.04)
            interior = gradient[margin:len(gradient) - margin]
            global_max = float(interior.max()) if interior.size else 0.0
            predicted = int(bw * 0.524)
            radius = int(bw * 0.03)
            nearby = gradient[max(margin, predicted - radius):
                              min(len(gradient) - margin,
                                  predicted + radius + 1)]
            confidence = (float(nearby.max()) / global_max
                          if global_max > 0 and nearby.size else 0.0)
            detail["confirmation"] = confidence
            if confidence < 0.4:
                detail["reason"] = "spine_reject"
                return None, detail

            left = predicted + 2
            window = gray[:, left:]
            trim_left = _proportion_black_edge(window)
            window = window[:, trim_left:]
            trim_right = _proportion_black_edge(window[:, ::-1])
            x0, x1 = bx + left + trim_left, right - trim_right
            crop_box = (x0, by, x1, bottom)
            detail.update(window=[x0, x1], crop_box=list(crop_box),
                          trim=[2 + trim_left, trim_right],
                          black_trim=[trim_left, trim_right])
            poster = image.crop(crop_box)
            out = io.BytesIO()
            options = {}
            if image.info.get("icc_profile"):
                options["icc_profile"] = image.info["icc_profile"]
            if image.format == "JPEG":
                options["quality"] = 88
                options["subsampling"] = JpegImagePlugin.get_sampling(image)
            poster.save(out, format=image.format, **options)
            detail["reason"] = "ok"
            return out.getvalue(), detail
    except Exception as exc:
        detail["reason"] = "error"
        detail["error"] = str(exc)
        return None, detail


# ---------------------------------------------------------------------------
# Image path / alias helpers
# ---------------------------------------------------------------------------

def _validate(target, root):
    validate_path(target, root, include_root=False)


def _atomic_link_verified(source, target, root, source_stat):
    """Atomically replace ``target`` with a verified hard link to ``source``.

    The new link is built under a fresh temporary name in the target's
    directory and verified before ``os.replace`` publishes it.  A failure at
    any point leaves an existing target untouched and removes our temporary
    link.  Callers must not apply fallible checks to ``target`` after this
    returns: the replacement is already committed.
    """
    _validate(target, root)
    parent = os.path.dirname(target)
    os.makedirs(parent, exist_ok=True)
    identity = (source_stat.st_dev, source_stat.st_ino)
    temporary = None
    for _ in range(16):
        candidate = os.path.join(
            parent, ".raccoon-link-" + uuid.uuid4().hex + ".tmp")
        _validate(candidate, root)
        try:
            os.link(source, candidate)
        except FileExistsError:
            continue
        temporary = candidate
        break
    if temporary is None:
        raise FileExistsError("无法分配临时硬链接名: " + target)
    try:
        verify_written_file(temporary, root, identity)
        os.replace(temporary, target)
    except BaseException:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise


def _link_verified(source, target, root, *, replace=True):
    """Hard-link ``source`` at ``target`` after validating the target.

    Replacements publish a verified temporary hard link with ``os.replace``,
    so an existing alias/NFO survives link, verification or replace errors.
    Non-replacing links keep create-if-missing semantics.
    """
    source_stat = os.lstat(source)
    _validate(target, root)
    if replace:
        _atomic_link_verified(source, target, root, source_stat)
        return True
    if os.path.lexists(target):
        return False
    os.makedirs(os.path.dirname(target), exist_ok=True)
    try:
        os.link(source, target)
    except FileExistsError:
        return False
    verify_written_file(
        target, root, (source_stat.st_dev, source_stat.st_ino))
    return True


def _write_new_image(target, payload, root, *, replace=False):
    """原子写入并校验图片；默认绝不覆盖已有路径。

    ``replace=True`` 仅用于用户明确触发的重新整理：只覆盖普通文件，符号链接、
    目录或其他特殊路径一律拒绝，避免沿链接写出允许目录之外。
    """
    _validate(target, root)
    if os.path.lexists(target):
        if not replace:
            return False
        if os.path.islink(target) or not os.path.isfile(target):
            raise SafetyError("拒绝覆盖非普通封面文件：" + target)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    atomic_write_bytes(target, payload)
    verify_written_file(target, root)
    return True


def _unlink_disguised(path, root):
    """移除旧别名，但先改成 .tmp 再删除，避免下载源联动清理误删同 inode 新图。

    某些下载监控插件按 inode 记录文件。封面刷新时新图会复用旧别名的 inode，
    直接 unlink 其中一个名字会被误判为“源文件被删除”，进而清掉同 inode 的
    全部别名。先在同一目录改名成被监控插件忽略的临时后缀，再删除临时名，
    就不再产生针对正式文件名的删除事件。
    """
    _validate(path, root)
    temp = os.path.join(
        os.path.dirname(path),
        ".raccoon-unlink-" + uuid.uuid4().hex + ".tmp")
    try:
        os.rename(path, temp)
    except FileNotFoundError:
        return
    try:
        os.unlink(temp)
    except FileNotFoundError:
        pass


_GENERATED_SPECIAL_STEM_RE = re.compile(r"(?: - 特典\d+| S00E\d+)$")


def _is_generated_special_stem(stem):
    leaf = os.path.basename(str(stem).rstrip("/\\"))
    return bool(_GENERATED_SPECIAL_STEM_RE.search(leaf))


def _main_first_stems(stems):
    """Stable partition: every main part precedes every generated special."""
    values = [str(stem) for stem in (stems or []) if str(stem)]
    mains = [stem for stem in values if not _is_generated_special_stem(stem)]
    specials = [stem for stem in values if _is_generated_special_stem(stem)]
    return mains + specials


def primary_version_stem(stems):
    """Anchor folder artwork on a main version, never on a generated special.

    ``version_labels`` deliberately keeps the caller's order, and a migrated
    SxxExx work can have its special before its main parts.  Emby folder
    aliases must not inherit that order.  Only names generated by this
    plugin carry the exact ``" - 特典N"`` suffix (TV-form specials use
    ``S00Exx``); a work with nothing but specials still uses its first entry.
    """
    values = [str(stem) for stem in (stems or []) if str(stem)]
    for stem in values:
        if not _is_generated_special_stem(stem):
            return stem
    return values[0] if values else ""


def _primary_version_first(stems):
    values = [str(stem) for stem in (stems or []) if str(stem)]
    anchor = primary_version_stem(values)
    if not anchor:
        return []
    remaining = list(values)
    remaining.remove(anchor)
    return [anchor] + remaining


def _alias_emby_images(lib_dir, stem, root, profile, *, folder_aliases=True,
                       alias_out=None):
    """Expose one stem's artwork under Emby's names (hard links).

    Emby matches a movie's backdrop to ``<stem>-fanart.jpg``.  Multi-video
    works are separate Movie entries in an Emby movie library, so every stem
    needs its own fanart alias, not only the first one.  Folder-level aliases
    are created from the first stem only.
    """
    if _profile(profile) != _EMBY:
        return
    stem_base = os.path.basename(str(stem).rstrip("/\\"))
    poster = os.path.join(lib_dir, stem_base + "-poster.jpg")
    jacket = os.path.join(lib_dir, stem_base + ".jpg")
    fanart = os.path.join(lib_dir, stem_base + "-fanart.jpg")
    folder_backdrop = os.path.join(lib_dir, "backdrop.jpg")
    if folder_aliases and os.path.lexists(poster):
        for alias in ("poster.jpg", "folder.jpg"):
            target = os.path.join(lib_dir, alias)
            _link_verified(poster, target, root)
            if alias_out is not None:
                alias_out.append(target)
    if os.path.lexists(jacket):
        _link_verified(jacket, fanart, root)
        if alias_out is not None:
            alias_out.append(fanart)
        if folder_aliases:
            _link_verified(jacket, folder_backdrop, root)
            if alias_out is not None:
                alias_out.append(folder_backdrop)
        # Emby prefers Feiniu's same-name jacket in the Primary slot.
        # Remove it through a temporary name: a direct unlink can trigger a
        # source-file watcher to purge the new aliases sharing this inode.
        _unlink_disguised(jacket, root)
    elif folder_aliases and os.path.lexists(fanart):
        # The caller passes the main-version anchor first.  Its backdrop
        # replaces a stale special/episode backdrop from an older layout;
        # keeping a root alias merely because it already exists leaves Emby
        # showing the wrong picture forever.
        _link_verified(fanart, folder_backdrop, root)
        if alias_out is not None:
            alias_out.append(folder_backdrop)


def _cleanup_feiniu_folder(lib_dir, root, profile):
    """Under Feiniu, drop a legacy folder-level cover if one lingers."""
    if _profile(profile) != _FEINIU:
        return
    legacy = os.path.join(lib_dir, "folder.jpg")
    if not os.path.lexists(legacy):
        return
    try:
        _unlink_disguised(legacy, root)
    except (OSError, SafetyError):
        logger.warning("旧 folder.jpg 清理失败: %s", legacy)


def _preview_poster(previews, code, requester):
    """Poster from preview stills when no MetaTube primary cover exists.

    A preview may only be cropped when the face detector reports a usable
    face.  A still explicitly reported faceless (or one whose crop fails
    the post-crop face re-check) is never cut into a portrait guess: the
    loop moves on, and when no preview can be cropped the first downloadable
    preview is kept whole as ``"original-preview"`` (a landscape still
    stays a landscape image instead of being forced into a portrait crop).
    Only when no preview could be downloaded at all does this return None,
    letting the caller continue to the local frame branch.
    """
    fallback = None
    for url in list(previews or [])[:6]:
        try:
            data = fetch_cover(url, requester)
        except Exception as exc:
            logger.warning("预览图下载失败 (%s): %s", type(exc).__name__, exc)
            continue
        if not data:
            continue
        if fallback is None:
            fallback = data
        faces = detect_faces(data)
        if not faces:
            # Explicitly faceless ([]) or detector unavailable (None):
            # never crop without a usable face.
            continue
        poster, kind, detail = build_poster_detail(data, code, faces)
        if kind in ("original", "nocrop"):
            continue
        if kind != "asis":
            poster_faces = detect_faces(poster)
            if poster_faces is not None and not poster_faces:
                continue
        return poster, kind + "-preview", detail
    if fallback is not None:
        detail = {"source_size": None, "window": None,
                  "reason": "faceless_preview"}
        try:
            from PIL import Image
            with Image.open(io.BytesIO(fallback)) as image:
                detail["source_size"] = list(image.size)
        except Exception:
            pass
        return fallback, "original-preview", detail
    return None


def _official_cover_poster(data, code=None):
    """Extract one face-bearing front portrait from a raw official cover.

    MetaTube's raw ``cover_url`` can be a landscape DVD/BD jacket with a
    collage or back cover on the left and the real front portrait on the
    right (or a landscape still).  The processed ``cover_override`` is
    already a final portrait and does not come through this helper.

    Returns ``(poster_bytes, provenance)``.  Anything uncertain is kept
    untouched: portrait art, faceless stills, detector failure, suspect
    jackets and crops which lose their face.  The original bytes remain the
    backdrop; only ``-poster.jpg`` may use the single-front rendition.
    """
    try:
        import io
        from PIL import Image
        with Image.open(io.BytesIO(data)) as image:
            width, height = image.size
            if width <= 0 or height <= 0 or width <= height or width / height <= 0.74:
                return data, "original"
            image.load()
            rgb = image.convert("RGB")
        faces = detect_faces(data)

        # Only a positively located front panel is allowed to produce a
        # faceless poster.  A plain landscape still with no face stays whole.
        layout = _metadata.jacket_layout(rgb)
        if layout is not None and layout.get("suspect"):
            return data, "original"
        panel = _metadata.front_panel_left(rgb)
        positive_wrap = layout is not None or (
            panel is not None and panel[1])
        if not faces and not positive_wrap:
            return data, "original"

        candidate, kind, detail = build_poster_detail(data, code, faces or None)
        if kind in ("asis", "original", "nocrop"):
            return data, "original"
        # build_poster_detail already vetoes windows; the still path is not
        # veto-checked, so apply the extra guard before accepting it here.
        if not (detail or {}).get("panel_confident"):
            with Image.open(io.BytesIO(candidate)) as candidate_image:
                if _metadata.poster_spine_veto(
                        candidate_image.convert("RGB")) is not None:
                    return data, "original"
        if faces and kind != "asis":
            poster_faces = detect_faces(candidate)
            if not poster_faces:
                return data, "original"
        return candidate, kind
    except Exception as exc:
        logger.warning("官方封面智能裁切失败，保留原图 (%s): %s",
                       type(exc).__name__, exc)
        return data, "original"


# ---------------------------------------------------------------------------
# MetaTube cover placement
# ---------------------------------------------------------------------------

def place_metatube_cover(requester, lib_dir, stems, root, profile="feiniu",
                         cover_url=None, previews=None, code=None, name=None,
                         *, source_video=None, tool_runner=None,
                         cover_override=None, backdrop_override=None,
                         cover_bytes=None, refresh_existing=False,
                         alias_out=None):
    """Place artwork for one work using ONLY its MetaTube cover/previews.

    Returns the poster provenance string (``prop``, ``face``, ``original``,
    ``frame``, ...), or None when no cover could be produced.  Download
    failures never propagate; filesystem safety violations during the write
    phase do (fail closed).  Existing cover files are never overwritten in
    the normal placement path.  ``refresh_existing`` is the explicit,
    operator-triggered repair path for artwork this plugin placed earlier.
    """
    stems = _primary_version_first(stems)
    if not stems:
        return None
    override = (bytes(cover_override)
                if isinstance(cover_override, (bytes, bytearray)) else b"")
    backdrop = (bytes(backdrop_override)
                if isinstance(backdrop_override, (bytes, bytearray)) else b"")
    prefetched_cover = (bytes(cover_bytes)
                        if isinstance(cover_bytes, (bytes, bytearray)) else b"")

    if override:
        # MetaTube's processed primary endpoint already returns the final
        # portrait poster.  Do not run a second crop/jacket guess on it.
        poster_bytes, poster_source = override, "primary"
        backdrop_bytes = backdrop or poster_bytes
        first = {}
        wrote_any = False
        wrote_poster = False
        for stem in stems:
            for suffix, payload in (("-poster.jpg", poster_bytes),
                                    (".jpg", backdrop_bytes)):
                target = stem + suffix
                _validate(target, root)
                if refresh_existing:
                    if suffix == ".jpg" and not backdrop and (
                            os.path.isfile(stem + ".jpg")
                            or os.path.isfile(stem + "-fanart.jpg")):
                        # Poster repair can succeed while the separate
                        # backdrop endpoint is temporarily unavailable.
                        # Keep the existing artwork in that case.
                        continue
                    if os.path.lexists(target) and not os.path.isfile(target):
                        raise SafetyError("拒绝覆盖非普通封面文件：" + target)
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    atomic_write_bytes(target, payload)
                    verify_written_file(target, root)
                    first[suffix] = target
                    wrote_any = True
                    wrote_poster = wrote_poster or suffix == "-poster.jpg"
                elif not os.path.lexists(target):
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    if suffix not in first:
                        atomic_write_bytes(target, payload)
                        verify_written_file(target, root)
                        first[suffix] = target
                        wrote_any = True
                        wrote_poster = wrote_poster or suffix == "-poster.jpg"
                    else:
                        _link_verified(first[suffix], target, root, replace=False)
        for index, stem in enumerate(stems):
            _alias_emby_images(lib_dir, stem, root, profile,
                               folder_aliases=(index == 0), alias_out=alias_out)
        _cleanup_feiniu_folder(lib_dir, root, profile)
        # 普通投递遇到已有海报时一个字节都没写，不能把旧图（可能是抽帧）
        # 重新标记成官方 primary。只有调用方要求刷新或确实写入才报告来源。
        return poster_source if (refresh_existing or wrote_poster) else None
    if prefetched_cover:
        cover_bytes = prefetched_cover
    else:
        if not isinstance(cover_url, str) or not cover_url.strip():
            return None
        cover_url = cover_url.strip()
        try:
            cover_bytes = fetch_cover(cover_url, requester)
        except Exception as exc:
            logger.warning("MetaTube 封面下载失败 (%s): %s",
                           type(exc).__name__, exc)
            return None
    if not cover_bytes:
        return None

    # The raw MetaTube cover is often a landscape DVD jacket (collage/back
    # cover on the left, the real front portrait on the right).  When it is
    # already portrait, or contains no safely detectable face, keep it whole.
    # A face-bearing landscape cover may use the existing conservative poster
    # builder to extract a single front portrait; the original landscape is
    # still kept untouched for the backdrop.  Never replace official artwork
    # with a video frame here: primary 404 and frame extraction are separate
    # failures and only the caller's None branch may fall back to a frame.
    poster_bytes, source = _official_cover_poster(cover_bytes, code)
    backdrop_bytes = backdrop or cover_bytes

    # Place <stem>-poster.jpg and <stem>.jpg without replacing existing files,
    # unless this is the explicit repair path for previously placed artwork.
    first = {}
    wrote_any = False
    wrote_poster = False
    for stem in stems:
        for suffix, payload in (("-poster.jpg", poster_bytes),
                                (".jpg", backdrop_bytes)):
            target = stem + suffix
            _validate(target, root)
            if refresh_existing:
                if os.path.lexists(target) and not os.path.isfile(target):
                    raise SafetyError("拒绝覆盖非普通封面文件：" + target)
                os.makedirs(os.path.dirname(target), exist_ok=True)
                atomic_write_bytes(target, payload)
                verify_written_file(target, root)
                first[suffix] = target
                wrote_any = True
                wrote_poster = wrote_poster or suffix == "-poster.jpg"
                continue
            if os.path.lexists(target):
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            if suffix not in first:
                atomic_write_bytes(target, payload)
                verify_written_file(target, root)
                first[suffix] = target
                wrote_any = True
                wrote_poster = wrote_poster or suffix == "-poster.jpg"
            else:
                _link_verified(first[suffix], target, root, replace=False)

    for index, stem in enumerate(stems):
        _alias_emby_images(lib_dir, stem, root, profile,
                           folder_aliases=(index == 0), alias_out=alias_out)
    _cleanup_feiniu_folder(lib_dir, root, profile)
    return source if (refresh_existing or wrote_poster) else None


def place_preview_poster(requester, lib_dir, stems, root, profile="feiniu",
                         previews=None, code=None, *, alias_out=None,
                         refresh_existing=False):
    """Place a preview still only when no official MetaTube cover exists.

    Face-bearing previews may be cropped to a portrait poster by
    :func:`_preview_poster`; an explicitly faceless preview or a failed
    post-crop face check falls back to the complete still.  Nothing is
    written when no preview can be downloaded.  ``refresh_existing`` allows
    an explicit reprocess to replace previously placed fallback artwork.
    """
    stems = _primary_version_first(stems)
    if not stems:
        return None
    selected = _preview_poster(previews, code, requester)
    if not selected:
        return None
    poster_bytes, source, _detail = selected
    first = {}
    wrote_any = False
    for stem in stems:
        for suffix in ("-poster.jpg", ".jpg"):
            target = stem + suffix
            _validate(target, root)
            if refresh_existing:
                _write_new_image(target, poster_bytes, root, replace=True)
                wrote_any = True
                continue
            if os.path.lexists(target):
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            if suffix not in first:
                atomic_write_bytes(target, poster_bytes)
                verify_written_file(target, root)
                first[suffix] = target
                wrote_any = True
            else:
                _link_verified(first[suffix], target, root, replace=False)
    for index, stem in enumerate(stems):
        _alias_emby_images(lib_dir, stem, root, profile,
                           folder_aliases=(index == 0), alias_out=alias_out)
    _cleanup_feiniu_folder(lib_dir, root, profile)
    return source if wrote_any else None


# ---------------------------------------------------------------------------
# Frame extraction
# ---------------------------------------------------------------------------

def _tool_run(argv, timeout, tool_runner=None):
    if tool_runner is not None:
        return tool_runner(argv, timeout)
    return subprocess.run(argv, capture_output=True, timeout=timeout)


def _probe_duration(ffprobe, video, tool_runner=None):
    """Container duration in seconds via ffprobe, or None."""
    try:
        proc = _tool_run(
            [ffprobe, "-v", "error", "-show_entries",
             "format=duration", "-of",
             "default=noprint_wrappers=1:nokey=1", video],
            timeout=30, tool_runner=tool_runner)
        if proc.returncode != 0:
            return None
        return float(proc.stdout.decode("utf-8", "replace").strip())
    except Exception:
        return None


def _grab_frame(ffmpeg, video, ts, target, width=None, tool_runner=None):
    """Grab one frame at ``ts`` seconds into ``target`` as JPEG."""
    argv = [ffmpeg, "-ss", f"{ts:.2f}", "-i", video, "-frames:v", "1"]
    if width:
        argv += ["-vf", f"scale={width}:-2"]
    argv += ["-q:v", "4", "-y", target]
    try:
        proc = _tool_run(argv, timeout=90, tool_runner=tool_runner)
        return proc.returncode == 0 and os.path.isfile(target) \
            and os.path.getsize(target) > 0
    except Exception:
        return False


def _frame_mean_luma(data):
    """Mean luminance (0-255), measured on a 64px thumbnail, or None."""
    try:
        from PIL import Image, ImageStat
        with Image.open(io.BytesIO(data)) as image:
            gray = image.convert("L")
            gray.thumbnail((64, 64))
            return ImageStat.Stat(gray).mean[0]
    except Exception:
        return None


def _frame_probe_faces(data):
    """Faces in a probe frame as fractions of its size.

    Returns a list when the detector is available (an empty list means the
    detector positively reported no face), and None when the detector is
    unavailable or the frame cannot be read (the face state is unknown).
    """
    faces = detect_faces(data)
    if faces is None:
        return None
    try:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as image:
            width, height = image.size
    except Exception:
        return None
    if width <= 0 or height <= 0:
        return None
    return [(f[0] / width, f[1] / height, f[2] / width,
             f[3] / height, f[4]) for f in faces]


def _frame_poster_images(frame, faces=None):
    """``(poster, fanart, has_face)`` for one extracted frame.

    A crop requires a usable face.  When the detector positively reported
    no face (``[]`` or ``False``) the frame is never cropped: both poster
    and fanart stay the complete frame, so a landscape frame remains the
    whole landscape image instead of a forced portrait cut.  A non-portrait
    source (width <= height) is likewise kept whole.

    ``faces`` are normalised ``(x, y, w, h, score)`` fractions from the
    probe frame.  ``None`` or a bare ``True`` (legacy callers without
    usable face geometry) keeps the previous safe centre crop.  A crop
    that fails verification or loses its face on re-check degrades to
    the complete frame, never to an empty image.
    """
    try:
        from PIL import Image
        with Image.open(io.BytesIO(frame)) as image:
            image.verify()
    except Exception:
        return None
    has_face = bool(faces)
    faceless = faces is False or (
        isinstance(faces, (list, tuple)) and not faces)
    try:
        from PIL import Image
        with Image.open(io.BytesIO(frame)) as image:
            image.load()
            width, height = image.size
            if faceless or width <= height:
                return frame, frame, has_face
            rgb = image.convert("RGB")
            target = round(height * _metadata.POSTER_WINDOW_RATIO)
            faces_px = []
            if isinstance(faces, (list, tuple)):
                for face in faces:
                    if not isinstance(face, (list, tuple)) or len(face) < 4:
                        continue
                    try:
                        x, y, fw, fh = (float(v) for v in face[:4])
                        score = float(face[4]) if len(face) > 4 else 1.0
                    except (TypeError, ValueError):
                        continue
                    if fw <= 0 or fh <= 0:
                        continue
                    faces_px.append((x * width, y * height,
                                     fw * width, fh * height, score))
            window = None
            if faces_px:
                window = _metadata.face_window(
                    width, height, faces_px, zone=False)
                # A face-wide escape keeps more horizontal scenery, but a
                # landscape result would reintroduce the portrait bars.
                if window is not None and window[1] - window[0] != target:
                    window = None
                if window is None:
                    largest = max(faces_px, key=lambda f: f[2] * f[3])
                    centre = largest[0] + largest[2] / 2
                    x0 = min(max(round(centre - target / 2), 0),
                             width - target)
                    window = (x0, x0 + target)
            else:
                x0 = max(0, (width - target) // 2)
                window = (x0, x0 + target)
            x0, x1 = window
            out = io.BytesIO()
            rgb.crop((x0, 0, x1, height)).save(
                out, "JPEG", quality=88)
            poster = out.getvalue()
            with Image.open(io.BytesIO(poster)) as check:
                check.verify()
            if faces_px:
                checked = detect_faces(poster)
                if checked is not None and not checked:
                    # The crop lost the face: keep the whole frame.
                    return frame, frame, has_face
            return poster, frame, has_face
    except Exception as exc:
        logger.warning("抽帧海报裁切失败，保留整帧 (%s): %s",
                       type(exc).__name__, exc)
        return frame, frame, has_face


def _extract_frame_bytes(ffmpeg, ffprobe, video, tool_runner=None):
    """``(frame_bytes, normalised_faces)`` for one frame, or None.

    ``normalised_faces`` is the probe's list of face boxes as image
    fractions, or None when the selected frame had no reported face.
    """
    duration = _probe_duration(ffprobe, video, tool_runner) if ffprobe else None
    probes = []
    face_hit = None
    saw_faceless = False
    with tempfile.TemporaryDirectory(prefix="raccoon-frame-") as tmp:
        for index, ts in enumerate(frame_candidate_timestamps(duration)):
            probe = os.path.join(tmp, f"probe{index}.jpg")
            if not _grab_frame(ffmpeg, video, ts, probe, width=320,
                               tool_runner=tool_runner):
                continue
            try:
                with open(probe, "rb") as fh:
                    data = fh.read()
            except OSError:
                continue
            probes.append((ts, data, _frame_mean_luma(data)))
            normalised = _frame_probe_faces(data)
            if normalised is None:
                continue
            if normalised:
                face_hit = (ts, normalised)
                break
            saw_faceless = True
        if not probes:
            return None
        if face_hit is not None:
            chosen, normalised = face_hit
        else:
            # Detector available and positively faceless -> [] (keep whole);
            # detector unavailable -> None (legacy centre-crop path).
            normalised = [] if saw_faceless else None
            chosen = next(
                (ts for ts, _data, luma in probes
                 if luma is not None and luma >= FRAME_NEAR_BLACK_LUMA),
                probes[0][0])
        data = None
        full = os.path.join(tmp, "frame.jpg")
        if _grab_frame(ffmpeg, video, chosen, full, tool_runner=tool_runner):
            try:
                with open(full, "rb") as fh:
                    data = fh.read()
            except OSError:
                data = None
        if data is None:
            for ts, probe_data, _luma in probes:
                if ts == chosen:
                    data = probe_data
                    break
            else:
                data = probes[0][1]
        return data, normalised


def _frame_poster_bytes(source_video, tool_runner=None):
    """Portrait face-bearing frame poster of the source video, or None."""
    try:
        if not source_video:
            return None
        if not os.path.isfile(source_video) or os.path.islink(source_video):
            return None
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            return None
        extracted = _extract_frame_bytes(
            ffmpeg, shutil.which("ffprobe"), str(source_video), tool_runner)
        if not extracted:
            return None
        frame, faces = extracted
        if not faces:
            return None
        built = _frame_poster_images(frame, faces)
        if not built:
            return None
        return built[0]
    except Exception as exc:
        logger.warning("抽帧候选失败 (%s): %s", type(exc).__name__, exc)
        return None


def extract_frame_poster(source_video, lib_dir, stems, root, profile="feiniu",
                         *, tool_runner=None, alias_out=None,
                         refresh_existing=False):
    """Extract a frame from an explicit source video and write its artwork.

    The caller passes the download-side source path, so this works even
    before the library hard link exists.  Only a frame with a usable face
    is cropped to a portrait poster; a faceless or non-portrait frame is
    kept whole in both slots (landscape stays landscape).  The fanart
    always keeps the complete frame.  Returns ``{"face": bool}`` or None.
    Every failure is a warning and None so a frame problem never blocks
    metadata delivery.
    """
    stems = _primary_version_first(stems)
    try:
        if not stems or not source_video:
            return None
        if not os.path.isfile(source_video) or os.path.islink(source_video):
            return None
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            return None
        extracted = _extract_frame_bytes(
            ffmpeg, shutil.which("ffprobe"), str(source_video), tool_runner)
        if not extracted:
            return None
        frame, faces = extracted
        built = _frame_poster_images(frame, faces)
        if not built:
            return None
        poster, fanart, has_face = built
        wrote_any = False
        for stem in stems:
            wrote_any = _write_new_image(
                stem + "-poster.jpg", poster, root,
                replace=refresh_existing) or wrote_any
            wrote_any = _write_new_image(
                stem + ".jpg", fanart, root,
                replace=refresh_existing) or wrote_any
        for index, stem in enumerate(stems):
            _alias_emby_images(lib_dir, stem, root, profile,
                               folder_aliases=(index == 0), alias_out=alias_out)
        _cleanup_feiniu_folder(lib_dir, root, profile)
        return {"face": has_face} if wrote_any else None
    except Exception as exc:
        logger.warning("抽帧海报失败，不影响元数据: %s: %s",
                       type(exc).__name__, exc)
        return None


# ---------------------------------------------------------------------------
# Actor avatar pool
# ---------------------------------------------------------------------------

def _actor_filename(actor):
    safe = re.sub(r'[\\/:*?"<>|]', "_", str(actor)).strip() or "actor"
    return safe + ".jpg"


def _pooled_avatar(root, actor, *, prune=True):
    """Return a decodable pooled avatar, optionally removing a corrupt one."""
    target = os.path.join(root, ".actors", _actor_filename(actor))
    try:
        with open(target, "rb") as fh:
            data = fh.read(16 * 1024 * 1024 + 1)
    except OSError:
        return None
    if _valid_avatar(data):
        return target
    if prune:
        try:
            os.unlink(target)
        except OSError:
            pass
    return None


def _valid_avatar(data):
    """Fully verify a downloaded avatar before it enters the shared pool.

    Magic bytes alone accept truncated/corrupt files and keep reusing them.
    Bound both compressed size and decoded pixel count to avoid image bombs.
    """
    if not isinstance(data, (bytes, bytearray)) or not data \
            or len(data) > 16 * 1024 * 1024:
        return False
    try:
        from PIL import Image
        with Image.open(io.BytesIO(data)) as image:
            if image.width <= 0 or image.height <= 0 \
                    or image.width * image.height > 40_000_000:
                return False
            image.verify()
        return True
    except Exception:
        return False


def _http_url(value):
    if not isinstance(value, str):
        return ""
    text = value.strip()
    if not text:
        return ""
    try:
        parts = urlsplit(text)
    except ValueError:
        return ""
    if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
        return ""
    return text


def prepare_actor_thumbs(requester, meta, lib_dir, root, *, profiles=None):
    """Resolve reusable thumbs and download missing avatar bytes in memory.

    MetaTube normally carries no avatar URLs; in that case only an
    already-pooled local photo is reused, otherwise the actor is skipped.
    This phase never writes or removes files in the shared pool.  That makes
    the network wait safe outside an engine's delivery stop gate: a cancelled
    refresh may finish its HTTP read without leaving a new avatar behind.
    Returns ``(thumbs, pending)`` where pending entries are
    ``(actor, validated_target, image_bytes)`` for :func:`commit_actor_thumbs`.
    """
    meta = meta or {}
    avatars = meta.get("actor_avatars")
    if not isinstance(avatars, dict):
        avatars = {}
    actors_dir = os.path.join(root, ".actors")
    thumbs = {}
    pending = []
    for actor in meta.get("actors") or []:
        # Invalid cache bytes are left untouched until a replacement is
        # actually committed, so preparation has no filesystem side effects.
        pooled = _pooled_avatar(root, actor, prune=False)
        if pooled:
            thumbs[actor] = pooled
            continue
        profile = (profiles or {}).get(actor) if isinstance(profiles, dict) else None
        profile_url = _http_url((profile or {}).get("image_url"))
        data = None
        if profile_url:
            # Wikipedia portraits are not MetaTube's obfuscated CDN images,
            # so they must never pass through the MetaTube XOR decoder.
            try:
                from .actor_profiles import fetch_profile_image
                data = fetch_profile_image(profile_url)
            except Exception as exc:
                logger.warning("女优维基头像下载失败 %s: %s", actor, type(exc).__name__)
        if not data:
            url = _http_url(avatars.get(actor))
            if not url:
                continue
            data = _fetch_or_none(url, requester)
        if not data or not _valid_avatar(data):
            continue
        target = os.path.join(actors_dir, _actor_filename(actor))
        pending.append((actor, target, data))
    return thumbs, pending


def commit_actor_thumbs(root, thumbs, pending):
    """Atomically publish prepared avatar bytes into the shared actor pool.

    Call this under the delivery gate together with the NFO/state write.
    A failed write for one actor is skipped just like a failed download.
    """
    actors_dir = os.path.join(root, ".actors")
    for actor, target, data in pending:
        try:
            _validate(target, root)
            os.makedirs(actors_dir, exist_ok=True)
            atomic_write_bytes(target, data)
            verify_written_file(target, root)
            thumbs[actor] = target
        except (OSError, SafetyError) as exc:
            logger.warning("演员头像写池失败 %s: %s", actor, exc)


def actor_thumbs(requester, meta, lib_dir, root, *, profiles=None):
    """Resolve actor thumbnails from the local pool, Wiki profiles, or MetaTube.

    The profile image is an optional fallback after the pooled photo, and its
    failure never blocks metadata delivery.  A pooled photo always wins so
    repeated scrapes do not churn existing actor thumbnails.
    """
    thumbs, pending = prepare_actor_thumbs(
        requester, meta, lib_dir, root, profiles=profiles)
    commit_actor_thumbs(root, thumbs, pending)
    return thumbs


# ---------------------------------------------------------------------------
# NFO delivery (replace NFOs; covers remain non-overwriting)
# ---------------------------------------------------------------------------

def write_movie_nfos(lib_dir, stems, nfo_text, root, profile="feiniu"):
    """Write same-name movie NFOs, hard-linking extra stems and Emby's movie.nfo.

    Existing stem NFOs are replaced atomically.  Under Feiniu a legacy
    folder-level ``movie.nfo`` is removed; under Emby it is recreated as a
    hard link to the first stem NFO.  Returns the written/linked paths.
    """
    stems = [str(stem) for stem in (stems or [])]
    payload = nfo_text.encode("utf-8") if isinstance(nfo_text, str) else bytes(nfo_text)
    written = []
    for stem in stems:
        target = stem + ".nfo"
        _validate(target, root)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        atomic_write_bytes(target, payload)
        verify_written_file(target, root)
        written.append(target)
    legacy = os.path.join(lib_dir, "movie.nfo")
    if os.path.lexists(legacy):
        _validate(legacy, root)
        try:
            os.unlink(legacy)
        except OSError:
            logger.warning("旧 movie.nfo 清理失败: %s", legacy)
    return written


def alias_series_images(lib_dir, root, stems=None, *, replace_paths=()):
    """Create-if-missing folder artwork aliases for a TV-form work.

    ``stems`` are the actual episode stems in main-first priority order.
    Only the basename is used, so artwork is always read beside the library
    folder.  Without an explicit stem (legacy caller) the folder name remains
    the fallback anchor.  For each alias, the first main-part stem that
    actually has the required artwork is used; generated specials are tried
    only when no main artwork exists at all.
    """
    candidates = _main_first_stems(stems)
    anchors = []
    if candidates:
        for stem in candidates:
            leaf = os.path.basename(str(stem).rstrip("/\\"))
            if leaf and leaf not in anchors:
                anchors.append(leaf)
    if not anchors:
        anchors = [os.path.basename(os.path.normpath(lib_dir))]
    created = []
    for target_name, suffix in (("poster.jpg", "-poster.jpg"),
                                ("folder.jpg", "-poster.jpg"),
                                ("backdrop.jpg", ".jpg")):
        target = os.path.join(lib_dir, target_name)
        _validate(target, root)
        replace_existing = os.path.abspath(target) in replace_paths
        if os.path.lexists(target):
            # Normally an operator's existing folder art is sacrosanct.  An
            # explicitly listed path is a stale alias owned by this plugin:
            # rebind it to the current primary artwork instead of retaining
            # an old poster or leaving a hole after stale-file cleanup.
            if not replace_existing:
                continue
        for anchor in anchors:
            source = os.path.join(lib_dir, anchor + suffix)
            if not os.path.lexists(source):
                continue
            if _link_verified(source, target, root,
                              replace=replace_existing):
                created.append(target)
            break
        else:
            # No current artwork exists.  Do not pretend an old alias is
            # fresh; cleanup may remove it when it is recorded as ours.
            continue
    return created


def write_tv_nfos(lib_dir, episodes, tvshow_text, root, profile="feiniu",
                  *, alias_images=True, stems=None, replace_root_aliases=()):
    """Write ``tvshow.nfo`` and per-episode NFOs for a TV-form work.

    ``episodes`` maps episode stem -> NFO text/bytes.  Existing files are
    replaced atomically; a folder-level ``movie.nfo`` must not coexist and
    is removed.  For Feiniu TV-form work, series artwork aliases are created
    only when missing and anchored on ``stems`` (or the episode keys when
    omitted), main parts first.  Emby manages per-version aliases separately
    through ``_alias_emby_images`` and must not gain a root alias at NFO
    write time.
    """
    written = []
    tvshow = os.path.join(lib_dir, "tvshow.nfo")
    _validate(tvshow, root)
    os.makedirs(lib_dir, exist_ok=True)
    payload = tvshow_text.encode("utf-8") if isinstance(tvshow_text, str) else bytes(tvshow_text)
    atomic_write_bytes(tvshow, payload)
    verify_written_file(tvshow, root)
    written.append(tvshow)
    legacy = os.path.join(lib_dir, "movie.nfo")
    if os.path.lexists(legacy):
        _validate(legacy, root)
        try:
            os.unlink(legacy)
        except OSError:
            logger.warning("旧 movie.nfo 清理失败: %s", legacy)
    for stem, nfo_text in (episodes or {}).items():
        target = str(stem) + ".nfo"
        _validate(target, root)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        episode_payload = nfo_text.encode("utf-8") if isinstance(nfo_text, str) else bytes(nfo_text)
        atomic_write_bytes(target, episode_payload)
        verify_written_file(target, root)
        written.append(target)
    canonicalize_work_assets(lib_dir, list((episodes or {}).keys()), root)
    return written


def write_metadata_files(lib_dir, stems, meta, code, actor_thumbs=None, *,
                         root, profile="feiniu", episode_map=None,
                         replace_root_aliases=()):
    """Serialize and deliver NFOs for one work.

    ``episode_map`` is ``{stem: (season, episode)}`` for TV-form works;
    None/empty means movie form.  Movie NFOs are hard-linked across stems
    and (Emby only) to ``movie.nfo``; TV form writes ``tvshow.nfo`` plus
    one same-name episode NFO per stem.  Returns written paths.
    """
    stems = [str(stem) for stem in (stems or [])]
    if not episode_map and len(stems) > 1:
        # A directory with several video files is one series card.
        episode_map = {stem: (1, index)
                       for index, stem in enumerate(stems, 1)}
    if episode_map:
        ordered = []
        seen = set()
        for stem in stems:
            if stem in episode_map and stem not in seen:
                ordered.append(stem)
                seen.add(stem)
        for stem in episode_map:
            if stem not in seen:
                ordered.append(stem)
                seen.add(stem)
        mains = [stem for stem in ordered
                 if int(episode_map[stem][0]) > 0]
        specials = [stem for stem in ordered if stem not in mains]
        tvshow_text = serialize_tvshow_nfo(meta, code, actor_thumbs)
        episodes = {
            stem: serialize_episode_nfo(
                meta, code, season, episode, actor_thumbs)
            for stem, (season, episode) in episode_map.items()
        }
        return write_tv_nfos(
            lib_dir, episodes, tvshow_text, root, profile,
            stems=mains + specials, replace_root_aliases=replace_root_aliases)
    nfo_text = serialize_nfo(meta, code, actor_thumbs)
    return write_movie_nfos(lib_dir, stems, nfo_text, root, profile)
