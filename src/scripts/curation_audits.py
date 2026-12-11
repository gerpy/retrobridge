# SPDX-License-Identifier: GPL-3.0-or-later
r"""
RetroBridge Script — Read-Only Curation Audits (Coverage, Modular Arcade Parity, Unified Duplicates, Hygiene)

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
Description      : Provides four read-only curation diagnostic engines bridging RomM 5.5.2+,
                   saved projection presets (/data/presets/project-rom-*.json), and the read-only
                   ROMs/Master filesystem:
                     1. Coverage & Orphans  (platform-scoped: uncollected, unprojected, RomM
                                             ghosts, and unindexed files in ROMs/Master)
                     2. Arcade Parity       (modular Set A vs Set B across real Master/ arcade
                                             subfolders: A\B, B\A, A&B, probable renames,
                                             subfolder mismatches, stray BIOS & ZIP health)
                     3. Duplicates          (collection & platform scoped: intra-platform
                                             languages/regions/revisions, No-Intro original vs
                                             [T-En]/[Hack] pairs, same-platform arcade subfolder
                                             duplicates, and cross-platform ports)
                     4. Catalog Hygiene     (collection & platform scoped: 50/60 Hz PAL home
                                             consoles, multi-disc .m3u/.cue health excluding
                                             hardware names like CD32, and unidentified entries)
"""

import os
import re
import unicodedata
import zipfile
from pathlib import Path

from core import catalog, config, fs, logging_store, presets, romm_client

# Known arcade BIOS / device archives that should live in BIOS/Master rather than ROMs/Master
KNOWN_ARCADE_BIOS_ZIPS = {
    "neogeo.zip",
    "pgm.zip",
    "qsound.zip",
    "qsound_hle.zip",
    "skns.zip",
    "isgsm.zip",
    "decocass.zip",
    "ym2608.zip",
    "namcoc69.zip",
    "namcoc70.zip",
    "namcoc75.zip",
    "midssio.zip",
    "galgbios.zip",
    "bubsys.zip",
    "taitofx1.zip",
    "coh1000a.zip",
    "coh1000c.zip",
    "coh1000e.zip",
    "coh1000t.zip",
    "coh1002e.zip",
    "coh1002m.zip",
    "coh3002c.zip",
    "coh3002t.zip",
    "naomi.zip",
    "awbios.zip",
    "hikaru.zip",
}

# Home consoles sensitive to 50 Hz PAL slowdown (excludes handheld LCD systems)
PAL_SENSITIVE_HOME_CONSOLES = {
    "nes",
    "famicom",
    "fds",
    "snes",
    "sfam",
    "n64",
    "ngc",
    "wii",
    "sms",
    "genesis",
    "megadrive",
    "segacd",
    "sega32",
    "32x",
    "sg1000",
    "saturn",
    "dc",
    "psx",
    "ps2",
    "pce",
    "tg16",
    "supergrafx",
    "turbografx-cd",
    "pcecd",
    "tgcd",
    "pc-fx",
    "pcfx",
    "neogeoaes",
    "neo-geo-cd",
    "neogeocd",
    "3do",
    "jaguar",
    "colecovision",
    "intellivision",
    "odyssey-2",
    "atari2600",
    "atari5200",
    "atari7800",
    "xbox",
}

_NON_PROVIDER_ID_KEYS = {"id", "platform_id"}

# Title normalization regexes for editorial duplicate & rename detection
_BRACKET_TAGS_RE = re.compile(r"[\(\[][^\)\]]*[\)\]]")
_LEAD_ARTICLE_RE = re.compile(r"^(?:the|a|an|le|la|les|l')\s+", re.I)
_TRAIL_ARTICLE_RE = re.compile(r",\s*(?:the|a|an|le|la|les)$", re.I)
_EDITION_NOISE_RE = re.compile(
    r"\b(?:director'?s?\s+cut|definitive\s+edition|goty|game\s+of\s+the\s+year|remastered|"
    r"hd\s+remaster|hd|dx|deluxe|complete\s+edition|ultimate\s+edition|special\s+edition|"
    r"anniversary\s+edition|collector'?s?\s+edition|international|turbo|plus|advance|pocket)\b",
    re.I,
)
# No-Intro / Myrient + user-patched [T-En] / [T-Fr] / [Hack ...] detection
_PATCH_BRACKET_RE = re.compile(
    r"\[[^\]]*(?:\bt-[a-z]{2}\b|\btr\b|\btrans(?:lation)?\b|\bhack\b|\bpatch\b|\bredux\b|\bmsu-?1\b|\bfastrom\b|\bsa-?1\b|\brestored\b|\buncensored\b|\bimprovement\b|\badd\b|\bfix\b)[^\]]*\]",
    re.I,
)
_PATCH_TITLE_WORD_RE = re.compile(
    r"\b(?:redux|restored|uncensored|retranslated|relocalization|translation|msu-?1|fastrom|sa-?1|improvement|hack|colorization|patched)\b",
    re.I,
)
_LANG_TAG_RE = re.compile(r"\(((?:[A-Z][a-z])(?:,[A-Z][a-z])*)\)")
_REV_TAG_RE = re.compile(r"\((?:Rev\s*[A-Za-z0-9.]+|v[0-9.]+|Beta\s*[0-9]*|Proto\s*[0-9]*)\)", re.I)
_NON_ALNUM_SPACE_RE = re.compile(r"[^a-z0-9]+")
_ROMAN_MAP = {
    "ii": "2",
    "iii": "3",
    "iv": "4",
    "v": "5",
    "vi": "6",
    "vii": "7",
    "viii": "8",
    "ix": "9",
    "x": "10",
    "xi": "11",
    "xii": "12",
}

# Region & multi-disc filename detection regexes.
# _DISC_TAG_RE explicitly matches (Disc 1..99), (Disk 1..99 / A..D), (Side A..D / 1..4), or (CD 1..9)
# while NEVER matching console/media names like Amiga (CD32), (CDTV), (CD-i), or (CD-ROM).
_PAL_TAG_RE = re.compile(
    r"\((?:[^)]*\b(?:europe|eur|pal|france|germany|spain|italy|uk|australia|netherlands|sweden)\b[^)]*)\)",
    re.I,
)
_NTSC_TAG_RE = re.compile(
    r"\((?:[^)]*\b(?:usa|us|ntsc|world|japan|jpn|jp)\b[^)]*)\)",
    re.I,
)
_DISC_TAG_RE = re.compile(
    r"\((?:(?:disc|disk)\s*(?:[1-9][0-9]?|[a-d])|cd\s*[1-9]|side\s*[a-d1-4])\)",
    re.I,
)
_CUE_FILE_RE = re.compile(r'^\s*FILE\s+"([^"]+)"', re.I)
_CUE_FILE_UNQUOTED_RE = re.compile(r"^\s*FILE\s+(\S+)", re.I)

# Suspiciously small arcade ZIP threshold (bytes) — often an orphaned Split clone missing its parent
_TINY_ARCADE_ZIP_BYTES = 10 * 1024


# ---------- Shared Helpers ----------

