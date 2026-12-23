import { getApiBase, mediaUrl } from "./api";
import { escapeHtml, renderTex } from "./katex";
import { formatDay, formatMs } from "./format";
import type { ExportResult } from "./desktop";
import type { LectureDetail } from "./types";

export function fileSlug(title: string): string {
  return (
    title
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 60) || "lecture"
  );
}

function stamp(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return "";
  return formatMs(ms);
}

/** Markdown export of a lecture summary, ready to paste into Notion / Obsidian / a study group. */
export function summaryToMarkdown(detail: LectureDetail): string {
  const s = detail.summary;
  const lines: string[] = [];
  lines.push(`# ${detail.title}`);
  lines.push("");
  lines.push(`**Course:** ${detail.course}  `);
  lines.push(`**Date:** ${formatDay(detail.started_at)} · **Duration:** ${detail.duration_label} · **Formulas:** ${detail.formula_count}`);
  lines.push("");
  if (!s) {
    lines.push("_No summary has been generated for this lecture yet._");
    return lines.join("\n");
  }
  lines.push("## Overview");
  lines.push("");
  lines.push(s.overview.trim());
  lines.push("");
  if (s.takeaways.length) {
    lines.push("## Key takeaways");
    lines.push("");
    for (const t of s.takeaways) lines.push(`- ${t}`);
    lines.push("");
  }
  if (s.key_terms.length) {
    lines.push("## Key terms");
    lines.push("");
    for (const k of s.key_terms) {
      const ts = k.timestamp_ms !== null && k.timestamp_ms !== undefined ? ` _(${stamp(k.timestamp_ms)})_` : "";
      lines.push(`- **${k.term}** — ${k.definition}${ts}`);
    }
    lines.push("");
  }
  if (s.formula_sheet.length) {
    lines.push("## Formula sheet");
    lines.push("");
    for (const f of s.formula_sheet) {
      const ts = f.timestamp_ms !== null && f.timestamp_ms !== undefined ? ` — ${stamp(f.timestamp_ms)}` : "";
      lines.push(`### ${f.name}${ts}`);
      lines.push("");
      lines.push("$$");
      lines.push(f.latex);
      lines.push("$$");
      lines.push("");
      if (f.explanation) {
        lines.push(f.explanation);
        lines.push("");
      }
    }
  }
  lines.push("---");
  lines.push("");
  lines.push(`Exported from Blackbox · ${new Date().toLocaleString()}`);
  lines.push("");
  return lines.join("\n");
}

/**
 * Print-ready HTML for the summary. Used by Electron's hidden-window `printToPDF`
 * and by the browser fallback (hidden iframe → print dialog).
 */
