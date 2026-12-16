# -*- coding: utf-8 -*-
"""Small crash-safe JSON state store for the 0.2 pipeline.

All reads return copies; writes are serialized by one lock and committed with
fsync + atomic replace.  A corrupt file is moved aside instead of being
silently overwritten so the operator can still inspect it.
"""
import copy
import json
import os
import threading
import time
import uuid


def default_state():
    return {
        "schema": 2,
        "items": {},
        "logs": [],
        "stats": {"runs": 0, "linked": 0, "failed": 0},
        "last_run": {},
    }


class StateStore:
    MAX_LOGS = 300

    def __init__(self, path):
        self.path = str(path)
        self._lock = threading.RLock()
        self._state = default_state()
        self._load()

    def _load(self):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        if not os.path.exists(self.path):
            return
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if not isinstance(data, dict) or data.get("schema") != 2:
                raise ValueError("unsupported state schema")
            if not isinstance(data.get("items"), dict) or not isinstance(data.get("logs"), list):
                raise ValueError("invalid state shape")
            merged = default_state()
            merged.update(data)
            self._state = merged
        except Exception:
            backup = f"{self.path}.corrupt-{int(time.time())}-{uuid.uuid4().hex[:6]}"
            try:
                os.replace(self.path, backup)
            except OSError:
                pass
            self._state = default_state()
            self._state["logs"].append({
                "ts": int(time.time()), "level": "error",
                "message": "状态文件损坏，已隔离并重新开始；请检查旧状态备份",
            })

    def _save_locked(self):
        state = self._state
        if len(state.get("logs", [])) > self.MAX_LOGS:
            state["logs"] = state["logs"][-self.MAX_LOGS:]
        directory = os.path.dirname(self.path) or "."
        os.makedirs(directory, exist_ok=True)
        tmp = os.path.join(directory, f".{os.path.basename(self.path)}.{uuid.uuid4().hex}.tmp")
        payload = json.dumps(state, ensure_ascii=False, indent=1, sort_keys=True).encode("utf-8")
        try:
            with open(tmp, "xb") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, self.path)
            try:
                dir_fd = os.open(directory, os.O_RDONLY)
                try:
                    os.fsync(dir_fd)
                finally:
                    os.close(dir_fd)
            except OSError:
                pass
        finally:
            if os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass

    def save(self):
        with self._lock:
            self._save_locked()

    def snapshot(self):
        with self._lock:
            return copy.deepcopy(self._state)

    def log(self, message, level="info"):
        with self._lock:
            self._state.setdefault("logs", []).append({
                "ts": int(time.time()), "level": str(level), "message": str(message)[:1000],
            })
            if len(self._state["logs"]) > self.MAX_LOGS:
                self._state["logs"] = self._state["logs"][-self.MAX_LOGS:]

    def mutate(self, callback, *, save=True):
        """Run ``callback(state)`` under the store lock.

        Callbacks must not perform network or filesystem I/O; the engine uses
        short commits between durable phases.
        """
        with self._lock:
            result = callback(self._state)
            if save:
                self._save_locked()
            return result
