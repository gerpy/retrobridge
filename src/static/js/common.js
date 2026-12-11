/* RetroBridge v0.9.0 — Shared State, API Helper, Centralized i18n & Async Job Runner */
/* SPDX-License-Identifier: GPL-3.0-or-later — see LICENSE */
const savedLang = (localStorage.getItem("retrobridge_lang") || (navigator.language || "en").slice(0, 2)).toLowerCase();
const S = {
  lang: ["en", "es", "fr"].includes(savedLang) ? savedLang : "en",
  tab: "projection",
  projKind: "rom",
  i18n: { en: {}, es: {}, fr: {} },
  state: null,
  romPreset: null,
  biosPreset: null,
  deployPreset: null,
  activeJob: null,
  _jobPollSeq: 0,
  _jobTickTimer: null,
  lastDryRun: { rom: {}, bios: {}, deploy: {} },
  mapping: null,
  protPack: null,
  mappingMode: "tsv",
  mapSort: { col: "romm_slug", dir: 1 },
  diagResults: {},
  helpView: "formatted",
  helpCache: {},
  toolsConfig: null,
  activeTool: "rom-lists",
  toolsDirHandle: null,
  toolsDirPerm: "none",
  lastCbPreview: null,
  curationData: { coverage: null, arcade: null, duplicates: null, hygiene: null },
  curationSelectedCat: { coverage: "", arcade: "", duplicates: "", hygiene: "" },
  curationArcSourcesA: null,
  curationArcSourcesB: null,
  curationCovPlats: { mode: "all_except", selected: [] },
  curationDupPlats: { mode: "all_except", selected: [] },
  curationHygPlats: { mode: "all_except", selected: [] },
};

const T = () => S.i18n[S.lang] || S.i18n.en || {};

/** Translate a UI key and interpolate `{placeholder}` variables with English fallback. */
function tf(key, vars = {}) {
  const raw = T()[key] ?? S.i18n.en?.[key] ?? key;
  return String(raw).replace(/\{(\w+)\}/g, (_, k) => (vars[k] !== undefined && vars[k] !== null ? String(vars[k]) : ""));
}

/** Fetch the EN/ES/FR UI translation dictionary from `/api/i18n`. */
async function loadI18n() {
  try {
    S.i18n = await api("/api/i18n");
  } catch (err) {
    console.error("Failed to load translations:", err);
  }
}

/** Switch Tab 1 between the ROM projection pane and the BIOS projection pane. */
function switchProjectionKind(kind) {
  const k = kind === "bios" ? "bios" : "rom";
  S.projKind = k;
  document.body.setAttribute("data-proj-kind", k);
  $("projRomPane").style.display = k === "rom" ? "block" : "none";
  $("projBiosPane").style.display = k === "bios" ? "block" : "none";
  if (typeof renderRomSidebar === "function") renderRomSidebar();
  if (typeof renderBiosSidebar === "function") renderBiosSidebar();
  if (S.activeJob) _paintJobUI(S.activeJob);
}
const $ = (id) => document.getElementById(id);

/** Escape HTML special characters to prevent XSS when building innerHTML strings. */
function esc(str) {
  return String(str ?? "").replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
  ));
}

/** Display a temporary floating notification banner (`ok`, `err`, or neutral). */
function toast(msg, kind = "") {
  const el = $("toast");
  el.textContent = msg;
  el.className = "toast show" + (kind ? " " + kind : "");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => el.classList.remove("show"), 3200);
}

/** Perform a JSON fetch request and throw an Error carrying `status` and `data` on HTTP failures. */
async function api(url, opts = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...opts,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.error || `HTTP ${res.status}`);
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

/* ---------- Shared UI Binding & Component Helpers ---------- */

/** Apply `[elementId, text]` pairs to DOM `textContent` safely (skipping null elements). */
function bindTextPairs(pairs) {
  for (const [id, val] of pairs) {
    const el = $(id);
    if (el) el.textContent = val;
  }
}

/** Apply `[elementId, html]` pairs to DOM `innerHTML` safely. */
function bindHtmlPairs(pairs) {
  for (const [id, val] of pairs) {
    const el = $(id);
    if (el) el.innerHTML = val;
  }
}

/** Apply `[elementId, placeholder]` pairs to input `placeholder` attributes safely. */
function bindPlaceholderPairs(pairs) {
  for (const [id, val] of pairs) {
    const el = $(id);
    if (el) el.placeholder = val;
  }
}