def _fmt_size_mb(size_bytes: int) -> str:
    """Format a byte count concisely in KB, MB, or GB."""
    b = max(0, int(size_bytes or 0))
    if b >= 1024 * 1024 * 1024:
        return f"{b / (1024 * 1024 * 1024):.2f} GB"
    if b >= 1024 * 1024:
        return f"{b / (1024 * 1024):.1f} MB"
    if b >= 1024:
        return f"{b / 1024:.0f} KB"
    return f"{b} B"


def _rom_loc(rom: dict) -> str:
    """Return 'platform/subfolder' or 'platform' for a RomM ROM entry."""
    plat = (rom.get("platform_slug") or rom.get("platform_fs_slug") or "").strip()
    sub = catalog.extract_subfolder(rom)
    return f"{plat}/{sub}" if sub else plat


def _rom_source_id(rom: dict) -> str:
    """Map an arcade ROM to its canonical discover_arcade_sources() ID (e.g. 'Master/fbneo/cps1')."""
    plat = (rom.get("platform_slug") or rom.get("platform_fs_slug") or "").strip()
    sub = catalog.extract_subfolder(rom)
    top_sub = sub.split("/")[0] if sub else ""
    return f"Master/{plat}/{top_sub}" if top_sub else f"Master/{plat}"


def _short_source_label(source_id: str) -> str:
    """Strip the leading 'Master/' prefix from an arcade source ID for readable UI headers."""
    s = str(source_id or "").strip()
    return s[len("Master/"):] if s.startswith("Master/") else s


def _normalize_platform_filter(raw_plat: dict | None) -> dict | None:
    """Normalize an optional {mode, selected} platform filter payload."""
    if not isinstance(raw_plat, dict):
        return None
    mode = "include_only" if raw_plat.get("mode") == "include_only" else "all_except"
    selected = sorted({str(x).strip() for x in (raw_plat.get("selected") or []) if str(x).strip()})
    # No-op filter (all_except with empty exclusion list) -> treat as unfiltered
    if mode == "all_except" and not selected:
        return None
    return {"mode": mode, "selected": selected}


def _platform_scope_suffix(plat_cfg: dict | None) -> str:
    """Return a concise filename suffix when an audit is restricted to a small subset of platforms."""
    if not plat_cfg:
        return ""
    if plat_cfg["mode"] == "include_only" and 1 <= len(plat_cfg["selected"]) <= 3:
        return "-".join(catalog.slugify_filename_part(p) for p in plat_cfg["selected"])
    return "filtered"


def _normalize_editorial_title(
    title: str,
    strip_editions: bool = True,
    strip_patches: bool = False,
) -> str:
    """Normalize a Western game title into a comparison key for duplicate & rename matching."""
    s = unicodedata.normalize("NFKD", str(title or "")).encode("ascii", "ignore").decode("ascii").lower()
    s = _BRACKET_TAGS_RE.sub(" ", s)
    s = _TRAIL_ARTICLE_RE.sub("", s.strip())
    s = _LEAD_ARTICLE_RE.sub("", s.strip())
    if strip_editions:
        s = _EDITION_NOISE_RE.sub(" ", s)
    if strip_patches:
        s = _PATCH_TITLE_WORD_RE.sub(" ", s)
    tokens = [t for t in _NON_ALNUM_SPACE_RE.split(s) if t]
    norm_tokens = [_ROMAN_MAP.get(t, t) for t in tokens]
    return " ".join(norm_tokens)


def _has_patch_or_hack_marker(rom: dict) -> bool:
    """Return True if a ROM filename carries a No-Intro/user translation or hack marker ([T-En], [Hack], etc.)."""
    fn = (rom.get("fs_name") or "").strip()
    if _PATCH_BRACKET_RE.search(fn):
        return True
    stem = (rom.get("fs_name_no_tags") or "").strip()
    return bool(_PATCH_TITLE_WORD_RE.search(stem))


def _describe_variant_tags(rom: dict) -> str:
    """Extract concise region, language, revision, and patch/hack tags from a No-Intro filename."""
    fn = (rom.get("fs_name") or "").strip()
    tags: list[str] = []
    raw_regs = [str(x).strip() for x in (rom.get("regions") or []) if str(x).strip()]
    if raw_regs:
        tags.append("/".join(raw_regs[:3]))
    m_lang = _LANG_TAG_RE.search(fn)
    if m_lang:
        tags.append(f"lang: {m_lang.group(1)}")
    elif rom.get("languages"):
        langs = [str(x).strip() for x in (rom.get("languages") or []) if str(x).strip()]
        if langs:
            tags.append(f"lang: {','.join(langs[:3])}")
    m_rev = _REV_TAG_RE.search(fn)
    if m_rev:
        tags.append(m_rev.group(0).strip("()"))
    for pm in _PATCH_BRACKET_RE.findall(fn):
        tags.append(pm.strip())
    return " · ".join(tags)


def _resolve_collection_scope(
    collection_ref: str | None,
    all_roms: list[dict],
    col_list: list[dict],
) -> tuple[list[dict], dict | None]:
    """Filter `all_roms` to a selected RomM collection if `collection_ref` is non-empty."""
    ref = str(collection_ref or "").strip()
    if not ref:
        return all_roms, None
    col = next((c for c in col_list if c["ref"] == ref), None)
    if col is None:
        raise ValueError(f"Unknown RomM collection: {ref}")
    c_ids = {int(x) for x in (col.get("rom_ids") or set())}
    scoped = [r for r in all_roms if r.get("id") is not None and int(r["id"]) in c_ids]
    return scoped, col


def _suffix_filename(default_filename: str, scope_col: dict | None, extra_suffix: str = "") -> str:
    """Append collection slug (or platform scope suffix) before the file extension."""
    parts: list[str] = []
    if scope_col:
        parts.append(catalog.slugify_filename_part(scope_col.get("name") or scope_col.get("ref") or ""))
    if extra_suffix:
        parts.append(extra_suffix)
    if not parts:
        return default_filename
    suffix = "-".join(p for p in parts if p)
    stem, dot, ext = default_filename.rpartition(".")
    return f"{stem}-{suffix}.{ext}" if dot else f"{default_filename}-{suffix}"


def _suffix_collection_name(default_name: str, scope_col: dict | None) -> str:
    """Append ' (<Collection Name>)' to a default audit collection name when scoped."""
    if not scope_col or not default_name:
        return default_name
    cname = (scope_col.get("name") or "").strip()
    return f"{default_name} ({cname})" if cname else default_name


def _format_audit_rom_line(rom: dict, detail_cache: dict[int, dict], suffix: str = "") -> str:
    """Format a RomM ROM entry as a clean '[loc] rom | game' line with optional trailing note."""
    plat, sub, fn, game = catalog.extract_rom_row(rom, western_only=True, detail_cache=detail_cache)
    loc = f"{plat}/{sub}" if sub else plat
    safe_game = game.replace("|", "-")
    base = f"[{loc}] {fn} | {safe_game}" if safe_game else f"[{loc}] {fn}"
    return f"{base}  ({suffix})" if suffix else base


