# SPDX-License-Identifier: GPL-3.0-or-later
"""
RetroBridge Tab — Maintenance Engine (8-Point Health Audit, Process Recovery & Logs)

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
"""

import json
import os
import time

from core import config, fs, i18n, jobs, logging_store, presets, romm_client
from tabs import deploy, mappings, roms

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


# ---------- System Status & 8-Point Health Audit (RomM >= 5.5.2) ----------

def _parse_semver(ver: str) -> tuple[int, int, int] | None:
    """Parse a semantic version string such as '5.5.2' into a (major, minor, patch) tuple."""
    parts = []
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
    """Return active jobs, target locks, leftover temp files, and orphan rclone PIDs."""
    return jobs.maintenance_status()


def run_cleanup(force: bool = False) -> dict:
    """Purge temp files & job history; if `force=True`, also terminate stuck jobs and clear locks."""
    return jobs.maintenance_cleanup(force=force)


def get_audit_meta(lang: str = "en") -> list[dict]:
    """Return localized titles and descriptions for all 8 granular health audit checks."""
    l = i18n.norm_lang(lang)
    return [
        {
            "id": cid,
            "title": i18n.t(l, _AUDIT_META_KEYS[cid][0]),
            "desc": i18n.t(l, _AUDIT_META_KEYS[cid][1]),
        }
        for cid in AUDIT_ORDER
    ]


