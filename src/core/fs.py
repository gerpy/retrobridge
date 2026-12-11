# SPDX-License-Identifier: GPL-3.0-or-later
"""
RetroBridge Core — Filesystem Helpers, Atomic Writes, Hardlink Probes & Locks

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
"""

import contextlib
import errno
import hashlib
import json
import os
import threading
from pathlib import Path

from core import config


class TargetBusyError(RuntimeError):
    """Raised when a projection or SFTP deploy is already running on the same target directory."""


class HardlinkUnavailableError(RuntimeError):
    """Raised when pre-flight verification proves os.link() cannot work between Master and Projections."""

    def __init__(self, message: str, diagnostic: dict):
        """Store the human-readable error message alongside the structured hardlink diagnostic."""
        super().__init__(message)
        self.diagnostic = diagnostic


# In-memory map of active target_dir -> operation label preventing concurrent writes
_target_locks_guard = threading.Lock()
_active_targets: dict[str, str] = {}


@contextlib.contextmanager
def target_lock(target_dir: Path, operation: str):
    """Prevent concurrent ROM/BIOS projection and SFTP Push on the same directory."""
    key = str(target_dir.resolve())
    with _target_locks_guard:
        holder = _active_targets.get(key)
        if holder is not None:
            raise TargetBusyError(
                f"Target '{target_dir.name}' is currently locked by another operation ({holder})."
            )
        _active_targets[key] = operation
    try:
        yield
    finally:
        with _target_locks_guard:
            _active_targets.pop(key, None)


def list_active_target_locks() -> dict[str, str]:
    """Return a snapshot of currently locked target directories."""
    with _target_locks_guard:
        return dict(_active_targets)


def force_clear_all_locks() -> list[str]:
    """Forcefully clear all in-memory target directory locks (emergency recovery)."""
    with _target_locks_guard:
        cleared = [f"{k} ({v})" for k, v in _active_targets.items()]
        _active_targets.clear()
        return cleared


def scan_temp_files() -> list[Path]:
    """Locate leftover RetroBridge temporary files (.*.tmp, write probes, /tmp rclone conf)."""
    found: list[Path] = []
    rc_conf = Path("/tmp/retrobridge-rclone.conf")
    if rc_conf.is_file():
        found.append(rc_conf)

    scan_dirs = [
        config.PRESETS_DIR,
        config.DATA_DIR,
        config.MAPPINGS_DIR,
        config.PROTECTED_DIRS_DIR,
        config.DEPLOY_TEMPLATES_DIR,
        config.PROJECTIONS_DIR,
        config.BIOS_PROJECTIONS_DIR,
    ]
    for d in scan_dirs:
        if not d.is_dir():
            continue
        try:
            for item in d.iterdir():
                if not item.is_file():
                    continue
                name = item.name
                if (
                    (name.startswith(".") and name.endswith(".tmp"))
                    or name.startswith(".retrobridge-write-test-")
                    or name.startswith(".retrobridge-hl-test-")
                ):
                    found.append(item)
        except OSError:
            pass
    return found


def is_junk_file(path: Path) -> bool:
    """Return True if a file is OS metadata noise (.DS_Store, Thumbs.db, ._*, etc.)."""
    return path.name in config.IGNORE_FILES or path.name.startswith("._")


def is_dir_writable(directory: Path) -> tuple[bool, str]:
    """Test write access inside `directory` without altering permissions (preserves NAS ACLs)."""
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe = directory / f".retrobridge-write-test-{os.getpid()}"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True, "ok"
    except Exception as exc:
        return False, str(exc)


# ---------- Crash-Safe Atomic File Writes (Sibling Temp + os.replace) ----------

def write_atomic_text(path: Path, text: str) -> None:
    """Atomically write UTF-8 text to disk via a sibling temporary file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".{path.name}.tmp"
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def write_atomic_bytes(path: Path, data: bytes) -> None:
    """Atomically write raw bytes to disk via a sibling temporary file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".{path.name}.tmp"
    tmp.write_bytes(data)
    os.replace(tmp, path)


# ---------- Update-Safe One-Time Seeding (.seeded.json) ----------

SEED_MANIFEST_NAME = ".seeded.json"


