#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""
RetroBridge Script — Maintenance Engine (8-Point Health Audit, Process Recovery & Logs)

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
Description      : Runs an 8-point diagnostic audit across RomM connectivity, filesystem
                   permissions, zero-copy hardlink support, OS mapping coverage, arcade
                   sources, presets, on-disk projections, and rclone availability, plus
                   provides live job recovery and temporary-file cleanup controls.
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

_APP_DIR = str(Path(__file__).resolve().parent.parent)
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)

from core import catalog, config, fs, i18n, jobs, logging_store, mappings, presets, romm_client
from scripts import deploy_sftp

AUDIT_ORDER = ["romm", "permissions", "hardlinks", "mappings", "arcade", "presets", "projections", "deploy"]
_AUDIT_META_KEYS = {
    "romm": ("audit_romm_title", "audit_romm_desc"),
    "permissions": ("audit_perm_title", "audit_perm_desc"),
    "hardlinks": ("audit_hl_title", "audit_hl_desc"),
    "mappings": ("audit_map_title", "audit_map_desc"),
    "arcade": ("audit_arc_title", "audit_arc_desc"),
    "presets": ("audit_presets_title", "audit_presets_desc"),
    "projections": ("audit_proj_title", "audit_proj_desc"),
    "deploy": ("audit_deploy_title", "audit_deploy_desc"),
}


def get_audit_meta(lang: str = "en") -> list[dict]:
    """Return localized display titles and descriptions for all 8 health audit checks."""
    l = i18n.norm_lang(lang)
    return [
        {
            "id": cid,
            "title": i18n.t(l, _AUDIT_META_KEYS[cid][0]),
            "desc": i18n.t(l, _AUDIT_META_KEYS[cid][1]),
        }
        for cid in AUDIT_ORDER
    ]


def _parse_semver(ver: str) -> tuple[int, int, int] | None:
    """Parse a semantic version string such as '5.5.2' into a (major, minor, patch) tuple."""
    parts: list[int] = []
    for tok in str(ver or "").strip().lstrip("v").split(".")[:3]:
        digits = "".join(ch for ch in tok if ch.isdigit())
        if not digits:
            break
        parts.append(int(digits))
    if len(parts) < 2:
        return None
    while len(parts) < 3:
        parts.append(0)
    return (parts[0], parts[1], parts[2])


def get_status() -> dict:
    """Return the live maintenance snapshot (active jobs, target locks, temp files, rclone PIDs)."""
    return jobs.maintenance_status()


def run_cleanup(force: bool = False) -> dict:
    """Purge leftover temporary files and history, or force-reset stuck processes and locks."""
    return jobs.maintenance_cleanup(force=force)


def _fetch_romm_context(wanted: set[str], lang: str) -> tuple[dict | None, set[str], set[str], list[dict]]:
    """Fetch RomM version, platforms, collections, and firmwares needed by RomM-dependent checks."""
    if not (wanted & {"romm", "mappings", "presets"}):
        return None, set(), set(), []

    t0 = time.monotonic()
    try:
        hb = romm_client.romm_get("/api/heartbeat", timeout=10)
        ver = hb.get("SYSTEM", {}).get("VERSION", "?") if isinstance(hb, dict) else "?"
        ms = int((time.monotonic() - t0) * 1000)
        plats = romm_client.fetch_platforms()
        plat_slugs = {p.get("slug") or p.get("fs_slug") for p in plats}
        collections, col_warns = romm_client.fetch_collections(with_rom_ids=False)
        try:
            fws = romm_client.fetch_firmwares(plats)
            fw_warns: list[str] = []
        except Exception as fw_exc:
            fws = []
            fw_warns = [f"Firmwares: {fw_exc}"]
        fw_plat_slugs = {fw.get("platform_slug") or "" for fw in fws if fw.get("platform_slug")}

        if "romm" not in wanted:
            return None, plat_slugs, fw_plat_slugs, collections

        ver_warns: list[str] = []
        parsed_ver = _parse_semver(ver)
        if parsed_ver is not None and parsed_ver < config.MIN_ROMM_VERSION:
            min_str = ".".join(str(x) for x in config.MIN_ROMM_VERSION)
            ver_warns.append(f"RomM {ver} is older than required minimum {min_str}. Upgrade RomM for native 5.5+ arcade support.")
        dets = [
            f"URL: {config.ROMM_URL}",
            f"RomM version: {ver} (min required >= {'.'.join(str(x) for x in config.MIN_ROMM_VERSION)})",
            f"Latency: {ms} ms",
            f"Platforms: {len(plats)} | Collections: {len(collections)} | Firmwares: {len(fws)}",
        ]
        all_warns = ver_warns + col_warns + fw_warns
        for w in all_warns:
            dets.append(f"WARN: {w}")
        card = {
            "status": "warn" if all_warns else "ok",
            "summary": i18n.t(lang, "audit_romm_ok", ver=ver, ms=ms),
            "details": dets,
        }
        return card, plat_slugs, fw_plat_slugs, collections
    except Exception as exc:
        card = None
        if "romm" in wanted:
            card = {
                "status": "fail",
                "summary": i18n.t(lang, "audit_romm_fail", exc=exc),
                "details": [f"URL: {config.ROMM_URL}", f"Error: {exc}"],
            }
        return card, set(), set(), []


