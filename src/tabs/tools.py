# SPDX-License-Identifier: GPL-3.0-or-later
r"""
RetroBridge Tab — Standalone Utility Tools (ROM Lists Exporter, Collection Builder & Importer)

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
Description      : Provides three standalone utilities working directly against RomM:
                   1. ROM Lists Export ("rom_lists"): exports readable .txt files
                      ("[platform/subfolder] rom.ext | Game Title", default) or 4-column
                      .tsv files scoped to Step 1 selected platforms, with Western/Latin
                      title normalization, editorial arcade variant merging, and 4 set
                      operations (A\B, B\A, A&B, A|B).
                   2. RomM Collection Builder ("collection_builder"): builds a brand-new
                      RomM manual collection from hierarchical nested boolean set
                      operations (AND / OR / NOT groups) over existing collections,
                      using ROMM_API_TOKEN with strictly additive endpoints.
                   3. Collection Import ("collection_importer"): parses a local/pasted
                      .txt or .tsv list requiring an explicit [platform] (or TSV col 1)
                      on every line (3rd game-title column optional), verifies every
                      entry against existing RomM ROMs (zero ghost entries), and creates
                      a brand-new manual collection.
"""

import io
import json
import re
import unicodedata
import zipfile
from datetime import datetime
from pathlib import Path

from core import config, fs, logging_store, romm_client
from tabs import roms

# Regexes for safe filename sanitization, lowercase slugs, CJK/Hangul detection, and list parsing
_UNSAFE_FNAME_RE = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')
_SLUG_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_NON_WESTERN_RE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\uff00-\uffef]")
_SLUG_DEDUPE_RE = re.compile(r"--\d+$")
_BRACKET_PREFIX_RE = re.compile(r"^\[([^\]]+)\]\s+(.+)$")

# Uppercase tokens preserved when humanizing a RomM slug as a last-resort Western fallback
_SLUG_UPPER_TOKENS = {"ii", "iii", "iv", "vi", "vii", "viii", "ix", "xi", "xii", "gg", "dx", "ex", "hd", "3d", "2d", "vs", "rpg", "sd"}

# Cap lazy per-ROM detail lookups during a single export to avoid slow bursts
_MAX_DETAIL_LOOKUPS = 60

# Canonical export keys for Tool 1 (in deterministic UI/batch order)
SET_EXPORT_KEYS = (
    "collection_a_minus_b",
    "collection_b_minus_a",
    "collection_a_and_b",
    "collection_a_or_b",
)
ALL_EXPORT_KEYS = ("all_roms", "collection_roms", *SET_EXPORT_KEYS)

# Valid output formats for Tool 1
VALID_EXPORT_FORMATS = ("txt", "tsv")

# Valid arcade modes for Tool 2 (Collection Builder)
VALID_BUILDER_ARCADE_MODES = ("editorial_canonical", "editorial_all_variants", "strict")

# Valid matching modes for Tool 3 (Collection Importer; [platform] is always required)
VALID_IMPORTER_MODES = ("exact", "exact_plus_arcade_variants")

# Maximum nesting depth for hierarchical boolean expression groups
MAX_EXPR_DEPTH = 4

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


# ---------- Filename Normalization & Sanitization ----------

def slugify_filename_part(text: str) -> str:
    """Convert arbitrary text into a lowercase ASCII hyphen-separated filename token."""
    raw = unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode("ascii").lower()
    slug = _SLUG_NON_ALNUM_RE.sub("-", raw).strip("-")
    return slug or "unnamed"


def default_export_filename(
    kind: str,
    col_name: str = "",
    col_a_name: str = "",
    col_b_name: str = "",
    export_format: str = "txt",
) -> str:
    """Return the standardized lowercase hyphen-separated default filename for an export kind."""
    ext = "tsv" if export_format == "tsv" else "txt"
    if kind == "all_roms":
        return f"romm-selected-platforms.{ext}"
    if kind == "collection_roms":
        if col_name.strip():
            return f"romm-collection-{slugify_filename_part(col_name)}.{ext}"
        return f"romm-collection-roms.{ext}"

    has_ab = bool(col_a_name.strip() and col_b_name.strip())
    slug_a = slugify_filename_part(col_a_name) if has_ab else "a"
    slug_b = slugify_filename_part(col_b_name) if has_ab else "b"

    if kind == "collection_a_minus_b":
        return f"romm-diff-{slug_a}-not-in-{slug_b}.{ext}"
    if kind == "collection_b_minus_a":
        return f"romm-diff-{slug_b}-not-in-{slug_a}.{ext}"
    if kind == "collection_a_and_b":
        return f"romm-inter-{slug_a}-and-{slug_b}.{ext}"
    if kind == "collection_a_or_b":
        return f"romm-union-{slug_a}-or-{slug_b}.{ext}"
    return f"romm-{slugify_filename_part(kind)}.{ext}"


def sanitize_export_filename(raw: str | None, fallback: str, default_ext: str = "txt") -> str:
    """Sanitize a custom export filename safely (no path traversal) and ensure a text extension."""
    cleaned = str(raw or "").strip()
    if not cleaned:
        return fallback
    cleaned = cleaned.replace("\\", "/").split("/")[-1].strip()
    cleaned = _UNSAFE_FNAME_RE.sub("-", cleaned).strip(" .")
    if not cleaned or cleaned in (".", "..") or ".." in cleaned:
        return fallback
    if not cleaned.lower().endswith((".txt", ".tsv", ".csv")):
        ext = "tsv" if default_ext == "tsv" else "txt"
        cleaned = f"{cleaned}.{ext}"
    return cleaned


# ---------- Hierarchical Expression Tree Normalization & Evaluation ----------

