# `src/scripts/` — Actionable Business Scripts (Web & CLI)

This directory holds the actual domain engines that perform RetroBridge's work. Inside Docker, `/scripts` is symlinked to `/app/scripts` so every runnable script can be executed directly via `docker exec` or cron as well as orchestrated by `web.py`.

## Design Approach

- **Web UI as a wrapper over scripts:** Every business workflow lives here as clean, standalone Python functions consuming `src/core/*`, with zero HTTP or HTML coupling.
- **Direct CLI execution:** `project.py`, `project_roms.py`, `project_bios.py`, `deploy_sftp.py`, and `health_audit.py` each expose a `main()` CLI entrypoint with `--help` and safe dry-run defaults.
- **Read-only master invariant:** Scripts never write, rename, or delete anything in ROMs Master or BIOS Master.

## Files

| File | Role |
| --- | --- |
| `__init__.py` | Package marker for RetroBridge business scripts. |
| `project.py` | Unified CLI dispatcher (`--list`, `--audit`, `<preset_id> [--apply] [--kind] [--lang]`) routing to `project_roms`, `project_bios`, `deploy_sftp`, or `health_audit`. |
| `project_roms.py` | ROM projection engine: pre-flight hardlink check, DNF boolean collection filtering, RomM `5.5+` arcade routing & homonym priority, multi-disc `.m3u` generation, zero-copy `os.link()` sync, manifest & `<Target>.tsv` export, plus direct CLI. |
| `project_bios.py` | BIOS projection engine: downloads firmwares from RomM's API as MD5-verified copies (never hardlinked), caches checksums in `.retrobridge-bios-manifest.json`, applies `bios-*.tsv` routing/renames/exclusions, plus direct CLI. |
| `deploy_sftp.py` | SFTP deployment engine powered by `rclone`: dual LAN / Tailscale WAN endpoints, isolated obscured secrets (`/data/deploy-secrets.json` via `RCLONE_SFTP_PASS`), per-file `/data/deploy-templates/*.conf` exclusions, 3-layer `--ignore-case` rules, JSON stats streaming, plus direct CLI (`--test`, `--push`). |
| `collections_tools.py` | Three standalone RomM utilities: `.txt`/`.tsv` list exporter (including A/B set operations and editorial arcade merging), hierarchical `AND/OR/NOT` collection builder, and strict `[platform]` list importer (zero ghost ROMs, `POST`-only writes). |
| `curation_audits.py` | Four read-only curation diagnostic engines: Coverage & Orphans, Modular Arcade Parity (Set A vs Set B + ZIP/BIOS health), Unified Duplicates (regions, patch pairs, arcade internals, cross-platform ports), and Catalog Hygiene (PAL 50/60 Hz, multi-disc sheets, unidentified entries). |
| `health_audit.py` | 8-point Health Audit (`romm`, `permissions`, `hardlinks`, `mappings`, `arcade`, `presets`, `projections`, `deploy`), active job/lock recovery controls, and direct CLI (`--check`, `--lang`). |
