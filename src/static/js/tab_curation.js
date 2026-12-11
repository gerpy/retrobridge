/* RetroBridge v0.9.0 — Curation Audits UI (Platform Filters, Clear Arcade A/B, Unified Duplicates, Hygiene) */
/* SPDX-License-Identifier: GPL-3.0-or-later — see LICENSE */
/* ==================== TAB TOOLS : CURATION AUDITS ==================== */

const CURATION_PANELS = {
  coverage: {
    endpoint: "/api/tools/curation/coverage",
    scopeSelectId: null,
    gridId: "curCovCatGrid",
    colBarId: "curCovColBar",
    colNameId: "curCovColName",
    badgeId: "curCovMetaBadge",
    preId: "curCovReportPre",
    runBtnId: "btnCurCovRun",
    expBtnId: "btnCurCovExport",
    createBtnId: "btnCurCovCreateCol",
    buildBody: () => ({
      platforms: S.curationCovPlats,
      editorial_arcade: $("chkCurCovEditorial").checked,
    }),
  },
  arcade: {
    endpoint: "/api/tools/curation/arcade",
    scopeSelectId: null,
    gridId: "curArcCatGrid",
    colBarId: "curArcColBar",
    colNameId: "curArcColName",
    badgeId: "curArcMetaBadge",
    preId: "curArcReportPre",
    runBtnId: "btnCurArcRun",
    expBtnId: "btnCurArcExport",
    createBtnId: "btnCurArcCreateCol",
    buildBody: () => ({
      sources_a: [...(S.curationArcSourcesA || [])],
      sources_b: [...(S.curationArcSourcesB || [])],
    }),
  },
  duplicates: {
    endpoint: "/api/tools/curation/duplicates",
    scopeSelectId: "curDupColScope",
    gridId: "curDupCatGrid",
    colBarId: "curDupColBar",
    colNameId: "curDupColName",
    badgeId: "curDupMetaBadge",
    preId: "curDupReportPre",
    runBtnId: "btnCurDupRun",
    expBtnId: "btnCurDupExport",
    createBtnId: "btnCurDupCreateCol",
    buildBody: () => ({
      collection_ref: $("curDupColScope").value,
      platforms: S.curationDupPlats,
      strip_editions: $("chkCurDupStripEditions").checked,
      detect_patch_pairs: $("chkCurDupPatchPairs").checked,
      compare_arcade_vs_console: $("chkCurDupArcadeVsConsole").checked,
    }),
  },
  hygiene: {
    endpoint: "/api/tools/curation/hygiene",
    scopeSelectId: "curHygColScope",
    gridId: "curHygCatGrid",
    colBarId: "curHygColBar",
    colNameId: "curHygColName",
    badgeId: "curHygMetaBadge",
    preId: "curHygReportPre",
    runBtnId: "btnCurHygRun",
    expBtnId: "btnCurHygExport",
    createBtnId: "btnCurHygCreateCol",
    buildBody: () => ({
      collection_ref: $("curHygColScope").value,
      platforms: S.curationHygPlats,
    }),
  },
};

// Reusable platform filter descriptors shared by Coverage, Duplicates, and Hygiene
const CURATION_PLAT_FILTERS = [
  {
    stateKey: "curationCovPlats",
    modeId: "curCovPlatMode",
    counterId: "curCovPlatCounter",
    gridId: "curCovPlatGrid",
    btnAllId: "btnCurCovPlatAll",
    btnNoneId: "btnCurCovPlatNone",
  },
  {
    stateKey: "curationDupPlats",
    modeId: "curDupPlatMode",
    counterId: "curDupPlatCounter",
    gridId: "curDupPlatGrid",
    btnAllId: "btnCurDupPlatAll",
    btnNoneId: "btnCurDupPlatNone",
  },
  {
    stateKey: "curationHygPlats",
    modeId: "curHygPlatMode",
    counterId: "curHygPlatCounter",
    gridId: "curHygPlatGrid",
    btnAllId: "btnCurHygPlatAll",
    btnNoneId: "btnCurHygPlatNone",
  },
];

