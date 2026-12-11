/* RetroBridge v0.9.0 — SFTP Deploy (rclone Push) Tab */
/* SPDX-License-Identifier: GPL-3.0-or-later — see LICENSE */

/** Apply localized EN/ES/FR labels and placeholders to all Deploy tab DOM elements. */
function applyDeployTranslations() {
  const t = T();
  $("lblDeployRomPresetsTitle").textContent = t.deployRomPresetsTitle;
  $("lblDeployBiosPresetsTitle").textContent = t.deployBiosPresetsTitle;
  $("btnNewDeployRom").textContent = t.newBtn;
  $("btnNewDeployBios").textContent = t.newBtn;
  $("btnSaveDeploy").textContent = t.saveBtn;
  $("btnCopyDeploy").textContent = t.copyBtn;
  $("btnTestDeploy").textContent = t.deployTestBtn;
  $("btnDryDeploy").textContent = t.deployDryBtn;
  $("btnPushDeploy").textContent = t.deployPushBtn;
  $("btnDeleteDeploy").textContent = t.deleteBtn;
  $("lblDeployId").textContent = t.deployIdLbl;
  $("lblDeployName").textContent = t.deployNameLbl;
  $("lblDeploySrcPreset").textContent = t.deploySrcPresetLbl;
  $("lblDeployRemote").textContent = t.deployRemoteLbl;
  $("lblDeploySentinel").textContent = t.deploySentinelLbl;
  $("lblDeployUser").textContent = t.deployUserLbl;
  $("lblDeployPass").textContent = t.deployPassLbl;
  $("lblDeployEpTitle").textContent = t.deployEpTitle;
  $("lblDeployEpHint").textContent = t.deployEpHint;
  $("lblDeployEpPrimary").textContent = t.deployEpPrimary;
  $("lblDeployEpSecondary").textContent = t.deployEpSecondary;
  $("lblDeployHost1").textContent = t.deployHostLbl;
  $("lblDeployPort1").textContent = t.deployPortLbl;
  $("lblDeployBw1").textContent = t.deployBwLbl;
  $("lblDeployHost2").textContent = t.deployHostLbl;
  $("lblDeployPort2").textContent = t.deployPortLbl;
  $("lblDeployBw2").textContent = t.deployBwLbl;
  $("lblDeployScope").textContent = t.deployScopeLbl;
  $("lblDeployOptTitle").textContent = t.deployOptTitle;
  $("lblDeployOptHint").textContent = t.deployOptHint;
  $("lblDeploySizeOnly").textContent = t.deploySizeOnly;
  $("lblDeployNoHash").textContent = t.deployNoHash;
  $("lblDeployDelMode").textContent = t.deployDelModeLbl;
  $("optDelAfter").textContent = t.deployDelAfter;
  $("optDelDuring").textContent = t.deployDelDuring;
  $("optDelNone").textContent = t.deployDelNone;
  $("lblDeployTransfers").textContent = t.deployTransfersLbl;
  $("lblDeployCheckers").textContent = t.deployCheckersLbl;
  $("lblDeployMaxDel").textContent = t.deployMaxDelLbl;
  $("lblDeployInheritProt").textContent = t.deployInheritProt;
  $("lblDeployLocalExcl").textContent = t.deployLocalExclLbl;
  $("lblDeployTemplates").textContent = t.deployTemplatesLbl;
  $("btnDeployTplAdd").textContent = t.deployTplAddBtn;
  $("btnDeployTplClear").textContent = t.toolClearDirBtn;
  $("lblDeployReportTitle").textContent = t.deployReportTitle;
}

/** Return a fresh SFTP deploy target preset with safe defaults (`rclone copy` for BIOS). */
function defaultDeployPreset(sourceKind = "rom") {
  const sk = sourceKind === "bios" ? "bios" : "rom";
  const srcPresets = (S.state?.presets || []).filter((p) => p.kind === sk && !p.error);
  return {
    schema_version: 1,
    kind: "deploy",
    id: "",
    name: T().deployNewTitle,
    source_kind: sk,
    source_preset_id: srcPresets[0]?.id || "",
    remote_path: sk === "bios" ? "/mnt/SDCARD/BIOS" : "/mnt/SDCARD/Roms",
    sentinel_subdir: "",
    username: "spruce",
    has_password: false,
    endpoints: {
      primary: { label: "LAN", host: "", port: 22, bwlimit: "" },
      secondary: { label: "Tailscale WAN", host: "", port: 22, bwlimit: "5M" },
      active: "primary",
    },
    rclone: {
      size_only: true,
      disable_hashcheck: true,
      transfers: 1,
      checkers: 4,
      delete_mode: sk === "bios" ? "none" : "after",
      max_delete: 50,
    },
    inherit_protected_dirs: sk === "rom",
    local_excludes: [],
    subfolders: [],
  };
}

