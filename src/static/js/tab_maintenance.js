/* RetroBridge v0.9.0 — Maintenance Tab UI (backed by app/tabs/maintenance.py) */
/* SPDX-License-Identifier: GPL-3.0-or-later — see LICENSE */
/* ==================== TAB MAINTENANCE ==================== */
// Render the 8-point Health Audit cards with per-check re-test buttons
function renderDiagnosticsGrid() {
  const t = T();
  const meta = S.state?.audit_meta || [];
  const results = S.diagResults;

  const statuses = meta.map((m) => results[m.id]?.status).filter(Boolean);
  const ov = $("diagOverall");
  if (!statuses.length) {
    ov.textContent = t.diagNotRun; ov.className = "status-pill status-warn";
  } else if (statuses.includes("fail")) {
    ov.textContent = t.diagFail; ov.className = "status-pill status-fail";
  } else if (statuses.includes("warn")) {
    ov.textContent = t.diagWarn; ov.className = "status-pill status-warn";
  } else {
    ov.textContent = t.diagOk; ov.className = "status-pill status-ok";
  }

  $("diagGrid").innerHTML = meta.map((m) => {
    const r = results[m.id];
    const st = r ? r.status : "idle";
    const badge = r
      ? `<span class="status-pill status-${st}">${st.toUpperCase()}</span>`
      : `<span class="pill">${esc(t.pendingBadge)}</span>`;
    return `
      <div class="diag-card st-${st}" data-cid="${esc(m.id)}">
        <div class="diag-top">
          <div style="min-width:0; flex:1;">
            <div class="diag-title">${esc(m.title)}</div>
            <div class="diag-desc">${esc(m.desc)}</div>
          </div>
          <div class="btn-row">
            ${badge}
            <button type="button" class="btn-soft btn-sm btn-run-one" data-cid="${esc(m.id)}">${esc(t.testOneBtn)}</button>
          </div>
        </div>
        ${r ? `<div class="diag-summary">${esc(r.summary)}</div>` : ""}
        ${r && r.details?.length ? `<pre class="diag-details">${esc(r.details.join("\n"))}</pre>` : ""}
      </div>
    `;
  }).join("");

  $("diagGrid").querySelectorAll(".btn-run-one").forEach((btn) => {
    btn.addEventListener("click", () => runAudit(btn.dataset.cid, btn));
  });
}

/** Run the full 8-point Health Audit (or a single check card) and render diagnostic results. */
async function runAudit(checkId = null, triggerBtn = null, silent = false) {
  const t = T();
  if (triggerBtn) { triggerBtn.disabled = true; triggerBtn.textContent = t.testingBtn; }
  try {
    const qs = new URLSearchParams({ lang: S.lang });
    if (checkId) qs.set("check", checkId);
    const rep = await api(`/api/maintenance/audit?${qs.toString()}`);
    for (const c of (rep.checks || [])) S.diagResults[c.id] = c;
    renderDiagnosticsGrid();
    await loadLogs();
    if (!silent) {
      toast(checkId ? tf("checkDone", { id: checkId }) : t.auditDone, rep.overall === "fail" ? "err" : "ok");
    }
  } catch (e) {
    if (!silent) toast(e.message, "err");
  } finally {
    if (triggerBtn) { triggerBtn.disabled = false; triggerBtn.textContent = checkId ? t.testOneBtn : t.runFullAudit; }
  }
}

/** Fetch and display the requested tail of `/data/retrobridge.log`. */
async function loadLogs() {
  const t = T();
  const tail = $("logTailSelect").value || "250";
  try {
    const data = await api(`/api/maintenance/logs?tail=${encodeURIComponent(tail)}`);
    const kb = (data.size_bytes / 1024).toFixed(1);
    $("logsMeta").textContent = tf("logsMetaFmt", { shown: data.lines.length, total: data.total_lines, kb });
    const pre = $("diagLogsPre");
    pre.textContent = data.lines.length ? data.lines.join("\n") : t.logsEmpty;
    pre.scrollTop = pre.scrollHeight;
  } catch (e) {
    $("logsMeta").textContent = e.message;
  }
}