/** Return the localized title for a curation audit category card. */
function getCurationCategoryLabel(catKey) {
  const t = T();
  const map = {
    no_collection: t.curCatNoColl,
    no_projection: t.curCatNoProj,
    ghost_romm: t.curCatGhosts,
    unindexed_disk: t.curCatUnindexed,
    a_minus_b: t.curCatAMinusB,
    b_minus_a: t.curCatBMinusA,
    a_and_b: t.curCatAAndB,
    probable_renames: t.curCatRenames,
    subfolder_mismatch: t.curCatSubMismatch,
    bios_and_zip_health: t.curCatBiosZip,
    intra_lang_region: t.curCatIntraLangReg,
    intra_patch_hack: t.curCatIntraPatchHack,
    arcade_internal: t.curCatArcInternal,
    cross_platform: t.curCatCrossDups,
    pal_home_consoles: t.curCatPalHome,
    multidisc_health: t.curCatMultidisc,
    unidentified_romm: t.curCatUnidentified,
  };
  return map[catKey] || catKey;
}

/** Return the localized subtitle/description for a curation audit category card. */
function getCurationCategoryDesc(catKey) {
  const t = T();
  const map = {
    no_collection: t.curCatNoCollDesc,
    no_projection: t.curCatNoProjDesc,
    ghost_romm: t.curCatGhostsDesc,
    unindexed_disk: t.curCatUnindexedDesc,
    a_minus_b: t.curCatAMinusBDesc,
    b_minus_a: t.curCatBMinusADesc,
    a_and_b: t.curCatAAndBDesc,
    probable_renames: t.curCatRenamesDesc,
    subfolder_mismatch: t.curCatSubMismatchDesc,
    bios_and_zip_health: t.curCatBiosZipDesc,
    intra_lang_region: t.curCatIntraLangRegDesc,
    intra_patch_hack: t.curCatIntraPatchHackDesc,
    arcade_internal: t.curCatArcInternalDesc,
    cross_platform: t.curCatCrossDupsDesc,
    pal_home_consoles: t.curCatPalHomeDesc,
    multidisc_health: t.curCatMultidiscDesc,
    unidentified_romm: t.curCatUnidentifiedDesc,
  };
  return map[catKey] || "";
}

/* ---------- Scope Dropdowns, Platform Filter Grids & Modular Arcade Picker ---------- */
function renderCurationScopeSelects() {
  const emptyLbl = T().curScopeAllOpt;
  Object.values(CURATION_PANELS).forEach((cfg) => {
    if (!cfg.scopeSelectId) return;
    const sel = $(cfg.scopeSelectId);
    if (!sel) return;
    sel.innerHTML = buildCollectionOptionsHtml(sel.value || "", emptyLbl);
  });
}

/** Render the shared include/exclude platform checkbox grid for a curation audit panel. */
function renderCurationPlatFilter(desc) {
  renderPlatformFilterGrid({
    modeId: desc.modeId, counterId: desc.counterId, gridId: desc.gridId,
    platCfg: S[desc.stateKey], defaultMode: "all_except", showAllLabel: true,
    onChange: () => renderCurationPlatFilter(desc),
  });
}

/** Refresh platform filter grids across Coverage, Duplicates, and Hygiene audit panels. */
function renderAllCurationPlatFilters() {
  CURATION_PLAT_FILTERS.forEach((d) => renderCurationPlatFilter(d));
}

/** Apply a one-click Set A vs Set B arcade folder preset (`fba_vs_fbneo` or `mame_vs_all`). */
function applyArcadeParityPreset(presetKey) {
  const allSrc = S.state?.arcade_sources || [];
  if (presetKey === "fba_fbn") {
    S.curationArcSourcesA = new Set(allSrc.filter((s) => s.platform_slug === "fba").map((s) => s.id));
    S.curationArcSourcesB = new Set(
      allSrc.filter((s) => ["fbneo", "neogeomvs", "neogeoaes"].includes(s.platform_slug)).map((s) => s.id)
    );
  } else if (presetKey === "mame_vs_all") {
    S.curationArcSourcesA = new Set(
      allSrc.filter((s) => ["mame", "mame-advmame"].includes(s.platform_slug)).map((s) => s.id)
    );
    S.curationArcSourcesB = new Set(
      allSrc.filter((s) => ["fbneo", "fba", "neogeomvs", "neogeoaes"].includes(s.platform_slug)).map((s) => s.id)
    );
  } else if (presetKey === "swap") {
    const tmp = S.curationArcSourcesA;
    S.curationArcSourcesA = S.curationArcSourcesB || new Set();
    S.curationArcSourcesB = tmp || new Set();
  }
  renderCurationArcadeGroups();
}

