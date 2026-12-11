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
  const t = T();
  const cols = S.state?.collections || [];

  Object.values(CURATION_PANELS).forEach((cfg) => {
    if (!cfg.scopeSelectId) return;
    const sel = $(cfg.scopeSelectId);
    if (!sel) return;
    const prev = sel.value || "";
    const opts = [`<option value="">${esc(t.curScopeAllOpt)}</option>`];
    for (const c of cols) {
      const tag = c.kind === "smart" ? t.smartTag : t.manualTag;
      const isSel = c.ref === prev ? " selected" : "";
      opts.push(`<option value="${esc(c.ref)}"${isSel}>${esc(c.name)} (${tag} · ${c.rom_count || 0})</option>`);
    }
    sel.innerHTML = opts.join("");
  });
}

/** Render the shared include/exclude platform checkbox grid for a curation audit panel. */
function renderCurationPlatFilter(desc) {
  const cfg = S[desc.stateKey];
  const allPlats = S.state?.platforms || [];
  const mode = cfg.mode === "include_only" ? "include_only" : "all_except";
  const sel = new Set(cfg.selected || []);

  $(desc.modeId).querySelectorAll("button").forEach((b) =>
    b.classList.toggle("active", b.dataset.mode === mode)
  );

  const retained = allPlats.filter((p) => (mode === "all_except" ? !sel.has(p.slug) : sel.has(p.slug))).length;
  $(desc.counterId).textContent =
    retained === allPlats.length && allPlats.length > 0
      ? T().cbPlatAllLabel
      : tf("platformsCount", { n: retained });

  const grid = $(desc.gridId);
  grid.innerHTML = allPlats
    .map((pl) => {
      const checked = sel.has(pl.slug);
      return `
        <label class="plat-item ${checked ? "checked" : ""}">
          <span class="plat-left">
            <input type="checkbox" data-cur-pf="${esc(desc.stateKey)}|${esc(pl.slug)}" ${checked ? "checked" : ""}>
            <span class="plat-name" title="${esc(pl.name)} (${esc(pl.slug)})">${esc(pl.slug)}</span>
          </span>
          <span class="plat-cnt">${pl.rom_count || 0}</span>
        </label>
      `;
    })
    .join("");

  grid.querySelectorAll("[data-cur-pf]").forEach((cb) => {
    cb.addEventListener("change", () => {
      const slug = cb.dataset.curPf.split("|").slice(1).join("|");
      const cur = new Set(S[desc.stateKey].selected || []);
      if (cb.checked) cur.add(slug);
      else cur.delete(slug);
      S[desc.stateKey].selected = [...cur].sort();
      renderCurationPlatFilter(desc);
    });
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
function applyCurationTranslations() {
  const t = T();
  // Sidebar Card 2
  $("lblCurationSidebarTitle").textContent = t.curationSidebarTitle;
  $("lblToolItemCoverage").textContent = t.curCovItem;
  $("lblToolItemCoverageSub").textContent = t.curCovItemSub;
  $("lblToolItemArcade").textContent = t.curArcItem;
  $("lblToolItemArcadeSub").textContent = t.curArcItemSub;
  $("lblToolItemDuplicates").textContent = t.curDupItem;
  $("lblToolItemDuplicatesSub").textContent = t.curDupItemSub;
  $("lblToolItemHygiene").textContent = t.curHygItem;
  $("lblToolItemHygieneSub").textContent = t.curHygItemSub;

  // Coverage
  $("lblCurCovTitle").textContent = t.curCovItem;
  $("btnCurCovRun").textContent = t.curRunBtn;
  $("btnCurCovExport").textContent = t.curExportTxtBtn;
  $("btnCurCovCreateCol").textContent = t.cbCreateBtn;
  $("lblCurCovBanner").textContent = t.curCovBanner;
  $("lblCurCovHint").textContent = t.curCovHint;
  $("lblCurCovStep1").textContent = t.curCovStep1;
  $("lblCurCovStep1Hint").textContent = t.curCovStep1Hint;
  $("lblCurCovEditorial").textContent = t.curCovEditorial;
  $("lblCurCovPlatSummary").textContent = t.cbPlatSummary;
  $("btnCurCovModeInc").textContent = t.modeInc;
  $("btnCurCovModeExc").textContent = t.modeExc;
  $("btnCurCovPlatAll").textContent = t.checkAll;
  $("btnCurCovPlatNone").textContent = t.uncheckAll;
  $("lblCurCovColName").textContent = t.curColNameLbl;
  $("curCovColName").placeholder = t.curCovColPh;
  $("lblCurCovReportTitle").textContent = t.curReportTitle;
  if (!S.curationData.coverage) $("curCovReportPre").textContent = t.curCovReadyHint;

  // Arcade Parity
  $("lblCurArcTitle").textContent = t.curArcItem;
  $("btnCurArcRun").textContent = t.curRunBtn;
  $("btnCurArcExport").textContent = t.curExportTxtBtn;
  $("btnCurArcCreateCol").textContent = t.cbCreateBtn;
  $("lblCurArcBanner").textContent = t.curArcBanner;
  $("lblCurArcHint").textContent = t.curArcHint;
  $("lblCurArcNote").textContent = t.curArcNote;
  $("lblCurArcPresets").textContent = t.curArcPresetsLbl;
  $("btnCurArcPresetFbaFbn").textContent = t.curArcPresetFbaFbn;
  $("btnCurArcPresetMame").textContent = t.curArcPresetMame;
  $("btnCurArcSwap").textContent = t.curArcSwapBtn;
  $("lblCurArcStepGroups").textContent = t.curArcStepGroups;
  $("lblCurArcStepGroupsHint").textContent = t.curArcStepGroupsHint;
  $("lblCurArcGroupA").textContent = t.curArcGroupA;
  $("lblCurArcGroupB").textContent = t.curArcGroupB;
  $("lblCurArcColName").textContent = t.curColNameLbl;
  $("curArcColName").placeholder = t.curArcColPh;
  $("lblCurArcReportTitle").textContent = t.curArcReportTitle;
  if (!S.curationData.arcade) $("curArcReportPre").textContent = t.curArcReadyHint;

  // Unified Duplicates
  $("lblCurDupTitle").textContent = t.curDupItem;
  $("btnCurDupRun").textContent = t.curRunBtn;
  $("btnCurDupExport").textContent = t.curExportTxtBtn;
  $("btnCurDupCreateCol").textContent = t.cbCreateBtn;
  $("lblCurDupBanner").textContent = t.curDupBanner;
  $("lblCurDupHint").textContent = t.curDupHint;
  $("lblCurDupLimitNote").textContent = t.curDupLimitNote;
  $("lblCurDupScope").textContent = t.curScopeLbl;
  $("lblCurDupStepOpts").textContent = t.curDupStepOpts;
  $("lblCurDupStepOptsHint").textContent = t.curDupStepOptsHint;
  $("lblCurDupStripEditions").textContent = t.curDupStripEditions;
  $("lblCurDupPatchPairs").textContent = t.curDupPatchPairs;
  $("lblCurDupArcadeVsConsole").textContent = t.curDupArcadeVsConsole;
  $("lblCurDupPlatSummary").textContent = t.cbPlatSummary;
  $("btnCurDupModeInc").textContent = t.modeInc;
  $("btnCurDupModeExc").textContent = t.modeExc;
  $("btnCurDupPlatAll").textContent = t.checkAll;
  $("btnCurDupPlatNone").textContent = t.uncheckAll;
  $("lblCurDupColName").textContent = t.curColNameLbl;
  $("curDupColName").placeholder = t.curDupColPh;
  $("lblCurDupReportTitle").textContent = t.curDupReportTitle;
  if (!S.curationData.duplicates) $("curDupReportPre").textContent = t.curDupReadyHint;

  // Catalog Hygiene
  $("lblCurHygTitle").textContent = t.curHygItem;
  $("btnCurHygRun").textContent = t.curRunBtn;
  $("btnCurHygExport").textContent = t.curExportTxtBtn;
  $("btnCurHygCreateCol").textContent = t.cbCreateBtn;
  $("lblCurHygBanner").textContent = t.curHygBanner;
  $("lblCurHygHint").textContent = t.curHygHint;
  $("lblCurHygNote").textContent = t.curHygNote;
  $("lblCurHygStep1").textContent = t.curHygStep1;
  $("lblCurHygStep1Hint").textContent = t.curHygStep1Hint;
  $("lblCurHygScope").textContent = t.curScopeLbl;
  $("lblCurHygPlatSummary").textContent = t.cbPlatSummary;
  $("btnCurHygModeInc").textContent = t.modeInc;
  $("btnCurHygModeExc").textContent = t.modeExc;
  $("btnCurHygPlatAll").textContent = t.checkAll;
  $("btnCurHygPlatNone").textContent = t.uncheckAll;
  $("lblCurHygColName").textContent = t.curColNameLbl;
  $("curHygColName").placeholder = t.curHygColPh;
  $("lblCurHygReportTitle").textContent = t.curHygReportTitle;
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
      const countText =
        typeof c.cluster_count === "number" && c.count > 0
          ? tf("curClustersCount", { g: c.cluster_count, n: c.count })
          : String(c.count);
      const desc = getCurationCategoryDesc(c.key);
      const sizeHtml = c.total_size ? `<span class="cur-cat-size">${esc(c.total_size)}</span>` : "";
      return `
        <button type="button" class="cur-cat-card ${isAct ? "active" : ""}" data-cur-tool="${esc(toolKey)}" data-cur-cat="${esc(c.key)}">
          <span class="cur-cat-top">
            <span class="cur-cat-label">${esc(getCurationCategoryLabel(c.key))}</span>
            <span class="${badgeCls}">${esc(countText)}</span>
          </span>
          <span class="cur-cat-sub">
            <span>${esc(desc)}</span>
            ${sizeHtml}
          </span>
        </button>
      `;
    })
    .join("");

  gridEl.querySelectorAll(".cur-cat-card").forEach((btn) => {
    btn.addEventListener("click", () => {
      S.curationSelectedCat[toolKey] = btn.dataset.curCat;
      renderCurationPanel(toolKey, false);
    });
  });

  if (!active) return;

  // Reveal collection name bar & status badge only once results exist (avoids stray empty pills)
  const colBarEl = $(cfg.colBarId);
  if (colBarEl) colBarEl.style.display = "grid";

  const colInput = $(cfg.colNameId);
  if (!keepInputValue) {
    colInput.value = active.default_collection_name || "";
  }
  colInput.disabled = !active.can_create_collection;

  $(cfg.expBtnId).disabled = !(active.txt_content && active.txt_content.trim());
  $(cfg.createBtnId).disabled = !active.can_create_collection;

  const badgeEl = $(cfg.badgeId);
  badgeEl.style.display = "inline-flex";
  if (active.can_create_collection) {
    badgeEl.textContent = tf("curActionableBadge", { n: active.rom_ids.length });
    badgeEl.className = "pill pill-accent";
  } else if (active.count === 0) {
    badgeEl.textContent = t.curZeroBadge;
    badgeEl.className = "pill pill-ok";
  } else {
    badgeEl.textContent = t.curTxtOnlyBadge;
    badgeEl.className = "pill";
  }

  const lines = [];
  const headerBits = [getCurationCategoryLabel(active.key), `${active.count}`];
  if (active.total_size) headerBits.push(active.total_size);
  lines.push(`=== ${headerBits.join(" · ")} ===`);
  if (data.scope_collection) {
    lines.push(`${t.curScopedLinePrefix} ${data.scope_collection}`);
  }
  if (toolKey === "coverage" && Array.isArray(data.projected_presets)) {
    lines.push(
      data.projected_presets.length
        ? `${t.curProjPresetsLbl} ${data.projected_presets.join(", ")}`
        : t.curNoProjPresets
    );
  }
  if (toolKey === "arcade" && data.counts) {
    const lblA = (data.labels_a || []).join(", ") || t.curArcNoneSelected;
    const lblB = (data.labels_b || []).join(", ") || t.curArcNoneSelected;
    lines.push(`${t.curArcGroupA} (${data.counts.group_a || 0} ${t.toolRowsUnit}) : ${lblA}`);
    lines.push(`${t.curArcGroupB} (${data.counts.group_b || 0} ${t.toolRowsUnit}) : ${lblB}`);
  }
  for (const w of data.warnings || []) {
    lines.push(`[WARN] ${w}`);
  }
  lines.push("");
  if (active.lines && active.lines.length) {
    lines.push(...active.lines);
    if (active.truncated) {
      lines.push(`... (+${active.total_lines - active.lines.length} ${t.curMoreLines})`);
    }
  } else {
    lines.push(t.curEmptyCategory);
  }
  $(cfg.preId).textContent = lines.join("\n");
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
