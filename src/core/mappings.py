# SPDX-License-Identifier: GPL-3.0-or-later
"""
RetroBridge Core — OS Mappings (roms-*.tsv, bios-*.tsv) & Protected Folder Packs

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
Description      : Manages user-editable OS mapping tables stored under /data/mappings/
                   with one-time seeding tracked via .seeded.json so git pulls never
                   overwrite edited mappings or recreate user-deleted/renamed tables,
                   plus optional on-demand restoration from src/defaults/mappings/.
"""

import fnmatch
import json
from pathlib import Path

from core import config, fs, logging_store

SEED_MANIFEST_NAME = ".seeded.json"


def infer_mapping_kind(filename: str) -> str:
    """Infer mapping type ('bios' or 'rom') from a TSV filename prefix."""
    return "bios" if Path(filename).name.lower().startswith("bios-") else "rom"


def _seed_manifest_path() -> Path:
    """Return the path to the mapping seed manifest inside the active MAPPINGS_DIR."""
    return config.MAPPINGS_DIR / SEED_MANIFEST_NAME


def _read_seeded_names() -> set[str]:
    """Read the set of bundled mapping filenames already initialized into MAPPINGS_DIR."""
    mp = _seed_manifest_path()
    if not mp.is_file():
        return set()
    try:
        data = json.loads(mp.read_text(encoding="utf-8", errors="replace"))
        if isinstance(data, dict) and isinstance(data.get("seeded"), list):
            return {str(x).strip() for x in data["seeded"] if str(x).strip()}
    except Exception:
        pass
    return set()


def _write_seeded_names(names: set[str]) -> None:
    """Atomically persist the set of already-seeded default mapping filenames."""
    payload = json.dumps({"seeded": sorted(names)}, indent=2) + "\n"
    fs.write_atomic_text(_seed_manifest_path(), payload)


def list_bundled_default_mappings() -> list[Path]:
    """Return sorted bundled default TSV mapping files from src/defaults/mappings/."""
    if not config.DEFAULT_MAPPINGS_DIR.is_dir():
        return []
    return sorted(config.DEFAULT_MAPPINGS_DIR.glob("*.tsv"))


def has_default_mapping(filename: str) -> bool:
    """Return True if a bundled read-only default template exists for `filename`."""
    clean = Path(filename or "").name
    if not clean or not config.MAPPING_NAME_RE.match(clean):
        return False
    return (config.DEFAULT_MAPPINGS_DIR / clean).is_file()


def ensure_mappings_seeded() -> list[str]:
    """Copy unseen bundled default mappings into MAPPINGS_DIR once, tracked by .seeded.json.

    Guarantees after git pull / image updates:
      - User-modified mappings (same filename) are NEVER overwritten.
      - User-deleted or user-renamed mappings stay listed in .seeded.json and are NEVER recreated.
      - Brand-new OS mappings introduced in future releases are copied once automatically.
    """
    bundled = list_bundled_default_mappings()
    if not bundled:
        return []
    try:
        config.MAPPINGS_DIR.mkdir(parents=True, exist_ok=True)
    except OSError:
        return []

    seeded = _read_seeded_names()
    copied: list[str] = []
    changed = False

    for src_file in bundled:
        fname = src_file.name
        if fname in seeded:
            continue
        dst = config.MAPPINGS_DIR / fname
        if not dst.is_file():
            try:
                content = src_file.read_text(encoding="utf-8", errors="replace")
                fs.write_atomic_text(dst, content)
                copied.append(fname)
            except OSError:
                continue
        seeded.add(fname)
        changed = True

    if changed:
        try:
            _write_seeded_names(seeded)
        except OSError:
            pass
    if copied:
        logging_store.append_log(
            "mapping",
            "INFO",
            f"Seeded {len(copied)} default mapping(s) into {config.MAPPINGS_DIR}: {', '.join(copied)}",
        )
    return copied