def _check_permissions(lang: str) -> tuple[str, str, list[str]]:
    """Verify read access on Master folders and write access on Projections and `/data` directories."""
    details = [f"Container UID:GID = {os.getuid()}:{os.getgid()}"] if hasattr(os, "getuid") else []
    status = "ok"
    checks_rw = [
        (f"{config.MASTER_DIR} (ROMs Master RO)", config.MASTER_DIR, False),
        (f"{config.PROJECTIONS_DIR} (ROMs Projections RW)", config.PROJECTIONS_DIR, True),
        (f"{config.BIOS_MASTER_DIR} (BIOS Master RO)", config.BIOS_MASTER_DIR, False),
        (f"{config.BIOS_PROJECTIONS_DIR} (BIOS Projections RW)", config.BIOS_PROJECTIONS_DIR, True),
        (f"{config.MAPPINGS_DIR} (RW)", config.MAPPINGS_DIR, True),
        (f"{config.PROTECTED_DIRS_DIR} (RW)", config.PROTECTED_DIRS_DIR, True),
        (f"{config.DEPLOY_TEMPLATES_DIR} (RW)", config.DEPLOY_TEMPLATES_DIR, True),
        (f"{config.PRESETS_DIR} (RW)", config.PRESETS_DIR, True),
        (f"{config.DATA_DIR} (RW)", config.DATA_DIR, True),
    ]
    for label, dpath, need_rw in checks_rw:
        if not dpath.exists():
            if need_rw:
                ok, msg = fs.is_dir_writable(dpath)
                if ok:
                    details.append(f"[OK] {label}: created & writable")
                else:
                    status = "fail"
                    details.append(f"[FAIL] {label}: missing / not writable ({msg})")
            else:
                status = "fail"
                details.append(f"[FAIL] {label}: directory not found ({dpath})")
        elif need_rw:
            ok, msg = fs.is_dir_writable(dpath)
            if ok:
                details.append(f"[OK] {label}: writable")
            else:
                status = "fail"
                details.append(f"[FAIL] {label}: NOT writable ({msg})")
        else:
            try:
                next(dpath.iterdir(), None)
                details.append(f"[OK] {label}: readable")
            except OSError as exc:
                status = "fail"
                details.append(f"[FAIL] {label}: NOT readable ({exc})")
    return status, i18n.t(lang, "audit_perm_ok" if status == "ok" else "audit_perm_fail"), details


def _check_hardlinks(lang: str) -> tuple[str, str, list[str]]:
    """Run the reusable `fs.check_rom_hardlinks()` probe between ROMs Master and Projections."""
    hl = fs.check_rom_hardlinks()
    summary = i18n.t(lang, "audit_hl_ok" if hl["status"] != "fail" else "audit_hl_fail")
    return hl["status"], summary, hl["details"]