def _default_builder_expr() -> dict:
    """Return a clean empty root OR group for the Collection Builder expression tree."""
    return {
        "type": "group",
        "op": "or",
        "not": False,
        "children": [
            {"type": "cond", "op": "in", "collection": ""},
        ],
    }


def normalize_expr_node(node: dict | None, depth: int = 0) -> dict:
    """Recursively validate and normalize a hierarchical set-operation AST node."""
    if not isinstance(node, dict):
        return _default_builder_expr() if depth == 0 else {"type": "cond", "op": "in", "collection": ""}

    ntype = node.get("type")
    if ntype == "cond" and depth > 0:
        op = "not_in" if node.get("op") == "not_in" else "in"
        col = str(node.get("collection") or "").strip()
        return {"type": "cond", "op": op, "collection": col}

    # Group node (root is always a group)
    op = "and" if node.get("op") == "and" else "or"
    neg = bool(node.get("not", False)) if depth > 0 else False
    raw_children = node.get("children") if isinstance(node.get("children"), list) else []
    children: list[dict] = []
    for ch in raw_children:
        if not isinstance(ch, dict):
            continue
        if ch.get("type") == "group":
            if depth >= MAX_EXPR_DEPTH:
                continue
            children.append(normalize_expr_node(ch, depth + 1))
        else:
            children.append(normalize_expr_node({**ch, "type": "cond"}, depth + 1))
    if not children and depth == 0:
        children = [{"type": "cond", "op": "in", "collection": ""}]
    return {"type": "group", "op": op, "not": neg, "children": children}


def evaluate_expr_node(node: dict, rom_colls: set[str]) -> bool | None:
    """Recursively evaluate a normalized expression node against a ROM's collection ref set."""
    if node.get("type") == "cond":
        col = (node.get("collection") or "").strip()
        if not col:
            return None
        present = col in rom_colls
        return (not present) if node.get("op") == "not_in" else present

    results: list[bool] = []
    for ch in node.get("children") or []:
        res = evaluate_expr_node(ch, rom_colls)
        if res is not None:
            results.append(res)
    if not results:
        return None

    combined = all(results) if node.get("op") == "and" else any(results)
    return (not combined) if node.get("not") else combined


def collect_expr_collection_refs(node: dict) -> set[str]:
    """Return every non-empty collection ref referenced anywhere inside an expression tree."""
    if node.get("type") == "cond":
        c = (node.get("collection") or "").strip()
        return {c} if c else set()
    out: set[str] = set()
    for ch in node.get("children") or []:
        out.update(collect_expr_collection_refs(ch))
    return out


def format_expr_formula(node: dict, col_names: dict[str, str], is_root: bool = True) -> str:
    """Format a normalized expression tree into a human-readable set-algebra formula."""
    if node.get("type") == "cond":
        c = (node.get("collection") or "").strip()
        if not c:
            return ""
        lbl = col_names.get(c, c)
        return f"¬({lbl})" if node.get("op") == "not_in" else lbl

    parts = [format_expr_formula(ch, col_names, is_root=False) for ch in (node.get("children") or [])]
    parts = [p for p in parts if p]
    if not parts:
        return ""
    sep = " ∩ " if node.get("op") == "and" else " ∪ "
    joined = sep.join(parts)
    if node.get("not"):
        return f"¬({joined})"
    if len(parts) > 1 and not is_root:
        return f"({joined})"
    return joined


# ---------- Persisted Tools Configuration (/data/tools-config.json) ----------

def _default_tools_config() -> dict:
    """Return the initial default configuration payload for all three tools."""
    return {
        "schema_version": 3,
        "rom_lists": {
            "configured": False,
            "platforms": {"mode": "include_only", "selected": []},
            "export_format": "txt",
            "editorial_merge_arcade": True,
            "western_game_names": True,
            "collection_filter_ref": "",
            "diff_col_a_ref": "",
            "diff_col_b_ref": "",
            "use_default_names_for_all": True,
            "custom_filenames": {k: "" for k in ALL_EXPORT_KEYS},
            "local_dir_name": "",
        },
        "collection_builder": {
            "configured": False,
            "target_name": "",
            "target_description": "",
            "is_public": False,
            "platforms": {"mode": "all_except", "selected": []},
            "arcade_mode": "editorial_canonical",
            "expr": _default_builder_expr(),
        },
        "collection_importer": {
            "configured": False,
            "target_name": "",
            "target_description": "",
            "is_public": False,
            "homonym_mode": "exact",
        },
    }


