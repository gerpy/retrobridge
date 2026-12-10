#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""
RetroBridge — Command-Line Interface Wrapper

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
Description      : Executes ROM/BIOS projections (dry-run or apply), lists saved
                   presets, or runs the full health audit from SSH / cron.
"""

import argparse
import sys
from pathlib import Path

# Resolve src/ (or /app inside Docker) cleanly even when invoked through /scripts symlink
APP_DIR = Path(__file__).resolve().parent.parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))
import engine


def main() -> None:
    """Parse CLI arguments and dispatch to the RetroBridge engine."""
    parser = argparse.ArgumentParser(
        description="RetroBridge CLI: run ROM/BIOS projections and health diagnostics."
    )
    parser.add_argument(
        "preset_id",
        nargs="?",
        help="Preset identifier (JSON filename without extension)",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List all available ROM and BIOS presets",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply changes on disk (defaults to dry-run simulation)",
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

    if args.audit:
        rep = engine.run_health_audit(lang=args.lang)
        print(engine.format_audit_text(rep, lang=args.lang))
        sys.exit(1 if rep["overall"] == "fail" else 0)

    if args.list or not args.preset_id:
        for p in engine.list_presets():
            tag = "BIOS" if p.get("kind") == "bios" else "ROMS"
            dest = (
                f"BIOS/Projections/{p.get('target_subdir', '?')}"
                if tag == "BIOS"
                else f"Projections/{p.get('target_subdir', '?')}"
            )
            print(f"- [{tag}] {p['id']:24s} | {p.get('name', '')} -> {dest}")
        return

    rep = engine.project_preset(args.preset_id, apply=args.apply, kind=args.kind)
    print(engine.format_report_text(rep, max_items=999999 if args.all else 80, lang=args.lang))
    if rep["errors"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