/** Render the dual Set A / Set B discovered arcade subfolder checklists and quick-toggle bars. */
function renderCurationArcadeGroups() {
  const t = T();
  const allSrc = S.state?.arcade_sources || [];
  if (!S.curationArcSourcesA || !S.curationArcSourcesB) {
    S.curationArcSourcesA = new Set(allSrc.filter((s) => s.platform_slug === "fba").map((s) => s.id));
    S.curationArcSourcesB = new Set(
      allSrc.filter((s) => ["fbneo", "neogeomvs", "neogeoaes"].includes(s.platform_slug)).map((s) => s.id)
    );
  }

  const families = [...new Set(allSrc.map((s) => s.platform_slug))];

  const renderGroup = (side, setRef, quickId, listId, countId) => {
    const validIds = new Set(allSrc.map((s) => s.id));
    [...setRef].forEach((id) => {
      if (!validIds.has(id)) setRef.delete(id);
    });
    $(countId).textContent = tf("curArcSourcesCount", { n: setRef.size });

    const quickEl = $(quickId);
    const qBtns = families.map(
      (fam) => `<button type="button" class="btn-sm" data-cur-arc-fam="${esc(side)}|${esc(fam)}">${esc(fam)}</button>`
    );
    qBtns.push(`<button type="button" class="btn-sm" data-cur-arc-fam="${esc(side)}|__all__">${esc(t.checkAll)}</button>`);
    qBtns.push(`<button type="button" class="btn-sm" data-cur-arc-fam="${esc(side)}|__none__">${esc(t.uncheckAll)}</button>`);
    quickEl.innerHTML = qBtns.join("");

    quickEl.querySelectorAll("[data-cur-arc-fam]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const [, fam] = btn.dataset.curArcFam.split("|");
        if (fam === "__all__") {
          allSrc.forEach((s) => setRef.add(s.id));
        } else if (fam === "__none__") {
          setRef.clear();
        } else {
          const famIds = allSrc.filter((s) => s.platform_slug === fam).map((s) => s.id);
          const allChecked = famIds.length > 0 && famIds.every((id) => setRef.has(id));
          famIds.forEach((id) => {
            if (allChecked) setRef.delete(id);
            else setRef.add(id);
          });
        }
        renderCurationArcadeGroups();
      });
    });

    const listEl = $(listId);
    if (!allSrc.length) {
      listEl.innerHTML = `<div class="hint">${esc(t.curArcNoSources)}</div>`;
      return;
    }
    listEl.innerHTML = allSrc
      .map((s) => {
        const checked = setRef.has(s.id);
        const shortName = s.subdir ? `${s.platform_slug}/${s.subdir}` : s.platform_slug;
        return `
          <label class="cur-arc-src-item ${checked ? "checked" : ""}" title="${esc(s.id)}">
            <span class="cur-arc-src-left">
              <input type="checkbox" data-cur-arc-src="${esc(side)}|${esc(s.id)}" ${checked ? "checked" : ""}>
              <span class="cur-arc-src-name">${esc(shortName)}</span>
            </span>
            <span class="plat-cnt">${s.file_count || 0}</span>
          </label>
        `;
      })
      .join("");

    listEl.querySelectorAll("[data-cur-arc-src]").forEach((cb) => {
      cb.addEventListener("change", () => {
        const sid = cb.dataset.curArcSrc.split("|").slice(1).join("|");
        if (cb.checked) setRef.add(sid);
        else setRef.delete(sid);
        renderCurationArcadeGroups();
      });
    });
  };

  renderGroup("A", S.curationArcSourcesA, "curArcQuickA", "curArcSourcesA", "curArcCountA");
  renderGroup("B", S.curationArcSourcesB, "curArcQuickB", "curArcSourcesB", "curArcCountB");
}

