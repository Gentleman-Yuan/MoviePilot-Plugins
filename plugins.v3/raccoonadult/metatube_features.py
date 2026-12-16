# -*- coding: utf-8 -*-
"""MetaTube optional metadata features shared by the plugin and engine.

The behavior mirrors the relevant MetaTube Jellyfin/Emby plugin options:
collections, directors, ratings, trailers, real actor names, badges, image
options, provider filter, templates, online translation and substitutions.
This module is pure (no network or host imports) so the rules are directly
unit-testable.
"""
from difflib import SequenceMatcher
import math
import os
import re
from typing import Any, Dict, Iterable, Mapping


DEFAULT_NAME_TEMPLATE = "{number} {title}"
DEFAULT_TAGLINE_TEMPLATE = "配信開始日 {date}"
DEFAULT_BADGE_URL = "zimu.png"
TRANSLATION_TARGET = "zh-CN"

TRANSLATION_MODES = ("disabled", "title", "summary", "both")
TRANSLATION_ENGINES = ("googlefree", "google", "baidu", "deepl", "openai")
TRANSLATION_API_NAMES = {
    "googlefree": "GoogleFree",
    "google": "Google",
    "baidu": "Baidu",
    "deepl": "DeepL",
    "openai": "OpenAI",
}

DEFAULT_FEATURES = {
    # Match the official MetaTube Emby plugin defaults.  MoviePilot writes
    # the NFO <set> element from series when collections are enabled.
    "enable_collections": False,
    "enable_directors": True,
    "enable_ratings": True,
    "enable_trailers": False,
    "enable_real_actor_names": False,
    "enable_badges": False,
    "badge_url": DEFAULT_BADGE_URL,
    "primary_image_ratio": -1.0,
    "default_image_quality": 90,
    "enable_movie_provider_filter": False,
    "movie_provider_filter": "",
    "enable_template": False,
    "name_template": DEFAULT_NAME_TEMPLATE,
    "tagline_template": DEFAULT_TAGLINE_TEMPLATE,
    "translation_mode": "disabled",
    "translation_engine": "baidu",
    "translation_baidu_app_id": "",
    "translation_baidu_app_key": "",
    "translation_google_api_key": "",
    "translation_google_api_url": "",
    "translation_deepl_api_key": "",
    "translation_deepl_api_url": "",
    "translation_openai_api_key": "",
    "translation_openai_api_url": "",
    "translation_openai_model": "",
    "enable_title_substitution": False,
    "title_substitution_table": "",
    "enable_actor_substitution": False,
    "actor_substitution_table": "",
    "enable_genre_substitution": False,
    "genre_substitution_table": "",
}

_TOKEN_RE = re.compile(r"\{([a-z_]+)\}")
_EXTERNAL_SUBTITLE_RE = re.compile(
    r"\.(ch[ist]|zho?(-(cn|hk|sg|tw))?)\.(ass|srt|ssa|smi|sub|idx|psb|sup|vtt)$",
    re.IGNORECASE)
_TAG_SPLIT_RE = re.compile(r"[-_\s]+")


def _text(value: Any, limit: int = 4096) -> str:
    if value is None:
        return ""
    text = value if isinstance(value, str) else str(value)
    text = text.replace("\x00", "").strip()
    return text[:limit]


def _normalize_engine(value: Any) -> str:
    raw = _text(value, 64).lower()
    compact = raw.replace("-", "").replace("_", "").replace(" ", "")
    aliases = {
        "googlefree": "googlefree",
        "google": "google",
        "baidu": "baidu",
        "deepl": "deepl",
        "openai": "openai",
    }
    return aliases.get(compact, "baidu")