def _build_txt_from_roms(rom_list: list[dict], detail_cache: dict[int, dict]) -> str:
    """Build a clean, Tool-3-importable .txt file ('[loc] rom | game') from a list of RomM ROMs."""
    rows = [catalog.extract_rom_row(r, western_only=True, detail_cache=detail_cache) for r in rom_list]
    return catalog.format_rom_rows_txt(rows)


def _make_category(
    key: str,
    rom_list: list[dict],
    detail_cache: dict[int, dict],
    default_collection_name: str,
    default_filename: str,
    scope_col: dict | None = None,
    file_suffix: str = "",
    display_lines: list[str] | None = None,
    txt_override: str | None = None,
    can_create_collection: bool = True,
    extra: dict | None = None,
) -> dict:
    """Build a uniform serializable audit category dict shared across all 4 curation tools."""
    ordered_roms = sorted(
        rom_list,
        key=lambda r: (
            (r.get("platform_slug") or "").lower(),
            catalog.extract_subfolder(r).lower(),
            (r.get("fs_name") or "").lower(),
            int(r.get("id") or 0),
        ),
    )
    rom_ids = sorted({int(r["id"]) for r in ordered_roms if r.get("id") is not None})
    total_bytes = sum(int(r.get("fs_size_bytes") or 0) for r in ordered_roms)
    lines = (
        display_lines
        if display_lines is not None
        else [_format_audit_rom_line(r, detail_cache) for r in ordered_roms]
    )
    txt_content = (
        txt_override
        if txt_override is not None
        else _build_txt_from_roms(ordered_roms, detail_cache)
    )
    count = len(rom_ids) if can_create_collection else len(lines)
    out = {
        "key": key,
        "count": count,
        "rom_ids": rom_ids if can_create_collection else [],
        "total_size": _fmt_size_mb(total_bytes) if total_bytes else "",
        "can_create_collection": bool(can_create_collection and rom_ids),
        "default_collection_name": _suffix_collection_name(default_collection_name, scope_col),
        "default_filename": _suffix_filename(default_filename, scope_col, extra_suffix=file_suffix),
        "lines": lines[:400],
        "truncated": len(lines) > 400,
        "total_lines": len(lines),
        "txt_content": txt_content,
    }
    if extra:
        out.update(extra)
    return out


def _collect_projected_inodes_and_arcade_fnames() -> tuple[set[tuple[int, int]], set[str], list[str]]:
    """Scan all saved ROM projection directories on disk to collect projected (st_dev, st_ino) pairs."""
    inodes: set[tuple[int, int]] = set()
    projected_arcade_fnames: set[str] = set()
    preset_names: list[str] = []

    for p in presets.list_presets(kind="rom"):
        if p.get("error"):
            continue
        sub = (p.get("target_subdir") or "").strip()
        if not sub:
            continue
        try:
            tdir = config.resolve_rom_target_dir(sub)
        except ValueError:
            continue
        if not tdir.is_dir():
            continue
        preset_names.append(p.get("name") or p["id"])
        for root, dirs, files in os.walk(tdir):
            dirs[:] = [d for d in dirs if d not in config.PROTECTED_DIRS]
            for fn in files:
                fp = Path(root) / fn
                if fs.is_junk_file(fp) or fn in config.PROTECTED_NAMES:
                    continue
                try:
                    st = fp.stat()
                    inodes.add((st.st_dev, st.st_ino))
                except OSError:
                    continue
                if fp.suffix.lower() == ".zip":
                    projected_arcade_fnames.add(fn.lower())
    return inodes, projected_arcade_fnames, preset_names


def _rom_is_projected(
    rom: dict,
    projected_inodes: set[tuple[int, int]],
    projected_arcade_fnames: set[str],
    editorial_arcade: bool,
) -> bool:
    """Return True if a RomM ROM (file or multi-disc directory) is present in any ROM projection."""
    pslug = (rom.get("platform_slug") or "").strip().lower()
    fn = (rom.get("fs_name") or "").strip().lower()
    if editorial_arcade and pslug in config.ARCADE_PLATFORMS_SET and fn in projected_arcade_fnames:
        return True

    disk_path = catalog.rom_disk_path(rom)
    if disk_path.is_file():
        try:
            st = disk_path.stat()
            return (st.st_dev, st.st_ino) in projected_inodes
        except OSError:
            return False
    if disk_path.is_dir():
        try:
            for root, dirs, files in os.walk(disk_path):
                dirs[:] = [d for d in dirs if d not in config.PROTECTED_DIRS]
                for f in files:
                    fp = Path(root) / f
                    if fs.is_junk_file(fp):
                        continue
                    try:
                        st = fp.stat()
                        if (st.st_dev, st.st_ino) in projected_inodes:
                            return True
                    except OSError:
                        continue
        except OSError:
            return False
    return False


# ---------- Audit 1: Coverage & Orphans (Platform-Scoped) ----------

