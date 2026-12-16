# -*- coding: utf-8 -*-
"""Multiple download-directory -> library-directory bindings for 0.2.x.

The parser and path checks are pure so they can be unit-tested without a
MoviePilot runtime.  A shared library root is allowed (several download roots
may feed one library); overlapping download roots and a download root that
overlaps any library root are rejected.
"""
from dataclasses import dataclass, field
import hashlib
import os
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple

from .mediaprofile import normalize_profile
from .safety import SafetyError, is_within, normalize_path, validate_directory_pair


_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


@dataclass(frozen=True)
class Binding:
    id: str
    name: str
    download_root: str
    library_root: str
    media_profile: str = "feiniu"
    enabled: bool = True


@dataclass
class BindingError:
    index: int
    binding_id: str = ""
    name: str = ""
    reason: str = ""
    source: str = ""


@dataclass
class BindingSet:
    bindings: List[Binding] = field(default_factory=list)
    errors: List[BindingError] = field(default_factory=list)


def stable_binding_id(download_root: str) -> str:
    digest = hashlib.sha1(str(download_root).encode("utf-8", "ignore")).hexdigest()[:10]
    return "b-" + digest


def _clean_text(value: Any) -> str:
    return str(value).strip() if isinstance(value, str) else ""


def _as_bool(value: Any, default: bool = True) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        text = value.strip().lower()
        if text in ("1", "true", "yes", "on", "enabled"):
            return True
        if text in ("0", "false", "no", "off", "disabled", ""):
            return False
    return default