/** Render a filtered list of ROM or BIOS deploy targets into a sidebar container. */
function _renderDeployListInto(containerId, items) {
  const el = $(containerId);
  if (!items.length) {
    el.innerHTML = `<div class="hint">—</div>`;
    return;
  }
  el.innerHTML = items.map((p) => {
    const active = S.deployPreset && S.deployPreset.id === p.id;
    const epKey = p.endpoints?.active || "primary";
    const ep = p.endpoints?.[epKey] || {};
    const hostTxt = ep.host ? `${ep.host}:${ep.port || 22}` : "—";
    return `
      <div class="list-item ${active ? "active" : ""}" data-id="${esc(p.id)}">
        <div class="title">${esc(p.name || stripPresetPrefix(p.id))}</div>
        <div class="sub">${esc(ep.label || epKey)} · ${esc(hostTxt)}</div>
      </div>
    `;
  }).join("");
  el.querySelectorAll(".list-item").forEach((it) => {
    it.addEventListener("click", () => selectDeployPreset(it.dataset.id));
  });
}

/** Refresh both ROMs Deploy and BIOS Deploy lists in the Tab 2 sidebar. */
function renderDeploySidebar() {
  const allDeploy = (S.state?.presets || []).filter((p) => p.kind === "deploy");
  const romTargets = allDeploy.filter((p) => (p.source_kind || "rom") !== "bios");
  const biosTargets = allDeploy.filter((p) => p.source_kind === "bios");
  _renderDeployListInto("deployRomList", romTargets);
  _renderDeployListInto("deployBiosList", biosTargets);
}

/** Create a new unsaved ROM or BIOS deploy target and focus its ID input. */
function newDeployPreset(sourceKind = "rom") {
  S.deployPreset = defaultDeployPreset(sourceKind);
  renderDeploySidebar();
  renderDeployEditor();
  $("deployId").focus();
}

/** Load a saved deploy target into `S.deployPreset` and refresh the editor. */
function selectDeployPreset(id) {
  const found = (S.state?.presets || []).find((p) => p.kind === "deploy" && p.id === id);
  if (!found) return;
  S.deployPreset = JSON.parse(JSON.stringify(found));
  renderDeploySidebar();
  renderDeployEditor();
  if (S.activeJob) _paintJobUI(S.activeJob);
}

/** Populate the linked projection preset dropdown and display its resolved source directory. */
function renderDeploySourceOptions() {
  const p = S.deployPreset;
  if (!p) return;
  const kind = p.source_kind === "bios" ? "bios" : "rom";
  const cands = (S.state?.presets || []).filter((x) => x.kind === kind && !x.error);
  const sel = $("deploySrcPreset");
  sel.innerHTML = cands.length
    ? cands.map((x) => `<option value="${esc(x.id)}">${esc(x.name || x.id)} (${esc(x.target_subdir)})</option>`).join("")
    : `<option value="">—</option>`;
  if (p.source_preset_id && cands.some((x) => x.id === p.source_preset_id)) {
    sel.value = p.source_preset_id;
  } else if (cands.length) {
    sel.value = cands[0].id;
    p.source_preset_id = cands[0].id;
  }
  const chosen = cands.find((x) => x.id === sel.value);
  const basePath = kind === "bios"
    ? (S.state?.paths?.bios_projections || "BIOS/Projections")
    : (S.state?.paths?.roms_projections || "ROMs/Projections");
  $("deployResolvedSrc").textContent = chosen
    ? `${basePath}/${chosen.target_subdir}`
    : "—";
}

// Populate optional subfolder push selector from the linked ROMs/BIOS projection on disk
function renderDeploySubfolders() {
  const t = T();
  const p = S.deployPreset;
  const sel = $("deploySubfolder");
  const prev = sel.value;
  const subs = p?.subfolders || [];
  sel.innerHTML =
    `<option value="">${esc(t.deployScopeAll)}</option>` +
    subs.map((s) => `<option value="${esc(s)}">${esc(s)}/</option>`).join("");
  if (prev && subs.includes(prev)) sel.value = prev;
}

