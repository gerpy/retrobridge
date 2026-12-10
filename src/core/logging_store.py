# SPDX-License-Identifier: GPL-3.0-or-later
"""
RetroBridge Core — Persistent Application Logging with Rotation

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
"""

import os
import threading
from datetime import datetime

from core import config

_log_lock = threading.Lock()


# When running under server.py (RETROBRIDGE_SUPERVISED=1), stdout is already tee'd
# into LOG_FILE by the supervisor, avoiding duplicate log lines.
def append_log(source: str, level: str, message: str) -> None:
    """Timestamp and log an entry (via supervisor stdout when supervised, or directly to LOG_FILE)."""
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"{ts} [{level.upper()}] [{source}] {message}"
    try:
        print(line, flush=True)
    except Exception:
        pass
    if os.environ.get("RETROBRIDGE_SUPERVISED") == "1":
        return
    try:
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        with _log_lock:
            if config.LOG_FILE.is_file() and config.LOG_FILE.stat().st_size >= config.MAX_LOG_BYTES:
                backup = config.LOG_FILE.with_name("retrobridge.log.1")
                if backup.is_file():
                    backup.unlink()
                config.LOG_FILE.replace(backup)
            with config.LOG_FILE.open("a", encoding="utf-8", errors="replace") as fh:
                fh.write(line + "\n")
    except Exception:
        pass


def read_logs(tail: int = 250) -> dict:
    """Read the last `tail` lines from /data/retrobridge.log along with file metadata."""
    tail = max(10, min(int(tail or 250), 2000))
    if not config.LOG_FILE.is_file():
        return {
            "exists": False,
            "path": str(config.LOG_FILE),
            "size_bytes": 0,
            "total_lines": 0,
            "lines": [],
        }
    try:
        raw = config.LOG_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
        size = config.LOG_FILE.stat().st_size
    except OSError as exc:
        return {"exists": False, "path": str(config.LOG_FILE), "size_bytes": 0, "total_lines": 0, "lines": [f"Read error: {exc}"]}
    return {
        "exists": True,
        "path": str(config.LOG_FILE),
        "size_bytes": size,
        "total_lines": len(raw),
        "lines": raw[-tail:],
    }


def clear_logs() -> None:
    """Truncate the persistent log file and record the reset event."""
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    with _log_lock:
        config.LOG_FILE.write_text("", encoding="utf-8")
        backup = config.LOG_FILE.with_name("retrobridge.log.1")
        if backup.is_file():
            backup.unlink()
    append_log("system", "INFO", "Logs cleared by user.")


# Concatenate previous rotation (.log.1) and active log with a diagnostic header
def build_log_download() -> tuple[str, bytes]:
    """Build a downloadable diagnostic log export (previous rotation + current log)."""
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    fname = f"retrobridge-logs-{ts}.log"
    header = [
        "=" * 60,
        f"RetroBridge v{config.APP_VERSION} Diagnostic Log Export — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"ROMM_URL   : {config.ROMM_URL}",
        f"ROMS_ROOT  : {config.ROMS_ROOT}",
        f"BIOS_ROOT  : {config.BIOS_ROOT}",
        f"UID:GID    : {os.getuid()}:{os.getgid()}",
        "=" * 60,
        "",
    ]
    parts = ["\n".join(header)]
    backup = config.LOG_FILE.with_name("retrobridge.log.1")
    for fp in (backup, config.LOG_FILE):
        if fp.is_file():
            parts.append(fp.read_text(encoding="utf-8", errors="replace"))
    return fname, "\n".join(parts).encode("utf-8")
