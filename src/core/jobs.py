# SPDX-License-Identifier: GPL-3.0-or-later
"""
RetroBridge Core — Resilient Single-Job Engine, Disk Persistence & Crash Recovery

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
Description      : Enforces a strict global single-job lock (no two projections
                   or SFTP pushes can overlap), persists job state to
                   /data/jobs-state.json so page reloads reconnect seamlessly,
                   reaps orphaned jobs after container restarts, and provides
                   safe & forced maintenance recovery helpers.
"""

import json
import os
import signal
import subprocess
import threading
import time
import traceback
import uuid
from pathlib import Path
from typing import Any, Callable

from core import config, fs, i18n, logging_store

_jobs_lock = threading.Lock()
_jobs: dict[str, dict[str, Any]] = {}
_loaded = False
_last_persist_ts = 0.0
MAX_STORED_JOBS = 16


class JobBusyError(RuntimeError):
    """Raised when attempting to start a new job or edit a preset while a job is already running."""


# ---------- Orphan Subprocess Inspection & Safe Termination ----------

def _kill_pid_if_rclone(pid: int) -> bool:
    """Terminate an orphaned subprocess PID only if /proc/<pid>/cmdline confirms it is rclone."""
    if not pid or pid <= 1 or pid == os.getpid():
        return False
    cmdline_p = Path(f"/proc/{pid}/cmdline")
    if not cmdline_p.is_file():
        return False
    try:
        cmdline = cmdline_p.read_bytes().decode("utf-8", errors="ignore")
        if "rclone" not in cmdline:
            return False
        os.kill(pid, signal.SIGTERM)
        time.sleep(0.4)
        try:
            os.kill(pid, 0)
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass
        return True
    except OSError:
        return False


def find_orphan_rclone_pids() -> list[int]:
    """Scan /proc for any running rclone processes owned by our UID."""
    proc_root = Path("/proc")
    if not hasattr(os, "getuid") or not proc_root.is_dir():
        return []
    my_uid = os.getuid()
    pids: list[int] = []
    for entry in proc_root.iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        if pid == os.getpid():
            continue
        try:
            if entry.stat().st_uid != my_uid:
                continue
            cmdline = (entry / "cmdline").read_bytes().decode("utf-8", errors="ignore")
            if "rclone" in cmdline:
                pids.append(pid)
        except OSError:
            continue
    return pids


# ---------- Persistent Job State (/data/jobs-state.json) for Browser Reconnect ----------

def _serialize_job_unlocked(j: dict[str, Any], include_result: bool = True) -> dict[str, Any]:
    """Build a JSON-serializable snapshot of a job (caller must hold _jobs_lock)."""
    now_epoch = time.time()
    end_epoch = j["finished_at_epoch"] if j["finished_at_epoch"] is not None else now_epoch
    snap: dict[str, Any] = {
        "job_id": j["job_id"],
        "kind": j["kind"],
        "source_kind": j.get("source_kind"),
        "preset_id": j["preset_id"],
        "linked_preset_id": j.get("linked_preset_id"),
        "mode": j.get("mode") or "",
        "label": j.get("label") or j["preset_id"],
        "status": j["status"],
        "percent": j["percent"],
        "message": j["message"],
        "stats": j.get("stats") or {},
        "cancellable": True,
        "pid": j.get("pid"),
        "started_at_epoch": j["started_at_epoch"],
        "finished_at_epoch": j["finished_at_epoch"],
        "elapsed": round(max(0.0, end_epoch - j["started_at_epoch"]), 2),
        "error": j.get("error"),
    }
    if include_result:
        snap["result"] = j.get("result")
    return snap


def _persist_unlocked(force: bool = False) -> None:
    """Persist jobs map to /data/jobs-state.json (throttled during progress ticks)."""
    global _last_persist_ts
    now = time.monotonic()
    if not force and (now - _last_persist_ts) < 1.2:
        return
    _last_persist_ts = now
    try:
        items = sorted(_jobs.values(), key=lambda x: x["started_at_epoch"], reverse=True)[:MAX_STORED_JOBS]
        payload = {"version": 1, "jobs": [_serialize_job_unlocked(j, include_result=True) for j in items]}
        fs.write_atomic_text(config.JOBS_STATE_FILE, json.dumps(payload, ensure_ascii=False) + "\n")
    except Exception:
        pass