/** Highlight the active endpoint card (`primary` LAN vs `secondary` Tailscale WAN). */
function renderDeployEndpointHighlight() {
  const active = document.querySelector('input[name="deployActiveEp"]:checked')?.value || "primary";
  $("deployEpCardPrimary").classList.toggle("active", active === "primary");
  $("deployEpCardSecondary").classList.toggle("active", active === "secondary");
}

/** Populate the local exclusion template selector from `/data/deploy-templates/*.txt`. */
function renderDeployTemplates() {
  const templates = S.state?.deploy_exclude_templates || {};
  const sel = $("deployTemplateSelect");
  if (!sel) return;
  const prev = sel.value || "";
  sel.innerHTML = Object.entries(templates)
    .map(([k, v]) => `<option value="${esc(k)}"${k === prev ? " selected" : ""}>${esc(v.label)}</option>`)
    .join("");
}

/** Populate all Deploy tab form fields, endpoints, rclone options, and exclusion previews. */
function renderDeployEditor() {
  const t = T();
  const p = S.deployPreset;
  if (!p) return;

  applyDeployTranslations();

  const isBios = p.source_kind === "bios";
  const rcStatus = S.state?.rclone;
  const rcWarn = $("deployRcloneWarn");
  if (rcStatus && !rcStatus.available) {
    rcWarn.textContent = t.deployRcloneMissing;
    rcWarn.classList.add("show");
  } else {
    rcWarn.classList.remove("show");
  }

  // Prominent Type Banner & Prefix Lock
  const banner = $("deployTypeBanner");
  banner.className = `deploy-type-banner ${isBios ? "type-bios" : "type-rom"}`;
  $("deployTypeBannerText").textContent = isBios ? t.deployTypeBiosBanner : t.deployTypeRomBanner;
  $("deployTypeBannerHint").textContent = isBios ? t.deployTypeBiosHint : t.deployTypeRomHint;
  $("deployIdPrefix").textContent = prefixFor("deploy", isBios ? "bios" : "rom");
  $("btnConvertDeploy").textContent = isBios ? t.deployConvertToRom : t.deployConvertToBios;
  $("deployInheritProtWrap").style.display = isBios ? "none" : "block";
  $("deployRemote").placeholder = isBios ? "/storage/SDCARD_ID/RetroArch/system" : "/storage/SDCARD_ID/ROMs";

  $("deployEditorTitle").textContent = p.name || stripPresetPrefix(p.id) || t.deployNewTitle;
  $("deployId").value = stripPresetPrefix(p.id || "");
  $("deployName").value = p.name || "";
  renderDeploySourceOptions();
  $("deployRemote").value = p.remote_path || "";
  $("deploySentinel").value = p.sentinel_subdir || "";
  $("deployUser").value = p.username || "";
  $("deployPass").value = "";

  const pBadge = $("deployPassBadge");
  if (p.has_password) {
    pBadge.textContent = t.deployPassSaved;
    pBadge.className = "status-pill status-ok";
  } else {
    pBadge.textContent = t.deployPassMissing;
    pBadge.className = "status-pill status-warn";
  }

  const ep1 = p.endpoints?.primary || { host: "", port: 22, bwlimit: "" };
  const ep2 = p.endpoints?.secondary || { host: "", port: 22, bwlimit: "" };
  $("deployHost1").value = ep1.host || "";
  $("deployPort1").value = ep1.port || 22;
  $("deployBw1").value = ep1.bwlimit || "";
  $("deployHost2").value = ep2.host || "";
  $("deployPort2").value = ep2.port || 22;
  $("deployBw2").value = ep2.bwlimit || "";

  const activeEp = p.endpoints?.active === "secondary" ? "secondary" : "primary";
  document.querySelectorAll('input[name="deployActiveEp"]').forEach((r) => { r.checked = (r.value === activeEp); });
  renderDeployEndpointHighlight();

  const rc = p.rclone || {};
  $("deploySizeOnly").checked = rc.size_only !== false;
  $("deployNoHash").checked = rc.disable_hashcheck !== false;
  $("deployDelMode").value = rc.delete_mode || (isBios ? "none" : "after");
  $("deployTransfers").value = rc.transfers || 1;
  $("deployCheckers").value = rc.checkers || 4;
  $("deployMaxDel").value = rc.max_delete ?? 50;

  $("deployInheritProt").checked = !isBios && p.inherit_protected_dirs !== false;
  $("deployLocalExcl").value = (p.local_excludes || []).join("\n");

  const inherited = p.effective_excludes?.inherited || [];
  $("deployInheritedPreview").textContent = inherited.length
    ? inherited.join("   ")
    : "(none — or subfolder push)";

  renderDeploySubfolders();
  renderDeployTemplates();
}