$("btnRunAllAudit").addEventListener("click", (e) => runAudit(null, e.currentTarget));
$("logTailSelect").addEventListener("change", loadLogs);
$("btnRefreshLogs").addEventListener("click", loadLogs);
$("btnClearLogs").addEventListener("click", async () => {
  if (!confirm(T().confirmClearLogs)) return;
  try {
    await api("/api/maintenance/logs", { method: "DELETE" });
    await loadLogs();
    toast(T().logsCleared, "ok");
  } catch (e) { toast(e.message, "err"); }
});
$("btnRefresh").addEventListener("click", () => loadState(true).then(() => toast(T().catalogRefreshed, "ok")));


/** Refresh active job status, lock counters, temporary files count, and recent job history. */
async function loadMaintenanceStatus() {
  const t = T();
  try {
    const st = await api("/api/maintenance/status");
    const runEl = $("maintRunningVal");
    if (st.running) {
      runEl.innerHTML = `<strong>${esc(st.running.label)}</strong> · ${st.running.percent}% (${formatDuration(st.running.elapsed)})`;
    } else {
      runEl.textContent = t.maintNoneRunning;
    }

    const lockKeys = Object.keys(st.locks || {});
    const pids = st.rclone_pids || [];
    $("maintLocksVal").textContent = `${lockKeys.length} lock(s) · ${pids.length} PID(s)` + (pids.length ? ` [${pids.join(", ")}]` : "");

    const temps = st.temp_files || [];
    $("maintTempVal").textContent = `${temps.length} file(s)` + (temps.length ? ` (${temps.map((x) => x.split("/").pop()).join(", ")})` : "");

    const listEl = $("maintRecentJobs");
    const recent = st.recent || [];
    if (!recent.length) {
      listEl.innerHTML = "";
    } else {
      listEl.innerHTML = recent.slice(0, 6).map((j) => {
        const pillCls = j.status === "done" ? "status-ok" : (j.status === "running" ? "status-warn" : "status-fail");
        return `
          <div class="maint-job-row">
            <div>
              <span class="status-pill ${pillCls}" style="font-size:11px; padding:1px 7px;">${esc(j.status.toUpperCase())}</span>
              <strong style="margin-left:6px;">${esc(j.label || j.preset_id)}</strong>
              <span class="hint" style="margin-left:6px;">${esc(j.message || "")}</span>
            </div>
            <span class="meta-line">${j.percent}% · ${formatDuration(j.elapsed)}</span>
          </div>
        `;
      }).join("");
    }
  } catch (e) {
    $("maintRunningVal").textContent = e.message;
  }
}

$("btnMaintRefresh").addEventListener("click", loadMaintenanceStatus);
$("btnMaintCleanSafe").addEventListener("click", async () => {
  try {
    const res = await api("/api/maintenance/cleanup", { method: "POST", body: JSON.stringify({ force: false }) });
    await loadMaintenanceStatus();
    await loadLogs();
    toast(tf("maintCleanDone", { files: res.removed_files.length, jobs: res.cleared_jobs }), "ok");
  } catch (e) { toast(e.message, "err"); }
});
$("btnMaintResetForce").addEventListener("click", async () => {
  const t = T();
  const ok = await openConfirmModal({
    title: t.maintForceTitle,
    bannerText: t.maintForceDesc,
    bannerType: "warn",
    confirmLabel: t.maintForceBtn,
    danger: true,
  });
  if (!ok) return;
  try {
    const res = await api("/api/maintenance/cleanup", { method: "POST", body: JSON.stringify({ force: true }) });
    S._jobPollSeq += 1;
    if (S._jobTickTimer) { clearInterval(S._jobTickTimer); S._jobTickTimer = null; }
    S.activeJob = null;
    setGlobalBusy(false);
    _paintJobUI(null);
    await loadMaintenanceStatus();
    await loadLogs();
    toast(tf("maintForceDone", { pids: res.killed_pids.length, locks: res.cleared_locks.length, files: res.removed_files.length }), "ok");
  } catch (e) { toast(e.message, "err"); }
});
