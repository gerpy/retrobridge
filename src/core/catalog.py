# SPDX-License-Identifier: GPL-3.0-or-later
"""
RetroBridge Core — Shared ROM Catalog, Arcade Discovery & Text Formatting Helpers

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
Description      : Transversal domain helpers shared across projection, collection tools,
                   curation audits, and health diagnostics (platform filtering, RomM path
                   resolution, arcade subfolder & homonym discovery, Western title fallback,
                   editorial arcade deduplication, and TXT/TSV row formatting).
"""

import os
import re
import unicodedata
from pathlib import Path

from core import config, fs, romm_client

_SLUG_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_NON_WESTERN_RE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\uff00-\uffef]")
_SLUG_DEDUPE_RE = re.compile(r"--\d+$")

# Uppercase tokens preserved when humanizing a RomM slug as a last-resort Western fallback
_SLUG_UPPER_TOKENS = {
    "ii", "iii", "iv", "vi", "vii", "viii", "ix", "xi", "xii",
    "gg", "dx", "ex", "hd", "3d", "2d", "vs", "rpg", "sd",
}

# Cap lazy per-ROM detail lookups during a single export/audit to avoid slow bursts
_MAX_DETAIL_LOOKUPS = 60

# Deterministic platform priority when editorial mode merges duplicate arcade .zip romsets
EDITORIAL_ARCADE_PRIORITY = (
    "fbneo",
    "neogeomvs",
    "neogeoaes",
    "mame",
    "mame-advmame",
    "fba",
    "arcade",
)
_EDITORIAL_PRIO_MAP = {slug: idx for idx, slug in enumerate(EDITORIAL_ARCADE_PRIORITY)}


# ---------- RomM Path & Platform Filtering Helpers ----------

def norm_fs_rel(fs_path: str) -> str:
    """Normalize a RomM fs_path into a path relative to the ROMs Master root."""
    p = (fs_path or "").strip("/")
    if p.startswith("roms/"):
        p = p[len("roms/"):]
    return p


def normalize_platform_filter(raw: dict | None, default_mode: str = "all_except") -> dict:
    """Normalize a platform scope dictionary into `{mode: include_only|all_except, selected: [...]}`."""
    src = raw if isinstance(raw, dict) else {}
    mode = src.get("mode", default_mode)
    if mode not in ("include_only", "all_except"):
        mode = default_mode
    selected = sorted({str(s).strip() for s in (src.get("selected") or []) if str(s).strip()})
    return {"mode": mode, "selected": selected}


def platform_in_step_a(platform_slug: str, plat_cfg: dict) -> bool:
    """Evaluate whether a platform slug passes a platform filter (include_only or all_except)."""
    selected = set(plat_cfg.get("selected", []))
    return (platform_slug not in selected) if plat_cfg.get("mode") == "all_except" else (platform_slug in selected)


def rom_disk_path(rom: dict) -> Path:
    """Resolve the physical path inside MASTER_DIR from a RomM ROM entry's fs_path and fs_name."""
    return config.MASTER_DIR / norm_fs_rel(rom.get("fs_path") or "") / rom["fs_name"]


def extract_subfolder(rom: dict) -> str:
    """Extract the relative subfolder beneath the platform directory from RomM's fs_path."""
    fs_path = norm_fs_rel(rom.get("fs_path") or "")
    parts = [p for p in fs_path.split("/") if p]
    return "/".join(parts[1:]) if len(parts) > 1 else ""


# ---------- Arcade Source & Homonym Discovery (RomM >= 5.5.2) ----------

def _count_valid_files(directory: Path) -> int:
    """Fast file counter using os.scandir(), skipping junk metadata files."""
    count = 0
    try:
        with os.scandir(directory) as it:
            for entry in it:
                name = entry.name
                if name in config.IGNORE_FILES or name.startswith("._"):
                    continue
                if entry.is_file(follow_symlinks=True):
                    count += 1
    except OSError:
        pass
    return count


def discover_arcade_sources() -> list[dict]:
    """Scan RomM 5.5+ arcade platform directories (fbneo, fba, mame, neogeomvs, arcade) and subfolders."""
    sources: list[dict] = []

    for pslug in config.ARCADE_PLATFORMS:
        pdir = config.MASTER_DIR / pslug
        if not pdir.is_dir():
            continue

        subdirs = sorted(
            p for p in pdir.iterdir()
            if p.is_dir() and not p.name.startswith(".") and p.name not in config.PROTECTED_DIRS
        )
        root_count = _count_valid_files(pdir)

        if root_count > 0 or not subdirs:
            sources.append({
                "id": f"Master/{pslug}",
                "label": f"{pslug} (Master/{pslug})",
                "path": str(pdir),
                "platform_slug": pslug,
                "romm_fs_rel": pslug,
                "subdir": "",
                "file_count": root_count,
            })

        for sub in subdirs:
            sources.append({
                "id": f"Master/{pslug}/{sub.name}",
                "label": f"{sub.name} (Master/{pslug})",
                "path": str(sub),
                "platform_slug": pslug,
                "romm_fs_rel": f"{pslug}/{sub.name}",
                "subdir": sub.name,
                "file_count": _count_valid_files(sub),
            })

    return sources