/** Read Deploy tab form inputs (including optional new password) into a clean API payload. */
function collectDeployForm() {
  const p = S.deployPreset || defaultDeployPreset("rom");
  const sk = p.source_kind === "bios" ? "bios" : "rom";
  const activeEp = document.querySelector('input[name="deployActiveEp"]:checked')?.value || "primary";
  const payload = {
    schema_version: 1,
    kind: "deploy",
    id: buildPrefixedId($("deployId").value.trim(), "deploy", sk),
    name: $("deployName").value.trim(),
    source_kind: sk,
    source_preset_id: $("deploySrcPreset").value,
    remote_path: $("deployRemote").value.trim(),
    sentinel_subdir: $("deploySentinel").value.trim(),
    username: $("deployUser").value.trim(),
    endpoints: {
      primary: {
        label: "LAN",
        host: $("deployHost1").value.trim(),
        port: Number($("deployPort1").value) || 22,
        bwlimit: $("deployBw1").value.trim(),
      },
      secondary: {
        label: "Tailscale WAN",
        host: $("deployHost2").value.trim(),
        port: Number($("deployPort2").value) || 22,
        bwlimit: $("deployBw2").value.trim(),
      },
      active: activeEp,
    },
    rclone: {
      size_only: $("deploySizeOnly").checked,
      disable_hashcheck: $("deployNoHash").checked,
      delete_mode: $("deployDelMode").value,
      transfers: Number($("deployTransfers").value) || 1,
      checkers: Number($("deployCheckers").value) || 4,
      max_delete: Number($("deployMaxDel").value) || 0,
    },
    inherit_protected_dirs: sk === "rom" && $("deployInheritProt").checked,
    local_excludes: $("deployLocalExcl").value.split(/\r?\n/).map((x) => x.trim()).filter(Boolean),
  };
  const newPass = $("deployPass").value;
  if (newPass) payload.password = newPass;
  else if (p._copy_password_from) payload.copy_password_from = p._copy_password_from;
  return payload;
}

/** Persist the current SFTP deploy target via `POST /api/presets` and refresh state. */
async function saveDeployPreset() {
  const data = await api("/api/presets", { method: "POST", body: JSON.stringify(collectDeployForm()) });
  S.deployPreset = data.preset;
  await loadState(true);
  toast(T().presetSaved, "ok");
  return data.preset;
}

/** Duplicate the current deploy target of the same kind, preserving server-side password copy metadata. */
function copyDeployPreset() {
  const t = T();
  const cur = collectDeployForm();
  const sk = cur.source_kind === "bios" ? "bios" : "rom";
  const prevId = S.deployPreset?.id || cur.id || "";
  const prevHasPass = Boolean(S.deployPreset?.has_password);
  const newSlug = nextCopySlug(prevId || "target", "deploy", sk);
  const clone = JSON.parse(JSON.stringify(cur));
  clone.id = buildPrefixedId(newSlug, "deploy", sk);
  clone.name = `${cur.name || stripPresetPrefix(prevId) || "Target"} (${t.copySuffix})`;
  clone.has_password = prevHasPass;
  if (prevHasPass && prevId) clone._copy_password_from = prevId;
  clone.subfolders = S.deployPreset?.subfolders || [];
  clone.effective_excludes = S.deployPreset?.effective_excludes || { inherited: [] };
  S.deployPreset = clone;
  renderDeploySidebar();
  renderDeployEditor();
  $("deployId").focus();
  $("deployId").select();
  toast(t.deployDuplicated, "ok");
}

