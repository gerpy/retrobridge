/* RetroBridge v0.9.0 — ROMs Tab */
/* SPDX-License-Identifier: GPL-3.0-or-later — see LICENSE */
/* ==================== TAB ROMs ==================== */
function renderRomSidebar() {
  const list = $("romPresetList");
  const items = (S.state?.presets || []).filter((p) => p.kind === "rom");
  if (!items.length) {
    list.innerHTML = `<div class="hint">—</div>`;
    return;
  }
  list.innerHTML = items.map((p) => `
    <button type="button" class="list-item ${S.projKind === "rom" && S.romPreset?.id === p.id ? "active" : ""}" data-id="${esc(p.id)}">
      <div class="title">${esc(p.name || p.id)}</div>
      <div class="sub">${esc(p.os_mapping)} → Projections/${esc(p.target_subdir)}</div>
    </button>
  `).join("");
  list.querySelectorAll(".list-item").forEach((el) =>
    el.addEventListener("click", () => selectRomPreset(el.dataset.id))
  );
}

/** Return a fresh default ROM projection preset object. */
function defaultRomPreset() {
  const romMaps = (S.state?.mappings || []).filter((m) => m.kind === "rom");
  return {
    id: "",
    kind: "rom",
    name: "New ROMs Preset",
    os_mapping: romMaps[0]?.name || "roms-es-de.tsv",
    target_subdir: "",
    multidisc_mode: "m3u_root_subdir_discs",
    multidisc_subdir: ".MULTI",
    multidisc_subdir_m3u_suffix: true,
    prune_unmanaged_roms: false,
    excluded_protection_sections: [],
    platforms: { mode: "include_only", selected: [] },
    collection_blocks: [],
    arcade: {
      propagate_collections_by_filename: true,
      platforms: {},
      homonym_overrides: {},
    },
  };
}

/** Initialize a new unsaved ROM preset and focus its ID input. */
function newRomPreset() {
  S.romPreset = defaultRomPreset();
  $("romReportBadges").textContent = T().noRunYet;
  $("romReport").textContent = T().clickRunHint;
  renderRomEditor();
  renderRomSidebar();
}

/** Load a saved ROM preset into `S.romPreset` and optionally activate the ROM pane. */
function selectRomPreset(id, activate = true) {
  const found = (S.state?.presets || []).find((p) => p.kind === "rom" && p.id === id);
  if (!found) return;
  S.romPreset = JSON.parse(JSON.stringify(found));
  if (activate) switchProjectionKind("rom");
  renderRomEditor();
  renderRomSidebar();
  if (S.activeJob) _paintJobUI(S.activeJob);
}

/** Show or hide the `<Target>.tsv` ROM inventory download link for the active preset. */
function updateRomTsvButton(preset, explicitName = null) {
  const btn = $("btnDownloadRomTsv");
  if (preset && preset.id && preset.inventory_exists) {
    btn.href = `/api/presets/${encodeURIComponent(preset.id)}/inventory?kind=rom`;
    const fname = explicitName || (preset.target_subdir ? `${preset.target_subdir.split("/").pop()}.tsv` : "inventory.tsv");
    btn.textContent = `${T().downloadTsv} (${fname})`;
    btn.style.display = "inline-flex";
  } else {
    btn.style.display = "none";
  }
}

/** Populate all ROM editor controls, platform grid, DNF blocks, arcade cards, and protection packs. */
function renderRomEditor() {
  const p = S.romPreset;
  if (!p) return;
  $("romEditorTitle").textContent = p.name || p.id || T().romPresetsTitle;
  updateRomTsvButton(p);
  $("romId").value = stripPresetPrefix(p.id || "");
  $("romName").value = p.name || "";
  $("romTarget").value = p.target_subdir || "";
  $("romPrune").checked = !!p.prune_unmanaged_roms;

  const romMaps = (S.state?.mappings || []).filter((m) => m.kind === "rom");
  $("romMapping").innerHTML = romMaps.map((m) =>
    `<option value="${esc(m.name)}" ${m.name === p.os_mapping ? "selected" : ""}>${esc(m.name)} (${m.count})</option>`
  ).join("");

  document.querySelectorAll('input[name="mdMode"]').forEach((r) => {
    r.checked = r.value === p.multidisc_mode;
    r.closest(".md-choice").classList.toggle("active", r.checked);
  });
  $("romMdSubdir").value = p.multidisc_subdir || ".MULTI";
  $("romMdSuffix").checked = !!p.multidisc_subdir_m3u_suffix;
  $("mdSubdirWrap").style.display = p.multidisc_mode === "m3u_root_subdir_discs" ? "block" : "none";
  $("mdSuffixWrap").style.display = p.multidisc_mode === "subdir_all" ? "block" : "none";

  $("romPlatMode").querySelectorAll("button").forEach((b) =>
    b.classList.toggle("active", b.dataset.mode === p.platforms.mode)
  );
  renderRomPlatforms();
  renderDnfBlocks();

  $("arcPropagate").checked = p.arcade?.propagate_collections_by_filename !== false;
  renderArcadeSection();
  renderRomProtectionPacks();
}

