# SPDX-License-Identifier: GPL-3.0-or-later
"""
RetroBridge Core — Configuration, Paths, Constants & Startup Validation

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
Description      : Centralizes runtime paths (flexible Master/Projections paths for ROMs
                   and BIOS), RomM >= 5.5.2 compatibility constants, bundled default template
                   locations, strict path-traversal guards, and fail-fast startup validation.
"""

import os
import re
from pathlib import Path

# Application version and minimum supported RomM backend release
APP_VERSION = "0.9.5"
MIN_ROMM_VERSION = (5, 5, 2)
USER_AGENT = f"retrobridge/{APP_VERSION}"

# Bundled read-only application assets inside src/ (copied to /app in Docker)
APP_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = APP_DIR / "config"
I18N_DIR = CONFIG_DIR / "i18n"
DEFAULTS_DIR = APP_DIR / "defaults"
DEFAULT_MAPPINGS_DIR = DEFAULTS_DIR / "mappings"
DEFAULT_PROTECTED_DIRS_DIR = DEFAULTS_DIR / "protected-dirs"
DEFAULT_DEPLOY_TEMPLATES_DIR = DEFAULTS_DIR / "deploy-templates"
DOCS_DIR = APP_DIR / "docs"


def _resolve_subdir_under_root(root: Path, subdir: str, env_name: str) -> Path:
    """Resolve a configurable relative subfolder beneath `root` without allowing path traversal."""
    raw = (subdir or "").strip().strip("/\\")
    if not raw or raw == ".":
        return root
    rel = Path(raw)
    if rel.is_absolute() or ".." in rel.parts:
        raise ValueError(f"{env_name} must be a safe relative path beneath {root} (got: {subdir!r}).")
    return root / rel


# Runtime endpoints & mounted volumes.
# ROMs Master and Projections do not need to be named "Master" or "Projections":
# they are configured via ROMS_MASTER_SUBDIR / ROMS_PROJECTIONS_SUBDIR under a single
# ROMS_ROOT mount (or direct ROMS_MASTER_DIR / ROMS_PROJECTIONS_DIR overrides), and verified
# at runtime with a real os.link() hardlink probe.
ROMM_URL = os.environ.get("ROMM_URL", "").strip().rstrip("/")
ROMM_TOKEN = os.environ.get("ROMM_API_TOKEN", "").strip()

ROMS_ROOT = Path(os.environ.get("ROMS_ROOT", "/roms"))
ROMS_MASTER_SUBDIR = os.environ.get("ROMS_MASTER_SUBDIR", "Master").strip()
ROMS_PROJECTIONS_SUBDIR = os.environ.get("ROMS_PROJECTIONS_SUBDIR", "Projections").strip()

_raw_roms_master_dir = os.environ.get("ROMS_MASTER_DIR", "").strip()
_raw_roms_proj_dir = os.environ.get("ROMS_PROJECTIONS_DIR", "").strip()
_path_config_errors: list[str] = []

if _raw_roms_master_dir:
    MASTER_DIR = Path(_raw_roms_master_dir)
else:
    try:
        MASTER_DIR = _resolve_subdir_under_root(ROMS_ROOT, ROMS_MASTER_SUBDIR, "ROMS_MASTER_SUBDIR")
    except ValueError as exc:
        _path_config_errors.append(str(exc))
        MASTER_DIR = ROMS_ROOT / "Master"

if _raw_roms_proj_dir:
    PROJECTIONS_DIR = Path(_raw_roms_proj_dir)
else:
    try:
        PROJECTIONS_DIR = _resolve_subdir_under_root(ROMS_ROOT, ROMS_PROJECTIONS_SUBDIR, "ROMS_PROJECTIONS_SUBDIR")
    except ValueError as exc:
        _path_config_errors.append(str(exc))
        PROJECTIONS_DIR = ROMS_ROOT / "Projections"

# BIOS paths: BIOS files are API-copied (never hardlinked), so BIOS Master and BIOS Projections
# can be mounted from completely independent host paths and volumes.
BIOS_ROOT = Path(os.environ.get("BIOS_ROOT", "/bios"))
_raw_bios_master_dir = os.environ.get("BIOS_MASTER_DIR", "").strip()
_raw_bios_proj_dir = os.environ.get("BIOS_PROJECTIONS_DIR", "").strip()
BIOS_MASTER_DIR = Path(_raw_bios_master_dir) if _raw_bios_master_dir else (BIOS_ROOT / "Master")
BIOS_PROJECTIONS_DIR = Path(_raw_bios_proj_dir) if _raw_bios_proj_dir else (BIOS_ROOT / "Projections")

# Unified persistent data root (/data by default), with optional env overrides.
# Editable collections (presets, mappings, protected-dirs, deploy-templates) each use
# one small independent file per entry so git pulls never overwrite user customizations.
DATA_DIR = Path(os.environ.get("DATA_DIR", "/data"))
PRESETS_DIR = Path(os.environ.get("PRESETS_DIR", str(DATA_DIR / "presets")))
MAPPINGS_DIR = Path(os.environ.get("MAPPINGS_DIR", str(DATA_DIR / "mappings")))
PROTECTED_DIRS_DIR = Path(os.environ.get("PROTECTED_DIRS_DIR", str(DATA_DIR / "protected-dirs")))
DEPLOY_TEMPLATES_DIR = Path(os.environ.get("DEPLOY_TEMPLATES_DIR", str(DATA_DIR / "deploy-templates")))