def parse_mapping_tsv_text(text: str, kind: str = "rom") -> dict:
    """Parse TSV mapping text into structured rows, lookup dict, and preserved comment lines."""
    rows: list[dict] = []
    comments: list[str] = []
    mapping: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            comments.append(raw)
            continue
        parts = [p.strip() for p in line.split("\t")]
        if len(parts) < 2:
            continue
        slug = parts[0]
        target = parts[1].strip()
        if target not in (".", "-"):
            if kind == "bios" and target.startswith("./"):
                target = "./" + target[2:].strip("/")
            else:
                target = target.strip("/")
        cat = parts[2] if len(parts) >= 3 and parts[2] else ("bios" if kind == "bios" else "console")
        if slug and target:
            rows.append({"romm_slug": slug, "target_dir": target, "category": cat})
            mapping[slug] = target
    return {"rows": rows, "comments": comments, "mapping": mapping}


def list_mappings(kind: str | None = None) -> list[dict]:
    """List available TSV mapping files in MAPPINGS_DIR, optionally filtered by kind ('rom' or 'bios')."""
    ensure_mappings_seeded()
    config.MAPPINGS_DIR.mkdir(parents=True, exist_ok=True)
    out = []
    for f in sorted(config.MAPPINGS_DIR.glob("*.tsv")):
        k = infer_mapping_kind(f.name)
        if kind and k != kind:
            continue
        parsed = parse_mapping_tsv_text(f.read_text(encoding="utf-8", errors="replace"), kind=k)
        out.append({
            "name": f.name,
            "kind": k,
            "count": len(parsed["rows"]),
            "rows": parsed["rows"],
            "comments": parsed["comments"],
            "has_default": has_default_mapping(f.name),
        })
    return out


def resolve_mapping_path(filename: str) -> Path:
    """Resolve a mapping filename safely inside MAPPINGS_DIR."""
    ensure_mappings_seeded()
    clean = Path(filename or "").name
    if not clean or not config.MAPPING_NAME_RE.match(clean):
        raise ValueError(f"Invalid mapping filename: {filename!r}")
    p = config.MAPPINGS_DIR / clean
    if p.is_file():
        return p
    raise FileNotFoundError(f"OS mapping file not found: {clean}")


# ---------- OS Mapping Tables (roms-*.tsv & bios-*.tsv) ----------

def load_mapping_tsv(filename: str) -> dict[str, str]:
    """Load a mapping TSV file and return its {romm_slug: target_dir} dictionary."""
    p = resolve_mapping_path(filename)
    k = infer_mapping_kind(p.name)
    return parse_mapping_tsv_text(p.read_text(encoding="utf-8", errors="replace"), kind=k)["mapping"]


def _validate_target_path(target: str, kind: str, key: str = "") -> str:
    """Validate a mapping target path (BIOS supports '.', '-', './newname.ext', and relative paths)."""
    t = (target or "").strip()
    if kind == "bios":
        if t == "-":
            return "-"
        if t in ("", "."):
            return "."
        if t.startswith("./"):
            if "/" not in key:
                raise ValueError(f"BIOS root rename {target!r} requires a file-specific 'slug/filename' key.")
            rest = t[2:].strip("/")
            parts = Path(rest).parts
            if not parts or any(pt in ("", ".", "..") for pt in parts) or "\\" in rest:
                raise ValueError(f"Invalid BIOS target filename: {target!r}")
            return f"./{parts[0]}" if len(parts) == 1 else "/".join(parts)
        t = t.strip("/")
        parts = Path(t).parts
        if not parts or any(pt in ("", ".", "..") for pt in parts) or "\\" in t:
            raise ValueError(f"Invalid BIOS target path: {target!r}")
        return "/".join(parts)
    t = t.strip("/")
    if not t or "/" in t or "\\" in t or t in (".", ".."):
        raise ValueError(f"Invalid ROM target folder: {target!r}")
    return t