/** Populate curation collection selectors, platform grids, and arcade source groups from global state. */
function initCurationFromState(keepSelection = false) {
  renderCurationScopeSelects();
  if (!keepSelection) {
    S.curationArcSourcesA = null;
    S.curationArcSourcesB = null;
  }
  renderCurationArcadeGroups();
  renderAllCurationPlatFilters();
}

/* ---------- Translations ---------- */
/** Apply localized labels, hints, and idle placeholders to all 4 curation audit panels. */
function applyCurationTranslations() {
  const t = T();
  bindTextPairs([
    ["lblCurationSidebarTitle", t.curationSidebarTitle],
    ["lblToolItemCoverage", t.curCovItem], ["lblToolItemCoverageSub", t.curCovItemSub],
    ["lblToolItemArcade", t.curArcItem], ["lblToolItemArcadeSub", t.curArcItemSub],
    ["lblToolItemDuplicates", t.curDupItem], ["lblToolItemDuplicatesSub", t.curDupItemSub],
    ["lblToolItemHygiene", t.curHygItem], ["lblToolItemHygieneSub", t.curHygItemSub],
    // Coverage
    ["lblCurCovTitle", t.curCovItem], ["btnCurCovRun", t.curRunBtn], ["btnCurCovExport", t.curExportTxtBtn],
    ["btnCurCovCreateCol", t.cbCreateBtn], ["lblCurCovBanner", t.curCovBanner], ["lblCurCovHint", t.curCovHint],
    ["lblCurCovStep1", t.curCovStep1], ["lblCurCovStep1Hint", t.curCovStep1Hint], ["lblCurCovEditorial", t.curCovEditorial],
    ["lblCurCovPlatSummary", t.cbPlatSummary], ["btnCurCovModeInc", t.modeInc], ["btnCurCovModeExc", t.modeExc],
    ["btnCurCovPlatAll", t.checkAll], ["btnCurCovPlatNone", t.uncheckAll], ["lblCurCovColName", t.curColNameLbl], ["lblCurCovReportTitle", t.curReportTitle],
    // Arcade Parity
    ["lblCurArcTitle", t.curArcItem], ["btnCurArcRun", t.curRunBtn], ["btnCurArcExport", t.curExportTxtBtn],
    ["btnCurArcCreateCol", t.cbCreateBtn], ["lblCurArcBanner", t.curArcBanner], ["lblCurArcHint", t.curArcHint],
    ["lblCurArcNote", t.curArcNote], ["lblCurArcPresets", t.curArcPresetsLbl], ["btnCurArcPresetFbaFbn", t.curArcPresetFbaFbn],
    ["btnCurArcPresetMame", t.curArcPresetMame], ["btnCurArcSwap", t.curArcSwapBtn], ["lblCurArcStepGroups", t.curArcStepGroups],
    ["lblCurArcStepGroupsHint", t.curArcStepGroupsHint], ["lblCurArcGroupA", t.curArcGroupA], ["lblCurArcGroupB", t.curArcGroupB],
    ["lblCurArcColName", t.curColNameLbl], ["lblCurArcReportTitle", t.curArcReportTitle],
    // Unified Duplicates
    ["lblCurDupTitle", t.curDupItem], ["btnCurDupRun", t.curRunBtn], ["btnCurDupExport", t.curExportTxtBtn],
    ["btnCurDupCreateCol", t.cbCreateBtn], ["lblCurDupBanner", t.curDupBanner], ["lblCurDupHint", t.curDupHint],
    ["lblCurDupLimitNote", t.curDupLimitNote], ["lblCurDupScope", t.curScopeLbl], ["lblCurDupStepOpts", t.curDupStepOpts],
    ["lblCurDupStepOptsHint", t.curDupStepOptsHint], ["lblCurDupStripEditions", t.curDupStripEditions],
    ["lblCurDupPatchPairs", t.curDupPatchPairs], ["lblCurDupArcadeVsConsole", t.curDupArcadeVsConsole],
    ["lblCurDupPlatSummary", t.cbPlatSummary], ["btnCurDupModeInc", t.modeInc], ["btnCurDupModeExc", t.modeExc],
    ["btnCurDupPlatAll", t.checkAll], ["btnCurDupPlatNone", t.uncheckAll], ["lblCurDupColName", t.curColNameLbl], ["lblCurDupReportTitle", t.curDupReportTitle],
    // Catalog Hygiene
    ["lblCurHygTitle", t.curHygItem], ["btnCurHygRun", t.curRunBtn], ["btnCurHygExport", t.curExportTxtBtn],
    ["btnCurHygCreateCol", t.cbCreateBtn], ["lblCurHygBanner", t.curHygBanner], ["lblCurHygHint", t.curHygHint],
    ["lblCurHygNote", t.curHygNote], ["lblCurHygStep1", t.curHygStep1], ["lblCurHygStep1Hint", t.curHygStep1Hint],
    ["lblCurHygScope", t.curScopeLbl], ["lblCurHygPlatSummary", t.cbPlatSummary], ["btnCurHygModeInc", t.modeInc],
    ["btnCurHygModeExc", t.modeExc], ["btnCurHygPlatAll", t.checkAll], ["btnCurHygPlatNone", t.uncheckAll],
    ["lblCurHygColName", t.curColNameLbl], ["lblCurHygReportTitle", t.curHygReportTitle],
  ]);

  bindPlaceholderPairs([
    ["curCovColName", t.curCovColPh], ["curArcColName", t.curArcColPh],
    ["curDupColName", t.curDupColPh], ["curHygColName", t.curHygColPh],
  ]);

  if (!S.curationData.coverage) $("curCovReportPre").textContent = t.curCovReadyHint;
  if (!S.curationData.arcade) $("curArcReportPre").textContent = t.curArcReadyHint;
  if (!S.curationData.duplicates) $("curDupReportPre").textContent = t.curDupReadyHint;
  if (!S.curationData.hygiene) $("curHygReportPre").textContent = t.curHygReadyHint;

  if (S.state) {
    renderCurationScopeSelects();
    renderCurationArcadeGroups();
    renderAllCurationPlatFilters();
  }
  Object.keys(CURATION_PANELS).forEach((k) => {
    if (S.curationData[k]) renderCurationPanel(k);
  });
}