def raw_specs(config: Any) -> List[Dict[str, Any]]:
    """Extract editable binding rows from plugin config.

    ``bindings`` is the canonical list.  Rows may contain id/name/download_root/
    library_root/media_profile/enabled.  Unknown keys are ignored so old
    configs with removed scraper credentials never leak into runtime state.
    """
    if not isinstance(config, dict):
        return []
    value = config.get("bindings")
    if isinstance(value, str):
        # Tolerate a JSON textarea value in hand-edited configs.
        import json
        try:
            value = json.loads(value)
        except Exception:
            return []
    if not isinstance(value, list):
        return []
    rows: List[Dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            continue
        rows.append({
            "id": _clean_text(item.get("id")),
            "name": _clean_text(item.get("name")),
            "download_root": _clean_text(item.get("download_root") or item.get("download_path")),
            "library_root": _clean_text(item.get("library_root") or item.get("library_path")),
            "media_profile": normalize_profile(item.get("media_profile")),
            "enabled": _as_bool(item.get("enabled"), True),
        })
    return rows


def legacy_binding_spec(config: Any, directories: Iterable[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Translate the 0.1.x ``adult_directory`` pick into one binding row.

    Only the first upgrade needs this.  The old pick was the name (or
    download path) of a MoviePilot configured directory.  No account, token
    or other legacy scraper setting is read.
    """
    if not isinstance(config, dict) or raw_specs(config):
        return None
    pick = _clean_text(config.get("adult_directory"))
    if not pick:
        return None
    for entry in directories or []:
        if not isinstance(entry, dict):
            continue
        dl = _clean_text(entry.get("download_path") or entry.get("download_root"))
        lib = _clean_text(entry.get("library_path") or entry.get("library_root"))
        name = _clean_text(entry.get("name"))
        if not dl or not lib:
            continue
        if pick in (name or dl, dl):
            return {
                "id": "legacy-" + stable_binding_id(dl)[2:],
                "name": name or os.path.basename(dl.rstrip("/")) or "旧版目录",
                "download_root": dl,
                "library_root": lib,
                "media_profile": normalize_profile(config.get("media_profile")),
                "enabled": bool(config.get("adult_enabled", True)),
                "legacy": True,
            }
    return None


def effective_specs(config: Any, directories: Iterable[Dict[str, Any]] = ()) -> List[Dict[str, Any]]:
    """Canonical specs, falling back to the single 0.1.x directory pick."""
    rows = raw_specs(config)
    if rows:
        return rows
    legacy = legacy_binding_spec(config, directories)
    return [legacy] if legacy else []


def _validate_pair(binding: Binding) -> Tuple[str, str]:
    try:
        return validate_directory_pair(binding.download_root, binding.library_root)
    except SafetyError as exc:
        raise SafetyError(str(exc)) from None


def compile_bindings(rows: Iterable[Dict[str, Any]]) -> BindingSet:
    """Validate rows and return enabled, safe bindings plus per-row errors."""
    result = BindingSet()
    candidates: List[Tuple[int, Binding]] = []
    seen_ids = set()
    for index, row in enumerate(rows or []):
        if not isinstance(row, dict):
            result.errors.append(BindingError(index=index, reason="绑定配置格式无效"))
            continue
        name = _clean_text(row.get("name"))
        dl = _clean_text(row.get("download_root") or row.get("download_path"))
        lib = _clean_text(row.get("library_root") or row.get("library_path"))
        binding_id = _clean_text(row.get("id")) or (stable_binding_id(normalize_path(dl) or dl) if dl else "")
        if not binding_id or not _ID_RE.fullmatch(binding_id):
            result.errors.append(BindingError(index=index, name=name, reason="绑定 ID 无效（仅允许字母、数字、点、下划线和短横线）"))
            continue
        if binding_id in seen_ids:
            result.errors.append(BindingError(index=index, binding_id=binding_id, name=name, reason="绑定 ID 重复"))
            continue
        seen_ids.add(binding_id)
        enabled = _as_bool(row.get("enabled"), True)
        if not enabled:
            # A switched-off draft may be incomplete; it must not block the
            # other bindings or prevent its owner from saving the form.
            continue
        if not dl or not lib:
            result.errors.append(BindingError(index=index, binding_id=binding_id, name=name,
                                              reason="下载目录和媒体库目录都必须填写"))
            continue
        profile = normalize_profile(row.get("media_profile"))
        binding = Binding(id=binding_id, name=name or os.path.basename(dl.rstrip("/")) or binding_id,
                          download_root=dl, library_root=lib, media_profile=profile,
                          enabled=True)
        try:
            src, dst = _validate_pair(binding)
        except SafetyError as exc:
            result.errors.append(BindingError(index=index, binding_id=binding_id, name=binding.name,
                                              reason=str(exc), source="pair"))
            continue
        candidates.append((index, Binding(id=binding.id, name=binding.name, download_root=src,
                                          library_root=dst, media_profile=profile, enabled=True)))

    # Pairwise cross-binding safety.  Shared library roots are intentional
    # (many download directories -> one library).  Two download roots must
    # not overlap; no download root may live inside any library root.
    for pos, (index, binding) in enumerate(candidates):
        reason = ""
        for other_pos, (_, other) in enumerate(candidates):
            if pos == other_pos:
                continue
            dl_a, dl_b = binding.download_root, other.download_root
            if dl_a == dl_b or is_within(dl_a, dl_b) or is_within(dl_b, dl_a):
                reason = f"下载目录与绑定「{other.name}」重叠"
                break
            for dl, lib in ((dl_a, other.library_root), (other.download_root, binding.library_root)):
                if is_within(dl, lib) or is_within(lib, dl):
                    reason = f"下载目录与绑定「{other.name}」的媒体库目录重叠或嵌套"
                    break
            if reason:
                break
            if binding.library_root != other.library_root and (
                    is_within(binding.library_root, other.library_root)
                    or is_within(other.library_root, binding.library_root)):
                reason = f"媒体库目录与绑定「{other.name}」的媒体库目录嵌套"
                break
        if reason:
            result.errors.append(BindingError(index=index, binding_id=binding.id, name=binding.name,
                                              reason=reason, source="overlap"))
        else:
            result.bindings.append(binding)
    return result


def binding_by_id(bindings: Iterable[Binding], binding_id: str) -> Optional[Binding]:
    for binding in bindings:
        if binding.id == binding_id:
            return binding
    return None
