# -*- coding: utf-8 -*-
"""Canonical per-work artwork and removal of legacy plugin aliases.

Only names this plugin historically generated are eligible for cleanup.
Video files, subtitles and unknown user artwork are never touched.
"""
import io
import logging
import os
import stat

try:
    from .naming import atomic_write_bytes
    from .safety import SafetyError, validate_path, verify_written_file
except ImportError:  # isolated tests
    from naming import atomic_write_bytes
    from safety import SafetyError, validate_path, verify_written_file

logger = logging.getLogger(__name__)

POSTER = "poster.jpg"
BACKDROP = "backdrop.jpg"


def _image_info(path, root):
    """Return (bytes, width, height) for a safe decodable image, else None."""
    try:
        validate_path(path, root, include_root=False)
        if not os.path.isfile(path) or os.path.getsize(path) > 32 * 1024 * 1024:
            return None
        with open(path, "rb") as stream:
            data = stream.read()
        from PIL import Image
        with Image.open(io.BytesIO(data)) as image:
            image.verify()
        with Image.open(io.BytesIO(data)) as image:
            width, height = image.size
        if width <= 0 or height <= 0:
            return None
        return data, int(width), int(height)
    except (OSError, SafetyError, ValueError, Exception):
        return None


def _same_bytes(path, data):
    try:
        if not os.path.isfile(path) or os.path.getsize(path) != len(data):
            return False
        with open(path, "rb") as stream:
            return stream.read() == data
    except OSError:
        return False


def _publish(path, data, root):
    validate_path(path, root, include_root=False)
    if _same_bytes(path, data):
        verify_written_file(path, root)
        return
    atomic_write_bytes(path, data)
    verify_written_file(path, root)


def _unlink_owned(path, root, removed):
    try:
        validate_path(path, root, include_root=False)
        if not os.path.isfile(path):
            return False
        os.unlink(path)
        removed.append(path)
        return True
    except (OSError, SafetyError) as exc:
        logger.warning("旧别名清理失败 %s: %s", path, exc)
        return False


def _same_inode(first, second):
    try:
        left = os.lstat(first)
        right = os.lstat(second)
        return (stat.S_ISREG(left.st_mode) and stat.S_ISREG(right.st_mode)
                and left.st_dev == right.st_dev
                and left.st_ino == right.st_ino)
    except OSError:
        return False


def _detach_canonical_inode(path, aliases, root):
    """Give a surviving canonical image its own inode before deleting aliases.

    Folder artwork is commonly hard-linked to an episode image.  Deleting
    such an alias is observed by file-watching plugins as a source-file
    deletion; they may then follow the shared inode and remove the canonical
    ``poster.jpg``/``backdrop.jpg`` too.  Replacing the canonical path with an
    independent copy before unlinking aliases keeps the deletion local to the
    retired names.  On failure, return the shared aliases so the caller does
    not delete them and leave the canonical image exposed.
    """
    shared = {alias for alias in aliases if _same_inode(path, alias)}
    if not shared:
        return set()
    try:
        validate_path(path, root, include_root=False)
        with open(path, "rb") as stream:
            data = stream.read()
        atomic_write_bytes(path, data)
        verify_written_file(path, root)
        if any(_same_inode(path, alias) for alias in shared):
            raise OSError("canonical image still shares an inode with an alias")
        return set()
    except (OSError, SafetyError) as exc:
        logger.warning("规范图片 %s 脱离旧别名失败，保留关联别名: %s", path, exc)
        return shared


