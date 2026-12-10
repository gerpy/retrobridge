# SPDX-License-Identifier: GPL-3.0-or-later
"""
RetroBridge Core — Configuration, Paths, Constants & Startup Validation

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
Description      : Centralizes runtime paths, RomM >= 5.5.2 compatibility constants,
                   bundled default template locations, strict path-traversal guards,
                   and fail-fast startup environment validation.
"""

import os
import re
from pathlib import Path

# Application version and minimum supported RomM backend release
APP_VERSION = "0.9.3"
MIN_ROMM_VERSION = (5, 5, 2)
USER_AGENT = f"retrobridge/{APP_VERSION}"

# Bundled read-only application assets inside src/ (copied to /app in Docker)
APP_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = APP_DIR / "config"
DEFAULTS_DIR = APP_DIR / "defaults"
DEFAULT_MAPPINGS_DIR = DEFAULTS_DIR / "mappings"
DEFAULT_PROTECTED_DIRS_FILE = DEFAULTS_DIR / "protected-dirs.default.txt"
DOCS_DIR = APP_DIR / "docs"
TRANSLATIONS_FILE = CONFIG_DIR / "translations.json"
DEPLOY_TEMPLATES_FILE = CONFIG_DIR / "deploy-templates.json"

# Runtime endpoints & mounted volumes.
# ROMs/Master and ROMs/Projections must share the same filesystem mount (same st_dev)
# so os.link() creates zero-copy hardlinks instead of duplicating gigabytes of ROMs.
ROMM_URL = os.environ.get("ROMM_URL", "").strip().rstrip("/")
ROMM_TOKEN = os.environ.get("ROMM_API_TOKEN", "").strip()
ROMS_ROOT = Path(os.environ.get("ROMS_ROOT", "/roms"))
MASTER_DIR = ROMS_ROOT / "Master"
PROJECTIONS_DIR = ROMS_ROOT / "Projections"
BIOS_ROOT = Path(os.environ.get("BIOS_ROOT", "/bios"))
BIOS_PROJECTIONS_DIR = BIOS_ROOT / "Projections"

# Unified persistent data root (/data by default), with optional env overrides
DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
PRESETS_DIR = Path(os.environ.get("PRESETS_DIR", str(DATA_DIR / "presets")))
MAPPINGS_DIR = Path(os.environ.get("MAPPINGS_DIR", str(DATA_DIR / "mappings")))

# Isolated runtime state files stored under DATA_DIR (never mixed into presets/)
PROTECTED_DIRS_FILE = DATA_DIR / "protected-dirs.txt"
DEPLOY_SECRETS_FILE = DATA_DIR / "deploy-secrets.json"
JOBS_STATE_FILE = DATA_DIR / "jobs-state.json"
TOOLS_CONFIG_FILE = DATA_DIR / "tools-config.json"
LOG_FILE = DATA_DIR / "retrobridge.log"
RCLONE_BIN = os.environ.get("RCLONE_BIN", "rclone")
MAX_LOG_BYTES = 512 * 1024
AUTO_RELOAD = os.environ.get("AUTO_RELOAD", "0").strip().lower() in ("1", "true", "yes", "on")

# Placeholder tokens rejected during startup validation to prevent silent misconfiguration
_PLACEHOLDER_TOKENS = {
    "rmm_your_token_here",
    "rmm_replace_with_your_token",
    "your_token_here",
    "change_me",
}

# Projection manifests and built-in OS/frontend noise filters
ROM_MANIFEST_NAME = ".retrobridge-manifest.json"
BIOS_MANIFEST_NAME = ".retrobridge-bios-manifest.json"
PROTECTED_NAMES = {ROM_MANIFEST_NAME, BIOS_MANIFEST_NAME, ".stfolder", ".stignore"}
PROTECTED_DIRS = {"@eaDir", "#recycle", "media", "Imgs", "Saves", "States", ".stversions", "bezels", "cheats"}
IGNORE_FILES = {".DS_Store", "Thumbs.db", "desktop.ini"}
INVENTORY_IGNORE_EXTS = {".srm", ".sav", ".state", ".auto", ".rtc", ".oops", ".png", ".jpg", ".jpeg", ".xml", ".txt", ".db"}