def _check_mappings(lang: str, plat_slugs: set[str], fw_plat_slugs: set[str]) -> tuple[str, str, list[str]]:
    """Verify OS mapping tables cover 100% of platforms referenced by active presets, plus report protected packs."""
    details: list[str] = []
    status = "ok"
    maps = mappings.list_mappings()
    rom_maps = [m for m in maps if m["kind"] == "rom"]
    bios_maps = [m for m in maps if m["kind"] == "bios"]
    if not rom_maps:
        status = "fail"
        details.append(f"No ROM mapping file (roms-*.tsv) found in {config.MAPPINGS_DIR}.")

    # Check coverage strictly on mapping tables referenced by active saved presets
    used_map_plats: dict[str, set[str]] = {}
    for p in presets.list_presets():
        if p.get("error") or p.get("kind") not in ("rom", "bios"):
            continue
        mname = (p.get("os_mapping") or "").strip()
        if not mname:
            continue
        pool = plat_slugs if p["kind"] == "rom" else fw_plat_slugs
        pcfg = p.get("platforms") or {}
        active_plats = {s for s in pool if s and catalog.platform_in_step_a(s, pcfg)}
        used_map_plats.setdefault(mname, set()).update(active_plats)

    for m in maps:
        mname = m["name"]
        kind_u = m["kind"].upper()
        mkeys = {r["romm_slug"].split("/", 1)[0] if m["kind"] == "bios" else r["romm_slug"] for r in m["rows"]}
        if mname in used_map_plats:
            req_plats = used_map_plats[mname]
            missing = sorted(s for s in req_plats if s and s not in mkeys)
            if missing:
                status = "warn" if status == "ok" else status
                details.append(f"[{kind_u}] {mname} ({m['count']} rows, active) — {len(missing)} preset platform(s) unmapped: {', '.join(missing[:10])}")
            else:
                details.append(f"[{kind_u}] {mname} ({m['count']} rows, active) — covers 100% of preset platforms ({len(req_plats)})")
        else:
            details.append(f"[{kind_u}] {mname} ({m['count']} rows) — available (not used by any preset)")

    pdirs = mappings.read_protected_dirs()
    if pdirs["exists"]:
        sec_summary = ", ".join(f"{s['filename']}({len(s['patterns'])})" for s in pdirs["sections"]) or "(none)"
        details.append(f"[PROTECT] {config.PROTECTED_DIRS_DIR} ({len(pdirs['sections'])} packs, {len(pdirs['patterns'])} patterns): {sec_summary}")
    else:
        details.append(f"[PROTECT] {config.PROTECTED_DIRS_DIR} has no active pack files.")
    return status, i18n.t(lang, "audit_map_summary", roms=len(rom_maps), bios=len(bios_maps)), details


def _check_arcade(lang: str) -> tuple[str, str, list[str]]:
    """Inspect RomM 5.5.2+ arcade sources, count homonyms, and flag legacy pre-5.5.2 folder layouts."""
    details: list[str] = []
    status = "ok"
    srcs = catalog.discover_arcade_sources()
    if (config.MASTER_DIR / "_fba").is_dir():
        status = "warn"
        details.append("WARN: Legacy Master/_fba folder still exists. Migrate it to Master/fba for RomM 5.5.2+.")
    for old_cps in ("cps1", "cps2", "cps3"):
        old_dir = config.MASTER_DIR / old_cps
        if old_dir.is_dir() and any(old_dir.iterdir()):
            status = "warn"
            details.append(f"WARN: Legacy Master/{old_cps} folder found at root; move under Master/fbneo/{old_cps} or Master/fba/{old_cps} for RomM 5.5.2+.")
    legacy_bios_arc = config.BIOS_MASTER_DIR / "arcade"
    if legacy_bios_arc.is_dir() and any(legacy_bios_arc.iterdir()):
        status = "warn"
        details.append("WARN: Legacy BIOS/Master/arcade folder is non-empty; move BIOS files into BIOS/Master/{fbneo,fba,mame,neogeomvs} for RomM 5.5.2+.")
    for s in srcs:
        details.append(f"  - {s['id']} [{s['platform_slug']}]: {s['file_count']} files")
    hom = catalog.find_arcade_homonyms()
    details.append(f"Total homonyms across all arcade sources: {len(hom)} .zip file(s)")
    return status, i18n.t(lang, "audit_arc_summary", srcs=len(srcs), homs=len(hom)), details


