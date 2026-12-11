# `src/static/` — Frontend View Assets

Static presentation files served by `web.py` under `/static/*` and loaded by `src/ui.html`.

## Design Approach

- **Zero frontend build step:** Pure vanilla CSS and modular JavaScript files — no bundler, no transpiler, no npm dependencies.
- **Self-explanatory UI:** Color-coded tab accents, workflow banners, and step hints make every workflow clear without consulting external docs.

## Contents

| Path | Role |
| --- | --- |
| `app.css` | Complete responsive light-theme stylesheet covering layout grids, per-tab accent variables, step cards, modal dialogs, progress bars, mobile breakpoints, and print styles. |
| `js/` | Modular vanilla JavaScript files implementing shared state/polling and one controller file per dashboard tab (see `js/README.md`). |