/** Build `<option>` HTML tags for all RomM collections with a custom empty first option. */
function buildCollectionOptionsHtml(selectedRef, emptyLabel = null) {
  const t = T();
  const cols = S.state?.collections || [];
  const opts = [`<option value="">${esc(emptyLabel ?? t.toolSelectCollectionOpt)}</option>`];
  for (const c of cols) {
    const tag = c.kind === "smart" ? t.smartTag : t.manualTag;
    const sel = c.ref === selectedRef ? " selected" : "";
    opts.push(`<option value="${esc(c.ref)}"${sel}>${esc(c.name)} (${tag} · ${c.rom_count || 0})</option>`);
  }
  return opts.join("");
}

/** Trigger a client-side file download from a `Blob` and revoke the temporary object URL. */
function triggerBrowserDownload(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}

/** Render a reusable include/exclude platform checkbox grid with mode buttons and live counter. */
function renderPlatformFilterGrid({ modeId, counterId, gridId, platCfg, defaultMode = "all_except", showAllLabel = false, onChange }) {
  const allPlats = S.state?.platforms || [];
  const mode = platCfg.mode === "include_only" || platCfg.mode === "all_except" ? platCfg.mode : defaultMode;
  const sel = new Set(platCfg.selected || []);

  $(modeId).querySelectorAll("button").forEach((b) => b.classList.toggle("active", b.dataset.mode === mode));
  const retained = allPlats.filter((p) => (mode === "all_except" ? !sel.has(p.slug) : sel.has(p.slug))).length;
  $(counterId).textContent =
    showAllLabel && retained === allPlats.length && allPlats.length > 0
      ? T().cbPlatAllLabel
      : tf("platformsCount", { n: retained });

  const grid = $(gridId);
  grid.innerHTML = allPlats
    .map((pl) => {
      const checked = sel.has(pl.slug);
      return `
        <label class="plat-item ${checked ? "checked" : ""}">
          <span class="plat-left">
            <input type="checkbox" data-plat-slug="${esc(pl.slug)}" ${checked ? "checked" : ""}>
            <span class="plat-name" title="${esc(pl.name)} (${esc(pl.slug)})">${esc(pl.slug)}</span>
          </span>
          <span class="plat-cnt">${pl.rom_count || 0}</span>
        </label>
      `;
    })
    .join("");

  grid.querySelectorAll("input[data-plat-slug]").forEach((cb) => {
    cb.addEventListener("change", () => {
      const cur = new Set(platCfg.selected || []);
      if (cb.checked) cur.add(cb.dataset.platSlug);
      else cur.delete(cb.dataset.platSlug);
      platCfg.selected = [...cur].sort();
      onChange();
    });
  });
}