def run_audit_coverage(payload: dict | None = None) -> dict:
    """Audit ROM coverage across RomM collections, projections, and Master/ for selected platforms."""
    opts = payload if isinstance(payload, dict) else {}
    editorial_arcade = bool(opts.get("editorial_arcade", True))
    plat_cfg = _normalize_platform_filter(opts.get("platforms"))
    plat_suffix = _platform_scope_suffix(plat_cfg)

    all_roms = romm_client.fetch_all_roms()
    col_list, warnings = romm_client.fetch_collections(with_rom_ids=True)
    scoped_roms = (
        [r for r in all_roms if catalog.platform_in_step_a((r.get("platform_slug") or "").strip(), plat_cfg)]
        if plat_cfg
        else list(all_roms)
    )
    detail_cache: dict[int, dict] = {}

    # 1. ROMs outside all RomM collections (compute arcade homonym coverage across full catalog)
    collected_ids: set[int] = set()
    for c in col_list:
        collected_ids.update(int(x) for x in (c.get("rom_ids") or set()))

    collected_arcade_fnames: set[str] = set()
    if editorial_arcade:
        for r in all_roms:
            if int(r["id"]) in collected_ids:
                pslug = (r.get("platform_slug") or "").strip().lower()
                fn = (r.get("fs_name") or "").strip().lower()
                if pslug in config.ARCADE_PLATFORMS_SET and fn:
                    collected_arcade_fnames.add(fn)

    no_collection: list[dict] = []
    for r in scoped_roms:
        rid = int(r["id"])
        if rid in collected_ids:
            continue
        pslug = (r.get("platform_slug") or "").strip().lower()
        fn = (r.get("fs_name") or "").strip().lower()
        if editorial_arcade and pslug in config.ARCADE_PLATFORMS_SET and fn in collected_arcade_fnames:
            continue
        no_collection.append(r)

    # 2. ROMs absent from all on-disk ROM projections
    proj_inodes, proj_arc_fnames, proj_names = _collect_projected_inodes_and_arcade_fnames()
    no_projection: list[dict] = []
    if proj_names:
        for r in scoped_roms:
            if not _rom_is_projected(r, proj_inodes, proj_arc_fnames, editorial_arcade):
                no_projection.append(r)

    # 3. RomM ghost entries (flagged missing_from_fs or physically absent in ROMs/Master)
    ghost_romm: list[dict] = []
    for r in scoped_roms:
        dp = catalog.rom_disk_path(r)
        if bool(r.get("missing_from_fs")) or (r.get("has_file_on_disk") is False) or (not dp.exists()):
            ghost_romm.append(r)

    # 4. Files on disk under ROMs/Master not indexed in RomM (also respects platform filter)
    indexed_paths: set[Path] = set()
    indexed_dirs: set[Path] = set()
    for r in all_roms:
        dp = catalog.rom_disk_path(r)
        if dp.exists():
            try:
                res = dp.resolve()
                if res.is_dir():
                    indexed_dirs.add(res)
                else:
                    indexed_paths.add(res)
            except OSError:
                pass

    unindexed_lines: list[str] = []
    if config.MASTER_DIR.is_dir():
        master_resolved = config.MASTER_DIR.resolve()
        for root, dirs, files in os.walk(master_resolved):
            root_p = Path(root)
            if root_p in indexed_dirs:
                dirs[:] = []
                continue
            dirs[:] = sorted(
                d for d in dirs
                if not d.startswith(".") and d not in config.PROTECTED_DIRS
            )
            for fn in sorted(files):
                fp = root_p / fn
                if fs.is_junk_file(fp) or fn in config.PROTECTED_NAMES:
                    continue
                if fp.suffix.lower() in config.INVENTORY_IGNORE_EXTS:
                    continue
                try:
                    fp_res = fp.resolve()
                except OSError:
                    continue
                if fp_res in indexed_paths:
                    continue
                rel = fp_res.relative_to(master_resolved).as_posix()
                parts = rel.split("/")
                top_plat = parts[0] if len(parts) > 1 else ""
                if plat_cfg and top_plat and not catalog.platform_in_step_a(top_plat, plat_cfg):
                    continue
                loc = "/".join(parts[:-1]) if len(parts) > 1 else "."
                unindexed_lines.append(f"[{loc}] {parts[-1]}")

    categories = [
        _make_category(
            key="no_collection",
            rom_list=no_collection,
            detail_cache=detail_cache,
            default_collection_name="Audit - Uncollected ROMs",
            default_filename="audit-coverage-no-collection.txt",
            file_suffix=plat_suffix,
        ),
        _make_category(
            key="no_projection",
            rom_list=no_projection,
            detail_cache=detail_cache,
            default_collection_name="Audit - Unprojected ROMs",
            default_filename="audit-coverage-no-projection.txt",
            file_suffix=plat_suffix,
        ),
        _make_category(
            key="ghost_romm",
            rom_list=ghost_romm,
            detail_cache=detail_cache,
            default_collection_name="Audit - RomM Ghosts",
            default_filename="audit-coverage-ghosts.txt",
            file_suffix=plat_suffix,
        ),
        _make_category(
            key="unindexed_disk",
            rom_list=[],
            detail_cache=detail_cache,
            default_collection_name="",
            default_filename="audit-coverage-unindexed-disk.txt",
            file_suffix=plat_suffix,
            display_lines=unindexed_lines,
            txt_override=("\n".join(unindexed_lines) + "\n") if unindexed_lines else "",
            can_create_collection=False,
        ),
    ]

    logging_store.append_log(
        "curation",
        "INFO",
        f"Audit Coverage (plats={plat_suffix or 'all'}, editorial={editorial_arcade}): "
        f"no_coll={len(no_collection)}, no_proj={len(no_projection)}, ghosts={len(ghost_romm)}, unindexed={len(unindexed_lines)}",
    )
    return {
        "ok": True,
        "tool": "coverage",
        "total_roms": len(scoped_roms),
        "projected_presets": proj_names,
        "editorial_arcade": editorial_arcade,
        "categories": categories,
        "warnings": warnings,
    }


# ---------- Audit 2: Modular Arcade Parity & Archive Health (Set A vs Set B) ----------

def _default_arcade_groups(discovered_sources: list[dict]) -> tuple[list[str], list[str]]:
    """Return default (group_a, group_b) source IDs: FBA vs FBNeo + NeoGeoMVS."""
    group_a = [s["id"] for s in discovered_sources if s["platform_slug"] == "fba"]
    group_b = [s["id"] for s in discovered_sources if s["platform_slug"] in ("fbneo", "neogeomvs", "neogeoaes")]
    return group_a, group_b