/** Compute the active set of RomM platform slugs retained by Step A include/exclude settings. */
function getRomSelectedPlatformsSet() {
  const p = S.romPreset;
  const all = (S.state?.platforms || []).map((x) => x.slug);
  const sel = new Set(p.platforms.selected || []);
  return p.platforms.mode === "all_except" ? new Set(all.filter((s) => !sel.has(s))) : sel;
}

/** Render the Step A RomM platform checkbox grid and update the selected counter badge. */
function renderRomPlatforms() {
  const p = S.romPreset;
  const plats = S.state?.platforms || [];
  const sel = new Set(p.platforms.selected || []);
  const retained = getRomSelectedPlatformsSet();
  $("romPlatCounter").textContent = tf("retainedCount", { a: retained.size, b: plats.length });

  $("romPlatGrid").innerHTML = plats.map((pl) => {
    const checked = sel.has(pl.slug);
    return `
      <label class="plat-item ${checked ? "checked" : ""}">
        <span class="plat-left">
          <input type="checkbox" data-slug="${esc(pl.slug)}" ${checked ? "checked" : ""}>
          <span class="plat-slug" title="${esc(pl.name || pl.slug)}">${esc(pl.slug)}</span>
          ${pl.is_arcade ? '<span class="arc-tag">arc</span>' : ""}
        </span>
        <span class="plat-count">${pl.rom_count || 0}</span>
      </label>
    `;
  }).join("");

  $("romPlatGrid").querySelectorAll("input[type=checkbox]").forEach((cb) => {
    cb.addEventListener("change", () => {
      const s = new Set(p.platforms.selected || []);
      if (cb.checked) s.add(cb.dataset.slug); else s.delete(cb.dataset.slug);
      p.platforms.selected = Array.from(s).sort();
      renderRomPlatforms();
      renderDnfFormula();
      renderArcadeSection();
    });
  });
}

