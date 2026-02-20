from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DEFAULT_RULES_FILE = "cleanup_rules.json"
_LOCALES_CACHE: dict[str, dict[str, str]] | None = None


def _locales_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "locales"


def load_locales(force_reload: bool = False) -> dict[str, dict[str, str]]:
    global _LOCALES_CACHE  # noqa: PLW0603
    if _LOCALES_CACHE is not None and not force_reload:
        return _LOCALES_CACHE

    locales: dict[str, dict[str, str]] = {}
    dir_path = _locales_dir()
    if dir_path.exists():
        for file_path in sorted(dir_path.glob("*.json")):
            try:
                payload = json.loads(file_path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                continue
            if not isinstance(payload, dict):
                continue
            locale_code = file_path.stem.lower()
            normalized = {str(k): str(v) for k, v in payload.items()}
            locales[locale_code] = normalized

    _LOCALES_CACHE = locales
    return locales


def available_languages() -> list[str]:
    locales = load_locales()
    if locales:
        return sorted(locales.keys())
    return ["ru", "en"]


def resolve_language(lang: str | None) -> str:
    locales = load_locales()
    code = (lang or "").strip().lower()
    if code and code in locales:
        return code
    if "ru" in locales:
        return "ru"
    if "en" in locales:
        return "en"
    if locales:
        return sorted(locales.keys())[0]
    return "ru"


def language_name(lang: str) -> str:
    locales = load_locales()
    if lang in locales:
        return locales[lang].get("language_name", lang)
    return lang


def tr(lang: str, key: str, **kwargs: Any) -> str:
    locales = load_locales()
    selected = resolve_language(lang)
    fallback = resolve_language("ru")
    template = (
        locales.get(selected, {}).get(key)
        or locales.get(fallback, {}).get(key)
        or locales.get("en", {}).get(key)
        or key
    )
    try:
        return template.format(**kwargs)
    except Exception:  # noqa: BLE001
        return template
