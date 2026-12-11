/* RetroBridge v0.9.0 — Help Markdown Viewer Tab */
/* SPDX-License-Identifier: GPL-3.0-or-later — see LICENSE */
/* ==================== TAB HELP (MARKDOWN RENDERER) ==================== */
/**
 * Render inline Markdown (`code`, [links](url), **bold**, and *italic*).
 * Protects inline code spans first so asterisks inside backticks never interfere with bold.
 */
function renderInlineMd(raw) {
  const codeTokens = [];
  let s = String(raw ?? "").replace(/`([^`]+)`/g, (_m, code) => {
    const idx = codeTokens.length;
    codeTokens.push(`<code>${esc(code)}</code>`);
    return `\u0000CODE${idx}\u0000`;
  });
  s = esc(s);
  s = s.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
  s = s.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  s = s.replace(/\*([^*\n]+)\*/g, "<em>$1</em>");
  s = s.replace(/\u0000CODE(\d+)\u0000/g, (_m, idx) => codeTokens[Number(idx)] || "");
  return s;
}

/**
 * Lightweight, XSS-safe Markdown-to-HTML converter supporting headings,
 * horizontal rules, fenced code blocks, nested bullet/numbered lists, and paragraphs.
 */
function renderMarkdown(md) {
  const lines = String(md || "").replace(/\r\n/g, "\n").split("\n");
  const out = [];
  let inCode = false;
  let codeBuf = [];
  const listStack = [];

  const closeAllLists = () => {
    while (listStack.length) {
      const top = listStack.pop();
      if (top.liOpen) out.push("</li>");
      out.push(`</${top.tag}>`);
    }
  };

  for (const line of lines) {
    const trimmed = line.trim();

    if (trimmed.startsWith("```")) {
      closeAllLists();
      if (!inCode) {
        inCode = true;
        codeBuf = [];
      } else {
        out.push(`<pre class="md-pre"><code>${esc(codeBuf.join("\n"))}</code></pre>`);
        inCode = false;
      }
      continue;
    }
    if (inCode) {
      codeBuf.push(line);
      continue;
    }

    if (!trimmed) {
      closeAllLists();
      continue;
    }
    if (trimmed === "---" || trimmed === "***") {
      closeAllLists();
      out.push("<hr>");
      continue;
    }

    const hMatch = trimmed.match(/^(#{1,3})\s+(.+)$/);
    if (hMatch) {
      closeAllLists();
      const lvl = hMatch[1].length;
      out.push(`<h${lvl}>${renderInlineMd(hMatch[2])}</h${lvl}>`);
      continue;
    }

    const ulMatch = trimmed.match(/^[-*]\s+(.+)$/);
    const olMatch = trimmed.match(/^\d+\.\s+(.+)$/);
    if (ulMatch || olMatch) {
      const indent = (line.match(/^(\s*)/)?.[1] || "").replace(/\t/g, "  ").length;
      const tag = ulMatch ? "ul" : "ol";
      const itemText = ulMatch ? ulMatch[1] : olMatch[1];

      while (listStack.length && indent < listStack[listStack.length - 1].indent) {
        const top = listStack.pop();
        if (top.liOpen) out.push("</li>");
        out.push(`</${top.tag}>`);
      }

      if (!listStack.length || indent > listStack[listStack.length - 1].indent) {
        out.push(`<${tag}>`);
        listStack.push({ tag, indent, liOpen: false });
      } else if (listStack[listStack.length - 1].tag !== tag) {
        const top = listStack.pop();
        if (top.liOpen) out.push("</li>");
        out.push(`</${top.tag}>`);
        out.push(`<${tag}>`);
        listStack.push({ tag, indent, liOpen: false });
      }

      const active = listStack[listStack.length - 1];
      if (active.liOpen) out.push("</li>");
      out.push(`<li>${renderInlineMd(itemText)}`);
      active.liOpen = true;
      continue;
    }

    closeAllLists();
    out.push(`<p>${renderInlineMd(trimmed)}</p>`);
  }

  closeAllLists();
  if (inCode && codeBuf.length) {
    out.push(`<pre class="md-pre"><code>${esc(codeBuf.join("\n"))}</code></pre>`);
  }
  return out.join("\n");
}

/** Toggle between formatted HTML Markdown rendering and raw Markdown source view. */
function updateHelpViewMode() {
  const isRaw = S.helpView === "raw";
  $("helpViewMode").querySelectorAll("button").forEach((b) =>
    b.classList.toggle("active", b.dataset.view === S.helpView)
  );
  $("helpRendered").style.display = isRaw ? "none" : "block";
  $("helpRaw").style.display = isRaw ? "block" : "none";
}

/** Fetch and cache the localized `HELP_<lang>.md` guide from `/api/help`. */
async function loadHelp() {
  const lang = S.lang;
  $("helpRendered").textContent = T().helpLoading;
  try {
    let data = S.helpCache[lang];
    if (!data) {
      data = await api(`/api/help?lang=${encodeURIComponent(lang)}`);
      S.helpCache[lang] = data;
    }
    $("helpFilename").textContent = data.filename || `HELP_${lang}.md`;
    $("helpRaw").textContent = data.content || "";
    $("helpRendered").innerHTML = renderMarkdown(data.content || "");
    updateHelpViewMode();
  } catch (e) {
    $("helpRendered").textContent = "ERROR: " + e.message;
  }
}

$("helpViewMode").querySelectorAll("button").forEach((b) => {
  b.addEventListener("click", () => {
    S.helpView = b.dataset.view;
    updateHelpViewMode();
  });
});
