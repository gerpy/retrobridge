/* RetroBridge v0.9.0 — Utility Tools Tab (ROM Lists Exporter, Collection Builder & Importer) */
/* SPDX-License-Identifier: GPL-3.0-or-later — see LICENSE */
/* ==================== TAB TOOLS ==================== */

const TOOLS_IDB_NAME = "retrobridge_tools_db";
const TOOLS_IDB_STORE = "handles";
const TOOLS_IDB_KEY = "rom_lists_dir";
const CB_MAX_DEPTH = 4;

/**
 * Convert arbitrary text into a lowercase ASCII hyphen-separated filename token
 * matching backend tabs/tools.py::slugify_filename_part.
 */
function toolSlugify(text) {
  const ascii = String(text || "")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
  const slug = ascii.replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
  return slug || "unnamed";
}

/** Return True when the browser exposes `window.showDirectoryPicker` (HTTPS or localhost Chromium). */
function isFsaSupported() {
  return typeof window.showDirectoryPicker === "function" && window.isSecureContext;
}

/** Switch Tab 4 between the 3 utility tool panes and the 4 curation audit panes. */
function switchActiveTool(toolId) {
  const paneMap = {
    "rom-lists": "toolPaneRomLists",
    "collection-builder": "toolPaneColBuilder",
    "collection-importer": "toolPaneColImporter",
    "audit-coverage": "toolPaneAuditCoverage",
    "audit-arcade": "toolPaneAuditArcade",
    "audit-duplicates": "toolPaneAuditDuplicates",
    "audit-hygiene": "toolPaneAuditHygiene",
  };
  const tid = paneMap[toolId] ? toolId : "rom-lists";
  S.activeTool = tid;
  Object.entries(paneMap).forEach(([key, pid]) => {
    const el = $(pid);
    if (el) el.style.display = key === tid ? "block" : "none";
  });
  document.querySelectorAll("#tab-tools .sidebar-stack .list-item").forEach((el) => {
    el.classList.toggle("active", el.dataset.tool === tid);
  });
}

/* ---------- IndexedDB Persistence for FileSystemDirectoryHandle ---------- */
function _openToolsDb() {
  return new Promise((resolve, reject) => {
    if (!window.indexedDB) {
      reject(new Error("IndexedDB unavailable"));
      return;
    }
    const req = indexedDB.open(TOOLS_IDB_NAME, 1);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains(TOOLS_IDB_STORE)) {
        db.createObjectStore(TOOLS_IDB_STORE);
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error || new Error("IndexedDB open failed"));
  });
}

/** Load the previously chosen File System Access directory handle from browser IndexedDB. */
async function idbLoadDirHandle() {
  try {
    const db = await _openToolsDb();
    return await new Promise((resolve, reject) => {
      const tx = db.transaction(TOOLS_IDB_STORE, "readonly");
      const req = tx.objectStore(TOOLS_IDB_STORE).get(TOOLS_IDB_KEY);
      req.onsuccess = () => resolve(req.result || null);
      req.onerror = () => reject(req.error);
    });
  } catch (_e) {
    return null;
  }
}

/** Persist or clear the chosen File System Access directory handle in browser IndexedDB. */
async function idbSaveDirHandle(handle) {
  try {
    const db = await _openToolsDb();
    await new Promise((resolve, reject) => {
      const tx = db.transaction(TOOLS_IDB_STORE, "readwrite");
      const store = tx.objectStore(TOOLS_IDB_STORE);
      if (handle) store.put(handle, TOOLS_IDB_KEY);
      else store.delete(TOOLS_IDB_KEY);
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
    });
    return true;
  } catch (_e) {
    return false;
  }
}

/** Query current read/write permission state on a File System Access directory handle without prompting. */
async function queryDirPermission(handle) {
  if (!handle || typeof handle.queryPermission !== "function") return "none";
  try {
    return await handle.queryPermission({ mode: "readwrite" });
  } catch (_e) {
    return "prompt";
  }
}

/** Request read/write permission on a saved directory handle if not already granted. */
async function ensureDirWritePermission(handle) {
  if (!handle) return false;
  const cur = await queryDirPermission(handle);
  if (cur === "granted") {
    S.toolsDirPerm = "granted";
    return true;
  }
  if (typeof handle.requestPermission === "function") {
    const res = await handle.requestPermission({ mode: "readwrite" });
    S.toolsDirPerm = res;
    return res === "granted";
  }
  return false;
}

