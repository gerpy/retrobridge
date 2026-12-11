# `docs/` — Repository Media & Documentation Assets

This directory stores static visual assets referenced by the root `README.md` on GitHub.

## Design Approach

- Excluded from Docker build contexts via `.dockerignore` (`docs/`) so multi-megabyte media files are never copied into the NAS container image.
- Distinct from `src/docs/`, which holds the embedded multilingual user guides served inside the Web UI **Help** tab.

## Contents

- `assets/retrobridge-demo.gif`: Animated Web UI preview embedded at the top of the root `README.md`.
