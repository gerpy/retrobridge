# RetroBridge

**Author / Credits:** Tokumeino *(vibe-coded with Gemini)*

RetroBridge is a lightweight, database-free, Dockerized Web UI and CLI companion for **RomM (`>= 5.5.2`)**. It bridges your central RomM library and multiple retro emulation handhelds in three steps: **curate** your collections, **project** per-device ROM and BIOS trees, and **deploy** incremental updates over SFTP (`rclone`).

![RetroBridge Web UI demo showing RomM projection presets, SFTP deployment, OS mappings, and curation audits](docs/assets/retrobridge-demo.gif)

> **Looking for the full manual?** Read the **[User Guide (English)](src/docs/HELP-en.md)** for detailed tab-by-tab instructions, RomM `5.5+` arcade `config.yml` setup, SFTP/Tailscale hardening, and storage internals. Also available in **[Français](src/docs/HELP-fr.md)** and **[Español](src/docs/HELP-es.md)** (and directly inside the Web UI **Help** tab).

---

## Key Features

- **Zero-Copy ROM Projections (Hardlinks):** Builds per-console folder trees under `ROMs/Projections/<Target>` using filesystem hardlinks (`os.link()`), so games take **zero extra disk space**. Supports multi-disc `.m3u` layouts, RomM `5.5+` arcade subfolder routing (`fbneo`, `fba`, `mame`, `neogeomvs`), boolean collection filters (`OR` blocks of `AND / NOT` conditions), and per-pack protected folders (`/data/protected-dirs/*.conf`).
- **MD5-Verified BIOS Projections (API Copies):** Downloads firmwares directly from RomM's API into `BIOS/Projections/<Target>` as verified copies (BIOS files are **copied, not hardlinked**, leaving `BIOS/Master` untouched). Caches checksums in `.retrobridge-bios-manifest.json`, routes OS-specific subfolders, and supports per-file renames (`slug/file`) and exclusions (`-`).
- **Incremental SFTP Push Deployment (`rclone`):** Syncs projected ROM or BIOS folders to Linux and Android handhelds with dual **LAN / Tailscale WAN** endpoints, live progress tracking, 3-layer case-insensitive exclusions (preserving console artwork, gamelists, saves, and native OS folders), dry-run deletion warnings, safe `rclone copy` defaults for BIOS, and obscured local secrets (`/data/deploy-secrets.json`).
- **7 Bundled OS Profiles (Per-File, Editable & Update-Safe):** Ships independent files for `ES-DE / RetroArch`, `Spruce OS`, `OnionOS`, `muOS`, `KNULLI / Batocera`, `ArkOS / ROCKNIX`, and `MinUI / NextUI` across mappings (`src/defaults/mappings/*.tsv`), protected folder packs (`src/defaults/protected-dirs/*.conf`), and SFTP exclusion templates (`src/defaults/deploy-templates/*.conf`). Each directory is seeded once into `/data/` via `.seeded.json` so `git pull` never overwrites your edits or resurrects deleted files, and custom user files can be dropped in freely.
- **Collection Tools & Read-Only Curation Audits:** Export readable `.txt` or `.tsv` ROM lists, build new RomM manual collections from nested set operations (`AND / OR / NOT`), import strict `[platform]` text lists (zero ghost ROMs, strictly additive `POST`-only API calls), and run 4 read-only audits (**Coverage & Orphans**, **Modular Arcade Parity A vs B**, **Unified Duplicates**, **Catalog Hygiene**).
- **Reliability, Health Audit & CLI:** Single-job concurrency lock, automatic reconnection after browser refresh, 8-point Health Audit, persistent rotating logs (`/data/retrobridge.log`), multilingual Web UI (`EN / ES / FR`), and `/scripts/project.py` CLI for SSH or cron automation.

---

## Technical Prerequisites & Stack

### Tech Stack (Zero-Database Design)

- **Container Runtime:** Docker & Docker Compose (`python:3.12-slim` + official `rclone:1.68` binary)
- **Backend:** Pure **Python 3.12 standard library** — zero external `pip` packages, zero database engine (all configuration and state live in human-readable JSON/TSV files under `/data`)
- **Frontend:** Vanilla HTML, CSS, and modular JavaScript — no Node.js or build toolchain required

### Environment Requirements

- **RomM `>= 5.5.2`** reachable from the RetroBridge container, with a **Client API Token** created in RomM (*Settings → Client API Tokens*):
  - Required scopes: `platforms.read`, `roms.read`, `firmware.read`, `collections.read`
  - Optional scope: `collections.write` (only needed to create new collections from the Tools & Audit tabs)
