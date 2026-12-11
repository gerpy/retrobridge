# RetroBridge — User Guide

Version 0.9.5 · License: [GPL-3.0](https://github.com/gerpy/retrobridge/blob/main/LICENSE) · Author / Credits: **Tokumeino** *(vibe-coded with Gemini)*

---

## 1. What is RetroBridge for?

RetroBridge bridges your central **RomM** library on a NAS and your emulation handhelds or consoles through a clean **3-step workflow**:

1. **Curate in RomM:** organize your master ROMs (`ROMs/Master`), BIOS firmwares (`BIOS/Master`), platforms, and manual or smart collections in a single place.
2. **Project to intermediate NAS folders (`Projection from RomM`):** build tailored views per console inside `ROMs/Projections/<Target>` and `BIOS/Projections/<Target>`. ROMs use **zero-copy hardlinks** (zero duplicated gigabytes), while BIOS files are **copied via RomM's API with MD5 verification** (not hardlinked, leaving `BIOS/Master` untouched).
3. **Deploy incrementally to your consoles (`Deploy to Console`):** push each projected folder from the NAS to the target console over **SFTP (`rclone`)**, while preserving console-local files (artwork, gamelists, saves, native OS folders).

*Tip: for the initial bulk fill of a large microSD card (hundreds of GB), copy the projected folder once via a USB card reader; use SFTP Push afterwards for fast incremental updates.*

---

## 2. Feature List (v0.9.5)

- **Lightweight, database-free architecture:** flat JSON presets (`/data/presets/`), isolated secrets (`/data/`), pure Python 3.12 stdlib + `rclone`, and zero-copy ROM hardlinks on a shared volume.
- **Native RomM `>= 5.5.2` compliance:** direct support for emulator-family arcade platforms (`fbneo`, `fba`, `mame`, `mame-advmame`, `neogeomvs`, `neogeoaes`, `arcade`), lightweight catalog fetches (`with_provider_metadata=false`), and minimum-version checking in the Health Audit.
- **Multi-platform arcade routing & homonyms:** automatic discovery of arcade subfolders (`Master/fbneo/cps1`, `Master/fba/neogeo`, `Master/mame/mame2003plus`...), automatic per-system console directory routing (`cps1`/`CPS1`, `neogeo`/`NEOGEO`, `fbneo`/`FBNEO`, `MAME2003PLUS`), priority ordering, deduplication, and per-file homonym overrides.
- **Boolean collection filtering (DNF):** platform selection (Step A) combined with `OR` blocks of `AND` / `NOT` RomM collection conditions (Step B).
- **Multi-disc `.m3u` layouts:** choose between flat, subfolder (all files, with optional `.m3u` suffix for ES-DE), or `.m3u` at root + discs in `.MULTI`.
- **MD5-verified BIOS projection (API copies, not hardlinked):** downloads firmwares from RomM's API into `BIOS/Projections/<Target>` with an `(size, mtime, md5)` manifest cache in `.retrobridge-bios-manifest.json`, plus per-file rename (`slug/file -> target`) and exclude (`-`) rules in `bios-*.tsv`.
- **Guarded incremental SFTP Push (`rclone`):** dual LAN / Tailscale WAN endpoints with independent `--bwlimit`, obscured isolated passwords, 3-layer case-insensitive exclusions, SFTP connectivity + sentinel test, `--dry-run` preview with red deletion alert, `--delete-after` (ROMs), `rclone copy` (BIOS), and `--max-delete`.
- **Built-in mapping & protection editor:** 7 bundled OS families seeded once via `.seeded.json` (never overwritten on updates), plus full per-file editing of `/data/mappings/*.tsv` and `/data/protected-dirs/*.conf` packs with one-click default restoration.
- **Tools Tab — List Export (.txt / .tsv):** extract quote-free human-readable `.txt` lists (`[platform/subfolder] rom | game`, default) or 4-column `.tsv` files directly from RomM (selected platforms, platforms ∩ collection, and set operations A \ B, B \ A, A ∩ B, A ∪ B) with editorial arcade `.zip` variant merging, standardized lowercase hyphenated filenames, saved custom names, and direct local folder overwrite.
- **Tools Tab — Set-Based Collections:** create brand-new RomM manual collections from hierarchical nested `AND` / `OR` / `NOT` collection groups, with read-only preview and strictly additive API calls (`POST /api/collections` and `POST /api/collections/{id}/roms` using `ROMM_API_TOKEN` with `collections.write` scope — zero modifications or deletions).
- **Tools Tab — Collection Import:** load or paste a `.txt` / `.tsv` list (requiring an explicit `[platform]` prefix to prevent multi-platform filename collisions while keeping `| Game Title` optional), verify every file strictly against existing RomM ROMs (zero ghost entries), and create a brand-new manual collection.
- **Tools Tab — Curation Audits (4 read-only audits):** **Coverage & Orphans** (uncollected, unprojected, RomM ghosts, unindexed disk files), **Modular Arcade Parity** (dynamic Group A vs Group B checkboxes over real `Master/` subfolders, probable renames, subfolder mismatches, BIOS/ZIP header checks), **Unified Duplicates** (languages/regions/revisions, No-Intro original + `[T-En]`/`[Hack]` pairs, internal arcade duplicates, cross-platform ports), and **Catalog Hygiene** (50/60 Hz PAL home consoles, `.m3u`/`.cue` multi-disc health, unidentified entries), all filterable by RomM collection where applicable, with auto-suffixed `.txt` exports and audit collection creation.
- **Operations & CLI:** global single-process lock (`409 Conflict`), automatic browser reload reconnection, cooperative cancellation, emergency reset, 8-point Health Audit, rotating logs, EN / ES / FR UI, and CLI / cron runner (`/scripts/project.py`).

---

## 3. Prerequisites (Essentials)

- **RomM `>= 5.5.2` server** ([romm.app](https://romm.app) · [GitHub rommapp/romm](https://github.com/rommapp/romm)) reachable from the container (`ROMM_URL` in `.env`) with a **Client API Token** (`platforms.read`, `roms.read`, `firmware.read`, `collections.read`, plus `collections.write` if creating collections from the Tools or Audit tabs).
- **Multi-platform arcade folder structure (if you separate CPS1/2/3, Neo Geo, MAME, etc.):** RomM `5.5+` groups arcade sets by emulator family (`fbneo`, `fba`, `mame`, `neogeomvs`) and no longer treats `cps1`/`cps2`/`cps3` as standalone platforms. To keep system subfolders while letting RomM scan every game cleanly, **you must declare multi-depth `filesystem.structure` templates in RomM's `config.yml`** — see **Appendix A** at the end of this guide.
- **Shared volume for ROM hardlinks (flexible folder names):** configure `ROMS_ROOT_PATH` + `ROMS_MASTER_SUBDIR` and `ROMS_PROJECTIONS_SUBDIR` in `.env` (folders do not have to be named `Master` or `Projections`, but must live on the same host filesystem / NAS shared folder so `os.link()` works without copying data — verified automatically before every ROM projection). *(BIOS files are copied via the RomM API and use two independent paths: `BIOS_MASTER_PATH` and `BIOS_PROJECTIONS_PATH`.)*
- **Active SSH / SFTP server on each console** for deployment (and optionally hardened **Tailscale** for remote WAN pushes) — see **Appendix B**.

---

## 4. Tab 1 — Projection from RomM (ROMs & BIOS)

This unified tab manages both **ROMs Projection** (`project-rom-*.json`, blue card) and **BIOS Projection** (`project-bios-*.json`, green card) in the left sidebar.

### ROMs Projection (Zero-Copy Hardlinks)
- **Target & OS Mapping:** pick the `roms-*.tsv` table matching your target frontend (`ES-DE / RetroArch`, `Spruce OS`, `OnionOS`, `muOS`, `KNULLI / Batocera`, `ArkOS / ROCKNIX`, `MinUI / NextUI`) and set the output folder under `ROMs/Projections/`.
- **Multi-Disc Layout:** choose between **Flat**, **Subfolder (all files)** (optional `.m3u` folder suffix for ES-DE), or **`.m3u` at root + discs in subfolder** (`.MULTI` default).
- **Step A (Platforms):** include only checked platforms or all except checked ones.
- **Step B (Collections — DNF logic):** combine `OR` blocks of `AND` / `NOT` collection conditions, scoped to Step A platforms or across the full catalog.
- **Step C (Arcade sources & homonyms):** pick which subfolders to project per RomM 5.5+ arcade platform (`fbneo`, `fba`, `mame`, `neogeomvs`...), configure priority order, and set per-file overrides.
- **Step D (Protected folder packs):** all packs from `/data/protected-dirs/*.conf` are active by default; check a pack only to disable it on a specific preset.
- **Simulate & Apply:** **Simulate (Dry-Run)** previews exact additions, updates, and deletions; **Apply** writes zero-copy hardlinks, `.m3u` playlists, `.retrobridge-manifest.json`, and `<Target>.tsv`.

### BIOS Projection (MD5-Verified API Copies)
- Downloads firmwares directly from RomM's API into `BIOS/Projections/<Target>` (files are **copied, not hardlinked**, and `BIOS/Master` is never touched), verifies MD5 checksums via `.retrobridge-bios-manifest.json`, routes subfolders via `bios-*.tsv` (or flat), and exports `<Target>.tsv`.
- **Native RomM `5.5+` routing & `slug/file` rules:** place arcade BIOS archives under their standard filenames (`decocass.zip`, `pgm.zip`, `neogeo.zip`…) directly inside `BIOS/Master/fbneo/`, `BIOS/Master/fba/`, `BIOS/Master/mame/`, or `BIOS/Master/neogeomvs/`. The `bios-*.tsv` tables route or exclude (`-`) each platform cleanly, while `slug/file` rules remain available for single-folder exceptions (e.g. `neo-geo-cd/neocdz-fbneo.zip` → `fbneo/neocdz.zip`, or `nds/dsi_*.bin` → `-`).

---

## 5. Tab 2 — Deploy to Console (SFTP Push via rclone)

The sidebar separates **ROMs Deploy** (`deploy-rom-*.json`, blue) and **BIOS Deploy** (`deploy-bios-*.json`, green).

- **Copy vs Copy for BIOS / ROMs:** **Copy** duplicates a target of the same kind; **Copy for BIOS** (or **for ROMs**) preserves endpoints, username, and the server-side password while clearing the remote path and exclusions and switching BIOS defaults safely to **`rclone copy`**.
- **Dual Endpoints (LAN / Tailscale WAN):** one-click switch between LAN and Tailscale WAN with independent port and `--bwlimit`.
- **3-Layer Case-Insensitive Exclusions:** system files + active `/data/protected-dirs/*.conf` packs (on root ROM pushes) + editable per-console exclusions with per-file preset templates from `/data/deploy-templates/*.conf`. `--delete-excluded` is never passed to `rclone`.
- **Guardrails:** **Test SFTP** (with optional sentinel folder), **Simulate (`--dry-run`)** with red deletion banner, `--delete-after` default for ROMs, `rclone copy` recommended for BIOS, and `--max-delete`.

---

## 6. Tab 3 — OS Mappings & Protected Folders

- **ROMs (`roms-*.tsv`) and BIOS (`bios-*.tsv`) mappings:** 7 bundled OS profiles (`ES-DE / RetroArch`, `Spruce OS`, `OnionOS`, `muOS`, `KNULLI / Batocera`, `ArkOS / ROCKNIX`, `MinUI / NextUI`) are seeded once from `src/defaults/mappings/` into `/data/mappings/` and tracked in `.seeded.json`. Your edits and deletions are preserved across `git pull` updates, and bundled tables offer a **Restore default** button. Create (**+ New**), edit, duplicate (**Copy**), or delete tables directly in the UI.
- **Protected ROM folder packs (`/data/protected-dirs/*.conf`, at the bottom of the ROMs Mappings card):** each `.conf` file defines one independent pack protecting **top-level non-RomM folders** (e.g. `android*`, `emulators`, `gamenative`, `PORTS`) during ROM projections and inherited as `/<folder>/**` on root ROM SFTP pushes. Distinct from **Local console exclusions** (Tab 2), which protect **console-generated files inside ROM folders** (e.g. `Imgs/**`, `gamelist.xml`, `*.srm`, `.res/**`).

---

## 7. Tab 4 — Tools (Collections, Lists & Curation Audits)

This tab hosts standalone utilities grouped into two sidebar cards: **Collections & Lists** (3 tools) and **Curation Audits** (4 read-only audits).

### Tool 1 — List Export
- **Readable formats:** queries RomM directly (independent of projections) and outputs quote-free UTF-8 `.txt` files (`[platform/subfolder] rom | game`) by default, with an optional 4-column `.tsv` toggle.
- **Editorial view & Western titles (enabled by default):** merges duplicate arcade `.zip` romsets across `fbneo`, `neogeomvs`, `mame`, and `fba`, and substitutes Latin titles for Japanese/CJK entries (`fs_name_no_tags` on consoles, `alternative_names` / `slug` on arcade).
- **6 exports (scoped to Step 1 platforms):** all ROMs (`romm-selected-platforms.txt`), one collection (`romm-collection-<name>.txt`), and 4 set operations between A and B: **A \ B** (`romm-diff-<a>-not-in-<b>.txt`), **B \ A** (`romm-diff-<b>-not-in-<a>.txt`), **A ∩ B** (`romm-inter-<a>-and-<b>.txt`), and **A ∪ B** (`romm-union-<a>-or-<b>.txt`).
- **Standardized filenames, custom names & local folder:** each field shows its normalized default in gray; enter custom names for single exports, click **Download all (overwrite)** for batch export, and click **Save** to persist settings and your local folder (see **Appendix C** for HTTPS / File System Access API).

### Tool 2 — Set-Based Collections
- **Hierarchical set operations:** build nested `AND (∩)`, `OR (∪)`, and `NOT (¬)` groups over existing RomM collections (with quick templates `A ∪ B`, `A ∩ B`, `A \ B`, `(A ∪ B) \ C` and live formula preview).
- **Arcade variants & platform scope:** choose between editorial mode (1 canonical ROM per `.zip`, or all matching variants) and strict `rom_id` mode, with an optional platform filter.
- **Strictly additive safety:** uses your existing **`ROMM_API_TOKEN`** from `.env` directly (requires `collections.write` scope; otherwise RomM returns a clean `HTTP 403`), rejects duplicate collection names, and only calls `POST /api/collections` and `POST /api/collections/{id}/roms` (zero `PUT`/`PATCH`/`DELETE`).

### Tool 3 — Collection Import
- **Safe format (platform required, 3rd column optional):** load a local `.txt` / `.tsv` file or paste lines directly. Every line must specify its platform (`[fba/neogeo] pnyaa.zip | Pochi and Nyaa`, `[snes] Alcahest.sfc` without 3rd column, or TSV with a `platform` column) to prevent collisions between multi-platform games sharing identical `.zip`/`.chd` filenames. Blank lines and `#` comments are ignored.
- **Strict verification (zero ghost ROMs):** resolves lines strictly against existing RomM `rom_id`s. Lines missing `[platform]`, not found, or ambiguous across subfolders are flagged and skipped in **Preview (Dry-Run)**; only verified ROMs are added to the brand-new collection via `POST /api/collections` and `POST /api/collections/{id}/roms`.

### Curation Audits (read-only + `.txt` export or RomM audit collection)
- **Coverage & Orphans:** finds uncollected ROMs, ROMs absent from all on-disk ROM projections (`project-rom-*`), RomM ghost entries, and unindexed files under `ROMs/Master`.
- **Tailored audit scopes:** **Coverage & Orphans** filters by platforms; **Arcade Parity** directly compares two arcade subfolder sets (Set A vs Set B); **Duplicates** and **Catalog Hygiene** support both optional RomM collection filtering (auto-suffixing `.txt` exports and audit collection names) and platform filtering.
- **Arcade Parity (modular A / B):** compares any two user-checked groups of real arcade subfolders discovered in `ROMs/Master` (`A \ B`, `B \ A`, `A ∩ B`, probable renames, subfolder mismatches, stray BIOS & ZIP header health), supporting multiple MAME romsets with one-click presets. *(Does not replace DAT tools like ClrMamePro/RomVault/Igir for internal chip CRC32 checks.)*
- **Duplicates (unified):** combines intra-platform language/region/revision variants, No-Intro original + `[T-En]`/`[Hack]` pairs, internal arcade duplicates (same `.zip` duplicated across two subfolders of the same platform — never treating FBA vs FBNeo as duplicates), and cross-platform ports (never pairing arcade emulators against each other; includes platform filter and explicit regional title limits such as *GG Aleste II* vs *Power Strike II*).
- **Catalog Hygiene:** flags PAL-only ROMs on 50/60 Hz sensitive home consoles (excluding handheld LCD systems), multi-disc issues (flat Disc files, broken `.m3u`/`.cue`), and unidentified RomM entries.

---

## 8. Tab 5 — Maintenance

- **Safe Execution:** single active job at a time (`409 Conflict`), automatic browser reload reconnection with progress, `XmYYs` timer, and **Stop** button.
- **Recovery Controls:** **Purge temp files & history** cleans `.tmp` files and finished job history; **Force reset** terminates stuck processes and clears all locks.
- **8-Point Health Audit & Logs:** verifies RomM (`>= 5.5.2`), permissions, hardlinks, active mappings coverage, arcade sources, presets, projection integrity, and `rclone`, plus `/data/retrobridge.log` inspection and download.

---

## Technical Appendix

### Appendix A — Arcade Folder Structure & RomM `config.yml` (`>= 5.5.2`)

Starting with RomM `5.5.0`, arcade platforms are split by emulator family (`fbneo`, `fba`, `mame`, `mame-advmame`, `neogeomvs`, `neogeoaes`), and legacy `cps1`, `cps2`, `cps3` slugs fold into `arcade`. **About MAME versions:** RomM intentionally does not create per-version root slugs (`mame2003`, `mame2003plus`, `mame2006`, `mame2010`...) because all MAME versions share the same metadata — only `mame-advmame` (AdvanceMAME 0.106) has a separate root slug. Keeping versioned romsets as subfolders under `mame/` (`mame/mame2003plus/`, `mame/mame2010/`, etc.) is therefore the clean way to distinguish them in RetroBridge while letting RomM scan them properly.

To keep separate system subfolders (which RetroBridge automatically routes to `cps1`/`CPS1`, `cps2`/`CPS2`, `cps3`/`CPS3`, `neogeo`/`NEOGEO`, `fbneo`/`FBNEO`, `MAME2003PLUS` on your consoles), organize `ROMs/Master` and `BIOS/Master` as follows:

```text
ROMs/Master/
├── fbneo/
│   ├── arcade/
│   ├── cps1/
│   ├── cps2/
│   └── cps3/
├── fba/
│   ├── cps1/
│   ├── cps2/
│   ├── cps3/
│   └── neogeo/
├── mame/
│   └── mame2003plus/
└── neogeomvs/

BIOS/Master/
├── fbneo/
├── fba/
├── mame/
└── neogeomvs/
```

You must declare these multi-depth templates in RomM's `config.yml` (otherwise RomM treats each subfolder as a single multi-file game):

```yaml
filesystem:
  embed_switch_title_ids: false
  skip_hash_calculation: false
  skip_title_id_extraction: false
  structure:
    default: roms/{platform}/{game}
    fbneo:
      - roms/{platform}/{game}
      - roms/{platform}/{category}/{game}
    fba:
      - roms/{platform}/{game}
      - roms/{platform}/{category}/{game}
    mame:
      - roms/{platform}/{game}
      - roms/{platform}/{romset}/{game}
```

*Note on `neogeo.zip` BIOS (RetroArch):* in `/data/mappings/bios-retroarch.tsv`, both `fbneo` and `neogeomvs` target `fbneo/`. Avoid placing `neogeo.zip` in both `BIOS/Master/fbneo/` and `BIOS/Master/neogeomvs/` when both platforms are checked on the same BIOS preset to prevent a collision on `fbneo/neogeo.zip`.

### Appendix B — Console SSH / SFTP Setup & Hardened Tailscale WAN Deployment

- **Linux handhelds & terminals** (Spruce OS, OnionOS, muOS, KNULLI / Batocera, ArkOS / ROCKNIX, Linux): enable the built-in SSH/SFTP service in network settings (or start `sshd` on Linux).
- **Android handhelds:** install **Termux** + `openssh` (optionally with **Termux:Boot** to auto-start `sshd`, unrestricted battery, and `termux-wake-lock`), or enable the built-in SFTP server in **MiXplorer**.
- **Remote (WAN) deployment via Tailscale:** configure your console's Tailscale IP (`100.x.y.z`) as the secondary endpoint to deploy remotely without opening router ports. Always harden Tailscale instead of leaving full bidirectional access — key search terms:
  - **`Tailscale ACLs`**: allow only NAS → console traffic on the dedicated SFTP port.
  - **`Tailscale Auth Key` + `tag`**: enroll a console without signing in with your personal account.
  - **`tailscale configure-host`**: enable outbound `tailscale0` routing for Docker containers on Synology DSM 7.

### Appendix C — Storage Architecture, Flat Presets, Security & Customization

- **Zero-copy ROM hardlinks, API-copied BIOS & NAS permissions:** `ROMs/Master` and `ROMs/Projections` must share the same `st_dev` (checked by Health Audit) so `os.link()` works with zero duplicated bytes. BIOS files are downloaded via RomM's API as verified copies into `BIOS/Projections/` rather than hardlinked. RetroBridge never runs `chmod` so NAS ACLs (e.g. Synology) stay intact; match the container's UID:GID (`PUID`/`PGID` in `.env`).
- **Persistent files (all under `/data`):**
  - `/data/presets/*.json`: flat presets with locked prefixes (`project-rom-*`, `project-bios-*`, `deploy-rom-*`, `deploy-bios-*`).
  - `/data/mappings/*.tsv` + `.seeded.json`: user-editable OS mapping tables seeded once from `src/defaults/mappings/` (`/app/defaults/mappings/` inside the container).
  - `/data/deploy-secrets.json`: SFTP passwords obscured via `rclone obscure -` on `stdin`, never exposed in presets or API responses, injected only via `RCLONE_SFTP_PASS`.
  - `/data/protected-dirs/*.conf` + `.seeded.json`: per-pack protected folder rules seeded once from `src/defaults/protected-dirs/` (existing legacy `/data/protected-dirs.txt` files are migrated automatically).
  - `/data/deploy-templates/*.conf` + `.seeded.json`: per-OS SFTP local exclusion templates seeded once from `src/defaults/deploy-templates/` (`# Label:` sets the dropdown title; drop custom `.conf` files freely).
  - `/data/jobs-state.json`: persisted active job state for browser reload reconnection.
  - `/data/tools-config.json`: persisted Tools tab preferences (List Export & Collection Builder).
  - `/data/retrobridge.log`: rotating 512 KB diagnostic log.
- **Local folder overwrite in Tools (File System Access API):** picking a local folder and overwriting files directly relies on `window.showDirectoryPicker` and browser IndexedDB, requiring **HTTPS** (e.g. reverse proxy) or `localhost` on a supported browser (Chromium/Edge, or Brave with `brave://flags/#file-system-access-api`). Over plain HTTP or Firefox/Safari, RetroBridge automatically falls back to standard browser downloads (and a `.zip` archive for *Download all*).
- **App customization:** per-language translations live in `src/config/i18n/{en,es,fr}.json`; custom SFTP exclusion templates can be dropped directly into `/data/deploy-templates/`.

### Appendix D — Command-Line & Cron Execution

Use `/scripts/project.py` (unified runner) or invoke individual scripts directly from SSH or your NAS task scheduler:

```bash
docker exec retrobridge python3 /scripts/health_audit.py --lang en
docker exec retrobridge python3 /scripts/project.py --list
docker exec retrobridge python3 /scripts/project_roms.py project-rom-my-handheld --lang en
docker exec retrobridge python3 /scripts/project_roms.py project-rom-my-handheld --apply --lang en
docker exec retrobridge python3 /scripts/project_bios.py project-bios-my-handheld --apply --lang en
docker exec retrobridge python3 /scripts/deploy_sftp.py deploy-rom-my-handheld --test
```
