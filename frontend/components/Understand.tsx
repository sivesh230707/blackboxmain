"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { mediaUrl } from "@/lib/api";
import { Tex } from "@/lib/katex";
import { formatClock } from "@/lib/format";
import type { BoardItem, LectureDetail, PendingJump, TranscriptSegment } from "@/lib/types";
import { Button, CopyButton, EmptyState, Icon, Modal, Pill, cx } from "./ui";

type Filter = "all" | "transcript" | "formulas" | "board";

type Entry =
  | { key: string; ms: number; kind: "segment"; segment: TranscriptSegment }
  | { key: string; ms: number; kind: "formula" | "diagram" | "text"; board: BoardItem };

interface UnderstandProps {
  detail: LectureDetail;
  token: string;
  pendingJump: PendingJump | null;
  onJumpHandled: () => void;
  onCopied: (message: string) => void;
}

const KIND_ORDER: Record<string, number> = { formula: 0, diagram: 1, text: 2 };

export function Understand({ detail, token, pendingJump, onJumpHandled, onCopied }: UnderstandProps) {
  const [filter, setFilter] = useState<Filter>("all");
  const [flash, setFlash] = useState<number | null>(null);
  const rootRef = useRef<HTMLDivElement>(null);
  const flashTimer = useRef<number | null>(null);
  const onJumpHandledRef = useRef(onJumpHandled);
  onJumpHandledRef.current = onJumpHandled;

  // --- audio playback state -------------------------------------------------
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [audioOk, setAudioOk] = useState(detail.audio_available);
  const [audioErr, setAudioErr] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [current, setCurrent] = useState(0);
  const [duration, setDuration] = useState(detail.duration_seconds || 0);

  useEffect(() => {
    setAudioOk(detail.audio_available);
    setAudioErr(false);
    setPlaying(false);
    setCurrent(0);
    setDuration(detail.duration_seconds || 0);
    setFilter("all");
    setFlash(null);
  }, [detail.id, detail.audio_available, detail.duration_seconds]);

  useEffect(
    () => () => {
      if (flashTimer.current) window.clearTimeout(flashTimer.current);
    },
    [],
  );

  const audioSrc = useMemo(
    () => (detail.audio_available ? mediaUrl(`/api/lectures/${detail.id}/audio`, token) : null),
    [detail.id, detail.audio_available, token],
  );

  const entries = useMemo<Entry[]>(() => {
    const list: Entry[] = [];
    for (const b of detail.board_items) {
      list.push({ key: `board-${b.id}`, ms: b.offset_ms, kind: b.kind === "formula" ? "formula" : b.kind === "diagram" ? "diagram" : "text", board: b });
    }
    for (const s of detail.transcript) {
      list.push({ key: `seg-${s.id}`, ms: s.start_ms, kind: "segment", segment: s });
    }
    list.sort((a, b) => {
      if (a.ms !== b.ms) return a.ms - b.ms;
      const ao = a.kind === "segment" ? 9 : KIND_ORDER[a.kind];
      const bo = b.kind === "segment" ? 9 : KIND_ORDER[b.kind];
      return ao - bo;
    });
    return list;
  }, [detail.board_items, detail.transcript]);

  const counts = useMemo(
    () => ({
      transcript: detail.transcript.length,
      formulas: detail.board_items.filter((b) => b.kind === "formula").length,
      board: detail.board_items.filter((b) => b.kind !== "formula").length,
    }),
    [detail.board_items, detail.transcript.length],
  );

  const visible = useMemo(() => {
    switch (filter) {
      case "transcript":
        return entries.filter((e) => e.kind === "segment");
      case "formulas":
        return entries.filter((e) => e.kind === "formula");
      case "board":
        return entries.filter((e) => e.kind === "diagram" || e.kind === "text");
      default:
        return entries;
    }
  }, [entries, filter]);

  const flashEntry = useCallback((ms: number) => {
    setFlash(ms);
    if (flashTimer.current) window.clearTimeout(flashTimer.current);
    flashTimer.current = window.setTimeout(() => setFlash(null), 3000);
  }, []);

  const seek = useCallback(
    (ms: number) => {
      flashEntry(ms);
      const a = audioRef.current;
      if (audioOk && a && !audioErr) {
        try {
          const max = Number.isFinite(a.duration) && a.duration > 0 ? Math.max(0, a.duration - 0.05) : ms / 1000;
          a.currentTime = Math.min(ms / 1000, max);
          setCurrent(a.currentTime);
          void a.play().catch(() => {});
        } catch {
          /* keep highlight-only behaviour */
        }
      }
    },
    [audioOk, audioErr, flashEntry],
  );

  const scrollToMs = useCallback((ms: number) => {
    const root = rootRef.current;
    if (!root) return;
    const nodes = Array.from(root.querySelectorAll<HTMLElement>("[data-ms]"));
    let best: HTMLElement | null = null;
    let bestDiff = Number.POSITIVE_INFINITY;
    for (const node of nodes) {
      const v = Number(node.dataset.ms);
      if (Number.isNaN(v)) continue;
      const diff = Math.abs(v - ms);
      if (diff < bestDiff) {
        bestDiff = diff;
        best = node;
      }
    }
    best?.scrollIntoView({ behavior: "smooth", block: "center" });
  }, []);

  // Jump from an Ask citation (or any other view): show everything, flash, scroll.
  const jumpNonce = pendingJump?.nonce ?? null;
  useEffect(() => {
    if (!pendingJump || pendingJump.lectureId !== detail.id) return;
    setFilter("all");
    flashEntry(pendingJump.ms);
    const ms = pendingJump.ms;
    const t = window.setTimeout(() => {
      scrollToMs(ms);
      onJumpHandledRef.current();
    }, 180);
    return () => window.clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jumpNonce, detail.id]);

  const isSegmentActive = (s: TranscriptSegment) => {
    if (!audioOk || !playing) return false;
    const cur = current * 1000;
    return cur >= s.start_ms && cur < s.end_ms;
  };

  const filters: Array<{ value: Filter; label: string; count?: number }> = [
    { value: "all", label: "All notes" },
    { value: "transcript", label: "Transcript", count: counts.transcript },
    { value: "formulas", label: "Key formulas", count: counts.formulas },
    { value: "board", label: "Board", count: counts.board },
  ];

  const nothingYet = entries.length === 0;

  return (
    <div ref={rootRef} className="flex min-h-full flex-col">
      {/* Sticky filter bar */}
      <div className="sticky top-0 z-20 border-b border-line/70 bg-[#FCFCFB]/95 px-6 py-3 backdrop-blur sm:px-7">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-1.5 overflow-x-auto pb-0.5" style={{ scrollbarWidth: "none" }}>
            {filters.map((f) => {
              const active = filter === f.value;
              return (
                <button
                  key={f.value}
                  type="button"
                  onClick={() => setFilter(f.value)}
                  aria-pressed={active}
                  className={cx(
                    "inline-flex h-8 shrink-0 items-center gap-1.5 rounded-full border px-3.5 text-[12.5px] font-medium transition-colors duration-150",
                    active
                      ? "border-primary bg-primary text-onprimary"
                      : "border-line bg-card text-muted hover:border-[#CFCEC9] hover:text-ink",
                  )}
                >
                  {f.label}
                  {typeof f.count === "number" ? (
                    <span className={cx("text-[11.5px] tabular-nums", active ? "text-white/70" : "text-muted/70")}>{f.count}</span>
                  ) : null}
                </button>
              );
            })}
          </div>
          {audioOk ? (
            <span className="hidden shrink-0 items-center gap-1.5 text-[12px] text-muted md:inline-flex">
              <Icon name="graphic_eq" size={14} />
              Tap a timestamp to seek
            </span>
          ) : (
            <span className="hidden shrink-0 items-center gap-1.5 text-[12px] text-muted md:inline-flex">
              <Icon name="schedule" size={14} />
              Tap a timestamp to jump
            </span>
          )}
        </div>
      </div>

      <div className="flex-1 px-6 pb-6 pt-5 sm:px-7">
        {detail.audio_available && audioErr ? (
          <p className="mb-4 flex items-center gap-2 rounded-[14px] border border-line bg-panel px-3.5 py-2.5 text-[12.5px] text-muted">
            <Icon name="volume_off" size={15} />
            Audio playback isn&apos;t available for this capture — timestamps still highlight the moment in the notes.
          </p>
        ) : null}

        {nothingYet ? (
          <EmptyState
            icon="menu_book"
            title="No notes yet"
            body={
              detail.status === "live"
                ? "The classroom device is connected. Transcript lines, formulas and board photos will appear here as they arrive."
                : "This lecture has no transcript or board notes yet. Start a live recording or simulate the classroom device to see the pipeline in action."
            }
          />
        ) : visible.length === 0 ? (
          <EmptyState
            icon={filter === "formulas" ? "function" : filter === "board" ? "image" : "graphic_eq"}
            title={
              filter === "formulas"
                ? "No formulas on the board yet"
                : filter === "board"
                  ? "No diagrams or board notes yet"
                  : "No transcript yet"
            }
            body="Try another view of the notes, or check back once more captures have been processed."
            action={
              <Button size="sm" pill onClick={() => setFilter("all")}>
                Show all notes
              </Button>
            }
            compact
          />
        ) : (
          <div className="space-y-3.5">
            {visible.map((entry) => {
              if (entry.kind === "segment") {
                const seg = entry.segment;
                const active = isSegmentActive(seg);
                const flashing = flash !== null && Math.abs(entry.ms - flash) < 1;
                return (
                  <div
                    key={entry.key}
                    data-ms={entry.ms}
                    className={cx(
                      "-mx-2 flex items-start gap-3 rounded-2xl px-2 py-1.5 transition-colors duration-300",
                      active && "bg-panel/80",
                      flashing && "note-flash",
                    )}
                  >
                    <button
                      type="button"
                      onClick={() => seek(seg.start_ms)}
                      title={audioOk ? `Play from ${seg.timestamp}` : `Highlight ${seg.timestamp}`}
                      className={cx(
                        "mt-[2px] inline-flex h-7 shrink-0 items-center rounded-full border px-2.5 font-mono text-[11.5px] font-medium transition-colors duration-150",
                        active
                          ? "border-primary bg-primary text-onprimary"
                          : "border-line bg-panel text-ink/75 hover:border-primary hover:bg-primary hover:text-onprimary",
                      )}
                    >
                      {seg.timestamp}
                    </button>
                    <p className="min-w-0 flex-1 text-[15px] leading-[1.7] text-ink/90">{seg.text}</p>
                  </div>
                );
              }
              const item = entry.board;
              const flashing = flash !== null && Math.abs(entry.ms - flash) < 1;
              if (entry.kind === "formula") {
                return (
                  <FormulaCard
                    key={entry.key}
                    item={item}
                    token={token}
                    flashing={flashing}
                    onSeek={() => seek(item.offset_ms)}
                    onCopied={onCopied}
                  />
                );
              }
              if (entry.kind === "diagram") {
                return (
                  <DiagramCard
                    key={entry.key}
                    item={item}
                    token={token}
                    flashing={flashing}
                    onSeek={() => seek(item.offset_ms)}
                  />
                );
              }
              return (
                <article
                  key={entry.key}
                  data-ms={entry.ms}
                  className={cx(
                    "rounded-[18px] border border-line/80 bg-panel/45 px-4 py-3.5",
                    flashing && "note-flash",
                  )}
                >
                  <div className="flex items-start gap-3">
                    <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-line bg-card text-ink">
                      <Icon name="sticky_note_2" size={15} />
                    </span>
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h4 className="text-[13.5px] font-medium tracking-[-0.01em] text-ink">{item.title || "Board note"}</h4>
                        <TimestampButton label={item.timestamp} onClick={() => seek(item.offset_ms)} />
                      </div>
                      {item.description ? (
                        <p className="mt-1 text-[13.5px] leading-relaxed text-muted">{item.description}</p>
                      ) : null}
                    </div>
                  </div>
                </article>
              );
            })}
          </div>
        )}
      </div>

      {/* Floating audio scrubber — only for lectures with real uploaded audio */}
      {audioOk && audioSrc ? (
        <div className="sticky bottom-4 z-20 mt-auto px-6 pb-1 sm:px-7">
          <div className="flex items-center gap-3 rounded-full border border-line bg-card/95 py-2 pl-2 pr-4 shadow-lift backdrop-blur">
            <audio
              ref={audioRef}
              src={audioSrc}
              preload="metadata"
              onLoadedMetadata={(e) => {
                const d = e.currentTarget.duration;
                if (Number.isFinite(d) && d > 0) setDuration(d);
              }}
              onTimeUpdate={(e) => setCurrent(e.currentTarget.currentTime)}
              onPlay={() => setPlaying(true)}
              onPause={() => setPlaying(false)}
              onEnded={() => setPlaying(false)}
              onError={() => {
                setAudioErr(true);
                setAudioOk(false);
                setPlaying(false);
              }}
            />
            <button
              type="button"
              aria-label={playing ? "Pause audio" : "Play audio"}
              onClick={() => {
                const a = audioRef.current;
                if (!a) return;
                if (playing) a.pause();
                else void a.play().catch(() => {});
              }}
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-primary text-onprimary transition-colors hover:bg-[#242424]"
            >
              <Icon name={playing ? "pause" : "play_arrow"} size={19} fill />
            </button>
            <span className="w-[42px] shrink-0 text-right font-mono text-[11.5px] tabular-nums text-ink">
              {formatClock(current)}
            </span>
            <div className="relative h-5 min-w-0 flex-1">
              <div className="pointer-events-none absolute inset-x-0 top-1/2 h-[4px] -translate-y-1/2 overflow-hidden rounded-full bg-line">
                <div
                  className="h-full rounded-full bg-primary"
                  style={{ width: `${duration > 0 ? Math.min(100, (current / duration) * 100) : 0}%` }}
                />
              </div>
              <input
                type="range"
                min={0}
                max={Math.max(duration, 0.1)}
                step={0.05}
                value={Math.min(current, Math.max(duration, 0.1))}
                aria-label="Seek audio"
                onChange={(e) => {
                  const v = Number(e.target.value);
                  setCurrent(v);
                  if (audioRef.current) audioRef.current.currentTime = v;
                }}
                className="absolute inset-0 h-full w-full cursor-pointer appearance-none bg-transparent [&::-webkit-slider-runnable-track]:h-[18px] [&::-webkit-slider-runnable-track]:bg-transparent [&::-webkit-slider-thumb]:h-3 [&::-webkit-slider-thumb]:w-3 [&::-webkit-slider-thumb]:appearance-none [&::-webkit-slider-thumb]:rounded-full [&::-webkit-slider-thumb]:border-2 [&::-webkit-slider-thumb]:border-card [&::-webkit-slider-thumb]:bg-primary [&::-webkit-slider-thumb]:shadow"
              />
            </div>
            <span className="w-[42px] shrink-0 font-mono text-[11.5px] tabular-nums text-muted">{formatClock(duration)}</span>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function TimestampButton({ label, onClick, tone = "light" }: { label: string; onClick: () => void; tone?: "light" | "dark" }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cx(
        "inline-flex h-7 shrink-0 items-center rounded-full border px-2.5 font-mono text-[11.5px] font-medium transition-colors duration-150",
        tone === "dark"
          ? "border-primary/20 bg-primary text-onprimary hover:bg-[#2a2a2a]"
          : "border-line bg-card text-ink/75 hover:border-primary hover:bg-primary hover:text-onprimary",
      )}
    >
      {label}
    </button>
  );
}

function FormulaCard({
  item,
  token,
  flashing,
  onSeek,
  onCopied,
}: {
  item: BoardItem;
  token: string;
  flashing: boolean;
  onSeek: () => void;
  onCopied: (message: string) => void;
}) {
  const [showBoard, setShowBoard] = useState(false);
  const [imgLoaded, setImgLoaded] = useState(false);
  const latex = item.latex || "";
  return (
    <article
      data-ms={item.offset_ms}
      className={cx("rounded-[24px] border border-line bg-panel/70 p-4 sm:p-5", flashing && "note-flash")}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 items-center gap-3">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary text-onprimary">
            <Icon name="function" size={17} />
          </span>
          <div className="min-w-0">
            <p className="text-[11.5px] font-medium leading-none text-muted">Key formula</p>
            <h4 className="mt-1 truncate text-[14.5px] font-medium leading-snug tracking-[-0.015em] text-ink" title={item.title}>
              {item.title || "Formula"}
            </h4>
          </div>
        </div>
        <TimestampButton label={item.timestamp} onClick={onSeek} tone="dark" />
      </div>

      <div className="mt-4 overflow-x-auto rounded-[16px] border border-line/80 bg-card px-4 py-4 sm:px-6">
        <div className="inline-block min-w-full text-center">
          <Tex latex={latex} />
        </div>
      </div>

      {item.description ? (
        <p className="mt-3.5 text-[13.5px] leading-[1.65] text-muted">{item.description}</p>
      ) : null}

      <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
        <CopyButton
          text={latex}
          label="Copy LaTeX"
          className="-ml-2"
          onResult={(ok) => onCopied(ok ? "LaTeX copied to clipboard" : "Couldn't copy — select the formula text instead")}
        />
        {item.image_url ? (
          <button
            type="button"
            onClick={() => setShowBoard((v) => !v)}
            aria-expanded={showBoard}
            className={cx(
              "inline-flex h-8 items-center gap-1.5 rounded-full border px-3 text-[12.5px] font-medium transition-colors",
              showBoard
                ? "border-primary bg-primary text-onprimary"
                : "border-line bg-card text-ink hover:border-[#CFCEC9]",
            )}
          >
            <Icon name={showBoard ? "visibility_off" : "image"} size={15} />
            {showBoard ? "Hide board photo" : "Board photo"}
          </button>
        ) : null}
      </div>

      {showBoard && item.image_url ? (
        <div className="relative mt-3 overflow-hidden rounded-[16px] border border-line bg-card animate-fade-in">
          {!imgLoaded ? <div className="skeleton absolute inset-0 rounded-none" /> : null}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={mediaUrl(item.image_url, token)}
            alt={`Board capture for ${item.title || "formula"}`}
            className={cx("h-auto w-full transition-opacity duration-300", imgLoaded ? "opacity-100" : "opacity-0")}
            onLoad={() => setImgLoaded(true)}
            onError={() => setImgLoaded(true)}
          />
        </div>
      ) : null}
    </article>
  );
}

function DiagramCard({
  item,
  token,
  flashing,
  onSeek,
}: {
  item: BoardItem;
  token: string;
  flashing: boolean;
  onSeek: () => void;
}) {
  const [zoom, setZoom] = useState(false);
  const [loaded, setLoaded] = useState(false);
  return (
    <article
      data-ms={item.offset_ms}
      className={cx("overflow-hidden rounded-[24px] border border-line bg-white", flashing && "note-flash")}
    >
      {item.image_url ? (
        <button
          type="button"
          onClick={() => setZoom(true)}
          className="group relative block w-full cursor-zoom-in overflow-hidden bg-panel text-left"
          aria-label={`Enlarge board diagram: ${item.title || "diagram"}`}
        >
          {!loaded ? <div className="skeleton h-[220px] w-full rounded-none sm:h-[300px]" /> : null}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={mediaUrl(item.image_url, token)}
            alt={item.description || item.title || "Board diagram"}
            loading="lazy"
            className={cx(
              "h-auto w-full transition-opacity duration-300",
              loaded ? "opacity-100" : "absolute inset-0 h-full w-full opacity-0",
            )}
            onLoad={() => setLoaded(true)}
            onError={() => setLoaded(true)}
          />
          <span className="pointer-events-none absolute right-3 top-3 inline-flex h-8 w-8 items-center justify-center rounded-full bg-card/90 text-ink opacity-0 shadow-chip backdrop-blur transition-opacity group-hover:opacity-100">
            <Icon name="zoom_in" size={17} />
          </span>
        </button>
      ) : null}
      <div className="border-t border-line/70 bg-card px-4 py-4 sm:px-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Pill tone="outline" icon="image">
            Diagram
          </Pill>
          <TimestampButton label={item.timestamp} onClick={onSeek} />
        </div>
        <h4 className="mt-2.5 text-[15px] font-medium leading-snug tracking-[-0.015em] text-ink">
          {item.title || "Whiteboard diagram"}
        </h4>
        {item.description ? (
          <p className="mt-1.5 text-[13.5px] leading-[1.65] text-muted">{item.description}</p>
        ) : null}
      </div>

      <Modal
        open={zoom}
        onClose={() => setZoom(false)}
        title={item.title || "Whiteboard diagram"}
        subtitle={`${item.timestamp} · Board capture`}
        width={920}
      >
        {item.image_url ? (
          <div className="overflow-hidden rounded-[18px] border border-line bg-panel">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={mediaUrl(item.image_url, token)} alt={item.description || item.title || "Board diagram"} className="h-auto max-h-[62vh] w-full object-contain" />
          </div>
        ) : null}
        {item.description ? <p className="mt-4 text-[13.5px] leading-relaxed text-muted">{item.description}</p> : null}
      </Modal>
    </article>
  );
}