def save_mapping_tsv(
    filename: str,
    rows: list[dict],
    comments: list[str] | None = None,
    kind: str | None = None,
) -> dict:
    """Validate, normalize, and atomically save a ROM or BIOS OS mapping TSV file."""
    config.MAPPINGS_DIR.mkdir(parents=True, exist_ok=True)
    writable, reason = fs.is_dir_writable(config.MAPPINGS_DIR)
    if not writable:
        raise PermissionError(
            f"{config.MAPPINGS_DIR} directory is not writable ({reason}). Check permissions for PUID:PGID."
        )

    clean = Path((filename or "").strip()).name
    if not clean:
        raise ValueError("Mapping filename is required.")
    if not clean.lower().endswith(".tsv"):
        clean += ".tsv"
    k = kind if kind in ("rom", "bios") else infer_mapping_kind(clean)
    if k == "bios" and not clean.lower().startswith("bios-"):
        clean = f"bios-{clean}"
    elif k == "rom" and not clean.lower().startswith("roms-"):
        clean = f"roms-{clean}"
    if not config.MAPPING_NAME_RE.match(clean):
        raise ValueError("Invalid mapping filename (allowed: letters, digits, ., _, -).")

    cleaned_rows: list[dict] = []
    seen: set[str] = set()
    key_re = config.BIOS_KEY_RE if k == "bios" else config.SLUG_RE

    for row in rows:
        slug = str(row.get("romm_slug") or "").strip()
        target = str(row.get("target_dir") or "").strip()
        cat = str(row.get("category") or ("bios" if k == "bios" else "console")).strip() or ("bios" if k == "bios" else "console")
        if not slug and not target:
            continue
        if not slug or not key_re.match(slug):
            raise ValueError(f"Invalid RomM key: {slug!r}")
        target = _validate_target_path(target, k, key=slug)
        if slug in seen:
            raise ValueError(f"Duplicate RomM key in mapping: {slug!r}")
        seen.add(slug)
        cleaned_rows.append({"romm_slug": slug, "target_dir": target, "category": cat})

    if not cleaned_rows:
        raise ValueError("Mapping table must contain at least one valid row.")

    cleaned_rows.sort(key=lambda r: r["romm_slug"].lower())
    header = "# romm_slug\ttarget_subdir\tcategory" if k == "bios" else "# romm_slug\ttarget_dir\tcategory"
    lines = [header]
    for r in cleaned_rows:
        lines.append(f"{r['romm_slug']}\t{r['target_dir']}\t{r['category']}")
    extra_comments = [c for c in (comments or []) if c.strip().startswith("#") and not c.strip().startswith("# romm_slug")]
    if extra_comments:
        lines.append("")
        lines.extend(extra_comments)

    fs.write_atomic_text(config.MAPPINGS_DIR / clean, "\n".join(lines) + "\n")
    logging_store.append_log("mapping", "INFO", f"Saved {k} mapping '{clean}' ({len(cleaned_rows)} rows)")
    return {
        "name": clean,
        "kind": k,
        "count": len(cleaned_rows),
        "rows": cleaned_rows,
        "comments": extra_comments,
        "has_default": has_default_mapping(clean),
    }


def reset_mapping_to_default(filename: str) -> dict:
    """Restore a single bundled default mapping TSV from src/defaults/mappings/ into MAPPINGS_DIR."""
    clean = Path(filename or "").name
    if not clean or not config.MAPPING_NAME_RE.match(clean):
        raise ValueError(f"Invalid mapping filename: {filename!r}")
    src_file = config.DEFAULT_MAPPINGS_DIR / clean
    if not src_file.is_file():
        raise FileNotFoundError(f"No bundled default template exists for '{clean}'.")

    config.MAPPINGS_DIR.mkdir(parents=True, exist_ok=True)
    writable, reason = fs.is_dir_writable(config.MAPPINGS_DIR)
    if not writable:
        raise PermissionError(f"{config.MAPPINGS_DIR} directory is not writable ({reason}).")

    content = src_file.read_text(encoding="utf-8", errors="replace")
    fs.write_atomic_text(config.MAPPINGS_DIR / clean, content)

    seeded = _read_seeded_names()
    if clean not in seeded:
        seeded.add(clean)
        _write_seeded_names(seeded)

    k = infer_mapping_kind(clean)
    parsed = parse_mapping_tsv_text(content, kind=k)
    logging_store.append_log("mapping", "INFO", f"Restored default {k} mapping '{clean}' ({len(parsed['rows'])} rows)")
    return {
        "name": clean,
        "kind": k,
        "count": len(parsed["rows"]),
        "rows": parsed["rows"],
        "comments": parsed["comments"],
        "has_default": True,
    }