/* ---------- Translations ---------- */
function applyToolsTranslations() {
  const t = T();
  // Sidebar
  $("lblToolsSidebarTitle").textContent = t.toolsSidebarTitle;
  $("lblToolItemRomLists").textContent = t.toolRomListsItem;
  $("lblToolItemRomListsSub").textContent = t.toolRomListsItemSub;
  $("lblToolItemColBuilder").textContent = t.toolColBuilderItem;
  $("lblToolItemColBuilderSub").textContent = t.toolColBuilderItemSub;
  $("lblToolItemColImporter").textContent = t.toolColImporterItem;
  $("lblToolItemColImporterSub").textContent = t.toolColImporterItemSub;

  // Tool 1: ROM Lists Export
  $("lblToolRomListsTitle").textContent = t.toolRomListsTitle;
  $("lblToolRomListsBanner").textContent = t.toolRomListsBanner;
  $("lblToolRomListsHint").textContent = t.toolRomListsHint;
  $("lblToolStep1Hint").textContent = t.toolStep1Hint;
  $("lblToolStep2Hint").textContent = t.toolStep2Hint;
  $("btnToolSave").textContent = t.saveBtn;
  $("btnToolResetNames").textContent = t.toolResetNamesBtn;
  $("btnToolDownloadAll").textContent = t.toolDownloadAllBtn;
  $("lblToolDirPrefix").textContent = t.toolDirPrefix;
  $("btnToolPickDir").textContent = t.toolPickDirBtn;
  $("btnToolClearDir").textContent = t.toolClearDirBtn;
  $("lblToolFormatPrefix").textContent = t.toolFormatPrefix;
  $("btnToolFmtTxt").textContent = t.toolFmtTxtBtn;
  $("btnToolFmtTsv").textContent = t.toolFmtTsvBtn;
  $("lblToolAllDefaultNames").textContent = t.toolAllDefaultNames;
  $("lblToolEditorialMerge").textContent = t.toolEditorialMerge;
  $("lblToolEditorialHint").textContent = t.toolEditorialHint;
  $("lblToolWesternNames").textContent = t.toolWesternNames;
  $("lblToolStepPlats").textContent = t.stepATitle;
  $("btnToolModeInc").textContent = t.modeInc;
  $("btnToolModeExc").textContent = t.modeExc;
  $("btnToolPlatAll").textContent = t.checkAll;
  $("btnToolPlatNone").textContent = t.uncheckAll;
  $("lblToolStepExports").textContent = t.toolStepExports;
  $("lblToolExp1Title").textContent = t.toolExp1Title;
  $("lblToolExp1Desc").textContent = t.toolExp1Desc;
  $("lblToolExp2Title").textContent = t.toolExp2Title;
  $("lblToolExp2Desc").textContent = t.toolExp2Desc;
  $("lblToolColFilter").textContent = t.toolColFilterLbl;
  $("lblToolExp3Title").textContent = t.toolExp3Title;
  $("lblToolExp3Desc").textContent = t.toolExp3Desc;
  $("lblToolDiffColA").textContent = t.toolDiffColALbl;
  $("lblToolDiffColB").textContent = t.toolDiffColBLbl;
  $("lblToolSetAMinusB").textContent = t.toolSetAMinusBLbl;
  $("lblToolSetBMinusA").textContent = t.toolSetBMinusALbl;
  $("lblToolSetAAndB").textContent = t.toolSetAAndBLbl;
  $("lblToolSetAOrB").textContent = t.toolSetAOrBLbl;
  $("lblToolReportTitle").textContent = t.toolReportTitle;

  // Tool 2: RomM Collection Builder
  $("lblCbTitle").textContent = t.cbTitle;
  $("lblCbBanner").textContent = t.cbBanner;
  $("lblCbHint").textContent = t.cbHint;
  $("lblCbStepExprHint").textContent = t.cbStepExprHint;
  $("lblCbStepScopeHint").textContent = t.cbStepScopeHint;
  $("btnCbSave").textContent = t.saveBtn;
  $("btnCbPreview").textContent = t.cbPreviewBtn;
  $("btnCbCreate").textContent = t.cbCreateBtn;
  $("lblCbName").textContent = t.cbNameLbl;
  $("cbTargetName").placeholder = t.cbNamePlaceholder;
  $("lblCbDesc").textContent = t.cbDescLbl;
  $("cbTargetDesc").placeholder = t.cbDescPlaceholder;
  $("lblCbPublic").textContent = t.cbPublicLbl;
  $("lblCbStepExpr").textContent = t.cbStepExpr;
  $("lblCbQuickTemplates").textContent = t.cbQuickTemplates;
  $("lblCbStepScope").textContent = t.cbStepScope;
  $("lblCbArcadeMode").textContent = t.cbArcadeModeLbl;
  const arcSel = $("cbArcadeMode");
  arcSel.options[0].textContent = t.cbArcOptCanonical;
  arcSel.options[1].textContent = t.cbArcOptAll;
  arcSel.options[2].textContent = t.cbArcOptStrict;
  $("lblCbPlatSummary").textContent = t.cbPlatSummary;
  $("btnCbModeInc").textContent = t.modeInc;
  $("btnCbModeExc").textContent = t.modeExc;
  $("btnCbPlatAll").textContent = t.checkAll;
  $("btnCbPlatNone").textContent = t.uncheckAll;
  $("lblCbPreviewTitle").textContent = t.cbPreviewTitle;
  $("btnCbDownloadPreviewTxt").textContent = t.cbDownloadPreviewTxt;

  // Tool 3: Import List -> Collection
  $("lblImpTitle").textContent = t.impTitle;
  $("lblImpBanner").textContent = t.impBanner;
  $("lblImpHint").textContent = t.impHint;
  $("lblImpStepMatchHint").textContent = t.impStepMatchHint;
  $("btnImpSave").textContent = t.saveBtn;
  $("btnImpPreview").textContent = t.cbPreviewBtn;
  $("btnImpCreate").textContent = t.cbCreateBtn;
  $("lblImpName").textContent = t.cbNameLbl;
  $("impTargetName").placeholder = t.impNamePlaceholder;
  $("lblImpDesc").textContent = t.cbDescLbl;
  $("impTargetDesc").placeholder = t.impDescPlaceholder;
  $("lblImpPublic").textContent = t.cbPublicLbl;
  $("lblImpStepList").textContent = t.impStepList;
  $("btnImpLoadFile").textContent = t.impLoadFileBtn;
  $("btnImpClearList").textContent = t.toolClearDirBtn;
  $("lblImpFormatHint").textContent = t.impFormatHint;
  $("lblImpStepMatch").textContent = t.impStepMatch;
  $("lblImpHomonymMode").textContent = t.impHomonymModeLbl;
  const impSel = $("impHomonymMode");
  impSel.options[0].textContent = t.impOptExact;
  impSel.options[1].textContent = t.impOptAllArcade;
  $("lblImpPreviewTitle").textContent = t.impPreviewTitle;
  if (!$("toolReportPre").dataset.hasOutput) $("toolReportPre").textContent = t.toolReadyHint;
  if (!$("cbReportPre").dataset.hasOutput) $("cbReportPre").textContent = t.cbReadyHint;
  if (!$("impReportPre").dataset.hasOutput) $("impReportPre").textContent = t.impReadyHint;

  if (S.toolsConfig) {
    renderToolsDirBar();
    renderToolsCollections();
    renderToolsPlatforms();
    updateToolFormatUI();
    renderCbEditor();
    renderImpEditor();
  }
}

/* ---------- Tool 1: ROM Lists Rendering ---------- */
function getToolCollectionName(ref) {
  if (!ref) return "";
  const c = (S.state?.collections || []).find((x) => x.ref === ref);
  return c ? c.name : "";
}

/** Synchronize `.txt`/`.tsv` format toggle buttons and export placeholders. */
function updateToolFormatUI() {
  const t = T();
  const rl = S.toolsConfig?.rom_lists;
  const fmt = rl?.export_format === "tsv" ? "tsv" : "txt";
  $("toolExportFormat").querySelectorAll("button").forEach((b) =>
    b.classList.toggle("active", b.dataset.fmt === fmt)
  );
  const btnLbl = fmt === "tsv" ? t.toolDownloadTsvBtn : t.toolDownloadTxtBtn;
  [
    "btnToolExp1",
    "btnToolExp2",
    "btnToolSetAMinusB",
    "btnToolSetBMinusA",
    "btnToolSetAAndB",
    "btnToolSetAOrB",
  ].forEach((id) => {
    const el = $(id);
    if (el) el.textContent = btnLbl;
  });
  updateToolPlaceholders();
}

/** Refresh gray standardized default filename placeholders for all 6 ROM list exports. */
function updateToolPlaceholders() {
  const rl = S.toolsConfig?.rom_lists;
  if (!rl) return;
  const ext = rl.export_format === "tsv" ? "tsv" : "txt";
  $("toolFnAllRoms").placeholder = `romm-selected-platforms.${ext}`;

  const colName = getToolCollectionName(rl.collection_filter_ref);
  $("toolFnColRoms").placeholder = colName
    ? `romm-collection-${toolSlugify(colName)}.${ext}`
    : `romm-collection-roms.${ext}`;

  const nameA = getToolCollectionName(rl.diff_col_a_ref);
  const nameB = getToolCollectionName(rl.diff_col_b_ref);
  const slugA = nameA && nameB ? toolSlugify(nameA) : "a";
  const slugB = nameA && nameB ? toolSlugify(nameB) : "b";

  $("toolFnSetAMinusB").placeholder = `romm-diff-${slugA}-not-in-${slugB}.${ext}`;
  $("toolFnSetBMinusA").placeholder = `romm-diff-${slugB}-not-in-${slugA}.${ext}`;
  $("toolFnSetAAndB").placeholder = `romm-inter-${slugA}-and-${slugB}.${ext}`;
  $("toolFnSetAOrB").placeholder = `romm-union-${slugA}-or-${slugB}.${ext}`;
}