# Legacy monolithic file path kept solely for automatic one-time migration into PROTECTED_DIRS_DIR
LEGACY_PROTECTED_DIRS_FILE = DATA_DIR / "protected-dirs.txt"

# Isolated runtime state files stored under DATA_DIR (never mixed into presets/)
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
PACK_NAME_RE = re.compile(r"^[a-zA-Z0-9._-]+$")
SLUG_RE = re.compile(r"^[a-zA-Z0-9._-]+$")
BIOS_KEY_RE = re.compile(r"^[a-zA-Z0-9._-]+(?:/[^/\\\t\r\n]+)?$")
SECTION_HEADER_RE = re.compile(r"^\[([a-zA-Z0-9._-]+)\]$")
HOST_RE = re.compile(r"^[a-zA-Z0-9._:-]+$")
BWLIMIT_RE = re.compile(r"^[0-9]+(?:\.[0-9]+)?[kKmMgG]?$")


def _paths_overlap(a: Path, b: Path) -> bool:
    """Return True if two directories are identical or one is nested inside the other."""
    ra, rb = a.resolve(), b.resolve()
    if ra == rb:
        return True
    try:
        ra.relative_to(rb)
        return True
    except ValueError:
        pass
    try:
        rb.relative_to(ra)
        return True
    except ValueError:
        return False


def validate_startup_config() -> None:
    """Validate required environment variables and non-overlapping paths at startup."""
    errors: list[str] = list(_path_config_errors)

    if not ROMM_URL:
        errors.append("ROMM_URL is missing. Set ROMM_URL in .env (e.g. http://romm:8080).")
    elif not ROMM_URL.startswith(("http://", "https://")):
        errors.append(f"ROMM_URL must start with http:// or https:// (got: {ROMM_URL!r}).")

    if not ROMM_TOKEN:
        errors.append("ROMM_API_TOKEN is missing. Create a Client API Token in RomM and set it in .env.")
    elif ROMM_TOKEN.lower() in _PLACEHOLDER_TOKENS:
        errors.append("ROMM_API_TOKEN still contains the template placeholder. Replace it with your real RomM token in .env.")

    for env_name, raw_val in (
        ("MASTER_DIR", str(MASTER_DIR)),
        ("PROJECTIONS_DIR", str(PROJECTIONS_DIR)),
        ("BIOS_PROJECTIONS_DIR", str(BIOS_PROJECTIONS_DIR)),
        ("DATA_DIR", str(DATA_DIR)),
    ):
        if not raw_val.strip():
            errors.append(f"{env_name} cannot be empty.")

    if _paths_overlap(MASTER_DIR, PROJECTIONS_DIR):
        errors.append(
            f"ROMs Master ({MASTER_DIR}) and Projections ({PROJECTIONS_DIR}) must be distinct, non-nested directories."
        )
    if _paths_overlap(BIOS_MASTER_DIR, BIOS_PROJECTIONS_DIR):
        errors.append(
            f"BIOS Master ({BIOS_MASTER_DIR}) and Projections ({BIOS_PROJECTIONS_DIR}) must be distinct, non-nested directories."
        )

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


def _resolve_target_dir(base_dir: Path, target_subdir: str, label: str) -> Path:
    """Resolve and validate a projection subdirectory safely confined inside `base_dir`."""
    sub = (target_subdir or "").strip().strip("/")
    if not sub or ".." in Path(sub).parts:
        raise ValueError(f"Invalid {label} target_subdir.")
    base = base_dir.resolve()
    target = (base / sub).resolve()
    try:
        target.relative_to(base)
    except ValueError as exc:
        raise ValueError(f"{label} target_subdir escapes {base_dir}.") from exc
    if target == base:
        raise ValueError(f"{label} target_subdir cannot be the {label} projections root itself.")
    return target


def resolve_rom_target_dir(target_subdir: str) -> Path:
    """Resolve and validate a ROM projection subdirectory safely inside PROJECTIONS_DIR."""
    return _resolve_target_dir(PROJECTIONS_DIR, target_subdir, "ROM")


def resolve_bios_target_dir(target_subdir: str) -> Path:
    """Resolve and validate a BIOS projection subdirectory safely inside BIOS_PROJECTIONS_DIR."""
    return _resolve_target_dir(BIOS_PROJECTIONS_DIR, target_subdir, "BIOS")


def validate_sys_dirname(name: str) -> str:
    """Validate a single system or multi-disc subfolder name (no path traversal)."""
    clean = (name or "").strip().strip("/")
    if not clean or "/" in clean or "\\" in clean or clean in (".", ".."):
        raise ValueError(f"Invalid subfolder name: {name!r}")
    return clean
