# RetroBridge — Guía de uso

Versión 0.9.0 · Autor / Créditos: **Tokumeino** *(vibe-coded with Gemini)*

---

## 1. ¿Para qué sirve RetroBridge?

RetroBridge conecta tu biblioteca central **RomM** en un NAS con tus consolas de emulación mediante un **flujo de trabajo en 3 pasos**:

1. **Gestionar tu biblioteca en RomM:** centraliza tus ROMs maestras (`ROMs/Master`), firmwares BIOS, plataformas y colecciones manuales o inteligentes en RomM.
2. **Proyectar hacia carpetas intermedias (`Proyección desde RomM`):** genera vistas a medida por consola en `ROMs/Projections/<Destino>` y `BIOS/Projections/<Destino>` usando **hardlinks sin copia** (ROMs) y **copias verificadas por MD5** (BIOS).
3. **Desplegar en consola (`Despliegue en consola`):** envía cada carpeta proyectada de forma incremental por **SFTP (`rclone`)**, protegiendo los archivos locales de la consola (carátulas, gamelists, partidas guardadas, carpetas nativas).

*Consejo: para el llenado inicial masivo de una microSD grande, copia la proyección una vez con lector USB; utiliza después SFTP para actualizaciones incrementales.*

---

## 2. Lista de funciones (v0.9.0)

- **Ligero y sin base de datos:** presets JSON planos (`/data/presets/`), secretos aislados (`/data/`) y hardlinks sin copia en el mismo volumen.
- **Compatibilidad nativa con RomM `>= 5.5.2`:** plataformas arcade por familia de emuladores (`fbneo`, `fba`, `mame`, `mame-advmame`, `neogeomvs`, `neogeoaes`, `arcade`), lectura optimizada del catálogo (`with_provider_metadata=false`) y comprobación de versión mínima en la auditoría.
- **Enrutamiento arcade multiplataforma y homónimos:** detección automática de subcarpetas (`Master/fbneo/cps1`, `Master/fba/neogeo`, `Master/mame/mame2003plus`...), enrutamiento automático a las carpetas del sistema en consola (`cps1`/`CPS1`, `neogeo`/`NEOGEO`, `fbneo`/`FBNEO`, `MAME2003PLUS`), prioridades y excepciones manuales.
- **Filtros booleanos (DNF) y multidisco `.m3u`:** plataformas (Paso A), bloques `O` / `Y` / `NO` de colecciones (Paso B), diseños multidisco (`.MULTI` o subcarpeta `.m3u`) e inventarios `<Destino>.tsv`.
- **Proyección BIOS rápida:** descarga desde la API de RomM, caché MD5 en `.retrobridge-bios-manifest.json` y reglas `slug/archivo` de renombrado o exclusión (`-`) en `bios-*.tsv`.
- **Despliegue SFTP seguro (`rclone`):** doble dirección LAN / Tailscale WAN, contraseñas ofuscadas aisladas, exclusiones en 3 capas, prueba SFTP, simulación (`--dry-run`) con alerta roja de borrados, `--delete-after` (ROMs), `rclone copy` (BIOS) y `--max-delete`.
- **Pestaña Herramientas — Exportar listas ROMs (.txt / .tsv):** extrae listas legibles `.txt` (`[platform/subfolder] rom | game`, por defecto) o `.tsv` de 4 columnas directamente desde RomM (plataformas seleccionadas, plataformas ∩ colección y operaciones de conjuntos A \ B, B \ A, A ∩ B, A ∪ B) con vista editorial arcade, nombres normalizados y sobrescritura en carpeta local.
- **Pestaña Herramientas — Creador de colecciones RomM:** crea nuevas colecciones manuales en RomM con operaciones jerárquicas `Y` / `O` / `NO`, vista previa de solo lectura y llamadas estrictamente aditivas usando `ROMM_API_TOKEN` (`collections.write`, sin borrados).
- **Pestaña Herramientas — Auditorías de curación (4 herramientas de solo lectura):** Cobertura y huérfanas, Paridad Arcade modular (Grupo A vs Grupo B sobre subcarpetas reales), Duplicados unificado (idiomas, parches `[T-En]`/`[Hack]`, arcade interno y ports) e Higiene del catálogo (PAL 50/60 Hz, multidisco, sin identificar), todos filtrables por colección RomM, con exportación `.txt` y creación de colecciones de auditoría en RomM.
- **Operación y CLI:** bloqueo global monoproceso (`409 Conflict`), reconexión automática tras recargar el navegador, auditoría de salud de 8 puntos, registros rotativos, interfaz EN / ES / FR y ejecución CLI / cron (`scripts/project.py`).