def normalize_features(config: Any) -> Dict[str, Any]:
    """Return validated feature settings; unknown/missing values are safe."""
    cfg = config if isinstance(config, dict) else {}

    def flag(key: str, default: bool = False) -> bool:
        value = cfg.get(key, default)
        if isinstance(value, str):
            return value.strip().lower() in ("1", "true", "yes", "on", "enabled")
        return bool(value)

    mode = _text(cfg.get("translation_mode"), 32).lower()
    if mode not in TRANSLATION_MODES:
        mode = "disabled"
    ratio = -1.0
    try:
        candidate = float(cfg.get("primary_image_ratio", -1.0))
        # The official plugin accepts any finite aspect ratio; every
        # negative value means "use the server default".  Zero cannot
        # produce a valid crop, so keep the safe default for it.
        if math.isfinite(candidate) and candidate != 0:
            ratio = candidate
    except (TypeError, ValueError):
        pass
    try:
        quality = int(cfg.get("default_image_quality", 90))
    except (TypeError, ValueError):
        quality = 90
    quality = max(0, min(quality, 100))
    providers = []
    seen_providers = set()
    for part in _text(cfg.get("movie_provider_filter"), 4096).split(","):
        name = part.strip()
        if not name or len(name) > 128:
            continue
        key = name.casefold()
        if key in seen_providers:
            continue
        seen_providers.add(key)
        providers.append(name)
    return {
        "enable_collections": flag("enable_collections", DEFAULT_FEATURES["enable_collections"]),
        "enable_directors": flag("enable_directors", DEFAULT_FEATURES["enable_directors"]),
        "enable_ratings": flag("enable_ratings", DEFAULT_FEATURES["enable_ratings"]),
        "enable_trailers": flag("enable_trailers", DEFAULT_FEATURES["enable_trailers"]),
        "enable_real_actor_names": flag("enable_real_actor_names", DEFAULT_FEATURES["enable_real_actor_names"]),
        "enable_badges": flag("enable_badges", DEFAULT_FEATURES["enable_badges"]),
        "badge_url": _text(cfg.get("badge_url"), 2048) or DEFAULT_BADGE_URL,
        "primary_image_ratio": ratio,
        "default_image_quality": quality,
        "enable_movie_provider_filter": flag("enable_movie_provider_filter"),
        "movie_provider_filter": ",".join(providers),
        "enable_template": flag("enable_template"),
        "name_template": _text(cfg.get("name_template"), 300) or DEFAULT_NAME_TEMPLATE,
        "tagline_template": _text(cfg.get("tagline_template"), 300) or DEFAULT_TAGLINE_TEMPLATE,
        "translation_mode": mode,
        "translation_engine": _normalize_engine(cfg.get("translation_engine")),
        "translation_baidu_app_id": _text(cfg.get("translation_baidu_app_id")),
        "translation_baidu_app_key": _text(cfg.get("translation_baidu_app_key")),
        "translation_google_api_key": _text(cfg.get("translation_google_api_key")),
        "translation_google_api_url": _text(cfg.get("translation_google_api_url")),
        "translation_deepl_api_key": _text(cfg.get("translation_deepl_api_key")),
        "translation_deepl_api_url": _text(cfg.get("translation_deepl_api_url")),
        "translation_openai_api_key": _text(cfg.get("translation_openai_api_key")),
        "translation_openai_api_url": _text(cfg.get("translation_openai_api_url")),
        "translation_openai_model": _text(cfg.get("translation_openai_model"), 200),
        "enable_title_substitution": flag("enable_title_substitution"),
        "title_substitution_table": _text(cfg.get("title_substitution_table"), 20000),
        "enable_actor_substitution": flag("enable_actor_substitution"),
        "actor_substitution_table": _text(cfg.get("actor_substitution_table"), 20000),
        "enable_genre_substitution": flag("enable_genre_substitution"),
        "genre_substitution_table": _text(cfg.get("genre_substitution_table"), 20000),
    }


def parse_substitutions(table: Any) -> list:
    """Parse official one-record-per-line ``source=target`` tables.

    The first ``=`` separates the two sides; a blank target removes the
    source substring, as documented by MetaTube's substitution settings.
    """
    pairs = []
    for line in _text(table, 20000).splitlines():
        if "=" not in line:
            continue
        source, target = line.split("=", 1)
        source = source.strip()
        if source:
            pairs.append((source, target.strip()))
    return pairs