/** Render the output folder status bar (direct overwrite via FSA or standard browser download fallback). */
function renderToolsDirBar() {
  const t = T();
  const rl = S.toolsConfig?.rom_lists;
  const fsaOk = isFsaSupported();
  const nameEl = $("toolDirName");
  const badgeEl = $("toolDirBadge");
  const hintEl = $("toolDirHint");
  const btnPick = $("btnToolPickDir");
  const btnClear = $("btnToolClearDir");

  btnPick.disabled = !fsaOk;

  if (!fsaOk) {
    nameEl.textContent = t.toolDirNone;
    badgeEl.textContent = t.toolDirBadgeFallback;
    badgeEl.className = "pill pill-warn";
    hintEl.textContent = window.isSecureContext
      ? t.toolDirUnsupportedBrowser
      : t.toolDirNeedHttps;
    btnClear.style.display = "none";
    return;
  }

  if (S.toolsDirHandle) {
    nameEl.textContent = S.toolsDirHandle.name || rl?.local_dir_name || t.toolDirNone;
    if (S.toolsDirPerm === "granted") {
      badgeEl.textContent = t.toolDirBadgeReady;
      badgeEl.className = "pill pill-ok";
      hintEl.textContent = t.toolDirHintReady;
    } else {
      badgeEl.textContent = t.toolDirBadgePrompt;
      badgeEl.className = "pill pill-accent";
      hintEl.textContent = t.toolDirHintPrompt;
    }
    btnClear.style.display = "";
  } else {
    nameEl.textContent = rl?.local_dir_name ? `${rl.local_dir_name} (${t.toolDirReselect})` : t.toolDirNone;
    badgeEl.textContent = t.toolDirBadgeBrowser;
    badgeEl.className = "pill";
    hintEl.textContent = t.toolDirHintNone;
    btnClear.style.display = rl?.local_dir_name ? "" : "none";
  }
}

/** Render the Step 1 platform selector grid for the ROM List Exporter. */
function renderToolsPlatforms() {
  const rl = S.toolsConfig?.rom_lists;
  if (!rl) return;
  const allPlats = S.state?.platforms || [];
  const mode = rl.platforms.mode === "all_except" ? "all_except" : "include_only";
  const sel = new Set(rl.platforms.selected || []);

  $("toolPlatMode").querySelectorAll("button").forEach((b) =>
    b.classList.toggle("active", b.dataset.mode === mode)
  );

  const retained = allPlats.filter((p) => (mode === "all_except" ? !sel.has(p.slug) : sel.has(p.slug))).length;
  $("toolPlatCounter").textContent = tf("platformsCount", { n: retained });

  $("toolPlatGrid").innerHTML = allPlats
    .map((pl) => {
      const checked = sel.has(pl.slug);
      return `
        <label class="plat-item ${checked ? "checked" : ""}">
          <span class="plat-left">
            <input type="checkbox" data-tool-plat="${esc(pl.slug)}" ${checked ? "checked" : ""}>
            <span class="plat-name" title="${esc(pl.name)} (${esc(pl.slug)})">${esc(pl.slug)}</span>
          </span>
          <span class="plat-cnt">${pl.rom_count || 0}</span>
        </label>
      `;
    })
    .join("");

  $("toolPlatGrid").querySelectorAll("input[data-tool-plat]").forEach((cb) => {
    cb.addEventListener("change", () => {
      const slug = cb.dataset.toolPlat;
      const cur = new Set(S.toolsConfig.rom_lists.platforms.selected || []);
      if (cb.checked) cur.add(slug);
      else cur.delete(slug);
      S.toolsConfig.rom_lists.platforms.selected = [...cur].sort();
      renderToolsPlatforms();
    });
  });
}

/** Build `<option>` HTML tags for every RomM collection, preserving the selected reference. */
function buildCollectionOptionsHtml(selectedRef) {
  const t = T();
  const cols = S.state?.collections || [];
  const opts = [`<option value="">${esc(t.toolSelectCollectionOpt)}</option>`];
  for (const c of cols) {
    const tag = c.kind === "smart" ? t.smartTag : t.manualTag;
    const sel = c.ref === selectedRef ? " selected" : "";
    opts.push(`<option value="${esc(c.ref)}"${sel}>${esc(c.name)} (${tag} · ${c.rom_count || 0})</option>`);
  }
  return opts.join("");
}

/** Populate the single-collection and A/B set-operation dropdowns for Tool 1. */
function renderToolsCollections() {
  const rl = S.toolsConfig?.rom_lists;
  if (!rl) return;
  $("toolColFilter").innerHTML = buildCollectionOptionsHtml(rl.collection_filter_ref);
  $("toolDiffColA").innerHTML = buildCollectionOptionsHtml(rl.diff_col_a_ref);
  $("toolDiffColB").innerHTML = buildCollectionOptionsHtml(rl.diff_col_b_ref);
  updateToolPlaceholders();
}

/** Refresh all List Exporter UI controls from `S.toolsConfig.rom_lists`. */
function renderToolsEditor() {
  const rl = S.toolsConfig?.rom_lists;
  if (!rl) return;
  const fns = rl.custom_filenames || {};
  $("chkToolAllDefaultNames").checked = Boolean(rl.use_default_names_for_all);
  $("chkToolEditorialMerge").checked = Boolean(rl.editorial_merge_arcade);
  $("chkToolWesternNames").checked = rl.western_game_names !== undefined ? Boolean(rl.western_game_names) : true;
  $("toolFnAllRoms").value = fns.all_roms || "";
  $("toolFnColRoms").value = fns.collection_roms || "";
  $("toolFnSetAMinusB").value = fns.collection_a_minus_b || "";
  $("toolFnSetBMinusA").value = fns.collection_b_minus_a || "";
  $("toolFnSetAAndB").value = fns.collection_a_and_b || "";
  $("toolFnSetAOrB").value = fns.collection_a_or_b || "";

  renderToolsDirBar();
  renderToolsPlatforms();
  renderToolsCollections();
  updateToolFormatUI();
}

/* ---------- Tool 2: RomM Collection Builder Rendering & Hierarchical Tree ---------- */
function defaultCbExpr() {
  return {
    type: "group",
    op: "or",
    not: false,
    children: [{ type: "cond", op: "in", collection: "" }],
  };
}

/** Render the optional platform filter grid for the Set-Based Collection Builder. */
function renderCbPlatforms() {
  const cb = S.toolsConfig?.collection_builder;
  if (!cb) return;
  const allPlats = S.state?.platforms || [];
  const mode = cb.platforms.mode === "include_only" ? "include_only" : "all_except";
  const sel = new Set(cb.platforms.selected || []);

  $("cbPlatMode").querySelectorAll("button").forEach((b) =>
    b.classList.toggle("active", b.dataset.mode === mode)
  );

  const retained = allPlats.filter((p) => (mode === "all_except" ? !sel.has(p.slug) : sel.has(p.slug))).length;
  $("cbPlatCounter").textContent =
    retained === allPlats.length && allPlats.length > 0
      ? T().cbPlatAllLabel
      : tf("platformsCount", { n: retained });

  $("cbPlatGrid").innerHTML = allPlats
    .map((pl) => {
      const checked = sel.has(pl.slug);
      return `
        <label class="plat-item ${checked ? "checked" : ""}">
          <span class="plat-left">
            <input type="checkbox" data-cb-plat="${esc(pl.slug)}" ${checked ? "checked" : ""}>
            <span class="plat-name" title="${esc(pl.name)} (${esc(pl.slug)})">${esc(pl.slug)}</span>
          </span>
          <span class="plat-cnt">${pl.rom_count || 0}</span>
        </label>
      `;
    })
    .join("");

  $("cbPlatGrid").querySelectorAll("input[data-cb-plat]").forEach((cbEl) => {
    cbEl.addEventListener("change", () => {
      const slug = cbEl.dataset.cbPlat;
      const cur = new Set(S.toolsConfig.collection_builder.platforms.selected || []);
      if (cbEl.checked) cur.add(slug);
      else cur.delete(slug);
      S.toolsConfig.collection_builder.platforms.selected = [...cur].sort();
      renderCbPlatforms();
    });
  });
}

