# `src/` — Application Source Tree

This directory contains the entire RetroBridge application copied into `/app/` inside the Docker image (with `/scripts` symlinked to `/app/scripts` for convenient CLI execution).

## Architectural Overview

RetroBridge follows a lightweight, zero-database, zero-pip-dependency separation of concerns built purely on Python 3.12 stdlib + `rclone`:

- **Controller & Supervisor (`server.py`, `web.py`):** Process lifecycle, startup validation, optional dev hot-reload, HTTP Basic Auth, and REST API routing.
- **Transversal Core (`core/`):** Shared configuration, filesystem/hardlink probes, RomM client, job lock engine, catalog helpers, and update-safe `/data/` stores.
- **Actionable Business Scripts (`scripts/`):** Self-contained domain scripts orchestrated by `web.py` and directly invokable via CLI / cron.
- **Views (`ui.html`, `static/`):** Vanilla HTML, CSS, and per-tab JavaScript modules (no build toolchain).
- **Static Configuration & Defaults (`config/`, `defaults/`, `docs/`):** Per-language i18n catalogs, read-only default templates seeded once into `/data/`, and embedded user guides.

## Top-Level Files

| File | Role |
| --- | --- |
| `server.py` | Process supervisor: validates `.env` fail-fast, seeds `/data/` defaults, spawns `web.py`, captures/rotates logs (`/data/retrobridge.log`), and watches file mtimes when `AUTO_RELOAD=1`. |
| `web.py` | Thin `ThreadingHTTPServer` REST controller serving `ui.html`, `/static/*`, icons, and `/api/*` endpoints, including synchronous pre-flight hardlink verification (`HTTP 422`) before ROM projections. |
| `ui.html` | Single-page responsive dashboard skeleton hosting all 6 tabs (Projection, Deploy, OS Mappings, Tools, Maintenance, Help) and the shared confirmation/error modal. |
| `favicon.svg`, `favicon.ico`, `apple-touch-icon.png` | Browser tab and mobile home-screen icons served without authentication. |
