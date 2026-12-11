#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""
RetroBridge Script — ROMs Projection Engine (Hardlinks, Arcade, Multi-Disc & Inventory TSV)

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

_APP_DIR = str(Path(__file__).resolve().parent.parent)
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)
from typing import Callable

from core import catalog, config, fs, i18n, logging_store, mappings, presets, romm_client


# ---------- Arcade Romset Discovery & Homonym Resolution (RomM >= 5.5.2) ----------

def default_arcade_target_dir(
    platform_slug: str, source_id: str, os_mapping: str, mapping: dict[str, str]
) -> str:
    """Compute the default target folder name on the console for a RomM 5.5+ arcade source.

    Preserves dedicated system folders (cps1/cps2/cps3/neogeo) when romsets are organized
    into subfolders beneath fbneo/, fba/, or mame/ (e.g. Master/fbneo/cps1 -> cps1 or CPS1).
    """
    low = (os_mapping or "").lower()
    is_spruce = "spruce" in low
    is_onion = "onion" in low
    is_muos = "muos" in low
    is_upper_cfw = is_spruce or is_onion or is_muos
    is_esde = "es-de" in low or "esde" in low
    is_arkos = "arkos" in low or "rocknix" in low
    is_minui = "minui" in low or "nextui" in low

    parts = source_id.split("/")
    sub = parts[2].lower() if len(parts) >= 3 else ""

    if sub:
        if sub in ("cps1", "cps2", "cps3"):
            return mapping.get(sub, sub.upper() if is_upper_cfw else sub)
        if sub in ("neogeo", "neogeomvs", "neogeoaes"):
            return mapping.get("neogeomvs") or mapping.get("neogeoaes") or ("NEOGEO" if is_upper_cfw else "neogeo")
        if "mame2003" in sub:
            if is_onion:
                return "ARCADE"
            if is_spruce:
                return "MAME2003PLUS"
            if is_arkos:
                return mapping.get("mame", "mame2003")
            if is_minui:
                return mapping.get("mame", "MAME (MAME)")
            if is_esde:
                return "mame"
            return mapping.get("mame", "MAME" if is_muos else sub)
        if "fbneo" in sub:
            return mapping.get("fbneo", "FBNEO" if is_upper_cfw else "fbneo")
        if "mame" in sub:
            return sub.upper() if is_upper_cfw else mapping.get("mame", "mame")
        if sub == "arcade":
            if platform_slug in ("fbneo", "fba"):
                return mapping.get(platform_slug, platform_slug.upper() if is_upper_cfw else platform_slug)
            return mapping.get("arcade", "ARCADE" if is_upper_cfw else "arcade")
        if sub in mapping:
            return mapping[sub]

    return mapping.get(platform_slug, platform_slug.upper() if is_upper_cfw else platform_slug)


# ---------- ROM Preset Normalization & Validation ----------

def normalize_rom_preset(data: dict) -> dict:
    """Normalize a ROM preset dictionary to the current schema."""
    if "platforms" in data and isinstance(data.get("platforms"), dict):
        plat_cfg = data["platforms"]
        mode = "all_except" if plat_cfg.get("mode") == "all_except" else "include_only"
        selected = sorted({str(x).strip() for x in plat_cfg.get("selected", []) if str(x).strip()})
    else:
        mode, selected = "include_only", []

    blocks: list[dict] = []
    if isinstance(data.get("collection_blocks"), list):
        for blk in data["collection_blocks"]:
            scope = "all" if blk.get("scope") == "all" else "step_a"
            conds = []
            for c in blk.get("conditions", []):
                op = "not_in" if c.get("op") == "not_in" else "in"
                col = str(c.get("collection") or "").strip()
                if col:
                    conds.append({"op": op, "collection": col})
            blocks.append({"scope": scope, "conditions": conds})

    arc_raw = data.get("arcade", {}) if isinstance(data.get("arcade"), dict) else {}
    arc_plats: dict[str, dict] = {}
    if isinstance(arc_raw.get("platforms"), dict):
        for pslug, cfg in arc_raw["platforms"].items():
            if pslug not in config.ARCADE_PLATFORMS_SET or not isinstance(cfg, dict):
                continue
            srcs = [str(s).strip() for s in cfg.get("sources", []) if str(s).strip()]
            tdir = (cfg.get("target_dir") or "").strip().strip("/")
            if tdir:
                tdir = config.validate_sys_dirname(tdir)
            per_dirs = {
                str(sid): config.validate_sys_dirname(str(dname))
                for sid, dname in (cfg.get("per_source_dirs") or {}).items()
                if str(dname or "").strip()
            }
            arc_plats[pslug] = {
                "sources": srcs,
                "target_dir": tdir,
                "per_source_dirs": per_dirs,
                "dedupe_homonyms": bool(cfg.get("dedupe_homonyms", True)),
            }

    overrides = {
        str(fname).strip(): sid.strip()
        for fname, sid in (arc_raw.get("homonym_overrides") or {}).items()
        if isinstance(sid, str) and sid.strip()
    }

    raw_md = data.get("multidisc_mode", "m3u_root_subdir_discs")
    md_subdir = (data.get("multidisc_subdir") or ".MULTI").strip().strip("/")
    md_suffix_m3u = bool(data.get("multidisc_subdir_m3u_suffix", True))

    multidisc = raw_md if raw_md in ("flat", "subdir_all", "m3u_root_subdir_discs") else "m3u_root_subdir_discs"

    if multidisc == "m3u_root_subdir_discs":
        md_subdir = config.validate_sys_dirname(md_subdir or ".MULTI")

    raw_map = Path(data.get("os_mapping", "roms-es-de.tsv")).name

    return {
        "schema_version": 1,
        "kind": "rom",
        "id": data.get("id", ""),
        "name": (data.get("name") or data.get("id") or "").strip(),
        "os_mapping": raw_map,
        "target_subdir": (data.get("target_subdir") or "").strip().strip("/"),
        "multidisc_mode": multidisc,
        "multidisc_subdir": md_subdir,
        "multidisc_subdir_m3u_suffix": md_suffix_m3u,
        "prune_unmanaged_roms": bool(data.get("prune_unmanaged_roms", False)),
        "excluded_protection_sections": sorted({
            str(s).strip().lower()
            for s in (data.get("excluded_protection_sections") or [])
            if str(s).strip()
        }),
        "platforms": {"mode": mode, "selected": selected},
        "collection_blocks": blocks,
        "arcade": {
            "propagate_collections_by_filename": bool(arc_raw.get("propagate_collections_by_filename", True)),
            "platforms": arc_plats,
            "homonym_overrides": overrides,
        },
    }