def _check_presets(lang: str, plat_slugs: set[str], collections: list[dict]) -> tuple[str, str, list[str]]:
    """Validate all saved ROM, BIOS, and Deploy presets against live RomM platforms, collections, and mappings."""
    details: list[str] = []
    status = "ok"
    all_presets = presets.list_presets()
    valid_colls = {c["ref"] for c in collections}
    valid_arcs = {s["id"] for s in catalog.discover_arcade_sources()}
    valid_prot_secs = {s["name"].lower() for s in mappings.read_protected_dirs()["sections"]}
    if not all_presets:
        details.append(i18n.t(lang, "audit_presets_none"))

    for p in all_presets:
        pid = p.get("id", "?")
        pkind = p.get("kind", "rom").upper()
        if p.get("error"):
            status = "fail"
            details.append(f"[{pkind}:{pid}] Invalid JSON: {p['error']}")
            continue

        issues: list[str] = []
        if p.get("kind") == "deploy":
            try:
                src_dir, _ = deploy_sftp.resolve_deploy_source(p)
                ep = p["endpoints"][p["endpoints"]["active"]]
                dest = f"{src_dir.name} -> sftp://{ep['host'] or '?'}{p['remote_path']}"
            except Exception as exc:
                issues.append(f"linked source error: {exc}")
                dest = p.get("remote_path", "?")
            if not deploy_sftp.has_deploy_password(pid):
                issues.append("no SFTP password stored yet")
            if p.get("source_kind") == "bios" and (p.get("rclone") or {}).get("delete_mode", "none") != "none":
                issues.append("BIOS deploy uses rclone sync instead of copy (risk of deleting console system files)")
        else:
            if p.get("os_mapping"):
                try:
                    mappings.resolve_mapping_path(p["os_mapping"])
                except FileNotFoundError:
                    issues.append(f"missing mapping ({p['os_mapping']})")
            bad_p = [s for s in p["platforms"]["selected"] if plat_slugs and s not in plat_slugs]
            if bad_p:
                issues.append(f"platforms absent from RomM: {', '.join(bad_p)}")
            if p.get("kind") == "rom":
                for blk in p["collection_blocks"]:
                    for c in blk.get("conditions", []):
                        if c.get("collection") and valid_colls and c["collection"] not in valid_colls:
                            issues.append(f"missing collection: {c['collection']}")
                for pslug, acfg in p["arcade"]["platforms"].items():
                    for sid in acfg.get("sources", []):
                        if sid not in valid_arcs:
                            issues.append(f"missing arcade source ({pslug}): {sid}")
                bad_sec = [s for s in p.get("excluded_protection_sections", []) if valid_prot_secs and s not in valid_prot_secs]
                if bad_sec:
                    issues.append(f"unknown excluded protection pack(s): {', '.join(bad_sec)}")
                dest = f"Projections/{p['target_subdir']}"
            else:
                dest = f"BIOS/Projections/{p['target_subdir']}"

        if issues:
            status = "warn" if status == "ok" else status
            details.append(f"[{pkind}:{pid}] WARN: " + " ; ".join(issues))
        else:
            details.append(f"[{pkind}:{pid}] OK -> {dest}")

    return status, i18n.t(lang, "audit_presets_summary", count=len(all_presets)), details


def _check_projections(lang: str) -> tuple[str, str, list[str]]:
    """Verify integrity of all existing ROM and BIOS projections (manifests, `.m3u` refs, and ROM `nlink >= 2`)."""
    details: list[str] = []
    status = "ok"
    checked_dirs = 0
    for root_dir, mf_name, label in (
        (config.PROJECTIONS_DIR, config.ROM_MANIFEST_NAME, "ROMS"),
        (config.BIOS_PROJECTIONS_DIR, config.BIOS_MANIFEST_NAME, "BIOS"),
    ):
        if not root_dir.is_dir():
            continue
        for mf in sorted(root_dir.rglob(mf_name)):
            checked_dirs += 1
            tdir = mf.parent
            rel_t = tdir.relative_to(root_dir).as_posix()
            try:
                mdata = json.loads(mf.read_text(encoding="utf-8"))
                files = mdata.get("files", [])
            except Exception as exc:
                status = "fail"
                details.append(f"[{label}] {rel_t}: corrupted manifest ({exc})")
                continue

            missing_f, bad_m3u, detached_hl = [], [], []
            for rel in files:
                fp = tdir / rel
                if not fp.exists():
                    missing_f.append(rel)
                elif fp.suffix.lower() == ".m3u":
                    for line in fp.read_text(encoding="utf-8", errors="replace").splitlines():
                        e = line.strip()
                        if e and not e.startswith("#") and not (fp.parent / e).is_file():
                            bad_m3u.append(f"{rel} -> {e}")
                elif label == "ROMS":
                    try:
                        if fp.stat().st_nlink < 2:
                            detached_hl.append(rel)
                    except OSError:
                        pass

            if missing_f or bad_m3u:
                status = "fail"
                details.append(f"[{label}] {rel_t}: FAIL ({len(missing_f)} missing, {len(bad_m3u)} broken .m3u)")
            elif detached_hl:
                status = "warn" if status == "ok" else status
                details.append(f"[{label}] {rel_t}: WARN ({len(files)} files, {len(detached_hl)} file(s) with nlink=1)")
            else:
                details.append(f"[{label}] {rel_t}: OK ({len(files)} files verified)")

    if checked_dirs == 0:
        details.append(i18n.t(lang, "audit_proj_none"))
    return status, i18n.t(lang, "audit_proj_summary", count=checked_dirs), details


