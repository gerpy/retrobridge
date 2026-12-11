# `src/config/` — Static Application Configuration

Read-only application configuration shipped with the RetroBridge image.

## Design Approach

- User-editable templates (OS mappings, protected folder packs, SFTP exclusion templates) live in `src/defaults/` and are seeded once into `/data/` so `git pull` never clobbers user changes.
- `src/config/` holds only application-bundled localization catalogs split into independent per-language files.

## Contents

| Path | Role |
| --- | --- |
| `i18n/` | Per-language JSON translation catalogs (`en.json`, `es.json`, `fr.json`) loaded dynamically by `src/core/i18n.py` (see `i18n/README.md`). |