# RomM 5.5.2+ native arcade emulator-family slugs (ordered for UI presentation).
# Subfolders beneath these platforms (e.g. fbneo/cps1, fba/neogeo, mame/mame2003plus)
# are auto-discovered and routed to dedicated console system directories.
ARCADE_PLATFORMS = ["fbneo", "fba", "mame", "mame-advmame", "neogeomvs", "neogeoaes", "arcade"]
ARCADE_PLATFORMS_SET = set(ARCADE_PLATFORMS)
DISC_EXTS = {".chd", ".cue", ".iso", ".bin", ".img", ".pbp", ".rvz", ".gcz", ".cso", ".gdi", ".ccd", ".mds"}

# Strict input validation regexes preventing path traversal and config/shell injection
PRESET_ID_RE = re.compile(r"^[a-zA-Z0-9._-]+$")
MAPPING_NAME_RE = re.compile(r"^[a-zA-Z0-9._-]+\.tsv$")
SLUG_RE = re.compile(r"^[a-zA-Z0-9._-]+$")
BIOS_KEY_RE = re.compile(r"^[a-zA-Z0-9._-]+(?:/[^/\\\t\r\n]+)?$")
SECTION_HEADER_RE = re.compile(r"^\[([a-zA-Z0-9._-]+)\]$")
HOST_RE = re.compile(r"^[a-zA-Z0-9._:-]+$")
BWLIMIT_RE = re.compile(r"^[0-9]+(?:\.[0-9]+)?[kKmMgG]?$")


def validate_startup_config() -> None:
    """Validate required environment variables at startup and raise a clear RuntimeError if missing."""
    errors: list[str] = []

    if not ROMM_URL:
        errors.append("ROMM_URL is missing. Set ROMM_URL in .env (e.g. http://romm:8080).")
    elif not ROMM_URL.startswith(("http://", "https://")):
        errors.append(f"ROMM_URL must start with http:// or https:// (got: {ROMM_URL!r}).")

    if not ROMM_TOKEN:
        errors.append("ROMM_API_TOKEN is missing. Create a Client API Token in RomM and set it in .env.")
    elif ROMM_TOKEN.lower() in _PLACEHOLDER_TOKENS:
        errors.append("ROMM_API_TOKEN still contains the template placeholder. Replace it with your real RomM token in .env.")

    for env_name, raw_val in (("ROMS_ROOT", str(ROMS_ROOT)), ("BIOS_ROOT", str(BIOS_ROOT)), ("DATA_DIR", str(DATA_DIR))):
        if not raw_val.strip():
            errors.append(f"{env_name} cannot be empty.")

    if errors:
        bullet_list = "\n".join(f"  - {e}" for e in errors)
        raise RuntimeError(
            f"RetroBridge startup configuration error (check your .env file):\n{bullet_list}"
        )


def validate_preset_id(preset_id: str) -> str:
    """Validate and return a safe preset identifier suitable for a JSON filename."""
    pid = (preset_id or "").strip()
    if not pid or not PRESET_ID_RE.match(pid):
        raise ValueError("Invalid preset ID (allowed characters: letters, digits, ., _, -).")
    return pid


def resolve_rom_target_dir(target_subdir: str) -> Path:
    """Resolve and validate a ROM projection subdirectory safely inside ROMs/Projections."""
    sub = (target_subdir or "").strip().strip("/")
    if not sub or ".." in Path(sub).parts:
        raise ValueError("Invalid ROM target_subdir.")
    base = PROJECTIONS_DIR.resolve()
    target = (base / sub).resolve()
    try:
        target.relative_to(base)
    except ValueError as exc:
        raise ValueError("ROM target_subdir escapes ROMs/Projections.") from exc
    if target == base:
        raise ValueError("ROM target_subdir cannot be the Projections root itself.")
    return target


def resolve_bios_target_dir(target_subdir: str) -> Path:
    """Resolve and validate a BIOS projection subdirectory safely inside BIOS/Projections."""
    sub = (target_subdir or "").strip().strip("/")
    if not sub or ".." in Path(sub).parts:
        raise ValueError("Invalid BIOS target_subdir.")
    base = BIOS_PROJECTIONS_DIR.resolve()
    target = (base / sub).resolve()
    try:
        target.relative_to(base)
    except ValueError as exc:
        raise ValueError("BIOS target_subdir escapes BIOS/Projections.") from exc
    if target == base:
        raise ValueError("BIOS target_subdir cannot be the BIOS/Projections root itself.")
    return target


def validate_sys_dirname(name: str) -> str:
    """Validate a single system or multi-disc subfolder name (no path traversal)."""
    clean = (name or "").strip().strip("/")
    if not clean or "/" in clean or "\\" in clean or clean in (".", ".."):
        raise ValueError(f"Invalid subfolder name: {name!r}")
    return clean
