"use client";

import { useMemo, useState } from "react";
import { api, errorMessage, mediaUrl } from "@/lib/api";
import { formatDateTime, formatTime, pluralize, relativeFromNow } from "@/lib/format";
import type { LectureDetail, User } from "@/lib/types";
import { Button, EmptyState, Icon, Modal, Pill, cx, useToast } from "./ui";

interface RecordProps {
  detail: LectureDetail;
  user: User;
  token: string;
  simulating: boolean;
  onSimulate: () => void;
  onChanged: () => void;
  onJump: (ms: number) => void;
  onOpenSettings: () => void;
}

interface FeedRow {
  key: string;
  ms: number;
  icon: string;
  label: string;
  title: string;
  text: string;
  timestamp: string;
}

export function Record({ detail, user, token, simulating, onSimulate, onChanged, onJump, onOpenSettings }: RecordProps) {
  const isTeacher = user.role === "teacher";
  const toast = useToast();
  const [finishing, setFinishing] = useState(false);
  const [boardZoom, setBoardZoom] = useState(false);
  const [boardLoaded, setBoardLoaded] = useState(false);
  const [importingPhotos, setImportingPhotos] = useState(false);

  const finish = async () => {
    setFinishing(true);
    try {
      await api.finishLecture(detail.id);
      toast("Lecture finished — generating the summary now.");
      onChanged();
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setFinishing(false);
    }
  };

  const importPhotos = async () => {
    setImportingPhotos(true);
    try {
      const res = await api.importPhotos(detail.id);
      toast(
        `Imported ${res.imported} photo${res.imported !== 1 ? "s" : ""} from C:\\Users\\sives\\photos${res.skipped > 0 ? ` (${res.skipped} already imported)` : ""}`
      );
      onChanged();
    } catch (err) {
      toast(errorMessage(err), "error");
    } finally {
      setImportingPhotos(false);
    }
  };

  const feed = useMemo<FeedRow[]>(() => {
    const rows: FeedRow[] = [];
    for (const s of detail.transcript) {
      rows.push({ key: `s-${s.id}`, ms: s.start_ms, icon: "graphic_eq", label: "Transcript", title: "Spoken line", text: s.text, timestamp: s.timestamp });
    }
    for (const b of detail.board_items) {
      rows.push({
        key: `b-${b.id}`,
        ms: b.offset_ms,
        icon: b.kind === "formula" ? "function" : b.kind === "diagram" ? "image" : "sticky_note_2",
        label: b.kind === "formula" ? "Key formula" : b.kind === "diagram" ? "Diagram" : "Board note",
        title: b.title || "Board item",
        text: b.description || (b.latex ? b.latex : ""),
        timestamp: b.timestamp,
      });
    }
    rows.sort((a, b) => b.ms - a.ms);
    return rows.slice(0, 7);
  }, [detail.transcript, detail.board_items]);

  const live = detail.status === "live";
  const completed = detail.status === "completed";
  const summaryNote =
    detail.summary_status === "ready"
      ? "Summary ready"
      : detail.summary_status === "failed"
        ? "Summary failed"
        : detail.summary_status === "pending" || detail.summary_status === "generating"
          ? "Writing summary…"
          : "No summary yet";

  return (
    <div className="space-y-4 px-6 pb-10 pt-5 sm:px-7">
      {/* Status hero */}
      <section className="flex flex-wrap items-center justify-between gap-4 rounded-[24px] border border-line bg-panel/70 p-5">
        <div className="flex min-w-0 items-center gap-4">
          <span
            className={cx(
              "flex h-12 w-12 shrink-0 items-center justify-center rounded-[18px]",
              live ? "bg-primary text-onprimary" : "border border-line bg-card text-ink",
            )}
          >
            {live ? (
              <span className="h-3 w-3 rounded-full bg-onprimary animate-pulse-dot" />
            ) : (
              <Icon name={completed ? "task_alt" : "schedule"} size={22} />
            )}
          </span>
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-[16px] font-semibold tracking-[-0.02em] text-ink">
                {live ? "Recording in progress" : completed ? "Lecture completed" : "Waiting to start"}
              </h3>
              {live ? <Pill tone="ink">Live now</Pill> : null}
            </div>
            <p className="mt-1 text-[13px] leading-relaxed text-muted">
              {live
                ? `Started at ${formatTime(detail.started_at)} · ${detail.device ? detail.device.name : "No capture device linked"} · captures are processed in the background`
                : completed
                  ? `Finished at ${formatTime(detail.ended_at)} · ${summaryNote}`
                  : "Start a recording or simulate the classroom device to begin capturing this lecture."}
            </p>
          </div>
        </div>
        {isTeacher && live ? (
          <Button variant="primary" pill size="md" icon="stop_circle" loading={finishing} onClick={finish}>
            Finish &amp; summarize
          </Button>
        ) : null}
      </section>

      {/* Stats */}
      <section className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        <StatCard icon="graphic_eq" label="Transcript lines" value={detail.transcript.length} />
        <StatCard icon="function" label="Formulas found" value={detail.formula_count} />
        <StatCard icon="image" label="Board items" value={detail.board_items.length} />
        <StatCard icon="forum" label="Questions asked" value={detail.question_count} />
      </section>

      {/* Device + simulate */}
      <section className="grid gap-3 md:grid-cols-2">
        <div className="flex flex-col rounded-[24px] border border-line bg-card p-5">
          <div className="flex items-center justify-between gap-2">
            <span className="flex items-center gap-2 text-[12.5px] font-medium text-muted">
              <Icon name="sensors" size={16} />
              Capture device
            </span>
            {detail.device ? (
              <Pill tone="outline">
                <span className={cx("h-1.5 w-1.5 rounded-full", detail.device.online ? "bg-ink" : "bg-line")} />
                {detail.device.online ? "Online" : "Offline"}
              </Pill>
            ) : null}
          </div>
          {detail.device ? (
            <>
              <h4 className="mt-2.5 text-[16px] font-medium tracking-[-0.02em] text-ink">{detail.device.name}</h4>
              <p className="mt-1 text-[12.5px] text-muted">
                {detail.device.online && detail.device.last_seen_at
                  ? `Heartbeat ${relativeFromNow(detail.device.last_seen_at)}`
                  : detail.device.last_seen_at
                    ? `Last seen ${relativeFromNow(detail.device.last_seen_at)}`
                    : "No heartbeat received yet"}
              </p>
            </>
          ) : (
            <h4 className="mt-2.5 text-[16px] font-medium tracking-[-0.02em] text-ink">No device linked</h4>
          )}
          <p className="mt-2 text-[13px] leading-relaxed text-muted">
            The Pi Zero W streams 60-second audio chunks and one board photo every 20 seconds. Every upload is queued,
            transcribed locally and indexed the moment it arrives.
          </p>
          {isTeacher ? (
            <div className="mt-4 flex flex-wrap gap-2">
              <Button size="sm" pill icon="settings" onClick={onOpenSettings}>
                Manage devices
              </Button>
              <Button size="sm" pill icon="image" loading={importingPhotos} onClick={importPhotos}>
                Import photos
              </Button>
            </div>
          ) : null}
        </div>

        {isTeacher ? (
          <div className="flex flex-col rounded-[24px] border border-line bg-panel/70 p-5">
            <span className="flex items-center gap-2 text-[12.5px] font-medium text-muted">
              <Icon name="bolt" size={16} />
              Simulate the classroom device
            </span>
            <h4 className="mt-2.5 text-[16px] font-medium tracking-[-0.02em] text-ink">Watch the whole pipeline, live</h4>
            <p className="mt-2 flex-1 text-[13px] leading-relaxed text-muted">
              Starts a fresh lecture and replays bundled audio and whiteboard photos through the real pipeline —
              Whisper-style transcription, board extraction, embeddings, then a summary. Everything streams in as it
              finishes.
            </p>
            <div className="mt-4">
              <Button variant="primary" pill size="md" icon="bolt" loading={simulating} onClick={onSimulate}>
                {simulating ? "Starting simulation…" : "Simulate device"}
              </Button>
            </div>
          </div>
        ) : (
          <div className="rounded-[24px] border border-line bg-panel/70 p-5">
            <span className="flex items-center gap-2 text-[12.5px] font-medium text-muted">
              <Icon name="auto_awesome" size={16} />
              What happens while you listen
            </span>
            <ul className="mt-3.5 space-y-3">
              {[
                { icon: "mic", title: "Audio is transcribed", body: "Each 60-second chunk becomes timestamped transcript lines." },
                { icon: "image", title: "The board is read", body: "Formulas, diagrams and notes are pulled from every photo." },
                { icon: "summarize", title: "Notes write themselves", body: "When class ends, a summary and formula sheet are ready." },
              ].map((row) => (
                <li key={row.title} className="flex items-start gap-3">
                  <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-line bg-card text-ink">
                    <Icon name={row.icon} size={15} />
                  </span>
                  <span className="min-w-0">
                    <span className="block text-[13.5px] font-medium text-ink">{row.title}</span>
                    <span className="block text-[12.5px] leading-relaxed text-muted">{row.body}</span>
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </section>

      {/* Latest board */}
      <section className="overflow-hidden rounded-[24px] border border-line bg-card">
        <div className="flex items-center justify-between gap-3 px-5 pb-3 pt-4">
          <div className="flex items-center gap-2 text-[13px] font-medium text-ink">
            <Icon name="photo_camera" size={16} />
            Latest board capture
          </div>
          {detail.latest_board_at ? (
            <span className="text-[12px] text-muted">{formatDateTime(detail.latest_board_at)}</span>
          ) : null}
        </div>
        {detail.latest_board_url ? (
          <div className="px-5 pb-5">
            <button
              type="button"
              onClick={() => setBoardZoom(true)}
              className="group relative block w-full cursor-zoom-in overflow-hidden rounded-[18px] border border-line bg-panel"
              aria-label="Enlarge latest board capture"
            >
              {!boardLoaded ? <div className="skeleton h-[200px] w-full rounded-none sm:h-[260px]" /> : null}
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                key={detail.latest_board_url}
                src={mediaUrl(detail.latest_board_url, token)}
                alt="Latest whiteboard capture"
                className={cx("h-auto w-full transition-opacity duration-300", boardLoaded ? "opacity-100" : "absolute inset-0 h-full w-full opacity-0")}
                onLoad={() => setBoardLoaded(true)}
                onError={() => setBoardLoaded(true)}
              />
              <span className="pointer-events-none absolute right-3 top-3 inline-flex h-8 w-8 items-center justify-center rounded-full bg-card/90 text-ink opacity-0 shadow-chip backdrop-blur transition-opacity group-hover:opacity-100">
                <Icon name="zoom_in" size={17} />
              </span>
            </button>
          </div>
        ) : (
          <div className="px-5 pb-5">
            <EmptyState
              icon="photo_camera"
              title="No board captures yet"
              body={live ? "The first whiteboard photo will appear here as soon as the device uploads it." : "Board photos captured during the lecture will appear here."}
              compact
            />
          </div>
        )}
      </section>

      {/* Pipeline stream */}
      <section className="rounded-[24px] border border-line bg-card">
        <div className="flex flex-wrap items-center justify-between gap-2 px-5 pb-3 pt-4">
          <div className="flex items-center gap-2 text-[13px] font-medium text-ink">
            <Icon name="graphic_eq" size={16} />
            Pipeline stream
          </div>
          {detail.pending_captures > 0 ? (
            <span className="inline-flex items-center gap-1.5 text-[12px] text-muted">
              <Icon name="progress_activity" size={14} spin />
              Processing {pluralize(detail.pending_captures, "capture")}…
            </span>
          ) : (
            <span className="text-[12px] text-muted">
              {detail.captures_count > 0 ? `${pluralize(detail.captures_count, "capture")} received` : "Waiting for captures"}
            </span>
          )}
        </div>
        {feed.length === 0 ? (
          <EmptyState
            icon="stream"
            title="Nothing has streamed in yet"
            body={
              isTeacher
                ? "Use “Simulate device” above to stream bundled audio and board photos through the real pipeline."
                : "Transcript lines, formulas and board notes will appear here as the lecture is captured."
            }
            compact
          />
        ) : (
          <ul className="divide-y divide-line/70 border-t border-line/70">
            {feed.map((row) => (
              <li key={row.key}>
                <button
                  type="button"
                  onClick={() => onJump(row.ms)}
                  className="flex w-full items-start gap-3 px-5 py-3.5 text-left transition-colors hover:bg-panel/50"
                >
                  <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-line bg-panel text-ink">
                    <Icon name={row.icon} size={16} />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="flex items-baseline justify-between gap-3">
                      <span className="truncate text-[13px] font-medium text-ink">
                        {row.label} <span className="font-normal text-muted">· {row.title}</span>
                      </span>
                      <span className="shrink-0 font-mono text-[11.5px] text-muted">{row.timestamp}</span>
                    </span>
                    <span className="mt-0.5 line-clamp-2 block text-[13px] leading-relaxed text-muted">{row.text}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <Modal open={boardZoom} onClose={() => setBoardZoom(false)} title="Latest board capture" subtitle={detail.latest_board_at ? formatDateTime(detail.latest_board_at) : undefined} width={920}>
        {detail.latest_board_url ? (
          <div className="overflow-hidden rounded-[18px] border border-line bg-panel">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={mediaUrl(detail.latest_board_url, token)} alt="Latest whiteboard capture" className="h-auto max-h-[62vh] w-full object-contain" />
          </div>
        ) : null}
      </Modal>
    </div>
  );
}

function StatCard({ icon, label, value }: { icon: string; label: string; value: number }) {
  return (
    <div className="rounded-[20px] border border-line bg-card px-4 py-3.5">
      <div className="flex items-center gap-2 text-[12px] font-medium text-muted">
        <Icon name={icon} size={15} />
        {label}
      </div>
      <div className="mt-2 text-[28px] font-semibold leading-none tracking-[-0.04em] text-ink tabular-nums">{value}</div>
    </div>
  );
}