def read_seeded_names(target_dir: Path) -> set[str]:
    """Read the set of bundled default filenames already seeded into `target_dir`."""
    mp = target_dir / SEED_MANIFEST_NAME
    if not mp.is_file():
        return set()
    try:
        data = json.loads(mp.read_text(encoding="utf-8", errors="replace"))
        if isinstance(data, dict) and isinstance(data.get("seeded"), list):
            return {str(x).strip() for x in data["seeded"] if str(x).strip()}
    except Exception:
        pass
    return set()


def write_seeded_names(target_dir: Path, names: set[str]) -> None:
    """Atomically persist the `.seeded.json` manifest inside `target_dir`."""
    payload = {
        "schema_version": 1,
        "seeded": sorted(n for n in names if n),
    }
    write_atomic_text(
        target_dir / SEED_MANIFEST_NAME,
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
    )


def seed_directory_from_defaults(
    defaults_dir: Path,
    target_dir: Path,
    suffix: str,
) -> list[str]:
    """Copy unseen bundled defaults matching `suffix` into `target_dir` once.

    Guarantees update safety across `git pull`:
      - Existing user-edited files are never overwritten.
      - User-deleted or renamed files remain recorded in `.seeded.json` and are never resurrected.
      - Brand-new bundled defaults added in future releases are copied once automatically.
      - Documentation files such as README.md are ignored because `suffix` filters strictly.
    """
    if not defaults_dir.is_dir():
        return []

    target_dir.mkdir(parents=True, exist_ok=True)
    seeded = read_seeded_names(target_dir)
    manifest_existed = (target_dir / SEED_MANIFEST_NAME).is_file()
    existing_names = {p.name for p in target_dir.glob(f"*{suffix}") if p.is_file()}

    copied: list[str] = []
    changed = not manifest_existed

    for src in sorted(defaults_dir.glob(f"*{suffix}")):
        if not src.is_file():
            continue
        name = src.name
        if name in seeded:
            continue
        dst = target_dir / name
        if name not in existing_names:
            write_atomic_text(dst, src.read_text(encoding="utf-8", errors="replace"))
            copied.append(name)
        seeded.add(name)
        changed = True

    if changed:
        write_seeded_names(target_dir, seeded)

    return copied


def restore_missing_defaults(
    defaults_dir: Path,
    target_dir: Path,
    suffix: str,
) -> list[str]:
    """Copy back only bundled defaults matching `suffix` that are currently absent from `target_dir`."""
    if not defaults_dir.is_dir():
        return []

    target_dir.mkdir(parents=True, exist_ok=True)
    seeded = read_seeded_names(target_dir)
    restored: list[str] = []

    for src in sorted(defaults_dir.glob(f"*{suffix}")):
        if not src.is_file():
            continue
        dst = target_dir / src.name
        if not dst.exists():
            write_atomic_text(dst, src.read_text(encoding="utf-8", errors="replace"))
            restored.append(src.name)
        seeded.add(src.name)

    write_seeded_names(target_dir, seeded)
    return restored


# ---------- Hardlink Probe, Digest & Directory Cleanup Helpers ----------

def same_inode(a: Path, b: Path) -> bool:
    """Return True if two paths refer to the exact same filesystem inode (hardlink check)."""
    try:
        sa, sb = a.stat(), b.stat()
        return sa.st_ino == sb.st_ino and sa.st_dev == sb.st_dev
    except OSError:
        return False