def run_audit_arcade(payload: dict | None = None) -> dict:
    """Compare two user-selected sets of real arcade subfolders (Set A vs Set B) plus ZIP/BIOS health."""
    opts = payload if isinstance(payload, dict) else {}

    all_roms = romm_client.fetch_all_roms()
    detail_cache: dict[int, dict] = {}

    discovered = catalog.discover_arcade_sources()
    def_a, def_b = _default_arcade_groups(discovered)

    raw_a = opts.get("sources_a")
    raw_b = opts.get("sources_b")
    sources_a = sorted({str(x).strip() for x in raw_a if str(x).strip()}) if isinstance(raw_a, list) else def_a
    sources_b = sorted({str(x).strip() for x in raw_b if str(x).strip()}) if isinstance(raw_b, list) else def_b
    set_a = set(sources_a)
    set_b = set(sources_b)

    arcade_roms = [
        r for r in all_roms
        if (r.get("platform_slug") or "").strip().lower() in config.ARCADE_PLATFORMS_SET
    ]

    roms_a = [r for r in arcade_roms if _rom_source_id(r) in set_a]
    roms_b = [r for r in arcade_roms if _rom_source_id(r) in set_b]

    fnames_a = {(r.get("fs_name") or "").strip().lower() for r in roms_a if r.get("fs_name")}
    fnames_b = {(r.get("fs_name") or "").strip().lower() for r in roms_b if r.get("fs_name")}

    titles_a: dict[str, list[dict]] = {}
    titles_b: dict[str, list[dict]] = {}
    for r in roms_a:
        nt = _normalize_editorial_title(catalog.resolve_game_title(r, western_only=True, detail_cache=detail_cache), strip_editions=False)
        if nt and len(nt) >= 3:
            titles_a.setdefault(nt, []).append(r)
    for r in roms_b:
        nt = _normalize_editorial_title(catalog.resolve_game_title(r, western_only=True, detail_cache=detail_cache), strip_editions=False)
        if nt and len(nt) >= 3:
            titles_b.setdefault(nt, []).append(r)

    # 1. Present in A, missing in B
    a_minus_b: list[dict] = []
    a_minus_b_lines: list[str] = []
    for r in sorted(roms_a, key=lambda x: (_rom_loc(x), (x.get("fs_name") or "").lower())):
        fn = (r.get("fs_name") or "").strip().lower()
        if fn in fnames_b:
            continue
        a_minus_b.append(r)
        nt = _normalize_editorial_title(catalog.resolve_game_title(r, western_only=True, detail_cache=detail_cache), strip_editions=False)
        alt_hits = titles_b.get(nt, []) if nt else []
        note = ""
        if alt_hits:
            note = "probable rename in B: " + ", ".join(f"[{_rom_loc(h)}] {h.get('fs_name')}" for h in alt_hits[:2])
        a_minus_b_lines.append(_format_audit_rom_line(r, detail_cache, suffix=note))

    # 2. Present in B, missing in A
    b_minus_a: list[dict] = []
    b_minus_a_lines: list[str] = []
    for r in sorted(roms_b, key=lambda x: (_rom_loc(x), (x.get("fs_name") or "").lower())):
        fn = (r.get("fs_name") or "").strip().lower()
        if fn in fnames_a:
            continue
        b_minus_a.append(r)
        nt = _normalize_editorial_title(catalog.resolve_game_title(r, western_only=True, detail_cache=detail_cache), strip_editions=False)
        alt_hits = titles_a.get(nt, []) if nt else []
        note = ""
        if alt_hits:
            note = "probable rename in A: " + ", ".join(f"[{_rom_loc(h)}] {h.get('fs_name')}" for h in alt_hits[:2])
        b_minus_a_lines.append(_format_audit_rom_line(r, detail_cache, suffix=note))

    # 3. Common to both Set A and Set B by .zip filename
    b_by_fn: dict[str, list[dict]] = {}
    for r in roms_b:
        fn = (r.get("fs_name") or "").strip().lower()
        if fn:
            b_by_fn.setdefault(fn, []).append(r)

    a_and_b: list[dict] = []
    a_and_b_lines: list[str] = []
    for r in sorted(roms_a, key=lambda x: (_rom_loc(x), (x.get("fs_name") or "").lower())):
        fn = (r.get("fs_name") or "").strip().lower()
        if fn not in fnames_b:
            continue
        a_and_b.append(r)
        b_locs = sorted({_rom_loc(x) for x in b_by_fn.get(fn, [])})
        a_and_b_lines.append(_format_audit_rom_line(r, detail_cache, suffix=f"also in B: {', '.join(b_locs)}"))

    # 4. Probable renames between Set A and Set B (same normalized Western title, different .zip)
    rename_roms: list[dict] = []
    rename_lines: list[str] = []
    rename_seen: set[int] = set()
    for nt in sorted(set(titles_a.keys()) & set(titles_b.keys())):
        grp_a = titles_a[nt]
        grp_b = titles_b[nt]
        fn_a = {(r.get("fs_name") or "").strip().lower() for r in grp_a}
        fn_b = {(r.get("fs_name") or "").strip().lower() for r in grp_b}
        if fn_a == fn_b:
            continue
        rename_lines.append(f"# === {nt} ===")
        for tag, grp in (("A", grp_a), ("B", grp_b)):
            for r in sorted(grp, key=lambda x: (_rom_loc(x), (x.get("fs_name") or "").lower())):
                rename_lines.append(_format_audit_rom_line(r, detail_cache, suffix=f"set {tag}"))
                rid = int(r["id"])
                if rid not in rename_seen:
                    rename_seen.add(rid)
                    rename_roms.append(r)

    # 5. Subfolder category mismatches between Set A and Set B (e.g. arcade vs cps1)
    def _norm_arcade_cat(r: dict) -> str:
        pslug = (r.get("platform_slug") or "").strip().lower()
        sub = catalog.extract_subfolder(r).lower()
        if pslug in ("neogeomvs", "neogeoaes"):
            return "neogeo"
        if pslug in ("mame", "mame-advmame"):
            return "mame"
        return sub or "arcade"

    a_by_fn: dict[str, list[dict]] = {}
    for r in roms_a:
        fn = (r.get("fs_name") or "").strip().lower()
        if fn:
            a_by_fn.setdefault(fn, []).append(r)

    misaligned_roms: list[dict] = []
    misaligned_lines: list[str] = []
    misaligned_seen: set[int] = set()
    for fn in sorted(fnames_a & fnames_b):
        comb = a_by_fn.get(fn, []) + b_by_fn.get(fn, [])
        non_mame = [r for r in comb if (r.get("platform_slug") or "").strip().lower() not in ("mame", "mame-advmame")]
        cats = {_norm_arcade_cat(r) for r in non_mame}
        if len(cats) >= 2:
            misaligned_lines.append(f"# === {fn} ({', '.join(sorted(cats))}) ===")
            for r in sorted(non_mame, key=lambda x: _rom_loc(x)):
                rid = int(r["id"])
                if rid in misaligned_seen:
                    continue
                misaligned_seen.add(rid)
                misaligned_roms.append(r)
                misaligned_lines.append(_format_audit_rom_line(r, detail_cache))

    # 6. Stray arcade BIOS & ZIP central-directory health across (Set A U Set B)
    union_map: dict[int, dict] = {}
    for r in roms_a + roms_b:
        if r.get("id") is not None:
            union_map[int(r["id"])] = r
    union_roms = sorted(union_map.values(), key=lambda x: (_rom_loc(x), (x.get("fs_name") or "").lower()))

    health_lines: list[str] = []
    health_roms: list[dict] = []
    for r in union_roms:
        fn = (r.get("fs_name") or "").strip().lower()
        dp = catalog.rom_disk_path(r)
        issue = ""
        if fn in KNOWN_ARCADE_BIOS_ZIPS:
            issue = "known arcade BIOS archive indexed as ROM"
        elif dp.is_file():
            ext = dp.suffix.lower()
            if ext != ".zip":
                issue = f"unexpected non-.zip arcade file ({ext or 'no ext'})"
            else:
                try:
                    sz = dp.stat().st_size
                    if sz == 0:
                        issue = "empty 0-byte .zip"
                    else:
                        with zipfile.ZipFile(dp, "r") as zf:
                            names = zf.namelist()
                            if not names:
                                issue = "empty .zip archive (0 entries)"
                            elif sz < _TINY_ARCADE_ZIP_BYTES:
                                issue = f"tiny .zip ({_fmt_size_mb(sz)}, {len(names)} files — verify not an orphaned Split clone)"
                except zipfile.BadZipFile:
                    issue = "corrupted / invalid ZIP central directory"
                except OSError as exc:
                    issue = f"unreadable file ({exc})"
        if issue:
            health_lines.append(_format_audit_rom_line(r, detail_cache, suffix=issue))
            health_roms.append(r)

    categories = [
        _make_category(
            key="a_minus_b",
            rom_list=a_minus_b,
            detail_cache=detail_cache,
            default_collection_name="Audit - Arcade A missing in B",
            default_filename="audit-arcade-a-minus-b.txt",
            display_lines=a_minus_b_lines,
        ),
        _make_category(
            key="b_minus_a",
            rom_list=b_minus_a,
            detail_cache=detail_cache,
            default_collection_name="Audit - Arcade B missing in A",
            default_filename="audit-arcade-b-minus-a.txt",
            display_lines=b_minus_a_lines,
        ),
        _make_category(
            key="a_and_b",
            rom_list=a_and_b,
            detail_cache=detail_cache,
            default_collection_name="Audit - Arcade Common A and B",
            default_filename="audit-arcade-common-a-b.txt",
            display_lines=a_and_b_lines,
        ),
        _make_category(
            key="probable_renames",
            rom_list=rename_roms,
            detail_cache=detail_cache,
            default_collection_name="Audit - Arcade Probable Renames",
            default_filename="audit-arcade-probable-renames.txt",
            display_lines=rename_lines,
            txt_override=("\n".join(rename_lines) + "\n") if rename_lines else "",
        ),
        _make_category(
            key="subfolder_mismatch",
            rom_list=misaligned_roms,
            detail_cache=detail_cache,
            default_collection_name="Audit - Arcade Folder Mismatches",
            default_filename="audit-arcade-subfolder-mismatch.txt",
            display_lines=misaligned_lines,
            txt_override=("\n".join(misaligned_lines) + "\n") if misaligned_lines else "",
        ),
        _make_category(
            key="bios_and_zip_health",
            rom_list=health_roms,
            detail_cache=detail_cache,
            default_collection_name="Audit - Arcade ZIP Health",
            default_filename="audit-arcade-zip-health.txt",
            display_lines=health_lines,
        ),
    ]

    logging_store.append_log(
        "curation",
        "INFO",
        f"Audit Arcade (A={len(roms_a)}, B={len(roms_b)}): "
        f"A\\B={len(a_minus_b)}, B\\A={len(b_minus_a)}, A&B={len(a_and_b)}, renames={len(rename_roms)}, health={len(health_roms)}",
    )
    return {
        "ok": True,
        "tool": "arcade",
        "sources_a": sources_a,
        "sources_b": sources_b,
        "labels_a": [_short_source_label(s) for s in sources_a],
        "labels_b": [_short_source_label(s) for s in sources_b],
        "counts": {"group_a": len(roms_a), "group_b": len(roms_b)},
        "categories": categories,
        "warnings": [],
    }