def restore_missing_default_mappings() -> dict:
    """Re-copy any previously deleted bundled default mappings without overwriting existing files."""
    config.MAPPINGS_DIR.mkdir(parents=True, exist_ok=True)
    writable, reason = fs.is_dir_writable(config.MAPPINGS_DIR)
    if not writable:
        raise PermissionError(f"{config.MAPPINGS_DIR} directory is not writable ({reason}).")

    seeded = _read_seeded_names()
    restored: list[str] = []
    for src_file in list_bundled_default_mappings():
        fname = src_file.name
        dst = config.MAPPINGS_DIR / fname
        if not dst.is_file():
            fs.write_atomic_text(dst, src_file.read_text(encoding="utf-8", errors="replace"))
            restored.append(fname)
        seeded.add(fname)
    _write_seeded_names(seeded)
    if restored:
        logging_store.append_log("mapping", "INFO", f"Restored {len(restored)} missing default mapping(s): {', '.join(restored)}")
    return {"restored": restored, "count": len(restored)}


def delete_mapping_tsv(filename: str) -> None:
    """Delete an OS mapping TSV file from MAPPINGS_DIR (stays marked as seeded so it will not respawn)."""
    p = resolve_mapping_path(filename)
    p.unlink()
    seeded = _read_seeded_names()
    if has_default_mapping(p.name) and p.name not in seeded:
        seeded.add(p.name)
        try:
            _write_seeded_names(seeded)
        except OSError:
            pass
    logging_store.append_log("mapping", "INFO", f"Deleted mapping '{p.name}'")


# ---------- Protected Folder Packs (/data/protected-dirs.txt) ----------