/** Render Step B OR blocks of AND/NOT RomM collection conditions with inline add/remove handlers. */
function renderDnfBlocks() {
  const t = T();
  const p = S.romPreset;
  const colls = S.state?.collections || [];
  const wrap = $("dnfContainer");
  if (!p.collection_blocks.length) {
    wrap.innerHTML = `<div class="hint">${esc(t.noCollFilter)}</div>`;
    renderDnfFormula();
    return;
  }

  wrap.innerHTML = p.collection_blocks.map((blk, bi) => `
    <div class="dnf-block" data-bi="${bi}">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px;">
        <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
          ${bi > 0 ? `<span class="pill pill-accent">${esc(t.orBadge)}</span>` : ""}
          <label style="font-size:12px; font-weight:600; color:var(--text-muted);">${esc(t.scopeLabel)}</label>
          <select class="blk-scope" style="width:auto;">
            <option value="step_a" ${blk.scope !== "all" ? "selected" : ""}>${esc(t.scopeStepA)}</option>
            <option value="all" ${blk.scope === "all" ? "selected" : ""}>${esc(t.scopeAll)}</option>
          </select>
        </div>
        <div class="btn-row">
          <button type="button" class="btn-soft btn-sm btn-add-cond">${esc(t.addAndCond)}</button>
          <button type="button" class="btn-danger btn-sm btn-del-blk">${esc(t.removeBlock)}</button>
        </div>
      </div>
      ${(blk.conditions || []).map((c, ci) => `
        <div class="dnf-row" data-ci="${ci}">
          <span class="pill">${esc(ci === 0 ? t.condIf : t.condAnd)}</span>
          <select class="cond-op" style="flex:0 0 140px;">
            <option value="in" ${c.op !== "not_in" ? "selected" : ""}>${esc(t.opIn)}</option>
            <option value="not_in" ${c.op === "not_in" ? "selected" : ""}>${esc(t.opNotIn)}</option>
          </select>
          <select class="cond-col">
            ${colls.map((col) => `
              <option value="${esc(col.ref)}" ${col.ref === c.collection ? "selected" : ""}>
                [${col.kind === "manual" ? "Manual" : "Smart"}] ${esc(col.name)} (${col.rom_count})
              </option>
            `).join("")}
          </select>
          <button type="button" class="btn-danger btn-sm btn-del-cond">×</button>
        </div>
      `).join("")}
    </div>
  `).join("");

  wrap.querySelectorAll(".dnf-block").forEach((el) => {
    const bi = Number(el.dataset.bi);
    el.querySelector(".blk-scope").addEventListener("change", (e) => {
      p.collection_blocks[bi].scope = e.target.value;
      renderDnfFormula();
    });
    el.querySelector(".btn-del-blk").addEventListener("click", () => {
      p.collection_blocks.splice(bi, 1);
      renderDnfBlocks();
    });
    el.querySelector(".btn-add-cond").addEventListener("click", () => {
      p.collection_blocks[bi].conditions.push({ op: "in", collection: colls[0]?.ref || "" });
      renderDnfBlocks();
    });
    el.querySelectorAll(".dnf-row").forEach((row) => {
      const ci = Number(row.dataset.ci);
      row.querySelector(".cond-op").addEventListener("change", (e) => {
        p.collection_blocks[bi].conditions[ci].op = e.target.value;
        renderDnfFormula();
      });
      row.querySelector(".cond-col").addEventListener("change", (e) => {
        p.collection_blocks[bi].conditions[ci].collection = e.target.value;
        renderDnfFormula();
      });
      row.querySelector(".btn-del-cond").addEventListener("click", () => {
        p.collection_blocks[bi].conditions.splice(ci, 1);
        renderDnfBlocks();
      });
    });
  });
  renderDnfFormula();
}

/** Render the live human-readable boolean set formula summarizing Step A and Step B filters. */
function renderDnfFormula() {
  const t = T();
  const p = S.romPreset;
  const colMap = Object.fromEntries((S.state?.collections || []).map((c) => [c.ref, c.name]));
  const retCount = getRomSelectedPlatformsSet().size;
  if (!p.collection_blocks.length) {
    $("dnfFormula").textContent = tf("formulaNoBlocks", { n: retCount });
    return;
  }
  const joinAnd = S.lang === "es" ? " Y " : (S.lang === "fr" ? " ET " : " AND ");
  const joinOr = S.lang === "es" ? "  O  " : (S.lang === "fr" ? "  OU  " : "  OR  ");
  const notTok = S.lang === "fr" ? "NON " : "NOT ";
  const parts = p.collection_blocks.map((b) => {
    const scopeTxt = b.scope === "all" ? t.formulaAllPlats : tf("formulaStepA", { n: retCount });
    const conds = (b.conditions || []).map((c) => `${c.op === "not_in" ? notTok : ""}${colMap[c.collection] || c.collection}`);
    return `(${[scopeTxt, ...conds].join(joinAnd)})`;
  });
  $("dnfFormula").textContent = t.formulaPrefix + parts.join(joinOr);
}

/** Return a compact display label for a discovered arcade source subfolder. */
function _arcadeSourceDisplayName(src) {
  const m = String(src.label || "").match(/^(.+?)\s*\((.+)\)$/);
  return m ? m[1].trim() : (src.label || src.id);
}