# ---------- Audit 3: Unified Duplicates (Intra-Platform, Patch/Hack, Arcade Internal, Cross-Platform) ----------

def run_audit_duplicates(payload: dict | None = None) -> dict:
    """Unified duplicates audit covering languages/regions/revisions, No-Intro patch/hack pairs,
    same-platform arcade subfolder duplicates, and cross-platform ports (never opposing arcade emulators)."""
    opts = payload if isinstance(payload, dict) else {}
    collection_ref = str(opts.get("collection_ref") or "").strip()
    strip_editions = bool(opts.get("strip_editions", True))
    detect_patch_pairs = bool(opts.get("detect_patch_pairs", True))
    compare_arcade_vs_console = bool(opts.get("compare_arcade_vs_console", False))
    plat_cfg = _normalize_platform_filter(opts.get("platforms"))

    all_roms = romm_client.fetch_all_roms()
    col_list, warnings = romm_client.fetch_collections(with_rom_ids=True)
    scoped_roms, scope_col = _resolve_collection_scope(collection_ref, all_roms, col_list)
    if plat_cfg is not None:
        scoped_roms = [
            r for r in scoped_roms
            if catalog.platform_in_step_a((r.get("platform_slug") or "").strip(), plat_cfg)
        ]

    detail_cache: dict[int, dict] = {}
    rom_colls: dict[int, list[str]] = {}
    for c in col_list:
        cname = c.get("name") or c["ref"]
        for rid in (c.get("rom_ids") or set()):
            rom_colls.setdefault(int(rid), []).append(cname)

    # 1 & 2. Intra-platform non-arcade duplicates:
    #        split cleanly into (a) languages/regions/revisions vs (b) original + [T-En]/[Hack] pairs
    by_plat_base: dict[tuple[str, str], list[dict]] = {}
    for r in scoped_roms:
        pslug = (r.get("platform_slug") or "").strip().lower()
        if not pslug or pslug in config.ARCADE_PLATFORMS_SET:
            continue
        raw_base = (r.get("fs_name_no_tags") or "").strip() or catalog.resolve_game_title(
            r, western_only=True, detail_cache=detail_cache
        )
        key = _normalize_editorial_title(
            raw_base,
            strip_editions=False,
            strip_patches=detect_patch_pairs,
        )
        if key and len(key) >= 3:
            by_plat_base.setdefault((pslug, key), []).append(r)

    lang_reg_roms: list[dict] = []
    lang_reg_lines: list[str] = []
    lang_reg_txt: list[str] = []
    lang_reg_clusters = 0

    patch_roms: list[dict] = []
    patch_lines: list[str] = []
    patch_txt: list[str] = []
    patch_clusters = 0

    for (pslug, key), grp in sorted(by_plat_base.items()):
        if len(grp) < 2:
            continue
        disc_tagged = [r for r in grp if _DISC_TAG_RE.search(r.get("fs_name") or "")]
        if len(disc_tagged) == len(grp):
            continue

        has_patch = any(_has_patch_or_hack_marker(r) for r in grp)
        ordered_grp = sorted(grp, key=lambda x: (x.get("fs_name") or "").lower())
        hdr = f"# === [{pslug}] {key} ({len(ordered_grp)} files) ==="

        if has_patch and detect_patch_pairs:
            patch_clusters += 1
            patch_lines.append(hdr)
            patch_txt.append(hdr)
            for r in ordered_grp:
                tag_note = _describe_variant_tags(r)
                kind_lbl = "patch/hack" if _has_patch_or_hack_marker(r) else "base"
                note = f"{kind_lbl} · {tag_note}" if tag_note else kind_lbl
                patch_lines.append(_format_audit_rom_line(r, detail_cache, suffix=note))
                patch_txt.append(_format_audit_rom_line(r, detail_cache))
                patch_roms.append(r)
        else:
            lang_reg_clusters += 1
            lang_reg_lines.append(hdr)
            lang_reg_txt.append(hdr)
            for r in ordered_grp:
                tag_note = _describe_variant_tags(r)
                lang_reg_lines.append(_format_audit_rom_line(r, detail_cache, suffix=tag_note))
                lang_reg_txt.append(_format_audit_rom_line(r, detail_cache))
                lang_reg_roms.append(r)

    # 3. Same-platform arcade duplicates ONLY:
    #    a .zip duplicated across 2+ subfolders inside the SAME arcade platform
    #    (e.g. forgotten copy in fbneo/arcade AND fbneo/cps1). Never compares FBA vs FBNeo.
    arcade_scoped = [
        r for r in scoped_roms
        if (r.get("platform_slug") or "").strip().lower() in config.ARCADE_PLATFORMS_SET
    ]
    arc_by_plat_fn: dict[tuple[str, str], list[dict]] = {}
    for r in arcade_scoped:
        pslug = (r.get("platform_slug") or "").strip().lower()
        fn = (r.get("fs_name") or "").strip().lower()
        if pslug and fn:
            arc_by_plat_fn.setdefault((pslug, fn), []).append(r)

    arc_int_roms: list[dict] = []
    arc_int_lines: list[str] = []
    arc_int_txt: list[str] = []
    arc_int_clusters = 0

    for (pslug, fn), grp in sorted(arc_by_plat_fn.items()):
        if len(grp) < 2:
            continue
        arc_int_clusters += 1
        hdr = f"# === [{pslug}] {fn} ({len(grp)} copies in same platform) ==="
        arc_int_lines.append(hdr)
        arc_int_txt.append(hdr)
        for r in sorted(grp, key=lambda x: _rom_loc(x)):
            arc_int_lines.append(_format_audit_rom_line(r, detail_cache))
            arc_int_txt.append(_format_audit_rom_line(r, detail_cache))
            arc_int_roms.append(r)

    # 4. Cross-platform editorial duplicates (ports & remakes):
    #    Arcade platforms are NEVER compared against each other (all arcade maps to one bucket 'arcade').
    cross_groups: dict[str, list[dict]] = {}
    for r in scoped_roms:
        pslug = (r.get("platform_slug") or "").strip().lower()
        is_arc = pslug in config.ARCADE_PLATFORMS_SET
        if is_arc and not compare_arcade_vs_console:
            continue
        title = catalog.resolve_game_title(r, western_only=True, detail_cache=detail_cache)
        key = _normalize_editorial_title(title, strip_editions=strip_editions, strip_patches=detect_patch_pairs)
        if key and len(key) >= 3:
            cross_groups.setdefault(key, []).append(r)

    cross_roms: list[dict] = []
    cross_lines: list[str] = []
    cross_txt: list[str] = []
    cross_clusters = 0

    for key, grp in sorted(cross_groups.items()):
        buckets = sorted({
            "arcade" if (r.get("platform_slug") or "").strip().lower() in config.ARCADE_PLATFORMS_SET
            else (r.get("platform_slug") or "").strip().lower()
            for r in grp
        })
        if len(buckets) < 2:
            continue
        deduped_grp = catalog.dedupe_arcade_editorial(grp) if compare_arcade_vs_console else grp
        cross_clusters += 1
        sample_title = catalog.resolve_game_title(deduped_grp[0], western_only=True, detail_cache=detail_cache)
        plats_disp = sorted({(r.get("platform_slug") or "").strip().lower() for r in deduped_grp})
        hdr = f"# === {sample_title} ({len(plats_disp)} platforms: {', '.join(plats_disp)}) ==="
        cross_lines.append(hdr)
        cross_txt.append(hdr)
        for r in sorted(deduped_grp, key=lambda x: ((x.get("platform_slug") or "").lower(), (x.get("fs_name") or "").lower())):
            rid = int(r["id"])
            col_names = sorted(rom_colls.get(rid, []))
            col_note = f"collections: {', '.join(col_names)}" if col_names else "no collection"
            sz_note = _fmt_size_mb(int(r.get("fs_size_bytes") or 0))
            cross_lines.append(_format_audit_rom_line(r, detail_cache, suffix=f"{sz_note} · {col_note}"))
            cross_txt.append(_format_audit_rom_line(r, detail_cache))
            cross_roms.append(r)

    categories = [
        _make_category(
            key="intra_lang_region",
            rom_list=lang_reg_roms,
            detail_cache=detail_cache,
            default_collection_name="Audit - Language and Region Duplicates",
            default_filename="audit-duplicates-languages-regions.txt",
            scope_col=scope_col,
            display_lines=lang_reg_lines,
            txt_override=("\n".join(lang_reg_txt) + "\n") if lang_reg_txt else "",
            extra={"cluster_count": lang_reg_clusters},
        ),
        _make_category(
            key="intra_patch_hack",
            rom_list=patch_roms,
            detail_cache=detail_cache,
            default_collection_name="Audit - Original and Patch-Hack Pairs",
            default_filename="audit-duplicates-patches-hacks.txt",
            scope_col=scope_col,
            display_lines=patch_lines,
            txt_override=("\n".join(patch_txt) + "\n") if patch_txt else "",
            extra={"cluster_count": patch_clusters},
        ),
        _make_category(
            key="arcade_internal",
            rom_list=arc_int_roms,
            detail_cache=detail_cache,
            default_collection_name="Audit - Arcade Internal Duplicates",
            default_filename="audit-duplicates-arcade-internal.txt",
            scope_col=scope_col,
            display_lines=arc_int_lines,
            txt_override=("\n".join(arc_int_txt) + "\n") if arc_int_txt else "",
            extra={"cluster_count": arc_int_clusters},
        ),
        _make_category(
            key="cross_platform",
            rom_list=cross_roms,
            detail_cache=detail_cache,
            default_collection_name="Audit - Cross-Platform Ports",
            default_filename="audit-duplicates-cross-platform.txt",
            scope_col=scope_col,
            display_lines=cross_lines,
            txt_override=("\n".join(cross_txt) + "\n") if cross_txt else "",
            extra={"cluster_count": cross_clusters},
        ),
    ]

    logging_store.append_log(
        "curation",
        "INFO",
        f"Audit Duplicates (col={scope_col['name'] if scope_col else 'all'}): "
        f"lang_reg={lang_reg_clusters}g/{len(lang_reg_roms)}r, patches={patch_clusters}g/{len(patch_roms)}r, "
        f"arc_int={arc_int_clusters}g/{len(arc_int_roms)}r, cross={cross_clusters}g/{len(cross_roms)}r",
    )
    return {
        "ok": True,
        "tool": "duplicates",
        "scope_collection": scope_col["name"] if scope_col else "",
        "total_roms": len(scoped_roms),
        "categories": categories,
        "warnings": warnings,
    }