- **Shared Filesystem for ROM Hardlinks:** ROMs Master and Projections folders do **not** need to be named `Master` or `Projections` — configure `ROMS_MASTER_SUBDIR` and `ROMS_PROJECTIONS_SUBDIR` under one shared host mount (`ROMS_ROOT_PATH`). Both must reside on the **same host filesystem / NAS shared folder** (not two separate Btrfs shared folders) so `os.link()` works without copying bytes; RetroBridge verifies this live before every ROM projection and shows a troubleshooting dialog if hardlinks fail. *(BIOS files are copied via the RomM API and can live on two completely independent host paths and volumes.)*
- **SFTP Access on Target Handhelds (for Deploy tab):** SSH/SFTP enabled on Linux handhelds, or **Termux (`openssh`)** / **MiXplorer** on Android devices. Optional **Tailscale** for remote WAN pushes.
- **Arcade Subfolders (optional):** If you organize arcade romsets into subfolders (`fbneo/cps1`, `mame/mame2003plus`, etc.), declare multi-depth `filesystem.structure` templates in RomM's `config.yml` — see **[Appendix A in the User Guide](src/docs/HELP-en.md#appendix-a--arcade-folder-structure--romm-configyml--552)**.

---

## Installation & Quick Start (Docker Compose)

### 1. Clone the repository and create `.env`

```bash
git clone https://github.com/gerpy/retrobridge.git
cd retrobridge
cp .env.template .env
```

### 2. Check your RomM UID/GID and Docker network

RetroBridge never runs `chmod` so your NAS ACLs stay intact; match the `PUID`/`PGID` and Docker network used by your RomM container:

```bash
docker exec romm id
docker inspect -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}} {{end}}' romm
```

### 3. Configure `.env`

Edit `.env` and fill in your environment values:

| Variable | Description | Example |
| --- | --- | --- |
| `ROMM_URL` | Internal Docker URL or host URL of your RomM instance | `http://romm:8080` |
| `ROMM_API_TOKEN` | Client API Token generated in RomM | `rmm_...` |
| `ROMM_NETWORK` | External Docker network shared with RomM | `romm-net` |
| `ROMS_ROOT_PATH` | Shared host parent folder mounted at `/roms` (same filesystem / NAS shared folder) | `/path/to/emulation/ROMs` |
| `ROMS_MASTER_SUBDIR` | Relative subfolder inside `ROMS_ROOT_PATH` holding RomM's master ROMs (free name) | `Master` |
| `ROMS_PROJECTIONS_SUBDIR` | Relative subfolder inside `ROMS_ROOT_PATH` for projected console trees (free name) | `Projections` |
| `BIOS_MASTER_PATH` | Host path to RomM's master BIOS directory (mounted read-only, free name/volume) | `/path/to/emulation/BIOS/Master` |
| `BIOS_PROJECTIONS_PATH` | Host path for MD5-verified BIOS projections (free name/volume) | `/path/to/emulation/BIOS/Projections` |
| `DATA_PATH` | Persistent runtime folder for presets, mappings, secrets, and logs | `./data` |
| `PUID` / `PGID` | User and group IDs matching your RomM container | `1000` / `1000` |
| `DASHBOARD_PORT` | Host port exposing the Web UI | `7677` |

Make sure your projection directories exist on your host:

```bash
mkdir -p /path/to/emulation/ROMs/Projections /path/to/emulation/BIOS/Projections
```

### 4. Build and start RetroBridge

```bash
docker compose up -d --build
```

Open `http://<your-host>:7677` (or your configured `DASHBOARD_PORT`) in a browser.

### 5. Verify with the 8-Point Health Audit

Go to the **Maintenance** tab and click **Run full audit**, or run it from the command line:

```bash
docker exec retrobridge python3 /scripts/project.py --audit --lang en
```

This checks RomM connectivity and version (`>= 5.5.2`), read/write permissions, same-device hardlink support (`st_dev`), mappings, arcade sources, presets, projections, and `rclone`.

### Updating via Git

```bash
git pull
docker compose up -d --build
```

Rebuilds take ~2 seconds because the Python + `rclone` base layer stays cached, while your presets, edited OS mappings, SFTP secrets, and logs remain untouched inside `${DATA_PATH:-./data}`.

### Local Development (Hot-Reload)

Mount `./src` read-only into `/app` and enable automatic worker reloads on file edits:

```bash
docker compose -f docker-compose.yml -f docker-compose.dev.yml up
```

---

## Documentation & CLI

- **Full User Guide:** **[src/docs/HELP-en.md](src/docs/HELP-en.md)** (English) · **[src/docs/HELP-fr.md](src/docs/HELP-fr.md)** (Français) · **[src/docs/HELP-es.md](src/docs/HELP-es.md)** (Español)
  - Covers every tab in detail, RomM `5.5+` arcade `config.yml` setup, console SSH/SFTP & Tailscale hardening, storage internals, and File System Access API notes.