/** Clone a ROM deploy target into a BIOS target (or vice versa), preserving credentials and resetting paths safely. */
function convertDeployPreset() {
  const t = T();
  const cur = collectDeployForm();
  const prevId = S.deployPreset?.id || cur.id || "";
  const prevHasPass = Boolean(S.deployPreset?.has_password);
  const targetSk = cur.source_kind === "bios" ? "rom" : "bios";
  const baseSlug = stripPresetPrefix(prevId || "console") || "console";

  // Pick a non-colliding ID for the converted target (reuse same slug if free!)
  const pfx = prefixFor("deploy", targetSk);
  const existing = new Set((S.state?.presets || []).map((p) => p.id));
  const finalId = existing.has(pfx + baseSlug)
    ? buildPrefixedId(nextCopySlug(baseSlug, "deploy", targetSk), "deploy", targetSk)
    : pfx + baseSlug;

  // Try to auto-match the projection preset with the same slug
  const wantedSrcId = buildPrefixedId(baseSlug, targetSk);
  const matchingSrc = (S.state?.presets || []).find((p) => p.kind === targetSk && p.id === wantedSrcId);
  const fallbackSrc = (S.state?.presets || []).find((p) => p.kind === targetSk && !p.error);

  const cleanName = (cur.name || baseSlug).replace(/\s*\((?:ROMs|BIOS)\)\s*$/i, "").trim();
  const clone = JSON.parse(JSON.stringify(cur));
  clone.id = finalId;
  clone.source_kind = targetSk;
  clone.source_preset_id = matchingSrc?.id || fallbackSrc?.id || "";
  clone.name = `${cleanName} (${targetSk === "bios" ? "BIOS" : "ROMs"})`;
  // Safety: force user to enter the right remote path & clear incompatible excludes
  clone.remote_path = "";
  clone.sentinel_subdir = "";
  clone.local_excludes = [];
  clone.inherit_protected_dirs = targetSk === "rom";
  clone.rclone.delete_mode = targetSk === "bios" ? "none" : "after";
  clone.has_password = prevHasPass;
  if (prevHasPass && prevId) clone._copy_password_from = prevId;
  clone.subfolders = [];
  clone.effective_excludes = { inherited: [] };

  S.deployPreset = clone;
  renderDeploySidebar();
  renderDeployEditor();
  $("deployRemote").focus();
  toast(targetSk === "bios" ? t.deployConvertedToBios : t.deployConvertedToRom, "ok");
}

/** Save the current deploy target and run a synchronous SFTP connectivity + sentinel check. */
async function testDeploySftp() {
  const t = T();
  if (S.activeJob) { toast(t.jobAlreadyRunning, "err"); return; }
  try {
    const saved = await saveDeployPreset();
    const ep = document.querySelector('input[name="deployActiveEp"]:checked')?.value || "primary";
    $("deployReport").textContent = t.deployTesting;
    $("deployReportBadges").textContent = t.deployTesting;
    const res = await api(`/api/deploy/${encodeURIComponent(saved.id)}/test`, {
      method: "POST",
      body: JSON.stringify({ endpoint: ep }),
    });
    if (res.ok) {
      const msg = `OK · sftp://${res.host}:${res.port}${res.remote_path} · ${res.dirs_count} folders · ${res.latency_ms}ms`;
      $("deployReportBadges").textContent = msg;
      $("deployReport").textContent =
        `=== [SFTP TEST OK] ${saved.name || saved.id} ===\n` +
        `Endpoint : ${res.endpoint} (${res.host}:${res.port})\n` +
        `Remote   : ${res.remote_path} (${res.dirs_count} subfolder(s))\n` +
        `Latency  : ${res.latency_ms} ms\n` +
        (res.sentinel_subdir ? `Sentinel : ${res.sentinel_subdir} (${res.sentinel_ok ? "OK" : "NOT FOUND"})\n` : "") +
        (res.sample_dirs?.length ? `\nSample folders:\n  ${res.sample_dirs.join(", ")}` : "");
      toast(res.sentinel_ok === false ? "SFTP OK (sentinel missing!)" : "SFTP OK", res.sentinel_ok === false ? "err" : "ok");
    } else {
      $("deployReportBadges").textContent = `FAIL (${res.latency_ms}ms)`;
      $("deployReport").textContent = `=== [SFTP TEST FAIL] ===\n${res.host}:${res.port}${res.remote_path}\n\n${res.error || ""}`;
      toast("SFTP test failed", "err");
    }
  } catch (err) {
    $("deployReport").textContent = "ERROR: " + err.message;
    toast(err.message, "err");
  }
}

