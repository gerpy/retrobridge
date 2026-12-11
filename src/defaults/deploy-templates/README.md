# `src/defaults/deploy-templates/` — Default SFTP Exclusion Templates

Read-only default `.conf` templates seeded once into `/data/deploy-templates/` (tracked via `/data/deploy-templates/.seeded.json`) and loaded into the Deploy tab's **Exclusion template** dropdown.

## Design Approach

- **One `.conf` file per console OS:** Each file defines local console-side `rclone` exclusion patterns (case-insensitive, one per line) preserving scraped artwork, gamelists, saves, and OS metadata inside ROM folders.
- **Display label:** An optional `# Label: <Display Name>` header sets the dropdown label; if omitted, the filename stem is used directly.
- **Update-safe customization:** Drop your own `/data/deploy-templates/<my-os>.conf` file to add a custom dropdown entry that persists across `git pull` updates.

## Files

| File | Dropdown Label |
| --- | --- |
| `es-de.conf` | ES-DE (Android / Desktop) |
| `spruce-os.conf` | Spruce OS (Miyoo) |
| `onion.conf` | OnionOS (Miyoo) |
| `muos.conf` | muOS / MustardOS |
| `knulli-batocera.conf` | KNULLI / Batocera |
| `arkos-rocknix.conf` | ArkOS / ROCKNIX |
| `minui-nextui.conf` | MinUI / NextUI |