/* ---------- Language application ---------- */
function applyTranslations() {
  const t = T();
  document.documentElement.lang = S.lang;
  document.querySelectorAll("#langSwitch button").forEach((b) =>
    b.classList.toggle("active", b.dataset.lang === S.lang)
  );

  bindTextPairs([
    ["btnRefresh", t.refreshRomm], ["btnGlobalJobView", t.viewBtn],
    ["btnGlobalJobStop", t.stopBtn], ["btnStopRom", t.stopBtn], ["btnStopBios", t.stopBtn], ["btnStopDeploy", t.stopBtn],
    ["lblMaintTitle", t.maintTitle], ["lblMaintSubtitle", t.maintSubtitle], ["btnMaintRefresh", t.maintRefreshBtn],
    ["btnMaintCleanSafe", t.maintCleanSafeBtn], ["btnMaintResetForce", t.maintResetForceBtn],
    ["lblMaintActiveBox", t.maintActiveBox], ["lblMaintLocksBox", t.maintLocksBox], ["lblMaintTempBox", t.maintTempBox],
    ["navProjection", t.tabProjection], ["navDeploy", t.tabDeploy], ["navMappings", t.tabMappings],
    ["navTools", t.tabTools], ["navMaintenance", t.tabMaintenance], ["navHelp", t.tabHelp],
    ["projRomBannerText", t.projTypeRomBanner], ["projRomBannerHint", t.projTypeRomHint],
    ["projBiosBannerText", t.projTypeBiosBanner], ["projBiosBannerHint", t.projTypeBiosHint],
    // ROMs tab
    ["lblRomPresetsTitle", t.projRomSidebarTitle], ["btnNewRomPreset", t.newBtn], ["btnSaveRom", t.saveBtn],
    ["btnCopyRom", t.copyBtn], ["btnDryRom", t.dryBtn], ["btnApplyRom", t.applyBtn], ["btnDeleteRom", t.deleteBtn],
    ["lblRomId", t.romId], ["lblRomName", t.romName], ["lblRomMapping", t.romMapping], ["lblRomTarget", t.romTarget],
    ["lblMdTitle", t.mdTitle], ["lblMdSubdirInput", t.mdSubdirInput], ["lblRomPrune", t.romPrune],
    ["lblStepATitle", t.stepATitle], ["lblStepAHint", t.stepAHint], ["btnRomModeInc", t.modeInc], ["btnRomModeExc", t.modeExc],
    ["btnRomPlatAll", t.checkAll], ["btnRomPlatNone", t.uncheckAll], ["lblStepBTitle", t.stepBTitle], ["lblStepBHint", t.stepBHint],
    ["btnAddBlock", t.addOrBlock], ["lblStepCTitle", t.stepCTitle], ["lblStepCHint", t.stepCHint],
    ["lblArcPropagate", t.arcPropagate], ["lblHomonymsSummary", t.homonymsSummary],
    ["lblStepDTitle", t.stepDTitle], ["lblStepDHint", t.stepDHint], ["btnEditProtPacks", t.editProtBtn],
    ["btnResetMap", t.resetMapBtn], ["btnResetProt", t.resetProtBtn], ["lblRomReportTitle", t.romReportTitle], ["btnDownloadRomTsv", t.downloadTsv],
    // BIOS tab
    ["lblBiosPresetsTitle", t.projBiosSidebarTitle], ["btnNewBiosPreset", t.newBtn], ["btnSaveBios", t.saveBtn],
    ["btnCopyBios", t.copyBtn], ["btnDryBios", t.dryBtn], ["btnApplyBios", t.applyBtn], ["btnDeleteBios", t.deleteBtn],
    ["lblBiosId", t.biosId], ["lblBiosName", t.biosName], ["lblBiosMapping", t.biosMapping], ["lblBiosTarget", t.biosTarget],
    ["lblBiosPrune", t.biosPrune], ["lblBiosStep1", t.biosStep1], ["lblBiosStep1Hint", t.biosStep1Hint],
    ["lblBiosOnlyFw", t.biosOnlyFw], ["btnBiosModeInc", t.modeInc], ["btnBiosModeExc", t.modeExc],
    ["btnBiosPlatAll", t.checkAll], ["btnBiosPlatNone", t.uncheckAll], ["lblBiosPreviewTitle", t.biosPreviewTitle],
    ["lblBiosReportTitle", t.biosReportTitle], ["btnDownloadBiosTsv", t.downloadTsv],
    // Mappings tab
    ["lblMapRomSidebarTitle", t.mapRomSidebarTitle], ["lblMapBiosSidebarTitle", t.mapBiosSidebarTitle],
    ["lblMapProtSidebarTitle", t.mapProtSidebarTitle], ["btnNewRomMap", t.newBtn], ["btnNewBiosMap", t.newBtn],
    ["btnNewProtPack", t.newBtn], ["btnSaveMap", t.saveBtn], ["btnCopyMap", t.copyBtn], ["btnAddMapRow", t.addRowBtn],
    ["btnDeleteMap", t.deleteBtn], ["lblMapFilename", t.mapFilenameLbl], ["lblProtFilename", t.protFilenameLbl],
    ["lblMapFilter", t.mapFilter], ["lblMapComments", t.mapComments], ["thCol4", t.colAction],
    // Diagnostics & Help tabs
    ["lblDiagTitle", t.diagTitle], ["lblDiagSubtitle", t.diagSubtitle], ["btnRunAllAudit", t.runFullAudit],
    ["lblLogsTitle", t.logsTitle], ["btnRefreshLogs", t.refreshLogs], ["btnClearLogs", t.clearLogs], ["btnDownloadLogs", t.downloadLogs],
    ["lblHelpTitle", t.helpTitle], ["lblHelpSubtitle", t.helpSubtitle], ["btnHelpFmt", t.helpFmt], ["btnHelpRaw", t.helpRaw],
  ]);

  bindHtmlPairs([
    ["lblMdFlatTitle", t.mdFlatTitle], ["lblMdFlatDesc", t.mdFlatDesc],
    ["lblMdSubAllTitle", t.mdSubAllTitle], ["lblMdSubAllDesc", t.mdSubAllDesc],
    ["lblMdRootSubTitle", t.mdRootSubTitle], ["lblMdRootSubDesc", t.mdRootSubDesc],
    ["lblMdSuffix", t.mdSuffix], ["lblBiosApiHint", t.biosApiHint],
  ]);
  bindPlaceholderPairs([["mapSearch", t.mapFilterPh]]);

  const sel = $("logTailSelect");
  [t.lines100, t.lines250, t.lines500, t.linesAll].forEach((lbl, idx) => { sel.options[idx].textContent = lbl; });

  if (typeof applyToolsTranslations === "function") applyToolsTranslations();
  if (typeof applyCurationTranslations === "function") applyCurationTranslations();
}

