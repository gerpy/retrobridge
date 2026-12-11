# `src/defaults/mappings/` — Default ROM & BIOS OS Mapping Tables

Read-only default `.tsv` mapping tables seeded once into `/data/mappings/` (tracked via `/data/mappings/.seeded.json`).

## Design Approach

- **One `.tsv` file per OS & kind:** `roms-<os>.tsv` maps RomM platform slugs (`romm_slug`) to console ROM directories (`target_dir`); `bios-<os>.tsv` maps RomM firmware slugs (or `slug/filename` rules) to BIOS subdirectories (`.`, `-` to exclude, `./newname.ext` for root rename, or relative subdirs).
- Edit, duplicate, delete, or restore defaults directly in the Web UI (**OS Mappings** tab) or inside `/data/mappings/`.

## Files (7 OS Families × 2 Kinds)

| ROM Mapping | BIOS Mapping | Target Frontend / OS |
| --- | --- | --- |
| `roms-es-de.tsv` | `bios-retroarch.tsv` | ES-DE / RetroArch (Android, Desktop, Linux) |
| `roms-spruce-os.tsv` | `bios-spruce-os.tsv` | Spruce OS (Miyoo A30 / Flip) |
| `roms-onion.tsv` | `bios-onion.tsv` | OnionOS (Miyoo Mini / Mini Plus) |
| `roms-muos.tsv` | `bios-muos.tsv` | muOS / MustardOS (Anbernic H700) |
| `roms-knulli-batocera.tsv` | `bios-knulli-batocera.tsv` | KNULLI / Batocera |
| `roms-arkos-rocknix.tsv` | `bios-arkos-rocknix.tsv` | ArkOS / dArkOS / ROCKNIX |
| `roms-minui-nextui.tsv` | `bios-minui-nextui.tsv` | MinUI / NextUI (supports spaces & parentheses in folder names) |
