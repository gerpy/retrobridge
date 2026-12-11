# `src/static/js/` — Modular Frontend Tab Scripts

Vanilla JavaScript modules loaded in deterministic order at the bottom of `src/ui.html`.

## Design Approach

- **Shared state, isolated tabs:** `common.js` owns the global `S` state object, `api()` fetch wrapper, i18n helper `tf()`, async job poller, and shared confirmation/error modal; each `tab_*.js` file owns only its own tab's rendering and event handlers.
- **Zero business logic duplication:** All filesystem, RomM, and `rclone` decisions stay on the Python backend; JS modules only collect form inputs, call `/api/*`, and render responses.

## Files

| File | Role |
| --- | --- |
| `common.js` | Global state `S`, DOM helpers (`$()`, `esc()`, `bindTextPairs()`, `renderPlatformFilterGrid()`, `buildCollectionOptionsHtml()`, `triggerBrowserDownload()`), `api()` wrapper, `applyTranslations()`, async job poller, and shared confirm/hardlink-error modals. |
| `tab_roms.js` | Tab 1 (ROMs pane): ROM preset sidebar/editor, Step A platforms, Step B DNF collection blocks, Step C arcade sources & homonyms, Step D protected folder packs, and hardlink error modal trigger. |
| `tab_bios.js` | Tab 1 (BIOS pane): BIOS preset sidebar/editor, platform filter, live mapped firmware preview, and dry-run/apply controls. |
| `tab_deploy.js` | Tab 2 (Deploy): ROM/BIOS SFTP target sidebars, LAN/Tailscale WAN endpoint toggle, per-file exclusion template picker, password-preserving ROM↔BIOS cloning, SFTP test, and push confirmation. |
| `tab_mappings.js` | Tab 3 (OS Mappings): sortable tabular editor for `roms-*.tsv` / `bios-*.tsv` and per-file editor for `/data/protected-dirs/*.conf` packs (create, copy, save, restore default, delete). |
| `tab_tools.js` | Tab 4 (Tools 1–3): List Exporter (with optional File System Access API + IndexedDB local folder overwrite), nested `AND/OR/NOT` Collection Builder, and strict `[platform]` Collection Importer. |
| `tab_curation.js` | Tab 4 (Curation Audits 4–7): Coverage & Orphans, Modular Arcade Parity A/B selector, Unified Duplicates, and Catalog Hygiene panels with `.txt` export and RomM audit collection creation. |
| `tab_maintenance.js` | Tab 5 (Maintenance): active job/lock recovery controls, 8-point Health Audit cards with individual re-test buttons, and rotating log viewer. |
| `tab_help.js` | Tab 6 (Help): lightweight XSS-safe client-side Markdown renderer (`renderMarkdown`) displaying localized `HELP-<lang>.md` guides in formatted or raw view. |
| `main.js` | Application bootstrap sequence: loads `/api/i18n`, applies initial translations, and fetches `/api/state`. |