/** Recursively format a nested AND/OR/NOT expression AST node into a readable algebraic formula. */
function formatCbFormulaNode(node, isRoot = true) {
  if (!node) return "";
  if (node.type === "cond") {
    if (!node.collection) return "";
    const name = getToolCollectionName(node.collection) || node.collection;
    return node.op === "not_in" ? `¬(${name})` : name;
  }
  const parts = (node.children || []).map((ch) => formatCbFormulaNode(ch, false)).filter(Boolean);
  if (!parts.length) return "";
  const sep = node.op === "and" ? " ∩ " : " ∪ ";
  const joined = parts.join(sep);
  if (node.not) return `¬(${joined})`;
  if (parts.length > 1 && !isRoot) return `(${joined})`;
  return joined;
}

/** Update the live set-algebra formula preview bar in Tool 2. */
function updateCbFormulaBar() {
  const expr = S.toolsConfig?.collection_builder?.expr;
  const formula = formatCbFormulaNode(expr, true);
  $("cbFormulaBar").textContent = formula ? `${T().cbFormulaPrefix} ${formula}` : T().cbFormulaEmpty;
}

/** Resolve a nested expression AST node by its child-index path array. */
function getCbNodeAtPath(root, pathArr) {
  let cur = root;
  for (const idx of pathArr) {
    if (!cur || !Array.isArray(cur.children) || idx < 0 || idx >= cur.children.length) return null;
    cur = cur.children[idx];
  }
  return cur;
}

/** Recursively render HTML for a nested AND/OR/NOT collection group or condition leaf. */
function renderCbExprNodeHtml(node, pathArr, depth) {
  const t = T();
  const pathStr = pathArr.join(".");
  if (node.type === "cond") {
    return `
      <div class="cb-cond-row" data-cb-path="${pathStr}">
        <select data-cb-cond-op="${pathStr}">
          <option value="in"${node.op !== "not_in" ? " selected" : ""}>${esc(t.cbCondIn)}</option>
          <option value="not_in"${node.op === "not_in" ? " selected" : ""}>${esc(t.cbCondNotIn)}</option>
        </select>
        <select data-cb-cond-col="${pathStr}">
          ${buildCollectionOptionsHtml(node.collection || "")}
        </select>
        <button type="button" class="btn-danger btn-sm" data-cb-del="${pathStr}" title="${esc(t.deleteBtn)}">×</button>
      </div>
    `;
  }

  const isRoot = depth === 0;
  const childrenHtml = (node.children || [])
    .map((ch, idx) => renderCbExprNodeHtml(ch, [...pathArr, idx], depth + 1))
    .join("");
  const canNest = depth < CB_MAX_DEPTH;

  return `
    <div class="cb-expr-group ${node.not ? "is-neg" : ""}" data-cb-path="${pathStr}">
      <div class="cb-group-head">
        <div class="cb-group-left">
          <div class="seg">
            <button type="button" class="${node.op === "and" ? "active" : ""}" data-cb-grp-op="${pathStr}" data-op="and">${esc(t.cbOpAnd)}</button>
            <button type="button" class="${node.op !== "and" ? "active" : ""}" data-cb-grp-op="${pathStr}" data-op="or">${esc(t.cbOpOr)}</button>
          </div>
          ${!isRoot ? `
            <label class="check-line" style="margin-left:4px;">
              <input type="checkbox" data-cb-grp-not="${pathStr}" ${node.not ? "checked" : ""}>
              <span>${esc(t.cbGroupNot)}</span>
            </label>
          ` : ""}
        </div>
        <div class="btn-row">
          <button type="button" class="btn-soft btn-sm" data-cb-add-cond="${pathStr}">${esc(t.cbAddCondBtn)}</button>
          ${canNest ? `<button type="button" class="btn-soft btn-sm" data-cb-add-grp="${pathStr}">${esc(t.cbAddGroupBtn)}</button>` : ""}
          ${!isRoot ? `<button type="button" class="btn-danger btn-sm" data-cb-del="${pathStr}" title="${esc(t.deleteBtn)}">×</button>` : ""}
        </div>
      </div>
      <div class="cb-group-children">
        ${childrenHtml || `<div class="hint">${esc(t.cbGroupEmptyHint)}</div>`}
      </div>
    </div>
  `;
}

/** Render the interactive Collection Builder expression tree and bind all edit/add/remove listeners. */
function renderCbExprTree() {
  const cb = S.toolsConfig?.collection_builder;
  if (!cb) return;
  if (!cb.expr || cb.expr.type !== "group") cb.expr = defaultCbExpr();
  const root = cb.expr;
  const container = $("cbExprContainer");
  container.innerHTML = renderCbExprNodeHtml(root, [], 0);

  const parsePath = (s) => (s === "" ? [] : s.split(".").map(Number));

  container.querySelectorAll("[data-cb-grp-op]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = getCbNodeAtPath(root, parsePath(btn.dataset.cbGrpOp));
      if (!target) return;
      target.op = btn.dataset.op === "and" ? "and" : "or";
      renderCbExprTree();
    });
  });

  container.querySelectorAll("[data-cb-grp-not]").forEach((chk) => {
    chk.addEventListener("change", () => {
      const target = getCbNodeAtPath(root, parsePath(chk.dataset.cbGrpNot));
      if (!target) return;
      target.not = chk.checked;
      renderCbExprTree();
    });
  });

  container.querySelectorAll("[data-cb-add-cond]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = getCbNodeAtPath(root, parsePath(btn.dataset.cbAddCond));
      if (!target || !Array.isArray(target.children)) return;
      target.children.push({ type: "cond", op: "in", collection: "" });
      renderCbExprTree();
    });
  });

  container.querySelectorAll("[data-cb-add-grp]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = getCbNodeAtPath(root, parsePath(btn.dataset.cbAddGrp));
      if (!target || !Array.isArray(target.children)) return;
      target.children.push({
        type: "group",
        op: target.op === "and" ? "or" : "and",
        not: false,
        children: [{ type: "cond", op: "in", collection: "" }],
      });
      renderCbExprTree();
    });
  });

  container.querySelectorAll("[data-cb-cond-op]").forEach((sel) => {
    sel.addEventListener("change", () => {
      const target = getCbNodeAtPath(root, parsePath(sel.dataset.cbCondOp));
      if (!target) return;
      target.op = sel.value === "not_in" ? "not_in" : "in";
      updateCbFormulaBar();
    });
  });

  container.querySelectorAll("[data-cb-cond-col]").forEach((sel) => {
    sel.addEventListener("change", () => {
      const target = getCbNodeAtPath(root, parsePath(sel.dataset.cbCondCol));
      if (!target) return;
      target.collection = sel.value;
      updateCbFormulaBar();
    });
  });

  container.querySelectorAll("[data-cb-del]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const p = parsePath(btn.dataset.cbDel);
      if (!p.length) return;
      const idx = p.pop();
      const parent = getCbNodeAtPath(root, p);
      if (!parent || !Array.isArray(parent.children)) return;
      parent.children.splice(idx, 1);
      if (p.length === 0 && parent.children.length === 0) {
        parent.children.push({ type: "cond", op: "in", collection: "" });
      }
      renderCbExprTree();
    });
  });

  updateCbFormulaBar();
}

/** Populate all Set-Based Collection Builder form controls from `S.toolsConfig.collection_builder`. */
function renderCbEditor() {
  const cb = S.toolsConfig?.collection_builder;
  if (!cb) return;
  $("cbTargetName").value = cb.target_name || "";
  $("cbTargetDesc").value = cb.target_description || "";
  $("cbIsPublic").checked = Boolean(cb.is_public);
  $("cbArcadeMode").value = cb.arcade_mode || "editorial_canonical";
  renderCbPlatforms();
  renderCbExprTree();
}