document.querySelectorAll("#langSwitch button").forEach((b) => {
  b.addEventListener("click", async () => {
    const newLang = b.dataset.lang;
    if (!["en", "es", "fr"].includes(newLang) || newLang === S.lang) return;
    S.lang = newLang;
    localStorage.setItem("retrobridge_lang", newLang);
    applyTranslations();
    await loadState(true);
    if (Object.keys(S.diagResults).length) {
      await runAudit(null, null, true);
    }
    if (S.tab === "help") {
      await loadHelp();
    }
  });
});

/* ---------- Tab navigation ---------- */
function switchTab(tab) {
  S.tab = tab;
  document.body.setAttribute("data-tab", tab);
  document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `tab-${tab}`));
  if (tab === "maintenance") { loadLogs(); if (typeof loadMaintenanceStatus === "function") loadMaintenanceStatus(); }
  if (tab === "help") loadHelp();
}
document.querySelectorAll(".tab-btn").forEach((b) => b.addEventListener("click", () => switchTab(b.dataset.tab)));

/* ---------- Global state load ---------- */
async function loadState(keepSelection = true) {
  const t = T();
  try {
    S.state = await api(`/api/state?lang=${encodeURIComponent(S.lang)}`);
    const st = S.state;
    const pill = $("rommStatus");
    if (st.romm_ok) {
      pill.textContent = t.rommOk;
      pill.className = "status-pill status-ok";
      const totalRoms = st.platforms.reduce((a, p) => a + (p.rom_count || 0), 0);
      const mCol = st.collections.filter((c) => c.kind === "manual").length;
      const sCol = st.collections.filter((c) => c.kind === "smart").length;
      $("rommMeta").textContent = tf("metaSummary", { p: st.platforms.length, r: totalRoms, b: st.firmware_total, m: mCol, s: sCol });
    } else {
      pill.textContent = t.rommFail;
      pill.className = "status-pill status-fail";
      $("rommMeta").textContent = st.romm_error || "";
    }

    renderRomSidebar();
    renderBiosSidebar();
    if (typeof renderDeploySidebar === 'function') renderDeploySidebar();
    renderMappingSidebar();
    if (typeof initToolsFromState === "function") initToolsFromState(keepSelection);
    if (typeof initCurationFromState === "function") initCurationFromState(keepSelection);
    renderDiagnosticsGrid();

    const prevProjKind = keepSelection ? S.projKind : "rom";
    const romPresets = st.presets.filter((p) => p.kind === "rom");
    if (!keepSelection || !S.romPreset) {
      if (romPresets.length) selectRomPreset(romPresets[0].id, false);
      else newRomPreset(false);
    } else {
      const updated = romPresets.find((p) => p.id === S.romPreset.id);
      if (updated) selectRomPreset(updated.id, false);
      else renderRomEditor();
    }

    const biosPresets = st.presets.filter((p) => p.kind === "bios");
    if (!keepSelection || !S.biosPreset) {
      if (biosPresets.length) selectBiosPreset(biosPresets[0].id, false);
      else newBiosPreset(false);
    } else {
      const updated = biosPresets.find((p) => p.id === S.biosPreset.id);
      if (updated) selectBiosPreset(updated.id, false);
      else renderBiosEditor();
    }
    switchProjectionKind(prevProjKind);

    const deployPresets = st.presets.filter((p) => p.kind === "deploy");
    if (typeof selectDeployPreset === "function") {
      if (!keepSelection || !S.deployPreset) {
        if (deployPresets.length) selectDeployPreset(deployPresets[0].id);
        else newDeployPreset();
      } else {
        const updated = deployPresets.find((p) => p.id === S.deployPreset.id);
        if (updated) selectDeployPreset(updated.id);
        else renderDeployEditor();
      }
    }

    if (!keepSelection || !S.mapping) {
      if (st.mappings.length) selectMapping(st.mappings[0].name);
      else $("mapEditorTitle").textContent = t.selectMappingPrompt;
    } else if (S.mappingMode === "protected") {
      selectProtectedDirs();
    } else {
      const updated = st.mappings.find((m) => m.name === S.mapping.name);
      if (updated) selectMapping(updated.name);
      else renderMappingEditor();
    }

    if (typeof applyDeployTranslations === "function") applyDeployTranslations();
    if (typeof loadMaintenanceStatus === "function") loadMaintenanceStatus();
    if (st.active_job && st.active_job.status === "running") {
      attachToRunningJob(st.active_job);
    } else if (!S.activeJob) {
      setGlobalBusy(false);
    }
  } catch (err) {
    toast(err.message, "err");
  }
}