def validate_rom_preset_for_save(data: dict) -> dict:
    """Validate target directory and ROM mapping before persisting a ROM preset."""
    config.resolve_rom_target_dir(data.get("target_subdir", ""))
    os_mapping = Path(data.get("os_mapping", "roms-es-de.tsv")).name
    mp = mappings.resolve_mapping_path(os_mapping)
    if mappings.infer_mapping_kind(mp.name) != "rom":
        raise ValueError(f"Mapping {mp.name} is not a ROM mapping (roms-*.tsv).")
    return normalize_rom_preset({**data, "os_mapping": mp.name})


presets.register_preset_kind("rom", normalize_rom_preset, validate_rom_preset_for_save)


# ---------- Platform & Boolean Collection (DNF) Evaluation ----------

# ---------- Step A (Platforms) & Step B (DNF Boolean Collection Filter) ----------

def evaluate_dnf(in_step_a: bool, coll_refs: set[str], blocks: list[dict]) -> bool:
    """Evaluate Step B Disjunctive Normal Form (OR of AND/NOT collection blocks) for a game."""
    active_blocks = [b for b in blocks if b.get("conditions")]
    if not active_blocks:
        return in_step_a
    for blk in active_blocks:
        if blk.get("scope", "step_a") == "step_a" and not in_step_a:
            continue
        matched = True
        for cond in blk["conditions"]:
            ref = cond["collection"]
            if cond["op"] == "in" and ref not in coll_refs:
                matched = False
                break
            if cond["op"] == "not_in" and ref in coll_refs:
                matched = False
                break
        if matched:
            return True
    return False


# ---------- Multi-Disc & ROM Inventory TSV ----------

# ---------- Disk Resolution & Multi-Disc (.m3u) Layout Builder ----------

def _collect_disc_files(game_dir: Path) -> tuple[list[Path], bool]:
    """Identify disc files inside a multi-disc ROM directory and detect any existing .m3u playlist."""
    files = sorted(f for f in game_dir.iterdir() if f.is_file() and not fs.is_junk_file(f))
    m3us = [f for f in files if f.suffix.lower() == ".m3u"]
    discs: list[Path] = []
    if m3us:
        for line in m3us[0].read_text(encoding="utf-8", errors="replace").splitlines():
            e = line.strip()
            if e and not e.startswith("#"):
                cand = game_dir / e
                if cand.is_file():
                    discs.append(cand)
    if not discs:
        discs = [f for f in files if f.suffix.lower() in config.DISC_EXTS]
    if not discs:
        discs = [f for f in files if f.suffix.lower() != ".m3u"]
    return discs, bool(m3us)


