# SPDX-License-Identifier: GPL-3.0-or-later
"""
RetroBridge Core — Flat Prefixed Preset Storage

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
Description      : Stores all presets flat inside /data/presets/ with mandatory type prefixes:
                     - project-rom-<slug>.json   (ROM projection)
                     - project-bios-<slug>.json  (BIOS projection)
                     - deploy-rom-<slug>.json    (SFTP ROM deployment)
                     - deploy-bios-<slug>.json   (SFTP BIOS deployment)
"""

import json
from pathlib import Path
from typing import Callable

from core import config, fs, logging_store

VALID_KINDS = ("rom", "bios", "deploy")
PREFIX_PROJECT_ROM = "project-rom-"
PREFIX_PROJECT_BIOS = "project-bios-"
PREFIX_DEPLOY_ROM = "deploy-rom-"
PREFIX_DEPLOY_BIOS = "deploy-bios-"
ALL_PREFIXES = (
    PREFIX_PROJECT_ROM,
    PREFIX_PROJECT_BIOS,
    PREFIX_DEPLOY_ROM,
    PREFIX_DEPLOY_BIOS,
)

_normalizers: dict[str, Callable[[dict], dict]] = {}
_validators: dict[str, Callable[[dict], dict]] = {}


# ---------- Preset Kind Registry (Plugged In by scripts/project_roms, project_bios, deploy_sftp) ----------

def register_preset_kind(
    kind: str,
    normalizer: Callable[[dict], dict],
    validator: Callable[[dict], dict] | None = None,
) -> None:
    """Register the normalizer (and optional save-time validator) for a preset kind."""
    _normalizers[kind] = normalizer
    if validator is not None:
        _validators[kind] = validator


def prefix_for(kind: str, source_kind: str = "rom") -> str:
    """Return the mandatory filename prefix for a preset kind and deploy source_kind."""
    if kind == "bios":
        return PREFIX_PROJECT_BIOS
    if kind == "deploy":
        return PREFIX_DEPLOY_BIOS if source_kind == "bios" else PREFIX_DEPLOY_ROM
    return PREFIX_PROJECT_ROM


def infer_kind_from_id(preset_id: str) -> tuple[str | None, str | None]:
    """Infer (kind, source_kind) from a canonical prefixed preset ID."""
    pid = (preset_id or "").strip()
    if pid.startswith(PREFIX_PROJECT_ROM):
        return "rom", None
    if pid.startswith(PREFIX_PROJECT_BIOS):
        return "bios", None
    if pid.startswith(PREFIX_DEPLOY_ROM):
        return "deploy", "rom"
    if pid.startswith(PREFIX_DEPLOY_BIOS):
        return "deploy", "bios"
    return None, None


def strip_preset_prefix(preset_id: str) -> str:
    """Remove any canonical RetroBridge prefix and return the editable slug portion."""
    pid = (preset_id or "").strip()
    for pfx in ALL_PREFIXES:
        if pid.startswith(pfx):
            return pid[len(pfx):]
    return pid


def ensure_prefixed_id(raw_id: str, kind: str, source_kind: str = "rom") -> str:
    """Validate the editable slug and return the canonical prefixed preset ID."""
    slug = config.validate_preset_id(strip_preset_prefix(raw_id))
    return f"{prefix_for(kind, source_kind)}{slug}"


def normalize_preset(data: dict) -> dict:
    """Normalize a preset dictionary by dispatching to its registered kind normalizer."""
    kind = data.get("kind") if data.get("kind") in VALID_KINDS else "rom"
    norm_fn = _normalizers.get(kind)
    if norm_fn is None:
        raise ValueError(f"No normalizer registered for preset kind: {kind!r}")
    return norm_fn(data)


# ---------- Flat /data/presets/*.json CRUD Operations ----------

def list_presets(kind: str | None = None) -> list[dict]:
    """List saved flat JSON presets in PRESETS_DIR, optionally filtered by kind ('rom', 'bios', 'deploy')."""
    config.PRESETS_DIR.mkdir(parents=True, exist_ok=True)
    out: list[dict] = []

    for f in sorted(config.PRESETS_DIR.glob("*.json")):
        if not f.is_file():
            continue
        k_inf, sk_inf = infer_kind_from_id(f.stem)
        if k_inf is None:
            continue
        if kind in VALID_KINDS and k_inf != kind:
            continue
        try:
            raw = json.loads(f.read_text(encoding="utf-8"))
            raw["id"] = f.stem
            raw["kind"] = k_inf
            if k_inf == "deploy" and sk_inf in ("rom", "bios"):
                raw["source_kind"] = sk_inf
            out.append(normalize_preset(raw))
        except Exception as exc:
            out.append({"id": f.stem, "kind": k_inf, "name": f"{f.stem} (Invalid JSON)", "error": str(exc)})

    return out


def _resolve_preset_path(preset_id: str, kind: str | None = None) -> tuple[str, str, str | None, Path]:
    """Resolve a canonical prefixed preset ID to its file path in PRESETS_DIR."""
    pid = config.validate_preset_id(preset_id)
    k_inf, sk_inf = infer_kind_from_id(pid)
    if k_inf is None:
        raise ValueError(f"Preset ID must start with a valid prefix ({', '.join(ALL_PREFIXES)}): {pid!r}")
    if kind in VALID_KINDS and k_inf != kind:
        raise FileNotFoundError(f"Preset '{pid}' has kind '{k_inf}', expected '{kind}'.")
    path = config.PRESETS_DIR / f"{pid}.json"
    if not path.is_file():
        raise FileNotFoundError(f"Preset not found: {pid}")
    return pid, k_inf, sk_inf, path


def load_preset(preset_id: str, kind: str | None = None) -> dict:
    """Load and normalize a single preset JSON file by canonical prefixed ID."""
    pid, k, sk, path = _resolve_preset_path(preset_id, kind=kind)
    raw = json.loads(path.read_text(encoding="utf-8"))
    raw["id"] = pid
    raw["kind"] = k
    if k == "deploy" and sk in ("rom", "bios"):
        raw["source_kind"] = sk
    return normalize_preset(raw)


def save_preset(data: dict) -> dict:
    """Validate, enforce canonical type prefix, and atomically save a flat preset JSON file."""
    config.PRESETS_DIR.mkdir(parents=True, exist_ok=True)
    kind = data.get("kind") if data.get("kind") in VALID_KINDS else "rom"
    src_kind = "bios" if data.get("source_kind") == "bios" else "rom"
    pid = ensure_prefixed_id(data.get("id", ""), kind, src_kind)

    payload = {**data, "id": pid, "kind": kind}
    if kind == "deploy":
        payload["source_kind"] = src_kind

    val_fn = _validators.get(kind)
    clean = val_fn(payload) if val_fn is not None else normalize_preset(payload)
    clean["id"] = pid

    fs.write_atomic_text(config.PRESETS_DIR / f"{pid}.json", json.dumps(clean, indent=2, ensure_ascii=False) + "\n")
    target_desc = clean.get("target_subdir") or clean.get("remote_path") or pid
    logging_store.append_log("preset", "INFO", f"Saved {kind} preset '{pid}' -> {target_desc}")
    return clean


def delete_preset(preset_id: str, kind: str | None = None) -> None:
    """Delete a saved preset JSON file from PRESETS_DIR."""
    try:
        pid, k, _, path = _resolve_preset_path(preset_id, kind=kind)
    except FileNotFoundError:
        return
    if path.is_file():
        path.unlink()
        logging_store.append_log("preset", "INFO", f"Deleted {k} preset '{pid}'")
