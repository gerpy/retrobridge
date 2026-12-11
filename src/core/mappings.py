# SPDX-License-Identifier: GPL-3.0-or-later
"""
RetroBridge Core — OS Mappings (roms-*.tsv, bios-*.tsv) & Protected Folder Packs

Author / Credits : Tokumeino (vibe-coded with Gemini)
Date             : 12/2026
License          : GNU GPL v3.0 or later (see LICENSE)
Description      : Manages user-editable OS mapping tables under /data/mappings/ and
                   per-pack protected folder files under /data/protected-dirs/, both
                   using one-time .seeded.json seeding from src/defaults/ so git pulls
                   never overwrite edited files or resurrect deleted/renamed entries.
"""

import fnmatch
from pathlib import Path

from core import config, fs, logging_store


# ---------- OS Mapping Tables (/data/mappings/*.tsv) ----------

def infer_mapping_kind(filename: str) -> str:
    """Infer mapping type ('bios' or 'rom') from a TSV filename prefix."""
    return "bios" if Path(filename).name.lower().startswith("bios-") else "rom"


def has_default_mapping(filename: str) -> bool:
    """Return True if a bundled read-only default template exists for `filename`."""
    clean = Path(filename or "").name
    if not clean or not config.MAPPING_NAME_RE.match(clean):
        return False
    return (config.DEFAULT_MAPPINGS_DIR / clean).is_file()


def ensure_mappings_seeded() -> list[str]:
    """Copy unseen bundled default mappings into MAPPINGS_DIR once, tracked by .seeded.json."""
    try:
        copied = fs.seed_directory_from_defaults(config.DEFAULT_MAPPINGS_DIR, config.MAPPINGS_DIR, ".tsv")
    except OSError:
        return []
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
        # Preserve special BIOS tokens ('.' root, '-' exclude, './file' root rename)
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
    # Allow spaces and parentheses (e.g. MinUI/NextUI 'Game Boy Advance (GBA)') while blocking traversal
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

    seeded = fs.read_seeded_names(config.MAPPINGS_DIR)
    if clean not in seeded:
        seeded.add(clean)
        fs.write_seeded_names(config.MAPPINGS_DIR, seeded)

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

    restored = fs.restore_missing_defaults(config.DEFAULT_MAPPINGS_DIR, config.MAPPINGS_DIR, ".tsv")
    if restored:
        logging_store.append_log("mapping", "INFO", f"Restored {len(restored)} missing default mapping(s): {', '.join(restored)}")
    return {"restored": restored, "count": len(restored)}


def delete_mapping_tsv(filename: str) -> None:
    """Delete an OS mapping TSV file from MAPPINGS_DIR (stays marked as seeded so it will not respawn)."""
    p = resolve_mapping_path(filename)
    p.unlink()
    seeded = fs.read_seeded_names(config.MAPPINGS_DIR)
    if has_default_mapping(p.name) and p.name not in seeded:
        seeded.add(p.name)
        try:
            fs.write_seeded_names(config.MAPPINGS_DIR, seeded)
        except OSError:
            pass
    logging_store.append_log("mapping", "INFO", f"Deleted mapping '{p.name}'")


# ---------- Protected Folder Packs (/data/protected-dirs/<pack>.conf) ----------

def _normalize_pack_name(raw_name: str) -> str:
    """Normalize and validate a protected pack identifier (e.g. 'es-de.conf' -> 'es-de')."""
    clean = Path((raw_name or "").strip()).name
    for ext in (".conf", ".txt"):
        if clean.lower().endswith(ext):
            clean = clean[:-len(ext)]
            break
    clean = clean.strip().lower()
    if not clean or not config.PACK_NAME_RE.match(clean):
        raise ValueError(f"Invalid protected pack name: {raw_name!r} (allowed: letters, digits, ., _, -).")
    return clean


def has_default_protected_pack(pack_name: str) -> bool:
    """Return True if a bundled read-only default file exists for `pack_name`."""
    try:
        clean = _normalize_pack_name(pack_name)
    except ValueError:
        return False
    return (config.DEFAULT_PROTECTED_DIRS_DIR / f"{clean}.conf").is_file()