// Step C: render one card per visible RomM 5.5.2+ arcade platform (fbneo, fba, mame, neogeomvs...)
// listing every discovered subfolder (e.g. Master/fbneo/cps1) with priority order and target override.
function renderArcadeSection() {
  const t = T();
  const p = S.romPreset;
  const sources = S.state?.arcade_sources || [];
  const byPlat = {};
  sources.forEach((s) => (byPlat[s.platform_slug] ||= []).push(s));
  const arcSlugs = S.state?.arcade_platforms || ["fbneo", "fba", "mame", "mame-advmame", "neogeomvs", "neogeoaes", "arcade"];
  const retained = getRomSelectedPlatformsSet();
  const hasForce = p.collection_blocks.some((b) => b.scope === "all" && b.conditions?.length);

  const visible = arcSlugs.filter((s) => (retained.has(s) || hasForce) && (byPlat[s] || []).length);
  const quickBar = $("arcadeQuickBar");
  if (!visible.length) {
    quickBar.innerHTML = "";
    $("arcadeContainer").innerHTML = `<div class="hint">${esc(t.noArcadePlat)}</div>`;
    return;
  }

  // Ensure config entry exists for every visible arcade platform (default: all discovered subfolders checked)
  p.arcade.platforms ||= {};
  visible.forEach((slug) => {
    if (!p.arcade.platforms[slug]) {
      p.arcade.platforms[slug] = {
        sources: (byPlat[slug] || []).map((s) => s.id),
        target_dir: "",
        per_source_dirs: {},
        dedupe_homonyms: true,
      };
    }
  });

  quickBar.innerHTML = `
    <div class="arc-quick-bar">
      <span class="arc-quick-label">${esc(t.arcQuickLabel)}</span>
      <button type="button" class="arc-quick-btn btn-soft" id="btnArcQuickAll">${esc(t.checkAll)}</button>
      <button type="button" class="arc-quick-btn" id="btnArcQuickNone">${esc(t.arcQuickNone)}</button>
    </div>
  `;

  $("btnArcQuickAll").addEventListener("click", () => {
    for (const slug of visible) {
      p.arcade.platforms[slug].sources = (byPlat[slug] || []).map((s) => s.id);
    }
    renderArcadeSection();
  });

  $("btnArcQuickNone").addEventListener("click", () => {
    for (const slug of visible) {
      p.arcade.platforms[slug].sources = [];
    }
    renderArcadeSection();
  });

  // Render compact 2-column grid of platform cards
  $("arcadeContainer").innerHTML = `<div class="arc-cards-grid">` + visible.map((slug) => {
    const cfg = p.arcade.platforms[slug];
    const srcs = byPlat[slug] || [];
    const byId = Object.fromEntries(srcs.map((s) => [s.id, s]));

    const checkedIds = (cfg.sources || []).filter((sid) => Boolean(byId[sid]));
    const checkedSet = new Set(checkedIds);
    const orderedSrcs = [
      ...checkedIds.map((sid) => byId[sid]),
      ...srcs.filter((s) => !checkedSet.has(s.id)),
    ];

    const showPriority = checkedIds.length >= 2;
    const statusCls = checkedIds.length > 0 ? "pill pill-accent" : (slug === "arcade" ? "status-pill status-warn" : "pill");

    return `
      <div class="arc-card" data-slug="${slug}">
        <div class="arc-head">
          <span class="arc-plat-title">${esc(slug)}</span>
          <span class="${statusCls}">${esc(tf("arcSelectedCount", { a: checkedIds.length, b: srcs.length }))}</span>
        </div>

        <div class="arc-sources-grid">
          ${orderedSrcs.map((s) => {
            const isChecked = checkedSet.has(s.id);
            const prioIdx = isChecked ? checkedIds.indexOf(s.id) : -1;
            const shortName = _arcadeSourceDisplayName(s);
            return `
              <div class="arc-src-item ${isChecked ? "checked" : ""}" data-sid="${esc(s.id)}">
                <div class="arc-src-top">
                  <label class="arc-src-main">
                    <input type="checkbox" class="arc-src-cb" value="${esc(s.id)}" ${isChecked ? "checked" : ""}>
                    <span class="arc-src-name" title="${esc(s.label)}">${esc(shortName)}</span>
                  </label>
                  <span class="plat-count">${s.file_count}</span>
                </div>
                <div class="arc-src-bottom">
                  <span class="arc-src-path" title="${esc(s.id)}">${esc(s.id)}</span>
                  ${showPriority && isChecked ? `
                    <span class="arc-prio-box">
                      <span class="arc-prio-pill">#${prioIdx + 1}</span>
                      <button type="button" class="arc-move-btn arc-up" data-sid="${esc(s.id)}" title="${esc(t.arcMoveUp)}" ${prioIdx === 0 ? "disabled" : ""}>↑</button>
                      <button type="button" class="arc-move-btn arc-dn" data-sid="${esc(s.id)}" title="${esc(t.arcMoveDown)}" ${prioIdx === checkedIds.length - 1 ? "disabled" : ""}>↓</button>
                    </span>
                  ` : ""}
                </div>
              </div>
            `;
          }).join("")}
        </div>

        <div class="arc-foot">
          <label class="field" style="flex:1 1 155px; max-width:220px;">${esc(t.arcTargetLabel)}
            <input type="text" class="arc-tdir" value="${esc(cfg.target_dir || "")}" placeholder="${esc(t.arcTargetPlaceholder)}">
          </label>
          <label class="check-line" style="font-size:12px; padding-bottom:5px;">
            <input type="checkbox" class="arc-dedupe" ${cfg.dedupe_homonyms !== false ? "checked" : ""}>
            ${esc(t.arcDedupe)}
          </label>
        </div>
      </div>
    `;
  }).join("") + `</div>`;

  $("arcadeContainer").querySelectorAll(".arc-card").forEach((card) => {
    const slug = card.dataset.slug;
    const cfg = p.arcade.platforms[slug];
    card.querySelectorAll(".arc-src-cb").forEach((cb) => {
      cb.addEventListener("change", () => {
        const list = (cfg.sources || []).filter((x) => x !== cb.value);
        if (cb.checked) list.push(cb.value);
        cfg.sources = list;
        renderArcadeSection();
      });
    });
    card.querySelectorAll(".arc-up").forEach((btn) => {
      btn.addEventListener("click", () => {
        const list = [...(cfg.sources || [])];
        const i = list.indexOf(btn.dataset.sid);
        if (i > 0) {
          [list[i - 1], list[i]] = [list[i], list[i - 1]];
          cfg.sources = list;
          renderArcadeSection();
        }
      });
    });
    card.querySelectorAll(".arc-dn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const list = [...(cfg.sources || [])];
        const i = list.indexOf(btn.dataset.sid);
        if (i >= 0 && i < list.length - 1) {
          [list[i], list[i + 1]] = [list[i + 1], list[i]];
          cfg.sources = list;
          renderArcadeSection();
        }
      });
    });
    card.querySelector(".arc-tdir").addEventListener("input", (e) => { cfg.target_dir = e.target.value.trim(); });
    card.querySelector(".arc-dedupe").addEventListener("change", (e) => { cfg.dedupe_homonyms = e.target.checked; });
  });
}