/* ---------- Tool 3: Collection Importer Rendering ---------- */
function renderImpEditor() {
  const imp = S.toolsConfig?.collection_importer;
  if (!imp) return;
  $("impTargetName").value = imp.target_name || "";
  $("impTargetDesc").value = imp.target_description || "";
  $("impIsPublic").checked = Boolean(imp.is_public);
  $("impHomonymMode").value = imp.homonym_mode || "exact";
}

/* ---------- State Bootstrapping ---------- */
async function initToolsFromState(keepSelection = false) {
  const srvCfg = S.state?.tools_config || {};
  const srvRl = srvCfg.rom_lists || {};
  const srvCb = srvCfg.collection_builder || {};
  const srvImp = srvCfg.collection_importer || {};

  if (!keepSelection || !S.toolsConfig) {
    const allSlugs = (S.state?.platforms || []).map((p) => p.slug);
    const configured = Boolean(srvRl.configured);
    const srvFns = srvRl.custom_filenames || {};
    S.toolsConfig = {
      schema_version: 3,
      rom_lists: {
        configured,
        platforms: {
          mode: srvRl.platforms?.mode === "all_except" ? "all_except" : "include_only",
          selected: configured ? [...(srvRl.platforms?.selected || [])] : allSlugs,
        },
        export_format: srvRl.export_format === "tsv" ? "tsv" : "txt",
        editorial_merge_arcade: srvRl.editorial_merge_arcade !== undefined ? Boolean(srvRl.editorial_merge_arcade) : true,
        western_game_names: srvRl.western_game_names !== undefined ? Boolean(srvRl.western_game_names) : true,
        collection_filter_ref: srvRl.collection_filter_ref || "",
        diff_col_a_ref: srvRl.diff_col_a_ref || "",
        diff_col_b_ref: srvRl.diff_col_b_ref || "",
        use_default_names_for_all: srvRl.use_default_names_for_all !== undefined ? Boolean(srvRl.use_default_names_for_all) : true,
        custom_filenames: {
          all_roms: srvFns.all_roms || "",
          collection_roms: srvFns.collection_roms || "",
          collection_a_minus_b: srvFns.collection_a_minus_b || "",
          collection_b_minus_a: srvFns.collection_b_minus_a || "",
          collection_a_and_b: srvFns.collection_a_and_b || "",
          collection_a_or_b: srvFns.collection_a_or_b || "",
        },
        local_dir_name: srvRl.local_dir_name || "",
      },
      collection_builder: {
        configured: Boolean(srvCb.configured),
        target_name: srvCb.target_name || "",
        target_description: srvCb.target_description || "",
        is_public: Boolean(srvCb.is_public),
        platforms: {
          mode: srvCb.platforms?.mode === "include_only" ? "include_only" : "all_except",
          selected: [...(srvCb.platforms?.selected || [])],
        },
        arcade_mode: srvCb.arcade_mode || "editorial_canonical",
        expr: srvCb.expr ? JSON.parse(JSON.stringify(srvCb.expr)) : defaultCbExpr(),
      },
      collection_importer: {
        configured: Boolean(srvImp.configured),
        target_name: srvImp.target_name || "",
        target_description: srvImp.target_description || "",
        is_public: Boolean(srvImp.is_public),
        homonym_mode: srvImp.homonym_mode || "exact",
      },
    };
  }

  if (!S.toolsDirHandle && isFsaSupported()) {
    const savedHandle = await idbLoadDirHandle();
    if (savedHandle) {
      S.toolsDirHandle = savedHandle;
      S.toolsDirPerm = await queryDirPermission(savedHandle);
    }
  }

  switchActiveTool(S.activeTool);
  renderToolsEditor();
  renderCbEditor();
  renderImpEditor();
}

/** Collect Tool 1 (List Exporter) settings into a backend API payload. */
function collectToolsPayload(action = null) {
  const rl = S.toolsConfig.rom_lists;
  rl.use_default_names_for_all = $("chkToolAllDefaultNames").checked;
  rl.editorial_merge_arcade = $("chkToolEditorialMerge").checked;
  rl.western_game_names = $("chkToolWesternNames").checked;
  rl.collection_filter_ref = $("toolColFilter").value;
  rl.diff_col_a_ref = $("toolDiffColA").value;
  rl.diff_col_b_ref = $("toolDiffColB").value;
  rl.custom_filenames = {
    all_roms: $("toolFnAllRoms").value.trim(),
    collection_roms: $("toolFnColRoms").value.trim(),
    collection_a_minus_b: $("toolFnSetAMinusB").value.trim(),
    collection_b_minus_a: $("toolFnSetBMinusA").value.trim(),
    collection_a_and_b: $("toolFnSetAAndB").value.trim(),
    collection_a_or_b: $("toolFnSetAOrB").value.trim(),
  };
  if (S.toolsDirHandle?.name) {
    rl.local_dir_name = S.toolsDirHandle.name;
  }
  return action ? { ...rl, action } : { schema_version: 3, rom_lists: rl };
}

/** Collect Tool 2 (Collection Builder) settings and expression AST into an API payload. */
function collectCbPayload() {
  const cb = S.toolsConfig.collection_builder;
  cb.target_name = $("cbTargetName").value.trim();
  cb.target_description = $("cbTargetDesc").value.trim();
  cb.is_public = $("cbIsPublic").checked;
  cb.arcade_mode = $("cbArcadeMode").value;
  return {
    ...cb,
    western_game_names: $("chkToolWesternNames") ? $("chkToolWesternNames").checked : true,
  };
}

/** Collect Tool 3 (Collection Importer) settings and optional raw list text into an API payload. */
function collectImpPayload(includeListText = true) {
  const imp = S.toolsConfig.collection_importer;
  imp.target_name = $("impTargetName").value.trim();
  imp.target_description = $("impTargetDesc").value.trim();
  imp.is_public = $("impIsPublic").checked;
  imp.homonym_mode = $("impHomonymMode").value;
  const out = {
    ...imp,
    western_game_names: $("chkToolWesternNames") ? $("chkToolWesternNames").checked : true,
  };
  if (includeListText) {
    out.list_text = $("impListText").value;
  }
  return out;
}

/* ---------- Browser File Writing & Tool 1 Exports ---------- */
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

/** Overwrite exported text files directly inside the user's chosen local folder via File System Access API. */
async function writeFilesToDirHandle(dirHandle, files) {
  for (const f of files) {
    const fh = await dirHandle.getFileHandle(f.filename, { create: true });
    const writable = await fh.createWritable();
    await writable.write(f.content);
    await writable.close();
  }
}

/** Disable or re-enable all List Export buttons during an active export request. */
function setToolExportButtonsBusy(busy) {
  [
    "btnToolExp1",
    "btnToolExp2",
    "btnToolSetAMinusB",
    "btnToolSetBMinusA",
    "btnToolSetAAndB",
    "btnToolSetAOrB",
    "btnToolDownloadAll",
    "btnToolSave",
  ].forEach((id) => {
    const el = $(id);
    if (el) el.disabled = Boolean(busy);
  });
}