def parse_protected_pack_patterns(text: str) -> list[str]:
    """Parse folder names or glob patterns from a single protected-dirs pack file (ignoring # comments)."""
    patterns: list[str] = []
    for line_no, raw_line in enumerate((text or "").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        pat = line.strip("/")
        if not pat:
            continue
        if ".." in pat or "/" in pat or "\\" in pat:
            raise ValueError(
                f"Line {line_no}: invalid folder pattern {pat!r} (expected a folder name or glob like 'android*')."
            )
        if pat not in patterns:
            patterns.append(pat)
    return patterns


def _migrate_legacy_protected_dirs_file() -> bool:
    """Migrate a pre-v0.9.5 monolithic /data/protected-dirs.txt into per-pack /data/protected-dirs/*.conf files."""
    legacy = config.LEGACY_PROTECTED_DIRS_FILE
    manifest = config.PROTECTED_DIRS_DIR / fs.SEED_MANIFEST_NAME
    if not legacy.is_file() or manifest.is_file():
        return False

    try:
        raw_text = legacy.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    if not raw_text.strip():
        return False

    # Split legacy [section] blocks while preserving comments attached to each section
    sections: dict[str, list[str]] = {}
    current = "default"
    for raw_line in raw_text.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            m = config.SECTION_HEADER_RE.match(stripped)
            if m:
                current = m.group(1).strip().lower()
                sections.setdefault(current, [])
                continue
        if current in sections or (stripped and not stripped.startswith("#")):
            sections.setdefault(current, []).append(raw_line)

    if not sections:
        return False

    config.PROTECTED_DIRS_DIR.mkdir(parents=True, exist_ok=True)
    migrated: list[str] = []
    for sec_name, lines in sections.items():
        try:
            clean = _normalize_pack_name(sec_name)
        except ValueError:
            continue
        while lines and not lines[0].strip():
            lines.pop(0)
        while lines and not lines[-1].strip():
            lines.pop()
        if not lines:
            continue
        header = f"# Protected Folder Pack: {clean} (migrated from protected-dirs.txt)\n"
        body = header + "\n".join(lines) + "\n"
        dst = config.PROTECTED_DIRS_DIR / f"{clean}.conf"
        if not dst.exists():
            fs.write_atomic_text(dst, body)
            migrated.append(dst.name)

    # Mark all current bundled defaults as seeded so any pack the user previously deleted stays deleted
    bundled_names = {p.name for p in config.DEFAULT_PROTECTED_DIRS_DIR.glob("*.conf") if p.is_file()}
    fs.write_seeded_names(config.PROTECTED_DIRS_DIR, bundled_names | set(migrated))
    logging_store.append_log(
        "mapping",
        "INFO",
        f"Migrated legacy '{legacy}' into {len(migrated)} pack file(s) under '{config.PROTECTED_DIRS_DIR}'",
    )
    return True


def ensure_protected_dirs_seeded() -> list[str]:
    """Ensure /data/protected-dirs/ is populated via legacy migration or one-time default seeding."""
    try:
        if _migrate_legacy_protected_dirs_file():
            return []
        copied = fs.seed_directory_from_defaults(
            config.DEFAULT_PROTECTED_DIRS_DIR,
            config.PROTECTED_DIRS_DIR,
            ".conf",
        )
    except OSError:
        return []
    if copied:
        logging_store.append_log(
            "mapping",
            "INFO",
            f"Seeded {len(copied)} default protected folder pack(s) into {config.PROTECTED_DIRS_DIR}: {', '.join(copied)}",
        )
    return copied


def read_protected_dirs() -> dict:
    """Read all per-pack files from /data/protected-dirs/*.conf into structured section payloads."""
    ensure_protected_dirs_seeded()
    config.PROTECTED_DIRS_DIR.mkdir(parents=True, exist_ok=True)
    sections: list[dict] = []
    flat_patterns: list[str] = []

    for pack_file in sorted(config.PROTECTED_DIRS_DIR.glob("*.conf")):
        if not pack_file.is_file():
            continue
        pack_name = pack_file.stem.strip().lower()
        text = pack_file.read_text(encoding="utf-8", errors="replace")
        try:
            pats = parse_protected_pack_patterns(text)
        except ValueError:
            pats = []
        sections.append({
            "name": pack_name,
            "filename": pack_file.name,
            "content": text,
            "patterns": pats,
            "has_default": has_default_protected_pack(pack_name),
        })
        for pat in pats:
            if pat not in flat_patterns:
                flat_patterns.append(pat)

    return {
        "dir": str(config.PROTECTED_DIRS_DIR),
        "exists": bool(sections),
        "sections": sections,
        "patterns": flat_patterns,
    }


def save_protected_pack(name: str, content: str) -> dict:
    """Validate and atomically save a single protected folder pack under /data/protected-dirs/<name>.conf."""
    config.PROTECTED_DIRS_DIR.mkdir(parents=True, exist_ok=True)
    writable, reason = fs.is_dir_writable(config.PROTECTED_DIRS_DIR)
    if not writable:
        raise PermissionError(f"{config.PROTECTED_DIRS_DIR} directory is not writable ({reason}).")

    clean = _normalize_pack_name(name)
    pats = parse_protected_pack_patterns(content or "")
    text = (content or "").replace("\r\n", "\n")
    if text and not text.endswith("\n"):
        text += "\n"
    dst = config.PROTECTED_DIRS_DIR / f"{clean}.conf"
    fs.write_atomic_text(dst, text)
    logging_store.append_log("mapping", "INFO", f"Saved protected pack '{dst.name}' ({len(pats)} patterns)")
    return {
        "pack": {
            "name": clean,
            "filename": dst.name,
            "content": text,
            "patterns": pats,
            "has_default": has_default_protected_pack(clean),
        },
        "protected_dirs": read_protected_dirs(),
    }


def reset_protected_pack_to_default(name: str) -> dict:
    """Restore a single bundled protected pack from src/defaults/protected-dirs/<name>.conf."""
    clean = _normalize_pack_name(name)
    src = config.DEFAULT_PROTECTED_DIRS_DIR / f"{clean}.conf"
    if not src.is_file():
        raise FileNotFoundError(f"No bundled default protected pack exists for '{clean}'.")
    content = src.read_text(encoding="utf-8", errors="replace")
    res = save_protected_pack(clean, content)
    seeded = fs.read_seeded_names(config.PROTECTED_DIRS_DIR)
    if src.name not in seeded:
        seeded.add(src.name)
        fs.write_seeded_names(config.PROTECTED_DIRS_DIR, seeded)
    return res


def restore_missing_default_protected_packs() -> dict:
    """Re-copy any missing bundled protected packs without overwriting existing user-edited packs."""
    config.PROTECTED_DIRS_DIR.mkdir(parents=True, exist_ok=True)
    writable, reason = fs.is_dir_writable(config.PROTECTED_DIRS_DIR)
    if not writable:
        raise PermissionError(f"{config.PROTECTED_DIRS_DIR} directory is not writable ({reason}).")
    restored = fs.restore_missing_defaults(
        config.DEFAULT_PROTECTED_DIRS_DIR,
        config.PROTECTED_DIRS_DIR,
        ".conf",
    )
    if restored:
        logging_store.append_log(
            "mapping",
            "INFO",
            f"Restored {len(restored)} missing protected folder pack(s): {', '.join(restored)}",
        )
    return {"restored": restored, "count": len(restored), "protected_dirs": read_protected_dirs()}


def delete_protected_pack(name: str) -> dict:
    """Delete a single protected pack file from /data/protected-dirs/ (marked seeded so it will not respawn)."""
    clean = _normalize_pack_name(name)
    target = config.PROTECTED_DIRS_DIR / f"{clean}.conf"
    if not target.is_file():
        raise FileNotFoundError(f"Protected folder pack not found: {target.name}")
    target.unlink()
    seeded = fs.read_seeded_names(config.PROTECTED_DIRS_DIR)
    if has_default_protected_pack(clean) and target.name not in seeded:
        seeded.add(target.name)
        try:
            fs.write_seeded_names(config.PROTECTED_DIRS_DIR, seeded)
        except OSError:
            pass
    logging_store.append_log("mapping", "INFO", f"Deleted protected pack '{target.name}'")
    return {"deleted": target.name, "protected_dirs": read_protected_dirs()}


def load_protected_dir_patterns(excluded_sections: list[str] | set[str] | None = None) -> list[str]:
    """Return active protected folder patterns, omitting any pack names listed in `excluded_sections`."""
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
