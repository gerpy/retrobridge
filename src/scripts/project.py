#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""
RetroBridge Script — Unified Command-Line Interface Dispatcher

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
Description      : Unified CLI runner executing ROM/BIOS projections, SFTP deployments,
                   preset listings, or the 8-point health audit from SSH / cron.
                   Individual scripts (project_roms.py, project_bios.py, deploy_sftp.py,
                   health_audit.py) can also be invoked directly.
"""

import argparse
import sys
from pathlib import Path

# Resolve src/ (or /app inside Docker) cleanly even when invoked through /scripts symlink
APP_DIR = Path(__file__).resolve().parent.parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from core import config, fs, mappings, presets, reports
from scripts import deploy_sftp, health_audit, project_bios, project_roms


def run_preset(preset_id: str, apply: bool = False, kind: str | None = None, lang: str = "en") -> dict:
    """Dispatch a canonical preset ID to its respective ROM, BIOS, or Deploy script."""
    preset = presets.load_preset(preset_id, kind=kind)
    if preset.get("kind") == "bios":
        return project_bios.project_bios_preset(preset, apply=apply, lang=lang)
    if preset.get("kind") == "deploy":
        return deploy_sftp.run_deploy_sync(preset["id"], apply=apply, lang=lang)
    return project_roms.project_rom_preset(preset, apply=apply, lang=lang)


def main() -> None:
    """Parse CLI arguments and dispatch to the corresponding RetroBridge script."""
    parser = argparse.ArgumentParser(
        description="RetroBridge CLI: run ROM/BIOS projections, SFTP deploys, and health diagnostics."
    )
    parser.add_argument(
        "preset_id",
        nargs="?",
        help="Preset identifier (JSON filename without extension)",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List all available ROM, BIOS, and Deploy presets",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply changes on disk or push via SFTP (defaults to dry-run simulation)",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Print every file line without truncation",
    )
    parser.add_argument(
        "--audit",
        action="store_true",
        help="Run the full 8-point health audit",
    )
    parser.add_argument(
        "--kind",
        choices=["rom", "bios", "deploy"],
        default=None,
        help="Preset type (required if a ROM and a BIOS preset share the same ID)",
    )
    parser.add_argument(
        "--lang",
        default="en",
        choices=["en", "es", "fr"],
        help="Report language (default: en)",
    )
    args = parser.parse_args()

    config.validate_startup_config()
    mappings.ensure_mappings_seeded()
    mappings.ensure_protected_dirs_seeded()
    deploy_sftp.ensure_deploy_templates_seeded()

    if args.audit:
        rep = health_audit.run_health_audit(lang=args.lang)
        print(reports.format_audit_text(rep, lang=args.lang))
        sys.exit(1 if rep["overall"] == "fail" else 0)

    if args.list or not args.preset_id:
        for p in presets.list_presets():
            kind = p.get("kind", "rom")
            if kind == "bios":
                tag = "BIOS"
                dest = f"{config.BIOS_PROJECTIONS_DIR}/{p.get('target_subdir', '?')}"
            elif kind == "deploy":
                tag = "SFTP"
                dest = p.get("remote_path", "?")
            else:
                tag = "ROMS"
                dest = f"{config.PROJECTIONS_DIR}/{p.get('target_subdir', '?')}"
            print(f"- [{tag}] {p['id']:28s} | {p.get('name', '')} -> {dest}")
        return

    try:
        rep = run_preset(args.preset_id, apply=args.apply, kind=args.kind, lang=args.lang)
    except fs.HardlinkUnavailableError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)

    if rep.get("report_text"):
        print(rep["report_text"])
    else:
        print(reports.format_projection_report(rep, max_items=999999 if args.all else 80, lang=args.lang))
    if rep.get("errors"):
        sys.exit(1)


if __name__ == "__main__":
    main()