def check_rom_hardlinks() -> dict:
    """Verify that zero-copy os.link() hardlinks actually work between MASTER_DIR and PROJECTIONS_DIR.

    Performs both st_dev comparison and a real os.link() probe against a sample file from
    MASTER_DIR so separate Docker bind mounts, separate NAS shared folders / Btrfs subvolumes,
    and permission errors are caught deterministically before projection starts.
    """
    master = config.MASTER_DIR
    proj = config.PROJECTIONS_DIR
    details: list[str] = []
    result: dict = {
        "ok": False,
        "status": "fail",
        "reason": "",
        "master_dir": str(master),
        "projections_dir": str(proj),
        "master_dev": None,
        "projections_dev": None,
        "details": details,
        "error": "",
    }

    if not master.is_dir():
        msg = f"ROMs Master directory not found: {master}"
        details.append(msg)
        result["reason"] = "master_missing"
        result["error"] = msg
        return result

    try:
        proj.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        msg = f"Cannot create/access ROMs Projections directory ({proj}): {exc}"
        details.append(msg)
        result["reason"] = "projections_unwritable"
        result["error"] = msg
        return result

    try:
        dev_m = master.stat().st_dev
        dev_p = proj.stat().st_dev
        result["master_dev"] = dev_m
        result["projections_dev"] = dev_p
        details.append(f"Master ({master}) st_dev={dev_m} | Projections ({proj}) st_dev={dev_p}")
    except OSError as exc:
        msg = f"Unable to stat Master/Projections directories: {exc}"
        details.append(msg)
        result["reason"] = "stat_error"
        result["error"] = msg
        return result

    if dev_m != dev_p:
        msg = (
            f"Different filesystems or NAS subvolumes detected (Master st_dev={dev_m} != "
            f"Projections st_dev={dev_p}). Zero-copy hardlinks require both folders on the "
            "same filesystem / shared folder and mounted under a single Docker volume."
        )
        details.append(msg)
        result["reason"] = "cross_device"
        result["error"] = msg
        return result

    sample = next((f for f in master.rglob("*") if f.is_file() and not is_junk_file(f)), None)
    if sample is None:
        details.append(f"No sample ROM file found in {master} to probe os.link().")
        result["ok"] = True
        result["status"] = "warn"
        result["reason"] = "empty_master"
        return result

    probe = proj / f".retrobridge-hl-test-{os.getpid()}-{threading.get_ident()}"
    try:
        if probe.exists():
            probe.unlink()
        os.link(sample, probe)
        same = same_inode(sample, probe)
        probe.unlink()
        if same:
            details.append(f"os.link() succeeded with shared inode ({sample.name}).")
            result["ok"] = True
            result["status"] = "ok"
            result["reason"] = "ok"
            return result
        msg = "os.link() created a file with a different inode (filesystem does not share hardlink inodes)."
        details.append(msg)
        result["reason"] = "different_inode"
        result["error"] = msg
        return result
    except OSError as exc:
        try:
            if probe.exists():
                probe.unlink()
        except OSError:
            pass
        if exc.errno == errno.EXDEV:
            result["reason"] = "cross_device"
            msg = (
                f"os.link() failed with EXDEV (cross-device link): {exc}. "
                "Master and Projections are on different mount points, Docker volumes, or NAS Btrfs shared folders."
            )
        elif exc.errno in (errno.EACCES, errno.EPERM):
            result["reason"] = "permission_denied"
            msg = f"os.link() failed with permission error: {exc}. Verify PUID:PGID matches RomM and NAS ACLs."
        else:
            result["reason"] = "link_failed"
            msg = f"os.link() failed: {exc}"
        details.append(msg)
        result["error"] = msg
        return result


def ensure_rom_hardlinks_ready() -> dict:
    """Run check_rom_hardlinks() and raise HardlinkUnavailableError if hardlinks cannot work."""
    diag = check_rom_hardlinks()
    if diag["status"] == "fail":
        raise HardlinkUnavailableError(diag["error"] or "Hardlinks unavailable between ROMs Master and Projections.", diag)
    return diag


def file_md5(path: Path) -> str:
    """Stream a file in 256 KB chunks and return its lowercase hexadecimal MD5 digest."""
    h = hashlib.md5()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(262144), b""):
            h.update(chunk)
    return h.hexdigest()


def prune_empty_dirs(root: Path, subdirs: set[str] | None = None) -> None:
    """Remove empty directories beneath `root` (or selected top-level subdirs), skipping protected folders."""
    if not root.is_dir():
        return
    if subdirs is None:
        roots = [root]
    else:
        roots = [root / s for s in sorted(subdirs) if (root / s).is_dir()]

    for start in roots:
        for dirpath, _, _ in os.walk(start, topdown=False):
            p = Path(dirpath)
            if p == root or p.name in config.PROTECTED_DIRS:
                continue
            try:
                if not any(p.iterdir()):
                    p.rmdir()
            except OSError:
                pass


def emit_progress(progress_cb, percent: int, message: str, extra: dict | None = None) -> None:
    """Safely invoke an optional progress callback with clamped 0..100 percentage."""
    if progress_cb is None:
        return
    pct = max(0, min(100, int(percent)))
    try:
        if extra is not None:
            progress_cb(pct, message, extra)
        else:
            progress_cb(pct, message)
    except TypeError:
        try:
            progress_cb(pct, message)
        except Exception:
            pass
    except Exception:
        pass