---

## 3. Prerrequisitos (esenciales)

- **Servidor RomM `>= 5.5.2`** ([romm.app](https://romm.app) · [GitHub rommapp/romm](https://github.com/rommapp/romm)) accesible desde el contenedor (`ROMM_URL` en `.env`) con un **Client API Token** (`platforms.read`, `roms.read`, `firmware.read`, `collections.read`, más `collections.write` para el Creador de colecciones).
- **Estructura de carpetas arcade multiplataforma (si separas CPS1/2/3, Neo Geo, MAME, etc.):** RomM `5.5+` agrupa arcade por familia de emuladores (`fbneo`, `fba`, `mame`, `neogeomvs`) y ya no trata `cps1`/`cps2`/`cps3` como plataformas independientes. Para conservar subcarpetas por sistema y que RomM escanee cada juego correctamente, **debes declarar las plantillas `filesystem.structure` en el `config.yml` de RomM** — ver **Apéndice A**.
- **Volumen compartido para hardlinks:** `ROMs/Master` y `ROMs/Projections` deben estar en el mismo punto de montaje (`/roms`).
- **Servidor SSH / SFTP activo en cada consola** (y opcionalmente **Tailscale** seguro para despliegues remotos) — ver **Apéndice B**.

---

## 4. Pestaña 1 — Proyección desde RomM (ROMs y BIOS)

- **Proyección ROMs:** tabla `roms-*.tsv`, diseño multidisco (`.m3u` + `.MULTI`), plataformas (Paso A), bloques DNF de colecciones (Paso B), fuentes arcade y homónimos (Paso C), packs protegidos (Paso D), simulación (`Dry-Run`), aplicación de hardlinks e inventario `<Destino>.tsv`.
- **Proyección BIOS:** descarga desde la API de RomM, verificación MD5 con caché rápido, rutas y variantes mediante `bios-*.tsv` e inventario `<Destino>.tsv`.

---

## 5. Pestaña 2 — Despliegue en consola (Push SFTP vía rclone)

- **Copiar / Copiar → BIOS o ROMs:** conserva IPs, puertos, usuario y contraseña en el servidor, vaciando ruta remota y exclusiones y activando `rclone copy` por defecto para BIOS.
- **Doble dirección (LAN / Tailscale WAN)** con puerto y `--bwlimit` independientes, exclusiones en 3 capas y protecciones (`Probar SFTP`, `Simular`, `--delete-after`, `--max-delete`).

---

## 6. Pestaña 3 — Mapeos OS y Carpetas protegidas

- **Mapeos ROMs (`roms-*.tsv`) y BIOS (`bios-*.tsv`):** crear (**+ Nuevo**), editar, duplicar (**Copiar**) o eliminar tablas.
- **Carpetas protegidas (`protected-dirs.txt`):** secciones `[pack]` compartidas entre proyecciones ROM y despliegues SFTP raíz.

---

## 7. Pestaña 4 — Herramientas (Colecciones, Listas y Auditorías de curación)

Permite extraer listas de texto de 4 columnas (`platform`, `subfolder`, `rom`, `game`) directamente desde RomM: siempre filtradas por las plataformas del Paso 1: todas las ROMs de las plataformas seleccionadas, plataformas ∩ colección, y las 4 operaciones de conjuntos entre A y B (A \ B, B \ A, A ∩ B, A ∪ B), con **Vista editorial** (fusiona variantes arcade `.zip` entre FBNeo/FBA/MAME/Neo Geo), nombres normalizados en gris, nombres personalizados guardados y escritura directa en carpeta local (requiere HTTPS o `localhost` con File System Access API; modo alternativo con descarga estándar y `.zip`).

También permite normalizar títulos japoneses/CJK a caracteres occidentales y crear **nuevas colecciones manuales en RomM** mediante grupos jerárquicos `Y / O / NO` usando tu `ROMM_API_TOKEN` (con permiso `collections.write`) sin modificar ni borrar nunca colecciones existentes, e **importar listas `.txt` / `.tsv`** (con prefijo `[plataforma]` obligatorio para evitar colisiones multiplataforma y 3.ª columna opcional) verificando cada archivo en RomM sin fichas fantasma.

---

## 8. Pestaña 5 — Mantenimiento

- **Bloqueo monoproceso y recuperación:** reconexión automática en la barra superior (`XmYYs` + **Detener**), limpieza de temporales e historial, y **Reinicio forzado**.
- **Auditoría de salud (8 puntos) y Logs:** comprueba RomM (`>= 5.5.2`), permisos, hardlinks, mapeos, fuentes arcade, presets, proyecciones y `rclone`, con consulta y descarga de `/data/retrobridge.log`.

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

*Nota sobre `neogeo.zip` (RetroArch):* en `mappings/bios-retroarch.tsv`, tanto `fbneo` como `neogeomvs` apuntan a `fbneo/`. Evita duplicar `neogeo.zip` en ambas carpetas si ambas plataformas están activas en el mismo preset BIOS.

### Apéndice B — SSH / SFTP en consolas y despliegue remoto seguro con Tailscale

- **Consolas Linux** (Spruce OS, OnionOS, muOS, Linux): activa el servicio SSH/SFTP integrado en los ajustes de red (o inicia `sshd`).
- **Consolas Android:** instala **Termux** + `openssh` (con **Termux:Boot**, batería sin restricciones y `termux-wake-lock`), o usa el servidor SFTP de **MiXplorer**.
- **Despliegue remoto (WAN) con Tailscale:** configura la IP Tailscale (`100.x.y.z`) como dirección secundaria y restringe el acceso — palabras clave de referencia: **`Tailscale ACLs`** (solo NAS → consola en el puerto SFTP), **`Tailscale Auth Key` + `tag`** (registrar sin cuenta personal) y **`tailscale configure-host`** (enrutamiento `tailscale0` desde Docker en Synology DSM 7).

### Apéndice C — Almacenamiento, presets planos, seguridad y personalización

- `ROMs/Master` y `ROMs/Projections` deben compartir el mismo `st_dev`. RetroBridge nunca ejecuta `chmod` para respetar las ACL de Synology.
- `/data/presets/*.json` (prefijos `project-rom-*`, `project-bios-*`, `deploy-rom-*`, `deploy-bios-*`), `/data/deploy-secrets.json` (contraseñas ofuscadas con `rclone obscure -`, inyectadas vía `RCLONE_SFTP_PASS`), `/data/protected-dirs.txt`, `/data/jobs-state.json` `/data/tools-config.json` y `/data/retrobridge.log`.
- Traducciones en `app/config/translations.json`; plantillas SFTP en `app/config/deploy-templates.json`.

### Apéndice D — Ejecución CLI / cron

```text
docker exec retrobridge python3 /scripts/project.py --audit --lang es
docker exec retrobridge python3 /scripts/project.py --list
docker exec retrobridge python3 /scripts/project.py project-rom-my-handheld --lang es
docker exec retrobridge python3 /scripts/project.py project-rom-my-handheld --apply --lang es
```