def normalize_tools_config(data: dict | None) -> dict:
    """Normalize and validate the Tools tab configuration dictionary (migrating older schemas cleanly)."""
    base = _default_tools_config()
    if not isinstance(data, dict):
        return base

    # 1. Tool 1: rom_lists
    rl_in = data.get("rom_lists") if isinstance(data.get("rom_lists"), dict) else {}
    plat_in = rl_in.get("platforms") if isinstance(rl_in.get("platforms"), dict) else {}
    mode = "all_except" if plat_in.get("mode") == "all_except" else "include_only"
    selected = sorted({str(x).strip() for x in (plat_in.get("selected") or []) if str(x).strip()})
    export_fmt = "tsv" if rl_in.get("export_format") == "tsv" else "txt"

    fn_in = rl_in.get("custom_filenames") if isinstance(rl_in.get("custom_filenames"), dict) else {}
    migrated_fn_in = dict(fn_in)
    if not migrated_fn_in.get("collection_a_minus_b") and migrated_fn_in.get("collection_diff"):
        migrated_fn_in["collection_a_minus_b"] = migrated_fn_in["collection_diff"]

    clean_fns: dict[str, str] = {}
    for k in ALL_EXPORT_KEYS:
        val = str(migrated_fn_in.get(k) or "").strip()
        clean_fns[k] = sanitize_export_filename(val, "", default_ext=export_fmt) if val else ""

    dir_name = _UNSAFE_FNAME_RE.sub("", str(rl_in.get("local_dir_name") or "").strip())[:120]

    # 2. Tool 2: collection_builder
    cb_in = data.get("collection_builder") if isinstance(data.get("collection_builder"), dict) else {}
    cb_plat_in = cb_in.get("platforms") if isinstance(cb_in.get("platforms"), dict) else {}
    cb_mode = "include_only" if cb_plat_in.get("mode") == "include_only" else "all_except"
    cb_sel = sorted({str(x).strip() for x in (cb_plat_in.get("selected") or []) if str(x).strip()})
    cb_arc = cb_in.get("arcade_mode") if cb_in.get("arcade_mode") in VALID_BUILDER_ARCADE_MODES else "editorial_canonical"

    # 3. Tool 3: collection_importer (migrate legacy homonym_mode values cleanly)
    imp_in = data.get("collection_importer") if isinstance(data.get("collection_importer"), dict) else {}
    raw_imp_mode = str(imp_in.get("homonym_mode") or "").strip()
    if raw_imp_mode in ("all_arcade_variants", "exact_plus_arcade_variants"):
        imp_mode = "exact_plus_arcade_variants"
    else:
        imp_mode = "exact"

    return {
        "schema_version": 3,
        "rom_lists": {
            "configured": bool(rl_in.get("configured", bool(rl_in))),
            "platforms": {"mode": mode, "selected": selected},
            "export_format": export_fmt,
            "editorial_merge_arcade": bool(rl_in.get("editorial_merge_arcade", True)),
            "western_game_names": bool(rl_in.get("western_game_names", True)),
            "collection_filter_ref": str(rl_in.get("collection_filter_ref") or "").strip(),
            "diff_col_a_ref": str(rl_in.get("diff_col_a_ref") or "").strip(),
            "diff_col_b_ref": str(rl_in.get("diff_col_b_ref") or "").strip(),
            "use_default_names_for_all": bool(rl_in.get("use_default_names_for_all", True)),
            "custom_filenames": clean_fns,
            "local_dir_name": dir_name,
        },
        "collection_builder": {
            "configured": bool(cb_in.get("configured", bool(cb_in))),
            "target_name": str(cb_in.get("target_name") or "").strip()[:120],
            "target_description": str(cb_in.get("target_description") or "").strip()[:400],
            "is_public": bool(cb_in.get("is_public", False)),
            "platforms": {"mode": cb_mode, "selected": cb_sel},
            "arcade_mode": cb_arc,
            "expr": normalize_expr_node(cb_in.get("expr"), depth=0) if cb_in.get("expr") else _default_builder_expr(),
        },
        "collection_importer": {
            "configured": bool(imp_in.get("configured", bool(imp_in))),
            "target_name": str(imp_in.get("target_name") or "").strip()[:120],
            "target_description": str(imp_in.get("target_description") or "").strip()[:400],
            "is_public": bool(imp_in.get("is_public", False)),
            "homonym_mode": imp_mode,
        },
    }


def load_tools_config() -> dict:
    """Load /data/tools-config.json from disk, returning defaults if absent or unreadable."""
    if not config.TOOLS_CONFIG_FILE.is_file():
        return _default_tools_config()
    try:
        raw = json.loads(config.TOOLS_CONFIG_FILE.read_text(encoding="utf-8"))
        return normalize_tools_config(raw)
    except Exception:
        return _default_tools_config()


def save_tools_config(data: dict) -> dict:
    """Merge and atomically persist Tools tab settings to /data/tools-config.json."""
    existing = load_tools_config()
    merged = {
        "schema_version": 3,
        "rom_lists": data.get("rom_lists") if isinstance(data.get("rom_lists"), dict) else existing["rom_lists"],
        "collection_builder": (
            data.get("collection_builder")
            if isinstance(data.get("collection_builder"), dict)
            else existing["collection_builder"]
        ),
        "collection_importer": (
            data.get("collection_importer")
            if isinstance(data.get("collection_importer"), dict)
            else existing["collection_importer"]
        ),
    }
    clean = normalize_tools_config(merged)
    if isinstance(data.get("rom_lists"), dict):
        clean["rom_lists"]["configured"] = True
    if isinstance(data.get("collection_builder"), dict):
        clean["collection_builder"]["configured"] = True
    if isinstance(data.get("collection_importer"), dict):
        clean["collection_importer"]["configured"] = True

    fs.write_atomic_text(
        config.TOOLS_CONFIG_FILE,
        json.dumps(clean, indent=2, ensure_ascii=False) + "\n",
    )
    logging_store.append_log("tools", "INFO", "Saved Tools configuration (/data/tools-config.json)")
    return clean


# ---------- Western Game Title Normalization & TXT / TSV Formatting ----------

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


def extract_subfolder(rom: dict) -> str:
    """Extract the relative subfolder beneath the platform directory from RomM's fs_path."""
    fs_path = (rom.get("fs_path") or "").strip("/")
    if fs_path.startswith("roms/"):
        fs_path = fs_path[len("roms/"):]
    parts = [p for p in fs_path.split("/") if p]
    return "/".join(parts[1:]) if len(parts) > 1 else ""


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


def _sort_rom_rows(rows: list[tuple[str, str, str, str]]) -> list[tuple[str, str, str, str]]:
    """Sort 4-tuple ROM rows deterministically by platform, subfolder, filename, and game title."""
    return sorted(rows, key=lambda r: (r[0].lower(), r[1].lower(), r[2].lower(), r[3].lower()))