def parse_protected_dirs_sections(text: str) -> dict:
    """Parse INI-style [section] blocks and folder glob patterns from protected-dirs.txt."""
    sections_order: list[str] = []
    sections_map: dict[str, list[str]] = {}
    current_section: str | None = None

    for line_no, raw_line in enumerate((text or "").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            m = config.SECTION_HEADER_RE.match(line)
            if not m:
                raise ValueError(
                    f"Line {line_no}: invalid section header {line!r} (use [letters-digits._-])."
                )
            sec_name = m.group(1).strip().lower()
            current_section = sec_name
            if sec_name not in sections_map:
                sections_order.append(sec_name)
                sections_map[sec_name] = []
            continue

        pat = line.strip("/")
        if not pat:
            continue
        if ".." in pat or "/" in pat or "\\" in pat:
            raise ValueError(
                f"Line {line_no}: invalid folder pattern {pat!r} (expected a folder name or glob like 'android*')."
            )
        sec = current_section or "default"
        if sec not in sections_map:
            sections_order.append(sec)
            sections_map[sec] = []
        if pat not in sections_map[sec]:
            sections_map[sec].append(pat)

    sections = [{"name": s, "patterns": sections_map[s]} for s in sections_order]
    flat_patterns: list[str] = []
    for sec in sections:
        for pat in sec["patterns"]:
            if pat not in flat_patterns:
                flat_patterns.append(pat)
    return {"sections": sections, "patterns": flat_patterns}


def _default_protected_dirs_text() -> str:
    """Read the bundled default protection packs template from src/defaults/protected-dirs.default.txt."""
    if config.DEFAULT_PROTECTED_DIRS_FILE.is_file():
        return config.DEFAULT_PROTECTED_DIRS_FILE.read_text(encoding="utf-8", errors="replace")
    return ""


def read_protected_dirs() -> dict:
    """Read /data/protected-dirs.txt, auto-seeding from bundled defaults if missing or empty."""
    text = (
        config.PROTECTED_DIRS_FILE.read_text(encoding="utf-8", errors="replace")
        if config.PROTECTED_DIRS_FILE.is_file()
        else ""
    )

    if not text.strip():
        default_text = _default_protected_dirs_text()
        if default_text.strip():
            text = default_text
            try:
                fs.write_atomic_text(config.PROTECTED_DIRS_FILE, text)
                logging_store.append_log("mapping", "INFO", f"Auto-seeded '{config.PROTECTED_DIRS_FILE}' from bundled defaults")
            except OSError:
                pass
        else:
            return {
                "name": config.PROTECTED_DIRS_FILE.name,
                "exists": False,
                "content": "",
                "sections": [],
                "patterns": [],
            }

    try:
        parsed = parse_protected_dirs_sections(text)
    except ValueError:
        parsed = {"sections": [], "patterns": []}
    return {
        "name": config.PROTECTED_DIRS_FILE.name,
        "exists": True,
        "content": text,
        "sections": parsed["sections"],
        "patterns": parsed["patterns"],
    }


def reset_protected_dirs_to_defaults() -> dict:
    """Reset /data/protected-dirs.txt to the bundled predefined packs."""
    default_text = _default_protected_dirs_text()
    if not default_text.strip():
        raise FileNotFoundError(f"Default template not found: {config.DEFAULT_PROTECTED_DIRS_FILE}")
    return save_protected_dirs(default_text)


def load_protected_dir_patterns(excluded_sections: list[str] | set[str] | None = None) -> list[str]:
    """Return active protected folder patterns, omitting any sections listed in `excluded_sections`."""
    excl = {str(s).strip().lower() for s in (excluded_sections or []) if str(s).strip()}
    data = read_protected_dirs()
    active: list[str] = []
    for sec in data["sections"]:
        if sec["name"].lower() in excl:
            continue
        for pat in sec["patterns"]:
            if pat not in active:
                active.append(pat)
    return active


def save_protected_dirs(content: str) -> dict:
    """Validate section headers and glob patterns, then atomically save /data/protected-dirs.txt."""
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    writable, reason = fs.is_dir_writable(config.DATA_DIR)
    if not writable:
        raise PermissionError(f"{config.DATA_DIR} directory is not writable ({reason}).")
    parsed = parse_protected_dirs_sections(content or "")
    text = (content or "").replace("\r\n", "\n")
    if text and not text.endswith("\n"):
        text += "\n"
    fs.write_atomic_text(config.PROTECTED_DIRS_FILE, text)
    logging_store.append_log(
        "mapping",
        "INFO",
        f"Saved '{config.PROTECTED_DIRS_FILE}' ({len(parsed['sections'])} sections, {len(parsed['patterns'])} patterns)",
    )
    return {
        "name": config.PROTECTED_DIRS_FILE.name,
        "exists": True,
        "content": text,
        "sections": parsed["sections"],
        "patterns": parsed["patterns"],
    }


def is_user_protected_dir(dirname: str, patterns: list[str]) -> bool:
    """Return True if a folder name matches any active glob pattern (case-insensitive)."""
    low = (dirname or "").strip().lower()
    if not low or not patterns:
        return False
    return any(fnmatch.fnmatchcase(low, pat.lower()) for pat in patterns)


def path_hits_protected_dir(rel_path: str, patterns: list[str]) -> bool:
    """Return True if any directory component of a relative path matches active protection patterns."""
    parts = Path(rel_path).parts
    if len(parts) < 2:
        return False
    return any(is_user_protected_dir(part, patterns) for part in parts[:-1])
