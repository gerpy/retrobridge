/* RetroBridge v0.9.0 — OS Mappings & Protected Folders Tab */
/* SPDX-License-Identifier: GPL-3.0-or-later — see LICENSE */

function _mappingPrefix(kind) {
  return kind === "bios" ? "bios-" : "roms-";
}

function _stripMappingName(filename, kind) {
  const pfx = _mappingPrefix(kind);
  let s = String(filename || "").trim().replace(/\.tsv$/i, "");
  if (s.toLowerCase().startsWith(pfx)) s = s.slice(pfx.length);
  return s;
}

function _buildMappingFilename(slug, kind) {
  const clean = _stripMappingName(slug, kind);
  return clean ? `${_mappingPrefix(kind)}${clean}.tsv` : "";
}

function _nextCopyMappingSlug(filename, kind) {
  const base = _stripMappingName(filename, kind).replace(/-copy\d*$/i, "") || "custom";
  const existing = new Set((S.state?.mappings || []).map((m) => m.name.toLowerCase()));
  let cand = `${base}-copy`;
  let idx = 2;
  while (existing.has(_buildMappingFilename(cand, kind).toLowerCase())) {
    cand = `${base}-copy${idx}`;
    idx += 1;
  }
  return cand;
}

function renderMappingSidebar() {
  const all = S.state?.mappings || [];
  const renderList = (elId, kind) => {
    const items = all.filter((m) => m.kind === kind);
    const el = $(elId);
    if (!items.length) { el.innerHTML = `<div class="hint">—</div>`; return; }
    el.innerHTML = items.map((m) => `
      <button type="button" class="list-item ${S.mappingMode === "tsv" && S.mapping?.name === m.name ? "active" : ""}" data-name="${esc(m.name)}">
        <div class="title">${esc(m.name)}</div>
        <div class="sub">${m.count}</div>
      </button>
    `).join("");
    el.querySelectorAll(".list-item").forEach((b) =>
      b.addEventListener("click", () => selectMapping(b.dataset.name))
    );
  };
  renderList("romMappingList", "rom");
  renderList("biosMappingList", "bios");

  const pd = S.state?.protected_dirs || { name: "protected-dirs.txt", patterns: [] };
  const activePd = S.mappingMode === "protected";
  $("protectedDirsSidebar").innerHTML = `
    <button type="button" class="list-item ${activePd ? "active" : ""}" id="btnSelectProtectedDirs">
      <div class="title">${esc(pd.name || "protected-dirs.txt")}</div>
      <div class="sub">${esc(tf("protectSummary", { s: (pd.sections || []).length, p: (pd.patterns || []).length }))}</div>
    </button>
  `;
  $("btnSelectProtectedDirs").addEventListener("click", selectProtectedDirs);
}

function selectMapping(name) {
  const found = (S.state?.mappings || []).find((m) => m.name === name);
  if (!found) return;
  S.mappingMode = "tsv";
  S.mapping = JSON.parse(JSON.stringify(found));
  renderMappingSidebar();
  renderMappingEditor();
}

function selectProtectedDirs() {
  const t = T();
  const pd = S.state?.protected_dirs || { name: "protected-dirs.txt", content: "" };
  S.mappingMode = "protected";
  renderMappingSidebar();

  const banner = $("mapTypeBanner");
  banner.className = "deploy-type-banner type-protect";
  $("mapTypeBannerText").textContent = t.mapTypeProtBanner;
  $("mapTypeBannerHint").textContent = t.protectHint;

  $("mapEditorTitle").textContent = t.protectTitle;
  $("mapTsvBody").style.display = "none";
  $("protectedDirsBody").style.display = "block";
  $("btnCopyMap").style.display = "none";
  $("btnAddMapRow").style.display = "none";
  $("btnDeleteMap").style.display = "none";
  $("btnResetMap").style.display = "none";
  $("btnResetProt").style.display = "inline-flex";
  $("protectedDirsText").value = pd.content || "";
}