def _check_deploy(lang: str) -> tuple[str, str, list[str]]:
    """Verify `rclone` binary availability, secrets file status, and active target locks."""
    details: list[str] = []
    status = "ok"
    rc_st = deploy_sftp.get_rclone_status()
    if rc_st["available"]:
        details.append(f"[OK] rclone binary: {rc_st['path']} ({rc_st['version']})")
    else:
        status = "fail"
        details.append(f"[FAIL] rclone binary not found ({rc_st['path']}). Rebuild container with Dockerfile.")
    if config.DEPLOY_SECRETS_FILE.is_file():
        details.append(f"[OK] Secrets file present: /data/{config.DEPLOY_SECRETS_FILE.name}")
    else:
        details.append(f"[INFO] /data/{config.DEPLOY_SECRETS_FILE.name} not created yet (no password saved).")
    locks = fs.list_active_target_locks()
    details.append(f"Active target locks: {len(locks)}" + (f" ({', '.join(locks.values())})" if locks else ""))
    summary = i18n.t(lang, "audit_deploy_ok", ver=rc_st["version"]) if rc_st["available"] else i18n.t(lang, "audit_deploy_fail")
    return status, summary, details


def run_health_audit(check_id: str | None = None, lang: str = "en") -> dict:
    """Run all 8 health audit checks (or a single named check) and return structured card results."""
    l = i18n.norm_lang(lang)
    wanted = set(AUDIT_ORDER) if not check_id else {check_id}
    if check_id and check_id not in AUDIT_ORDER:
        raise ValueError(f"Unknown audit check: {check_id!r}")

    meta_by_id = {m["id"]: m for m in get_audit_meta(l)}
    checks: list[dict] = []

    def add_check(cid: str, status: str, summary: str, details: list[str] | None = None) -> None:
        """Append a localized health-check card dictionary to the audit report."""
        m = meta_by_id[cid]
        checks.append({
            "id": cid,
            "title": m["title"],
            "desc": m["desc"],
            "status": status,
            "summary": summary,
            "details": details or [],
        })

    romm_card, plat_slugs, fw_plat_slugs, collections = _fetch_romm_context(wanted, l)
    if romm_card is not None:
        add_check("romm", romm_card["status"], romm_card["summary"], romm_card["details"])

    dispatch = {
        "permissions": lambda: _check_permissions(l),
        "hardlinks": lambda: _check_hardlinks(l),
        "mappings": lambda: _check_mappings(l, plat_slugs, fw_plat_slugs),
        "arcade": lambda: _check_arcade(l),
        "presets": lambda: _check_presets(l, plat_slugs, collections),
        "projections": lambda: _check_projections(l),
        "deploy": lambda: _check_deploy(l),
    }
    for cid in AUDIT_ORDER:
        if cid in dispatch and cid in wanted:
            st, summ, dets = dispatch[cid]()
            add_check(cid, st, summ, dets)

    overall = (
        "fail" if any(c["status"] == "fail" for c in checks)
        else ("warn" if any(c["status"] == "warn" for c in checks) else "ok")
    )
    logging_store.append_log("maintenance", "WARN" if overall != "ok" else "INFO", f"Health audit check='{check_id or 'all'}' overall='{overall}'")
    return {"overall": overall, "checks": checks}


def format_audit_text(audit: dict, lang: str = "en") -> str:
    """Format a health audit result dictionary into a clean CLI report."""
    lines = [f"=== RetroBridge Health Audit [{audit['overall'].upper()}] ==="]
    for c in audit["checks"]:
        lines.append(f"\n[{c['status'].upper():4s}] {c['title']} — {c['summary']}")
        for d in c.get("details", []):
            lines.append(f"       {d}")
    return "\n".join(lines)


def main() -> None:
    """Run the 8-point health audit directly from the command line."""
    from scripts import project_bios, project_roms  # noqa: F401 - register rom/bios preset kinds

    parser = argparse.ArgumentParser(description="RetroBridge CLI: 8-point health audit.")
    parser.add_argument("--check", default=None, choices=AUDIT_ORDER, help="Run a single audit check")
    parser.add_argument("--lang", default="en", choices=["en", "es", "fr"], help="Report language")
    args = parser.parse_args()

    config.validate_startup_config()
    mappings.ensure_mappings_seeded()
    mappings.ensure_protected_dirs_seeded()
    deploy_sftp.ensure_deploy_templates_seeded()
    rep = run_health_audit(check_id=args.check, lang=args.lang)
    print(format_audit_text(rep, lang=args.lang))
    sys.exit(1 if rep["overall"] == "fail" else 0)


if __name__ == "__main__":
    main()
