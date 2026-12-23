"use client";

import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { kindIcon, kindLabel, shortTitle } from "@/lib/format";
import type { AskOut, AskScope, LectureDetail, Source } from "@/lib/types";
import { Button, Icon, IconButton, Pill, RichText, Segmented, cx } from "./ui";

export const REFUSAL_TEXT = "This wasn't covered in the lecture";

interface AskPanelProps {
  detail: LectureDetail | null;
  askScope: AskScope;
  onScopeChange: (scope: AskScope) => void;
  asking: boolean;
  answer: AskOut | null;
  error: string | null;
  lastQuestion: string;
  suggestions: string[];
  onAsk: (question: string, scope?: AskScope) => void;
  onJump: (ms: number, lectureId?: string | null) => void;
  onClose?: () => void;
  className?: string;
}

export function AskPanel({
  detail,
  askScope,
  onScopeChange,
  asking,
  answer,
  error,
  lastQuestion,
  suggestions,
  onAsk,
  onJump,
  onClose,
  className = "",
}: AskPanelProps) {
  const [text, setText] = useState("");
  const bodyRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const lastHandled = useRef<number>(0);

  // Auto-grow the composer as the question gets longer (capped so the panel stays usable).
  useEffect(() => {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = "0px";
    el.style.height = `${Math.min(el.scrollHeight, 112)}px`;
  }, [text]);

  // Bring the newest question / thinking state into view.
  useEffect(() => {
    if (!asking && !answer && !error) return;
    const stamp = asking ? Date.now() : answer ? new Date(answer.created_at).getTime() : Date.now();
    if (stamp !== lastHandled.current) {
      lastHandled.current = stamp;
      bodyRef.current?.scrollTo({ top: 0, behavior: "smooth" });
    }
  }, [asking, answer, error]);

  // Focusing the composer when the scope changes feels natural; the input keeps its text.
  const submit = (e?: FormEvent) => {
    e?.preventDefault();
    const q = text.trim();
    if (!q || asking) return;
    onAsk(q, askScope);
    setText("");
  };

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      submit();
    }
  };

  const answered = answer?.answered === true && answer.sources.length > 0;

  return (
    <aside
      aria-label="Ask your lecture"
      className={cx(
        "flex h-full min-h-0 flex-col overflow-hidden rounded-[26px] border border-line bg-card shadow-soft",
        className,
      )}
    >
      {/* Header */}
      <div className="px-5 pb-3 pt-5">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <h2 className="flex items-center gap-2 text-[17px] font-semibold leading-tight tracking-[-0.025em] text-ink">
              <span className="flex h-7 w-7 items-center justify-center rounded-full bg-primary text-onprimary">
                <Icon name="forum" size={15} />
              </span>
              Ask Your Lecture
            </h2>
            <div className="mt-2.5 flex items-center gap-2">
              <span className="inline-flex items-center gap-1 rounded-full border border-line bg-panel px-2.5 py-1 text-[11.5px] font-medium text-ink">
                <Icon name="schedule" size={13} />
                With Timestamps
              </span>
              {onClose ? <IconButton icon="close" label="Close ask panel" onClick={onClose} className="-my-1" /> : null}
            </div>
          </div>
        </div>

        <div className="mt-3.5">
          <Segmented<AskScope>
            options={[
              { value: "lecture", label: "This lecture" },
              { value: "all", label: "All lectures" },
            ]}
            value={askScope}
            onChange={onScopeChange}
            size="sm"
            ariaLabel="Question scope"
            className="w-full [&>button]:flex-1"
          />
          <p className="mt-2 truncate px-1 text-[11.5px] text-muted">
            {askScope === "all"
              ? "Searching across every lecture in your library"
              : detail
                ? `${detail.course} · ${detail.title}`
                : "Select a lecture to ask about it"}
          </p>
        </div>
      </div>

      <div className="mx-5 h-px shrink-0 bg-line/80" />

      {/* Conversation body */}
      <div ref={bodyRef} className="min-h-0 flex-1 overflow-y-auto px-5 py-4">
        {!asking && !answer && !error ? (
          <div className="flex h-full flex-col">
            <div className="flex items-start gap-3 rounded-[20px] border border-line bg-panel/60 p-4">
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-line bg-card text-ink">
                <Icon name="auto_awesome" size={17} />
              </span>
              <div>
                <h3 className="text-[14px] font-medium leading-snug tracking-[-0.01em] text-ink">Ask anything about this class</h3>
                <p className="mt-1 text-[12.5px] leading-relaxed text-muted">
                  Answers come only from the lecture transcript, board notes and formulas — and every answer carries the
                  moment it came from. If it wasn&apos;t covered, Blackbox will say so.
                </p>
              </div>
            </div>

            {suggestions.length ? (
              <div className="mt-5">
                <p className="mb-2 px-1 text-[11.5px] font-medium text-muted">Try asking</p>
                <div className="flex flex-col gap-2">
                  {suggestions.map((s) => (
                    <button
                      key={s}
                      type="button"
                      onClick={() => onAsk(s, askScope)}
                      disabled={asking}
                      className="group flex items-center justify-between gap-2 rounded-[14px] border border-line bg-card px-3.5 py-2.5 text-left text-[13px] font-medium leading-snug text-ink transition-colors hover:border-[#CBCAC5] hover:bg-white disabled:opacity-50"
                    >
                      <span>{s}</span>
                      <Icon name="north_east" size={15} className="shrink-0 text-muted transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-ink" />
                    </button>
                  ))}
                </div>
              </div>
            ) : null}

            <div className="mt-auto pt-6">
              <div className="flex items-start gap-2.5 px-1 text-[12px] leading-relaxed text-muted">
                <Icon name="shield" size={15} className="mt-0.5" />
                <span>Answers are generated on this computer from your own lectures — nothing is invented, and nothing leaves the machine unless you add an API key.</span>
              </div>
            </div>
          </div>
        ) : null}

        {lastQuestion && (asking || answer || error) ? (
          <div className="flex justify-end">
            <div className="max-w-[88%] rounded-[20px] rounded-br-[6px] bg-primary px-4 py-2.5 text-[13.5px] leading-relaxed text-onprimary">
              {lastQuestion}
            </div>
          </div>
        ) : null}

        {asking ? (
          <div className="mt-3.5 flex items-start gap-3 rounded-[20px] border border-line bg-panel/60 p-4 animate-fade-up">
            <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary text-onprimary">
              <Icon name="auto_awesome" size={15} />
            </span>
            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-1.5">
                <span className="typing-dot" />
                <span className="typing-dot" />
                <span className="typing-dot" />
              </div>
              <p className="mt-2 text-[12.5px] leading-relaxed text-muted">
                Searching {askScope === "all" ? "every lecture" : "this lecture"} — transcript, board notes and formulas…
              </p>
            </div>
          </div>
        ) : null}

        {error && !asking ? (
          <div className="mt-3.5 animate-fade-up">
            <div role="alert" className="rounded-[20px] border border-error/15 bg-errorbg p-4 text-error">
              <div className="flex items-start gap-2.5">
                <Icon name="error" size={17} className="mt-0.5" />
                <div>
                  <p className="text-[13.5px] font-medium leading-snug">Couldn&apos;t answer that question</p>
                  <p className="mt-1 text-[12.5px] leading-relaxed text-error/90">{error}</p>
                </div>
              </div>
            </div>
            {lastQuestion ? (
              <Button className="mt-3" size="sm" pill icon="refresh" onClick={() => onAsk(lastQuestion, askScope)} disabled={asking}>
                Try again
              </Button>
            ) : null}
          </div>
        ) : null}

        {answer && !asking && !error ? (
          <div className="mt-3.5 animate-fade-up">
            {answered ? (
              <>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="inline-flex items-center gap-1.5 text-[12px] font-medium text-ink">
                    <Icon name="auto_awesome" size={14} />
                    {answer.scope === "all" && !detail ? "Answered from your lectures" : answer.scope === "all" ? "Answered from your lectures" : "Answered from this lecture"}
                  </span>
                  {answer.topic ? <Pill tone="neutral">{answer.topic}</Pill> : null}
                </div>

                <div className="mt-2.5 rounded-[20px] rounded-tl-[6px] border border-line bg-panel/60 px-4 py-3.5">
                  <RichText text={answer.answer} className="text-[14px] text-ink/90" />
                </div>

                <div className="mt-4">
                  <p className="mb-2 flex items-center gap-1.5 px-0.5 text-[11.5px] font-medium text-muted">
                    <Icon name="schedule" size={13} />
                    Sources in the lecture{answer.sources.length > 1 ? "s" : ""}
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {answer.sources.map((src) => (
                      <SourceChip
                        key={`${src.chunk_id}-${src.timestamp_ms}`}
                        source={src}
                        showLecture={(answer.scope === "all" || src.lecture_id !== detail?.id) && answer.sources.some((s) => s.lecture_id !== src.lecture_id || answer.scope === "all")}
                        onClick={() => onJump(src.timestamp_ms, src.lecture_id)}
                      />
                    ))}
                  </div>
                </div>

                <div className="mt-4 flex flex-wrap items-center gap-2">
                  <Button variant="primary" pill size="sm" icon="my_location" onClick={() => onJump(answer.sources[0].timestamp_ms, answer.sources[0].lecture_id)}>
                    Jump to moment
                  </Button>
                  <span className="text-[11.5px] text-muted">
                    {answer.sources[0].timestamp} · {kindLabel(answer.sources[0].kind)}
                  </span>
                </div>
              </>
            ) : (
              <div className="rounded-[20px] border border-line bg-panel/60 p-4">
                <div className="flex items-start gap-3">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full border border-line bg-card text-ink">
                    <Icon name="block" size={17} />
                  </span>
                  <div className="min-w-0">
                    <p className="text-[14.5px] font-medium leading-snug tracking-[-0.015em] text-ink">{answer.answer || REFUSAL_TEXT}</p>
                    <p className="mt-1.5 text-[12.5px] leading-relaxed text-muted">
                      Nothing in the {answer.scope === "all" ? "lecture library" : "transcript or board notes"} supports an answer to that.
                      {answer.scope === "lecture" ? " Try rephrasing, or switch to All lectures to search your other classes." : " Try rephrasing or asking about something covered in class."}
                    </p>
                  </div>
                </div>
              </div>
            )}
          </div>
        ) : null}
      </div>

      {/* Composer */}
      <form onSubmit={submit} className="shrink-0 border-t border-line/80 px-4 pb-4 pt-3">
        <div className="flex items-end gap-2 rounded-[20px] border border-line bg-panel/60 py-1.5 pl-4 pr-1.5 transition-colors focus-within:border-[#BDBBB5] focus-within:bg-white">
          <textarea
            ref={inputRef}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={onKeyDown}
            rows={1}
            maxLength={1000}
            placeholder="Ask anything about this class..."
            aria-label="Ask anything about this class"
            className="max-h-[112px] min-h-[36px] min-w-0 flex-1 resize-none bg-transparent py-2 text-[13.5px] leading-[1.5] text-ink placeholder:text-muted/70 focus:outline-none focus-visible:outline-none"
          />
          <button
            type="submit"
            disabled={asking || !text.trim()}
            aria-label="Send question"
            title="Send question (Enter)"
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-primary text-onprimary transition-colors hover:bg-[#242424] disabled:cursor-not-allowed disabled:bg-[#D9D8D4] disabled:text-white"
          >
            <Icon name={asking ? "progress_activity" : "arrow_upward"} size={18} spin={asking} />
          </button>
        </div>
        <div className="mt-2 flex items-center justify-between gap-2 px-1.5 text-[11.5px] text-muted">
          <span>
            {askScope === "all" ? "Every answer cites its lecture and moment" : "Grounded in this lecture · Enter to ask"}
          </span>
          {text.length > 0 ? <span className="shrink-0 tabular-nums">{text.length}/1000</span> : null}
        </div>
      </form>
    </aside>
  );
}

export function SourceChip({ source, showLecture, onClick }: { source: Source; showLecture: boolean; onClick: () => void }) {
  const title = `${source.lecture_title} · ${source.timestamp} · ${kindLabel(source.kind)}${source.quote ? `\n“${source.quote.slice(0, 160)}”` : ""}`;
  return (
    <button
      type="button"
      onClick={onClick}
      title={title}
      className="group inline-flex max-w-full items-center gap-1.5 rounded-full border border-line bg-card py-1 pl-2.5 pr-3 text-[12px] font-medium text-ink transition-colors hover:border-primary hover:bg-primary hover:text-onprimary"
    >
      <span className="font-mono text-[11.5px]">{source.timestamp}</span>
      <span className="text-line group-hover:text-white/30">·</span>
      <Icon name={kindIcon(source.kind)} size={13} />
      <span>{kindLabel(source.kind)}</span>
      {showLecture ? (
        <>
          <span className="text-line group-hover:text-white/30">·</span>
          <span className="max-w-[110px] truncate font-normal opacity-80">{shortTitle(source.lecture_title)}</span>
        </>
      ) : null}
    </button>
  );
}