function createNewMapping(kind) {
  const k = kind === "bios" ? "bios" : "rom";
  S.mappingMode = "tsv";
  S.mapping = {
    name: _buildMappingFilename("custom", k),
    kind: k,
    rows: [{ romm_slug: "psx", target_dir: k === "bios" ? "." : "psx", category: k === "bios" ? "bios" : "console" }],
    comments: [],
  };
  $("mapSearch").value = "";
  renderMappingSidebar();
  renderMappingEditor();
  $("mapNameSlug").focus();
  $("mapNameSlug").select();
  toast(T().mapNewToast, "ok");
}

function copyCurrentMapping() {
  if (S.mappingMode !== "tsv" || !S.mapping) return;
  const k = S.mapping.kind === "bios" ? "bios" : "rom";
  const curSlug = $("mapNameSlug").value.trim() || _stripMappingName(S.mapping.name, k);
  const newSlug = _nextCopyMappingSlug(curSlug, k);
  const clone = JSON.parse(JSON.stringify(S.mapping));
  clone.kind = k;
  clone.name = _buildMappingFilename(newSlug, k);
  S.mapping = clone;
  renderMappingSidebar();
  renderMappingEditor();
  $("mapNameSlug").focus();
  $("mapNameSlug").select();
  toast(T().mapDuplicated, "ok");
}

function renderMappingEditor() {
  if (S.mappingMode === "protected") {
    selectProtectedDirs();
    return;
  }
  const t = T();
  const m = S.mapping;
  if (!m) return;

  const isBios = m.kind === "bios";
  const banner = $("mapTypeBanner");
  banner.className = `deploy-type-banner ${isBios ? "type-bios" : "type-rom"}`;
  $("mapTypeBannerText").textContent = isBios ? t.mapTypeBiosBanner : t.mapTypeRomBanner;
  $("mapTypeBannerHint").textContent = isBios ? t.mapHintBios : t.mapHintRom;

  $("mapTsvBody").style.display = "block";
  $("protectedDirsBody").style.display = "none";
  $("btnCopyMap").style.display = "inline-flex";
  $("btnAddMapRow").style.display = "inline-flex";
  $("btnDeleteMap").style.display = "inline-flex";
  $("btnResetMap").style.display = m.has_default ? "inline-flex" : "none";
  $("btnResetProt").style.display = "none";

  $("mapNamePrefix").textContent = _mappingPrefix(m.kind);
  $("mapNameSlug").value = _stripMappingName(m.name, m.kind);
  $("mapEditorTitle").textContent = m.name;
  $("thCol1").textContent = isBios ? "romm_slug / file ↕" : "romm_slug ↕";
  $("thCol2").textContent = isBios ? "target_subdir ↕" : "target_dir ↕";
  $("mapCommentInfo").value = tf("mapCommentCount", { n: (m.comments || []).length });

  const q = ($("mapSearch").value || "").trim().toLowerCase();
  const indexed = m.rows.map((r, i) => ({ ...r, _i: i }));
  const filtered = q
    ? indexed.filter((r) =>
        r.romm_slug.toLowerCase().includes(q) ||
        r.target_dir.toLowerCase().includes(q) ||
        (r.category || "").toLowerCase().includes(q)
      )
    : indexed;

  const { col, dir } = S.mapSort;
  filtered.sort((a, b) => String(a[col] || "").localeCompare(String(b[col] || "")) * dir);

  $("mapTableBody").innerHTML = filtered.map((r) => `
    <tr data-idx="${r._i}">
      <td><input type="text" class="m-slug" value="${esc(r.romm_slug)}"></td>
      <td><input type="text" class="m-tdir" value="${esc(r.target_dir)}"></td>
      <td><input type="text" class="m-cat" value="${esc(r.category || "")}"></td>
      <td><button type="button" class="btn-danger btn-sm m-del">×</button></td>
    </tr>
  `).join("");

  $("mapTableBody").querySelectorAll("tr").forEach((tr) => {
    const idx = Number(tr.dataset.idx);
    tr.querySelector(".m-slug").addEventListener("input", (e) => { m.rows[idx].romm_slug = e.target.value; });
    tr.querySelector(".m-tdir").addEventListener("input", (e) => { m.rows[idx].target_dir = e.target.value; });
    tr.querySelector(".m-cat").addEventListener("input", (e) => { m.rows[idx].category = e.target.value; });
    tr.querySelector(".m-del").addEventListener("click", () => { m.rows.splice(idx, 1); renderMappingEditor(); });
  });
}