/** Execute a single or batch ROM list export (writing locally via FSA or downloading `.txt`/`.tsv`/`.zip`). */
async function runToolExport(action) {
  const t = T();
  const payload = collectToolsPayload(action);
  const reportEl = $("toolReportPre");
  reportEl.dataset.hasOutput = "1";
  setToolExportButtonsBusy(true);

  try {
    let canWriteDir = false;
    if (S.toolsDirHandle && isFsaSupported()) {
      canWriteDir = await ensureDirWritePermission(S.toolsDirHandle);
      renderToolsDirBar();
      if (!canWriteDir) {
        toast(t.toolDirPermDenied, "err");
        return;
      }
    }

    if (action === "all" && !canWriteDir) {
      reportEl.textContent = t.toolExporting;
      const res = await fetch("/api/tools/rom-lists/export-zip", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.error || `HTTP ${res.status}`);
      }
      const blob = await res.blob();
      triggerBrowserDownload(blob, "romm-lists-export.zip");
      reportEl.textContent = `${t.toolZipDownloaded}: romm-lists-export.zip`;
      toast(t.toolExportSuccess, "ok");
      return;
    }

    reportEl.textContent = t.toolExporting;
    const data = await api("/api/tools/rom-lists/export", {
      method: "POST",
      body: JSON.stringify(payload),
    });

    const files = data.files || [];
    if (!files.length) {
      throw new Error(t.toolNoFilesGenerated);
    }

    const mime = data.export_format === "tsv"
      ? "text/tab-separated-values;charset=utf-8"
      : "text/plain;charset=utf-8";

    if (canWriteDir) {
      await writeFilesToDirHandle(S.toolsDirHandle, files);
    } else {
      for (const f of files) {
        const blob = new Blob([f.content], { type: mime });
        triggerBrowserDownload(blob, f.filename);
      }
    }

    const lines = [];
    const destLabel = canWriteDir
      ? tf("toolDestFolder", { dir: S.toolsDirHandle.name })
      : t.toolDestBrowser;
    const modeLabel = data.editorial_merge_arcade ? t.toolModeEditorialShort : t.toolModeRawShort;
    const fmtLabel = (data.export_format || "txt").toUpperCase();
    lines.push(`${destLabel} · ${fmtLabel} · ${modeLabel}`);
    for (const f of files) {
      lines.push(`  [OK] ${f.filename} (${f.row_count} ${t.toolRowsUnit})`);
    }
    for (const sk of data.skipped || []) {
      lines.push(`  [SKIP] ${sk.key}: ${sk.reason}`);
    }
    for (const w of data.warnings || []) {
      lines.push(`  [WARN] ${w}`);
    }
    reportEl.textContent = lines.join("\n");
    toast(tf("toolExportDoneToast", { n: files.length }), "ok");
  } catch (err) {
    if (err && err.name === "AbortError") {
      return;
    }
    reportEl.textContent = `ERROR: ${err.message}`;
    toast(err.message, "err");
  } finally {
    setToolExportButtonsBusy(false);
  }
}

/* ---------- Tool 2 Actions: Preview & Strictly Additive Create ---------- */
function setCbButtonsBusy(busy) {
  ["btnCbSave", "btnCbPreview", "btnCbCreate"].forEach((id) => {
    const el = $(id);
    if (el) el.disabled = Boolean(busy);
  });
}

/** Render platform count pills, preview text, and preview download link for Tool 2. */
function renderCbPreviewReport(data) {
  const t = T();
  S.lastCbPreview = data;
  $("btnCbDownloadPreviewTxt").style.display = data && data.txt_content ? "" : "none";

  const pillsEl = $("cbPlatPills");
  const pcounts = data.platform_counts || {};
  pillsEl.innerHTML = Object.entries(pcounts)
    .map(([plat, cnt]) => `<span class="pill">${esc(plat)}: <strong>${cnt}</strong></span>`)
    .join("");

  const lines = [];
  lines.push(`${t.cbFormulaPrefix} ${data.formula}`);
  lines.push(`${t.cbMatchedCountLbl} ${data.total_roms} ${t.toolRowsUnit}`);
  if (data.name_exists) {
    lines.push(`[WARN] ${tf("cbNameExistsWarn", { name: data.target_name })}`);
  }
  for (const w of data.warnings || []) {
    lines.push(`[WARN] ${w}`);
  }
  lines.push("");
  for (const row of data.preview_rows || []) {
    const loc = row.subfolder ? `${row.platform}/${row.subfolder}` : row.platform;
    lines.push(`[${loc}] ${row.rom} | ${row.game}`);
  }
  if (data.truncated) {
    lines.push(`... (+${data.total_roms - (data.preview_rows || []).length} ${t.toolRowsUnit})`);
  }
  $("cbReportPre").dataset.hasOutput = "1";
  $("cbReportPre").textContent = lines.join("\n");
}

/** Run a read-only dry-run preview of the Collection Builder set expression against RomM. */
async function runCbPreview() {
  const t = T();
  setCbButtonsBusy(true);
  $("cbReportPre").dataset.hasOutput = "1";
  $("cbReportPre").textContent = t.toolExporting;
  $("cbPlatPills").innerHTML = "";
  try {
    const data = await api("/api/tools/collection-builder/preview", {
      method: "POST",
      body: JSON.stringify(collectCbPayload()),
    });
    renderCbPreviewReport(data);
    toast(tf("cbPreviewDoneToast", { n: data.total_roms }), "ok");
    return data;
  } catch (err) {
    $("cbReportPre").textContent = `ERROR: ${err.message}`;
    toast(err.message, "err");
    return null;
  } finally {
    setCbButtonsBusy(false);
  }
}

/** Confirm and create a brand-new manual collection in RomM from the Collection Builder expression. */
async function runCbCreate() {
  const t = T();
  const payload = collectCbPayload();
  if (!payload.target_name) {
    toast(t.cbErrMissingName, "err");
    $("cbTargetName").focus();
    return;
  }

  const prev = await runCbPreview();
  if (!prev) return;
  if (prev.name_exists) {
    toast(tf("cbNameExistsWarn", { name: prev.target_name }), "err");
    return;
  }
  if (prev.total_roms === 0) {
    toast(t.cbErrZeroRoms, "err");
    return;
  }

  const ok = await openConfirmModal({
    title: t.cbConfirmTitle,
    meta: `${prev.target_name} · ${prev.total_roms} ${t.toolRowsUnit}`,
    effects: [
      `${t.cbFormulaPrefix} ${prev.formula}`,
      t.cbConfirmSafeNote,
      tf("cbConfirmAddNote", { n: prev.total_roms, name: prev.target_name }),
    ],
    bannerText: t.cbConfirmBanner,
    bannerType: "info",
    confirmLabel: t.cbCreateBtn,
    danger: false,
  });
  if (!ok) return;

  setCbButtonsBusy(true);
  try {
    const res = await api("/api/tools/collection-builder/create", {
      method: "POST",
      body: JSON.stringify(collectCbPayload()),
    });
    const msg = tf("cbCreatedSuccess", {
      name: res.name,
      id: res.collection_id,
      n: res.added_count,
    });
    $("cbReportPre").textContent = `[OK] ${msg}\n${t.cbFormulaPrefix} ${res.formula}`;
    toast(msg, "ok");
    await loadState(true);
  } catch (err) {
    $("cbReportPre").textContent = `ERROR: ${err.message}`;
    toast(err.message, "err");
  } finally {
    setCbButtonsBusy(false);
  }
}

/* ---------- Tool 3 Actions: Import List Preview & Create ---------- */
function setImpButtonsBusy(busy) {
  ["btnImpSave", "btnImpPreview", "btnImpCreate"].forEach((id) => {
    const el = $(id);
    if (el) el.disabled = Boolean(busy);
  });
}