def _ensure_loaded_unlocked() -> None:
    """Load persisted jobs on first access and recover any jobs left 'running' by a prior crash."""
    global _loaded
    if _loaded:
        return
    _loaded = True
    if not config.JOBS_STATE_FILE.is_file():
        return
    try:
        raw = json.loads(config.JOBS_STATE_FILE.read_text(encoding="utf-8"))
        recovered = False
        for item in raw.get("jobs") or []:
            jid = str(item.get("job_id") or "")
            if not jid:
                continue
            st = str(item.get("status") or "done")
            err = item.get("error")
            fin = item.get("finished_at_epoch")
            pid = item.get("pid")
            if st == "running":
                # Process was interrupted by crash/container restart — clean up!
                if isinstance(pid, int):
                    _kill_pid_if_rclone(pid)
                st = "interrupted"
                err = err or "Interrupted by server restart or crash."
                fin = time.time()
                recovered = True
                logging_store.append_log("jobs", "WARN", f"Recovered stale running job '{jid}' ({item.get('preset_id')}) -> interrupted")
            _jobs[jid] = {
                "job_id": jid,
                "kind": item.get("kind") or "rom",
                "source_kind": item.get("source_kind"),
                "preset_id": item.get("preset_id") or "",
                "linked_preset_id": item.get("linked_preset_id"),
                "mode": item.get("mode") or "",
                "label": item.get("label") or item.get("preset_id") or jid,
                "status": st,
                "percent": int(item.get("percent") or 0),
                "message": item.get("message") or "",
                "stats": item.get("stats") or {},
                "cancellable": True,
                "cancel_event": threading.Event(),
                "proc": None,
                "pid": None,
                "started_at_epoch": float(item.get("started_at_epoch") or time.time()),
                "finished_at_epoch": fin,
                "result": item.get("result"),
                "error": err,
            }
        if recovered:
            _persist_unlocked(force=True)
    except Exception as exc:
        logging_store.append_log("jobs", "WARN", f"Could not read {config.JOBS_STATE_FILE}: {exc}")


def get_running_job() -> dict | None:
    """Return the currently running job snapshot, or None if idle."""
    with _jobs_lock:
        _ensure_loaded_unlocked()
        for j in _jobs.values():
            if j["status"] == "running":
                return _serialize_job_unlocked(j, include_result=False)
        return None


def is_preset_busy(preset_id: str) -> str | None:
    """Return the running job label if `preset_id` is currently used by a running job, else None."""
    with _jobs_lock:
        _ensure_loaded_unlocked()
        for j in _jobs.values():
            if j["status"] == "running" and preset_id in (j.get("preset_id"), j.get("linked_preset_id")):
                return j.get("label") or j["job_id"]
        return None


def list_jobs(include_result: bool = False) -> dict:
    """Return the active running job (if any), recent job snapshots, and active target locks."""
    with _jobs_lock:
        _ensure_loaded_unlocked()
        ordered = sorted(_jobs.values(), key=lambda x: x["started_at_epoch"], reverse=True)
        running = None
        recent = []
        for j in ordered[:MAX_STORED_JOBS]:
            snap = _serialize_job_unlocked(j, include_result=include_result)
            if j["status"] == "running" and running is None:
                running = snap
            recent.append(snap)
        return {
            "running": running,
            "recent": recent,
            "locks": fs.list_active_target_locks(),
        }


# ---------- Single-Process Job Execution & Cooperative Cancellation ----------