def format_rom_rows_txt(rows: list[tuple[str, str, str, str]]) -> str:
    """Format sorted ROM rows as clean, quote-free human-readable lines: '[platform/sub] rom | game'."""
    ordered = _sort_rom_rows(rows)
    lines: list[str] = []
    for plat, sub, rom_fn, game_title in ordered:
        loc = f"{plat}/{sub}" if sub else plat
        # Replace any stray pipe in display title only as a defensive guard
        safe_game = game_title.replace("|", "-")
        if safe_game:
            lines.append(f"[{loc}] {rom_fn} | {safe_game}")
        else:
            lines.append(f"[{loc}] {rom_fn}")
    return ("\n".join(lines) + "\n") if lines else ""


def format_rom_rows_tsv(rows: list[tuple[str, str, str, str]]) -> str:
    """Sort 4-column rows deterministically and format them as a UTF-8 TSV document."""
    ordered = _sort_rom_rows(rows)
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


def _arcade_fnames_in_ids(all_roms: list[dict], rom_ids: set[int]) -> set[str]:
    """Collect lowercase arcade .zip filenames belonging to a given set of RomM rom_ids."""
    out: set[str] = set()
    for r in all_roms:
        if r.get("id") in rom_ids:
            pslug = (r.get("platform_slug") or "").strip()
            fn = (r.get("fs_name") or "").strip().lower()
            if pslug in config.ARCADE_PLATFORMS_SET and fn:
                out.add(fn)
    return out


def _evaluate_set_operation(
    op_key: str,
    step1_roms: list[dict],
    ids_a: set[int],
    ids_b: set[int],
    a_arc_fnames: set[str],
    b_arc_fnames: set[str],
    editorial_merge: bool,
) -> list[dict]:
    """Evaluate A\\B, B\\A, A&B, or A|B over Step 1 ROMs with optional editorial arcade merging."""
    matched: list[dict] = []
    for r in step1_roms:
        rid = r.get("id")
        in_a_id = rid in ids_a
        in_b_id = rid in ids_b
        pslug = (r.get("platform_slug") or "").strip()
        is_arc = pslug in config.ARCADE_PLATFORMS_SET
        fn = (r.get("fs_name") or "").strip().lower() if is_arc else ""

        in_a = in_a_id or (editorial_merge and is_arc and bool(fn) and fn in a_arc_fnames)
        in_b = in_b_id or (editorial_merge and is_arc and bool(fn) and fn in b_arc_fnames)

        if op_key == "collection_a_minus_b":
            if in_a_id and not in_b:
                matched.append(r)
        elif op_key == "collection_b_minus_a":
            if in_b_id and not in_a:
                matched.append(r)
        elif op_key == "collection_a_and_b":
            if (in_a_id and in_b) or (in_b_id and in_a):
                matched.append(r)
        elif op_key == "collection_a_or_b":
            if in_a_id or in_b_id:
                matched.append(r)

    return dedupe_arcade_editorial(matched) if editorial_merge else matched


# ---------- Tool 1: ROM Lists Exporter (.txt / .tsv) ----------