/** Render matched/unmatched verification summary pills and preview lines for Tool 3. */
function renderImpPreviewReport(data) {
  const t = T();
  const pillsEl = $("impPlatPills");
  const pcounts = data.platform_counts || {};
  pillsEl.innerHTML = Object.entries(pcounts)
    .map(([plat, cnt]) => `<span class="pill">${esc(plat)}: <strong>${cnt}</strong></span>`)
    .join("");

  const lines = [];
  lines.push(
    tf("impSummaryLine", {
      parsed: data.parsed_lines,
      matched: data.matched_count,
      noplat: (data.missing_platform || []).length,
      missing: (data.not_found || []).length,
      ambig: (data.ambiguous || []).length,
      dups: data.duplicate_lines || 0,
    })
  );
  if (data.name_exists) {
    lines.push(`[WARN] ${tf("cbNameExistsWarn", { name: data.target_name })}`);
  }
  for (const w of data.warnings || []) {
    lines.push(`[WARN] ${w}`);
  }

  if ((data.missing_platform || []).length) {
    lines.push(`\n--- ${t.impSecMissingPlat} (${data.missing_platform.length}) ---`);
    for (const mp of data.missing_platform.slice(0, 100)) {
      lines.push(`  L${mp.line_no}: ${mp.rom_name}`);
    }
    if (data.missing_platform.length > 100) lines.push(`  ... (+${data.missing_platform.length - 100})`);
  }

  if ((data.not_found || []).length) {
    lines.push(`\n--- ${t.impSecNotFound} (${data.not_found.length}) ---`);
    for (const nf of data.not_found.slice(0, 100)) {
      lines.push(`  L${nf.line_no}: ${nf.rom_name}`);
    }
    if (data.not_found.length > 100) lines.push(`  ... (+${data.not_found.length - 100})`);
  }

  if ((data.ambiguous || []).length) {
    lines.push(`\n--- ${t.impSecAmbiguous} (${data.ambiguous.length}) ---`);
    for (const am of data.ambiguous.slice(0, 100)) {
      lines.push(`  L${am.line_no}: ${am.rom_name} -> [${am.candidates.join(", ")}]`);
    }
    if (data.ambiguous.length > 100) lines.push(`  ... (+${data.ambiguous.length - 100})`);
  }

  if ((data.preview_rows || []).length) {
    lines.push(`\n--- ${t.impSecMatched} (${data.matched_count}) ---`);
    for (const row of data.preview_rows) {
      const loc = row.subfolder ? `${row.platform}/${row.subfolder}` : row.platform;
      lines.push(`[${loc}] ${row.rom} | ${row.game}`);
    }
    if (data.truncated) {
      lines.push(`... (+${data.matched_count - data.preview_rows.length} ${t.toolRowsUnit})`);
    }
  }
  $("impReportPre").dataset.hasOutput = "1";
  $("impReportPre").textContent = lines.join("\n");
}

