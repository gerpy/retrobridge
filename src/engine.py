#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""
RetroBridge v0.9.0 — CLI Engine Facade

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
Description      : Thin re-export facade over core/* and tabs/* used by scripts/project.py
                   and ad-hoc administrative CLI commands.
"""

from core import presets, romm_client
from tabs import bios, deploy, maintenance, roms

__all__ = [
    "romm_client",
    "list_presets",
    "load_preset",
    "save_preset",
    "delete_preset",
    "run_health_audit",
    "format_audit_text",
    "format_report_text",
    "project_preset",
]

list_presets = presets.list_presets
load_preset = presets.load_preset
save_preset = presets.save_preset
delete_preset = presets.delete_preset
run_health_audit = maintenance.run_health_audit
format_audit_text = maintenance.format_audit_text
format_report_text = roms.format_report_text


def project_preset(
    preset_id: str,
    apply: bool = False,
    kind: str | None = None,
    progress_cb=None,
    lang: str = "en",
) -> dict:
    """Dispatch a canonical preset ID to its respective ROM, BIOS, or Deploy tab engine."""
    preset = presets.load_preset(preset_id, kind=kind)
    if preset.get("kind") == "bios":
        return bios.project_bios_preset(preset, apply=apply, progress_cb=progress_cb, lang=lang)
    if preset.get("kind") == "deploy":
        return deploy.run_deploy_sync(preset["id"], apply=apply, progress_cb=progress_cb, lang=lang)
    return roms.project_rom_preset(preset, apply=apply, progress_cb=progress_cb, lang=lang)
