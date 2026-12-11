# `src/config/i18n/` — Per-Language Translation Catalogs

Independent JSON translation files loaded on demand (with mtime hot-reload) by `src/core/i18n.py`.

## Design Approach

- **One file per language:** Splitting translations into `<lang>.json` prevents merge conflicts and lets contributors edit or add a language without touching other locales.
- **Strict key parity:** Every `<lang>.json` contains two objects — `"ui"` (served to the browser via `/api/i18n`) and `"backend"` (used by Python scripts via `i18n.t()`) — with identical key sets across `en.json`, `es.json`, and `fr.json`.

## Files

| File | Role |
| --- | --- |
| `en.json` | English UI and backend strings (also used as the fallback locale). |
| `es.json` | Spanish UI and backend strings. |
| `fr.json` | French UI and backend strings (consistent *vouvoiement* register). |