def build_rom_list_exports(payload: dict) -> dict:
    """Query RomM once and build one or all 6 ROM list exports (.txt or .tsv) according to `action`."""
    raw_action = str(payload.get("action") or "all").strip().lower()
    action = "collection_a_minus_b" if raw_action == "collection_diff" else raw_action
    if action != "all" and action not in ALL_EXPORT_KEYS:
        raise ValueError(f"Unsupported export action: {raw_action!r}")

    cfg = normalize_tools_config({"rom_lists": payload})["rom_lists"]
    plat_cfg = cfg["platforms"]
    export_fmt = cfg["export_format"]
    editorial_merge = cfg["editorial_merge_arcade"]
    western_names = cfg["western_game_names"]
    col_filter_ref = cfg["collection_filter_ref"]
    col_a_ref = cfg["diff_col_a_ref"]
    col_b_ref = cfg["diff_col_b_ref"]
    use_default_for_all = bool(payload.get("use_default_names_for_all", cfg["use_default_names_for_all"]))
    custom_fns = cfg["custom_filenames"]

    need_collections = action != "all_roms"

    all_roms = romm_client.fetch_all_roms()
    step1_roms = [
        r for r in all_roms
        if roms.platform_in_step_a((r.get("platform_slug") or "").strip(), plat_cfg)
    ]

    col_by_ref: dict[str, dict] = {}
    warnings: list[str] = []
    if need_collections:
        col_list, col_warns = romm_client.fetch_collections(with_rom_ids=True)
        warnings.extend(col_warns)
        col_by_ref = {c["ref"]: c for c in col_list}

    wanted_keys = list(ALL_EXPORT_KEYS) if action == "all" else [action]
    need_set_ops = any(k in SET_EXPORT_KEYS for k in wanted_keys)
    col_a = col_by_ref.get(col_a_ref) if (need_set_ops and col_a_ref) else None
    col_b = col_by_ref.get(col_b_ref) if (need_set_ops and col_b_ref) else None
    ids_a: set[int] = set(col_a.get("rom_ids") or set()) if col_a else set()
    ids_b: set[int] = set(col_b.get("rom_ids") or set()) if col_b else set()
    a_arc_fnames = _arcade_fnames_in_ids(all_roms, ids_a) if (editorial_merge and col_a) else set()
    b_arc_fnames = _arcade_fnames_in_ids(all_roms, ids_b) if (editorial_merge and col_b) else set()

    detail_cache: dict[int, dict] = {}
    files: list[dict] = []
    skipped: list[dict] = []

    def _resolve_fname(key: str, default_name: str) -> str:
        if action == "all" and use_default_for_all:
            return default_name
        return sanitize_export_filename(custom_fns.get(key), default_name, default_ext=export_fmt)

    for key in wanted_keys:
        if key == "all_roms":
            matched = dedupe_arcade_editorial(step1_roms) if editorial_merge else list(step1_roms)
            rows = [extract_rom_row(r, western_only=western_names, detail_cache=detail_cache) for r in matched]
            def_name = default_export_filename("all_roms", export_format=export_fmt)
            files.append({
                "key": key,
                "filename": _resolve_fname(key, def_name),
                "default_filename": def_name,
                "row_count": len(rows),
                "content": format_rom_rows(rows, export_format=export_fmt),
            })

        elif key == "collection_roms":
            if not col_filter_ref:
                if action == "all":
                    skipped.append({"key": key, "reason": "no_collection_selected"})
                    continue
                raise ValueError("Please select a RomM collection first.")
            col = col_by_ref.get(col_filter_ref)
            if col is None:
                raise ValueError(f"Unknown RomM collection: {col_filter_ref}")
            col_ids = set(col.get("rom_ids") or set())
            matched = [r for r in step1_roms if r.get("id") in col_ids]
            if editorial_merge:
                matched = dedupe_arcade_editorial(matched)
            rows = [extract_rom_row(r, western_only=western_names, detail_cache=detail_cache) for r in matched]
            def_name = default_export_filename("collection_roms", col_name=col.get("name", ""), export_format=export_fmt)
            files.append({
                "key": key,
                "filename": _resolve_fname(key, def_name),
                "default_filename": def_name,
                "row_count": len(rows),
                "content": format_rom_rows(rows, export_format=export_fmt),
            })

        elif key in SET_EXPORT_KEYS:
            if not col_a_ref or not col_b_ref:
                if action == "all":
                    skipped.append({"key": key, "reason": "missing_set_collections"})
                    continue
                raise ValueError("Please select both Collection A and Collection B.")
            if col_a is None:
                raise ValueError(f"Unknown RomM collection A: {col_a_ref}")
            if col_b is None:
                raise ValueError(f"Unknown RomM collection B: {col_b_ref}")

            matched = _evaluate_set_operation(
                key, step1_roms, ids_a, ids_b, a_arc_fnames, b_arc_fnames, editorial_merge
            )
            rows = [extract_rom_row(r, western_only=western_names, detail_cache=detail_cache) for r in matched]
            def_name = default_export_filename(
                key,
                col_a_name=col_a.get("name", ""),
                col_b_name=col_b.get("name", ""),
                export_format=export_fmt,
            )
            files.append({
                "key": key,
                "filename": _resolve_fname(key, def_name),
                "default_filename": def_name,
                "row_count": len(rows),
                "content": format_rom_rows(rows, export_format=export_fmt),
            })

    summary_bits = ", ".join(f"{f['filename']} ({f['row_count']})" for f in files) or "none"
    logging_store.append_log(
        "tools",
        "INFO",
        f"Exported ROM lists [{action}] (fmt={export_fmt}, editorial={editorial_merge}, western={western_names}): {summary_bits}",
    )
    return {
        "ok": True,
        "action": action,
        "export_format": export_fmt,
        "editorial_merge_arcade": editorial_merge,
        "western_game_names": western_names,
        "files": files,
        "skipped": skipped,
        "warnings": warnings,
    }


def build_rom_lists_zip(payload: dict) -> tuple[str, bytes]:
    """Package exported ROM lists into an in-memory ZIP archive for non-FSA browser fallback."""
    res = build_rom_list_exports({**payload, "action": payload.get("action") or "all"})
    if not res["files"]:
        raise ValueError("No export files were generated.")

    buf = io.BytesIO()
    now_t = datetime.now().timetuple()[:6]
    seen_names: set[str] = set()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for f in res["files"]:
            fname = f["filename"]
            if fname in seen_names:
                stem, dot, ext = fname.rpartition(".")
                fname = f"{stem}-{f['key']}.{ext}" if dot else f"{fname}-{f['key']}"
            seen_names.add(fname)
            zi = zipfile.ZipInfo(fname, date_time=now_t)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(zi, f["content"].encode("utf-8"))

    return "romm-lists-export.zip", buf.getvalue()


# ---------- Tool 2: RomM Collection Builder (Hierarchical Set Operations) ----------