def find_arcade_homonyms(source_ids: list[str] | None = None) -> list[dict]:
    """Find arcade filenames present in multiple selected sources for optional manual override."""
    discovered = discover_arcade_sources()
    by_id = {s["id"]: s for s in discovered}
    if source_ids:
        selected = [by_id[sid] for sid in source_ids if sid in by_id]
    else:
        selected = discovered

    files_map: dict[str, list[dict]] = {}
    for src in selected:
        root = Path(src["path"])
        if not root.is_dir():
            continue
        for f in sorted(root.iterdir()):
            if not f.is_file() or fs.is_junk_file(f):
                continue
            files_map.setdefault(f.name, []).append({
                "source_id": src["id"],
                "label": src["label"],
                "platform_slug": src["platform_slug"],
                "size": f.stat().st_size,
            })

    return [
        {"filename": fname, "sources": entries}
        for fname, entries in sorted(files_map.items(), key=lambda x: x[0].lower())
        if len(entries) > 1
    ]


# ---------- Western Title Normalization, Editorial Arcade Dedupe & Row Formatting ----------

def slugify_filename_part(text: str) -> str:
    """Convert arbitrary text into a lowercase ASCII hyphen-separated filename token."""
    raw = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode("ascii").lower()
    slug = _SLUG_NON_ALNUM_RE.sub("-", raw).strip("-")
    return slug or "unnamed"


def _clean_cell(value: str) -> str:
    """Strip tabs and line breaks from a single exported field."""
    return str(value or "").replace("\t", " ").replace("\r", "").replace("\n", " ").strip()


def _is_western_text(text: str) -> bool:
    """Return True if `text` is non-empty and free of CJK/Hangul scripts."""
    s = (text or "").strip()
    return bool(s) and not _NON_WESTERN_RE.search(s)


def _humanize_slug(slug: str) -> str:
    """Convert a RomM slug (e.g. 'power-strike-ii--1') into a clean Western display title."""
    s = _SLUG_DEDUPE_RE.sub("", (slug or "").strip()).strip("-")
    if not s or not _is_western_text(s):
        return ""
    words = []
    for tok in s.split("-"):
        if not tok:
            continue
        low = tok.lower()
        if low in _SLUG_UPPER_TOKENS:
            words.append(low.upper())
        else:
            words.append(tok[0].upper() + tok[1:] if len(tok) > 1 else tok.upper())
    return " ".join(words)


def _pick_western_alt_name(rom: dict) -> str:
    """Pick the first Latin/Western title from RomM's alternative_names metadata if available."""
    meta = rom.get("metadatum") if isinstance(rom.get("metadatum"), dict) else {}
    igdb = rom.get("igdb_metadata") if isinstance(rom.get("igdb_metadata"), dict) else {}
    ss = rom.get("ss_metadata") if isinstance(rom.get("ss_metadata"), dict) else {}

    candidates: list[str] = []
    for container in (rom, meta, igdb, ss):
        alt = container.get("alternative_names")
        if isinstance(alt, list):
            for item in alt:
                if isinstance(item, str) and item.strip():
                    candidates.append(item.strip())
    for cand in candidates:
        if _is_western_text(cand):
            return cand
    return ""


