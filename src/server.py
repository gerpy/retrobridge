#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""
RetroBridge v0.9.0 — Managed Supervisor, Startup Validator & Persistent Log Capture

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
Description      : Validates required environment variables, seeds default OS mappings
                   into /data/mappings on first boot (without overwriting or restoring
                   user-edited/deleted files), launches web.py with log capture and
                   512 KB rotation, and optionally hot-reloads when AUTO_RELOAD=1.
"""

import os
import re
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from core import config, mappings
from scripts import deploy_sftp

DATA_DIR = config.DATA_DIR
LOG_FILE = config.LOG_FILE
MAX_LOG_BYTES = config.MAX_LOG_BYTES
WATCH_EXTS = {".py", ".html", ".css", ".js", ".json"}
POLL_INTERVAL = 1.0
TS_PREFIX_RE = re.compile(r"^20\d{2}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}")

_log_lock = threading.Lock()


def write_log_line(raw_line: str) -> None:
    """Timestamp a log line (if needed), echo to stdout, and append to disk with rotation."""
    line = raw_line.rstrip("\r\n")
    if not line:
        return
    if not TS_PREFIX_RE.match(line):
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"{ts} {line}"
    try:
        sys.stdout.write(line + "\n")
        sys.stdout.flush()
    except Exception:
        pass
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with _log_lock:
            if LOG_FILE.is_file() and LOG_FILE.stat().st_size >= MAX_LOG_BYTES:
                backup = LOG_FILE.with_name("retrobridge.log.1")
                if backup.is_file():
                    backup.unlink()
                LOG_FILE.replace(backup)
            with LOG_FILE.open("a", encoding="utf-8", errors="replace") as fh:
                fh.write(line + "\n")
    except Exception:
        pass


def snapshot_mtimes() -> dict[str, tuple[int, int, int]]:
    """Recursively return a {relpath: (mtime_ns, size, inode)} map for watched files in APP_DIR."""
    state: dict[str, tuple[int, int, int]] = {}
    if not APP_DIR.is_dir():
        return state
    for p in APP_DIR.rglob("*"):
        if "__pycache__" in p.parts:
            continue
        if p.is_file() and p.suffix in WATCH_EXTS and not p.name.startswith("."):
            try:
                st = p.stat()
                state[p.relative_to(APP_DIR).as_posix()] = (st.st_mtime_ns, st.st_size, st.st_ino)
            except OSError:
                pass
    return state


def _pump_output(proc: subprocess.Popen) -> None:
    """Continuously drain the worker's merged stdout/stderr pipe into the logger."""
    if proc.stdout is None:
        return
    try:
        for line in proc.stdout:
            write_log_line(line)
    except Exception:
        pass


def start_worker() -> subprocess.Popen:
    """Spawn web.py in unbuffered mode with RETROBRIDGE_SUPERVISED=1 and attach log capture."""
    env = os.environ.copy()
    env["RETROBRIDGE_SUPERVISED"] = "1"
    proc = subprocess.Popen(
        [sys.executable, "-u", str(APP_DIR / "web.py")],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
        env=env,
    )
    threading.Thread(target=_pump_output, args=(proc,), daemon=True).start()
    return proc


def main() -> None:
    """Validate configuration, seed defaults, and supervise the web worker until SIGTERM/SIGINT."""
    try:
        config.validate_startup_config()
    except RuntimeError as exc:
        for ln in str(exc).splitlines():
            write_log_line(f"[ERROR] [supervisor] {ln}")
        sys.exit(1)

    try:
        seeded_maps = mappings.ensure_mappings_seeded()
        if seeded_maps:
            write_log_line(f"[INFO] [supervisor] Seeded {len(seeded_maps)} default OS mapping(s) into {config.MAPPINGS_DIR}")
        seeded_prot = mappings.ensure_protected_dirs_seeded()
        if seeded_prot:
            write_log_line(f"[INFO] [supervisor] Seeded {len(seeded_prot)} default protected folder pack(s) into {config.PROTECTED_DIRS_DIR}")
        seeded_tpl = deploy_sftp.ensure_deploy_templates_seeded()
        if seeded_tpl:
            write_log_line(f"[INFO] [supervisor] Seeded {len(seeded_tpl)} default deploy template(s) into {config.DEPLOY_TEMPLATES_DIR}")
    except Exception as exc:
        write_log_line(f"[WARN] [supervisor] Could not seed default templates into {config.DATA_DIR}: {exc}")

    reload_mode = "enabled (dev mode)" if config.AUTO_RELOAD else "disabled (production mode)"
    write_log_line(f"[INFO] [supervisor] RetroBridge v{config.APP_VERSION} supervisor starting (auto-reload: {reload_mode})...")
    proc = start_worker()
    last_state = snapshot_mtimes() if config.AUTO_RELOAD else {}

    def handle_sig(_signum, _frame):
        """Gracefully terminate the web worker child process on SIGTERM/SIGINT before exiting."""
        write_log_line("[INFO] [supervisor] Stopping RetroBridge...")
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        sys.exit(0)

    signal.signal(signal.SIGTERM, handle_sig)
    signal.signal(signal.SIGINT, handle_sig)

    while True:
        time.sleep(POLL_INTERVAL)
        if config.AUTO_RELOAD:
            current_state = snapshot_mtimes()
            if current_state != last_state:
                changed = sorted(
                    k for k in set(current_state) | set(last_state)
                    if current_state.get(k) != last_state.get(k)
                )
                write_log_line(
                    f"[INFO] [supervisor] File change detected ({', '.join(changed)}), reloading worker..."
                )
                last_state = current_state
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                proc = start_worker()
                continue
        if proc.poll() is not None:
            write_log_line(
                f"[WARN] [supervisor] Worker exited (code={proc.returncode}), restarting in 2s..."
            )
            time.sleep(2)
            proc = start_worker()


if __name__ == "__main__":
    main()
