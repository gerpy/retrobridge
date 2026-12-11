#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""
RetroBridge Script — SFTP Deployment Engine (rclone Push)

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
Description      : Pushes projected ROM or BIOS folders from the NAS to Linux
                   and Android handheld consoles over SFTP using rclone, with:
                     - Dual LAN / Tailscale WAN endpoints per console
                     - Isolated obscured password store (/data/deploy-secrets.json)
                     - 3-layer exclusion rules (system + /data/protected-dirs/*.conf + local)
                     - Per-file exclusion templates (/data/deploy-templates/*.conf)
                     - Pre-flight remote path verification & target_lock guardrails
                     - Structured --use-json-log --stats 1s parsing & clean cancellation
"""

import argparse
import json
import os
import shutil
import subprocess
import time
import sys
from pathlib import Path

_APP_DIR = str(Path(__file__).resolve().parent.parent)
if _APP_DIR not in sys.path:
    sys.path.insert(0, _APP_DIR)
from typing import Callable

from core import config, fs, i18n, logging_store, mappings, presets

# Always excluded from every rclone Push (never propagated to or deleted from consoles)
SYSTEM_EXCLUDES = [
    f"/{config.ROM_MANIFEST_NAME}",
    f"/{config.BIOS_MANIFEST_NAME}",
    "@eaDir/**",
    "#recycle/**",
    ".DS_Store",
    "Thumbs.db",
    "desktop.ini",
    "._*",
]

def ensure_deploy_templates_seeded() -> list[str]:
    """Copy unseen bundled SFTP exclusion templates into /data/deploy-templates/ once (.seeded.json)."""
    try:
        copied = fs.seed_directory_from_defaults(
            config.DEFAULT_DEPLOY_TEMPLATES_DIR,
            config.DEPLOY_TEMPLATES_DIR,
            ".conf",
        )
    except OSError:
        return []
    if copied:
        logging_store.append_log(
            "deploy",
            "INFO",
            f"Seeded {len(copied)} default deploy template(s) into {config.DEPLOY_TEMPLATES_DIR}: {', '.join(copied)}",
        )
    return copied


def load_exclude_templates() -> dict[str, dict]:
    """Load per-OS rclone exclusion templates from /data/deploy-templates/*.conf.

    Each .conf file represents one dropdown entry: an optional `# Label: <Name>` header
    controls the display label (falling back to the filename stem), and non-comment lines
    define local rclone exclusion patterns. Users can drop custom .conf files freely without
    being overwritten by `git pull`.
    """
    ensure_deploy_templates_seeded()
    templates: dict[str, dict] = {}
    if not config.DEPLOY_TEMPLATES_DIR.is_dir():
        return templates

    for path in sorted(config.DEPLOY_TEMPLATES_DIR.glob("*.conf")):
        if not path.is_file():
            continue
        slug = path.stem.strip()
        if not slug:
            continue
        label = slug
        patterns: list[str] = []
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith("#"):
                # Optional `# Label: Human Name` header sets the dropdown display text
                if line.lower().startswith("# label:"):
                    cand = line.split(":", 1)[1].strip()
                    if cand:
                        label = cand
                continue
            if line not in patterns:
                patterns.append(line)
        templates[slug] = {"label": label, "patterns": patterns, "filename": path.name}
    return templates


# ---------- rclone Binary & Isolated Password Store ----------

def get_rclone_status() -> dict:
    """Detect whether the rclone binary is available and return its version string."""
    bin_path = shutil.which(config.RCLONE_BIN) or (
        config.RCLONE_BIN if Path(config.RCLONE_BIN).is_file() else None
    )
    if not bin_path:
        return {"available": False, "path": config.RCLONE_BIN, "version": None}
    try:
        res = subprocess.run(
            [bin_path, "version"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        first = (res.stdout or res.stderr or "").splitlines()[0].strip() if (res.stdout or res.stderr) else ""
        return {"available": res.returncode == 0, "path": bin_path, "version": first or "unknown"}
    except Exception as exc:
        return {"available": False, "path": bin_path, "version": str(exc)}


# ---------- Isolated SFTP Password Storage (/data/deploy-secrets.json) ----------

def _read_secrets_map() -> dict[str, str]:
    """Read the obscured password map from /data/deploy-secrets.json."""
    if not config.DEPLOY_SECRETS_FILE.is_file():
        return {}
    try:
        data = json.loads(config.DEPLOY_SECRETS_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return {str(k): str(v) for k, v in data.items() if isinstance(v, str) and v}
    except Exception:
        pass
    return {}


def _write_secrets_map(secrets: dict[str, str]) -> None:
    """Atomically write /data/deploy-secrets.json without calling chmod (preserves Synology ACLs)."""
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    fs.write_atomic_text(
        config.DEPLOY_SECRETS_FILE,
        json.dumps(secrets, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
    )


def has_deploy_password(preset_id: str) -> bool:
    """Return True if an obscured SFTP password is stored for `preset_id`."""
    return bool(_read_secrets_map().get(preset_id))


def obscure_password_via_rclone(plain_password: str) -> str:
    """Obscure a plaintext password using `rclone obscure -` over stdin (never in CLI args)."""
    st = get_rclone_status()
    if not st["available"]:
        raise RuntimeError("rclone binary is not available in the container.")
    res = subprocess.run(
        [st["path"], "obscure", "-"],
        input=plain_password,
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    if res.returncode != 0:
        raise RuntimeError(f"rclone obscure failed: {(res.stderr or '').strip()}")
    obscured = (res.stdout or "").strip()
    if not obscured:
        raise RuntimeError("rclone obscure returned an empty string.")
    return obscured


def set_deploy_password(preset_id: str, plain_password: str) -> None:
    """Obscure and store an SFTP password for `preset_id` inside /data/deploy-secrets.json."""
    pid = config.validate_preset_id(preset_id)
    if not plain_password:
        return
    obscured = obscure_password_via_rclone(plain_password)
    secrets = _read_secrets_map()
    secrets[pid] = obscured
    _write_secrets_map(secrets)
    logging_store.append_log("deploy", "INFO", f"Updated obscured SFTP password for '{pid}'")


def copy_deploy_password(src_preset_id: str, dst_preset_id: str) -> bool:
    """Copy an obscured SFTP password server-side from one preset ID to another (never exposed)."""
    src_pid = config.validate_preset_id(src_preset_id)
    dst_pid = config.validate_preset_id(dst_preset_id)
    secrets = _read_secrets_map()
    if src_pid not in secrets:
        return False
    secrets[dst_pid] = secrets[src_pid]
    _write_secrets_map(secrets)
    logging_store.append_log("deploy", "INFO", f"Copied obscured SFTP password '{src_pid}' -> '{dst_pid}'")
    return True


def delete_deploy_password(preset_id: str) -> None:
    """Remove any stored SFTP password for `preset_id` from /data/deploy-secrets.json."""
    secrets = _read_secrets_map()
    if preset_id in secrets:
        del secrets[preset_id]
        _write_secrets_map(secrets)


def _get_obscured_password(preset_id: str) -> str:
    """Retrieve the obscured SFTP password for `preset_id` (internal use only)."""
    return _read_secrets_map().get(preset_id, "")


# ---------- Deploy Preset Normalization & Validation ----------

def _normalize_endpoint(raw: dict | None, default_label: str, default_port: int) -> dict:
    """Normalize a primary (LAN) or secondary (Tailscale WAN) endpoint object."""
    raw = raw if isinstance(raw, dict) else {}
    host = str(raw.get("host") or "").strip()
    try:
        port = int(raw.get("port") or default_port)
    except (TypeError, ValueError):
        port = default_port
    port = max(1, min(65535, port))
    bw = str(raw.get("bwlimit") or "").strip()
    label = str(raw.get("label") or default_label).strip() or default_label
    return {"label": label, "host": host, "port": port, "bwlimit": bw}


def normalize_deploy_preset(data: dict) -> dict:
    """Normalize a deploy preset dictionary to the current schema (never includes passwords)."""
    eps = data.get("endpoints") if isinstance(data.get("endpoints"), dict) else {}
    primary = _normalize_endpoint(eps.get("primary"), "LAN", 22)
    secondary = _normalize_endpoint(eps.get("secondary"), "Tailscale WAN", primary["port"])
    active = "secondary" if eps.get("active") == "secondary" else "primary"

    rc = data.get("rclone") if isinstance(data.get("rclone"), dict) else {}
    del_mode = str(rc.get("delete_mode") or "after").strip().lower()
    if del_mode not in ("after", "during", "none"):
        del_mode = "after"

    def _clamp_int(val, default: int, lo: int, hi: int) -> int:
        """Coerce `val` to an integer clamped within `[lo, hi]`, returning `default` on invalid input."""
        try:
            return max(lo, min(hi, int(val)))
        except (TypeError, ValueError):
            return default

    raw_excludes = data.get("local_excludes")
    if isinstance(raw_excludes, str):
        excl_list = [ln.strip() for ln in raw_excludes.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    elif isinstance(raw_excludes, list):
        excl_list = [str(x).strip() for x in raw_excludes if str(x).strip() and not str(x).strip().startswith("#")]
    else:
        excl_list = []

    pid = str(data.get("id") or "").strip()
    src_kind = "bios" if data.get("source_kind") == "bios" else "rom"

    return {
        "schema_version": 1,
        "kind": "deploy",
        "id": pid,
        "name": (data.get("name") or pid or "").strip(),
        "source_kind": src_kind,
        "source_preset_id": str(data.get("source_preset_id") or "").strip(),
        "remote_path": str(data.get("remote_path") or "").strip().rstrip("/") or "/",
        "sentinel_subdir": str(data.get("sentinel_subdir") or "").strip().strip("/"),
        "username": str(data.get("username") or "").strip(),
        "endpoints": {
            "primary": primary,
            "secondary": secondary,
            "active": active,
        },
        "rclone": {
            "size_only": bool(rc.get("size_only", True)),
            "disable_hashcheck": bool(rc.get("disable_hashcheck", True)),
            "transfers": _clamp_int(rc.get("transfers", 1), 1, 1, 8),
            "checkers": _clamp_int(rc.get("checkers", 4), 4, 1, 16),
            "delete_mode": del_mode,
            "max_delete": _clamp_int(rc.get("max_delete", 50), 50, 0, 10000),
        },
        "inherit_protected_dirs": bool(data.get("inherit_protected_dirs", True)),
        "local_excludes": excl_list,
    }


def validate_deploy_preset_for_save(data: dict) -> dict:
    """Validate deploy preset fields and persist any newly supplied password securely."""
    clean = normalize_deploy_preset(data)
    if not clean["source_preset_id"]:
        raise ValueError("A linked source preset (ROMs or BIOS) is required.")
    # Verify linked source preset exists and canonicalize its prefixed ID
    linked = presets.load_preset(clean["source_preset_id"], kind=clean["source_kind"])
    clean["source_preset_id"] = linked["id"]

    if not clean["remote_path"] or not clean["remote_path"].startswith("/"):
        raise ValueError("Remote path must be an absolute path on the console (e.g. /mnt/SDCARD/Roms).")
    if not clean["username"]:
        raise ValueError("SFTP username is required.")

    for ep_key in ("primary", "secondary"):
        ep = clean["endpoints"][ep_key]
        if ep["host"] and not config.HOST_RE.match(ep["host"]):
            raise ValueError(f"Invalid {ep_key} host: {ep['host']!r}")
        if ep["bwlimit"] and not config.BWLIMIT_RE.match(ep["bwlimit"]):
            raise ValueError(f"Invalid {ep_key} bandwidth limit: {ep['bwlimit']!r} (e.g. 5M, 500K).")
    if not clean["endpoints"]["primary"]["host"] and not clean["endpoints"]["secondary"]["host"]:
        raise ValueError("At least one SFTP host (LAN or Tailscale WAN) is required.")

    if clean["sentinel_subdir"] and (".." in Path(clean["sentinel_subdir"]).parts or "\\" in clean["sentinel_subdir"]):
        raise ValueError(f"Invalid sentinel subfolder: {clean['sentinel_subdir']!r}")

    # Optional password update or server-side copy from duplicated preset (never exposed)
    plain_pass = data.get("password")
    copy_from = str(data.get("copy_password_from") or "").strip()
    if isinstance(plain_pass, str) and plain_pass != "":
        set_deploy_password(clean["id"], plain_pass)
    elif data.get("clear_password") is True:
        delete_deploy_password(clean["id"])
    elif copy_from and copy_from != clean["id"] and not has_deploy_password(clean["id"]):
        try:
            copy_deploy_password(copy_from, clean["id"])
        except ValueError:
            pass

    return clean


presets.register_preset_kind("deploy", normalize_deploy_preset, validate_deploy_preset_for_save)


# ---------- Source Resolution, Subfolders & 3-Layer Exclusions ----------

def resolve_deploy_source(preset: dict) -> tuple[Path, dict]:
    """Resolve the local NAS projection directory and linked ROM/BIOS preset."""
    src_kind = preset.get("source_kind", "rom")
    src_pid = preset.get("source_preset_id", "")
    src_preset = presets.load_preset(src_pid, kind=src_kind)
    if src_kind == "bios":
        src_dir = config.resolve_bios_target_dir(src_preset["target_subdir"])
    else:
        src_dir = config.resolve_rom_target_dir(src_preset["target_subdir"])
    return src_dir, src_preset


def list_deploy_subfolders(preset: dict) -> list[str]:
    """List top-level system subfolders inside the linked projection directory for scoped pushes."""
    try:
        src_dir, _ = resolve_deploy_source(preset)
    except Exception:
        return []
    if not src_dir.is_dir():
        return []
    return sorted(
        p.name for p in src_dir.iterdir()
        if p.is_dir() and not p.name.startswith(".") and p.name not in config.PROTECTED_DIRS
    )


# ---------- 3-Layer Exclusion Builder & rclone SFTP Runner ----------

def compute_effective_excludes(preset: dict, subfolder: str = "") -> dict:
    """Compute the 3-layer rclone exclude rules (system + /data/protected-dirs/ + local)."""
    # Layer 1: system metadata & RetroBridge manifests (never synced or deleted remotely)
    # Layer 2: active /data/protected-dirs/*.conf packs anchored at '/<pat>/**' for root ROM pushes
    # Layer 3: per-console local exclusions (artwork, gamelists, saves); rclone runs with --ignore-case
    inherited: list[str] = []
    if preset.get("inherit_protected_dirs", True) and preset.get("source_kind", "rom") == "rom":
        try:
            _, src_preset = resolve_deploy_source(preset)
            excl_secs = src_preset.get("excluded_protection_sections") or []
            pats = mappings.load_protected_dir_patterns(excluded_sections=excl_secs)
            # Only root-level pushes need top-level protected folder exclusions
            if not subfolder:
                inherited = [f"/{pat}/**" for pat in pats]
        except Exception:
            inherited = []

    local_excl = list(preset.get("local_excludes") or [])
    combined: list[str] = []
    for rule in list(SYSTEM_EXCLUDES) + inherited + local_excl:
        if rule and rule not in combined:
            combined.append(rule)

    return {
        "system": list(SYSTEM_EXCLUDES),
        "inherited": inherited,
        "local": local_excl,
        "all": combined,
    }


def _resolve_endpoint(preset: dict, endpoint_key: str | None = None) -> tuple[str, dict]:
    """Select the active endpoint ('primary' or 'secondary') and validate its host."""
    eps = preset.get("endpoints") or {}
    key = endpoint_key if endpoint_key in ("primary", "secondary") else eps.get("active", "primary")
    ep = eps.get(key) or {}
    if not ep.get("host"):
        alt = "secondary" if key == "primary" else "primary"
        if (eps.get(alt) or {}).get("host"):
            raise ValueError(f"Endpoint '{key}' has no host configured.")
        raise ValueError("No SFTP host configured for this deploy target.")
    return key, ep


def _build_rclone_env(preset_id: str) -> dict[str, str]:
    """Build subprocess environment injecting obscured password via RCLONE_SFTP_PASS (never CLI args)."""
    env = os.environ.copy()
    env["HOME"] = "/tmp"
    rc_conf = Path("/tmp/retrobridge-rclone.conf")
    try:
        if not rc_conf.exists():
            rc_conf.write_text("", encoding="utf-8")
    except OSError:
        pass
    env["RCLONE_CONFIG"] = str(rc_conf)
    obscured = _get_obscured_password(preset_id)
    if obscured:
        env["RCLONE_SFTP_PASS"] = obscured
    return env


def _base_sftp_flags(preset: dict, ep: dict) -> list[str]:
    """Return common SFTP connection flags for rclone."""
    rc = preset.get("rclone") or {}
    flags = [
        "--sftp-host", ep["host"],
        "--sftp-port", str(ep["port"]),
        "--sftp-user", preset["username"],
        "--sftp-idle-timeout", "0",
        "--contimeout", "10s",
        "--timeout", "60s",
    ]
    if rc.get("disable_hashcheck", True):
        flags.append("--sftp-disable-hashcheck")
        flags.extend(["--sftp-shell-type", "none"])
    return flags


# ---------- SFTP Connection Test ----------

def test_sftp_connection(preset_id: str, endpoint_key: str | None = None) -> dict:
    """Test SFTP reachability and verify that `remote_path` exists on the console."""
    st = get_rclone_status()
    if not st["available"]:
        raise RuntimeError("rclone binary is not available in the container.")

    preset = presets.load_preset(preset_id, kind="deploy")
    ep_key, ep = _resolve_endpoint(preset, endpoint_key=endpoint_key)
    if not has_deploy_password(preset["id"]):
        raise ValueError("No SFTP password saved for this target. Enter a password and click Save first.")

    remote_root = preset["remote_path"].rstrip("/") or "/"
    cmd = [
        st["path"], "lsd", f":sftp:{remote_root}",
        "--max-depth", "1",
        *_base_sftp_flags(preset, ep),
    ]
    t0 = time.monotonic()
    res = subprocess.run(
        cmd,
        env=_build_rclone_env(preset["id"]),
        capture_output=True,
        text=True,
        timeout=20,
        check=False,
    )
    latency_ms = int((time.monotonic() - t0) * 1000)

    if res.returncode != 0:
        err = (res.stderr or res.stdout or f"rclone exit code {res.returncode}").strip()
        logging_store.append_log("deploy", "WARN", f"SFTP test failed for '{preset['id']}' ({ep['host']}:{ep['port']}): {err}")
        return {
            "ok": False,
            "endpoint": ep_key,
            "host": ep["host"],
            "port": ep["port"],
            "remote_path": remote_root,
            "latency_ms": latency_ms,
            "error": err,
        }

    dirs = []
    for ln in (res.stdout or "").splitlines():
        parts = ln.strip().split(None, 4)
        if len(parts) >= 5:
            dirs.append(parts[4])

    sentinel = preset.get("sentinel_subdir") or ""
    sentinel_ok = True
    if sentinel:
        sentinel_ok = any(d.lower() == sentinel.lower() for d in dirs)

    logging_store.append_log(
        "deploy",
        "INFO",
        f"SFTP test OK for '{preset['id']}' ({ep['host']}:{ep['port']}{remote_root}, {len(dirs)} folders, {latency_ms}ms)",
    )
    return {
        "ok": True,
        "endpoint": ep_key,
        "host": ep["host"],
        "port": ep["port"],
        "remote_path": remote_root,
        "latency_ms": latency_ms,
        "dirs_count": len(dirs),
        "sample_dirs": sorted(dirs)[:12],
        "sentinel_subdir": sentinel,
        "sentinel_ok": sentinel_ok,
    }


# ---------- Human-Readable Byte & Duration Formatters ----------

def _fmt_bytes(num: float | int) -> str:
    """Format a byte count into a compact human-readable string."""
    val = float(num or 0)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if abs(val) < 1024.0 or unit == "TiB":
            return f"{val:.1f} {unit}" if unit != "B" else f"{int(val)} B"
        val /= 1024.0
    return f"{val:.1f} TiB"


def _fmt_duration(seconds: float | int) -> str:
    """Format an elapsed duration cleanly (e.g. 12.4s, 6m11s, 1h04m12s)."""
    sec = max(0.0, float(seconds or 0.0))
    if sec < 60.0:
        return f"{sec:.1f}s"
    total = int(round(sec))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h}h{m:02d}m{s:02d}s" if h else f"{m}m{s:02d}s"


def _fmt_eta(seconds) -> str:
    """Format an ETA in seconds into mm:ss or hh:mm:ss."""
    if seconds is None:
        return "—"
    try:
        sec = max(0, int(seconds))
    except (TypeError, ValueError):
        return "—"
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}h{m:02d}m{s:02d}s" if h else f"{m}m{s:02d}s"


# ---------- rclone SFTP Sync / Dry-Run Pipeline Helpers ----------

def _preflight_deploy_target(
    preset: dict,
    src_root: Path,
    sub: str,
    ep_key: str,
    ep: dict,
    progress_cb: Callable | None,
    lang: str,
) -> tuple[Path, str]:
    """Validate local projection manifest/non-emptiness and verify remote SFTP path + optional sentinel."""
    if not src_root.is_dir():
        raise FileNotFoundError(f"Projection folder does not exist on NAS: {src_root}")
    expected_manifest = (
        config.BIOS_MANIFEST_NAME if preset.get("source_kind") == "bios" else config.ROM_MANIFEST_NAME
    )
    if not (src_root / expected_manifest).is_file():
        raise ValueError(
            f"Source folder '{src_root.name}' has no {expected_manifest}. Run Apply on the source preset first."
        )
    src_dir = (src_root / sub) if sub else src_root
    if not src_dir.is_dir():
        raise FileNotFoundError(f"Selected subfolder does not exist: {src_dir}")
    if not any(src_dir.iterdir()):
        raise ValueError(f"Refusing to sync empty source folder: {src_dir}")

    remote_root = preset["remote_path"].rstrip("/") or "/"
    remote_target = f"{remote_root}/{sub}" if sub else remote_root

    # Guardrail: verify remote SFTP reachability and sentinel folder before syncing
    fs.emit_progress(progress_cb, 3, i18n.t(lang, "deploy_checking_remote", host=ep["host"], port=ep["port"]))
    preflight = test_sftp_connection(preset["id"], endpoint_key=ep_key)
    if not preflight["ok"]:
        raise RuntimeError(f"Pre-flight SFTP check failed: {preflight.get('error', 'unreachable')}")
    if preflight.get("sentinel_subdir") and not preflight.get("sentinel_ok"):
        raise RuntimeError(
            f"Sentinel folder '{preflight['sentinel_subdir']}' not found in {remote_root}. "
            "Check that the console SD card is mounted."
        )
    return src_dir, remote_target


def _build_rclone_sync_cmd(
    rclone_path: str,
    preset: dict,
    ep: dict,
    src_dir: Path,
    remote_target: str,
    excludes: dict,
    apply: bool,
) -> tuple[list[str], str, str]:
    """Build the guarded `rclone copy/sync` argv (never passing `--delete-excluded` or plaintext passwords)."""
    rc = preset["rclone"]
    del_mode = rc.get("delete_mode", "after")
    rclone_verb = "copy" if del_mode == "none" else "sync"

    cmd = [
        rclone_path, rclone_verb,
        str(src_dir),
        f":sftp:{remote_target}",
        *_base_sftp_flags(preset, ep),
        "--transfers", str(rc.get("transfers", 1)),
        "--checkers", str(rc.get("checkers", 4)),
        "--use-json-log",
        "--log-level", "INFO",
        "--stats", "1s",
        "--stats-log-level", "NOTICE",
        "--ignore-case",
    ]
    if rc.get("size_only", True):
        cmd.append("--size-only")
    if rclone_verb == "sync":
        cmd.append("--delete-during" if del_mode == "during" else "--delete-after")
        max_del = int(rc.get("max_delete", 50) or 0)
        if max_del > 0:
            cmd.extend(["--max-delete", str(max_del)])
    if ep.get("bwlimit"):
        cmd.extend(["--bwlimit", ep["bwlimit"]])
    if not apply:
        cmd.append("--dry-run")
    for pat in excludes["all"]:
        cmd.extend(["--exclude", pat])
    return cmd, rclone_verb, del_mode


def _emit_rclone_stats_progress(
    stats: dict,
    apply: bool,
    counts: tuple[int, int, int],
    progress_cb: Callable | None,
    lang: str,
) -> None:
    """Translate an rclone JSON `stats` event into live percentage, throughput, ETA, and active filename."""
    b_done = int(stats.get("bytes") or 0)
    b_tot = int(stats.get("totalBytes") or 0)
    checks = int(stats.get("checks") or 0)
    tot_checks = int(stats.get("totalChecks") or 0)
    speed = float(stats.get("speed") or 0.0)
    eta = stats.get("eta")
    transferring = stats.get("transferring") or []
    cur_file = str(transferring[0].get("name") or "") if (transferring and isinstance(transferring[0], dict)) else ""
    cur_pct = int(transferring[0].get("percentage") or 0) if (transferring and isinstance(transferring[0], dict)) else 0

    if b_tot > 0:
        pct = max(8, min(99, int((b_done / b_tot) * 100)))
    elif tot_checks > 0:
        pct = max(8, min(95, int((checks / tot_checks) * 90)))
    else:
        pct = 12

    n_adds, n_updates, n_deletes = counts
    if apply and cur_file:
        prog_msg = f"{Path(cur_file).name} ({cur_pct}%) · {_fmt_bytes(b_done)} / {_fmt_bytes(b_tot)} · {_fmt_bytes(speed)}/s · ETA {_fmt_eta(eta)}"
    elif not apply:
        prog_msg = i18n.t(lang, "deploy_scanning", checks=checks, adds=n_adds, updates=n_updates, deletes=n_deletes, volume=_fmt_bytes(b_tot))
    else:
        prog_msg = f"{_fmt_bytes(b_done)} / {_fmt_bytes(b_tot)} · {_fmt_bytes(speed)}/s · ETA {_fmt_eta(eta)}"

    fs.emit_progress(
        progress_cb,
        pct,
        prog_msg,
        {
            "bytes": b_done,
            "total_bytes": b_tot,
            "speed": speed,
            "eta": eta,
            "current_file": cur_file,
            "current_file_pct": cur_pct,
            "checks": checks,
        },
    )


def _stream_rclone_process(
    cmd: list[str],
    preset_id: str,
    apply: bool,
    progress_cb: Callable | None,
    proc_cb: Callable | None,
    lang: str,
) -> tuple[int, float, dict, list[str], list[str], list[str], list[str], list[str], list[str]]:
    """Run `rclone` with `--use-json-log`, stream live progress events, and classify adds/updates/deletes."""
    adds, updates, deletes, errors, warnings, log_lines = [], [], [], [], [], []
    last_stats: dict = {}

    proc = subprocess.Popen(
        cmd,
        env=_build_rclone_env(preset_id),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )
    if proc_cb:
        proc_cb(proc)

    t0 = time.monotonic()
    try:
        assert proc.stdout is not None
        for raw_line in proc.stdout:
            line = raw_line.strip()
            if not line:
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                log_lines.append(line)
                continue

            stats = ev.get("stats")
            if isinstance(stats, dict):
                last_stats = stats
                _emit_rclone_stats_progress(stats, apply, (len(adds), len(updates), len(deletes)), progress_cb, lang)
                continue

            # Classify per-file JSON log events emitted in both dry-run and live push modes
            level = str(ev.get("level") or "").lower()
            msg = str(ev.get("msg") or "").strip()
            obj = str(ev.get("object") or "").strip()
            skipped = str(ev.get("skipped") or "").strip().lower()
            low_msg = msg.lower()

            if obj:
                if skipped == "copy" or "skipped copy" in low_msg or "copied (new)" in low_msg:
                    adds.append(obj)
                elif skipped == "update" or "copied (replaced existing)" in low_msg:
                    updates.append(obj)
                elif skipped == "delete" or "skipped delete" in low_msg or low_msg == "deleted":
                    deletes.append(obj)
            if level == "error":
                errors.append(f"{obj + ': ' if obj else ''}{msg}")
            elif level == "warning":
                warnings.append(f"{obj + ': ' if obj else ''}{msg}")
            if msg and len(log_lines) < 500:
                log_lines.append(f"[{level.upper() or 'INFO'}] {obj + ' — ' if obj else ''}{msg}")

        rc_code = proc.wait()
    finally:
        if proc_cb:
            proc_cb(None)

    return rc_code, round(time.monotonic() - t0, 2), last_stats, adds, updates, deletes, warnings, errors, log_lines


def _build_deploy_report_dict(
    preset: dict, ep_key: str, ep: dict, src_dir: Path, remote_target: str, sub: str,
    rclone_verb: str, del_mode: str, excludes: dict, elapsed: float, last_stats: dict,
    adds: list[str], updates: list[str], deletes: list[str], warnings: list[str],
    errors: list[str], log_lines: list[str], apply: bool, was_cancelled: bool, lang: str,
) -> dict:
    """Assemble and log the final structured SFTP deploy report dictionary with localized text."""
    b_done, b_tot = int(last_stats.get("bytes") or 0), int(last_stats.get("totalBytes") or 0)
    mode_str = "CANCELLED" if was_cancelled else ("PUSH" if apply else "DRY-RUN")
    logging_store.append_log(
        "deploy", "WARN" if was_cancelled else ("ERROR" if errors else "INFO"),
        f"[{mode_str}] target='{preset['id']}' ({ep['host']}:{ep['port']}{remote_target}) "
        f"+{len(adds)} ~{len(updates)} -{len(deletes)} bytes={b_done}/{b_tot} elapsed={elapsed}s errors={len(errors)}",
    )
    rep = {
        "mode": mode_str, "kind": "deploy", "cancelled": was_cancelled,
        "preset_id": preset["id"], "preset_name": preset.get("name") or preset["id"],
        "endpoint": ep_key, "host": ep["host"], "port": ep["port"],
        "source_dir": str(src_dir), "remote_target": remote_target, "subfolder": sub,
        "rclone_verb": rclone_verb, "delete_mode": del_mode, "excludes": excludes, "elapsed": elapsed,
        "summary": {
            "adds": len(adds), "updates": len(updates), "deletes": len(deletes),
            "checks": int(last_stats.get("checks") or 0), "bytes": b_done, "total_bytes": b_tot,
            "speed": float(last_stats.get("speed") or 0.0), "errors": len(errors),
        },
        "adds": adds, "updates": updates, "deletes": deletes,
        "warnings": warnings, "errors": errors, "log_tail": log_lines[-120:],
    }
    rep["report_text"] = format_deploy_report(rep, lang=lang)
    return rep


def run_deploy_sync(
    preset_id: str,
    apply: bool = False,
    subfolder: str = "",
    endpoint_key: str | None = None,
    progress_cb: Callable | None = None,
    proc_cb: Callable | None = None,
    cancel_check: Callable[[], bool] | None = None,
    lang: str = "en",
) -> dict:
    """Execute an rclone SFTP dry-run or live push with pre-flight guardrails and structured JSON progress."""
    l = i18n.norm_lang(lang)
    st = get_rclone_status()
    if not st["available"]:
        raise RuntimeError("rclone binary is not available in the container.")

    preset = presets.load_preset(preset_id, kind="deploy")
    ep_key, ep = _resolve_endpoint(preset, endpoint_key=endpoint_key)
    if not has_deploy_password(preset["id"]):
        raise ValueError("No SFTP password saved for this target. Enter a password and click Save first.")

    src_root, _ = resolve_deploy_source(preset)
    sub = config.validate_sys_dirname(subfolder) if (subfolder or "").strip().strip("/") else ""

    with fs.target_lock(src_root, f"DEPLOY {'PUSH' if apply else 'DRY-RUN'} ({preset['id']})"):
        # Stage 1: Local manifest/non-empty checks + remote SFTP/sentinel pre-flight
        src_dir, remote_target = _preflight_deploy_target(preset, src_root, sub, ep_key, ep, progress_cb, l)
        if cancel_check and cancel_check():
            return {"cancelled": True, "mode": "PUSH" if apply else "DRY-RUN"}

        # Stage 2: Assemble 3-layer exclusions and guarded rclone command
        excludes = compute_effective_excludes(preset, subfolder=sub)
        cmd, rclone_verb, del_mode = _build_rclone_sync_cmd(st["path"], preset, ep, src_dir, remote_target, excludes, apply)
        fs.emit_progress(progress_cb, 6, i18n.t(l, "deploy_running", verb=rclone_verb, dry_suffix="" if apply else i18n.t(l, "deploy_dry_suffix")))

        # Stage 3: Execute rclone subprocess and stream structured progress
        rc_code, elapsed, last_stats, adds, updates, deletes, warnings, errors, log_lines = _stream_rclone_process(
            cmd, preset["id"], apply, progress_cb, proc_cb, l
        )
        was_cancelled = bool(cancel_check and cancel_check())
        if not was_cancelled and rc_code != 0:
            errors.append(f"rclone exited with code {rc_code}")

        return _build_deploy_report_dict(
            preset, ep_key, ep, src_dir, remote_target, sub, rclone_verb, del_mode,
            excludes, elapsed, last_stats, adds, updates, deletes, warnings, errors,
            log_lines, apply, was_cancelled, l,
        )


def format_deploy_report(rep: dict, max_items: int = 120, lang: str = "en") -> str:
    """Format an rclone SFTP deploy report into a readable localized text summary."""
    l = i18n.norm_lang(lang)
    s = rep["summary"]
    lines = [
        f"=== [{rep['mode']} SFTP] {rep['preset_name']} ({rep['preset_id']}) ===",
        f"{i18n.t(l, 'deploy_rep_source')}   : {rep['source_dir']}",
        f"{i18n.t(l, 'deploy_rep_remote')}  : sftp://{rep['host']}:{rep['port']}{rep['remote_target']}",
        f"{i18n.t(l, 'deploy_rep_mode')}     : rclone {rep['rclone_verb']} (delete={rep['delete_mode']}) · {_fmt_duration(rep['elapsed'])}",
        f"{i18n.t(l, 'deploy_rep_changes')} : +{s['adds']} add  ~{s['updates']} upd  -{s['deletes']} del | {s['checks']} checked",
        f"{i18n.t(l, 'deploy_rep_volume')}   : {_fmt_bytes(s['bytes'])} / {_fmt_bytes(s['total_bytes'])} ({_fmt_bytes(s['speed'])}/s)",
    ]
    excl = rep.get("excludes") or {}
    lines.append(
        f"{i18n.t(l, 'deploy_rep_excludes')} : "
        f"{len(excl.get('system', []))} sys + {len(excl.get('inherited', []))} protected-dirs + {len(excl.get('local', []))} local"
    )
    if rep.get("cancelled"):
        lines.append(i18n.t(l, "deploy_rep_cancelled"))
    for w in rep.get("warnings", []):
        lines.append(f"WARNING: {w}")
    for e in rep.get("errors", []):
        lines.append(f"ERROR: {e}")

    sections = [
        (i18n.t(l, "rep_sec_deletes"), rep.get("deletes", [])),
        (i18n.t(l, "rep_sec_adds"), rep.get("adds", [])),
        (i18n.t(l, "rep_sec_updates"), rep.get("updates", [])),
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
    """Test or execute an SFTP deployment preset directly from the command line."""
    from scripts import project_bios, project_roms  # noqa: F401 - register rom/bios preset kinds

    parser = argparse.ArgumentParser(description="RetroBridge CLI: SFTP deployment via rclone.")
    parser.add_argument("preset_id", help="Deploy preset ID (e.g. deploy-rom-my-handheld)")
    parser.add_argument("--test", action="store_true", help="Test SFTP connectivity only")
    parser.add_argument("--push", action="store_true", help="Execute live push (default: --dry-run)")
    parser.add_argument("--endpoint", choices=["primary", "secondary"], default=None, help="Override active endpoint")
    parser.add_argument("--subfolder", default="", help="Restrict push to a single system subfolder")
    parser.add_argument("--lang", default="en", choices=["en", "es", "fr"], help="Report language")
    args = parser.parse_args()

    config.validate_startup_config()
    if args.test:
        res = test_sftp_connection(args.preset_id, endpoint_key=args.endpoint)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        sys.exit(0 if res.get("ok") else 1)

    rep = run_deploy_sync(
        args.preset_id,
        apply=args.push,
        subfolder=args.subfolder,
        endpoint_key=args.endpoint,
        lang=args.lang,
    )
    print(rep.get("report_text") or json.dumps(rep.get("summary", {}), indent=2))
    if rep.get("errors"):
        sys.exit(1)


if __name__ == "__main__":
    main()
