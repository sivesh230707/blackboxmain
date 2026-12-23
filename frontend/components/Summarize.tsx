"use client";

import { useState } from "react";
import { api, errorMessage } from "@/lib/api";
import { copyText } from "@/lib/clipboard";
import { exportSummaryMarkdown, exportSummaryPdf, summaryToMarkdown } from "@/lib/export";
import { formatDateTime, formatMs, pluralize, providerLabel } from "@/lib/format";
import { Tex } from "@/lib/katex";
import type { LectureDetail, User } from "@/lib/types";
import { Button, CopyButton, EmptyState, ErrorState, Icon, Skeleton, cx, useToast } from "./ui";

interface SummarizeProps {
  detail: LectureDetail;
  user: User;
  onChanged: () => void;
  onJump: (ms: number) => void;
}

type Busy = "copy" | "md" | "pdf" | "regen" | null;

export function Summarize({ detail, user, onChanged, onJump }: SummarizeProps) {
  const toast = useToast();
  const isTeacher = user.role === "teacher";
  const [busy, setBusy] = useState<Busy>(null);
  const summary = detail.summary;
  const status = detail.summary_status;

  const generating = status === "pending" || status === "generating" || (status === "none" && detail.pending_captures > 0 && detail.status === "completed");

  const regenerate = async () => {
    setBusy("regen");
    try {
      await api.regenerateSummary(detail.id);
      toast("Regenerating the summary from the latest notes.");
      onChanged();
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setBusy(null);
    }
  };

  const copyMarkdown = async () => {
    setBusy("copy");
    const ok = await copyText(summaryToMarkdown(detail));
    toast(ok ? "Summary copied as Markdown" : "Couldn't copy the summary", ok ? "default" : "error");
    setBusy(null);
  };

  const saveMarkdown = async () => {
    setBusy("md");
    const res = await exportSummaryMarkdown(detail);
    if (res.saved) toast("Summary saved as Markdown");
    else if (res.error) toast(res.error, "error");
    setBusy(null);
  };

  const savePdf = async () => {
    setBusy("pdf");
    const res = await exportSummaryPdf(detail);
    if (res.error) toast(res.error, "error");
    else if (res.saved) toast("PDF export ready");
    setBusy(null);
  };

  // --- generating state -----------------------------------------------------
  if (generating) {
    return (
      <div className="px-6 pb-10 pt-5 sm:px-7">
        <div className="flex items-center gap-3 rounded-[24px] border border-line bg-panel/70 px-5 py-4">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-primary text-onprimary">
            <Icon name="progress_activity" size={19} spin />
          </span>
          <div>
            <h3 className="text-[15px] font-semibold tracking-[-0.015em] text-ink">Writing the summary</h3>
            <p className="mt-0.5 text-[13px] leading-relaxed text-muted">
              Reading every transcript line and board item to pull out the overview, key terms and formula sheet. This
              updates automatically when it&apos;s ready.
            </p>
          </div>
        </div>
        <div className="mt-5 space-y-3">
          <Skeleton className="h-5 w-36" />
          <Skeleton className="h-28 w-full rounded-[24px]" />
          <Skeleton className="h-5 w-32" />
          <Skeleton className="h-14 w-full rounded-[18px]" />
          <Skeleton className="h-14 w-full rounded-[18px]" />
          <Skeleton className="h-14 w-4/5 rounded-[18px]" />
          <Skeleton className="mt-6 h-5 w-28" />
          <div className="grid gap-3 sm:grid-cols-2">
            <Skeleton className="h-24 rounded-[20px]" />
            <Skeleton className="h-24 rounded-[20px]" />
          </div>
        </div>
      </div>
    );
  }

  if (status === "failed" && !summary) {
    return (
      <div className="px-6 pb-10 pt-5 sm:px-7">
        <ErrorState
          title="Summary generation failed"
          message={detail.summary_error || "The language model couldn't be reached. Check the provider configuration in Settings and try again."}
          onRetry={isTeacher ? regenerate : undefined}
          retryLabel="Try again"
        />
        {!isTeacher ? (
          <p className="text-center text-[12.5px] text-muted">Ask your teacher to regenerate the summary, or keep reading the transcript in Understand.</p>
        ) : null}
      </div>
    );
  }

  if (!summary) {
    return (
      <div className="px-6 pb-10 pt-5 sm:px-7">
        <EmptyState
          icon="summarize"
          title="No summary yet"
          body={
            detail.status === "live"
              ? "Finish the lecture to generate the overview, key takeaways, key terms and a formula sheet. You can keep reading the transcript while class is live."
              : "The overview, key takeaways, key terms and formula sheet are written from the transcript and board notes once the lecture finishes."
          }
          action={
            isTeacher ? (
              <Button variant="primary" pill icon="auto_awesome" loading={busy === "regen"} onClick={regenerate}>
                Generate summary
              </Button>
            ) : undefined
          }
        />
      </div>
    );
  }

  const allLatex = summary.formula_sheet.map((f) => `% ${f.name}\n${f.latex}`).join("\n\n");

  return (
    <div className="px-6 pb-10 pt-5 sm:px-7">
      {/* action bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="flex items-center gap-1.5 text-[12.5px] text-muted">
          <Icon name="auto_awesome" size={15} />
          Generated {formatDateTime(summary.generated_at)} · {providerLabel(summary.model)}
        </p>
        <div className="flex flex-wrap items-center gap-1.5">
          <Button size="sm" pill variant="ghost" icon="content_copy" loading={busy === "copy"} onClick={copyMarkdown}>
            Copy Markdown
          </Button>
          <Button size="sm" pill variant="secondary" icon="download" loading={busy === "md"} onClick={saveMarkdown}>
            Markdown
          </Button>
          <Button size="sm" pill variant="primary" icon="picture_as_pdf" loading={busy === "pdf"} onClick={savePdf}>
            Export PDF
          </Button>
          {isTeacher ? (
            <button
              type="button"
              onClick={regenerate}
              disabled={busy !== null}
              title="Regenerate summary"
              aria-label="Regenerate summary"
              className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-line bg-card text-muted transition-colors hover:border-[#CFCEC9] hover:text-ink disabled:opacity-40"
            >
              <Icon name="refresh" size={16} spin={busy === "regen"} />
            </button>
          ) : null}
        </div>
      </div>

      {/* overview */}
      <section className="mt-4 rounded-[24px] border border-line bg-panel/70 p-5">
        <h3 className="mb-2 flex items-center gap-2 text-[12.5px] font-medium text-muted">
          <Icon name="subject" size={15} />
          Overview
        </h3>
        <p className="whitespace-pre-line text-[15.5px] leading-[1.75] text-ink">{summary.overview}</p>
      </section>

      {/* takeaways */}
      {summary.takeaways.length ? (
        <section className="mt-7">
          <div className="mb-3 flex items-baseline justify-between">
            <h3 className="text-[15px] font-semibold tracking-[-0.02em] text-ink">Key takeaways</h3>
            <span className="text-[12px] text-muted">{pluralize(summary.takeaways.length, "point")}</span>
          </div>
          <ul className="divide-y divide-line/70 overflow-hidden rounded-[24px] border border-line bg-card">
            {summary.takeaways.map((t, i) => (
              <li key={i} className="flex items-start gap-3.5 px-5 py-3.5">
                <span className="mt-[9px] h-1.5 w-1.5 shrink-0 rounded-full bg-ink" />
                <p className="text-[14px] leading-[1.65] text-ink/90">{t}</p>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {/* key terms */}
      {summary.key_terms.length ? (
        <section className="mt-7">
          <div className="mb-3 flex items-baseline justify-between">
            <h3 className="text-[15px] font-semibold tracking-[-0.02em] text-ink">Key terms</h3>
            <span className="text-[12px] text-muted">{pluralize(summary.key_terms.length, "term")}</span>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            {summary.key_terms.map((k, i) => (
              <div key={`${k.term}-${i}`} className="rounded-[20px] border border-line bg-card p-4">
                <div className="flex items-start justify-between gap-2">
                  <h4 className="text-[14px] font-medium leading-snug tracking-[-0.01em] text-ink">{k.term}</h4>
                  {k.timestamp_ms !== null && k.timestamp_ms !== undefined ? (
                    <JumpChip ms={k.timestamp_ms} onJump={onJump} />
                  ) : null}
                </div>
                <p className="mt-1.5 text-[13px] leading-[1.6] text-muted">{k.definition}</p>
              </div>
            ))}
          </div>
        </section>
      ) : null}

      {/* formula sheet */}
      {summary.formula_sheet.length ? (
        <section className="mt-7">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-[15px] font-semibold tracking-[-0.02em] text-ink">
              Formula sheet <span className="ml-1 text-[12px] font-normal text-muted">{summary.formula_sheet.length}</span>
            </h3>
            <CopyButton
              text={allLatex}
              label="Copy all LaTeX"
              className="-mr-2"
              onResult={(ok) => toast(ok ? "All formulas copied as LaTeX" : "Couldn't copy formulas", ok ? "default" : "error")}
            />
          </div>
          <div className="space-y-3">
            {summary.formula_sheet.map((f, i) => (
              <article key={`${f.name}-${i}`} className="rounded-[22px] border border-line bg-panel/60 p-4 sm:p-5">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="text-[11.5px] font-medium text-muted">Formula {i + 1}</p>
                    <h4 className="mt-0.5 text-[14.5px] font-medium leading-snug tracking-[-0.015em] text-ink">{f.name}</h4>
                  </div>
                  <div className="flex shrink-0 items-center gap-1.5">
                    {f.timestamp_ms !== null && f.timestamp_ms !== undefined ? <JumpChip ms={f.timestamp_ms} onJump={onJump} /> : null}
                    <CopyButton
                      compact
                      text={f.latex}
                      label="Copy LaTeX"
                      onResult={(ok) => toast(ok ? "LaTeX copied to clipboard" : "Couldn't copy LaTeX", ok ? "default" : "error")}
                    />
                  </div>
                </div>
                <div className="mt-3.5 overflow-x-auto rounded-[16px] border border-line/80 bg-card px-4 py-4 sm:px-6">
                  <div className="inline-block min-w-full text-center">
                    <Tex latex={f.latex} />
                  </div>
                </div>
                {f.explanation ? <p className="mt-3.5 text-[13.5px] leading-[1.65] text-muted">{f.explanation}</p> : null}
              </article>
            ))}
          </div>
        </section>
      ) : null}

      <p className="mt-7 text-center text-[12px] leading-relaxed text-muted">
        Written from {pluralize(detail.transcript.length, "transcript line")} and {pluralize(detail.board_items.length, "board item")} in this lecture.
        PDF and Markdown exports include the overview, takeaways, key terms and every formula.
      </p>
    </div>
  );
}

function JumpChip({ ms, onJump }: { ms: number; onJump: (ms: number) => void }) {
  return (
    <button
      type="button"
      onClick={() => onJump(ms)}
      title={`Jump to ${formatMs(ms)}`}
      className="inline-flex h-7 shrink-0 items-center rounded-full border border-line bg-card px-2.5 font-mono text-[11.5px] font-medium text-ink/75 transition-colors hover:border-primary hover:bg-primary hover:text-onprimary"
    >
      {formatMs(ms)}
    </button>
  );
}

// Keeps the cx import used if the component grows conditional classes.
void cx;
