# SPDX-License-Identifier: GPL-3.0-or-later
"""
RetroBridge Core — Filesystem Helpers, Atomic Writes & Per-Target Mutual Exclusion Locks

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
"""

import contextlib
import hashlib
import os
import threading
from pathlib import Path

from core import config


class TargetBusyError(RuntimeError):
    """Raised when a projection or SFTP deploy is already running on the same target directory."""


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
                if (name.startswith(".") and name.endswith(".tmp")) or name.startswith(".retrobridge-write-test-") or name.startswith(".retrobridge-hl-test-"):
                    found.append(item)
        except OSError:
            pass
    return found


def is_junk_file(path: Path) -> bool:
    """Return True if a file is OS metadata noise (.DS_Store, Thumbs.db, ._*, etc.)."""
    return path.name in config.IGNORE_FILES or path.name.startswith("._")


def is_dir_writable(directory: Path) -> tuple[bool, str]:
    """Test write access inside `directory` without altering permissions (preserves Synology ACLs)."""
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


# ---------- Hardlink, Digest & Directory Cleanup Helpers ----------

def same_inode(a: Path, b: Path) -> bool:
    """Return True if two paths refer to the exact same filesystem inode (hardlink check)."""
    try:
        sa, sb = a.stat(), b.stat()
        return sa.st_ino == sb.st_ino and sa.st_dev == sb.st_dev
    except OSError:
        return False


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