/* ---------- Audit Result Rendering & Actions ---------- */
function getActiveCurationCat(toolKey) {
  const data = S.curationData[toolKey];
  if (!data || !Array.isArray(data.categories) || !data.categories.length) return null;
  const wanted = S.curationSelectedCat[toolKey];
  return data.categories.find((c) => c.key === wanted) || data.categories[0];
}

/** Format the plain-text preview block shown for the currently selected curation audit category. */
function _formatCurationPreviewText(toolKey, data, active) {
  const t = T();
  const headerBits = [getCurationCategoryLabel(active.key), `${active.count}`];
  if (active.total_size) headerBits.push(active.total_size);
  const lines = [`=== ${headerBits.join(" · ")} ===`];
  if (data.scope_collection) lines.push(`${t.curScopedLinePrefix} ${data.scope_collection}`);
  if (toolKey === "coverage" && Array.isArray(data.projected_presets)) {
    lines.push(data.projected_presets.length ? `${t.curProjPresetsLbl} ${data.projected_presets.join(", ")}` : t.curNoProjPresets);
  }
  if (toolKey === "arcade" && data.counts) {
    const lblA = (data.labels_a || []).join(", ") || t.curArcNoneSelected;
    const lblB = (data.labels_b || []).join(", ") || t.curArcNoneSelected;
    lines.push(`${t.curArcGroupA} (${data.counts.group_a || 0} ${t.toolRowsUnit}) : ${lblA}`);
    lines.push(`${t.curArcGroupB} (${data.counts.group_b || 0} ${t.toolRowsUnit}) : ${lblB}`);
  }
  for (const w of data.warnings || []) lines.push(`[WARN] ${w}`);
  lines.push("");
  if (active.lines && active.lines.length) {
    lines.push(...active.lines);
    if (active.truncated) lines.push(`... (+${active.total_lines - active.lines.length} ${t.curMoreLines})`);
  } else {
    lines.push(t.curEmptyCategory);
  }
  return lines.join("\n");
}