def _evaluate_builder_selection(payload: dict) -> dict:
    """Evaluate a Collection Builder payload read-only against RomM and return matched ROMs and metadata."""
    cb = normalize_tools_config({"collection_builder": payload})["collection_builder"]
    expr = cb["expr"]
    plat_cfg = cb["platforms"]
    arcade_mode = cb["arcade_mode"]
    target_name = cb["target_name"]
    western_names = bool(payload.get("western_game_names", True))

    referenced = collect_expr_collection_refs(expr)
    if not referenced:
        raise ValueError("Please select at least one RomM collection in the expression tree.")

    all_roms = romm_client.fetch_all_roms()
    col_list, warnings = romm_client.fetch_collections(with_rom_ids=True)
    col_by_ref = {c["ref"]: c for c in col_list}
    col_names = {c["ref"]: c["name"] for c in col_list}

    missing_refs = sorted(ref for ref in referenced if ref not in col_by_ref)
    if missing_refs:
        raise ValueError(f"Unknown RomM collection(s): {', '.join(missing_refs)}")

    existing_manual_names = {
        (c.get("name") or "").strip().lower()
        for c in col_list
        if c.get("kind") == "manual" and (c.get("name") or "").strip()
    }
    name_exists = bool(target_name) and target_name.lower() in existing_manual_names

    rom_to_colls: dict[int, set[str]] = {}
    for c in col_list:
        ref = c["ref"]
        for rid in (c.get("rom_ids") or set()):
            rom_to_colls.setdefault(int(rid), set()).add(ref)

    arcade_fname_colls: dict[str, set[str]] = {}
    if arcade_mode != "strict":
        for r in all_roms:
            pslug = (r.get("platform_slug") or "").strip()
            fn = (r.get("fs_name") or "").strip().lower()
            if pslug in config.ARCADE_PLATFORMS_SET and fn:
                rcolls = rom_to_colls.get(int(r["id"]), set())
                if rcolls:
                    arcade_fname_colls.setdefault(fn, set()).update(rcolls)

    matched: list[dict] = []
    for r in all_roms:
        pslug = (r.get("platform_slug") or "").strip()
        if not roms.platform_in_step_a(pslug, plat_cfg):
            continue
        rid = int(r["id"])
        rcolls = set(rom_to_colls.get(rid, set()))
        if arcade_mode != "strict" and pslug in config.ARCADE_PLATFORMS_SET:
            fn = (r.get("fs_name") or "").strip().lower()
            if fn and fn in arcade_fname_colls:
                rcolls.update(arcade_fname_colls[fn])

        res = evaluate_expr_node(expr, rcolls)
        if res is True:
            matched.append(r)

    if arcade_mode == "editorial_canonical":
        matched = dedupe_arcade_editorial(matched)

    detail_cache: dict[int, dict] = {}
    rows = _sort_rom_rows([extract_rom_row(r, western_only=western_names, detail_cache=detail_cache) for r in matched])

    plat_counts: dict[str, int] = {}
    for plat, _, _, _ in rows:
        plat_counts[plat] = plat_counts.get(plat, 0) + 1

    rom_ids = sorted({int(r["id"]) for r in matched if r.get("id") is not None})
    formula = format_expr_formula(expr, col_names, is_root=True)
    txt_content = format_rom_rows_txt(rows)

    return {
        "cb": cb,
        "target_name": target_name,
        "name_exists": name_exists,
        "formula": formula,
        "arcade_mode": arcade_mode,
        "total_roms": len(rom_ids),
        "rom_ids": rom_ids,
        "platform_counts": dict(sorted(plat_counts.items(), key=lambda kv: (-kv[1], kv[0].lower()))),
        "preview_rows": [
            {"platform": p, "subfolder": s, "rom": fn, "game": g}
            for p, s, fn, g in rows[:300]
        ],
        "truncated": len(rows) > 300,
        "txt_content": txt_content,
        "txt_filename": (
            f"romm-collection-preview-{slugify_filename_part(target_name)}.txt"
            if target_name
            else "romm-collection-preview.txt"
        ),
        "warnings": warnings,
    }


def preview_collection_builder(payload: dict) -> dict:
    """Run a 100% read-only preview of a Collection Builder expression against RomM."""
    ev = _evaluate_builder_selection(payload)
    logging_store.append_log(
        "tools",
        "INFO",
        f"Collection Builder preview [{ev['arcade_mode']}]: {ev['formula']} -> {ev['total_roms']} ROM(s)",
    )
    return {
        "ok": True,
        "target_name": ev["target_name"],
        "name_exists": ev["name_exists"],
        "formula": ev["formula"],
        "arcade_mode": ev["arcade_mode"],
        "total_roms": ev["total_roms"],
        "platform_counts": ev["platform_counts"],
        "preview_rows": ev["preview_rows"],
        "truncated": ev["truncated"],
        "txt_content": ev["txt_content"],
        "txt_filename": ev["txt_filename"],
        "warnings": ev["warnings"],
    }


def create_collection_from_builder(payload: dict) -> dict:
    """Create a brand-new RomM manual collection and populate it (strictly additive, zero deletions)."""
    ev = _evaluate_builder_selection(payload)
    cb = ev["cb"]
    target_name = cb["target_name"]
    if not target_name:
        raise ValueError("Please enter a name for the new RomM collection.")
    if ev["name_exists"]:
        raise ValueError(
            f"A manual collection named '{target_name}' already exists in RomM. "
            "Choose a new unique name (RetroBridge never modifies or deletes existing collections)."
        )
    if ev["total_roms"] == 0:
        raise ValueError("The expression matched 0 ROMs. Nothing was created in RomM.")

    desc = cb["target_description"] or f"Created by RetroBridge v{config.APP_VERSION}: {ev['formula']}"

    created = romm_client.create_collection(
        name=target_name,
        description=desc,
        is_public=cb["is_public"],
    )
    new_id = int(created["id"])
    added = romm_client.add_roms_to_collection(new_id, ev["rom_ids"])

    logging_store.append_log(
        "tools",
        "INFO",
        f"Created RomM collection #{new_id} '{target_name}' with {added} ROM(s) ({ev['formula']})",
    )
    return {
        "ok": True,
        "collection_id": new_id,
        "name": created.get("name") or target_name,
        "added_count": added,
        "formula": ev["formula"],
        "platform_counts": ev["platform_counts"],
        "warnings": ev["warnings"],
    }


# ---------- Tool 3: Collection Import (.txt / .tsv -> New RomM Collection) ----------

