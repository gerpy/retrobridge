#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""
RetroBridge Script — BIOS Projection Engine (RomM API -> MD5-Verified Copies & TSV)

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
Description      : Projects firmware files for a target console by downloading them from
                   RomM's REST API into BIOS/Projections/<Target> as MD5-verified copies
                   (never hardlinked, leaving BIOS/Master untouched). Supports OS subfolder
                   routing, per-file renames, exclusions ('-'), fast (size, mtime, md5)
                   manifest caching, and <Target>.tsv inventory export.
"""

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

_APP_DIR = str(Path(__file__).resolve().parent.parent)
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)
from typing import Callable

from core import catalog, config, fs, i18n, logging_store, mappings, presets, romm_client


# ---------- Preset Normalization & Validation ----------

def normalize_bios_preset(data: dict) -> dict:
    """Normalize a raw BIOS preset dict into the canonical v1 schema with safe defaults."""
    if "platforms" in data and isinstance(data.get("platforms"), dict):
        plat_cfg = data["platforms"]
        mode = "all_except" if plat_cfg.get("mode") == "all_except" else "include_only"
        selected = sorted({str(x).strip() for x in plat_cfg.get("selected", []) if str(x).strip()})
    else:
        mode, selected = "include_only", []

    raw_map = (data.get("os_mapping") or "").strip()
    os_mapping = Path(raw_map).name if raw_map else ""
    return {
        "schema_version": 1,
        "kind": "bios",
        "id": data.get("id", ""),
        "name": (data.get("name") or data.get("id") or "").strip(),
        "os_mapping": os_mapping,
        "target_subdir": (data.get("target_subdir") or "").strip().strip("/"),
        "prune_unmanaged": bool(data.get("prune_unmanaged", False)),
        "platforms": {"mode": mode, "selected": selected},
    }


def validate_bios_preset_for_save(data: dict) -> dict:
    """Validate target directory confinement and optional BIOS mapping before saving a preset."""
    config.resolve_bios_target_dir(data.get("target_subdir", ""))
    os_mapping = (data.get("os_mapping") or "").strip()
    if os_mapping:
        mp = mappings.resolve_mapping_path(os_mapping)
        if mappings.infer_mapping_kind(mp.name) != "bios":
            raise ValueError(f"Mapping {mp.name} is not a BIOS mapping (bios-*.tsv).")
        os_mapping = mp.name
    return normalize_bios_preset({**data, "os_mapping": os_mapping})


presets.register_preset_kind("bios", normalize_bios_preset, validate_bios_preset_for_save)


# ---------- BIOS Inventory Export (<Target>.tsv) ----------

def bios_inventory_tsv_path(target_dir: Path) -> Path:
    """Return the sibling `<Target>.tsv` inventory path written beside the BIOS projection folder."""
    return target_dir.parent / f"{target_dir.name}.tsv"


def build_bios_inventory_rows(
    target_dir: Path, file_meta: dict[str, dict] | None = None
) -> list[tuple[str, str]]:
    """Scan a projected BIOS tree and return sorted `(relative_path, md5)` rows, reusing cached hashes."""
    if not target_dir.is_dir():
        return []

    meta_map = file_meta or {}
    rows: list[tuple[str, str]] = []

    for root, dirs, files in os.walk(target_dir):
        root_p = Path(root)
        # Skip hidden folders and system/protected directories
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in config.PROTECTED_DIRS)
        for fn in sorted(files):
            fp = root_p / fn
            if fs.is_junk_file(fp) or fn in config.PROTECTED_NAMES or fn.startswith("."):
                continue
            rel = fp.relative_to(target_dir).as_posix()
            try:
                st = fp.stat()
            except OSError:
                continue
            # Reuse cached MD5 when size and nanosecond mtime still match to avoid re-hashing
            cached = meta_map.get(rel)
            if (
                isinstance(cached, dict)
                and cached.get("size") == st.st_size
                and cached.get("mtime_ns") == st.st_mtime_ns
                and (cached.get("md5") or "").strip()
            ):
                md5_hex = str(cached["md5"]).strip().lower()
            else:
                try:
                    md5_hex = fs.file_md5(fp)
                except OSError:
                    continue
            rows.append((rel, md5_hex))

    rows.sort(key=lambda x: x[0].lower())
    return rows


def write_bios_inventory_tsv(
    target_dir: Path, file_meta: dict[str, dict] | None = None
) -> dict:
    """Atomically write `<Target>.tsv` (`file\\tmd5`) beside `target_dir` and return summary metadata."""
    rows = build_bios_inventory_rows(target_dir, file_meta=file_meta)
    tsv_path = bios_inventory_tsv_path(target_dir)
    lines = ["file\tmd5"] + [f"{rel}\t{md5_hex}" for rel, md5_hex in rows]
    fs.write_atomic_text(tsv_path, "\n".join(lines) + "\n")
    logging_store.append_log("bios", "INFO", f"Generated BIOS inventory '{tsv_path}' ({len(rows)} entries)")
    return {"path": str(tsv_path), "filename": tsv_path.name, "count": len(rows)}


# ---------- Mapping Resolution & Projection Pipeline Stages ----------

def resolve_bios_target_path(matched_key: str, target: str, filename: str) -> str | None:
    """Resolve a BIOS mapping rule into a relative output path, or None when excluded (`-`).

    For file-specific keys (`slug/filename`), supports:
      - `-`               : exclude this firmware on the target OS
      - `.`               : place at BIOS root keeping the original filename
      - `./newname.ext`   : place at BIOS root with a renamed filename
      - `sub/newname.ext` : place inside a subfolder with a renamed filename (leaf has extension)
      - `sub` / `sub/dir` : place inside a subfolder keeping the original filename
    """
    t = (target or ".").strip()
    if t == "-":
        return None
    if t in ("", "."):
        return filename
    is_file_key = "/" in matched_key
    if is_file_key and t.startswith("./"):
        return t[2:].strip("/")
    clean = t.strip("/")
    if is_file_key and "." in Path(clean).name:
        return clean
    return f"{clean}/{filename}"


def _build_desired_bios_plan(
    firmwares: list[dict],
    plat_cfg: dict,
    os_mapping: str,
    mapping: dict[str, str],
) -> tuple[dict[str, dict], list[str], list[str], set[str]]:
    """Filter RomM firmwares by platform and resolve target paths, collisions, and exclusions."""
    desired: dict[str, dict] = {}
    collisions: list[str] = []
    excluded_by_mapping: list[str] = []
    unmapped_platforms: set[str] = set()

    for fw in firmwares:
        pslug = fw.get("platform_slug") or ""
        if not pslug or not catalog.platform_in_step_a(pslug, plat_cfg):
            continue
        fn = (fw.get("file_name") or "").strip()
        if not fn:
            continue

        # File-specific rules ('slug/file') take precedence over platform-wide rules ('slug')
        if os_mapping:
            file_key = f"{pslug}/{fn}"
            if file_key in mapping:
                matched_key, target = file_key, mapping[file_key]
            elif pslug in mapping:
                matched_key, target = pslug, mapping[pslug]
            else:
                unmapped_platforms.add(pslug)
                matched_key, target = pslug, "."
        else:
            matched_key, target = pslug, "."

        rel = resolve_bios_target_path(matched_key, target, fn)
        if rel is None:
            excluded_by_mapping.append(f"{pslug}/{fn}")
            continue
        if rel in desired:
            collisions.append(f"BIOS collision on {rel} ({pslug}/{fn})")
        else:
            desired[rel] = fw

    return desired, collisions, excluded_by_mapping, unmapped_platforms


def _load_bios_manifest(manifest_path: Path, warnings: list[str]) -> tuple[set[str], dict[str, dict]]:
    """Load the previously managed BIOS file set and `(size, mtime_ns, md5)` cache from disk."""
    if not manifest_path.is_file():
        return set(), {}
    try:
        mdata = json.loads(manifest_path.read_text(encoding="utf-8"))
        prev_managed = set(mdata.get("files", []))
        prev_meta = mdata["file_meta"] if isinstance(mdata.get("file_meta"), dict) else {}
        return prev_managed, prev_meta
    except Exception as exc:
        warnings.append(f"Unreadable BIOS manifest ({manifest_path}): {exc}")
        return set(), {}


def _classify_existing_bios_files(
    desired: dict[str, dict],
    target_dir: Path,
    prev_meta: dict[str, dict],
    progress_cb: Callable | None,
    lang: str,
    apply: bool,
) -> tuple[list[str], list[str], list[str], dict[str, dict], int, int]:
    """Compare desired BIOS entries against disk using fast manifest cache hits before MD5 hashing."""
    adds: list[str] = []
    updates: list[str] = []
    unchanged: list[str] = []
    new_meta: dict[str, dict] = {}
    cached_hits = 0
    hashed_checks = 0

    p_start = 15 if apply else 20
    p_end = 40 if apply else 92
    desired_items = sorted(desired.items())
    total = len(desired_items)
    fs.emit_progress(progress_cb, p_start, i18n.t(lang, "bios_checking_init", total=total))

    for idx, (rel, fw) in enumerate(desired_items, start=1):
        if idx == total or (idx % max(1, total // 20) == 0):
            pct = p_start + int((idx / max(1, total)) * (p_end - p_start))
            fs.emit_progress(progress_cb, pct, i18n.t(lang, "bios_checking", idx=idx, total=total))

        dst = target_dir / rel
        if not (dst.exists() and dst.is_file()):
            adds.append(rel)
            continue

        expected_size = fw.get("file_size_bytes")
        expected_md5 = (fw.get("md5_hash") or "").strip().lower()
        try:
            st = dst.stat()
            # Size mismatch immediately triggers re-download without hashing
            if expected_size is not None and st.st_size != int(expected_size):
                updates.append(rel)
                continue

            cached = prev_meta.get(rel)
            # Fast path: reuse cached MD5 when size, mtime_ns, and expected hash all match
            if (
                expected_md5
                and isinstance(cached, dict)
                and cached.get("size") == st.st_size
                and cached.get("mtime_ns") == st.st_mtime_ns
                and (cached.get("md5") or "").lower() == expected_md5
            ):
                unchanged.append(rel)
                new_meta[rel] = cached
                cached_hits += 1
            elif expected_md5:
                hashed_checks += 1
                actual_md5 = fs.file_md5(dst)
                if actual_md5 != expected_md5:
                    updates.append(rel)
                else:
                    unchanged.append(rel)
                    new_meta[rel] = {"size": st.st_size, "mtime_ns": st.st_mtime_ns, "md5": actual_md5}
            else:
                unchanged.append(rel)
                new_meta[rel] = {"size": st.st_size, "mtime_ns": st.st_mtime_ns, "md5": ""}
        except OSError:
            updates.append(rel)

    return adds, updates, unchanged, new_meta, cached_hits, hashed_checks


def _find_bios_deletes_and_unmanaged(
    desired: dict[str, dict],
    target_dir: Path,
    prev_managed: set[str],
    prune_unmanaged: bool,
) -> tuple[list[str], list[str]]:
    """Identify obsolete managed BIOS files to delete and any unmanaged files present in `target_dir`."""
    deletes = [
        rel
        for rel in sorted(prev_managed - set(desired.keys()))
        if (target_dir / rel).exists() or (target_dir / rel).is_symlink()
    ]
    unmanaged_files: list[str] = []

    if target_dir.is_dir():
        for existing in sorted(target_dir.rglob("*")):
            if not existing.is_file() and not existing.is_symlink():
                continue
            rel = existing.relative_to(target_dir).as_posix()
            if existing.name in config.PROTECTED_NAMES or any(p in config.PROTECTED_DIRS for p in Path(rel).parts):
                continue
            if rel in desired or rel in prev_managed:
                continue
            (deletes if prune_unmanaged else unmanaged_files).append(rel)

    return deletes, unmanaged_files


def _apply_bios_changes(
    desired: dict[str, dict],
    target_dir: Path,
    adds: list[str],
    updates: list[str],
    deletes: list[str],
    new_meta: dict[str, dict],
    progress_cb: Callable | None,
    lang: str,
    cancel_check: Callable[[], bool] | None,
) -> tuple[list[str], bool]:
    """Download new/changed firmwares from RomM (with MD5 verification), remove obsolete files, and prune empty dirs."""
    errors: list[str] = []
    cancelled = False
    target_dir.mkdir(parents=True, exist_ok=True)

    dl_list = adds + updates
    total_dl = len(dl_list)
    for idx, rel in enumerate(dl_list, start=1):
        if cancel_check and cancel_check():
            cancelled = True
            break
        pct = 40 + int(((idx - 1) / max(1, total_dl)) * 50)
        fs.emit_progress(
            progress_cb,
            pct,
            i18n.t(lang, "bios_downloading", idx=idx, total=total_dl, filename=Path(rel).name),
        )
        fw = desired[rel]
        dst = target_dir / rel
        try:
            raw = romm_client.download_firmware_bytes(fw)
            expected_md5 = (fw.get("md5_hash") or "").strip().lower()
            actual_md5 = hashlib.md5(raw).hexdigest()
            if expected_md5 and actual_md5 != expected_md5:
                raise ValueError(f"MD5 mismatch ({actual_md5} != {expected_md5})")
            fs.write_atomic_bytes(dst, raw)
            st_new = dst.stat()
            new_meta[rel] = {"size": st_new.st_size, "mtime_ns": st_new.st_mtime_ns, "md5": actual_md5}
        except Exception as exc:
            errors.append(f"Download/write {rel}: {exc}")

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

    fs.prune_empty_dirs(target_dir)
    return errors, cancelled


# ---------- Public BIOS Projection Orchestrator ----------

def project_bios_preset(
    preset: dict,
    apply: bool = False,
    progress_cb: Callable | None = None,
    lang: str = "en",
    cancel_check: Callable[[], bool] | None = None,
) -> dict:
    """Compute and optionally apply a BIOS projection preset (API downloads + MD5 checks + manifest + TSV)."""
    l = i18n.norm_lang(lang)
    target_dir = config.resolve_bios_target_dir(preset["target_subdir"])

    with fs.target_lock(target_dir, f"BIOS {'APPLY' if apply else 'DRY-RUN'} ({preset['id']})"):
        # Stage 1: Fetch firmware catalog from RomM and resolve target OS paths
        fs.emit_progress(progress_cb, 5, i18n.t(l, "bios_reading"))
        os_mapping = (preset.get("os_mapping") or "").strip()
        mapping = mappings.load_mapping_tsv(os_mapping) if os_mapping else {}
        platforms = romm_client.fetch_platforms()
        firmwares = romm_client.fetch_firmwares(platforms)

        desired, collisions, excluded_by_mapping, unmapped_platforms = _build_desired_bios_plan(
            firmwares, preset["platforms"], os_mapping, mapping
        )

        # Stage 2: Load previous manifest cache and diff desired firmwares against disk
        warnings: list[str] = []
        manifest_path = target_dir / config.BIOS_MANIFEST_NAME
        prev_managed, prev_meta = _load_bios_manifest(manifest_path, warnings)
        adds, updates, unchanged, new_meta, cached_hits, hashed_checks = _classify_existing_bios_files(
            desired, target_dir, prev_meta, progress_cb, l, apply
        )
        deletes, unmanaged_files = _find_bios_deletes_and_unmanaged(
            desired, target_dir, prev_managed, bool(preset.get("prune_unmanaged", False))
        )

        # Stage 3: Apply downloads/deletions and persist manifest + <Target>.tsv when apply=True
        cancelled = bool(cancel_check and cancel_check())
        errors: list[str] = []
        inventory_info = None
        if apply and not cancelled:
            errors, cancelled = _apply_bios_changes(
                desired, target_dir, adds, updates, deletes, new_meta, progress_cb, l, cancel_check
            )
            if not errors and not cancelled:
                payload = {
                    "kind": "bios",
                    "preset_id": preset["id"],
                    "preset_name": preset.get("name"),
                    "os_mapping": os_mapping,
                    "files": sorted(desired.keys()),
                    "file_meta": new_meta,
                }
                fs.write_atomic_text(manifest_path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
                fs.emit_progress(progress_cb, 95, i18n.t(l, "bios_inventory", name=target_dir.name))
                try:
                    inventory_info = write_bios_inventory_tsv(target_dir, file_meta=new_meta)
                except Exception as exc:
                    warnings.append(f"BIOS inventory TSV export failed: {exc}")

        fs.emit_progress(progress_cb, 100, i18n.t(l, "done"))
        mode_str = "CANCELLED" if cancelled else ("APPLY" if apply else "DRY-RUN")
        logging_store.append_log(
            "bios",
            "ERROR" if errors else "INFO",
            f"[{mode_str}] preset='{preset['id']}' target='{target_dir}' total={len(desired)} "
            f"+{len(adds)} ~{len(updates)} -{len(deletes)} ={len(unchanged)} "
            f"(cached={cached_hits}, hashed={hashed_checks}) errors={len(errors)}",
        )

        return {
            "mode": mode_str,
            "cancelled": cancelled,
            "kind": "bios",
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
                "deduped_homonyms": 0,
                "collisions": len(collisions),
                "excluded_by_mapping": len(excluded_by_mapping),
                "errors": len(errors),
            },
            "excluded_by_mapping": excluded_by_mapping,
            "adds": adds,
            "updates": updates,
            "deletes": deletes,
            "unmanaged_files": unmanaged_files,
            "deduped_homonyms": [],
            "collisions": collisions,
            "unmapped_platforms": sorted(unmapped_platforms),
            "missing_on_disk": [],
            "inventory_tsv": inventory_info,
            "warnings": warnings,
            "errors": errors,
        }


def main() -> None:
    """Run a BIOS projection preset directly from the command line."""
    from scripts import project_roms

    parser = argparse.ArgumentParser(description="RetroBridge CLI: BIOS projection (MD5-verified API copies).")
    parser.add_argument("preset_id", help="BIOS preset ID (e.g. project-bios-my-handheld)")
    parser.add_argument("--apply", action="store_true", help="Apply changes on disk (default: dry-run)")
    parser.add_argument("--all", action="store_true", help="Print every file line without truncation")
    parser.add_argument("--lang", default="en", choices=["en", "es", "fr"], help="Report language")
    args = parser.parse_args()

    config.validate_startup_config()
    mappings.ensure_mappings_seeded()
    preset = presets.load_preset(args.preset_id, kind="bios")
    rep = project_bios_preset(preset, apply=args.apply, lang=args.lang)
    print(project_roms.format_report_text(rep, max_items=999999 if args.all else 80, lang=args.lang))
    if rep.get("errors"):
        sys.exit(1)


if __name__ == "__main__":
    main()
