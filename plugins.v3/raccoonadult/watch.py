# -*- coding: utf-8 -*-
"""Cheap directory-change trigger for the download bindings.

The scrape engine itself is intentionally not a polling loop.  A watchdog
observer watches only the configured download roots; bursty download events
are debounced before they wake a scan.  When watchdog is unavailable (or a
native watch cannot be created) a low-frequency metadata fingerprint is used
instead, so a remote/network mount still gets noticed without opening videos.
"""
import logging
import os
import threading
import time
from typing import Any, Iterable, List, Optional, Tuple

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
        self._last_fingerprint: Optional[Tuple[Tuple[str, Tuple[Any, ...]], ...]] = None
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

        dirty = self._dirty

        class Handler(FileSystemEventHandler):
            def __init__(self, watcher):
                self.watcher = watcher

            def on_any_event(self, event):
                event_type = str(getattr(event, "event_type", "") or "")
                if event_type not in ("created", "moved", "closed"):
                    return
                if getattr(event, "is_directory", False):
                    return
                path = str(getattr(event, "dest_path", "") or getattr(event, "src_path", "") or "")
                if not path:
                    return
                if os.path.splitext(path)[1].lower() not in VIDEO_EXTS:
                    return
                self.watcher._mark_dirty()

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

    def changed(self, now: Optional[float] = None) -> bool:
        """Return whether a scan is due, without consuming the signal."""
        if self._stopped.is_set() or self.available:
            return self._dirty.is_set() and not self._stopped.is_set()
        now = time.monotonic() if now is None else now
        if self._last_poll and now - self._last_poll < self.reconcile_interval:
            return False
        self._last_poll = now
        current = self._fingerprint()
        previous = self._last_fingerprint
        self._last_fingerprint = current
        if previous is None:
            return True  # first baseline after a (re)load
        return current != previous

    def _fingerprint(self) -> Tuple[Tuple[str, Tuple[Any, ...]], ...]:
        result = []
        for root in self.roots:
            entries = []
            try:
                with os.scandir(root) as it:
                    for entry in it:
                        try:
                            st = entry.stat(follow_symlinks=False)
                            is_dir = bool(entry.is_dir(follow_symlinks=False))
                            # 只比较名称及目录结构/目录时间；已有视频被写入或
                            # 只改 mtime 不应触发新一轮全量巡检。
                            entries.append((entry.name,
                                            int(st.st_mtime_ns) if is_dir else 0,
                                            is_dir))
                        except OSError:
                            entries.append((entry.name, -1, -1, False))
            except OSError:
                entries.append(("<missing>", -1, -1, False))
            entries.sort(key=lambda row: row[0])
            result.append((root, tuple(entries)))
        return tuple(result)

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