/** Format elapsed seconds into a compact human string (`12.3s` or `2m05s`). */
function formatDuration(seconds) {
  const sec = Math.max(0, Number(seconds) || 0);
  if (sec < 60) return `${sec.toFixed(1)}s`;
  const total = Math.floor(sec);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const pad = (v) => String(v).padStart(2, "0");
  return h > 0 ? `${h}h${pad(m)}m${pad(s)}s` : `${m}m${pad(s)}s`;
}

const PRESET_PREFIXES = ["project-rom-", "project-bios-", "deploy-rom-", "deploy-bios-"];

/** Return the mandatory preset filename prefix (`project-rom-`, `project-bios-`, `deploy-rom-`, `deploy-bios-`). */
function prefixFor(kind, sourceKind = "rom") {
  if (kind === "bios") return "project-bios-";
  if (kind === "deploy") return sourceKind === "bios" ? "deploy-bios-" : "deploy-rom-";
  return "project-rom-";
}

/** Strip the canonical preset prefix to display only the user-editable slug. */
function stripPresetPrefix(id) {
  const s = String(id || "").trim();
  for (const pfx of PRESET_PREFIXES) {
    if (s.startsWith(pfx)) return s.slice(pfx.length);
  }
  return s;
}

/** Combine a user slug with its mandatory kind prefix into a canonical preset ID. */
function buildPrefixedId(slugOrId, kind, sourceKind = "rom") {
  const slug = stripPresetPrefix(slugOrId);
  return slug ? `${prefixFor(kind, sourceKind)}${slug}` : "";
}

/** Compute a non-colliding `-copy` slug when duplicating an existing preset. */
function nextCopySlug(baseId, kind, sourceKind = "rom") {
  const clean = stripPresetPrefix(baseId || "preset").replace(/-copy\d*$/i, "") || "preset";
  const pfx = prefixFor(kind, sourceKind);
  const existing = new Set((S.state?.presets || []).map((p) => p.id));
  let cand = `${clean}-copy`;
  let idx = 2;
  while (existing.has(pfx + cand)) {
    cand = `${clean}-copy${idx}`;
    idx += 1;
  }
  return cand;
}

/** Enable or disable action buttons globally while a long-running background job executes. */
function setGlobalBusy(busy) {
  const ids = [
    "btnDryRom", "btnApplyRom", "btnSaveRom",
    "btnDryBios", "btnApplyBios", "btnSaveBios",
    "btnTestDeploy", "btnDryDeploy", "btnPushDeploy", "btnSaveDeploy",
  ];
  ids.forEach((id) => {
    const el = $(id);
    if (el) el.disabled = Boolean(busy);
  });
}

/** Compute smooth client-side elapsed seconds for a running job from its local anchor timestamp. */
function _jobElapsedSec(job) {
  if (!job) return 0;
  if (typeof job._localStartMs === "number") {
    return Math.max(0, (performance.now() - job._localStartMs) / 1000);
  }
  return Math.max(0, Number(job.elapsed) || 0);
}