def resolve_game_title(
    rom: dict,
    western_only: bool = True,
    detail_cache: dict[int, dict] | None = None,
) -> str:
    """Resolve the display game title, substituting Western/Latin names for Japanese/CJK titles when enabled."""
    raw_name = (rom.get("name") or "").strip()
    fs_name = (rom.get("fs_name") or "").strip()
    fs_no_tags = (rom.get("fs_name_no_tags") or "").strip()
    fs_no_ext = (rom.get("fs_name_no_ext") or "").strip()
    slug = (rom.get("slug") or "").strip()
    platform = (rom.get("platform_slug") or rom.get("platform_fs_slug") or "").strip()
    is_arcade = platform in config.ARCADE_PLATFORMS_SET

    if raw_name and (not western_only or _is_western_text(raw_name)):
        return raw_name

    def _alt_from_detail() -> str:
        """Lazily fetch full ROM metadata (capped per batch) to find a Latin alternative title."""
        alt = _pick_western_alt_name(rom)
        if alt:
            return alt
        rid = rom.get("id")
        if detail_cache is None or rid is None:
            return ""
        rid_int = int(rid)
        if rid_int not in detail_cache:
            if len(detail_cache) >= _MAX_DETAIL_LOOKUPS:
                return ""
            try:
                detail_cache[rid_int] = romm_client.fetch_rom_detail(rid_int)
            except Exception:
                detail_cache[rid_int] = {}
        return _pick_western_alt_name(detail_cache[rid_int])

    if not is_arcade:
        if _is_western_text(fs_no_tags):
            return fs_no_tags
        alt = _alt_from_detail()
        if alt:
            return alt
        hslug = _humanize_slug(slug)
        if hslug:
            return hslug
    else:
        alt = _alt_from_detail()
        if alt:
            return alt
        hslug = _humanize_slug(slug)
        if hslug:
            return hslug
        if _is_western_text(fs_no_tags):
            return fs_no_tags

    return raw_name or fs_no_tags or fs_no_ext or (Path(fs_name).stem if fs_name else "")


def extract_rom_row(
    rom: dict,
    western_only: bool = True,
    detail_cache: dict[int, dict] | None = None,
) -> tuple[str, str, str, str]:
    """Extract a clean (platform, subfolder, rom_filename, game_name) 4-tuple from a RomM ROM."""
    platform = (rom.get("platform_slug") or rom.get("platform_fs_slug") or "").strip()
    subfolder = extract_subfolder(rom)
    rom_filename = (rom.get("fs_name") or "").strip()
    game_name = resolve_game_title(rom, western_only=western_only, detail_cache=detail_cache)
    return (
        _clean_cell(platform),
        _clean_cell(subfolder),
        _clean_cell(rom_filename),
        _clean_cell(game_name),
    )


def sort_rom_rows(rows: list[tuple[str, str, str, str]]) -> list[tuple[str, str, str, str]]:
    """Sort 4-tuple ROM rows deterministically by platform, subfolder, filename, and game title."""
    return sorted(rows, key=lambda r: (r[0].lower(), r[1].lower(), r[2].lower(), r[3].lower()))


def format_rom_rows_txt(rows: list[tuple[str, str, str, str]]) -> str:
    """Format sorted ROM rows as clean, quote-free human-readable lines: '[platform/sub] rom | game'."""
    ordered = sort_rom_rows(rows)
    lines: list[str] = []
    for plat, sub, rom_fn, game_title in ordered:
        loc = f"{plat}/{sub}" if sub else plat
        safe_game = game_title.replace("|", "-")
        if safe_game:
            lines.append(f"[{loc}] {rom_fn} | {safe_game}")
        else:
            lines.append(f"[{loc}] {rom_fn}")
    return ("\n".join(lines) + "\n") if lines else ""


def format_rom_rows_tsv(rows: list[tuple[str, str, str, str]]) -> str:
    """Sort 4-column rows deterministically and format them as a UTF-8 TSV document."""
    ordered = sort_rom_rows(rows)
    lines = ["platform\tsubfolder\trom\tgame"]
    for plat, sub, rom_fn, game_title in ordered:
        lines.append(f"{plat}\t{sub}\t{rom_fn}\t{game_title}")
    return "\n".join(lines) + "\n"


def format_rom_rows(rows: list[tuple[str, str, str, str]], export_format: str = "txt") -> str:
    """Format ROM rows in the requested text format ('txt' or 'tsv')."""
    return format_rom_rows_tsv(rows) if export_format == "tsv" else format_rom_rows_txt(rows)


def _arcade_sort_key(rom: dict) -> tuple:
    """Return the deterministic editorial priority sort key for an arcade ROM entry."""
    return (
        _EDITORIAL_PRIO_MAP.get((rom.get("platform_slug") or "").strip(), 99),
        (rom.get("platform_slug") or "").lower(),
        extract_subfolder(rom).lower(),
        int(rom.get("id") or 0),
    )


def dedupe_arcade_editorial(rom_items: list[dict]) -> list[dict]:
    """Merge duplicate arcade romsets (same .zip filename across FBNeo/FBA/MAME/Neo Geo) by priority."""
    kept: list[dict] = []
    arcade_groups: dict[str, list[dict]] = {}

    for r in rom_items:
        pslug = (r.get("platform_slug") or r.get("platform_fs_slug") or "").strip()
        fname_key = (r.get("fs_name") or "").strip().lower()
        if pslug in config.ARCADE_PLATFORMS_SET and fname_key:
            arcade_groups.setdefault(fname_key, []).append(r)
        else:
            kept.append(r)

    for group in arcade_groups.values():
        group.sort(key=_arcade_sort_key)
        kept.append(group[0])

    return kept