def add_directory_rom_to_plan(
    src_dir: Path,
    target_sys: str,
    multidisc_mode: str,
    multidisc_subdir: str,
    multidisc_subdir_m3u_suffix: bool,
    desired: dict[str, dict],
) -> None:
    """Add a directory-based / multi-disc ROM to the projection plan according to the chosen layout."""
    discs, has_m3u = _collect_disc_files(src_dir)
    is_multidisc = has_m3u or len(discs) >= 2
    game_name = src_dir.name[:-4] if src_dir.name.lower().endswith(".m3u") else src_dir.name
    m3u_name = f"{game_name}.m3u"

    if not is_multidisc:
        for f in sorted(src_dir.rglob("*")):
            if f.is_file() and not fs.is_junk_file(f):
                desired[f"{target_sys}/{src_dir.name}/{f.relative_to(src_dir).as_posix()}"] = {
                    "kind": "hardlink",
                    "src": f,
                }
        return

    all_non_m3u = sorted(
        f for f in src_dir.rglob("*")
        if f.is_file() and not fs.is_junk_file(f) and f.suffix.lower() != ".m3u"
    )

    if multidisc_mode == "flat":
        for f in all_non_m3u:
            desired[f"{target_sys}/{f.name}"] = {"kind": "hardlink", "src": f}
        content = ("\n".join(d.name for d in discs) + "\n").encode("utf-8")
        desired[f"{target_sys}/{m3u_name}"] = {"kind": "m3u", "content": content}
        return

    if multidisc_mode == "subdir_all":
        folder_name = (
            src_dir.name
            if (not multidisc_subdir_m3u_suffix or src_dir.name.lower().endswith(".m3u"))
            else f"{src_dir.name}.m3u"
        )
        if has_m3u:
            for f in sorted(src_dir.rglob("*")):
                if f.is_file() and not fs.is_junk_file(f):
                    desired[f"{target_sys}/{folder_name}/{f.relative_to(src_dir).as_posix()}"] = {
                        "kind": "hardlink",
                        "src": f,
                    }
        else:
            for f in all_non_m3u:
                desired[f"{target_sys}/{folder_name}/{f.relative_to(src_dir).as_posix()}"] = {
                    "kind": "hardlink",
                    "src": f,
                }
            content = ("\n".join(d.relative_to(src_dir).as_posix() for d in discs) + "\n").encode("utf-8")
            desired[f"{target_sys}/{folder_name}/{m3u_name}"] = {"kind": "m3u", "content": content}
        return

    sub = multidisc_subdir or ".MULTI"
    for f in all_non_m3u:
        desired[f"{target_sys}/{sub}/{f.name}"] = {"kind": "hardlink", "src": f}
    content = ("\n".join(f"{sub}/{d.name}" for d in discs) + "\n").encode("utf-8")
    desired[f"{target_sys}/{m3u_name}"] = {"kind": "m3u", "content": content}


def _collect_cue_referenced_files(cue_path: Path) -> set[Path]:
    """Return resolved paths of binary/track files referenced via FILE directives in a .cue sheet."""
    refs: set[Path] = set()
    try:
        for line in cue_path.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r'^\s*FILE\s+"([^"]+)"', line, flags=re.IGNORECASE)
            if not m:
                m = re.match(r"^\s*FILE\s+(\S+)", line, flags=re.IGNORECASE)
            if m:
                cand = (cue_path.parent / m.group(1)).resolve()
                if cand.is_file():
                    refs.add(cand)
    except OSError:
        pass
    return refs


def rom_inventory_tsv_path(target_dir: Path) -> Path:
    """Return the path of the generated <Target>.tsv ROM inventory file beside the projection folder."""
    return target_dir.parent / f"{target_dir.name}.tsv"


def build_rom_inventory_rows(target_dir: Path) -> list[tuple[str, str]]:
    """Single-pass scan of a projection directory (including non-RomM folders) returning (folder, filename) rows."""
    if not target_dir.is_dir():
        return []

    rows: list[tuple[str, str]] = []

    for sys_dir in sorted(target_dir.iterdir(), key=lambda p: p.name.lower()):
        if not sys_dir.is_dir():
            continue
        sys_name = sys_dir.name
        if sys_name.startswith(".") or sys_name in config.PROTECTED_DIRS:
            continue

        m3u_files: list[Path] = []
        regular_files: list[Path] = []

        for root, dirs, files in os.walk(sys_dir):
            root_p = Path(root)
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in config.PROTECTED_DIRS)
            for fn in sorted(files):
                fp = root_p / fn
                if fs.is_junk_file(fp) or fn in config.PROTECTED_NAMES:
                    continue
                ext = fp.suffix.lower()
                if ext == ".m3u":
                    m3u_files.append(fp)
                elif ext not in config.INVENTORY_IGNORE_EXTS:
                    regular_files.append(fp)

        covered_files: set[Path] = set()
        sys_rows: set[tuple[str, str]] = set()

        for m3u_fp in m3u_files:
            sys_rows.add((sys_name, m3u_fp.name))
            try:
                for raw_line in m3u_fp.read_text(encoding="utf-8", errors="replace").splitlines():
                    entry = raw_line.strip()
                    if not entry or entry.startswith("#"):
                        continue
                    cand = (m3u_fp.parent / entry).resolve()
                    if cand.is_file():
                        covered_files.add(cand)
                        if cand.suffix.lower() == ".cue":
                            covered_files.update(_collect_cue_referenced_files(cand))
            except OSError:
                pass

        for fp in regular_files:
            try:
                if covered_files and fp.resolve() in covered_files:
                    continue
            except OSError:
                continue
            sys_rows.add((sys_name, fp.relative_to(sys_dir).as_posix()))

        rows.extend(sorted(sys_rows, key=lambda x: x[1].lower()))

    rows.sort(key=lambda x: (x[0].lower(), x[1].lower()))
    return rows


def write_rom_inventory_tsv(target_dir: Path) -> dict:
    """Write <Target>.tsv beside target_dir with 'folder\\tfilename' rows and return metadata."""
    rows = build_rom_inventory_rows(target_dir)
    tsv_path = rom_inventory_tsv_path(target_dir)
    lines = ["folder\tfilename"] + [f"{folder}\t{fname}" for folder, fname in rows]
    fs.write_atomic_text(tsv_path, "\n".join(lines) + "\n")
    logging_store.append_log("roms", "INFO", f"Generated inventory '{tsv_path}' ({len(rows)} entries)")
    return {"path": str(tsv_path), "filename": tsv_path.name, "count": len(rows)}


