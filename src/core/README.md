# `src/core/` — Transversal Core Libraries & Stores

Shared infrastructure, configuration, and cross-cutting domain utilities used by `server.py`, `web.py`, and all modules in `src/scripts/`.

## Design Approach

- **Strict one-way dependency boundary:** Modules in `src/core/` may only import Python stdlib or sibling `core.*` modules — never `scripts.*` or `web.py`.
- **Zero database & atomic I/O:** Every persistent file under `/data/` is human-inspectable JSON, TSV, or plain text written atomically via sibling temp files (`os.replace`).
- **Never call `chmod`:** File permissions rely strictly on container `PUID:PGID` to preserve NAS ACLs.

## Files

| File | Role |
| --- | --- |
| `__init__.py` | Package marker summarizing the core modules. |
| `config.py` | Centralized version (`APP_VERSION`), RomM `>= 5.5.2` constants, flexible ROM/BIOS path resolution, strict path-traversal guards, and fail-fast startup validation. |
| `fs.py` | Atomic file writes, per-target mutual exclusion locks, reusable `check_rom_hardlinks()` / `ensure_rom_hardlinks_ready()` probes (`st_dev` + real `os.link()`), generic `.seeded.json` directory seeding, MD5 streaming, and empty-directory pruning. |
| `catalog.py` | Transversal ROM catalog utilities: RomM `fs_path` normalization, platform include/exclude filtering, arcade subfolder & homonym discovery, Western/Latin title fallback, editorial arcade deduplication, and `.txt`/`.tsv` row formatting. |
| `mappings.py` | Update-safe store for `/data/mappings/*.tsv` (ROM/BIOS OS mappings) and `/data/protected-dirs/*.conf` (per-pack protected folder rules, including one-time legacy `/data/protected-dirs.txt` migration). |
| `presets.py` | Flat prefixed JSON preset registry (`/data/presets/{project-rom,project-bios,deploy-rom,deploy-bios}-*.json`) with pluggable per-kind normalizers and save-time validators. |
| `reports.py` | Pure presentation formatters converting structured ROM/BIOS projection reports and 8-point health audit payloads into localized plain text (keeps formatting decoupled from domain scripts). |
| `romm_client.py` | Read-heavy RomM `>= 5.5.2` REST API client (`platforms`, `roms`, `firmware`, `collections`) with strictly additive collection writes (`POST` only; zero `PUT`/`PATCH`/`DELETE`). |
| `jobs.py` | Resilient global single-job lock (`HTTP 409 Conflict` when busy), `/data/jobs-state.json` persistence for browser-refresh reconnection, live progress tracking, and cooperative subprocess cancellation. |
| `i18n.py` | Hot-reloading loader for `src/config/i18n/<lang>.json`, providing backend `t()` interpolation with English fallback and serving `/api/i18n`. |
| `logging_store.py` | Thread-safe timestamped logger writing to `/data/retrobridge.log` with 512 KB rotation, tail reading, download, and log clearing. |
| `help_docs.py` | Localized loader for `src/docs/HELP-<lang>.md` served to the Web UI Help tab. |
