# RetroBridge — Guide d'utilisation

Version 0.9.5 · Licence : [GPL-3.0](https://github.com/gerpy/retrobridge/blob/main/LICENSE) · Auteur / Crédits : **Tokumeino** *(vibe-coded with Gemini)*

---

## 1. À quoi sert RetroBridge ?

RetroBridge fait le lien entre votre bibliothèque centrale **RomM** sur NAS et vos consoles d'émulation selon un **flux de travail en 3 étapes** :

1. **Gérer sa bibliothèque dans RomM :** centralisez vos ROMs maîtres (`ROMs/Master`), vos firmwares BIOS (`BIOS/Master`), vos plateformes et vos collections manuelles ou intelligentes dans RomM.
2. **Projeter vers des dossiers intermédiaires (`Projection à partir de RomM`) :** créez une vue sur mesure pour chaque console dans `ROMs/Projections/<Cible>` et `BIOS/Projections/<Cible>`. Les ROMs utilisent des **liens physiques zéro copie (hardlinks)** sans dupliquer d'espace disque, tandis que les BIOS sont **copiés via l'API RomM avec vérification MD5** (ils ne sont pas liés en hardlink et `BIOS/Master` n'est jamais modifié).
3. **Déployer sur console (`Déploiement sur console`) :** poussez chaque dossier projeté de façon incrémentale depuis le NAS vers la console en **SFTP (`rclone`)**, tout en préservant les fichiers locaux de l'appareil (jaquettes, gamelists, sauvegardes, dossiers natifs de l'OS).

*Conseil : pour le premier remplissage massif d'une grosse carte microSD (plusieurs centaines de Go), copiez une fois la projection via un lecteur USB ; utilisez ensuite le déploiement SFTP pour toutes les mises à jour incrémentales.*

---

## 2. Fonctionnalités (v0.9.5)

- **Architecture légère sans base de données :** presets stockés à plat en JSON (`/data/presets/`), secrets isolés (`/data/`), Python 3.12 stdlib pur + `rclone`, zéro copie de ROMs grâce aux hardlinks sur le même volume.
- **Compatibilité native RomM `>= 5.5.2` :** prise en charge directe des familles d'émulateurs arcade (`fbneo`, `fba`, `mame`, `mame-advmame`, `neogeomvs`, `neogeoaes`, `arcade`), lecture allégée du catalogue (`with_provider_metadata=false`) et contrôle de version minimal dans l'audit.
- **Routage arcade multi-plateformes et homonymes :** découverte automatique des sous-dossiers arcade (`Master/fbneo/cps1`, `Master/fba/neogeo`, `Master/mame/mame2003plus`…), ventilation automatique dans les dossiers système attendus par chaque console (`cps1`/`CPS1`, `neogeo`/`NEOGEO`, `fbneo`/`FBNEO`, `MAME2003PLUS`), ordre de priorité, déduplication et surcharge manuelle par fichier.
- **Filtrage booléen avancé (DNF) :** sélection des plateformes (Étape A) combinée à des blocs `OU` de conditions `ET` / `NON` sur les collections RomM (Étape B).
- **Gestion multi-disques `.m3u` :** choix entre mode à plat, tout en sous-dossier (avec suffixe `.m3u` optionnel pour ES-DE) ou `.m3u` à la racine + disques dans `.MULTI`.
- **Projection BIOS vérifiée par MD5 (copies API, sans hardlinks) :** téléchargement via l'API RomM dans `BIOS/Projections/<Cible>`, cache MD5 `(taille, mtime, md5)` dans `.retrobridge-bios-manifest.json`, renommage ciblé (`slug/fichier -> cible`) et exclusion (`-`) par fichier dans `bios-*.tsv`.
- **Déploiement SFTP incrémental (`rclone`) :** double adresse LAN / Tailscale WAN avec limite de débit indépendante, mots de passe obscurcis et isolés, exclusions en 3 couches insensibles à la casse, test de connexion avec dossier témoin, simulation (`--dry-run`) avec alerte visuelle sur les suppressions, `--delete-after` (ROMs), `rclone copy` (BIOS) et garde-fou `--max-delete`.
- **Éditeur intégré de mappings et dossiers protégés :** 7 familles d'OS fournies et initialisées une seule fois via `.seeded.json` (jamais écrasées lors des mises à jour), gestion par fichier de `/data/mappings/*.tsv` et des packs `/data/protected-dirs/*.conf`, avec bouton de restauration par défaut.
- **Onglet Outils — Export de listes (.txt / .tsv) :** exporte des listes texte lisibles sans guillemets (`[platform/subfolder] rom | game`, par défaut) ou `.tsv` 4 colonnes directement depuis RomM (plateformes sélectionnées, plateformes ∩ collection, et opérations ensemblistes A \ B, B \ A, A ∩ B, A ∪ B), avec mode éditorial fusionnant les variantes arcade `.zip`, noms normalisés par défaut, personnalisation sauvegardée et écriture directe dans un dossier local.
- **Onglet Outils — Collections par opérations :** crée de nouvelles collections manuelles dans RomM par opérations ensemblistes hiérarchiques (groupes `ET` / `OU` / `NON` imbriqués), prévisualisation obligatoire en lecture seule et appels strictement additifs (`POST /api/collections` et `POST /api/collections/{id}/roms` via `ROMM_API_TOKEN` avec le droit `collections.write`, zéro modification ni suppression).
- **Onglet Outils — Import de collection :** charge ou colle une liste `.txt` ou `.tsv` (préfixe `[plateforme]` obligatoire pour éviter toute collision multi-plateformes, 3e colonne `| Nom du jeu` facultative), vérifie chaque fichier dans RomM (zéro fiche fantôme) et crée une nouvelle collection manuelle.
- **Onglet Outils — Audits de curation (4 outils en lecture seule) :** **Couverture & orphelins** (hors collections, non projetées, fantômes RomM, fichiers non indexés), **Parité Arcade** modulaire (comparaison Groupe A / Groupe B par sous-dossiers réels de `Master/`, renommages probables, sous-dossiers divergents, santé ZIP/BIOS), **Doublons** unifié (langues/régions/révisions, paires original + `[T-En]`/`[Hack]`, doublons internes arcade et portages inter-plateformes) et **Hygiène du catalogue** (PAL 50/60 Hz consoles de salon, santé multi-disques `.m3u`/`.cue` et fiches non identifiées), filtrables par collection RomM selon l'audit, avec export `.txt` suffixé et création de collection d'audit.
- **Fiabilité et exploitation :** verrou global mono-processus (`409 Conflict`), reconnexion automatique après rechargement du navigateur, arrêt coopératif, réinitialisation d'urgence, audit de santé en 8 points, journaux rotatifs, interface EN / ES / FR et exécution CLI / cron (`/scripts/project.py`).

---

## 3. Prérequis (essentiel)

- **Serveur RomM `>= 5.5.2`** ([romm.app](https://romm.app) · [GitHub rommapp/romm](https://github.com/rommapp/romm)) joignable depuis le conteneur (`ROMM_URL` dans `.env`) avec un **Client API Token** (`platforms.read`, `roms.read`, `firmware.read`, `collections.read`, plus `collections.write` si vous créez des collections depuis Outils ou Audits).
- **Arborescence arcade multi-plateformes (si vous séparez CPS1/2/3, Neo Geo, MAME, etc.) :** RomM `5.5+` classe l'arcade par famille d'émulateurs (`fbneo`, `fba`, `mame`, `neogeomvs`) et ne reconnaît plus `cps1`/`cps2`/`cps3` comme plateformes séparées. Pour conserver des sous-dossiers par système tout en les faisant scanner proprement par RomM, **vous devez déclarer les modèles multi-niveaux `filesystem.structure` dans le `config.yml` de RomM** — voir l'**Annexe A** en fin de guide.
- **Volume partagé pour les hardlinks ROMs (noms de dossiers libres) :** configurez `ROMS_ROOT_PATH` + `ROMS_MASTER_SUBDIR` et `ROMS_PROJECTIONS_SUBDIR` dans `.env` (les dossiers n'ont plus besoin de s'appeler `Master` ou `Projections`, mais doivent résider sur le même système de fichiers / dossier partagé NAS pour que `os.link()` fonctionne — vérifié automatiquement avant chaque projection ROM). *(Les BIOS sont copiés via l'API RomM et utilisent deux chemins indépendants : `BIOS_MASTER_PATH` et `BIOS_PROJECTIONS_PATH`.)*
- **Serveur SSH / SFTP actif sur chaque console** pour le déploiement (et optionnellement **Tailscale** cloisonné pour le déploiement hors domicile) — voir l'**Annexe B**.

---

## 4. Onglet 1 — Projection à partir de RomM (ROMs & BIOS)

Cet onglet double regroupe dans la colonne de gauche **Projection ROMs** (`project-rom-*.json`, cadre bleu) et **Projection BIOS** (`project-bios-*.json`, cadre vert).

### Projection ROMs (Hardlinks zéro copie)
- **Cible & Mapping OS :** choisissez la table `roms-*.tsv` adaptée au frontend cible (`ES-DE / RetroArch`, `Spruce OS`, `OnionOS`, `muOS`, `KNULLI / Batocera`, `ArkOS / ROCKNIX`, `MinUI / NextUI`) et le sous-dossier sous `ROMs/Projections/`.
- **Multi-disques :** choix entre **À plat**, **Tout en sous-dossier** (suffixe `.m3u` optionnel pour ES-DE) ou **`.m3u` à la racine + disques en sous-dossier** (`.MULTI` par défaut).
- **Étape A (Plateformes) :** inclure uniquement les plateformes cochées, ou toutes sauf celles cochées.
- **Étape B (Collections — logique DNF) :** blocs `OU` combinant des conditions `ET` / `NON` sur vos collections RomM, appliqués aux plateformes de l'étape A ou à l'ensemble du catalogue.
- **Étape C (Sources Arcade & homonymes) :** cochez pour chaque plateforme arcade RomM 5.5+ (`fbneo`, `fba`, `mame`, `neogeomvs`…) les sous-dossiers à projeter, définissez leur priorité et d'éventuelles surcharges par fichier.
- **Étape D (Packs de dossiers protégés) :** tous les packs de `/data/protected-dirs/*.conf` sont actifs par défaut ; cochez un pack uniquement pour le désactiver sur un preset précis.
- **Simulation & Application :** **Simuler (Dry-Run)** prévisualise exactement les ajouts, mises à jour et suppressions ; **Appliquer** crée les hardlinks zéro copie, les playlists `.m3u`, le manifeste `.retrobridge-manifest.json` et l'inventaire `<Cible>.tsv`.

### Projection BIOS (Copies API vérifiées par MD5)
- Télécharge directement les firmwares depuis l'API RomM dans `BIOS/Projections/<Cible>` (fichiers **copiés, pas en hardlink**, sans jamais toucher à `BIOS/Master`), contrôle les empreintes MD5 via le cache rapide `.retrobridge-bios-manifest.json`, place les fichiers selon `bios-*.tsv` (ou à plat) et génère `<Cible>.tsv`.
- **Routage natif RomM `5.5+` & règles `slug/fichier` :** rangez vos BIOS arcade sous leur nom standard (`decocass.zip`, `pgm.zip`, `neogeo.zip`…) directement dans `BIOS/Master/fbneo/`, `BIOS/Master/fba/`, `BIOS/Master/mame/` ou `BIOS/Master/neogeomvs/`. Les tables `bios-*.tsv` routent ou excluent (`-`) chaque plateforme, et les règles `slug/fichier` restent disponibles pour les cas mono-dossier (ex. `neo-geo-cd/neocdz-fbneo.zip` → `fbneo/neocdz.zip`, ou `nds/dsi_*.bin` → `-`).

---

## 5. Onglet 2 — Déploiement sur console (Push SFTP via rclone)

La colonne de gauche sépare **Déploiement ROMs** (`deploy-rom-*.json`, bleu) et **Déploiement BIOS** (`deploy-bios-*.json`, vert).

- **Copier vs Copier pour BIOS / ROMs :** **Copier** duplique une cible de même type ; **Copier pour BIOS** (ou **pour ROMs**) conserve les adresses, l'utilisateur et le mot de passe côté serveur tout en réinitialisant le chemin distant et les exclusions, avec `rclone copy` par défaut côté BIOS.
- **Double adresse (LAN / Tailscale WAN) :** bascule en un clic entre l'IP locale et l'IP Tailscale, avec port et `--bwlimit` indépendants.
- **Exclusions en 3 couches insensibles à la casse :** fichiers système + packs actifs de `/data/protected-dirs/*.conf` (sur les Push ROMs racine) + exclusions locales éditables avec modèles indépendants dans `/data/deploy-templates/*.conf`. `--delete-excluded` n'est jamais passé à `rclone`.
- **Garde-fous :** **Tester SFTP** (avec dossier témoin optionnel), **Simuler (`--dry-run`)** avec bandeau rouge dès qu'une suppression est prévue, `--delete-after` par défaut pour les ROMs, `rclone copy` recommandé pour les BIOS et limite `--max-delete`.

---

## 6. Onglet 3 — Mappings OS & Dossiers protégés

- **Mappings ROMs (`roms-*.tsv`) et BIOS (`bios-*.tsv`) :** 7 systèmes fournis par défaut (`ES-DE / RetroArch`, `Spruce OS`, `OnionOS`, `muOS`, `KNULLI / Batocera`, `ArkOS / ROCKNIX`, `MinUI / NextUI`), initialisés une seule fois depuis `src/defaults/mappings/` vers `/data/mappings/` et suivis dans `.seeded.json` afin que `git pull` n'écrase jamais vos modifications et ne recrée pas vos tables supprimées (avec bouton **Restaurer par défaut**). Créez (**+ Nouveau**), éditez, dupliquez (**Copier**) ou supprimez vos tables directement dans l'interface.
- **Packs de dossiers protégés ROMs (`/data/protected-dirs/*.conf`, en bas du bloc Mappings ROMs) :** chaque fichier `.conf` définit un pack indépendant protégeant les **dossiers de premier niveau non gérés par RomM** (ex. `android*`, `emulators`, `gamenative`, `PORTS`) contre l'effacement lors des projections ROMs et hérité automatiquement en `/<dossier>/**` sur les Push SFTP ROMs racine. À ne pas confondre avec les **Exclusions locales de la console** (Onglet 2), qui protègent les **fichiers générés par la console** à l'intérieur des dossiers ROMs (ex. `Imgs/**`, `gamelist.xml`, `*.srm`, `.res/**`).

---

## 7. Onglet 4 — Outils (Collections, Listes & Audits de curation)

Cet onglet regroupe des utilitaires autonomes organisés en deux blocs dans la colonne de gauche : **Collections & listes** (3 outils) et **Audits de curation** (4 outils en lecture seule).

### Outil 1 — Export de listes
- **Formats lisibles :** interroge directement RomM (indépendamment des projections) et génère par défaut des fichiers `.txt` UTF-8 sans guillemets (`[platform/subfolder] rom | game`), avec bascule optionnelle vers `.tsv` 4 colonnes.
- **Vue éditoriale & titres occidentaux (activés par défaut) :** fusionne les variantes arcade `.zip` entre `fbneo`, `neogeomvs`, `mame` et `fba` et remplace automatiquement les titres japonais/CJK par des titres latins (`fs_name_no_tags` sur consoles, `alternative_names` / `slug` sur arcade).
- **6 exports (filtrés par les plateformes de l'étape 1) :** toutes les ROMs (`romm-selected-platforms.txt`), une collection (`romm-collection-<nom>.txt`), et 4 opérations ensemblistes entre A et B : **A \ B** (`romm-diff-<a>-not-in-<b>.txt`), **B \ A** (`romm-diff-<b>-not-in-<a>.txt`), **A ∩ B** (`romm-inter-<a>-and-<b>.txt`) et **A ∪ B** (`romm-union-<a>-or-<b>.txt`).
- **Noms normalisés, personnalisation et dossier local :** chaque champ affiche son nom normalisé en gris ; saisissez un nom personnalisé pour les exports unitaires, cliquez sur **Tout télécharger (écraser)** pour le lot complet, et **Enregistrer** pour mémoriser vos réglages et votre dossier local (voir **Annexe C** pour HTTPS / File System Access API).

### Outil 2 — Collections par opérations
- **Opérations ensemblistes hiérarchiques :** construisez des expressions imbriquées `ET (∩)`, `OU (∪)` et `NON (¬)` sur vos collections existantes (avec modèles rapides `A ∪ B`, `A ∩ B`, `A \ B`, `(A ∪ B) \ C` et formule algébrique en direct).
- **Variantes arcade & périmètre plateformes :** choisissez entre le mode éditorial (1 ROM canonique par `.zip`, ou toutes les variantes arcade retenues) et le mode strict par `rom_id`, avec filtre optionnel de plateformes.
- **Sécurité strictement additive :** utilise directement votre **`ROMM_API_TOKEN`** configuré dans `.env` (qui doit inclure le droit `collections.write` ; sinon RomM renvoie simplement une erreur `HTTP 403`), refuse tout nom déjà existant et n'appelle que `POST /api/collections` et `POST /api/collections/{id}/roms` (zéro `PUT`/`PATCH`/`DELETE`).

### Outil 3 — Import de collection
- **Format sûr (plateforme obligatoire, 3e colonne facultative) :** chargez un fichier `.txt` / `.tsv` local ou collez directement votre liste. Chaque ligne doit indiquer sa plateforme (`[fba/neogeo] pnyaa.zip | Pochi and Nyaa`, `[snes] Alcahest.sfc` sans 3e colonne, ou export `.tsv` avec colonne `platform`) afin d'éviter toute ambiguïté entre jeux multi-plateformes portant le même nom de fichier (`.zip` ou `.chd`). Les lignes vides et commentaires `#` sont ignorés.
- **Vérification stricte (zéro fiche fantôme) :** chaque ligne est vérifiée contre les `rom_id` existants dans RomM. Les lignes sans `[plateforme]`, introuvables ou ambiguës entre sous-dossiers sont signalées et ignorées en **Prévisualisation (Dry-Run)** ; seuls les jeux vérifiés sont ajoutés à la nouvelle collection via `POST /api/collections` et `POST /api/collections/{id}/roms`.

### Audits de curation (lecture seule + export `.txt` ou collection d'audit RomM)
- **Couverture & orphelins :** repère les ROMs hors collections, absentes de vos projections sur disque (`project-rom-*`), les fiches fantômes RomM et les fichiers présents dans `ROMs/Master` mais non indexés dans RomM.
- **Périmètres adaptés à chaque audit :** **Couverture & orphelins** se filtre par plateformes ; **Parité Arcade** compare directement deux ensembles de sous-dossiers arcade (A et B) ; **Doublons** et **Hygiène du catalogue** se filtrent par collection RomM (avec suffixage automatique des exports `.txt` et noms de collections d'audit) et/ou par plateformes.
- **Parité Arcade (modulaire A / B) :** compare deux groupes de sous-dossiers arcade découverts automatiquement dans `ROMs/Master` (`A \ B`, `B \ A`, `A ∩ B`, renommages probables, sous-dossiers divergents, BIOS égarés et santé des en-têtes `.zip`), avec préréglages rapides (`FBA / FBNeo + NeoGeo`, `MAME / FBNeo + FBA + NeoGeo`) et support natif de plusieurs dossiers MAME. *(Ne remplace pas un outil DAT comme ClrMamePro/RomVault/Igir pour les CRC32 internes.)*
- **Doublons (unifié) :** rassemble les variantes langues/régions/révisions intra-plateforme, les paires original + traduction/hack (`No-Intro` + `[T-En]` / `[Hack]`), les doublons internes arcade (même `.zip` oublié dans deux sous-dossiers d'une même plateforme, sans jamais traiter FBA vs FBNeo comme doublons) et les portages inter-plateformes (sans jamais opposer deux émulateurs arcade entre eux ; filtre de plateformes et limites régionales type *GG Aleste II* / *Power Strike II* indiquées).
- **Hygiène du catalogue :** signale les ROMs PAL sur consoles de salon sensibles au 50 Hz (hors consoles portables LCD), les anomalies multi-disques (disques à plat, `.m3u`/`.cue` cassés) et les fiches non identifiées dans RomM.

---

## 8. Onglet 5 — Maintenance

- **Exécution sécurisée :** un seul traitement actif à la fois (`409 Conflict`), reconnexion automatique après rechargement de la page avec pourcentage, chronomètre `XmYYs` et bouton **Arrêter**.
- **Reprise après incident :** **Purger temporaires & historique** nettoie les fichiers `.tmp` et l'historique terminé ; **Réinitialisation forcée** stoppe tout processus bloqué et libère les verrous.
- **Audit de santé 8 points & Logs :** contrôle RomM (`>= 5.5.2`), permissions, hardlinks, couverture des mappings actifs, sources arcade, presets, intégrité des projections et `rclone`, avec consultation et téléchargement de `/data/retrobridge.log`.

---

## Annexe technique

### Annexe A — Structure de dossiers Arcade & configuration `config.yml` de RomM (`>= 5.5.2`)

Depuis RomM `5.5.0`, les plateformes arcade sont séparées par famille d'émulateurs (`fbneo`, `fba`, `mame`, `mame-advmame`, `neogeomvs`, `neogeoaes`) et les anciens slugs `cps1`, `cps2`, `cps3` sont devenus des alias fusionnés dans `arcade`. **Concernant MAME :** RomM ne définit volontairement pas de plateforme racine par millésime (`mame2003`, `mame2003plus`, `mame2006`, `mame2010`…), car tous partagent les mêmes métadonnées — seul `mame-advmame` (AdvanceMAME 0.106) dispose de son propre slug racine. Ranger vos romsets versionnés en sous-dossiers de `mame/` (`mame/mame2003plus/`, `mame/mame2010/`, etc.) est donc la méthode propre pour les distinguer dans RetroBridge tout en les faisant scanner par RomM.

Pour conserver des sous-dossiers distincts (que RetroBridge redirigera automatiquement vers `cps1`/`CPS1`, `cps2`/`CPS2`, `cps3`/`CPS3`, `neogeo`/`NEOGEO`, `fbneo`/`FBNEO`, `MAME2003PLUS` sur vos consoles), organisez `ROMs/Master` et `BIOS/Master` ainsi :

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

Déclarez impérativement ces modèles multi-niveaux dans le fichier `config.yml` de RomM (sinon RomM traitera chaque sous-dossier comme un seul jeu multi-fichiers) :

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

*Vigilance BIOS `neogeo.zip` (RetroArch) :* dans `/data/mappings/bios-retroarch.tsv`, `fbneo` et `neogeomvs` pointent tous deux vers le dossier cible `fbneo/`. Ne déposez pas `neogeo.zip` simultanément dans `BIOS/Master/fbneo/` et `BIOS/Master/neogeomvs/` si les deux plateformes sont actives sur un même preset BIOS, afin d'éviter une collision sur `fbneo/neogeo.zip`.

### Annexe B — Configuration SSH / SFTP sur consoles & déploiement WAN sécurisé via Tailscale

- **Consoles et terminaux Linux** (Spruce OS, OnionOS, muOS, KNULLI / Batocera, ArkOS / ROCKNIX, Linux) : activez le service SSH/SFTP intégré dans les réglages réseau (ou lancez `sshd` sur un poste Linux).
- **Consoles Android :** installez **Termux** + le paquet `openssh` (avec **Termux:Boot** pour le démarrage automatique de `sshd`, batterie non restreinte et `termux-wake-lock`), ou activez le serveur SFTP intégré de **MiXplorer**.
- **Déploiement distant (WAN) via Tailscale :** configurez l'IP Tailscale (`100.x.y.z`) dans l'adresse secondaire du preset de déploiement pour pousser sans ouvrir de port sur votre box. Évitez un accès bidirectionnel ouvert en durcissant votre configuration — mots-clés de référence :
  - **`Tailscale ACLs`** : n'autoriser que le flux NAS → console sur le port SFTP dédié.
  - **`Tailscale Auth Key` + `tag`** : enrôler une console sans y connecter votre compte personnel.
  - **`tailscale configure-host`** : activer le routage sortant via `tailscale0` depuis les conteneurs Docker sur Synology DSM 7.

### Annexe C — Architecture de stockage, presets à plat, sécurité & personnalisation

- **Hardlinks ROMs zéro copie, BIOS copiés via API & permissions NAS :** `ROMs/Master` et `ROMs/Projections` doivent partager le même `st_dev` (vérifié dans l'audit) pour que `os.link()` ne duplique aucun octet. Les BIOS sont téléchargés via l'API RomM comme copies vérifiées dans `BIOS/Projections/` plutôt qu'en hardlinks. RetroBridge n'exécute jamais `chmod` afin de préserver les ACL NAS (ex. Synology) ; alignez simplement `PUID`/`PGID` dans `.env`.
- **Fichiers persistants (tous sous `/data`) :**
  - `/data/presets/*.json` : presets à plat avec préfixes verrouillés (`project-rom-*`, `project-bios-*`, `deploy-rom-*`, `deploy-bios-*`).
  - `/data/mappings/*.tsv` + `.seeded.json` : tables de mapping OS éditables, initialisées une seule fois depuis `src/defaults/mappings/` (`/app/defaults/mappings/` dans le conteneur).
  - `/data/deploy-secrets.json` : mots de passe SFTP obscurcis via `rclone obscure -` sur `stdin`, jamais exposés dans les presets ni dans l'API, injectés uniquement via `RCLONE_SFTP_PASS`.
  - `/data/protected-dirs/*.conf` + `.seeded.json` : packs de dossiers protégés (un fichier `.conf` par pack, initialisés depuis `src/defaults/protected-dirs/`, avec migration automatique d'un éventuel ancien `/data/protected-dirs.txt`).
  - `/data/deploy-templates/*.conf` + `.seeded.json` : modèles d'exclusions locales SFTP par OS (initialisés depuis `src/defaults/deploy-templates/` ; `# Label:` définit le libellé dans la liste déroulante).
  - `/data/jobs-state.json` : persistance de l'état des traitements en cours pour la reconnexion navigateur.
  - `/data/tools-config.json` : configuration sauvegardée de l'onglet Outils (Export de listes et Créateur de collections).
  - `/data/retrobridge.log` : journal rotatif de 512 Ko.
- **Dossier local dans l'onglet Outils (File System Access API) :** la boîte de dialogue dossier + écrasement direct repose sur `window.showDirectoryPicker` et l'IndexedDB du navigateur. Elle requiert un accès en **HTTPS** (ex. reverse proxy) ou `localhost` sur un navigateur compatible (Chromium/Edge, ou Brave avec `brave://flags/#file-system-access-api`). En HTTP simple ou sur Firefox/Safari, RetroBridge bascule automatiquement sur le téléchargement classique (et une archive `.zip` pour *Tout télécharger*).
- **Personnalisation applicative :** traductions séparées par langue dans `src/config/i18n/{en,es,fr}.json` ; ajoutez librement vos propres modèles SFTP dans `/data/deploy-templates/*.conf`.

### Annexe D — Exécution en ligne de commande (CLI / cron)

Utilisez `/scripts/project.py` (lanceur unifié) ou appelez directement chaque script métier depuis SSH ou le planificateur de tâches du NAS :

```bash
docker exec retrobridge python3 /scripts/health_audit.py --lang fr
docker exec retrobridge python3 /scripts/project.py --list
docker exec retrobridge python3 /scripts/project_roms.py project-rom-my-handheld --lang fr
docker exec retrobridge python3 /scripts/project_roms.py project-rom-my-handheld --apply --lang fr
docker exec retrobridge python3 /scripts/project_bios.py project-bios-my-handheld --apply --lang fr
docker exec retrobridge python3 /scripts/deploy_sftp.py deploy-rom-my-handheld --test
```