# ---------- ROM Projection Pipeline Helpers ----------

def _index_rom_collections(
    rom_items: list[dict], collections: list[dict]
) -> tuple[dict[int, set[str]], dict[str, set[str]], dict[tuple[str, str], dict], dict[tuple[str, str], dict]]:
    """Build fast lookup tables linking RomM IDs and arcade `.zip` filenames to collection refs."""
    rom_colls: dict[int, set[str]] = {}
    for col in collections:
        for rid in col.get("rom_ids", set()):
            rom_colls.setdefault(rid, set()).add(col["ref"])

    # Index arcade ROMs by filename so collections can optionally propagate across FBNeo/FBA/MAME
    arcade_name_colls: dict[str, set[str]] = {}
    arcade_rom_by_path: dict[tuple[str, str], dict] = {}
    arcade_rom_by_plat_name: dict[tuple[str, str], dict] = {}
    for r in rom_items:
        pslug = r.get("platform_slug") or ""
        if pslug in config.ARCADE_PLATFORMS_SET:
            fname = r.get("fs_name") or ""
            if fname:
                arcade_name_colls.setdefault(fname, set()).update(rom_colls.get(r["id"], set()))
                arcade_rom_by_path[(catalog.norm_fs_rel(r.get("fs_path") or ""), fname)] = r
                arcade_rom_by_plat_name[(pslug, fname)] = r

    return rom_colls, arcade_name_colls, arcade_rom_by_path, arcade_rom_by_plat_name


def _plan_standard_roms(
    rom_items: list[dict],
    plat_cfg: dict,
    blocks: list[dict],
    mapping: dict[str, str],
    rom_colls: dict[int, set[str]],
    protected_patterns: list[str],
    md_cfg: tuple[str, str, bool],
    desired: dict[str, dict],
) -> tuple[list[str], set[str], list[str], list[str]]:
    """Evaluate Step A + Step B (DNF) for non-arcade platforms and populate `desired` with hardlinks/.m3u."""
    multidisc_mode, multidisc_subdir, multidisc_suffix = md_cfg
    missing_on_disk: list[str] = []
    unmapped_platforms: set[str] = set()
    collisions: list[str] = []
    protected_skipped: list[str] = []

    for r in rom_items:
        pslug = r.get("platform_slug") or ""
        if not pslug or pslug in config.ARCADE_PLATFORMS_SET:
            continue
        in_a = catalog.platform_in_step_a(pslug, plat_cfg)
        if not evaluate_dnf(in_a, rom_colls.get(r["id"], set()), blocks):
            continue
        target_sys = mapping.get(pslug)
        if not target_sys:
            unmapped_platforms.add(pslug)
            continue
        if mappings.is_user_protected_dir(target_sys, protected_patterns):
            protected_skipped.append(f"{target_sys}/{r.get('fs_name', '')} (protected folder)")
            continue
        src = catalog.rom_disk_path(r)
        if not src.exists():
            missing_on_disk.append(f"{pslug}/{r.get('fs_name')} ({src})")
            continue
        if src.is_dir():
            add_directory_rom_to_plan(src, target_sys, multidisc_mode, multidisc_subdir, multidisc_suffix, desired)
        else:
            rel = f"{target_sys}/{src.name}"
            if rel in desired:
                collisions.append(f"Collision on {rel} ({src})")
            else:
                desired[rel] = {"kind": "hardlink", "src": src}

    return missing_on_disk, unmapped_platforms, collisions, protected_skipped