# ---------- Audit 4: Catalog Hygiene (PAL 50/60 Hz, Multi-Disc, Unidentified) ----------

def _is_pal_only_rom(rom: dict) -> bool:
    """Return True if a ROM appears to be PAL/Europe-only based on RomM regions and filename tags."""
    fn = (rom.get("fs_name") or "").strip()
    raw_regions = rom.get("regions") or []
    reg_low = {str(x).strip().lower() for x in raw_regions if str(x).strip()}

    ntsc_markers = {"usa", "us", "japan", "jp", "jpn", "world", "ntsc", "ntsc-u", "ntsc-j"}
    pal_markers = {"europe", "eur", "eu", "pal", "france", "fr", "germany", "de", "spain", "es", "italy", "it", "uk", "australia", "au"}

    if reg_low & ntsc_markers or _NTSC_TAG_RE.search(fn):
        return False
    if reg_low & pal_markers or _PAL_TAG_RE.search(fn):
        return True
    return False


def _check_multidisc_health_for_rom(rom: dict) -> str:
    """Check a single ROM's on-disk multi-disc integrity (.m3u targets, .cue targets, flat Disc tags)."""
    dp = catalog.rom_disk_path(rom)
    fn = (rom.get("fs_name") or "").strip()
    if not dp.exists():
        return ""

    if dp.is_file() and _DISC_TAG_RE.search(fn) and not rom.get("has_multiple_files"):
        return "flat multi-disc file outside a game folder"

    check_files: list[Path] = []
    if dp.is_dir():
        try:
            for item in sorted(dp.iterdir()):
                if item.is_file() and item.suffix.lower() in (".m3u", ".cue"):
                    check_files.append(item)
        except OSError:
            return ""
    elif dp.is_file() and dp.suffix.lower() in (".m3u", ".cue"):
        check_files.append(dp)

    issues: list[str] = []
    for fp in check_files:
        ext = fp.suffix.lower()
        try:
            text = fp.read_text(encoding="utf-8", errors="replace")
        except OSError:
            issues.append(f"unreadable {fp.name}")
            continue

        if ext == ".m3u":
            missing_entries = []
            for raw in text.splitlines():
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                if not (fp.parent / line).is_file():
                    missing_entries.append(line)
            if missing_entries:
                issues.append(f"{fp.name}: missing target(s) {', '.join(missing_entries[:2])}")
        elif ext == ".cue":
            missing_tracks = []
            for raw in text.splitlines():
                m = _CUE_FILE_RE.match(raw) or _CUE_FILE_UNQUOTED_RE.match(raw)
                if m:
                    track = m.group(1).strip()
                    if track and not (fp.parent / track).is_file():
                        missing_tracks.append(track)
            if missing_tracks:
                issues.append(f"{fp.name}: missing track(s) {', '.join(missing_tracks[:2])}")

    return "; ".join(issues)