def parse_import_list_lines(raw_text: str, known_platforms: set[str]) -> list[dict]:
    """Parse .txt or .tsv ROM list lines into {line_no, raw, platform, subfolder, rom_name} entries.

    Every line is expected to carry an explicit platform ([platform], [platform/subfolder],
    'platform | rom', or TSV column 1). The trailing game-title column is optional.
    Lines without a platform are kept with platform='' so the validator can flag them explicitly.
    """
    entries: list[dict] = []
    known_low = {p.lower() for p in known_platforms}

    for line_no, raw_line in enumerate(str(raw_text or "").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        # 1. Tab-separated line (4-col / 3-col / 2-col TSV export)
        if "\t" in line:
            cols = [c.strip() for c in line.split("\t")]
            # Skip standard TSV header row
            if line_no == 1 and cols[0].lower() == "platform" and (len(cols) >= 3 and cols[2].lower() == "rom"):
                continue
            if len(cols) >= 3:
                plat, sub, rom_fn = cols[0].lower(), cols[1].strip("/").lower(), cols[2]
            elif len(cols) == 2:
                # Require column 1 to be a known platform; otherwise mark platform missing
                if cols[0].lower() in known_low:
                    plat, sub, rom_fn = cols[0].lower(), "", cols[1]
                else:
                    plat, sub, rom_fn = "", "", cols[0]
            else:
                plat, sub, rom_fn = "", "", cols[0]
            if rom_fn:
                entries.append({
                    "line_no": line_no,
                    "raw": line,
                    "platform": plat,
                    "subfolder": sub,
                    "rom_name": rom_fn,
                })
            continue

        plat, sub = "", ""
        rest = line

        # 2. Leading "[platform]" or "[platform/subfolder]" prefix
        m = _BRACKET_PREFIX_RE.match(rest)
        if m:
            loc_cand = m.group(1).strip().strip("/")
            parts = [p for p in loc_cand.split("/") if p]
            # Accept leading [...] as location when its first segment is a real RomM platform
            if parts and (parts[0].lower() in known_low or not known_low):
                plat = parts[0].lower()
                sub = "/".join(parts[1:]).lower()
                rest = m.group(2).strip()

        # 3. Strip optional trailing game title on '|' (or legacy ' — ')
        if "|" in rest:
            pipe_parts = [p.strip() for p in rest.split("|")]
            # Also support "platform/sub | rom | game" or "platform/sub | rom" without brackets
            if not plat and len(pipe_parts) >= 2:
                first_parts = [p for p in pipe_parts[0].strip("/").split("/") if p]
                if first_parts and first_parts[0].lower() in known_low:
                    plat = first_parts[0].lower()
                    sub = "/".join(first_parts[1:]).lower()
                    rom_fn = pipe_parts[1]
                else:
                    rom_fn = pipe_parts[0]
            else:
                rom_fn = pipe_parts[0]
        elif " — " in rest:
            rom_fn = rest.split(" — ", 1)[0].strip()
        else:
            rom_fn = rest.strip()

        if rom_fn:
            entries.append({
                "line_no": line_no,
                "raw": line,
                "platform": plat,
                "subfolder": sub,
                "rom_name": rom_fn,
            })

    return entries


def _evaluate_importer_selection(payload: dict) -> dict:
    """Resolve every line of a pasted/uploaded ROM list against real RomM ROMs (zero ghost entries).

    Requires an explicit [platform] (or TSV platform column) on every line to prevent silent
    cross-platform collisions on shared filenames (e.g. zipped multi-platform ROMs or .chd files).
    """
    imp = normalize_tools_config({"collection_importer": payload})["collection_importer"]
    raw_text = str(payload.get("list_text") or "")
    homonym_mode = imp["homonym_mode"]
    target_name = imp["target_name"]
    western_names = bool(payload.get("western_game_names", True))

    if not raw_text.strip():
        raise ValueError("Please load a .txt/.tsv file or paste at least one ROM line.")

    all_roms = romm_client.fetch_all_roms()
    col_list, warnings = romm_client.fetch_collections(with_rom_ids=False)

    existing_manual_names = {
        (c.get("name") or "").strip().lower()
        for c in col_list
        if c.get("kind") == "manual" and (c.get("name") or "").strip()
    }
    name_exists = bool(target_name) and target_name.lower() in existing_manual_names

    # Build lookup indexes over the real RomM catalog
    known_platforms: set[str] = set()
    by_loc_fn: dict[tuple[str, str, str], list[dict]] = {}
    by_plat_fn: dict[tuple[str, str], list[dict]] = {}
    by_arcade_fn: dict[str, list[dict]] = {}

    for r in all_roms:
        pslug = (r.get("platform_slug") or r.get("platform_fs_slug") or "").strip().lower()
        sub = extract_subfolder(r).lower()
        fn = (r.get("fs_name") or "").strip().lower()
        if pslug:
            known_platforms.add(pslug)
        if not fn:
            continue
        by_loc_fn.setdefault((pslug, sub, fn), []).append(r)
        by_plat_fn.setdefault((pslug, fn), []).append(r)
        if pslug in config.ARCADE_PLATFORMS_SET:
            by_arcade_fn.setdefault(fn, []).append(r)

    parsed = parse_import_list_lines(raw_text, known_platforms)
    if not parsed:
        raise ValueError("No valid ROM lines found (empty lines and '#' comments are ignored).")

    matched_by_id: dict[int, dict] = {}
    duplicate_lines = 0
    missing_platform: list[dict] = []
    not_found: list[dict] = []
    ambiguous: list[dict] = []

    def _add_matched(roms_list: list[dict]) -> None:
        nonlocal duplicate_lines
        added_any = False
        for r in roms_list:
            rid = int(r["id"])
            if rid not in matched_by_id:
                matched_by_id[rid] = r
                added_any = True
        if not added_any and roms_list:
            duplicate_lines += 1

    for entry in parsed:
        plat = entry["platform"]
        sub = entry["subfolder"]
        fn_low = entry["rom_name"].strip().lower()

        # Refuse bare filenames without an explicit RomM platform (prevents multi-platform collisions)
        if not plat:
            missing_platform.append({
                "line_no": entry["line_no"],
                "rom_name": entry["rom_name"],
                "raw": entry["raw"],
            })
            continue

        # 1. Exact lookup on [platform/subfolder] or [platform]
        cands: list[dict] = []
        if sub:
            cands = by_loc_fn.get((plat, sub, fn_low), [])
        if not cands:
            cands = by_plat_fn.get((plat, fn_low), [])

        # 2. Optional arcade cross-emulator expansion (still requires a valid arcade [platform] prefix)
        if homonym_mode == "exact_plus_arcade_variants" and plat in config.ARCADE_PLATFORMS_SET:
            arc_variants = by_arcade_fn.get(fn_low, [])
            if arc_variants:
                _add_matched(arc_variants)
                continue

        if len(cands) == 1:
            _add_matched(cands)
        elif len(cands) > 1:
            # Same filename present in multiple subfolders of the same platform (requires [platform/subfolder])
            locs = sorted({
                f"{(r.get('platform_slug') or '')}/{extract_subfolder(r)}".rstrip("/")
                for r in cands
            })
            ambiguous.append({
                "line_no": entry["line_no"],
                "rom_name": f"[{plat}] {entry['rom_name']}",
                "candidates": locs,
                "raw": entry["raw"],
            })
        else:
            loc_str = f"{plat}/{sub}" if sub else plat
            not_found.append({
                "line_no": entry["line_no"],
                "rom_name": f"[{loc_str}] {entry['rom_name']}",
                "raw": entry["raw"],
            })

    matched_roms = list(matched_by_id.values())
    detail_cache: dict[int, dict] = {}
    rows = _sort_rom_rows([extract_rom_row(r, western_only=western_names, detail_cache=detail_cache) for r in matched_roms])

    plat_counts: dict[str, int] = {}
    for plat, _, _, _ in rows:
        plat_counts[plat] = plat_counts.get(plat, 0) + 1

    rom_ids = sorted(matched_by_id.keys())
    return {
        "imp": imp,
        "target_name": target_name,
        "name_exists": name_exists,
        "homonym_mode": homonym_mode,
        "parsed_lines": len(parsed),
        "matched_count": len(rom_ids),
        "duplicate_lines": duplicate_lines,
        "missing_platform": missing_platform,
        "not_found": not_found,
        "ambiguous": ambiguous,
        "rom_ids": rom_ids,
        "platform_counts": dict(sorted(plat_counts.items(), key=lambda kv: (-kv[1], kv[0].lower()))),
        "preview_rows": [
            {"platform": p, "subfolder": s, "rom": fn, "game": g}
            for p, s, fn, g in rows[:300]
        ],
        "truncated": len(rows) > 300,
        "warnings": warnings,
    }


def preview_collection_importer(payload: dict) -> dict:
    """Run a 100% read-only dry-run verifying every imported ROM line against RomM."""
    ev = _evaluate_importer_selection(payload)
    logging_store.append_log(
        "tools",
        "INFO",
        f"Collection Import preview [{ev['homonym_mode']}]: {ev['parsed_lines']} line(s) -> "
        f"{ev['matched_count']} matched, {len(ev['missing_platform'])} no-platform, "
        f"{len(ev['not_found'])} missing, {len(ev['ambiguous'])} ambiguous",
    )
    return {
        "ok": True,
        "target_name": ev["target_name"],
        "name_exists": ev["name_exists"],
        "homonym_mode": ev["homonym_mode"],
        "parsed_lines": ev["parsed_lines"],
        "matched_count": ev["matched_count"],
        "duplicate_lines": ev["duplicate_lines"],
        "missing_platform": ev["missing_platform"],
        "not_found": ev["not_found"],
        "ambiguous": ev["ambiguous"],
        "platform_counts": ev["platform_counts"],
        "preview_rows": ev["preview_rows"],
        "truncated": ev["truncated"],
        "warnings": ev["warnings"],
    }


def create_collection_from_importer(payload: dict) -> dict:
    """Create a brand-new RomM manual collection from verified existing ROMs only (zero ghost entries)."""
    ev = _evaluate_importer_selection(payload)
    imp = ev["imp"]
    target_name = imp["target_name"]
    if not target_name:
        raise ValueError("Please enter a name for the new RomM collection.")
    if ev["name_exists"]:
        raise ValueError(
            f"A manual collection named '{target_name}' already exists in RomM. "
            "Choose a new unique name (RetroBridge never modifies or deletes existing collections)."
        )
    if ev["matched_count"] == 0:
        raise ValueError("0 ROMs matched in RomM. Nothing was created.")

    desc = imp["target_description"] or (
        f"Imported by RetroBridge v{config.APP_VERSION} ({ev['matched_count']} ROMs)"
    )

    created = romm_client.create_collection(
        name=target_name,
        description=desc,
        is_public=imp["is_public"],
    )
    new_id = int(created["id"])
    added = romm_client.add_roms_to_collection(new_id, ev["rom_ids"])

    logging_store.append_log(
        "tools",
        "INFO",
        f"Imported RomM collection #{new_id} '{target_name}' with {added} ROM(s) "
        f"(skipped {len(ev['missing_platform'])} no-platform, {len(ev['not_found'])} missing, "
        f"{len(ev['ambiguous'])} ambiguous)",
    )
    return {
        "ok": True,
        "collection_id": new_id,
        "name": created.get("name") or target_name,
        "added_count": added,
        "skipped_missing_platform": len(ev["missing_platform"]),
        "skipped_not_found": len(ev["not_found"]),
        "skipped_ambiguous": len(ev["ambiguous"]),
        "platform_counts": ev["platform_counts"],
        "warnings": ev["warnings"],
    }