def start_job(
    kind: str,
    preset_id: str,
    worker_fn: Callable,
    lang: str = "en",
    mode: str = "",
    label: str = "",
    source_kind: str | None = None,
    linked_preset_id: str | None = None,
) -> dict:
    """Start a background job if no other job is currently running (strict global concurrency gate)."""
    job_id = uuid.uuid4().hex[:12]
    init_msg = i18n.t(lang, "starting")
    now_epoch = time.time()
    cancel_evt = threading.Event()

    with _jobs_lock:
        _ensure_loaded_unlocked()
        for existing in _jobs.values():
            if existing["status"] == "running":
                raise JobBusyError(i18n.t(lang, "job_busy", label=existing["label"], percent=existing["percent"]))

        job: dict[str, Any] = {
            "job_id": job_id,
            "kind": kind,
            "source_kind": source_kind,
            "preset_id": preset_id,
            "linked_preset_id": linked_preset_id,
            "mode": mode,
            "label": label or preset_id,
            "status": "running",
            "percent": 0,
            "message": init_msg,
            "stats": {},
            "cancellable": True,
            "cancel_event": cancel_evt,
            "proc": None,
            "pid": None,
            "started_at_epoch": now_epoch,
            "finished_at_epoch": None,
            "result": None,
            "error": None,
        }
        _jobs[job_id] = job
        if len(_jobs) > MAX_STORED_JOBS:
            oldest = sorted(_jobs.keys(), key=lambda k: _jobs[k]["started_at_epoch"])[: len(_jobs) - MAX_STORED_JOBS]
            for k in oldest:
                if _jobs[k]["status"] != "running":
                    _jobs.pop(k, None)
        _persist_unlocked(force=True)

    def _on_progress(percent: int, message: str, extra: dict | None = None) -> None:
        """Update live job progress, message, and optional stats under the global jobs lock."""
        with _jobs_lock:
            j = _jobs.get(job_id)
            if j and j["status"] == "running":
                j["percent"] = max(0, min(100, int(percent)))
                if message:
                    j["message"] = message
                if isinstance(extra, dict):
                    j["stats"] = {**j.get("stats", {}), **extra}
                _persist_unlocked(force=False)

    def _register_proc(proc: subprocess.Popen | None) -> None:
        """Track the active child subprocess (e.g. rclone) so cancellation can terminate it cleanly."""
        with _jobs_lock:
            j = _jobs.get(job_id)
            if j:
                j["proc"] = proc
                j["pid"] = proc.pid if proc is not None else None
                _persist_unlocked(force=True)

    def _is_cancelled() -> bool:
        """Return True once the user has requested cooperative cancellation for this job."""
        return cancel_evt.is_set()

    def _runner() -> None:
        """Execute `worker_fn` on a daemon thread, persisting completion, cancellation, or error state."""
        try:
            res = worker_fn(_on_progress, _register_proc, _is_cancelled)
            with _jobs_lock:
                j = _jobs.get(job_id)
                if j:
                    j["proc"] = None
                    j["pid"] = None
                    j["finished_at_epoch"] = time.time()
                    if cancel_evt.is_set() or (isinstance(res, dict) and res.get("cancelled")):
                        j["status"] = "cancelled"
                        j["result"] = res
                    else:
                        j["status"] = "done"
                        j["percent"] = 100
                        j["result"] = res
                    _persist_unlocked(force=True)
        except Exception as exc:
            traceback.print_exc()
            with _jobs_lock:
                j = _jobs.get(job_id)
                if j:
                    proc = j.get("proc")
                    if proc is not None and proc.poll() is None:
                        try:
                            proc.terminate()
                        except OSError:
                            pass
                    j["proc"] = None
                    j["pid"] = None
                    j["finished_at_epoch"] = time.time()
                    if cancel_evt.is_set():
                        j["status"] = "cancelled"
                        j["error"] = str(exc)
                    else:
                        j["status"] = "error"
                        j["error"] = str(exc)
                    _persist_unlocked(force=True)

    threading.Thread(target=_runner, daemon=True).start()
    with _jobs_lock:
        return _serialize_job_unlocked(_jobs[job_id], include_result=False)


def get_job(job_id: str) -> dict | None:
    """Return a JSON-serializable snapshot of a job by ID, or None if unknown."""
    with _jobs_lock:
        _ensure_loaded_unlocked()
        j = _jobs.get(job_id)
        if not j:
            return None
        return _serialize_job_unlocked(j, include_result=True)


