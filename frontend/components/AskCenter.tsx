"use client";

import { formatDateTime, relativeFromNow } from "@/lib/format";
import type { AskScope, LectureDetail, Question } from "@/lib/types";
import { SourceChip, REFUSAL_TEXT } from "./AskPanel";
import { Button, EmptyState, ErrorState, Icon, Pill, RichText, Skeleton, cx } from "./ui";

interface AskCenterProps {
  detail: LectureDetail;
  questions: Question[];
  loading: boolean;
  error: string | null;
  onRetry: () => void;
  asking: boolean;
  askScope: AskScope;
  suggestions: string[];
  onAsk: (question: string, scope?: AskScope) => void;
  jumpTo: (ms: number, lectureId?: string | null) => void;
  onOpenAsk?: () => void;
}

export function AskCenter({
  detail,
  questions,
  loading,
  error,
  onRetry,
  asking,
  askScope,
  suggestions,
  onAsk,
  jumpTo,
  onOpenAsk,
}: AskCenterProps) {
  return (
    <div className="px-6 pb-10 pt-5 sm:px-7">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="text-[16px] font-semibold tracking-[-0.02em] text-ink">
            Questions about this lecture
            {questions.length > 0 ? (
              <span className="ml-2 align-middle text-[12px] font-normal text-muted">{questions.length} asked</span>
            ) : null}
          </h3>
          <p className="mt-1 max-w-[520px] text-[13px] leading-relaxed text-muted">
            Every question you ask is saved with the exact transcript lines and formulas that answered it. Revisit them
            here before the exam, or jump straight back to the moment.
          </p>
        </div>
        {onOpenAsk ? (
          <Button size="sm" pill variant="primary" icon="forum" onClick={onOpenAsk}>
            Ask a question
          </Button>
        ) : null}
      </div>

      {loading && questions.length === 0 ? (
        <div className="mt-5 space-y-3">
          {[0, 1, 2].map((i) => (
            <div key={i} className="rounded-[22px] border border-line bg-panel/40 p-5">
              <Skeleton className="h-4 w-2/3" />
              <Skeleton className="mt-3 h-3.5 w-full" />
              <Skeleton className="mt-2 h-3.5 w-11/12" />
              <Skeleton className="mt-4 h-7 w-40 rounded-full" />
            </div>
          ))}
        </div>
      ) : null}

      {error && questions.length === 0 ? (
        <ErrorState title="Couldn't load questions" message={error} onRetry={onRetry} />
      ) : null}

      {!loading && !error && questions.length === 0 ? (
        <div className="mt-2">
          <EmptyState
            icon="forum"
            title="No questions yet"
            body="Use the Ask Your Lecture panel to ask your first question. Answers are grounded in the lecture and always come with timestamps."
          />
          {suggestions.length ? (
            <div className="mx-auto max-w-[420px]">
              <p className="mb-2 text-center text-[11.5px] font-medium text-muted">Try one of these</p>
              <div className="flex flex-col gap-2">
                {suggestions.map((s) => (
                  <button
                    key={s}
                    type="button"
                    disabled={asking}
                    onClick={() => onAsk(s, askScope)}
                    className="group flex items-center justify-between gap-2 rounded-[14px] border border-line bg-card px-4 py-2.5 text-left text-[13px] font-medium text-ink transition-colors hover:border-[#CBCAC5] hover:bg-white disabled:opacity-50"
                  >
                    <span>{s}</span>
                    <Icon name="north_east" size={15} className="shrink-0 text-muted transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-ink" />
                  </button>
                ))}
              </div>
            </div>
          ) : null}
        </div>
      ) : null}

      {questions.length > 0 ? (
        <div className="mt-5 space-y-3">
          {error ? (
            <div className="flex items-center justify-between gap-3 rounded-[16px] border border-error/15 bg-errorbg px-4 py-2.5 text-[12.5px] text-error">
              <span>{error}</span>
              <Button size="sm" pill variant="ghost" onClick={onRetry}>
                Retry
              </Button>
            </div>
          ) : null}
          {questions.map((q) => (
            <QuestionCard key={q.id} q={q} detailId={detail.id} onJump={jumpTo} />
          ))}
        </div>
      ) : null}
    </div>
  );
}

function QuestionCard({ q, detailId, onJump }: { q: Question; detailId: string; onJump: (ms: number, lectureId?: string | null) => void }) {
  const answered = q.answered && q.sources.length > 0;
  const crossLecture = q.lecture_id === null;
  return (
    <article className="rounded-[22px] border border-line bg-panel/50 p-4 sm:p-5">
      <div className="flex items-start justify-between gap-3">
        <h4 className="text-[14.5px] font-medium leading-snug tracking-[-0.012em] text-ink">{q.question}</h4>
        <span className="shrink-0 pt-0.5 text-[11.5px] text-muted" title={formatDateTime(q.created_at)}>
          {relativeFromNow(q.created_at)}
        </span>
      </div>

      {answered ? (
        <>
          <RichText text={q.answer} className="mt-2.5 text-[14px] text-ink/85" />
          <div className="mt-4 flex flex-wrap items-center gap-1.5">
            {q.sources.map((src) => (
              <SourceChip
                key={`${q.id}-${src.chunk_id}-${src.timestamp_ms}`}
                source={src}
                showLecture={crossLecture || src.lecture_id !== detailId}
                onClick={() => onJump(src.timestamp_ms, src.lecture_id)}
              />
            ))}
          </div>
          <div className="mt-3.5 flex flex-wrap items-center gap-2">
            <Button size="sm" pill variant="secondary" icon="my_location" onClick={() => onJump(q.sources[0].timestamp_ms, q.sources[0].lecture_id)}>
              Jump to moment
            </Button>
            {q.topic ? (
              <span className="text-[11.5px] text-muted">
                Topic: <span className="font-medium text-ink/75">{q.topic}</span>
              </span>
            ) : null}
            {crossLecture ? <Pill tone="outline">All lectures</Pill> : null}
          </div>
        </>
      ) : (
        <div className={cx("mt-2.5 flex items-start gap-3 rounded-[16px] border border-line bg-card px-4 py-3.5")}>
          <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-line bg-panel text-ink">
            <Icon name="block" size={15} />
          </span>
          <div className="min-w-0">
            <p className="text-[14px] font-medium leading-snug tracking-[-0.01em] text-ink">{q.answer || REFUSAL_TEXT}</p>
            <p className="mt-1 text-[12.5px] leading-relaxed text-muted">
              Nothing in the lecture notes supported an answer, so Blackbox refused instead of guessing.
            </p>
          </div>
        </div>
      )}
    </article>
  );
}