export function buildSummaryHtml(detail: LectureDetail, opts: { forPdf?: boolean } = {}): string {
  const s = detail.summary;
  const katexCss = `${getApiBase()}/share-assets/katex/katex.min.css`;
  const e = escapeHtml;
  const token = (() => {
    try {
      return window.localStorage.getItem("blackbox.token");
    } catch {
      return null;
    }
  })();

  const boardImages = detail.board_items
    .filter((b) => b.image_url)
    .map((b) => ({ url: mediaUrl(b.image_url as string, token), title: b.title, ts: b.timestamp }));

  const takeaways = s?.takeaways?.length
    ? `<h2>Key takeaways</h2><ol class="takeaways">${s.takeaways.map((t) => `<li>${e(t)}</li>`).join("")}</ol>`
    : "";
  const keyTerms = s?.key_terms?.length
    ? `<h2>Key terms</h2><dl class="terms">${s.key_terms
        .map(
          (k) =>
            `<div class="term"><dt>${e(k.term)}</dt><dd>${e(k.definition)}${
              k.timestamp_ms !== null && k.timestamp_ms !== undefined ? ` <span class="ts">${stamp(k.timestamp_ms)}</span>` : ""
            }</dd></div>`,
        )
        .join("")}</dl>`
    : "";
  const formulas = s?.formula_sheet?.length
    ? `<h2>Formula sheet</h2><div class="formulas">${s.formula_sheet
        .map(
          (f) => `<div class="formula">
            <div class="formula-head"><span class="formula-name">${e(f.name)}</span>${
              f.timestamp_ms !== null && f.timestamp_ms !== undefined ? `<span class="ts">${stamp(f.timestamp_ms)}</span>` : ""
            }</div>
            <div class="math">${renderTex(f.latex, true)}</div>
            ${f.explanation ? `<p class="expl">${e(f.explanation)}</p>` : ""}
          </div>`,
        )
        .join("")}</div>`
    : "";

  const figures = opts.forPdf && boardImages.length
    ? ""
    : "";

  const imagesSection = figures;

  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>${e(detail.title)} — Summary</title>
<link rel="stylesheet" href="${e(katexCss)}">
<style>
  @page { margin: 20mm 18mm 18mm 18mm; }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; background: #ffffff; color: #111111; }
  body { font-family: "Geist", "Segoe UI", -apple-system, BlinkMacSystemFont, "Helvetica Neue", Arial, sans-serif; font-size: 10.5pt; line-height: 1.55; -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  main { max-width: 760px; margin: 0 auto; padding: 28px 28px 40px; }
  header { border-bottom: 1.5px solid #111; padding-bottom: 14px; margin-bottom: 22px; }
  .brand { display: flex; justify-content: space-between; align-items: center; font-size: 8.5pt; letter-spacing: .02em; color: #6B6B6B; margin-bottom: 16px; }
  .brand strong { color: #111; font-weight: 600; }
  h1 { font-size: 23pt; line-height: 1.12; letter-spacing: -0.03em; font-weight: 600; margin: 0 0 8px; }
  .meta { color: #6B6B6B; font-size: 9.5pt; margin: 0; }
  h2 { font-size: 11.5pt; letter-spacing: -0.01em; font-weight: 600; margin: 26px 0 10px; padding-bottom: 6px; border-bottom: 1px solid #E7E7E4; }
  p { margin: 0 0 10px; }
  .overview { font-size: 11pt; line-height: 1.65; }
  .takeaways { margin: 0; padding-left: 18px; }
  .takeaways li { margin-bottom: 6px; }
  .terms { margin: 0; display: grid; grid-template-columns: 1fr 1fr; gap: 10px 22px; }
  .term { break-inside: avoid; }
  .term dt { font-weight: 600; font-size: 10pt; }
  .term dd { margin: 2px 0 0; color: #3d3d3d; font-size: 9.5pt; }
  .ts { font-family: "Geist Mono", ui-monospace, Menlo, Consolas, monospace; font-size: 8pt; color: #6B6B6B; white-space: nowrap; }
  .formulas { display: flex; flex-direction: column; gap: 10px; }
  .formula { border: 1px solid #E7E7E4; border-radius: 10px; padding: 11px 14px; background: #F7F7F5; break-inside: avoid; }
  .formula-head { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; }
  .formula-name { font-weight: 600; font-size: 10pt; }
  .math { padding: 8px 2px 4px; overflow: hidden; }
  .math .katex-display { margin: 0; }
  .math .katex { font-size: 1.02em; }
  .expl { margin: 2px 0 0; color: #4a4a4a; font-size: 9.2pt; }
  footer { margin-top: 26px; padding-top: 10px; border-top: 1px solid #E7E7E4; color: #6B6B6B; font-size: 8.5pt; display: flex; justify-content: space-between; }
  @media print { main { max-width: none; padding: 0; } }
</style>
</head>
<body>
<main>
  <header>
    <div class="brand"><strong>Blackbox</strong><span>Summary export</span></div>
    <h1>${e(detail.title)}</h1>
    <p class="meta">${e(detail.course)} · ${e(formatDay(detail.started_at))} · ${e(detail.duration_label)} · ${detail.formula_count} formulas</p>
  </header>
  ${
    s
      ? `<p class="overview">${e(s.overview)}</p>${takeaways}${keyTerms}${formulas}`
      : "<p>No summary has been generated for this lecture yet.</p>"
  }
  ${imagesSection}
  <footer><span>Generated by Blackbox classroom intelligence</span><span>${e(new Date().toLocaleDateString())}</span></footer>
</main>
</body>
</html>`;
}

/** Print/save a summary PDF. Electron uses a hidden window + printToPDF; browsers open the print dialog. */
export async function exportSummaryPdf(detail: LectureDetail): Promise<ExportResult> {
  const html = buildSummaryHtml(detail, { forPdf: true });
  const suggestedName = `${fileSlug(detail.title)}-summary.pdf`;
  if (window.blackbox?.exportPdf) {
    return window.blackbox.exportPdf({ html, suggestedName });
  }
  return await new Promise<ExportResult>((resolve) => {
    const iframe = document.createElement("iframe");
    iframe.style.position = "fixed";
    iframe.style.right = "0";
    iframe.style.bottom = "0";
    iframe.style.width = "1px";
    iframe.style.height = "1px";
    iframe.style.border = "0";
    iframe.style.opacity = "0";
    iframe.setAttribute("aria-hidden", "true");
    let done = false;
    const finish = (result: ExportResult) => {
      if (done) return;
      done = true;
      window.setTimeout(() => iframe.remove(), 1500);
      resolve(result);
    };
    iframe.onload = () => {
      try {
        const win = iframe.contentWindow;
        if (!win) return finish({ saved: false, error: "Could not open the print view." });
        win.focus();
        win.print();
        window.setTimeout(() => finish({ saved: true }), 400);
      } catch {
        finish({ saved: false, error: "Printing was blocked by the browser." });
      }
    };
    iframe.srcdoc = html;
    document.body.appendChild(iframe);
  });
}

/** Save Markdown via the desktop save dialog, or download it in a browser. */
export async function exportSummaryMarkdown(detail: LectureDetail): Promise<ExportResult> {
  const content = summaryToMarkdown(detail);
  const suggestedName = `${fileSlug(detail.title)}-summary.md`;
  if (window.blackbox?.saveFile) {
    return window.blackbox.saveFile({ suggestedName, content, mime: "text/markdown" });
  }
  try {
    const blob = new Blob([content], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = suggestedName;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    window.setTimeout(() => URL.revokeObjectURL(url), 2000);
    return { saved: true, path: suggestedName };
  } catch (err) {
    return { saved: false, error: (err as Error).message };
  }
}