def canonicalize_work_assets(lib_dir, stems, root, *, removed=None):
    """Publish fixed artwork and delete only old generated alias files.

    ``poster.jpg`` is written from the best valid portrait/jacket candidate.
    ``backdrop.jpg`` exists only when the selected source is genuinely wider
    than tall.  Legacy files are removed only after the canonical image they
    stand for has been verified; a failed image validation leaves them alone.
    Returns a mapping describing the final canonical assets.
    """
    from PIL import Image

    removed = removed if removed is not None else []
    lib_dir = os.path.abspath(os.fspath(lib_dir))
    validate_path(lib_dir, root, include_root=True)
    stem_paths = []
    for value in stems or []:
        if not value:
            continue
        path = os.path.abspath(os.fspath(value))
        if os.path.dirname(path) != lib_dir:
            # Never let a caller make us clean an unrelated directory.
            continue
        stem_paths.append(path)
    if not stem_paths:
        stem_paths = [os.path.join(lib_dir, "video")]

    poster_path = os.path.join(lib_dir, POSTER)
    backdrop_path = os.path.join(lib_dir, BACKDROP)
    poster_candidates = [stem + "-poster.jpg" for stem in stem_paths]
    poster_candidates += [os.path.join(lib_dir, "folder.jpg"), poster_path]
    poster_candidates += [stem + ".jpg" for stem in stem_paths]
    poster_info = None
    for candidate in poster_candidates:
        info = _image_info(candidate, root)
        # 主图只保留一张 poster.jpg；竖幅与横版封面都可以作为主图。
        if info:
            poster_info = info
            break
    poster_ok = False
    if poster_info:
        try:
            _publish(poster_path, poster_info[0], root)
            poster_ok = os.path.isfile(poster_path)
        except (OSError, SafetyError) as exc:
            logger.warning("规范 poster.jpg 写入失败: %s", exc)
    else:
        existing = _image_info(poster_path, root)
        poster_ok = bool(existing)
        if os.path.lexists(poster_path) and not poster_ok:
            _unlink_owned(poster_path, root, removed)

    backdrop_candidates = [stem + ".jpg" for stem in stem_paths]
    backdrop_candidates += [stem + "-fanart.jpg" for stem in stem_paths]
    backdrop_candidates += [os.path.join(lib_dir, "fanart.jpg"), backdrop_path]
    backdrop_info = None
    for candidate in backdrop_candidates:
        info = _image_info(candidate, root)
        if info and info[1] > info[2]:
            backdrop_info = info
            break
    backdrop_ok = False
    if backdrop_info:
        try:
            _publish(backdrop_path, backdrop_info[0], root)
            backdrop_ok = True
        except (OSError, SafetyError) as exc:
            logger.warning("规范 backdrop.jpg 写入失败: %s", exc)
    else:
        existing = _image_info(backdrop_path, root)
        backdrop_ok = bool(existing and existing[1] > existing[2])
        if os.path.lexists(backdrop_path) and not backdrop_ok:
            _unlink_owned(backdrop_path, root, removed)

    # A poster rename/copy is the prerequisite for treating the remaining
    # old artwork names as redundant.  If no poster is available, keep them.
    if poster_ok or backdrop_ok:
        aliases = {os.path.join(lib_dir, "folder.jpg"),
                   os.path.join(lib_dir, "fanart.jpg")}
        for stem in stem_paths:
            aliases.update({stem + "-poster.jpg", stem + ".jpg",
                            stem + "-fanart.jpg"})
        # Hard-linked aliases must be detached from the canonical paths before
        # any unlink.  Other plugins watching file deletions otherwise follow
        # the common inode and erase poster.jpg/backdrop.jpg as well.
        protected = set()
        if poster_ok:
            protected.update(_detach_canonical_inode(poster_path, aliases, root))
        if backdrop_ok:
            protected.update(_detach_canonical_inode(backdrop_path, aliases, root))
        for alias in sorted(aliases):
            if os.path.abspath(alias) in (poster_path, backdrop_path):
                continue
            if alias in protected:
                continue
            _unlink_owned(alias, root, removed)

    nfo_ready = any(os.path.isfile(path) for path in
                    [stem + ".nfo" for stem in stem_paths]
                    + [os.path.join(lib_dir, "tvshow.nfo")])
    movie_nfo = os.path.join(lib_dir, "movie.nfo")
    if nfo_ready and os.path.lexists(movie_nfo):
        _unlink_owned(movie_nfo, root, removed)
    return {"poster": poster_ok, "backdrop": backdrop_ok,
            "poster_path": poster_path if poster_ok else "",
            "backdrop_path": backdrop_path if backdrop_ok else "",
            "removed": list(removed)}
