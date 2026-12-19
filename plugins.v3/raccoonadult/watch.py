# -*- coding: utf-8 -*-
"""Cheap new-video trigger for the download bindings.

The scrape engine is not a polling scanner.  A watchdog observer watches only
the configured download roots and wakes a scan only when a new video path
appears.  Existing file writes, deletions, renames of known videos and plain
directory metadata updates are not additions.  When watchdog is unavailable a
low-frequency metadata scan compares only the set of video paths, so a
remote/network mount still gets noticed without opening videos.
"""
import logging
import os
import threading
import time
from typing import Any, Iterable, List, Optional

from .naming import VIDEO_EXTS


class DirectoryWatcher:
    """Debounced directory-event signal with a metadata-only fallback."""

    def __init__(self, roots: Iterable[str], *, debounce: float = 8.0,
                 reconcile_interval: float = 300.0,
                 logger: Optional[logging.Logger] = None) -> None:
        self.roots: List[str] = []
        for item in roots:
            if not isinstance(item, (str, os.PathLike)):
                continue
            root = os.fspath(item)
            if isinstance(root, str) and root and root not in self.roots:
                self.roots.append(root)
        self.debounce = max(0.2, float(debounce))
        self.reconcile_interval = max(10.0, float(reconcile_interval))
        self.logger = logger or logging.getLogger(__name__)
        self._dirty = threading.Event()
        self._stopped = threading.Event()
        self._timer: Optional[threading.Timer] = None
        self._timer_lock = threading.Lock()
        self._observer = None
        self.available = False
        self._state_lock = threading.Lock()
        self._known_entries: set[str] = set()
        self._known_videos: Optional[set[Any]] = None
        self._last_poll = 0.0

    def start(self) -> None:
        if self._stopped.is_set() or not self.roots:
            return
        try:
            from watchdog.events import FileSystemEventHandler
            from watchdog.observers import Observer
        except Exception:
            self.logger.info("浣熊：watchdog 不可用，改用低频目录指纹监测新增")
            return

        with self._state_lock:
            self._known_entries = self._scan_entries(self.roots)

        class Handler(FileSystemEventHandler):
            def __init__(self, watcher):
                self.watcher = watcher

            def on_created(self, event):
                self.watcher._on_created(str(getattr(event, "src_path", "") or ""),
                                          bool(getattr(event, "is_directory", False)))

            def on_moved(self, event):
                self.watcher._on_moved(str(getattr(event, "src_path", "") or ""),
                                       str(getattr(event, "dest_path", "") or ""),
                                       bool(getattr(event, "is_directory", False)))

            def on_deleted(self, event):
                self.watcher._on_deleted(str(getattr(event, "src_path", "") or ""),
                                         bool(getattr(event, "is_directory", False)))

            # modified/closed/open events are intentionally ignored: writing to
            # an existing video or closing a file is not a newly added video.

        observer = Observer()
        observer.daemon = True
        scheduled = 0
        for root in list(self.roots):
            if not os.path.isdir(root):
                continue
            try:
                observer.schedule(Handler(self), root, recursive=True)
                scheduled += 1
            except Exception as exc:
                self.logger.warning("浣熊：目录监听注册失败 %s：%s", root, type(exc).__name__)
        if not scheduled:
            return
        try:
            observer.start()
            self._observer = observer
            self.available = True
        except Exception as exc:
            self.logger.warning("浣熊：目录监听启动失败：%s", type(exc).__name__)
            try:
                observer.stop()
            except Exception:
                pass

    def _mark_dirty(self) -> None:
        if self._stopped.is_set():
            return
        with self._timer_lock:
            if self._timer is not None:
                self._timer.cancel()
            timer = threading.Timer(self.debounce, self._dirty.set)
            timer.daemon = True
            self._timer = timer
            timer.start()

    @staticmethod
    def _is_video(path: str) -> bool:
        return bool(path) and os.path.splitext(path)[1].lower() in VIDEO_EXTS

    @staticmethod
    def _scan_entries(roots: Iterable[str]) -> set[str]:
        entries: set[str] = set()
        for root in roots:
            root_path = os.path.abspath(root)
            if not os.path.isdir(root_path):
                continue
            entries.add(root_path)
            try:
                for folder, dirnames, filenames in os.walk(root_path, followlinks=False):
                    for name in dirnames:
                        entries.add(os.path.normpath(os.path.join(folder, name)))
                    for name in filenames:
                        path = os.path.normpath(os.path.join(folder, name))
                        if DirectoryWatcher._is_video(path):
                            entries.add(path)
            except OSError:
                continue
        return entries

    @staticmethod
    def _scan_videos(roots: Iterable[str]) -> set[str]:
        return {path for path in DirectoryWatcher._scan_entries(roots)
                if not os.path.isdir(path) and DirectoryWatcher._is_video(path)}

    @staticmethod
    def _scan_video_keys(roots: Iterable[str]) -> set[Any]:
        """Fallback identities: a rename keeps inode, so it is not "new".

        A renamed unfinished download (non-video extension excluded above)
        still appears here for the first time and correctly wakes a scan.
        """
        result: set[Any] = set()
        for path in DirectoryWatcher._scan_videos(roots):
            try:
                st = os.stat(path, follow_symlinks=False)
                result.add((st.st_dev, st.st_ino))
            except OSError:
                continue
        return result

    def _under(self, path: str) -> bool:
        path = os.path.normpath(path)
        for root in self.roots:
            root_path = os.path.normpath(os.path.abspath(root))
            if path == root_path or path.startswith(root_path + os.sep):
                return True
        return False

    def _on_created(self, path: str, is_directory: bool) -> None:
        if not path or self._stopped.is_set():
            return
        path = os.path.normpath(os.path.abspath(path))
        added_video = False
        with self._state_lock:
            if is_directory:
                new_entries = self._scan_entries([path])
                new_videos = {p for p in new_entries if self._is_video(p)}
                if new_videos - self._known_entries:
                    added_video = True
                self._known_entries.update(new_entries)
            elif self._is_video(path) and path not in self._known_entries:
                self._known_entries.add(path)
                added_video = True
        if added_video:
            self._mark_dirty()

    def _on_moved(self, src: str, dest: str, is_directory: bool) -> None:
        if not dest or self._stopped.is_set():
            return
        src = os.path.normpath(os.path.abspath(src)) if src else ""
        dest = os.path.normpath(os.path.abspath(dest))
        added_video = False
        with self._state_lock:
            prefix = src + os.sep if src else ""
            src_known = bool(src and (src in self._known_entries or
                any(item.startswith(prefix) for item in self._known_entries)))
            if is_directory:
                if src_known:
                    # Rename inside the watched tree: migrate known paths so a
                    # later file event is judged against the new location.
                    moved = {dest if item == src else dest + item[len(src):]
                             for item in self._known_entries
                             if item == src or (prefix and item.startswith(prefix))}
                    self._known_entries = {item for item in self._known_entries
                                           if not (item == src or (prefix and item.startswith(prefix)))}
                    self._known_entries.update(moved)
                else:
                    new_entries = self._scan_entries([dest])
                    new_videos = {p for p in new_entries if self._is_video(p)}
                    if new_videos - self._known_entries:
                        added_video = True
                    self._known_entries.update(new_entries)
            else:
                old_was_video = self._is_video(src) and src_known
                if src_known:
                    self._known_entries.discard(src)
                if self._is_video(dest):
                    if not old_was_video and dest not in self._known_entries:
                        added_video = True
                    self._known_entries.add(dest)
        if added_video:
            self._mark_dirty()

    def _on_deleted(self, path: str, is_directory: bool) -> None:
        if not path:
            return
        path = os.path.normpath(os.path.abspath(path))
        prefix = path + os.sep
        with self._state_lock:
            if is_directory:
                self._known_entries = {item for item in self._known_entries
                                       if item != path and not item.startswith(prefix)}
            else:
                self._known_entries.discard(path)

    def changed(self, now: Optional[float] = None) -> bool:
        """Return whether a scan is due, without consuming the signal."""
        if self._stopped.is_set() or self.available:
            return self._dirty.is_set() and not self._stopped.is_set()
        now = time.monotonic() if now is None else now
        if self._last_poll and now - self._last_poll < self.reconcile_interval:
            return False
        self._last_poll = now
        current = self._scan_video_keys(self.roots)
        with self._state_lock:
            previous = self._known_videos
            self._known_videos = current
        if previous is None:
            return False  # first baseline after a (re)load: never scan existing files
        return bool(current - previous)

    def acknowledge(self) -> None:
        self._dirty.clear()

    def stop(self) -> None:
        self._stopped.set()
        with self._timer_lock:
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
        observer = self._observer
        self._observer = None
        if observer is not None:
            try:
                observer.stop()
                observer.join(timeout=2.0)
            except Exception:
                pass
