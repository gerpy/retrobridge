# `src/defaults/protected-dirs/` — Default Protected ROM Folder Packs

Read-only default `.conf` pack files seeded once into `/data/protected-dirs/` (tracked via `/data/protected-dirs/.seeded.json`).

## Design Approach

- **One `.conf` file per pack:** The filename stem (e.g. `es-de` for `es-de.conf`) is the pack identifier shown in Step D of every ROM projection preset.
- Lines starting with `#` are explanatory comments; non-comment lines are case-insensitive top-level folder names or globs (e.g. `android*`, `ports`).
- Matching folders are never written, overwritten, or pruned during ROM projections and are inherited as `/<pattern>/**` excludes on root ROM SFTP pushes.
- Users can add custom `/data/protected-dirs/<my-pack>.conf` files (via the **OS Mappings** tab or directly on disk) without any risk of being overwritten by `git pull`.

## Files

| File | Protects |
| --- | --- |
| `es-de.conf` | ES-DE Android & Desktop native app/launcher folders (`android*`, `emulators`, `ports`, `kodi`, `moonlight`, `steam`, …). |
| `gamenative.conf` | GameNative / Winlator PC shortcut folders on Android (`gamenative`, `steam`). |
| `spruce-os.conf` | Spruce OS non-RomM top-level folders (`ports`, `apps`, `media`, `chai`, `quake`). |
| `onion.conf` | OnionOS non-RomM top-level folders (`ports`, `apps`, `media`). |
| `muos.conf` | muOS / MustardOS non-RomM folders (`ports`, `external`, `apps`). |
| `knulli-batocera.conf` | KNULLI / Batocera non-RomM folders (`ports`, `kodi`, `flatpak`, `music`, `screenshots`). |
| `arkos-rocknix.conf` | ArkOS / ROCKNIX non-RomM folders (`ports`, `tools`, `bgmusic`, `themes`, `bios`). |
| `minui-nextui.conf` | MinUI / NextUI hidden/disabled folders (`*.disabled`). |
