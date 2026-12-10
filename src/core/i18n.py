# SPDX-License-Identifier: GPL-3.0-or-later
"""
RetroBridge Core — Centralized Multilingual Translation Store

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
Description      : Loads app/config/translations.json once (with mtime-based
                   hot reloading), provides backend interpolation via t(),
                   and exports the UI dictionary for GET /api/i18n.
"""

import json
import threading
from typing import Any

from core import config

SUPPORTED_LANGS = ("en", "es", "fr")
_lock = threading.Lock()
_cache: dict[str, Any] = {}
_cache_mtime: int = -1


def norm_lang(lang: str | None) -> str:
    """Normalize a language code to 'en', 'es', or 'fr' (default: 'en')."""
    low = (lang or "en").strip().lower()[:2]
    return low if low in SUPPORTED_LANGS else "en"


# Lazily reload translations.json whenever its mtime changes on disk
def _load_catalog() -> dict[str, Any]:
    """Load app/config/translations.json from disk, refreshing if modified."""
    global _cache, _cache_mtime
    path = config.TRANSLATIONS_FILE
    try:
        mtime = path.stat().st_mtime_ns
    except OSError:
        return _cache
    with _lock:
        if mtime != _cache_mtime or not _cache:
            _cache = json.loads(path.read_text(encoding="utf-8"))
            _cache_mtime = mtime
        return _cache


# Backend lookup with English fallback so missing keys never crash a job
def t(lang: str, key: str, **kwargs: Any) -> str:
    """Look up a backend translation key in translations.json and interpolate placeholders."""
    l = norm_lang(lang)
    catalog = _load_catalog()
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
    """Return the {lang: ui_strings} mapping served to the browser via /api/i18n."""
    catalog = _load_catalog()
    return {lang: dict(catalog.get(lang, {}).get("ui", {})) for lang in SUPPORTED_LANGS}