/** Render category summary cards, selected detail report, and RomM audit collection controls. */
function renderCurationPanel(toolKey, keepInputValue = false) {
  const t = T();
  const cfg = CURATION_PANELS[toolKey];
  const data = S.curationData[toolKey];
  if (!cfg || !data) return;

  const cats = data.categories || [];
  const active = getActiveCurationCat(toolKey);
  if (active) S.curationSelectedCat[toolKey] = active.key;

  const gridEl = $(cfg.gridId);
  gridEl.innerHTML = cats
    .map((c) => {
      const isAct = active && c.key === active.key;
      const badgeCls = c.count === 0 ? "pill pill-ok" : "pill pill-accent";
      const countText = typeof c.cluster_count === "number" && c.count > 0 ? tf("curClustersCount", { g: c.cluster_count, n: c.count }) : String(c.count);
      const sizeHtml = c.total_size ? `<span class="cur-cat-size">${esc(c.total_size)}</span>` : "";
      return `
        <button type="button" class="cur-cat-card ${isAct ? "active" : ""}" data-cur-tool="${esc(toolKey)}" data-cur-cat="${esc(c.key)}">
          <span class="cur-cat-top">
            <span class="cur-cat-label">${esc(getCurationCategoryLabel(c.key))}</span>
            <span class="${badgeCls}">${esc(countText)}</span>
          </span>
          <span class="cur-cat-sub"><span>${esc(getCurationCategoryDesc(c.key))}</span>${sizeHtml}</span>
        </button>`;
    })
    .join("");
  gridEl.querySelectorAll(".cur-cat-card").forEach((btn) => {
    btn.addEventListener("click", () => { S.curationSelectedCat[toolKey] = btn.dataset.curCat; renderCurationPanel(toolKey, false); });
  });
  if (!active) return;

  // Reveal collection name bar & status badge only once results exist (avoids stray empty pills)
  const colBarEl = $(cfg.colBarId);
  if (colBarEl) colBarEl.style.display = "grid";
  const colInput = $(cfg.colNameId);
  if (!keepInputValue) colInput.value = active.default_collection_name || "";
  colInput.disabled = !active.can_create_collection;
  $(cfg.expBtnId).disabled = !(active.txt_content && active.txt_content.trim());
  $(cfg.createBtnId).disabled = !active.can_create_collection;

  const badgeEl = $(cfg.badgeId);
  badgeEl.style.display = "inline-flex";
  if (active.can_create_collection) {
    badgeEl.textContent = tf("curActionableBadge", { n: active.rom_ids.length });
    badgeEl.className = "pill pill-accent";
  } else {
    badgeEl.textContent = active.count === 0 ? t.curZeroBadge : t.curTxtOnlyBadge;
    badgeEl.className = active.count === 0 ? "pill pill-ok" : "pill";
  }
  $(cfg.preId).textContent = _formatCurationPreviewText(toolKey, data, active);
}

/** Execute the selected read-only curation audit against the backend and display results. */
async function runCurationAudit(toolKey) {
  const t = T();
  const cfg = CURATION_PANELS[toolKey];
  if (!cfg) return;
  $(cfg.runBtnId).disabled = true;
  $(cfg.expBtnId).disabled = true;
  $(cfg.createBtnId).disabled = true;
  $(cfg.preId).textContent = t.curRunning;

  try {
    const data = await api(cfg.endpoint, {
      method: "POST",
      body: JSON.stringify(cfg.buildBody()),
    });
    S.curationData[toolKey] = data;
    const cats = data.categories || [];
    if (!S.curationSelectedCat[toolKey] || !cats.some((c) => c.key === S.curationSelectedCat[toolKey])) {
      const firstHit = cats.find((c) => c.count > 0) || cats[0];
      S.curationSelectedCat[toolKey] = firstHit ? firstHit.key : "";
    }
    renderCurationPanel(toolKey, false);
    toast(t.curDoneToast, "ok");
  } catch (err) {
    $(cfg.preId).textContent = `ERROR: ${err.message}`;
    toast(err.message, "err");
  } finally {
    $(cfg.runBtnId).disabled = false;
  }
}

