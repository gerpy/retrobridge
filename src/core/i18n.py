# SPDX-License-Identifier: GPL-3.0-or-later
"""
RetroBridge Core — Multilingual Translation Store (Per-Language JSON Files)

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
Description      : Loads independent per-language catalogs from src/config/i18n/<lang>.json
                   with mtime-based hot reloading, provides backend string interpolation via t(),
                   and exports the UI dictionary for GET /api/i18n.
"""

import json
import threading
from typing import Any

from core import config

SUPPORTED_LANGS = ("en", "es", "fr")
_lock = threading.Lock()
_cache: dict[str, Any] = {}
_cache_sig: tuple[tuple[str, int], ...] = ()


def norm_lang(lang: str | None) -> str:
    """Normalize a language code to a supported 2-letter code ('en', 'es', or 'fr', default 'en')."""
    low = (lang or "en").strip().lower()[:2]
    return low if low in SUPPORTED_LANGS else "en"


def _compute_dir_signature() -> tuple[tuple[str, int], ...]:
    """Build a deterministic (filename, mtime_ns) signature across all i18n JSON files."""
    if not config.I18N_DIR.is_dir():
        return ()
    entries: list[tuple[str, int]] = []
    for path in sorted(config.I18N_DIR.glob("*.json")):
        try:
            entries.append((path.name, path.stat().st_mtime_ns))
        except OSError:
            continue
    return tuple(entries)


def _load_catalog() -> dict[str, Any]:
    """Load src/config/i18n/<lang>.json files from disk, refreshing automatically on mtime changes."""
    global _cache, _cache_sig
    sig = _compute_dir_signature()
    if not sig:
        return _cache
    with _lock:
        if sig != _cache_sig or not _cache:
            loaded: dict[str, Any] = {}
            for path in sorted(config.I18N_DIR.glob("*.json")):
                lang_code = path.stem.strip().lower()
                if not lang_code:
                    continue
                loaded[lang_code] = json.loads(path.read_text(encoding="utf-8"))
            _cache = loaded
            _cache_sig = sig
        return _cache


def t(lang: str, key: str, **kwargs: Any) -> str:
    """Look up a backend translation key with English fallback and format optional placeholders."""
    l = norm_lang(lang)
    catalog = _load_catalog()
    # Fall back to English first, then to the raw key, so a missing translation never crashes a job
    tmpl = (
        catalog.get(l, {}).get("backend", {}).get(key)
        or catalog.get("en", {}).get("backend", {}).get(key)
        or key
    )
    if not kwargs:
        return str(tmpl)
    try:
        return str(tmpl).format(**kwargs)
    except Exception:
        return str(tmpl)


def get_ui_catalog() -> dict[str, dict[str, str]]:
    """Return the {lang: ui_strings} mapping served to the browser via GET /api/i18n."""
    catalog = _load_catalog()
    return {lang: dict(catalog.get(lang, {}).get("ui", {})) for lang in SUPPORTED_LANGS}