/** Synchronize the global job banner and active tab progress bar with the latest job snapshot. */
function _paintJobUI(job, overrideMsg = null) {
  const banner = $("globalJobBanner");
  if (!job) {
    banner.classList.remove("active");
    ["romProgressWrap", "biosProgressWrap", "deployProgressWrap"].forEach((id) => {
      const el = $(id);
      if (el) el.classList.remove("active");
    });
    return;
  }

  const pct = Math.max(0, Math.min(100, Number(job.percent) || 0));
  const elapsedStr = formatDuration(_jobElapsedSec(job));
  const msg = overrideMsg || job.message || "…";

  banner.classList.add("active");
  $("globalJobLabel").textContent = job.label || job.preset_id || "Job";
  $("globalJobMsg").textContent = msg;
  $("globalJobPct").textContent = `${pct}% · ${elapsedStr}`;
  $("globalJobBar").style.width = `${pct}%`;

  const activePrefix = job.kind === "bios" ? "bios" : (job.kind === "deploy" ? "deploy" : "rom");
  for (const pfx of ["rom", "bios", "deploy"]) {
    const wrap = $(`${pfx}ProgressWrap`);
    if (!wrap) continue;
    const curId = pfx === "bios" ? S.biosPreset?.id : (pfx === "deploy" ? S.deployPreset?.id : S.romPreset?.id);
    if (pfx === activePrefix && (!curId || curId === job.preset_id)) {
      wrap.classList.add("active");
      $(`${pfx}ProgressMsg`).textContent = msg;
      $(`${pfx}ProgressPct`).textContent = `${pct}% · ${elapsedStr}`;
      $(`${pfx}ProgressBar`).style.width = `${pct}%`;
      $(`${pfx}ReportBadges`).textContent = `${pct}% (${elapsedStr})`;
    } else {
      wrap.classList.remove("active");
    }
  }
}

/** Render finished job badges, reports, dry-run caches, and inventory links into the matching tab. */
function _applyCompletedJobToTab(snap) {
  const t = T();
  const rep = snap.result;
  const dt = formatDuration(snap.elapsed || _jobElapsedSec(S.activeJob));
  const isCancelled = snap.status === "cancelled";

  if (snap.status === "error") {
    const prefix = snap.kind === "bios" ? "bios" : (snap.kind === "deploy" ? "deploy" : "rom");
    const rEl = $(`${prefix}Report`);
    if (rEl) rEl.textContent = "ERROR: " + (snap.error || "Job failed");
    toast(snap.error || "Job failed", "err");
    return;
  }

  if (!rep) {
    if (isCancelled) toast(t.deployCancelled, "err");
    return;
  }

  const s = rep.summary || {};
  if (snap.kind === "rom") {
    if (rep.mode === "DRY-RUN") S.lastDryRun.rom[snap.preset_id] = { adds: s.adds || 0, updates: s.updates || 0, deletes: s.deletes || 0 };
    $("romReportBadges").textContent = `${rep.mode} · ${s.total_desired ?? 0} · +${s.adds ?? 0} · ~${s.updates ?? 0} · -${s.deletes ?? 0} · =${s.unchanged ?? 0} (${dt})`;
    $("romReport").textContent = rep.report_text || "";
    if (rep.inventory_tsv && S.romPreset && S.romPreset.id === snap.preset_id) {
      S.romPreset.inventory_exists = true;
      updateRomTsvButton(S.romPreset, rep.inventory_tsv.filename);
    }
    toast(isCancelled ? t.deployCancelled : `${rep.mode} OK`, (isCancelled || s.errors) ? "err" : "ok");
  } else if (snap.kind === "bios") {
    if (rep.mode === "DRY-RUN") S.lastDryRun.bios[snap.preset_id] = { adds: s.adds || 0, updates: s.updates || 0, deletes: s.deletes || 0 };
    $("biosReportBadges").textContent = `${rep.mode} · ${s.total_desired ?? 0} · +${s.adds ?? 0} · ~${s.updates ?? 0} · -${s.deletes ?? 0} · =${s.unchanged ?? 0} (${dt})`;
    $("biosReport").textContent = rep.report_text || "";
    if (rep.inventory_tsv && S.biosPreset && S.biosPreset.id === snap.preset_id) {
      S.biosPreset.inventory_exists = true;
      updateBiosTsvButton(S.biosPreset, rep.inventory_tsv.filename);
    }
    toast(isCancelled ? t.deployCancelled : `${rep.mode} BIOS OK`, (isCancelled || s.errors) ? "err" : "ok");
  } else if (snap.kind === "deploy") {
    if (rep.mode === "DRY-RUN" && !isCancelled) {
      S.lastDryRun.deploy[`${snap.preset_id}|${rep.endpoint || "primary"}|${rep.subfolder || ""}`] = {
        adds: s.adds || 0, updates: s.updates || 0, deletes: s.deletes || 0,
      };
    }
    $("deployReportBadges").textContent = `${rep.mode || snap.status.toUpperCase()} · +${s.adds ?? 0} · ~${s.updates ?? 0} · -${s.deletes ?? 0} (${dt})`;
    $("deployReport").textContent = rep.report_text || "";
    const delWarn = $("deployDelWarn");
    if (rep.mode === "DRY-RUN" && (s.deletes || 0) > 0) {
      delWarn.textContent = tf("deployDelBanner", { n: s.deletes });
      delWarn.classList.add("show");
    }
    toast(isCancelled ? t.deployCancelled : `${rep.mode} OK`, (isCancelled || s.errors) ? "err" : "ok");
  }
}