$("homonymsDetails").addEventListener("toggle", async (e) => {
  if (!e.target.open || !S.romPreset) return;
  const t = T();
  const activeSrcs = Object.values(S.romPreset.arcade.platforms || {}).flatMap((c) => c.sources || []);
  const body = $("homonymsBody");
  body.innerHTML = `<div class="hint">${esc(t.homonymsLoading)}</div>`;
  try {
    const data = await api("/api/arcade/homonyms" + (activeSrcs.length ? "?sources=" + encodeURIComponent(activeSrcs.join(",")) : ""));
    if (!data.homonyms.length) {
      body.innerHTML = `<div class="hint">${esc(t.homonymsNone)}</div>`;
      return;
    }
    const ov = (S.romPreset.arcade.homonym_overrides ||= {});
    body.innerHTML = data.homonyms.map((h) => `
      <div style="display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:8px; padding:6px 0; border-bottom:1px solid var(--surface-3);">
        <div><strong>${esc(h.filename)}</strong> <span class="hint">${esc(h.title)}</span></div>
        <select class="hom-sel" data-fn="${esc(h.filename)}" style="width:auto; min-width:210px;">
          <option value="">${esc(t.homonymsAuto)}</option>
          ${h.sources.map((s) => `<option value="${esc(s.source_id)}" ${ov[h.filename] === s.source_id ? "selected" : ""}>${esc(s.label)} (${s.size_kb} KB)</option>`).join("")}
        </select>
      </div>
    `).join("");
    body.querySelectorAll(".hom-sel").forEach((sel) => {
      sel.addEventListener("change", () => {
        if (sel.value) ov[sel.dataset.fn] = sel.value;
        else delete ov[sel.dataset.fn];
      });
    });
  } catch (err) {
    body.innerHTML = `<div class="hint" style="color:var(--fail)">${esc(err.message)}</div>`;
  }
});

