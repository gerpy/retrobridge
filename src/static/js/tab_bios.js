/* RetroBridge v0.9.0 — BIOS Tab */
/* SPDX-License-Identifier: GPL-3.0-or-later — see LICENSE */
/* ==================== TAB BIOS ==================== */
function renderBiosSidebar() {
  const list = $("biosPresetList");
  const items = (S.state?.presets || []).filter((p) => p.kind === "bios");
  if (!items.length) {
    list.innerHTML = `<div class="hint">—</div>`;
    return;
  }
  list.innerHTML = items.map((p) => `
    <button type="button" class="list-item ${S.projKind === "bios" && S.biosPreset?.id === p.id ? "active" : ""}" data-id="${esc(p.id)}">
      <div class="title">${esc(p.name || p.id)}</div>
      <div class="sub">${esc(p.os_mapping || ".")} → BIOS/Projections/${esc(p.target_subdir)}</div>
    </button>
  `).join("");
  list.querySelectorAll(".list-item").forEach((el) =>
    el.addEventListener("click", () => selectBiosPreset(el.dataset.id))
  );
}

/** Return a fresh default BIOS projection preset object. */
function defaultBiosPreset() {
  const biosMaps = (S.state?.mappings || []).filter((m) => m.kind === "bios");
  return {
    id: "",
    kind: "bios",
    name: "New BIOS Preset",
    os_mapping: biosMaps[0]?.name || "",
    target_subdir: "",
    prune_unmanaged: false,
    platforms: { mode: "include_only", selected: [] },
  };
}

/** Initialize a new unsaved BIOS preset and focus its ID field. */
function newBiosPreset() {
  S.biosPreset = defaultBiosPreset();
  $("biosReportBadges").textContent = T().noRunYet;
  $("biosReport").textContent = T().clickRunHint;
  renderBiosEditor();
  renderBiosSidebar();
}

/** Select a saved BIOS preset from state and optionally switch Tab 1 to the BIOS pane. */
function selectBiosPreset(id, activate = true) {
  const found = (S.state?.presets || []).find((p) => p.kind === "bios" && p.id === id);
  if (!found) return;
  S.biosPreset = JSON.parse(JSON.stringify(found));
  if (activate) switchProjectionKind("bios");
  renderBiosEditor();
  renderBiosSidebar();
  if (S.activeJob) _paintJobUI(S.activeJob);
}

/** Compute the active set of RomM platform slugs retained by the current BIOS include/exclude filter. */
function getBiosRetainedSet() {
  const p = S.biosPreset;
  const all = (S.state?.platforms || []).map((x) => x.slug);
  const sel = new Set(p.platforms.selected || []);
  return p.platforms.mode === "all_except" ? new Set(all.filter((s) => !sel.has(s))) : sel;
}

/** Show or hide the `<Target>.tsv` BIOS inventory download button for the selected preset. */
function updateBiosTsvButton(preset, explicitName = null) {
  const btn = $("btnDownloadBiosTsv");
  if (preset && preset.id && preset.inventory_exists) {
    btn.href = `/api/presets/${encodeURIComponent(preset.id)}/inventory?kind=bios`;
    const fname = explicitName || (preset.target_subdir ? `${preset.target_subdir.split("/").pop()}.tsv` : "bios-inventory.tsv");
    btn.textContent = `${T().downloadTsv} (${fname})`;
    btn.style.display = "inline-flex";
  } else {
    btn.style.display = "none";
  }
}

/** Populate all BIOS editor form fields, platform grid, and firmware preview from `S.biosPreset`. */
function renderBiosEditor() {
  const p = S.biosPreset;
  if (!p) return;
  $("biosEditorTitle").textContent = p.name || p.id || T().biosPresetsTitle;
  updateBiosTsvButton(p);
  $("biosId").value = stripPresetPrefix(p.id || "");
  $("biosName").value = p.name || "";
  $("biosTarget").value = p.target_subdir || "";
  $("biosPrune").checked = !!p.prune_unmanaged;

  const biosMaps = (S.state?.mappings || []).filter((m) => m.kind === "bios");
  $("biosMapping").innerHTML =
    `<option value="" ${!p.os_mapping ? "selected" : ""}>${esc(tf("biosFlatOption", { dst: p.target_subdir || "XXXX" }))}</option>` +
    biosMaps.map((m) =>
      `<option value="${esc(m.name)}" ${m.name === p.os_mapping ? "selected" : ""}>${esc(m.name)} (${m.count})</option>`
    ).join("");

  $("biosPlatMode").querySelectorAll("button").forEach((b) =>
    b.classList.toggle("active", b.dataset.mode === p.platforms.mode)
  );
  renderBiosPlatforms();
}