/** Download the currently selected curation audit category as a UTF-8 `.txt` list. */
function exportCurationTxt(toolKey) {
  const active = getActiveCurationCat(toolKey);
  if (!active || !active.txt_content) return;
  const blob = new Blob([active.txt_content], { type: "text/plain;charset=utf-8" });
  triggerBrowserDownload(blob, active.default_filename || `audit-${toolKey}.txt`);
  toast(tf("toolExportDoneToast", { n: 1 }), "ok");
}

/** Create a brand-new RomM manual collection from the verified ROMs in the selected audit category. */
async function createCurationCollection(toolKey) {
  const t = T();
  const cfg = CURATION_PANELS[toolKey];
  const active = getActiveCurationCat(toolKey);
  if (!cfg || !active || !active.can_create_collection) return;

  const targetName = $(cfg.colNameId).value.trim();
  if (!targetName) {
    toast(t.cbErrMissingName, "err");
    $(cfg.colNameId).focus();
    return;
  }

  const ok = await openConfirmModal({
    title: t.cbConfirmTitle,
    meta: `${targetName} · ${active.rom_ids.length} ${t.toolRowsUnit}`,
    effects: [
      `${getCurationCategoryLabel(active.key)}`,
      t.cbConfirmSafeNote,
      tf("cbConfirmAddNote", { n: active.rom_ids.length, name: targetName }),
    ],
    bannerText: t.cbConfirmBanner,
    bannerType: "info",
    confirmLabel: t.cbCreateBtn,
    danger: false,
  });
  if (!ok) return;

  $(cfg.createBtnId).disabled = true;
  try {
    const res = await api("/api/tools/curation/create-collection", {
      method: "POST",
      body: JSON.stringify({
        target_name: targetName,
        rom_ids: active.rom_ids,
      }),
    });
    const msg = tf("cbCreatedSuccess", {
      name: res.name,
      id: res.collection_id,
      n: res.added_count,
    });
    toast(msg, "ok");
    await loadState(true);
  } catch (err) {
    toast(err.message, "err");
  } finally {
    $(cfg.createBtnId).disabled = !active.can_create_collection;
  }
}

/* ---------- Event Wiring ---------- */
Object.entries(CURATION_PANELS).forEach(([toolKey, cfg]) => {
  $(cfg.runBtnId).addEventListener("click", () => runCurationAudit(toolKey));
  $(cfg.expBtnId).addEventListener("click", () => exportCurationTxt(toolKey));
  $(cfg.createBtnId).addEventListener("click", () => createCurationCollection(toolKey));
});

$("btnCurArcPresetFbaFbn").addEventListener("click", () => applyArcadeParityPreset("fba_fbn"));
$("btnCurArcPresetMame").addEventListener("click", () => applyArcadeParityPreset("mame_vs_all"));
$("btnCurArcSwap").addEventListener("click", () => applyArcadeParityPreset("swap"));

CURATION_PLAT_FILTERS.forEach((desc) => {
  $(desc.modeId).querySelectorAll("button").forEach((b) => {
    b.addEventListener("click", () => {
      S[desc.stateKey].mode = b.dataset.mode;
      renderCurationPlatFilter(desc);
    });
  });
  $(desc.btnAllId).addEventListener("click", () => {
    S[desc.stateKey].selected = (S.state?.platforms || []).map((p) => p.slug);
    renderCurationPlatFilter(desc);
  });
  $(desc.btnNoneId).addEventListener("click", () => {
    S[desc.stateKey].selected = [];
    renderCurationPlatFilter(desc);
  });
});