/** Render Step D protected folder packs from `/data/protected-dirs/` with opt-out exclusion toggles. */
function renderRomProtectionPacks() {
  const t = T();
  const p = S.romPreset;
  if (!p) return;
  const sections = S.state?.protected_dirs?.sections || [];
  const excl = new Set((p.excluded_protection_sections || []).map((x) => x.toLowerCase()));

  const validNames = new Set(sections.map((s) => s.name.toLowerCase()));
  const activeExclCount = Array.from(excl).filter((x) => validNames.has(x)).length;
  const badge = $("romProtCounter");
  if (!sections.length || activeExclCount === 0) {
    badge.textContent = (sections.length ? tf("protAllActive", { n: sections.length }) : t.protNoneDefined);
    badge.className = "pill pill-accent";
  } else {
    badge.textContent = tf("protSomeExcl", { ex: activeExclCount, active: sections.length - activeExclCount, tot: sections.length });
    badge.className = "status-pill status-warn";
  }

  const grid = $("romProtGrid");
  if (!sections.length) {
    grid.innerHTML = `<div class="hint">${esc(t.protNoPacks)}</div>`;
    return;
  }

  grid.innerHTML = sections.map((sec) => {
    const key = sec.name.toLowerCase();
    const isExcl = excl.has(key);
    const patsTxt = sec.patterns.length ? sec.patterns.join(", ") : t.protEmptyPack;
    return `
      <label class="prot-item ${isExcl ? "excluded" : ""}">
        <span class="prot-top">
          <span class="check-line" style="gap:7px;">
            <input type="checkbox" class="prot-excl-cb" data-sec="${esc(key)}" ${isExcl ? "checked" : ""}>
            <span class="prot-name">[${esc(sec.name)}]</span>
          </span>
          <span class="status-pill ${isExcl ? "status-fail" : "status-ok"}" style="font-size:11px; padding:1px 7px;">
            ${esc(isExcl ? t.protBadgeExcluded : t.protBadgeActive)}
          </span>
        </span>
        <span class="prot-pats">${esc(patsTxt)}</span>
      </label>
    `;
  }).join("");

  grid.querySelectorAll(".prot-excl-cb").forEach((cb) => {
    cb.addEventListener("change", () => {
      const next = new Set((p.excluded_protection_sections || []).map((x) => x.toLowerCase()));
      if (cb.checked) next.add(cb.dataset.sec);
      else next.delete(cb.dataset.sec);
      p.excluded_protection_sections = Array.from(next).sort();
      renderRomProtectionPacks();
    });
  });
}

$("btnEditProtPacks").addEventListener("click", () => {
  switchTab("mappings");
  selectProtectedDirs();
});

/** Read all ROM editor DOM inputs back into `S.romPreset`. */
function collectRomForm() {
  const p = S.romPreset;
  const rawSlug = $("romId").value.trim();
  p.id = buildPrefixedId(rawSlug, "rom");
  p.name = $("romName").value.trim() || stripPresetPrefix(p.id);
  p.os_mapping = $("romMapping").value;
  p.target_subdir = $("romTarget").value.trim();
  p.prune_unmanaged_roms = $("romPrune").checked;
  const checkedMd = document.querySelector('input[name="mdMode"]:checked');
  p.multidisc_mode = checkedMd ? checkedMd.value : "m3u_root_subdir_discs";
  p.multidisc_subdir = $("romMdSubdir").value.trim() || ".MULTI";
  p.multidisc_subdir_m3u_suffix = $("romMdSuffix").checked;
  p.arcade.propagate_collections_by_filename = $("arcPropagate").checked;
  return p;
}

/** Persist the current ROM preset via `POST /api/presets` and reload global state. */
async function saveRomPreset() {
  const data = await api("/api/presets", { method: "POST", body: JSON.stringify(collectRomForm()) });
  S.romPreset = data.preset;
  await loadState(true);
  toast(T().presetSaved, "ok");
  return data.preset;
}

/** Save the current ROM preset, launch dry-run/apply, and display the hardlink error modal on HTTP 422. */
async function runRomPreset(applyMode) {
  const t = T();
  if (S.activeJob) { toast(t.jobAlreadyRunning, "err"); return; }
  try {
    const saved = await saveRomPreset();
    await startAndTrackProjection({
      kind: "rom",
      presetId: saved.id,
      applyMode,
      initialMsg: applyMode ? t.runningApply : t.runningDry,
      prefix: "rom",
    });
  } catch (err) {
    $("romReport").textContent = "ERROR: " + err.message;
    toast(err.message, "err");
    if (err.data?.code === "HARDLINK_UNAVAILABLE") {
      await openHardlinkErrorModal(err.data.diagnostic, err.message);
    }
  }
}