def cancel_job(job_id: str) -> dict:
    """Request clean cancellation of a running job (cooperative flag + SIGTERM/SIGKILL on subprocess)."""
    proc: subprocess.Popen | None = None
    with _jobs_lock:
        _ensure_loaded_unlocked()
        j = _jobs.get(job_id)
        if not j:
            raise FileNotFoundError(f"Unknown job: {job_id}")
        if j["status"] != "running":
            return {"job_id": job_id, "status": j["status"], "cancelled": False}
        j["cancel_event"].set()
        j["message"] = "Stopping…"
        proc = j.get("proc")
        _persist_unlocked(force=True)

    if proc is not None and proc.poll() is None:
        try:
            proc.terminate()
        except OSError:
            pass

        def _force_kill_later(p: subprocess.Popen) -> None:
            """Wait briefly after SIGTERM and escalate to SIGKILL if the child process hangs."""
            try:
                p.wait(timeout=4)
            except subprocess.TimeoutExpired:
                try:
                    p.kill()
                except OSError:
                    pass

        threading.Thread(target=_force_kill_later, args=(proc,), daemon=True).start()

    return {"job_id": job_id, "status": "cancelling", "cancelled": True}


# ---------- Maintenance Diagnostics & Emergency Recovery ----------

def maintenance_status() -> dict:
    """Return live status of running jobs, recent jobs, locks, leftover temp files, and rclone PIDs."""
    state = list_jobs(include_result=False)
    temps = [str(p) for p in fs.scan_temp_files()]
    if config.JOBS_STATE_FILE.is_file():
        temps.append(str(config.JOBS_STATE_FILE))
    return {
        "running": state["running"],
        "recent": state["recent"],
        "locks": state["locks"],
        "temp_files": sorted(set(temps)),
        "rclone_pids": find_orphan_rclone_pids(),
    }


def maintenance_cleanup(force: bool = False) -> dict:
    """Clean temporary files and job history; if `force=True`, also kill stuck processes and reset all locks."""
    killed_pids: list[int] = []
    cleared_locks: list[str] = []
    cleared_jobs = 0
    removed_files: list[str] = []

    if force:
        procs_to_kill: list[subprocess.Popen] = []
        with _jobs_lock:
            _ensure_loaded_unlocked()
            for j in list(_jobs.values()):
                if j["status"] == "running":
                    j["cancel_event"].set()
                    if j.get("proc") is not None:
                        procs_to_kill.append(j["proc"])
                    j["status"] = "cancelled"
                    j["error"] = "Force-reset from Maintenance tab."
                    j["finished_at_epoch"] = time.time()
                    j["proc"] = None
                    j["pid"] = None
            cleared_jobs = len(_jobs)
            _jobs.clear()

        for p in procs_to_kill:
            if p.poll() is None:
                try:
                    p.terminate()
                    p.wait(timeout=2)
                except Exception:
                    try:
                        p.kill()
                    except OSError:
                        pass

        for pid in find_orphan_rclone_pids():
            if _kill_pid_if_rclone(pid):
                killed_pids.append(pid)

        cleared_locks = fs.force_clear_all_locks()
    else:
        with _jobs_lock:
            _ensure_loaded_unlocked()
            keep = {k: v for k, v in _jobs.items() if v["status"] == "running"}
            cleared_jobs = len(_jobs) - len(keep)
            _jobs.clear()
            _jobs.update(keep)

    # Remove leftover temp files (and jobs-state.json if no job is running)
    for fp in fs.scan_temp_files():
        try:
            fp.unlink()
            removed_files.append(str(fp))
        except OSError:
            pass

    has_running = get_running_job() is not None
    if not has_running and config.JOBS_STATE_FILE.is_file():
        try:
            config.JOBS_STATE_FILE.unlink()
            removed_files.append(str(config.JOBS_STATE_FILE))
        except OSError:
            pass
    elif has_running:
        with _jobs_lock:
            _persist_unlocked(force=True)

    logging_store.append_log(
        "maintenance",
        "WARN" if force else "INFO",
        f"Cleanup (force={force}): cleared_jobs={cleared_jobs}, removed_files={len(removed_files)}, cleared_locks={len(cleared_locks)}, killed_pids={killed_pids}",
    )
    return {
        "force": force,
        "cleared_jobs": cleared_jobs,
        "removed_files": removed_files,
        "cleared_locks": cleared_locks,
        "killed_pids": killed_pids,
        "status": maintenance_status(),
    }