/** Send a cooperative cancellation request for the currently running background job. */
async function stopActiveJob() {
  if (!S.activeJob?.job_id) return;
  const jid = S.activeJob.job_id;
  ["btnGlobalJobStop", "btnStopRom", "btnStopBios", "btnStopDeploy"].forEach((id) => {
    const b = $(id);
    if (b) b.disabled = true;
  });
  try {
    await api(`/api/jobs/${encodeURIComponent(jid)}/cancel`, { method: "POST" });
  } catch (e) {
    toast(e.message, "err");
  }
}

/** Poll `/api/jobs/<id>` until completion, tolerating temporary network drops on browser/server reload. */
async function attachToRunningJob(initialJob) {
  if (!initialJob?.job_id) return;
  if (S.activeJob && S.activeJob.job_id === initialJob.job_id) return;

  // Monotonic sequence token ensures an older polling loop exits cleanly if a new attach starts
  const seq = ++S._jobPollSeq;
  const elapsed0 = Number(initialJob.elapsed) || 0;
  S.activeJob = { ...initialJob, _localStartMs: performance.now() - elapsed0 * 1000 };

  setGlobalBusy(true);
  ["btnGlobalJobStop", "btnStopRom", "btnStopBios", "btnStopDeploy"].forEach((id) => {
    const b = $(id);
    if (b) b.disabled = false;
  });
  _paintJobUI(S.activeJob);

  if (S._jobTickTimer) clearInterval(S._jobTickTimer);
  S._jobTickTimer = setInterval(() => {
    if (S.activeJob && S._jobPollSeq === seq) _paintJobUI(S.activeJob);
  }, 300);

  let netErrs = 0;
  const MAX_NET_ERRS = 8;

  try {
    while (S._jobPollSeq === seq) {
      await new Promise((r) => setTimeout(r, netErrs > 0 ? 1500 : 400));
      if (S._jobPollSeq !== seq) return;
      let snap;
      try {
        snap = await api(`/api/jobs/${encodeURIComponent(initialJob.job_id)}`);
        netErrs = 0;
      } catch (err) {
        netErrs += 1;
        if (netErrs <= MAX_NET_ERRS) {
          _paintJobUI(S.activeJob, tf("reconnecting", { n: netErrs, max: MAX_NET_ERRS }));
          continue;
        }
        throw err;
      }

      if (S._jobPollSeq !== seq) return;
      const prevStart = S.activeJob._localStartMs;
      S.activeJob = { ...snap, _localStartMs: prevStart };
      _paintJobUI(S.activeJob);

      if (snap.status !== "running") {
        _applyCompletedJobToTab(snap);
        if (typeof loadMaintenanceStatus === "function") loadMaintenanceStatus();
        break;
      }
    }
  } catch (err) {
    toast(err.message, "err");
  } finally {
    if (S._jobPollSeq === seq) {
      if (S._jobTickTimer) { clearInterval(S._jobTickTimer); S._jobTickTimer = null; }
      const finishedKind = S.activeJob?.kind;
      S.activeJob = null;
      setGlobalBusy(false);
      setTimeout(() => {
        if (!S.activeJob) {
          _paintJobUI(null);
          if (finishedKind && typeof loadMaintenanceStatus === "function") loadMaintenanceStatus();
        }
      }, 650);
    }
  }
}

$("btnGlobalJobStop").addEventListener("click", stopActiveJob);
$("btnStopRom").addEventListener("click", stopActiveJob);
$("btnStopBios").addEventListener("click", stopActiveJob);
$("btnStopDeploy").addEventListener("click", stopActiveJob);
$("btnGlobalJobView").addEventListener("click", () => {
  const j = S.activeJob;
  if (!j) return;
  if (j.kind === "deploy") {
    switchTab("deploy");
    if (typeof selectDeployPreset === "function") selectDeployPreset(j.preset_id);
  } else {
    switchTab("projection");
    if (j.kind === "bios" && typeof selectBiosPreset === "function") selectBiosPreset(j.preset_id, true);
    else if (typeof selectRomPreset === "function") selectRomPreset(j.preset_id, true);
  }
  _paintJobUI(j);
});

