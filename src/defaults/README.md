# `src/defaults/` — Read-Only Bundled Seed Templates

Read-only default configuration packs bundled with RetroBridge and copied once into `/data/` on startup.

## Design Approach (Update-Safe `.seeded.json` Pattern)

Every subdirectory under `src/defaults/` follows the exact same one-file-per-item seeding rule implemented in `src/core/fs.py:seed_directory_from_defaults()`:

1. On first boot (or after a `git pull` introduces a brand-new default file), unseen files matching the directory's extension (`.tsv` or `.conf`) are copied once into the corresponding `/data/<subdir>/` folder and recorded in `/data/<subdir>/.seeded.json`.
2. **User edits are never overwritten** on update.
3. **User-deleted or renamed files remain recorded in `.seeded.json`** and are never recreated.
4. **Custom user files** dropped directly into `/data/<subdir>/` are loaded automatically alongside seeded defaults and remain completely untouched by Git updates.
5. `README.md` files are ignored by the seeder (extension filtering).

## Subdirectories

| Directory | Seeded Into | Role |
| --- | --- | --- |
| `mappings/` | `/data/mappings/` | 14 bundled ROM (`roms-*.tsv`) and BIOS (`bios-*.tsv`) OS folder mapping tables covering 7 handheld OS families. |
| `protected-dirs/` | `/data/protected-dirs/` | 8 per-pack `.conf` files listing top-level non-RomM folders protected during ROM projections and root SFTP syncs. |
| `deploy-templates/` | `/data/deploy-templates/` | 7 per-OS `.conf` files providing local console `rclone` exclusion templates for the Deploy tab dropdown. |