/** Save the current deploy target and launch an async `rclone` dry-run or live SFTP push job. */
async function runDeployJob(applyMode) {
  const t = T();
  if (S.activeJob) { toast(t.jobAlreadyRunning, "err"); return; }
  try {
    const saved = await saveDeployPreset();
    const epKey = document.querySelector('input[name="deployActiveEp"]:checked')?.value || "primary";
    const ep = saved.endpoints?.[epKey] || {};
    const sub = $("deploySubfolder").value || "";
    const delMode = saved.rclone?.delete_mode || (saved.source_kind === "bios" ? "none" : "after");
    const maxDel = saved.rclone?.max_delete ?? 50;
    const remoteFull = sub ? `${saved.remote_path.replace(/\/+$/, "")}/${sub}` : saved.remote_path;

    if (applyMode) {
      const dryKey = `${saved.id}|${epKey}|${sub}`;
      const dry = S.lastDryRun.deploy[dryKey] || null;
      const canDelete = delMode !== "none";
      const ok = await openConfirmModal({
        title: t.confirmDeployTitle,
        meta:
          `Target : ${saved.name || saved.id} [${saved.source_kind.toUpperCase()}]\n` +
          `Source : ${$("deployResolvedSrc").textContent || saved.source_preset_id}${sub ? "/" + sub : ""}\n` +
          `Remote : sftp://${ep.host}:${ep.port}${remoteFull}`,
        effects: [t.confirmDeployAdd],
        bannerText: canDelete ? tf("confirmDeployDelWarn", { flag: delMode === "during" ? "--delete-during" : "--delete-after", maxDel: maxDel || t.noLimit }) : t.confirmDeployNoDel,
        bannerType: canDelete ? "warn" : "ok",
        dryNoteText: dry ? tf("confirmDrySummary", { a: dry.adds, u: dry.updates, d: dry.deletes }) : t.confirmNoDryWarn,
        dryNoteType: dry && dry.deletes === 0 ? "ok" : "info",
        confirmLabel: t.modalConfirmPush,
        danger: canDelete,
      });
      if (!ok) return;
    }

    $("deployDelWarn").classList.remove("show");
    $("deployReport").textContent = applyMode ? t.deployPushBtn + "…" : t.deployDryBtn + "…";
    const start = await api(
      `/api/deploy/${encodeURIComponent(saved.id)}/${applyMode ? "push" : "dry-run"}?lang=${encodeURIComponent(S.lang)}`,
      { method: "POST", body: JSON.stringify({ subfolder: sub, endpoint: epKey }) }
    );
    await attachToRunningJob(start);
  } catch (err) {
    $("deployReport").textContent = "ERROR: " + err.message;
    toast(err.message, "err");
  }
}

$("deploySrcPreset").addEventListener("change", () => {
  if (S.deployPreset) S.deployPreset.source_preset_id = $("deploySrcPreset").value;
  renderDeploySourceOptions();
});
document.querySelectorAll('input[name="deployActiveEp"]').forEach((r) => {
  r.addEventListener("change", renderDeployEndpointHighlight);
});
$("btnNewDeployRom").addEventListener("click", () => newDeployPreset("rom"));
$("btnNewDeployBios").addEventListener("click", () => newDeployPreset("bios"));
$("btnSaveDeploy").addEventListener("click", () => saveDeployPreset().catch((e) => toast(e.message, "err")));
$("btnCopyDeploy").addEventListener("click", copyDeployPreset);
$("btnConvertDeploy").addEventListener("click", convertDeployPreset);
$("btnTestDeploy").addEventListener("click", testDeploySftp);
$("btnDryDeploy").addEventListener("click", () => runDeployJob(false));
$("btnPushDeploy").addEventListener("click", () => runDeployJob(true));
$("btnDeleteDeploy").addEventListener("click", async () => {
  if (!S.deployPreset?.id) return;
  if (!confirm(tf("confirmDelPreset", { id: S.deployPreset.id }))) return;
  try {
    await api(`/api/presets/${encodeURIComponent(S.deployPreset.id)}?kind=deploy`, { method: "DELETE" });
    S.deployPreset = null;
    await loadState(false);
    toast(T().presetDeleted, "ok");
  } catch (e) { toast(e.message, "err"); }
});

$("btnDeployTplAdd").addEventListener("click", () => {
  const templates = S.state?.deploy_exclude_templates || {};
  const key = $("deployTemplateSelect").value;
  const tpl = templates[key];
  if (!tpl) return;
  const cur = $("deployLocalExcl").value.split(/\r?\n/).map((x) => x.trim()).filter(Boolean);
  const merged = Array.from(new Set([...cur, ...tpl.patterns]));
  $("deployLocalExcl").value = merged.join("\n");
  toast(`${tpl.label} (+${tpl.patterns.length})`, "ok");
});

$("btnDeployTplClear").addEventListener("click", () => {
  $("deployLocalExcl").value = "";
  toast(T().deployTplClearedToast, "ok");
});