def _is_unidentified_rom(rom: dict) -> bool:
    """Return True if RomM 5.5.2 reports the ROM as unidentified / lacking any provider metadata ID."""
    if rom.get("is_unidentified") is True:
        return True
    if rom.get("is_identified") is False:
        return True
    provider_keys = [k for k in rom.keys() if k.endswith("_id") and k not in _NON_PROVIDER_ID_KEYS]
    if provider_keys and not any(rom.get(k) for k in provider_keys):
        return True
    return False


def run_audit_hygiene(payload: dict | None = None) -> dict:
    """Audit catalog hygiene: 50/60 Hz PAL home consoles, multi-disc integrity, and unidentified ROMs."""
    opts = payload if isinstance(payload, dict) else {}
    collection_ref = str(opts.get("collection_ref") or "").strip()
    plat_cfg = _normalize_platform_filter(opts.get("platforms"))

    all_roms = romm_client.fetch_all_roms()
    col_list, warnings = romm_client.fetch_collections(with_rom_ids=bool(collection_ref))
    scoped_roms, scope_col = _resolve_collection_scope(collection_ref, all_roms, col_list)
    if plat_cfg is not None:
        scoped_roms = [
            r for r in scoped_roms
            if catalog.platform_in_step_a((r.get("platform_slug") or "").strip(), plat_cfg)
        ]
    detail_cache: dict[int, dict] = {}

    pal_roms: list[dict] = []
    pal_lines: list[str] = []
    multidisc_roms: list[dict] = []
    multidisc_lines: list[str] = []
    unidentified_roms: list[dict] = []

    for r in scoped_roms:
        pslug = (r.get("platform_slug") or "").strip().lower()

        if pslug in PAL_SENSITIVE_HOME_CONSOLES and _is_pal_only_rom(r):
            pal_roms.append(r)
            reg_str = ", ".join(r.get("regions") or []) or "filename tag"
            pal_lines.append(_format_audit_rom_line(r, detail_cache, suffix=f"region: {reg_str}"))

        md_issue = _check_multidisc_health_for_rom(r)
        if md_issue:
            multidisc_roms.append(r)
            multidisc_lines.append(_format_audit_rom_line(r, detail_cache, suffix=md_issue))

        if _is_unidentified_rom(r):
            unidentified_roms.append(r)

    categories = [
        _make_category(
            key="pal_home_consoles",
            rom_list=pal_roms,
            detail_cache=detail_cache,
            default_collection_name="Audit - PAL Home Consoles",
            default_filename="audit-hygiene-pal-home-consoles.txt",
            scope_col=scope_col,
            display_lines=pal_lines,
        ),
        _make_category(
            key="multidisc_health",
            rom_list=multidisc_roms,
            detail_cache=detail_cache,
            default_collection_name="Audit - Multi-Disc Issues",
            default_filename="audit-hygiene-multidisc.txt",
            scope_col=scope_col,
            display_lines=multidisc_lines,
        ),
        _make_category(
            key="unidentified_romm",
            rom_list=unidentified_roms,
            detail_cache=detail_cache,
            default_collection_name="Audit - Unidentified in RomM",
            default_filename="audit-hygiene-unidentified.txt",
            scope_col=scope_col,
        ),
    ]

    logging_store.append_log(
        "curation",
        "INFO",
        f"Audit Hygiene (col={scope_col['name'] if scope_col else 'all'}): "
        f"pal={len(pal_roms)}, multidisc={len(multidisc_roms)}, unidentified={len(unidentified_roms)}",
    )
    return {
        "ok": True,
        "tool": "hygiene",
        "scope_collection": scope_col["name"] if scope_col else "",
        "total_roms": len(scoped_roms),
        "categories": categories,
        "warnings": warnings,
    }


# ---------- Strictly Additive Audit Collection Creation ----------

def create_audit_collection(payload: dict) -> dict:
    """Create a brand-new RomM manual collection from verified audit ROM IDs (never modifies or deletes)."""
    target_name = str(payload.get("target_name") or "").strip()
    if not target_name:
        raise ValueError("Please enter a name for the new RomM audit collection.")

    raw_ids = payload.get("rom_ids")
    if not isinstance(raw_ids, list) or not raw_ids:
        raise ValueError("No ROM IDs provided for this audit category.")

    all_roms = romm_client.fetch_all_roms()
    valid_ids = {int(r["id"]) for r in all_roms if r.get("id") is not None}
    verified_ids = sorted({int(x) for x in raw_ids if int(x) in valid_ids})
    if not verified_ids:
        raise ValueError("None of the requested ROM IDs exist in RomM.")

    col_list, warnings = romm_client.fetch_collections(with_rom_ids=False)
    existing_manual_names = {
        (c.get("name") or "").strip().lower()
        for c in col_list
        if c.get("kind") == "manual" and (c.get("name") or "").strip()
    }
    if target_name.lower() in existing_manual_names:
        raise ValueError(
            f"A manual collection named '{target_name}' already exists in RomM. "
            "Choose a new unique name (RetroBridge never modifies or deletes existing collections)."
        )

    desc = str(payload.get("target_description") or "").strip() or (
        f"Created by RetroBridge v{config.APP_VERSION} Curation Audit ({len(verified_ids)} ROMs)"
    )
    is_public = bool(payload.get("is_public", False))

    created = romm_client.create_collection(name=target_name, description=desc, is_public=is_public)
    new_id = int(created["id"])
    added = romm_client.add_roms_to_collection(new_id, verified_ids)

    logging_store.append_log(
        "curation",
        "INFO",
        f"Created RomM audit collection #{new_id} '{target_name}' with {added} ROM(s)",
    )
    return {
        "ok": True,
        "collection_id": new_id,
        "name": created.get("name") or target_name,
        "added_count": added,
        "warnings": warnings,
    }
