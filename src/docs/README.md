# `src/docs/` — Embedded Multilingual User Guides

Localized Markdown user manuals served by `src/core/help_docs.py` and rendered client-side in the Web UI **Help** tab (`src/static/js/tab_help.js`).

## Design Approach

- **HTTPS-only links:** `tab_help.js` only converts `https?://` Markdown links into clickable `<a>` tags, so every external link uses a full HTTPS URL (working identically on GitHub and inside the Web UI).
- **Clean Markdown subset:** Avoid stray `*` characters outside bold (`**...**`), italic (`*...*`), bullet prefixes, and fenced code blocks.

## Files

| File | Role |
| --- | --- |
| `HELP-en.md` | Full English User Guide (also linked prominently from the root `README.md` and used as fallback). |
| `HELP-fr.md` | Full French User Guide (*vouvoiement* register). |
| `HELP-es.md` | Full Spanish User Guide. |
