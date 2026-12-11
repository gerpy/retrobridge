# SPDX-License-Identifier: GPL-3.0-or-later
"""
RetroBridge Core — Multilingual Help Documentation Loader (EN / ES / FR)

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
"""

from core import config, i18n


def load_help_markdown(lang: str = "en") -> dict:
    """Load the localized HELP-<lang>.md document from src/docs/ with English fallback."""
    l = i18n.norm_lang(lang)
    help_path = config.DOCS_DIR / f"HELP-{l}.md"
    if not help_path.is_file():
        help_path = config.DOCS_DIR / "HELP-en.md"
    if not help_path.is_file():
        raise FileNotFoundError(f"Help file not found: {help_path.name}")
    return {
        "lang": l,
        "filename": help_path.name,
        "content": help_path.read_text(encoding="utf-8", errors="replace"),
    }
