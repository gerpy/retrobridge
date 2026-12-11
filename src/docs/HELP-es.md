# RetroBridge — Guía de uso

Versión 0.9.4 · Licencia: [GPL-3.0](https://github.com/gerpy/retrobridge/blob/main/LICENSE) · Autor / Créditos: **Tokumeino** *(vibe-coded with Gemini)*

---

## 1. ¿Para qué sirve RetroBridge?

RetroBridge conecta tu biblioteca central **RomM** en un NAS con tus consolas de emulación mediante un **flujo de trabajo en 3 pasos**:

1. **Gestionar tu biblioteca en RomM:** centraliza tus ROMs maestras (`ROMs/Master`), firmwares BIOS (`BIOS/Master`), plataformas y colecciones manuales o inteligentes en RomM.
2. **Proyectar hacia carpetas intermedias (`Proyección desde RomM`):** genera vistas a medida por consola en `ROMs/Projections/<Destino>` y `BIOS/Projections/<Destino>`. Las ROMs usan **hardlinks sin copia** (cero espacio duplicado), mientras que los archivos BIOS se **copian desde la API de RomM con verificación MD5** (no son hardlinks, dejando `BIOS/Master` intacto).
3. **Desplegar en consola (`Despliegue en consola`):** envía cada carpeta proyectada de forma incremental por **SFTP (`rclone`)**, protegiendo los archivos locales de la consola (carátulas, gamelists, partidas guardadas, carpetas nativas).

*Consejo: para el llenado inicial masivo de una microSD grande, copia la proyección una vez con lector USB; utiliza después SFTP para actualizaciones incrementales.*

---

## 2. Lista de funciones (v0.9.4)

- **Ligero y sin base de datos:** presets JSON planos (`/data/presets/`), secretos aislados (`/data/`), Python 3.12 stdlib puro + `rclone`, y hardlinks sin copia para ROMs en el mismo volumen.
- **Compatibilidad nativa con RomM `>= 5.5.2`:** plataformas arcade por familia de emuladores (`fbneo`, `fba`, `mame`, `mame-advmame`, `neogeomvs`, `neogeoaes`, `arcade`), lectura optimizada del catálogo (`with_provider_metadata=false`) y comprobación de versión mínima en la auditoría.
- **Enrutamiento arcade multiplataforma y homónimos:** detección automática de subcarpetas (`Master/fbneo/cps1`, `Master/fba/neogeo`, `Master/mame/mame2003plus`...), enrutamiento automático a las carpetas del sistema en consola (`cps1`/`CPS1`, `neogeo`/`NEOGEO`, `fbneo`/`FBNEO`, `MAME2003PLUS`), prioridades y excepciones manuales.
- **Filtros booleanos (DNF) y multidisco `.m3u`:** plataformas (Paso A), bloques `O` / `Y` / `NO` de colecciones (Paso B), diseños multidisco (`.MULTI` o subcarpeta `.m3u`) e inventarios `<Destino>.tsv`.
- **Proyección BIOS verificada por MD5 (copias por API, sin hardlinks):** descarga desde la API de RomM hacia `BIOS/Projections/<Destino>`, caché `(tamaño, mtime, md5)` en `.retrobridge-bios-manifest.json` y reglas `slug/archivo` de renombrado o exclusión (`-`) en `bios-*.tsv`.
- **Despliegue SFTP seguro (`rclone`):** doble dirección LAN / Tailscale WAN con `--bwlimit` independiente, contraseñas ofuscadas aisladas, exclusiones en 3 capas insensibles a mayúsculas, prueba SFTP, simulación (`--dry-run`) con alerta roja de borrados, `--delete-after` (ROMs), `rclone copy` (BIOS) y `--max-delete`.
- **Editor integrado de mapeos y carpetas protegidas:** 7 familias de SO incluidas e inicializadas una sola vez vía `.seeded.json` (sin sobrescribir tus cambios al actualizar), edición por archivo de `/data/mappings/*.tsv` y `/data/protected-dirs/*.conf`, con botón para restaurar valores predeterminados.
- **Pestaña Herramientas — Exportar listas (.txt / .tsv):** extrae listas legibles `.txt` (`[platform/subfolder] rom | game`, por defecto) o `.tsv` de 4 columnas directamente desde RomM (plataformas seleccionadas, plataformas ∩ colección y operaciones de conjuntos A \ B, B \ A, A ∩ B, A ∪ B) con vista editorial arcade, nombres normalizados y sobrescritura en carpeta local.
- **Pestaña Herramientas — Colecciones por operaciones:** crea nuevas colecciones manuales en RomM con operaciones jerárquicas `Y` / `O` / `NO`, vista previa de solo lectura y llamadas estrictamente aditivas (`POST /api/collections` y `POST /api/collections/{id}/roms` usando `ROMM_API_TOKEN` con permiso `collections.write`, sin borrados).
- **Pestaña Herramientas — Importar colección:** carga o pega una lista `.txt` / `.tsv` (con prefijo `[plataforma]` obligatorio para evitar colisiones multiplataforma y 3.ª columna opcional), verifica cada archivo contra las ROMs existentes en RomM (cero fichas fantasma) y crea una nueva colección manual.
- **Pestaña Herramientas — Auditorías de curación (4 herramientas de solo lectura):** **Cobertura y huérfanas**, **Paridad Arcade modular** (Grupo A vs Grupo B sobre subcarpetas reales), **Duplicados unificado** (idiomas, parches `[T-En]`/`[Hack]`, arcade interno y ports) e **Higiene del catálogo** (PAL 50/60 Hz, multidisco, sin identificar), filtrables por colección RomM cuando aplica, con exportación `.txt` y creación de colecciones de auditoría en RomM.
- **Operación y CLI:** bloqueo global monoproceso (`409 Conflict`), reconexión automática tras recargar el navegador, auditoría de salud de 8 puntos, registros rotativos, interfaz EN / ES / FR y ejecución CLI / cron (`/scripts/project.py`).

---

## 3. Prerrequisitos (esenciales)

- **Servidor RomM `>= 5.5.2`** ([romm.app](https://romm.app) · [GitHub rommapp/romm](https://github.com/rommapp/romm)) accesible desde el contenedor (`ROMM_URL` en `.env`) con un **Client API Token** (`platforms.read`, `roms.read`, `firmware.read`, `collections.read`, más `collections.write` si creas colecciones desde Herramientas o Auditorías).
- **Estructura de carpetas arcade multiplataforma (si separas CPS1/2/3, Neo Geo, MAME, etc.):** RomM `5.5+` agrupa arcade por familia de emuladores (`fbneo`, `fba`, `mame`, `neogeomvs`) y ya no trata `cps1`/`cps2`/`cps3` como plataformas independientes. Para conservar subcarpetas por sistema y que RomM escanee cada juego correctamente, **debes declarar las plantillas `filesystem.structure` en el `config.yml` de RomM** — ver **Apéndice A**.
- **Volumen compartido para hardlinks de ROMs (nombres de carpeta libres):** configure `ROMS_ROOT_PATH` + `ROMS_MASTER_SUBDIR` y `ROMS_PROJECTIONS_SUBDIR` en `.env` (no es obligatorio llamarlos `Master` o `Projections`, pero deben estar en el mismo sistema de archivos / carpeta compartida del NAS para que `os.link()` funcione — verificado automáticamente antes de cada proyección ROM). *(Los archivos BIOS se copian vía API de RomM y usan dos rutas independientes: `BIOS_MASTER_PATH` y `BIOS_PROJECTIONS_PATH`.)*
- **Servidor SSH / SFTP activo en cada consola** (y opcionalmente **Tailscale** seguro para despliegues remotos) — ver **Apéndice B**.

---

## 4. Pestaña 1 — Proyección desde RomM (ROMs y BIOS)

Esta pestaña gestiona en la barra lateral tanto **Proyección ROMs** (`project-rom-*.json`, azul) como **Proyección BIOS** (`project-bios-*.json`, verde).

### Proyección ROMs (Hardlinks sin copia)
- **Destino y Mapeo OS:** selecciona la tabla `roms-*.tsv` correspondiente a tu consola (`ES-DE / RetroArch`, `Spruce OS`, `OnionOS`, `muOS`, `KNULLI / Batocera`, `ArkOS / ROCKNIX`, `MinUI / NextUI`) y la subcarpeta de salida bajo `ROMs/Projections/`.
- **Multidisco `.m3u`:** elige entre **Plano**, **Subcarpeta (todos los archivos)** (con sufijo `.m3u` opcional para ES-DE) o **`.m3u` en raíz + discos en subcarpeta** (`.MULTI` por defecto).
- **Pasos A–D:** plataformas (Paso A), bloques DNF de colecciones (Paso B), fuentes arcade y homónimos (Paso C), packs protegidos (Paso D), simulación (`Dry-Run`), aplicación de hardlinks e inventario `<Destino>.tsv`.

### Proyección BIOS (Copias verificadas por MD5 vía API)
- Descarga los firmwares directamente desde la API de RomM hacia `BIOS/Projections/<Destino>` (**copiados, no enlazados con hardlinks**, dejando `BIOS/Master` intacto), verifica las sumas MD5 con caché rápido en `.retrobridge-bios-manifest.json`, enruta carpetas mediante `bios-*.tsv` (con reglas `slug/archivo` y exclusiones `-`) y genera `<Destino>.tsv`.

---

## 5. Pestaña 2 — Despliegue en consola (Push SFTP vía rclone)

La barra lateral separa **Despliegue ROMs** (`deploy-rom-*.json`, azul) y **Despliegue BIOS** (`deploy-bios-*.json`, verde).

- **Copiar / Copiar para BIOS o ROMs:** **Copiar** duplica un destino del mismo tipo; **Copiar para BIOS** (o **para ROMs**) conserva IPs, puertos, usuario y contraseña en el servidor, vaciando ruta remota y exclusiones y activando `rclone copy` por defecto para BIOS.
- **Doble dirección (LAN / Tailscale WAN):** cambio en un clic con puerto y `--bwlimit` independientes.
- **Exclusiones en 3 capas insensibles a mayúsculas:** archivos de sistema + packs activos de `/data/protected-dirs/*.conf` (en envíos raíz de ROMs) + exclusiones locales por consola con plantillas independientes en `/data/deploy-templates/*.conf`. Nunca se pasa `--delete-excluded` a `rclone`.
- **Protecciones:** **Probar SFTP** (con carpeta testigo opcional), **Simular (`--dry-run`)** con aviso rojo si hay borrados, `--delete-after` (ROMs), `rclone copy` recomendado (BIOS) y `--max-delete`.

---

## 6. Pestaña 3 — Mapeos OS y Carpetas protegidas

- **Mapeos ROMs (`roms-*.tsv`) y BIOS (`bios-*.tsv`):** 7 perfiles de SO incluidos (`ES-DE / RetroArch`, `Spruce OS`, `OnionOS`, `muOS`, `KNULLI / Batocera`, `ArkOS / ROCKNIX`, `MinUI / NextUI`), copiados una sola vez desde `src/defaults/mappings/` hacia `/data/mappings/` y registrados en `.seeded.json` para que `git pull` nunca sobrescriba tus ediciones ni restaure tablas borradas (con botón **Restaurar predeterminado**). Permite crear (**+ Nuevo**), editar, duplicar (**Copiar**) o eliminar tablas.
- **Packs de carpetas protegidas (`/data/protected-dirs/*.conf`):** cada archivo `.conf` define un pack independiente para carpetas de primer nivel ajenas a RomM (como `android*`, `emulators`, `PORTS`) durante las proyecciones ROM y los envíos SFTP raíz. A diferencia de las **Exclusiones locales** (Pestaña 2), que protegen archivos generados por la consola dentro de las carpetas de ROMs (`Imgs/**`, `gamelist.xml`, `*.srm`).

---

## 7. Pestaña 4 — Herramientas (Colecciones, Listas y Auditorías de curación)

Agrupa utilidades independientes en dos bloques: **Herramientas** (3 utilidades) y **Auditorías de curación** (4 auditorías de solo lectura).

### Herramienta 1 — Exportar listas
- Consulta directamente RomM (independiente de las proyecciones) y genera archivos `.txt` UTF-8 legibles (`[platform/subfolder] rom | game`, por defecto) o `.tsv` de 4 columnas.
- Incluye **Vista editorial** (fusiona variantes arcade `.zip` entre FBNeo/FBA/MAME/Neo Geo) y normalización de títulos japoneses/CJK a títulos occidentales.
- 6 exportaciones filtradas por las plataformas del Paso 1: todas las ROMs, plataformas ∩ colección, y 4 operaciones de conjuntos entre A y B (`A \ B`, `B \ A`, `A ∩ B`, `A ∪ B`), con nombres normalizados en gris, nombres personalizados guardados y escritura directa en carpeta local (ver **Apéndice C**).

### Herramienta 2 — Colecciones por operaciones
- Construye grupos jerárquicos `Y (∩)`, `O (∪)` y `NO (¬)` sobre colecciones existentes de RomM, con vista previa obligatoria y llamadas estrictamente aditivas (`POST /api/collections` y `POST /api/collections/{id}/roms` vía `ROMM_API_TOKEN` con `collections.write`).

### Herramienta 3 — Importar colección
- Carga o pega una lista `.txt` o `.tsv` (requiere prefijo `[plataforma]` o columna `platform` para evitar colisiones multiplataforma; la 3.ª columna `| Título` es opcional), verifica cada entrada contra los `rom_id` reales de RomM (cero fichas fantasma) y crea una nueva colección manual.

### Auditorías de curación (solo lectura + exportación `.txt` o colección de auditoría)
- **Cobertura y huérfanas:** detecta ROMs sin colección, ROMs no proyectadas (`project-rom-*`), fichas fantasma en RomM y archivos no indexados en `ROMs/Master`.
- **Paridad Arcade (modular A / B):** compara dos conjuntos de subcarpetas reales de `ROMs/Master` (`A \ B`, `B \ A`, `A ∩ B`, renombrados probables, discrepancias de subcarpetas, BIOS fuera de lugar y cabeceras ZIP). *(No sustituye a herramientas DAT como ClrMamePro/RomVault/Igir para CRC32 internos.)*
- **Duplicados (unificado):** variantes de idioma/región/revisión, pares original + parche (`No-Intro` + `[T-En]`/`[Hack]`), duplicados internos arcade y ports entre plataformas (nunca enfrenta emuladores arcade entre sí).
- **Higiene del catálogo:** detecta ROMs PAL en consolas de sobremesa sensibles a 50/60 Hz (excluyendo portátiles LCD), anomalías multidisco (`.m3u`/`.cue`) y entradas sin identificar en RomM.

---

## 8. Pestaña 5 — Mantenimiento

- **Bloqueo monoproceso y recuperación:** reconexión automática en la barra superior (`XmYYs` + **Detener**), limpieza de temporales e historial, y **Reinicio forzado**.
- **Auditoría de salud (8 puntos) y Logs:** comprueba RomM (`>= 5.5.2`), permisos, hardlinks, mapeos activos, fuentes arcade, presets, proyecciones y `rclone`, con consulta y descarga de `/data/retrobridge.log`.

---

## Apéndice técnico

### Apéndice A — Estructura de carpetas Arcade y `config.yml` de RomM (`>= 5.5.2`)

Desde RomM `5.5.0`, las plataformas arcade se separan por familia de emuladores (`fbneo`, `fba`, `mame`, `mame-advmame`, `neogeomvs`, `neogeoaes`) y `cps1`/`cps2`/`cps3` son alias fusionados en `arcade`. **Sobre MAME:** RomM no define slugs raíz por versión (`mame2003`, `mame2003plus`, `mame2006`, `mame2010`...); solo `mame-advmame` tiene slug propio. Colocar cada romset versionado como subcarpeta de `mame/` (`mame/mame2003plus/`, `mame/mame2010/`, etc.) es la forma recomendada. Organiza `ROMs/Master` y `BIOS/Master` así:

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

Declara estas plantillas en el `config.yml` de RomM:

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

*Nota sobre `neogeo.zip` (RetroArch):* en `/data/mappings/bios-retroarch.tsv`, tanto `fbneo` como `neogeomvs` apuntan a `fbneo/`. Evita duplicar `neogeo.zip` en ambas carpetas si ambas plataformas están activas en el mismo preset BIOS.

### Apéndice B — SSH / SFTP en consolas y despliegue remoto seguro con Tailscale

- **Consolas Linux** (Spruce OS, OnionOS, muOS, KNULLI / Batocera, ArkOS / ROCKNIX, Linux): activa el servicio SSH/SFTP integrado en los ajustes de red (o inicia `sshd`).
- **Consolas Android:** instala **Termux** + `openssh` (con **Termux:Boot**, batería sin restricciones y `termux-wake-lock`), o usa el servidor SFTP de **MiXplorer**.
- **Despliegue remoto (WAN) con Tailscale:** configura la IP Tailscale (`100.x.y.z`) como dirección secundaria y restringe el acceso — palabras clave de referencia: **`Tailscale ACLs`** (solo NAS → consola en el puerto SFTP), **`Tailscale Auth Key` + `tag`** (registrar sin cuenta personal) y **`tailscale configure-host`** (enrutamiento `tailscale0` desde Docker en Synology DSM 7).

### Apéndice C — Almacenamiento, presets planos, seguridad y personalización

- **Hardlinks de ROMs, copias BIOS por API y permisos NAS:** `ROMs/Master` y `ROMs/Projections` deben compartir el mismo `st_dev` (verificado por la auditoría de salud). Los archivos BIOS se copian vía API de RomM en `BIOS/Projections/` en lugar de enlazarse con hardlinks. RetroBridge nunca ejecuta `chmod` para respetar las ACL del NAS (ej. Synology); alinea `PUID`/`PGID` en `.env`.
- **Archivos persistentes (en `/data`):** `/data/presets/*.json` (prefijos `project-rom-*`, `project-bios-*`, `deploy-rom-*`, `deploy-bios-*`), `/data/mappings/*.tsv` + `.seeded.json`, `/data/protected-dirs/*.conf` + `.seeded.json` (migración automática desde un antiguo `protected-dirs.txt`), `/data/deploy-templates/*.conf` + `.seeded.json`, `/data/deploy-secrets.json` (contraseñas ofuscadas con `rclone obscure -`, inyectadas vía `RCLONE_SFTP_PASS`), `/data/jobs-state.json`, `/data/tools-config.json` y `/data/retrobridge.log`.
- **Escritura directa en carpeta local (File System Access API):** requiere **HTTPS** (ej. reverse proxy) o `localhost` en navegadores compatibles (Chromium/Edge, o Brave con `brave://flags/#file-system-access-api`). En HTTP simple o Firefox/Safari, recurre automáticamente a descargas estándar (y `.zip` para *Descargar todo*).
- **Personalización:** traducciones por idioma en `src/config/i18n/{en,es,fr}.json`; plantillas SFTP personalizadas directamente en `/data/deploy-templates/*.conf`.

### Apéndice D — Ejecución CLI / cron

```bash
docker exec retrobridge python3 /scripts/health_audit.py --lang es
docker exec retrobridge python3 /scripts/project.py --list
docker exec retrobridge python3 /scripts/project_roms.py project-rom-my-handheld --lang es
docker exec retrobridge python3 /scripts/project_roms.py project-rom-my-handheld --apply --lang es
docker exec retrobridge python3 /scripts/project_bios.py project-bios-my-handheld --apply --lang es
docker exec retrobridge python3 /scripts/deploy_sftp.py deploy-rom-my-handheld --test
```