def apply_substitutions(text: Any, table: Any) -> str:
    """Apply one literal substitution table in file order."""
    value = str(text or "")
    for source, target in parse_substitutions(table):
        value = value.replace(source, target)
    return value.strip()


def provider_filter(config: Any) -> list:
    """Return the enabled provider allow-list in configured priority order."""
    cfg = normalize_features(config)
    if not cfg["enable_movie_provider_filter"]:
        return []
    return [part for part in cfg["movie_provider_filter"].split(",") if part]


def translation_setup_problem(config: Any) -> str:
    """Human-readable missing-credential message, or an empty string."""
    cfg = normalize_features(config)
    if cfg["translation_mode"] == "disabled":
        return ""
    engine = cfg["translation_engine"]
    if engine == "baidu":
        if not cfg["translation_baidu_app_id"] or not cfg["translation_baidu_app_key"]:
            return "已启用 MetaTube 翻译，请填写百度翻译 App ID 和 App Key"
    elif engine == "google":
        if not cfg["translation_google_api_key"]:
            return "已启用 MetaTube 翻译，请填写 Google 翻译 API Key"
    elif engine == "deepl":
        if not cfg["translation_deepl_api_key"]:
            return "已启用 MetaTube 翻译，请填写 DeepL 翻译 API Key"
    elif engine == "openai":
        if not cfg["translation_openai_api_key"]:
            return "已启用 MetaTube 翻译，请填写 OpenAI 翻译 API Key"
    return ""


def feature_setup_problems(config: Any) -> list:
    """Validate switches whose empty companion value would make them no-ops."""
    cfg = normalize_features(config)
    problems = []
    translation_problem = translation_setup_problem(cfg)
    if translation_problem:
        problems.append(translation_problem)
    if cfg["enable_movie_provider_filter"] and not provider_filter(cfg):
        problems.append("已启用提供方过滤，请填写至少一个提供方名称（例如 JavBus、FC2）")
    for enabled_key, table_key, label in (
        ("enable_title_substitution", "title_substitution_table", "标题替换"),
        ("enable_actor_substitution", "actor_substitution_table", "演员替换"),
        ("enable_genre_substitution", "genre_substitution_table", "类型替换"),
    ):
        if cfg[enabled_key] and not parse_substitutions(cfg[table_key]):
            problems.append(f"已启用{label}，请至少填写一条「原文=替换」规则（目标留空表示删除）")
    return problems


def translation_engine_options(config: Any) -> Dict[str, str]:
    cfg = normalize_features(config)
    engine = cfg["translation_engine"]
    if engine == "baidu":
        return {
            "baidu-app-id": cfg["translation_baidu_app_id"],
            "baidu-app-key": cfg["translation_baidu_app_key"],
        }
    if engine == "google":
        return _without_empty({
            "google-api-key": cfg["translation_google_api_key"],
            "google-api-url": cfg["translation_google_api_url"],
        })
    if engine == "deepl":
        return _without_empty({
            "deepl-api-key": cfg["translation_deepl_api_key"],
            "deepl-api-url": cfg["translation_deepl_api_url"],
        })
    if engine == "openai":
        return _without_empty({
            "openai-api-key": cfg["translation_openai_api_key"],
            "openai-api-url": cfg["translation_openai_api_url"],
            "openai-model": cfg["translation_openai_model"],
        })
    return {}


def _without_empty(values: Mapping[str, str]) -> Dict[str, str]:
    return {key: value for key, value in values.items() if value}


def score_to_rating(meta: Mapping[str, Any]):
    """Convert MetaTube's 0-5 score to the library's 0-10 scale."""
    raw = meta.get("metatube_score")
    if isinstance(raw, bool) or raw in (None, ""):
        return None
    try:
        score = float(raw)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(score) or score <= 0 or score > 5:
        return None
    return round(score * 2, 1)