# Run selected (or all 8) health diagnostics and return structured OK/WARN/FAIL cards
def run_health_audit(check_id: str | None = None, lang: str = "en") -> dict:
    """Execute one specific health audit check or the full 8-point audit."""
    l = i18n.norm_lang(lang)
    wanted = [check_id] if check_id in AUDIT_ORDER else list(AUDIT_ORDER)
    meta_by_id = {m["id"]: m for m in get_audit_meta(l)}
    checks: list[dict] = []

    def add_check(cid: str, status: str, summary: str, details: list[str] | None = None) -> None:
        m = meta_by_id[cid]
        checks.append({
            "id": cid,
            "title": m["title"],
            "desc": m["desc"],
            "status": status,
            "summary": summary,
            "details": details or [],
        })

    platforms: list[dict] = []
    plat_slugs: set[str] = set()
    fw_plat_slugs: set[str] = set()
    collections: list[dict] = []
    if any(c in wanted for c in ("romm", "mappings", "presets")):
        t0 = time.monotonic()
        try:
            hb = romm_client.romm_get("/api/heartbeat", timeout=10)
            ver = hb.get("SYSTEM", {}).get("VERSION", "?") if isinstance(hb, dict) else "?"
            platforms = romm_client.fetch_platforms()
            plat_slugs = {(p.get("slug") or p.get("fs_slug") or "") for p in platforms}
            collections, c_warn = romm_client.fetch_collections(with_rom_ids=False)
            fws = romm_client.fetch_firmwares(platforms)
            fw_plat_slugs = {(fw.get("platform_slug") or "").strip() for fw in fws if (fw.get("platform_slug") or "").strip()}
            ms = int((time.monotonic() - t0) * 1000)
            total_roms = sum(int(p.get("rom_count", p.get("roms_count", 0)) or 0) for p in platforms)
            if "romm" in wanted:
                parsed_v = _parse_semver(ver)
                min_v_str = ".".join(str(x) for x in config.MIN_ROMM_VERSION)
                ver_warn = (
                    [f"RomM >= {min_v_str} is recommended for RetroBridge v{config.APP_VERSION} (detected {ver})."]
                    if (parsed_v is not None and parsed_v < config.MIN_ROMM_VERSION)
                    else []
                )
                all_warns = list(c_warn) + ver_warn
                dets = [
                    f"URL: {config.ROMM_URL}",
                    f"RomM version: {ver} (min required: {min_v_str}, {ms} ms)",
                    f"Platforms: {len(platforms)} | ROMs: {total_roms} | BIOS firmwares: {len(fws)}",
                    f"Collections: {sum(1 for c in collections if c['kind']=='manual')} manual, {sum(1 for c in collections if c['kind']=='smart')} smart",
                ] + [f"WARN: {w}" for w in all_warns]
                add_check("romm", "warn" if all_warns else "ok", i18n.t(l, "audit_romm_ok", ver=ver, ms=ms), dets)
        except Exception as exc:
            if "romm" in wanted:
                add_check("romm", "fail", i18n.t(l, "audit_romm_fail", exc=exc), [f"URL: {config.ROMM_URL}", f"Error: {exc}"])

    if "permissions" in wanted:
        details = [f"Container UID:GID = {os.getuid()}:{os.getgid()}"]
        status = "ok"
        checks_rw = [
            ("/roms/Master (RO)", config.MASTER_DIR, False),
            ("/roms/Projections (RW)", config.PROJECTIONS_DIR, True),
            ("/bios/Projections (RW)", config.BIOS_PROJECTIONS_DIR, True),
            (f"{config.MAPPINGS_DIR} (RW)", config.MAPPINGS_DIR, True),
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
            else:
                if need_rw:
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
        add_check("permissions", status, i18n.t(l, "audit_perm_ok" if status == "ok" else "audit_perm_fail"), details)

    if "hardlinks" in wanted:
        details = []
        status = "ok"
        if not config.MASTER_DIR.is_dir():
            status = "fail"
            details.append(f"Master directory not found: {config.MASTER_DIR}")
        else:
            try:
                config.PROJECTIONS_DIR.mkdir(parents=True, exist_ok=True)
                dev_m = config.MASTER_DIR.stat().st_dev
                dev_p = config.PROJECTIONS_DIR.stat().st_dev
                details.append(f"Master st_dev={dev_m} | Projections st_dev={dev_p}")
                if dev_m != dev_p:
                    status = "fail"
                    details.append("Different mount points! Mount parent /ROMs folder as a single /roms volume.")
                else:
                    sample = next((f for f in config.MASTER_DIR.rglob("*") if f.is_file() and not fs.is_junk_file(f)), None)
                    if sample is None:
                        status = "warn"
                        details.append("No sample ROM file found in Master/ to test os.link().")
                    else:
                        probe = config.PROJECTIONS_DIR / f".retrobridge-hl-test-{os.getpid()}"
                        try:
                            if probe.exists():
                                probe.unlink()
                            os.link(sample, probe)
                            same = fs.same_inode(sample, probe)
                            probe.unlink()
                            if same:
                                details.append(f"os.link() succeeded with shared inode ({sample.name}).")
                            else:
                                status = "fail"
                                details.append("os.link() produced a different inode.")
                        except Exception as exc:
                            status = "fail"
                            details.append(f"os.link() failed: {exc}")
            except Exception as exc:
                status = "fail"
                details.append(f"Hardlink check error: {exc}")
        add_check("hardlinks", status, i18n.t(l, "audit_hl_ok" if status == "ok" else "audit_hl_fail"), details)

    if "mappings" in wanted:
        details = []
        status = "ok"
        maps = mappings.list_mappings()
        rom_maps = [m for m in maps if m["kind"] == "rom"]
        bios_maps = [m for m in maps if m["kind"] == "bios"]
        if not rom_maps:
            status = "fail"
            details.append(f"No ROM mapping file (roms-*.tsv) found in {config.MAPPINGS_DIR}.")
        # Check mapping coverage strictly against platforms required by active presets
        used_map_plats: dict[str, set[str]] = {}
        for p in presets.list_presets():
            if p.get("error") or p.get("kind") not in ("rom", "bios"):
                continue
            mname = (p.get("os_mapping") or "").strip()
            if not mname:
                continue
            pool = plat_slugs if p["kind"] == "rom" else fw_plat_slugs
            pcfg = p.get("platforms") or {}
            active_plats = {s for s in pool if s and roms.platform_in_step_a(s, pcfg)}
            used_map_plats.setdefault(mname, set()).update(active_plats)

        for m in maps:
            mname = m["name"]
            kind_u = m["kind"].upper()
            mkeys = {
                r["romm_slug"].split("/", 1)[0] if m["kind"] == "bios" else r["romm_slug"]
                for r in m["rows"]
            }
            if mname in used_map_plats:
                req_plats = used_map_plats[mname]
                missing = sorted(s for s in req_plats if s and s not in mkeys)
                if missing:
                    if status == "ok":
                        status = "warn"
                    details.append(f"[{kind_u}] {mname} ({m['count']} rows, active) — {len(missing)} preset platform(s) unmapped: {', '.join(missing[:10])}")
                else:
                    details.append(f"[{kind_u}] {mname} ({m['count']} rows, active) — covers 100% of preset platforms ({len(req_plats)})")
            else:
                details.append(f"[{kind_u}] {mname} ({m['count']} rows) — available (not used by any preset)")
        pdirs = mappings.read_protected_dirs()
        if pdirs["exists"]:
            sec_summary = ", ".join(f"[{s['name']}]({len(s['patterns'])})" for s in pdirs["sections"]) or "(none)"
            details.append(f"[PROTECT] /data/{pdirs['name']} ({len(pdirs['sections'])} packs, {len(pdirs['patterns'])} patterns): {sec_summary}")
        else:
            details.append("[PROTECT] /data/protected-dirs.txt not configured.")
        add_check("mappings", status, i18n.t(l, "audit_map_summary", roms=len(rom_maps), bios=len(bios_maps)), details)

    if "arcade" in wanted:
        details = []
        status = "ok"
        srcs = roms.discover_arcade_sources()
        legacy_fba = config.MASTER_DIR / "_fba"
        if legacy_fba.is_dir():
            status = "warn"
            details.append("WARN: Legacy Master/_fba folder still exists. Migrate it to Master/fba for RomM 5.5.2+.")
        for old_cps in ("cps1", "cps2", "cps3"):
            old_dir = config.MASTER_DIR / old_cps
            if old_dir.is_dir() and any(old_dir.iterdir()):
                status = "warn"
                details.append(f"WARN: Legacy Master/{old_cps} folder found at root; move under Master/fbneo/{old_cps} or Master/fba/{old_cps} for RomM 5.5.2+.")
        legacy_bios_arc = config.BIOS_ROOT / "Master" / "arcade"
        if legacy_bios_arc.is_dir() and any(legacy_bios_arc.iterdir()):
            status = "warn"
            details.append("WARN: Legacy BIOS/Master/arcade folder is non-empty; move BIOS files into BIOS/Master/{fbneo,fba,mame,neogeomvs} for RomM 5.5.2+.")
        for s in srcs:
            details.append(f"  - {s['id']} [{s['platform_slug']}]: {s['file_count']} files")
        hom = roms.find_arcade_homonyms()
        details.append(f"Total homonyms across all arcade sources: {len(hom)} .zip file(s)")
        add_check("arcade", status, i18n.t(l, "audit_arc_summary", srcs=len(srcs), homs=len(hom)), details)

    if "presets" in wanted:
        details = []
        status = "ok"
        all_presets = presets.list_presets()
        valid_colls = {c["ref"] for c in collections}
        valid_arcs = {s["id"] for s in roms.discover_arcade_sources()}
        valid_prot_secs = {s["name"].lower() for s in mappings.read_protected_dirs()["sections"]}
        if not all_presets:
            details.append(i18n.t(l, "audit_presets_none"))
        for p in all_presets:
            pid = p.get("id", "?")
            pkind = p.get("kind", "rom").upper()
            if p.get("error"):
                status = "fail"
                details.append(f"[{pkind}:{pid}] Invalid JSON: {p['error']}")
                continue
            issues = []
            if p.get("kind") == "deploy":
                try:
                    src_dir, _ = deploy.resolve_deploy_source(p)
                    ep = p["endpoints"][p["endpoints"]["active"]]
                    dest = f"{src_dir.name} -> sftp://{ep['host'] or '?'}{p['remote_path']}"
                except Exception as exc:
                    issues.append(f"linked source error: {exc}")
                    dest = p.get("remote_path", "?")
                if not deploy.has_deploy_password(pid):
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
                if status == "ok":
                    status = "warn"
                details.append(f"[{pkind}:{pid}] WARN: " + " ; ".join(issues))
            else:
                details.append(f"[{pkind}:{pid}] OK -> {dest}")
        add_check("presets", status, i18n.t(l, "audit_presets_summary", count=len(all_presets)), details)

    if "projections" in wanted:
        details = []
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
                    if status == "ok":
                        status = "warn"
                    details.append(f"[{label}] {rel_t}: WARN ({len(files)} files, {len(detached_hl)} file(s) with nlink=1)")
                else:
                    details.append(f"[{label}] {rel_t}: OK ({len(files)} files verified)")
        if checked_dirs == 0:
            details.append(i18n.t(l, "audit_proj_none"))
        add_check("projections", status, i18n.t(l, "audit_proj_summary", count=checked_dirs), details)

    if "deploy" in wanted:
        details = []
        status = "ok"
        rc_st = deploy.get_rclone_status()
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
        add_check(
            "deploy",
            status,
            i18n.t(l, "audit_deploy_ok", ver=rc_st["version"]) if rc_st["available"] else i18n.t(l, "audit_deploy_fail"),
            details,
        )

    overall = "fail" if any(c["status"] == "fail" for c in checks) else ("warn" if any(c["status"] == "warn" for c in checks) else "ok")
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