// Render RomM platforms with firmware counts; optional filter hides platforms with 0 BIOS files
function renderBiosPlatforms() {
  const t = T();
  const p = S.biosPreset;
  const onlyFw = $("biosOnlyWithFw").checked;
  const allPlats = S.state?.platforms || [];
  const plats = onlyFw ? allPlats.filter((x) => (x.firmware_count || 0) > 0) : allPlats;
  const sel = new Set(p.platforms.selected || []);
  const retained = getBiosRetainedSet();
  $("biosPlatCounter").textContent = tf("biosSystemsCount", { n: retained.size });

  if (!plats.length) {
    $("biosPlatGrid").innerHTML = `<div class="hint" style="grid-column:1/-1;">${esc(t.biosNoFwGrid)}</div>`;
  } else {
    $("biosPlatGrid").innerHTML = plats.map((pl) => {
      const checked = sel.has(pl.slug);
      return `
        <label class="plat-item ${checked ? "checked" : ""}">
          <span class="plat-left">
            <input type="checkbox" data-slug="${esc(pl.slug)}" ${checked ? "checked" : ""}>
            <span class="plat-slug" title="${esc(pl.name || pl.slug)}">${esc(pl.slug)}</span>
          </span>
          <span class="plat-count">${pl.firmware_count || 0}</span>
        </label>
      `;
    }).join("");
    $("biosPlatGrid").querySelectorAll("input[type=checkbox]").forEach((cb) => {
      cb.addEventListener("change", () => {
        const s = new Set(p.platforms.selected || []);
        if (cb.checked) s.add(cb.dataset.slug); else s.delete(cb.dataset.slug);
        p.platforms.selected = Array.from(s).sort();
        renderBiosPlatforms();
      });
    });
  }
  renderBiosPreview();
}

/** Compute the projected relative path (or null when excluded via `-`) for a BIOS preview entry. */
function _resolveBiosPreviewRel(isFileKey, target, filename) {
  const t = String(target || ".").trim();
  if (t === "-") return null;
  if (!t || t === ".") return filename;
  if (isFileKey && t.startsWith("./")) return t.slice(2).replace(/^\/+|\/+$/g, "");
  const clean = t.replace(/^\/+|\/+$/g, "");
  const leaf = clean.split("/").pop() || "";
  if (isFileKey && leaf.includes(".")) return clean;
  return `${clean}/${filename}`;
}

/** Render the live preview list of RomM firmware files and their mapped output paths. */
function renderBiosPreview() {
  const t = T();
  const p = S.biosPreset;
  const retained = getBiosRetainedSet();
  const fwByPlat = S.state?.firmwares_by_platform || {};
  const mapName = $("biosMapping").value || "";
  const mapEntry = mapName ? (S.state?.mappings || []).find((m) => m.name === mapName) : null;
  const mapObj = {};
  for (const row of (mapEntry?.rows || [])) {
    if (row.romm_slug && row.target_dir) mapObj[row.romm_slug] = row.target_dir;
  }

  const lines = [];
  const excluded = [];
  for (const slug of Array.from(retained).sort()) {
    for (const fw of (fwByPlat[slug] || [])) {
      const fileKey = `${slug}/${fw.file_name}`;
      let isFileKey = false;
      let target = ".";
      if (mapName) {
        if (Object.prototype.hasOwnProperty.call(mapObj, fileKey)) {
          isFileKey = true;
          target = mapObj[fileKey];
        } else if (Object.prototype.hasOwnProperty.call(mapObj, slug)) {
          target = mapObj[slug];
        }
      }
      const rel = _resolveBiosPreviewRel(isFileKey, target, fw.file_name);
      if (rel === null) {
        excluded.push(`[${slug}]  ${fw.file_name}  ✕  ${t.biosExcludedTag}`);
        continue;
      }
      const kb = fw.file_size_bytes ? ` (${Math.max(1, Math.round(fw.file_size_bytes / 1024))} KB)` : "";
      const renamedNote = rel.split("/").pop() !== fw.file_name ? `  (${fw.file_name})` : "";
      lines.push(`[${slug}]  →  ${rel}${renamedNote}${kb}`);
    }
  }
  const cntText = tf("biosFilesCount", { n: lines.length }) + (excluded.length ? ` · ${tf("biosExcludedCount", { n: excluded.length })}` : "");
  $("biosPreviewCount").textContent = cntText;
  const allLines = excluded.length ? [...lines, "", ...excluded] : lines;
  $("biosPreviewList").textContent = allLines.length ? allLines.join("\n") : t.biosPreviewEmpty;
}

/** Read all BIOS editor DOM inputs back into `S.biosPreset`. */
function collectBiosForm() {
  const p = S.biosPreset;
  const rawSlug = $("biosId").value.trim();
  p.id = buildPrefixedId(rawSlug, "bios");
  p.kind = "bios";
  p.name = $("biosName").value.trim() || stripPresetPrefix(p.id);
  p.os_mapping = $("biosMapping").value;
  p.target_subdir = $("biosTarget").value.trim();
  p.prune_unmanaged = $("biosPrune").checked;
  return p;
}