/** Show the shared confirmation/alert modal and resolve a Promise with `true` (OK) or `false` (Cancel). */
function openConfirmModal({ title, meta = "", effects = [], bannerText = "", bannerType = "warn", dryNoteText = "", dryNoteType = "info", confirmLabel = "", danger = false, hideCancel = false }) {
  return new Promise((resolve) => {
    const t = T();
    const backdrop = $("rbConfirmBackdrop");
    $("rbConfirmTitle").textContent = title || "Confirm";

    const metaEl = $("rbConfirmMeta");
    if (meta) {
      metaEl.textContent = meta;
      metaEl.style.display = "block";
    } else {
      metaEl.style.display = "none";
    }

    const effEl = $("rbConfirmEffects");
    if (effects && effects.length) {
      effEl.innerHTML = effects.map((line) => `<li>${esc(line)}</li>`).join("");
      effEl.style.display = "block";
    } else {
      effEl.style.display = "none";
    }

    const banEl = $("rbConfirmBanner");
    if (bannerText) {
      banEl.textContent = bannerText;
      banEl.className = bannerType === "ok" ? "rb-modal-ok" : (bannerType === "info" ? "rb-modal-info" : "rb-modal-warn");
      banEl.style.display = "block";
    } else {
      banEl.style.display = "none";
    }

    const dryEl = $("rbConfirmDryNote");
    if (dryNoteText) {
      dryEl.textContent = dryNoteText;
      dryEl.className = dryNoteType === "ok" ? "rb-modal-ok" : "rb-modal-info";
      dryEl.style.display = "block";
    } else {
      dryEl.style.display = "none";
    }

    const okBtn = $("rbConfirmOk");
    const cancelBtn = $("rbConfirmCancel");
    cancelBtn.textContent = t.modalCancelBtn;
    cancelBtn.style.display = hideCancel ? "none" : "";
    okBtn.textContent = confirmLabel || "OK";
    okBtn.className = danger ? "btn-danger" : "btn-success";

    const close = (ans) => {
      backdrop.classList.remove("open");
      cancelBtn.style.display = "";
      okBtn.onclick = null;
      cancelBtn.onclick = null;
      backdrop.onclick = null;
      document.removeEventListener("keydown", onKey);
      resolve(ans);
    };
    const onKey = (e) => {
      if (e.key === "Escape") close(false);
    };

    okBtn.onclick = () => close(true);
    cancelBtn.onclick = () => close(false);
    backdrop.onclick = (e) => { if (e.target === backdrop) close(false); };
    document.addEventListener("keydown", onKey);
    backdrop.classList.add("open");
    (hideCancel ? okBtn : cancelBtn).focus();
  });
}

/** Display a structured troubleshooting dialog when ROM pre-flight hardlink verification fails (HTTP 422). */
function openHardlinkErrorModal(diagnostic, fallbackError = "") {
  const t = T();
  const d = diagnostic || {};
  const metaLines = [];
  if (d.master_dir) metaLines.push(`Master : ${d.master_dir}${d.master_dev != null ? ` (st_dev=${d.master_dev})` : ""}`);
  if (d.projections_dir) metaLines.push(`Projections : ${d.projections_dir}${d.projections_dev != null ? ` (st_dev=${d.projections_dev})` : ""}`);
  if (d.error || fallbackError) metaLines.push(`Error : ${d.error || fallbackError}`);

  return openConfirmModal({
    title: t.hlErrModalTitle,
    meta: metaLines.join("\n"),
    bannerText: t.hlErrModalBanner,
    bannerType: "warn",
    effects: [
      t.hlErrHintSameFs,
      t.hlErrHintSingleMount,
      t.hlErrHintPuid,
      t.hlErrHintAudit,
    ],
    confirmLabel: t.modalCloseBtn,
    danger: true,
    hideCancel: true,
  });
}

/** Launch an asynchronous ROM or BIOS dry-run/apply job and attach the live progress poller. */
async function startAndTrackProjection({ kind, presetId, applyMode, initialMsg, prefix }) {
  if (S.activeJob) {
    toast(T().jobAlreadyRunning, "err");
    return;
  }
  const reportEl = $(`${prefix}Report`);
  reportEl.textContent = initialMsg;
  const start = await api(
    `/api/presets/${encodeURIComponent(presetId)}/${applyMode ? "apply" : "dry-run"}?kind=${kind}&lang=${encodeURIComponent(S.lang)}&async=1`,
    { method: "POST" }
  );
  await attachToRunningJob(start);
}