def template_values(meta: Mapping[str, Any], code: str = "") -> Dict[str, str]:
    """Template variables offered by the official MetaTube plugin."""
    meta = meta or {}
    date = _text(meta.get("date"), 10)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        date = ""
    actors = meta.get("actors")
    actor_names = []
    if isinstance(actors, (list, tuple)):
        for actor in actors:
            name = _text(actor, 200)
            if name:
                actor_names.append(name)
    provider = _text(meta.get("metatube_provider"), 128)
    movie_id = _text(meta.get("metatube_movie_id"), 255)
    if not movie_id and provider:
        identity = _text(meta.get("metatube_id"), 512)
        if identity.startswith(provider + ":"):
            movie_id = identity[len(provider) + 1:]
    return {
        "provider": provider,
        "id": movie_id,
        "number": _text(meta.get("metatube_number"), 200) or _text(code, 200),
        "title": _text(meta.get("title"), 2000),
        "series": _text(meta.get("series"), 500),
        "maker": _text(meta.get("maker"), 500),
        "label": _text(meta.get("label"), 500),
        "director": _text(meta.get("director"), 500),
        "actors": " ".join(actor_names),
        "first_actor": actor_names[0] if actor_names else "",
        "year": date[:4] if date else "",
        "month": date[5:7] if date else "",
        "date": date,
    }


def render_template(template: Any, values: Mapping[str, str]) -> str:
    """Replace known ``{tokens}``; leave unknown tokens untouched."""
    if not isinstance(template, str):
        return ""

    def replace(match):
        key = match.group(1)
        return str(values[key]) if key in values else match.group(0)

    return _TOKEN_RE.sub(replace, template).strip()


def title_similarity(source: Mapping[str, Any],
                     target: Mapping[str, Any]) -> float:
    """Official AVBASE real-name title similarity.

    Mirrors ``MovieProvider.CalculateTitleSimilarity``: lower-case and strip
    only whitespace/brackets, then ``1 - Levenshtein / average_length``,
    clamped to 0..1.  MetaTube's normalized rows use ``metatube_number``.
    """
    noise = re.compile(r"[\s\[\]\(\)【】（）]")

    def normalise(item: Mapping[str, Any]) -> str:
        number = item.get("number") or item.get("metatube_number") or ""
        value = str(number) + str(item.get("title") or "")
        return noise.sub("", value.casefold()).strip()

    left, right = normalise(source), normalise(target)
    if not left or not right:
        return 0.0
    previous = list(range(len(right) + 1))
    for i, lch in enumerate(left, 1):
        current = [i]
        for j, rch in enumerate(right, 1):
            current.append(min(current[-1] + 1,
                               previous[j] + 1,
                               previous[j - 1] + (lch != rch)))
        previous = current
    average = (len(left) + len(right)) / 2.0
    return max(0.0, min(1.0, 1.0 - previous[-1] / average))


def _has_embedded_chinese_subtitle(stem: str) -> bool:
    if "中文字幕" in stem:
        return True
    tokens = {token.casefold() for token in _TAG_SPLIT_RE.split(stem) if token}
    return bool(tokens.intersection({"c", "uc", "ch"}))


def has_chinese_subtitles(files: Iterable[str]) -> bool:
    """Match the official embedded-name and external-subtitle rules."""
    paths = [str(path) for path in (files or ()) if isinstance(path, (str, os.PathLike))]
    video_stems = set()
    for path in paths:
        ext = os.path.splitext(path)[1].lower()
        stem = os.path.splitext(os.path.basename(path))[0]
        if ext in (".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".m4v",
                   ".mpg", ".mpeg", ".ts", ".m2ts", ".webm", ".rmvb", ".iso"):
            video_stems.add(stem.casefold())
            if _has_embedded_chinese_subtitle(stem):
                return True
    for path in paths:
        name = os.path.basename(path)
        match = _EXTERNAL_SUBTITLE_RE.search(name)
        if match:
            base = name[:match.start()].casefold()
            if base in video_stems:
                return True
    return False