def _plan_arcade_roms(
    preset: dict,
    plat_cfg: dict,
    blocks: list[dict],
    mapping: dict[str, str],
    arcade_cfg: dict,
    rom_indexes: tuple[dict[int, set[str]], dict[str, set[str]], dict[tuple[str, str], dict], dict[tuple[str, str], dict]],
    protected_patterns: list[str],
    desired: dict[str, dict],
    warnings: list[str],
) -> tuple[list[str], list[str], list[str]]:
    """Evaluate Step C arcade sources, resolve homonym priority/overrides, and populate `desired`."""
    rom_colls, arcade_name_colls, arcade_rom_by_path, arcade_rom_by_plat_name = rom_indexes
    propagate_colls = bool(arcade_cfg.get("propagate_collections_by_filename", True))
    homonym_overrides: dict[str, str] = arcade_cfg.get("homonym_overrides", {})
    arc_plat_cfgs: dict[str, dict] = arcade_cfg.get("platforms", {})
    has_force_blocks = any(b.get("scope") == "all" and b.get("conditions") for b in blocks)

    all_discovered = catalog.discover_arcade_sources()
    discovered_sources = {s["id"]: s for s in all_discovered}
    sources_by_plat: dict[str, list[str]] = {}
    for s in all_discovered:
        sources_by_plat.setdefault(s["platform_slug"], []).append(s["id"])

    deduped_homonyms: list[str] = []
    collisions: list[str] = []
    protected_skipped: list[str] = []

    for pslug in config.ARCADE_PLATFORMS:
        in_a = catalog.platform_in_step_a(pslug, plat_cfg)
        if not in_a and not has_force_blocks:
            continue

        pcfg = arc_plat_cfgs.get(pslug)
        if pcfg is not None:
            source_ids = list(pcfg.get("sources") or [])
            if not source_ids:
                if in_a and sources_by_plat.get(pslug):
                    warnings.append(f"Platform '{pslug}' is selected in Step A, but no source is checked in Step C.")
                continue
        else:
            source_ids = list(sources_by_plat.get(pslug, []))
            if not source_ids:
                continue

        dedupe = bool(pcfg.get("dedupe_homonyms", True)) if pcfg else True
        forced_dir = (pcfg.get("target_dir") or "").strip("/") if pcfg else ""
        per_dirs = (pcfg.get("per_source_dirs") or {}) if pcfg else {}

        # Collect candidate romsets in source-priority order before applying homonym deduplication
        candidates_by_file: dict[str, list[tuple[str, Path, dict]]] = {}
        for sid in source_ids:
            smeta = discovered_sources.get(sid)
            if not smeta:
                warnings.append(f"Arcade source not found on disk: {sid}")
                continue
            sroot = Path(smeta["path"])
            if not sroot.is_dir():
                continue
            for f in sorted(sroot.iterdir()):
                if not f.is_file() or fs.is_junk_file(f):
                    continue
                fname = f.name
                r_obj = (
                    arcade_rom_by_path.get((smeta["romm_fs_rel"], fname))
                    or arcade_rom_by_plat_name.get((pslug, fname))
                )
                if r_obj is not None:
                    colls = set(rom_colls.get(r_obj["id"], set()))
                    if propagate_colls:
                        colls.update(arcade_name_colls.get(fname, set()))
                else:
                    colls = arcade_name_colls.get(fname, set()) if propagate_colls else set()
                if not evaluate_dnf(in_a, colls, blocks):
                    continue
                candidates_by_file.setdefault(fname, []).append((sid, f, smeta))

        for fname, entries in sorted(candidates_by_file.items(), key=lambda x: x[0].lower()):
            chosen = entries
            if len(entries) > 1:
                override_sid = homonym_overrides.get(fname)
                if override_sid and any(e[0] == override_sid for e in entries):
                    chosen = [e for e in entries if e[0] == override_sid][:1]
                    dropped = [e[0] for e in entries if e[0] != override_sid]
                    deduped_homonyms.append(f"{fname}: forced {override_sid} (ignored {', '.join(dropped)})")
                elif dedupe:
                    chosen = entries[:1]
                    dropped = [e[0] for e in entries[1:]]
                    deduped_homonyms.append(f"{fname}: kept {entries[0][0]} (ignored {', '.join(dropped)})")

            for sid, fpath, _ in chosen:
                tdir = (
                    per_dirs.get(sid)
                    or forced_dir
                    or default_arcade_target_dir(pslug, sid, preset["os_mapping"], mapping)
                )
                if mappings.is_user_protected_dir(tdir, protected_patterns):
                    protected_skipped.append(f"{tdir}/{fname} (protected folder)")
                    continue
                rel = f"{tdir}/{fname}"
                if rel in desired:
                    collisions.append(f"Arcade collision on {rel} ({sid})")
                else:
                    desired[rel] = {"kind": "hardlink", "src": fpath}

    return deduped_homonyms, collisions, protected_skipped


def _load_rom_manifest(manifest_path: Path, warnings: list[str]) -> set[str]:
    """Load the set of previously managed relative paths from `.retrobridge-manifest.json`."""
    if not manifest_path.is_file():
        return set()
    try:
        mdata = json.loads(manifest_path.read_text(encoding="utf-8"))
        return set(mdata.get("files", []))
    except Exception as exc:
        warnings.append(f"Unreadable manifest ({manifest_path}): {exc}")
        return set()


def _diff_roms_against_disk(
    desired: dict[str, dict],
    target_dir: Path,
    prev_managed: set[str],
    protected_patterns: list[str],
    prune_unmanaged: bool,
) -> tuple[list[str], list[str], list[str], list[str], list[str], list[str], set[str]]:
    """Compare desired ROM hardlinks/.m3u against `target_dir` and classify adds, updates, deletes, and unmanaged files."""
    adds: list[str] = []
    updates: list[str] = []
    unchanged: list[str] = []
    protected_skipped: list[str] = []

    for rel, spec in sorted(desired.items()):
        dst = target_dir / rel
        if spec["kind"] == "hardlink":
            if not dst.exists():
                adds.append(rel)
            elif fs.same_inode(spec["src"], dst):
                unchanged.append(rel)
            else:
                updates.append(rel)
        else:
            if not dst.exists():
                adds.append(rel)
            else:
                try:
                    if dst.read_bytes() == spec["content"]:
                        unchanged.append(rel)
                    else:
                        updates.append(rel)
                except OSError:
                    updates.append(rel)

    # Schedule removal of previously managed files that are no longer desired (skipping protected packs)
    deletes: list[str] = []
    for rel in sorted(prev_managed - set(desired.keys())):
        if mappings.path_hits_protected_dir(rel, protected_patterns):
            protected_skipped.append(f"{rel} (kept by protected-dirs)")
            continue
        if (target_dir / rel).exists() or (target_dir / rel).is_symlink():
            deletes.append(rel)

    unmanaged_files: list[str] = []
    managed_sys_dirs = {Path(rel).parts[0] for rel in desired} | {Path(rel).parts[0] for rel in prev_managed}
    managed_sys_dirs = {d for d in managed_sys_dirs if not mappings.is_user_protected_dir(d, protected_patterns)}

    if target_dir.is_dir():
        for sys_name in sorted(managed_sys_dirs):
            sdir = target_dir / sys_name
            if not sdir.is_dir():
                continue
            for existing in sorted(sdir.rglob("*")):
                if not existing.is_file() and not existing.is_symlink():
                    continue
                rel = existing.relative_to(target_dir).as_posix()
                if (
                    existing.name in config.PROTECTED_NAMES
                    or any(p in config.PROTECTED_DIRS for p in Path(rel).parts)
                    or mappings.path_hits_protected_dir(rel, protected_patterns)
                ):
                    continue
                if rel in desired or rel in prev_managed:
                    continue
                (deletes if prune_unmanaged else unmanaged_files).append(rel)

    return adds, updates, unchanged, deletes, unmanaged_files, protected_skipped, managed_sys_dirs