$("mapSearch").addEventListener("input", renderMappingEditor);
$("mapNameSlug").addEventListener("input", () => {
  if (!S.mapping || S.mappingMode !== "tsv") return;
  const fname = _buildMappingFilename($("mapNameSlug").value, S.mapping.kind);
  if (fname) {
    S.mapping.name = fname;
    $("mapEditorTitle").textContent = fname;
  }
});
document.querySelectorAll("table.map-table th[data-sort]").forEach((th) => {
  th.addEventListener("click", () => {
    const col = th.dataset.sort;
    S.mapSort.dir = S.mapSort.col === col ? -S.mapSort.dir : 1;
    S.mapSort.col = col;
    renderMappingEditor();
  });
});
$("btnNewRomMap").addEventListener("click", () => createNewMapping("rom"));
$("btnNewBiosMap").addEventListener("click", () => createNewMapping("bios"));
$("btnCopyMap").addEventListener("click", copyCurrentMapping);
$("btnResetMap").addEventListener("click", async () => {
  if (!S.mapping || S.mappingMode !== "tsv" || !S.mapping.has_default) return;
  if (!confirm(tf("confirmResetMap", { name: S.mapping.name }))) return;
  try {
    const res = await api(`/api/mappings/${encodeURIComponent(S.mapping.name)}/reset`, { method: "POST", body: "{}" });
    S.mapping = res.mapping;
    await loadState(true);
    toast(tf("mapResetOk", { name: res.mapping.name }), "ok");
  } catch (e) { toast(e.message, "err"); }
});
$("btnResetProt").addEventListener("click", async () => {
  if (!confirm(T().confirmResetProt)) return;
  try {
    await api("/api/protected-dirs/reset", { method: "POST" });
    await loadState(true);
    selectProtectedDirs();
    toast(T().protResetOk, "ok");
  } catch (e) { toast(e.message, "err"); }
});
$("btnAddMapRow").addEventListener("click", () => {
  if (!S.mapping) return;
  S.mapping.rows.unshift({ romm_slug: "", target_dir: S.mapping.kind === "bios" ? "." : "", category: S.mapping.kind === "bios" ? "bios" : "console" });
  $("mapSearch").value = "";
  renderMappingEditor();
});
$("btnSaveMap").addEventListener("click", async () => {
  if (S.mappingMode === "protected") {
    try {
      await api("/api/protected-dirs", {
        method: "POST",
        body: JSON.stringify({ content: $("protectedDirsText").value }),
      });
      await loadState(true);
      selectProtectedDirs();
      toast(T().protectSaved, "ok");
    } catch (e) { toast(e.message, "err"); }
    return;
  }
  if (!S.mapping) return;
  const targetName = _buildMappingFilename($("mapNameSlug").value, S.mapping.kind);
  if (!targetName) {
    toast("Filename is required", "err");
    $("mapNameSlug").focus();
    return;
  }
  try {
    const res = await api("/api/mappings", {
      method: "POST",
      body: JSON.stringify({
        name: targetName,
        kind: S.mapping.kind,
        rows: S.mapping.rows,
        comments: S.mapping.comments || [],
      }),
    });
    S.mapping = res.mapping;
    await loadState(true);
    toast(tf("mapSaved", { name: res.mapping.name }), "ok");
  } catch (e) { toast(e.message, "err"); }
});
$("btnDeleteMap").addEventListener("click", async () => {
  if (!S.mapping || !confirm(tf("confirmDelMap", { name: S.mapping.name }))) return;
  try {
    await api(`/api/mappings/${encodeURIComponent(S.mapping.name)}`, { method: "DELETE" });
    S.mapping = null;
    await loadState(false);
    toast(T().mapDeleted, "ok");
  } catch (e) { toast(e.message, "err"); }
});