### CLI & Cron Usage

Every actionable backend script lives under `src/scripts/` (symlinked at `/scripts` inside Docker) and can be run either through the unified `/scripts/project.py` wrapper or directly:

```bash
# Run the 8-point health audit
docker exec retrobridge python3 /scripts/health_audit.py --lang en
# (or via the unified CLI: python3 /scripts/project.py --audit --lang en)

# List saved presets
docker exec retrobridge python3 /scripts/project.py --list

# Simulate (dry-run) or apply a ROM / BIOS projection preset
docker exec retrobridge python3 /scripts/project_roms.py project-rom-my-handheld --lang en
docker exec retrobridge python3 /scripts/project_roms.py project-rom-my-handheld --apply --lang en
docker exec retrobridge python3 /scripts/project_bios.py project-bios-my-handheld --apply --lang en

# Test SFTP connectivity or run a dry-run / push deploy
docker exec retrobridge python3 /scripts/deploy_sftp.py deploy-rom-my-handheld --test
docker exec retrobridge python3 /scripts/deploy_sftp.py deploy-rom-my-handheld --push --lang en
```

---

## Repository & Runtime Layout

```text
retrobridge/
├── .dockerignore
├── .env.template                      # Documented environment template (copy to .env)
├── .gitignore
├── Dockerfile                         # Python 3.12-slim + rclone 1.68 + COPY src/ /app/
├── docker-compose.yml                 # Production compose driven 100% by .env
├── docker-compose.dev.yml             # Local dev override (./src:/app:ro + AUTO_RELOAD=1)
├── LICENSE                            # GNU General Public License v3.0
├── README.md
├── docs/assets/retrobridge-demo.gif   # README preview animation (excluded from Docker builds)
├── src/                               # Clean Controller / Core / Scripts / Views layout
│   ├── server.py                      # Supervisor, startup validator & optional hot-reload
│   ├── web.py                         # Controller: thin HTTP server & REST router
│   ├── ui.html                        # View: responsive multilingual dashboard (EN / ES / FR)
│   ├── static/                        # View: app.css + modular js/tab_*.js files
│   ├── core/                          # Transversal infrastructure & stores:
│   │                                  #   config, fs (hardlink probe), catalog, mappings,
│   │                                  #   presets, reports, i18n, jobs, logging_store, romm_client, help_docs
│   ├── scripts/                       # Actionable business scripts (symlinked at /scripts):
│   │                                  #   project.py, project_roms.py, project_bios.py, deploy_sftp.py,
│   │                                  #   collections_tools.py, curation_audits.py, health_audit.py
│   ├── config/i18n/                   # Per-language catalogs (en.json, es.json, fr.json)
│   ├── defaults/                      # Read-only seed templates (mappings/*.tsv, protected-dirs/*.conf, deploy-templates/*.conf)
│   └── docs/                          # Embedded user guides (HELP-en.md, HELP-es.md, HELP-fr.md)
└── data/                              # Local persistent volume (ignored by Git)
    ├── presets/                       # Flat JSON presets (project-rom-*, project-bios-*, deploy-*)
    ├── mappings/                      # Editable OS mappings (*.tsv) + .seeded.json
    ├── protected-dirs/                # Editable protected ROM folder packs (*.conf) + .seeded.json
    ├── deploy-templates/              # Editable SFTP exclusion templates (*.conf) + .seeded.json
    ├── deploy-secrets.json            # Obscured rclone SFTP passwords
    ├── jobs-state.json                # Async job history
    ├── tools-config.json              # Saved Tools tab preferences
    └── retrobridge.log                # Rotating application log
```

---

## Security & Safety Principles

- **Read-only master library:** `ROMs/Master` and `BIOS/Master` are never modified, renamed, or deleted by RetroBridge.
- **Strictly additive RomM API writes:** Only `POST /api/collections` and `POST /api/collections/{id}/roms` are ever called (zero `PUT`, `PATCH`, or `DELETE` calls; zero ghost ROMs).
- **ACL preservation:** RetroBridge never invokes `chmod`; permissions follow `PUID:PGID`.
- **Safe SFTP & secrets:** Passwords are stored obscured via `rclone obscure` in `/data/deploy-secrets.json` and passed exclusively via the `RCLONE_SFTP_PASS` environment variable (never CLI arguments). `--delete-excluded` is never passed to `rclone`, and BIOS deploy presets default to `rclone copy`.
- **Fail-fast startup validation:** Rejects missing or placeholder `ROMM_URL` / `ROMM_API_TOKEN` values on startup with a clear error message.

---

<sub>Licensed under the <a href="LICENSE">GNU General Public License v3.0 (GPL-3.0-or-later)</a>.</sub>