/** Verify every `[platform] filename` line in Tool 3 against live RomM ROMs (zero ghost entries). */
async function runImpPreview() {
  const t = T();
  const payload = collectImpPayload(true);
  if (!String(payload.list_text || "").trim()) {
    toast(t.impErrEmptyList, "err");
    $("impListText").focus();
    return null;
  }
  setImpButtonsBusy(true);
  $("impReportPre").dataset.hasOutput = "1";
  $("impReportPre").textContent = t.toolExporting;
  $("impPlatPills").innerHTML = "";
  try {
    const data = await api("/api/tools/collection-importer/preview", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    renderImpPreviewReport(data);
    toast(tf("impPreviewDoneToast", { m: data.matched_count, n: data.parsed_lines }), "ok");
    return data;
  } catch (err) {
    $("impReportPre").textContent = `ERROR: ${err.message}`;
    toast(err.message, "err");
    return null;
  } finally {
    setImpButtonsBusy(false);
  }
}

/** Confirm and create a brand-new manual collection in RomM from verified Tool 3 import lines. */
async function runImpCreate() {
  const t = T();
  const payload = collectImpPayload(true);
  if (!payload.target_name) {
    toast(t.cbErrMissingName, "err");
    $("impTargetName").focus();
    return;
  }
  if (!String(payload.list_text || "").trim()) {
    toast(t.impErrEmptyList, "err");
    $("impListText").focus();
    return;
  }

  const prev = await runImpPreview();
  if (!prev) return;
  if (prev.name_exists) {
    toast(tf("cbNameExistsWarn", { name: prev.target_name }), "err");
    return;
  }
  if (prev.matched_count === 0) {
    toast(t.impErrZeroMatched, "err");
    return;
  }

  const skippedCount =
    (prev.missing_platform || []).length +
    (prev.not_found || []).length +
    (prev.ambiguous || []).length;
  const effects = [
    t.cbConfirmSafeNote,
    tf("cbConfirmAddNote", { n: prev.matched_count, name: prev.target_name }),
  ];
  if (skippedCount > 0) {
    effects.push(
      tf("impConfirmSkippedNote", {
        noplat: (prev.missing_platform || []).length,
        missing: (prev.not_found || []).length,
        ambig: (prev.ambiguous || []).length,
      })
    );
  }

  const ok = await openConfirmModal({
    title: t.impConfirmTitle,
    meta: `${prev.target_name} · ${prev.matched_count} ${t.toolRowsUnit}`,
    effects,
    bannerText: t.cbConfirmBanner,
    bannerType: skippedCount > 0 ? "warn" : "info",
    confirmLabel: t.cbCreateBtn,
    danger: false,
  });
  if (!ok) return;

  setImpButtonsBusy(true);
  try {
    const res = await api("/api/tools/collection-importer/create", {
      method: "POST",
      body: JSON.stringify(collectImpPayload(true)),
    });
    const msg = tf("cbCreatedSuccess", {
      name: res.name,
      id: res.collection_id,
      n: res.added_count,
    });
    $("impReportPre").textContent = `[OK] ${msg}`;
    toast(msg, "ok");
    await loadState(true);
  } catch (err) {
    $("impReportPre").textContent = `ERROR: ${err.message}`;
    toast(err.message, "err");
  } finally {
    setImpButtonsBusy(false);
  }
}

/* ---------- Event Wiring ---------- */
document.querySelectorAll("#tab-tools .sidebar-stack .list-item").forEach((el) => {
  el.addEventListener("click", () => switchActiveTool(el.dataset.tool));
});

// Tool 1 events
$("toolExportFormat").querySelectorAll("button").forEach((b) => {
  b.addEventListener("click", () => {
    if (!S.toolsConfig) return;
    S.toolsConfig.rom_lists.export_format = b.dataset.fmt === "tsv" ? "tsv" : "txt";
    updateToolFormatUI();
  });
});

$("toolPlatMode").querySelectorAll("button").forEach((b) => {
  b.addEventListener("click", () => {
    if (!S.toolsConfig) return;
    S.toolsConfig.rom_lists.platforms.mode = b.dataset.mode;
    renderToolsPlatforms();
  });
});

$("btnToolPlatAll").addEventListener("click", () => {
  if (!S.toolsConfig) return;
  S.toolsConfig.rom_lists.platforms.selected = (S.state?.platforms || []).map((p) => p.slug);
  renderToolsPlatforms();
});

$("btnToolPlatNone").addEventListener("click", () => {
  if (!S.toolsConfig) return;
  S.toolsConfig.rom_lists.platforms.selected = [];
  renderToolsPlatforms();
});

["toolColFilter", "toolDiffColA", "toolDiffColB"].forEach((id) => {
  $(id).addEventListener("change", () => {
    if (!S.toolsConfig) return;
    S.toolsConfig.rom_lists.collection_filter_ref = $("toolColFilter").value;
    S.toolsConfig.rom_lists.diff_col_a_ref = $("toolDiffColA").value;
    S.toolsConfig.rom_lists.diff_col_b_ref = $("toolDiffColB").value;
    updateToolPlaceholders();
  });
});

$("btnToolPickDir").addEventListener("click", async () => {
  const t = T();
  if (!isFsaSupported()) {
    toast(window.isSecureContext ? t.toolDirUnsupportedBrowser : t.toolDirNeedHttps, "err");
    return;
  }
  try {
    const handle = await window.showDirectoryPicker({ mode: "readwrite" });
    S.toolsDirHandle = handle;
    S.toolsDirPerm = await queryDirPermission(handle);
    if (S.toolsConfig?.rom_lists) {
      S.toolsConfig.rom_lists.local_dir_name = handle.name || "";
    }
    await idbSaveDirHandle(handle);
    renderToolsDirBar();
    toast(tf("toolDirSelectedToast", { dir: handle.name }), "ok");
  } catch (err) {
    if (err && err.name === "AbortError") return;
    toast(err.message, "err");
  }
});

$("btnToolClearDir").addEventListener("click", async () => {
  S.toolsDirHandle = null;
  S.toolsDirPerm = "none";
  if (S.toolsConfig?.rom_lists) {
    S.toolsConfig.rom_lists.local_dir_name = "";
  }
  await idbSaveDirHandle(null);
  renderToolsDirBar();
  toast(T().toolDirClearedToast, "ok");
});

$("btnToolResetNames").addEventListener("click", () => {
  [
    "toolFnAllRoms",
    "toolFnColRoms",
    "toolFnSetAMinusB",
    "toolFnSetBMinusA",
    "toolFnSetAAndB",
    "toolFnSetAOrB",
  ].forEach((id) => {
    $(id).value = "";
  });
  if (S.toolsConfig?.rom_lists) {
    S.toolsConfig.rom_lists.custom_filenames = {
      all_roms: "",
      collection_roms: "",
      collection_a_minus_b: "",
      collection_b_minus_a: "",
      collection_a_and_b: "",
      collection_a_or_b: "",
    };
  }
  updateToolPlaceholders();
  toast(T().toolNamesResetToast, "ok");
});

$("btnToolSave").addEventListener("click", async () => {
  const t = T();
  try {
    const body = collectToolsPayload(null);
    const res = await api("/api/tools/config", {
      method: "POST",
      body: JSON.stringify(body),
    });
    S.toolsConfig = res.tools_config;
    if (isFsaSupported()) {
      await idbSaveDirHandle(S.toolsDirHandle || null);
    }
    renderToolsEditor();
    toast(t.toolSavedToast, "ok");
  } catch (err) {
    toast(err.message, "err");
  }
});

$("btnToolExp1").addEventListener("click", () => runToolExport("all_roms"));
$("btnToolExp2").addEventListener("click", () => runToolExport("collection_roms"));
$("btnToolSetAMinusB").addEventListener("click", () => runToolExport("collection_a_minus_b"));
$("btnToolSetBMinusA").addEventListener("click", () => runToolExport("collection_b_minus_a"));
$("btnToolSetAAndB").addEventListener("click", () => runToolExport("collection_a_and_b"));
$("btnToolSetAOrB").addEventListener("click", () => runToolExport("collection_a_or_b"));
$("btnToolDownloadAll").addEventListener("click", () => runToolExport("all"));

// Tool 2 events
$("cbPlatMode").querySelectorAll("button").forEach((b) => {
  b.addEventListener("click", () => {
    if (!S.toolsConfig) return;
    S.toolsConfig.collection_builder.platforms.mode = b.dataset.mode;
    renderCbPlatforms();
  });
});

$("btnCbPlatAll").addEventListener("click", () => {
  if (!S.toolsConfig) return;
  S.toolsConfig.collection_builder.platforms.selected = (S.state?.platforms || []).map((p) => p.slug);
  renderCbPlatforms();
});

$("btnCbPlatNone").addEventListener("click", () => {
  if (!S.toolsConfig) return;
  S.toolsConfig.collection_builder.platforms.selected = [];
  renderCbPlatforms();
});

document.querySelectorAll("[data-cb-tmpl]").forEach((btn) => {
  btn.addEventListener("click", () => {
    if (!S.toolsConfig) return;
    const cols = S.state?.collections || [];
    const c0 = cols[0]?.ref || "";
    const c1 = cols[1]?.ref || "";
    const c2 = cols[2]?.ref || "";
    const tmpl = btn.dataset.cbTmpl;
    if (tmpl === "union") {
      S.toolsConfig.collection_builder.expr = {
        type: "group",
        op: "or",
        not: false,
        children: [
          { type: "cond", op: "in", collection: c0 },
          { type: "cond", op: "in", collection: c1 },
        ],
      };
    } else if (tmpl === "inter") {
      S.toolsConfig.collection_builder.expr = {
        type: "group",
        op: "and",
        not: false,
        children: [
          { type: "cond", op: "in", collection: c0 },
          { type: "cond", op: "in", collection: c1 },
        ],
      };
    } else if (tmpl === "diff") {
      S.toolsConfig.collection_builder.expr = {
        type: "group",
        op: "and",
        not: false,
        children: [
          { type: "cond", op: "in", collection: c0 },
          { type: "cond", op: "not_in", collection: c1 },
        ],
      };
    } else if (tmpl === "union_diff") {
      S.toolsConfig.collection_builder.expr = {
        type: "group",
        op: "and",
        not: false,
        children: [
          {
            type: "group",
            op: "or",
            not: false,
            children: [
              { type: "cond", op: "in", collection: c0 },
              { type: "cond", op: "in", collection: c1 },
            ],
          },
          { type: "cond", op: "not_in", collection: c2 },
        ],
      };
    }
    renderCbExprTree();
  });
});

$("btnCbSave").addEventListener("click", async () => {
  try {
    const cb = collectCbPayload();
    const res = await api("/api/tools/config", {
      method: "POST",
      body: JSON.stringify({ schema_version: 3, collection_builder: cb }),
    });
    S.toolsConfig = res.tools_config;
    renderCbEditor();
    toast(T().toolSavedToast, "ok");
  } catch (err) {
    toast(err.message, "err");
  }
});

$("btnCbPreview").addEventListener("click", () => runCbPreview());
$("btnCbCreate").addEventListener("click", () => runCbCreate());

$("btnCbDownloadPreviewTxt").addEventListener("click", () => {
  if (!S.lastCbPreview?.txt_content) return;
  const blob = new Blob([S.lastCbPreview.txt_content], { type: "text/plain;charset=utf-8" });
  triggerBrowserDownload(blob, S.lastCbPreview.txt_filename || "romm-collection-preview.txt");
});

// Tool 3 events
$("btnImpLoadFile").addEventListener("click", () => {
  $("impFileInput").value = "";
  $("impFileInput").click();
});

$("impFileInput").addEventListener("change", async () => {
  const file = $("impFileInput").files?.[0];
  if (!file) return;
  try {
    const text = await file.text();
    $("impListText").value = text;
    const badge = $("impFileNameBadge");
    badge.textContent = file.name;
    badge.style.display = "";
    toast(tf("impFileLoadedToast", { name: file.name }), "ok");
  } catch (err) {
    toast(err.message, "err");
  }
});

$("btnImpClearList").addEventListener("click", () => {
  $("impListText").value = "";
  $("impFileNameBadge").style.display = "none";
  $("impPlatPills").innerHTML = "";
  delete $("impReportPre").dataset.hasOutput;
  $("impReportPre").textContent = T().impReadyHint;
});

$("btnImpSave").addEventListener("click", async () => {
  try {
    const imp = collectImpPayload(false);
    const res = await api("/api/tools/config", {
      method: "POST",
      body: JSON.stringify({ schema_version: 3, collection_importer: imp }),
    });
    S.toolsConfig = res.tools_config;
    renderImpEditor();
    toast(T().toolSavedToast, "ok");
  } catch (err) {
    toast(err.message, "err");
  }
});

$("btnImpPreview").addEventListener("click", () => runImpPreview());
$("btnImpCreate").addEventListener("click", () => runImpCreate());
