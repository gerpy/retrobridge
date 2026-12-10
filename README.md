# RetroBridge v0.9.0

**Author / Credits:** Tokumeino *(vibe-coded with Gemini)*

RetroBridge is a lightweight, database-free, Dockerized Web UI and CLI companion for **RomM (`>= 5.5.2`)**. It projects zero-copy hardlinked ROM trees and MD5-verified BIOS folders for multiple retro handhelds, deploys them over SFTP (`rclone`), and provides read-only curation audits and safe RomM collection tools.

![RetroBridge Web UI demo showing RomM projection presets, SFTP deployment, OS mappings, and curation audits](docs/assets/retrobridge-demo.gif)

---

## Key Features

- **Zero-Copy ROM Projections:** builds target console folders under `ROMs/Projections/<Target>` via filesystem hardlinks (`os.link()`), with multi-disc `.m3u` generation, RomM `5.5+` arcade subfolder routing (`fbneo`, `fba`, `mame`, `neogeomvs`), DNF collection filtering (`OR` blocks of `AND / NOT` conditions), and protected folder packs (`/data/protected-dirs.txt`).
- **MD5-Verified BIOS Projections:** downloads firmwares from RomM's API into `BIOS/Projections/<Target>`, caches MD5 hashes, routes OS-specific subfolders, and supports per-file exclusions (`-`) and renames (`slug/file`).
- **SFTP Push Deployment (`rclone`):** dual LAN / Tailscale WAN endpoints, live JSON progress, 3-layer case-insensitive exclusions, dry-run deletion warnings, `rclone copy` defaults for BIOS, and encrypted local secrets (`/data/deploy-secrets.json`).
- **7 Bundled OS Mapping Profiles (Editable & Update-Safe):** `ES-DE / RetroArch`, `Spruce OS`, `OnionOS`, `muOS`, `KNULLI / Batocera`, `ArkOS / ROCKNIX`, and `MinUI / NextUI`. Bundled templates in `src/defaults/mappings/` are seeded once into `/data/mappings/` via `.seeded.json` so `git pull` never overwrites edited tables or resurrects deleted/renamed ones, with an on-demand **Restore default** button in the UI.
- **Tools & Curation Audits:** `.txt` / `.tsv` list exporter, hierarchical set-based RomM collection builder (`AND / OR / NOT`), strict `[platform]` list importer (zero ghost entries, strictly additive `POST`-only API calls), plus 4 read-only audits (**Coverage & Orphans**, **Modular Arcade Parity A vs B**, **Unified Duplicates**, **Catalog Hygiene**).
- **Maintenance & CLI:** single-job lock, live recovery tools, 8-point Health Audit, persistent rotating logs (`/data/retrobridge.log`), and `/scripts/project.py` CLI for SSH or cron.

---

## Quick Start (Docker Compose)

```bash
git clone https://github.com/<your-user>/retrobridge.git
cd retrobridge
cp .env.template .env
```

Edit `.env` and set at least:
- `ROMM_URL` — internal Docker URL (e.g. `http://romm:8080`) or host URL of your RomM instance
- `ROMM_API_TOKEN` — Client API Token created in RomM (`platforms.read`, `roms.read`, `firmware.read`, `collections.read`, plus optional `collections.write`)
- `ROMS_PATH` — host directory containing both `Master/` and `Projections/` on the **same filesystem mount** (required for zero-copy hardlinks)
- `BIOS_PATH` — host directory containing `Master/` and `Projections/`
- `PUID` / `PGID` — user and group IDs matching your RomM container (`docker exec romm id`)

Start RetroBridge:

```bash
docker compose up -d --build
```

Open `http://<your-host>:7677` (or the `DASHBOARD_PORT` set in `.env`).

### Updating via Git

```bash
git pull
docker compose up -d --build
```

Rebuilding takes ~2 seconds because the Python + `rclone` base layer stays cached, while your personal presets, edited mappings, secrets, and logs stay untouched inside `${DATA_PATH:-./data}`.

### Local Development (Hot-Reload)

Use the development override to mount `./src` read-only into `/app` and enable automatic worker reloads on file edits:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up
```

---

## Repository & Runtime Layout

```text
retrobridge/
├── .dockerignore
├── .env.template                      # Documented environment template (copy to .env)
├── .gitignore
├── Dockerfile                         # Python 3.12-slim + rclone + COPY src/ /app/
├── docker-compose.yml                 # Production compose driven 100% by .env
├── docker-compose.dev.yml             # Local dev override (./src:/app:ro + AUTO_RELOAD=1)
├── README.md
├── src/                               # Versioned application code & read-only defaults
│   ├── server.py                      # Supervisor, startup validator & optional hot-reload
│   ├── web.py                         # HTTP server & REST router
│   ├── engine.py                      # CLI facade
│   ├── ui.html                        # Responsive multilingual dashboard (EN / ES / FR)
│   ├── scripts/project.py             # CLI wrapper (also symlinked at /scripts/project.py)
│   ├── core/                          # config, fs, i18n, jobs, logging_store, presets, romm_client
│   ├── tabs/                          # roms, bios, deploy, mappings, tools, curation, maintenance, help_docs
│   ├── config/                        # deploy-templates.json, translations.json
│   ├── defaults/                      # Read-only seed templates (protected-dirs + 14 OS mappings)
│   ├── docs/                          # Embedded user guides (HELP_en.md, HELP_es.md, HELP_fr.md)
│   └── static/                        # app.css + modular js/ files
└── data/                              # Local persistent volume (ignored by Git)
    ├── presets/                       # Flat JSON presets (project-rom-*, project-bios-*, deploy-*)
    ├── mappings/                      # Editable OS mappings + .seeded.json manifest
    ├── protected-dirs.txt             # Active protected ROM folder packs
    ├── deploy-secrets.json            # Obscured rclone SFTP passwords
    ├── jobs-state.json                # Async job history
    ├── tools-config.json              # Saved Tools tab preferences
    └── retrobridge.log                # Rotating application log
```

---

## CLI Usage

```bash
docker exec retrobridge python3 /scripts/project.py --audit --lang en
docker exec retrobridge python3 /scripts/project.py --list
docker exec retrobridge python3 /scripts/project.py project-rom-my-handheld --lang en
docker exec retrobridge python3 /scripts/project.py project-rom-my-handheld --apply --lang en
```

---

## Security & Safety Principles

- `ROMs/Master` is never modified or deleted by RetroBridge.
- RomM write operations are strictly additive (`POST /api/collections` and `POST /api/collections/{id}/roms` only; zero `PUT`, `PATCH`, or `DELETE` calls).
- SFTP passwords are stored obscured in `/data/deploy-secrets.json` and passed to `rclone` via environment variables (`RCLONE_SFTP_PASS`), never CLI arguments.
- Startup configuration validation fails fast with clear error messages if `ROMM_URL` or `ROMM_API_TOKEN` is missing or left at its template placeholder.
