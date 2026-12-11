# SPDX-License-Identifier: GPL-3.0-or-later
"""
RetroBridge Core — Text Report Formatters (Projection & Health Audit)

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
Description      : Pure presentation helpers rendering structured ROM/BIOS projection
                   reports and 8-point health audit results into localized plain text
                   for the Web UI report boxes and CLI stdout. Kept in core/ so scripts
                   remain focused on domain logic with zero cross-script imports.
"""

from core import i18n


def _append_report_section(lines: list[str], title: str, items: list, max_items: int) -> None:
    """Append a titled bullet block truncated to `max_items` when `items` is non-empty."""
    if not items:
        return
    lines.append(f"\n--- {title} ({len(items)}) ---")
    for it in items[:max_items]:
        lines.append(f"  {it}")
    if len(items) > max_items:
        lines.append(f"  ... (+{len(items) - max_items})")


def format_projection_report(rep: dict, max_items: int = 80, lang: str = "en") -> str:
    """Format a ROM or BIOS projection report dictionary into a localized plain-text summary."""
    l = i18n.norm_lang(lang)
    s = rep["summary"]
    tag = "BIOS" if rep.get("kind") == "bios" else "ROMS"
    lines = [
        f"=== [{rep['mode']} {tag}] {rep.get('preset_name') or rep['preset_id']} ({rep['preset_id']}) ===",
        f"{i18n.t(l, 'rep_target')} : {rep['target_dir']}",
        f"{i18n.t(l, 'rep_files')} : {s['total_desired']} {i18n.t(l, 'rep_targeted')} | "
        f"+{s['adds']} add  ~{s['updates']} upd  -{s['deletes']} del | ={s['unchanged']} {i18n.t(l, 'rep_unchanged')}",
    ]

    # Optional scalar highlight lines (only emitted when non-zero/non-empty)
    if s.get("unmanaged"):
        lines.append(i18n.t(l, "rep_unmanaged_hint", count=s["unmanaged"]))
    if s.get("deduped_homonyms"):
        lines.append(f"Arcade homonyms deduplicated: {s['deduped_homonyms']}")
    if s.get("collisions"):
        lines.append(f"WARNING — Collisions: {s['collisions']}")
    if rep.get("unmapped_platforms"):
        lines.append(f"Unmapped platforms: {', '.join(rep['unmapped_platforms'])}")
    if rep.get("missing_on_disk"):
        lines.append(f"ROMs missing on disk: {len(rep['missing_on_disk'])}")
    if s.get("protected_skipped"):
        lines.append(f"Protected folders preserved (/data/protected-dirs): {s['protected_skipped']}")
    if s.get("excluded_by_mapping"):
        lines.append(f"{i18n.t(l, 'rep_sec_excluded_mapping')}: {s['excluded_by_mapping']}")
    inv = rep.get("inventory_tsv")
    if inv:
        lines.append(f"{i18n.t(l, 'rep_inventory_tsv')}: {inv['path']} ({inv['count']} entries)")
    excl_sec = rep.get("excluded_protection_sections") or []
    if excl_sec:
        lines.append(f"{i18n.t(l, 'rep_excluded_packs')}: {', '.join(f'[{x}]' for x in excl_sec)}")

    for w in rep.get("warnings") or []:
        lines.append(f"WARNING: {w}")
    for e in rep.get("errors") or []:
        lines.append(f"ERROR: {e}")

    for key, field in (
        ("rep_sec_adds", "adds"),
        ("rep_sec_updates", "updates"),
        ("rep_sec_deletes", "deletes"),
        ("rep_sec_protected", "protected_skipped"),
        ("rep_sec_excluded_mapping", "excluded_by_mapping"),
        ("rep_sec_unmanaged", "unmanaged_files"),
        ("rep_sec_homonyms", "deduped_homonyms"),
        ("rep_sec_collisions", "collisions"),
        ("rep_sec_missing", "missing_on_disk"),
    ):
        _append_report_section(lines, i18n.t(l, key), rep.get(field, []), max_items)
    return "\n".join(lines)


def format_audit_text(audit: dict, lang: str = "en") -> str:
    """Format an 8-point health audit result dictionary into a readable CLI text report."""
    _ = i18n.norm_lang(lang)
    lines = [f"=== RetroBridge Health Audit [{audit['overall'].upper()}] ==="]
    for c in audit["checks"]:
        lines.append(f"\n[{c['status'].upper():4s}] {c['title']} — {c['summary']}")
        for d in c.get("details", []):
            lines.append(f"       {d}")
    return "\n".join(lines)