def _apply_rom_changes(
    desired: dict[str, dict],
    target_dir: Path,
    adds: list[str],
    updates: list[str],
    deletes: list[str],
    managed_sys_dirs: set[str],
    p_diff_end: int,
    progress_cb: Callable | None,
    lang: str,
    cancel_check: Callable[[], bool] | None,
) -> tuple[list[str], bool]:
    """Write zero-copy hardlinks and `.m3u` playlists, unlink obsolete files, and prune empty system dirs."""
    errors: list[str] = []
    cancelled = False
    target_dir.mkdir(parents=True, exist_ok=True)

    write_list = adds + updates
    total_ops = len(write_list) + len(deletes)
    done_ops = 0
    step_every = max(1, total_ops // 40)
    fs.emit_progress(progress_cb, p_diff_end, i18n.t(lang, "rom_applying_init", total=total_ops))

    for rel in write_list:
        if cancel_check and cancel_check():
            cancelled = True
            break
        spec = desired[rel]
        dst = target_dir / rel
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists() or dst.is_symlink():
                dst.unlink()
            if spec["kind"] == "hardlink":
                os.link(spec["src"], dst)
            elif spec["kind"] == "m3u":
                dst.write_bytes(spec["content"])
        except Exception as exc:
            errors.append(f"Write {rel}: {exc}")
        done_ops += 1
        if done_ops == total_ops or (done_ops % step_every == 0):
            pct = p_diff_end + int((done_ops / max(1, total_ops)) * (93 - p_diff_end))
            fs.emit_progress(progress_cb, pct, i18n.t(lang, "rom_writing_links", done=done_ops, total=total_ops))

    for rel in deletes:
        if cancel_check and cancel_check():
            cancelled = True
            break
        dst = target_dir / rel
        try:
            if dst.exists() or dst.is_symlink():
                dst.unlink()
        except Exception as exc:
            errors.append(f"Delete {rel}: {exc}")
        done_ops += 1
        if done_ops == total_ops or (done_ops % step_every == 0):
            pct = p_diff_end + int((done_ops / max(1, total_ops)) * (93 - p_diff_end))
            fs.emit_progress(progress_cb, pct, i18n.t(lang, "rom_cleaning", done=done_ops, total=total_ops))

    fs.prune_empty_dirs(target_dir, subdirs=managed_sys_dirs)
    return errors, cancelled


# ---------- Public ROM Projection Orchestrator ----------

def project_rom_preset(
    preset: dict,
    apply: bool = False,
    progress_cb: Callable | None = None,
    lang: str = "en",
    cancel_check: Callable[[], bool] | None = None,
) -> dict:
    """Compute and optionally apply (hardlinks + `.m3u` + manifest + TSV) a ROM projection preset."""
    l = i18n.norm_lang(lang)
    # Fail fast before querying RomM if zero-copy os.link() cannot work between Master and Projections
    fs.ensure_rom_hardlinks_ready()
    target_dir = config.resolve_rom_target_dir(preset["target_subdir"])

    with fs.target_lock(target_dir, f"ROM {'APPLY' if apply else 'DRY-RUN'} ({preset['id']})"):
        fs.emit_progress(progress_cb, 3, i18n.t(l, "rom_connecting"))

        mapping = mappings.load_mapping_tsv(preset["os_mapping"])
        plat_cfg = preset["platforms"]
        blocks = preset["collection_blocks"]
        arcade_cfg = preset["arcade"]
        multidisc_mode = preset["multidisc_mode"]
        multidisc_subdir = preset.get("multidisc_subdir", ".MULTI")
        multidisc_suffix = bool(preset.get("multidisc_subdir_m3u_suffix", True))
        excluded_prot_sections = preset.get("excluded_protection_sections") or []
        protected_patterns = mappings.load_protected_dir_patterns(excluded_sections=excluded_prot_sections)

        p_roms_end = 25 if apply else 35
        p_cols_end = 40 if apply else 55
        p_plan_end = 55 if apply else 80
        p_diff_end = 65 if apply else 96

        def _on_rom_page(loaded: int, total: int | None) -> None:
            """Map paginated RomM ROM fetches onto the initial progress band."""
            if total and total > 0:
                pct = 5 + int((min(loaded, total) / total) * (p_roms_end - 5))
                msg = i18n.t(l, "rom_reading_total", loaded=loaded, total=total)
            else:
                pct = min(p_roms_end - 2, 10)
                msg = i18n.t(l, "rom_reading", loaded=loaded)
            fs.emit_progress(progress_cb, pct, msg)

        def _on_coll(idx: int, total: int, name: str) -> None:
            """Map RomM collection membership fetches onto the second progress band."""
            frac = idx / max(1, total)
            pct = p_roms_end + int(frac * (p_cols_end - p_roms_end))
            fs.emit_progress(progress_cb, pct, i18n.t(l, "rom_reading_coll_item", idx=idx, total=total, name=name))

        # Stage 1: Fetch catalog + collections from RomM and build lookup indexes
        rom_items = romm_client.fetch_all_roms(progress_cb=_on_rom_page)
        fs.emit_progress(progress_cb, p_roms_end, i18n.t(l, "rom_reading_colls"))
        collections, warnings = romm_client.fetch_collections(with_rom_ids=True, progress_cb=_on_coll)
        fs.emit_progress(progress_cb, p_cols_end, i18n.t(l, "rom_computing_plan", count=len(rom_items)))
        rom_indexes = _index_rom_collections(rom_items, collections)

        # Stage 2: Build the desired target tree (standard consoles + arcade sources)
        desired: dict[str, dict] = {}
        missing_on_disk, unmapped_platforms, std_collisions, std_protected = _plan_standard_roms(
            rom_items, plat_cfg, blocks, mapping, rom_indexes[0], protected_patterns,
            (multidisc_mode, multidisc_subdir, multidisc_suffix), desired,
        )
        deduped_homonyms, arc_collisions, arc_protected = _plan_arcade_roms(
            preset, plat_cfg, blocks, mapping, arcade_cfg, rom_indexes, protected_patterns, desired, warnings,
        )
        collisions = std_collisions + arc_collisions
        protected_skipped = std_protected + arc_protected

        # Stage 3: Diff desired plan against on-disk projection and manifest
        fs.emit_progress(progress_cb, p_plan_end, i18n.t(l, "rom_comparing", count=len(desired)))
        manifest_path = target_dir / config.ROM_MANIFEST_NAME
        prev_managed = _load_rom_manifest(manifest_path, warnings)
        adds, updates, unchanged, deletes, unmanaged_files, diff_protected, managed_sys_dirs = _diff_roms_against_disk(
            desired, target_dir, prev_managed, protected_patterns, bool(preset.get("prune_unmanaged_roms", False))
        )
        protected_skipped.extend(diff_protected)

        # Stage 4: Apply filesystem operations and persist manifest + <Target>.tsv when apply=True
        cancelled = bool(cancel_check and cancel_check())
        errors: list[str] = []
        inventory_info = None
        if apply and not cancelled:
            errors, cancelled = _apply_rom_changes(
                desired, target_dir, adds, updates, deletes, managed_sys_dirs, p_diff_end, progress_cb, l, cancel_check
            )
            if not errors and not cancelled:
                payload = {
                    "kind": "rom",
                    "preset_id": preset["id"],
                    "preset_name": preset.get("name"),
                    "os_mapping": preset["os_mapping"],
                    "multidisc_mode": multidisc_mode,
                    "multidisc_subdir": multidisc_subdir,
                    "files": sorted(desired.keys()),
                }
                fs.write_atomic_text(manifest_path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
                fs.emit_progress(progress_cb, 95, i18n.t(l, "rom_inventory", name=target_dir.name))
                try:
                    inventory_info = write_rom_inventory_tsv(target_dir)
                except Exception as exc:
                    warnings.append(f"Inventory TSV export failed: {exc}")

        fs.emit_progress(progress_cb, 100, i18n.t(l, "done"))
        mode_str = "CANCELLED" if cancelled else ("APPLY" if apply else "DRY-RUN")
        logging_store.append_log(
            "roms",
            "ERROR" if errors else "INFO",
            f"[{mode_str}] preset='{preset['id']}' target='{target_dir}' total={len(desired)} "
            f"+{len(adds)} ~{len(updates)} -{len(deletes)} ={len(unchanged)} errors={len(errors)}",
        )

        return {
            "mode": mode_str,
            "cancelled": cancelled,
            "kind": "rom",
            "preset_id": preset["id"],
            "preset_name": preset.get("name"),
            "target_dir": str(target_dir),
            "summary": {
                "total_desired": len(desired),
                "adds": len(adds),
                "updates": len(updates),
                "deletes": len(deletes),
                "unchanged": len(unchanged),
                "unmanaged": len(unmanaged_files),
                "deduped_homonyms": len(deduped_homonyms),
                "collisions": len(collisions),
                "protected_skipped": len(protected_skipped),
                "errors": len(errors),
            },
            "adds": adds,
            "updates": updates,
            "deletes": deletes,
            "unmanaged_files": unmanaged_files,
            "deduped_homonyms": deduped_homonyms,
            "collisions": collisions,
            "protected_skipped": protected_skipped,
            "protected_patterns": protected_patterns,
            "excluded_protection_sections": excluded_prot_sections,
            "unmapped_platforms": sorted(unmapped_platforms),
            "missing_on_disk": missing_on_disk,
            "inventory_tsv": inventory_info,
            "warnings": warnings,
            "errors": errors,
        }


def format_report_text(rep: dict, max_items: int = 80, lang: str = "en") -> str:
    """Format a ROM or BIOS projection report into a human-readable localized text summary."""
    l = i18n.norm_lang(lang)
    s = rep["summary"]
    tag = "BIOS" if rep.get("kind") == "bios" else "ROMS"
    lines = [
        f"=== [{rep['mode']} {tag}] {rep.get('preset_name') or rep['preset_id']} ({rep['preset_id']}) ===",
        f"{i18n.t(l, 'rep_target')} : {rep['target_dir']}",
        f"{i18n.t(l, 'rep_files')} : {s['total_desired']} {i18n.t(l, 'rep_targeted')} | "
        f"+{s['adds']} add  ~{s['updates']} upd  -{s['deletes']} del | ={s['unchanged']} {i18n.t(l, 'rep_unchanged')}",
    ]
    if s.get("unmanaged"):
        lines.append(
            i18n.t(l, "rep_unmanaged_hint", count=s["unmanaged"])
        )
    if s.get("deduped_homonyms"):
        lines.append(f"Arcade homonyms deduplicated: {s['deduped_homonyms']}")
    if s.get("collisions"):
        lines.append(f"WARNING — Collisions: {s['collisions']}")
    if rep.get("unmapped_platforms"):
        lines.append(f"Unmapped platforms: {', '.join(rep['unmapped_platforms'])}")
    if rep.get("missing_on_disk"):
        lines.append(f"ROMs missing on disk: {len(rep['missing_on_disk'])}")
    if s.get("protected_skipped"):
        lines.append(f"Protected folders preserved (/data/protected-dirs): {s['protected_skipped']}")
    if s.get("excluded_by_mapping"):
        lines.append(f"{i18n.t(l, 'rep_sec_excluded_mapping')}: {s['excluded_by_mapping']}")
    inv = rep.get("inventory_tsv")
    if inv:
        lbl_inv = i18n.t(l, "rep_inventory_tsv")
        lines.append(f"{lbl_inv}: {inv['path']} ({inv['count']} entries)")
    excl_sec = rep.get("excluded_protection_sections") or []
    if excl_sec:
        lbl_excl = i18n.t(l, "rep_excluded_packs")
        lines.append(f"{lbl_excl}: {', '.join(f'[{x}]' for x in excl_sec)}")
    if rep.get("warnings"):
        for w in rep["warnings"]:
            lines.append(f"WARNING: {w}")
    if rep.get("errors"):
        for e in rep["errors"]:
            lines.append(f"ERROR: {e}")

    sections = [
        (i18n.t(l, "rep_sec_adds"), rep.get("adds", [])),
        (i18n.t(l, "rep_sec_updates"), rep.get("updates", [])),
        (i18n.t(l, "rep_sec_deletes"), rep.get("deletes", [])),
        (i18n.t(l, "rep_sec_protected"), rep.get("protected_skipped", [])),
        (i18n.t(l, "rep_sec_excluded_mapping"), rep.get("excluded_by_mapping", [])),
        (i18n.t(l, "rep_sec_unmanaged"), rep.get("unmanaged_files", [])),
        (i18n.t(l, "rep_sec_homonyms"), rep.get("deduped_homonyms", [])),
        (i18n.t(l, "rep_sec_collisions"), rep.get("collisions", [])),
        (i18n.t(l, "rep_sec_missing"), rep.get("missing_on_disk", [])),
    ]
    for title, items in sections:
        if not items:
            continue
        lines.append(f"\n--- {title} ({len(items)}) ---")
        for it in items[:max_items]:
            lines.append(f"  {it}")
        if len(items) > max_items:
            lines.append(f"  ... (+{len(items) - max_items})")
    return "\n".join(lines)


def main() -> None:
    """Run a ROM projection preset directly from the command line."""
    parser = argparse.ArgumentParser(description="RetroBridge CLI: ROM projection (hardlinks + .m3u).")
    parser.add_argument("preset_id", help="ROM preset ID (e.g. project-rom-my-handheld)")
    parser.add_argument("--apply", action="store_true", help="Apply changes on disk (default: dry-run)")
    parser.add_argument("--all", action="store_true", help="Print every file line without truncation")
    parser.add_argument("--lang", default="en", choices=["en", "es", "fr"], help="Report language")
    args = parser.parse_args()

    config.validate_startup_config()
    mappings.ensure_mappings_seeded()
    preset = presets.load_preset(args.preset_id, kind="rom")
    rep = project_rom_preset(preset, apply=args.apply, lang=args.lang)
    print(format_report_text(rep, max_items=999999 if args.all else 80, lang=args.lang))
    if rep.get("errors"):
        sys.exit(1)


if __name__ == "__main__":
    main()