document.querySelectorAll('input[name="mdMode"]').forEach((r) => {
  r.addEventListener("change", () => { S.romPreset.multidisc_mode = r.value; renderRomEditor(); });
});
$("romPlatMode").querySelectorAll("button").forEach((b) => {
  b.addEventListener("click", () => { S.romPreset.platforms.mode = b.dataset.mode; renderRomEditor(); });
});
$("btnRomPlatAll").addEventListener("click", () => {
  S.romPreset.platforms.selected = (S.state?.platforms || []).map((p) => p.slug);
  renderRomPlatforms(); renderDnfFormula(); renderArcadeSection();
});
$("btnRomPlatNone").addEventListener("click", () => {
  S.romPreset.platforms.selected = [];
  renderRomPlatforms(); renderDnfFormula(); renderArcadeSection();
});
$("btnAddBlock").addEventListener("click", () => {
  const firstCol = S.state?.collections?.[0]?.ref || "";
  S.romPreset.collection_blocks.push({ scope: "step_a", conditions: firstCol ? [{ op: "in", collection: firstCol }] : [] });
  renderDnfBlocks();
});
$("btnNewRomPreset").addEventListener("click", () => newRomPreset(true));
/** Duplicate the current ROM preset under a fresh `-copy` slug without saving yet. */
function copyRomPreset() {
  const t = T();
  const cur = collectRomForm();
  const newId = buildPrefixedId(nextCopySlug(cur.id || "preset", "rom"), "rom");
  const clone = JSON.parse(JSON.stringify(cur));
  clone.id = newId;
  clone.name = `${cur.name || cur.id || "Preset"} (${t.copySuffix})`;
  clone.target_subdir = cur.target_subdir ? `${cur.target_subdir} (${t.copySuffix})` : "";
  clone.inventory_exists = false;
  S.romPreset = clone;
  renderRomSidebar();
  renderRomEditor();
  $("romId").focus();
  $("romId").select();
  toast(t.presetDuplicated, "ok");
}

$("btnSaveRom").addEventListener("click", () => saveRomPreset().catch((e) => toast(e.message, "err")));
$("btnCopyRom").addEventListener("click", copyRomPreset);
$("btnDryRom").addEventListener("click", () => runRomPreset(false));
$("btnApplyRom").addEventListener("click", async () => {
  const t = T();
  const cur = collectRomForm();
  const dry = cur.id ? S.lastDryRun.rom[cur.id] : null;
  const effects = [t.confirmRomAdd, t.confirmRomDel];
  if (cur.prune_unmanaged_roms) effects.push(t.confirmRomPrune);
  const romProjBase = S.state?.paths?.roms_projections || "ROMs/Projections";
  const ok = await openConfirmModal({
    title: t.confirmRomTitle,
    meta: `Preset : ${cur.name || cur.id || "—"}
Target : ${romProjBase}/${cur.target_subdir || "?"}`,
    effects,
    bannerText: cur.prune_unmanaged_roms ? t.confirmRomPrune : "",
    bannerType: "warn",
    dryNoteText: dry ? tf("confirmDrySummary", { a: dry.adds, u: dry.updates, d: dry.deletes }) : t.confirmNoDryWarn,
    dryNoteType: dry && dry.deletes === 0 ? "ok" : "info",
    confirmLabel: t.modalConfirmApply,
    danger: Boolean(cur.prune_unmanaged_roms || (dry && dry.deletes > 0)),
  });
  if (ok) runRomPreset(true);
});
$("btnDeleteRom").addEventListener("click", async () => {
  if (!S.romPreset?.id || !confirm(tf("confirmDelPreset", { id: S.romPreset.id }))) return;
  try {
    await api(`/api/presets/${encodeURIComponent(S.romPreset.id)}?kind=rom`, { method: "DELETE" });
    S.romPreset = null;
    await loadState(false);
    toast(T().presetDeleted, "ok");
  } catch (e) { toast(e.message, "err"); }
});