/** Persist the current BIOS preset via `POST /api/presets` and reload global state. */
async function saveBiosPreset() {
  const data = await api("/api/presets", { method: "POST", body: JSON.stringify(collectBiosForm()) });
  S.biosPreset = data.preset;
  await loadState(true);
  toast(T().presetSaved, "ok");
  return data.preset;
}

/** Save the current BIOS preset and start an async dry-run or apply projection job. */
async function runBiosPreset(applyMode) {
  const t = T();
  if (S.activeJob) { toast(t.jobAlreadyRunning, "err"); return; }
  try {
    const saved = await saveBiosPreset();
    await startAndTrackProjection({
      kind: "bios",
      presetId: saved.id,
      applyMode,
      initialMsg: applyMode ? t.runningBiosApply : t.runningDry,
      prefix: "bios",
    });
  } catch (err) {
    $("biosReport").textContent = "ERROR: " + err.message;
    toast(err.message, "err");
  }
}

$("biosOnlyWithFw").addEventListener("change", renderBiosPlatforms);
$("biosMapping").addEventListener("change", () => { S.biosPreset.os_mapping = $("biosMapping").value; renderBiosPreview(); });
$("biosPlatMode").querySelectorAll("button").forEach((b) => {
  b.addEventListener("click", () => { S.biosPreset.platforms.mode = b.dataset.mode; renderBiosEditor(); });
});
$("btnBiosPlatAll").addEventListener("click", () => {
  const onlyFw = $("biosOnlyWithFw").checked;
  const list = (S.state?.platforms || []).filter((x) => !onlyFw || (x.firmware_count || 0) > 0).map((x) => x.slug);
  S.biosPreset.platforms.selected = list;
  renderBiosPlatforms();
});
$("btnBiosPlatNone").addEventListener("click", () => { S.biosPreset.platforms.selected = []; renderBiosPlatforms(); });
$("btnNewBiosPreset").addEventListener("click", () => newBiosPreset(true));
/** Duplicate the current BIOS preset under a fresh `-copy` ID without saving yet. */
function copyBiosPreset() {
  const t = T();
  const cur = collectBiosForm();
  const newId = buildPrefixedId(nextCopySlug(cur.id || "bios", "bios"), "bios");
  const clone = JSON.parse(JSON.stringify(cur));
  clone.id = newId;
  clone.name = `${cur.name || cur.id || "BIOS"} (${t.copySuffix})`;
  clone.target_subdir = cur.target_subdir ? `${cur.target_subdir} (${t.copySuffix})` : "";
  clone.inventory_exists = false;
  S.biosPreset = clone;
  renderBiosSidebar();
  renderBiosEditor();
  $("biosId").focus();
  $("biosId").select();
  toast(t.presetDuplicated, "ok");
}

$("btnSaveBios").addEventListener("click", () => saveBiosPreset().catch((e) => toast(e.message, "err")));
$("btnCopyBios").addEventListener("click", copyBiosPreset);
$("btnDryBios").addEventListener("click", () => runBiosPreset(false));
$("btnApplyBios").addEventListener("click", async () => {
  const t = T();
  const cur = collectBiosForm();
  const dry = cur.id ? S.lastDryRun.bios[cur.id] : null;
  const effects = [t.confirmBiosAdd, t.confirmBiosDel];
  if (cur.prune_unmanaged) effects.push(t.confirmBiosPrune);
  const ok = await openConfirmModal({
    title: t.confirmBiosTitle,
    meta: `Preset : ${cur.name || cur.id || "—"}
Target : BIOS/Projections/${cur.target_subdir || "?"}`,
    effects,
    bannerText: cur.prune_unmanaged ? t.confirmBiosPrune : "",
    bannerType: "warn",
    dryNoteText: dry ? tf("confirmDrySummary", { a: dry.adds, u: dry.updates, d: dry.deletes }) : t.confirmNoDryWarn,
    dryNoteType: dry && dry.deletes === 0 ? "ok" : "info",
    confirmLabel: t.modalConfirmApply,
    danger: Boolean(cur.prune_unmanaged || (dry && dry.deletes > 0)),
  });
  if (ok) runBiosPreset(true);
});
$("btnDeleteBios").addEventListener("click", async () => {
  if (!S.biosPreset?.id || !confirm(tf("confirmDelPreset", { id: S.biosPreset.id }))) return;
  try {
    await api(`/api/presets/${encodeURIComponent(S.biosPreset.id)}?kind=bios`, { method: "DELETE" });
    S.biosPreset = null;
    await loadState(false);
    toast(T().presetDeleted, "ok");
  } catch (e) { toast(e.message, "err"); }
});
