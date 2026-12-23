"use client";

import { Button, EmptyState, Icon, IconButton, Skeleton, cx } from "./ui";
import { initials, lectureNumber, shortTitle } from "@/lib/format";
import type { GlobalView, Lecture, Tab, User, View } from "@/lib/types";

interface SidebarProps {
  user: User;
  lectures: Lecture[];
  loading: boolean;
  error: string | null;
  selectedId: string | null;
  view: View;
  onSelectLecture: (id: string, tab?: Tab) => void;
  onNavigate: (view: GlobalView) => void;
  onNewLecture: () => void;
  onRetry: () => void;
  onLogout: () => void;
  onClose?: () => void;
}

const TABS: Tab[] = ["record", "understand", "summarize", "ask"];

const NAV: Array<{ view: GlobalView; label: string; icon: string }> = [
  { view: "archive", label: "Archive search", icon: "manage_search" },
  { view: "teacher", label: "Teacher view", icon: "co_present" },
  { view: "settings", label: "Settings", icon: "tune" },
];

export function Sidebar({
  user,
  lectures,
  loading,
  error,
  selectedId,
  view,
  onSelectLecture,
  onNavigate,
  onNewLecture,
  onRetry,
  onLogout,
  onClose,
}: SidebarProps) {
  const isTeacher = user.role === "teacher";
  const inTabs = (TABS as string[]).includes(view);

  return (
    <aside className="flex h-full w-[286px] shrink-0 flex-col pb-3 pl-4 pr-1 pt-2">
      {/* Heading */}
      <div className="flex items-center justify-between px-2 pb-2.5">
        <div className="flex items-center gap-2">
          <h2 className="text-[13px] font-semibold tracking-[-0.01em] text-ink">Lectures</h2>
          {!loading && !error ? (
            <span className="rounded-full bg-panel px-2 py-0.5 text-[11px] font-medium tabular-nums text-muted">{lectures.length}</span>
          ) : null}
        </div>
        {onClose ? <IconButton icon="close" label="Close sidebar" onClick={onClose} className="lg:hidden" /> : null}
      </div>

      {isTeacher ? (
        <div className="px-1 pb-2.5">
          <button
            type="button"
            onClick={onNewLecture}
            className="flex h-9 w-full items-center gap-2 rounded-[12px] border border-dashed border-[#CFCEC9] bg-card/60 px-3 text-[13px] font-medium text-ink transition-colors hover:border-ink/40 hover:bg-card"
          >
            <span className="flex h-5 w-5 items-center justify-center rounded-full bg-primary text-onprimary">
              <Icon name="add" size={14} />
            </span>
            New lecture
          </button>
        </div>
      ) : null}

      {/* Lecture list */}
      <div className="min-h-0 flex-1 overflow-y-auto pb-2 pr-2.5" style={{ scrollbarGutter: "stable" }}>
        {loading && lectures.length === 0 ? (
          <div className="space-y-2 px-1 pt-1">
            {[0, 1, 2].map((i) => (
              <div key={i} className="rounded-[20px] border border-line/70 bg-card/50 p-3.5">
                <Skeleton className="h-3.5 w-2/3" />
                <Skeleton className="mt-2.5 h-3 w-1/2" />
                <Skeleton className="mt-2 h-3 w-3/4" />
              </div>
            ))}
          </div>
        ) : error && lectures.length === 0 ? (
          <div className="px-1 pt-1">
            <EmptyState
              icon="cloud_off"
              title="Can't load lectures"
              body={error}
              action={
                <Button size="sm" pill icon="refresh" onClick={onRetry}>
                  Try again
                </Button>
              }
              compact
            />
          </div>
        ) : lectures.length === 0 ? (
          <div className="px-1 pt-1">
            <EmptyState
              icon="library_books"
              title="No lectures yet"
              body={
                isTeacher
                  ? "Create a lecture with New lecture above, then simulate the classroom device to fill it in."
                  : "When your teacher records a class, it will show up here."
              }
              compact
            />
          </div>
        ) : (
          <div className="space-y-1.5 px-1 pt-0.5">
            {lectures.map((lec) => {
              const active = inTabs && lec.id === selectedId;
              const num = lectureNumber(lec.title);
              return (
                <button
                  key={lec.id}
                  type="button"
                  data-lecture-id={lec.id}
                  onClick={() => onSelectLecture(lec.id, "understand")}
                  aria-current={active ? "page" : undefined}
                  className={cx(
                    "group block w-full rounded-[20px] border px-3.5 py-3 text-left transition-all duration-150",
                    active
                      ? "border-line bg-card shadow-soft"
                      : "border-transparent hover:border-line/80 hover:bg-card/60",
                  )}
                >
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="min-w-0 flex-1 text-[13.5px] font-medium leading-snug tracking-[-0.012em] text-ink">
                      {shortTitle(lec.title)}
                    </h3>
                    {lec.status === "live" ? (
                      <span className="mt-[3px] inline-flex shrink-0 items-center gap-1 rounded-full bg-primary px-2 py-[2px] text-[10.5px] font-medium text-onprimary">
                        <span className="h-1.5 w-1.5 rounded-full bg-onprimary animate-pulse-dot" />
                        Live
                      </span>
                    ) : num ? (
                      <span className="mt-[2px] shrink-0 rounded-full border border-line bg-panel px-1.5 py-[1px] font-mono text-[10px] font-medium text-muted">
                        {num.replace(/^Lecture\s+/i, "L")}
                      </span>
                    ) : null}
                  </div>
                  <p className="mt-1 text-[12px] leading-snug text-ink/70">
                    {lec.course} <span className="text-muted">·</span> {lec.date_label}
                  </p>
                  <p className="mt-0.5 text-[12px] leading-snug text-muted">
                    {lec.duration_label} <span className="text-muted/60">·</span> {lec.formula_count}{" "}
                    {lec.formula_count === 1 ? "formula" : "formulas"}
                    {lec.is_demo ? (
                      <>
                        {" "}
                        <span className="text-muted/60">·</span> demo
                      </>
                    ) : null}
                  </p>
                </button>
              );
            })}
          </div>
        )}
      </div>

      {/* Footer navigation */}
      <div className="mt-2 shrink-0 border-t border-line/80 px-1 pt-3">
        <nav aria-label="Workspace" className="space-y-0.5">
          {NAV.map((item) => {
            const active = view === item.view;
            return (
              <button
                key={item.view}
                type="button"
                onClick={() => onNavigate(item.view)}
                aria-current={active ? "page" : undefined}
                className={cx(
                  "flex h-9 w-full items-center gap-2.5 rounded-[11px] px-2.5 text-[13px] font-medium transition-colors",
                  active ? "bg-card text-ink shadow-chip" : "text-muted hover:bg-panel/70 hover:text-ink",
                )}
              >
                <Icon name={item.icon} size={17} className={active ? "text-ink" : "text-muted"} />
                <span className="flex-1 text-left">{item.label}</span>
                {item.view === "teacher" && !isTeacher ? (
                  <Icon name="lock" size={13} className="text-muted/70" />
                ) : null}
              </button>
            );
          })}
        </nav>

        {/* Account card */}
        <div className="mt-3 flex items-center gap-2.5 rounded-[18px] border border-line bg-card px-2.5 py-2 shadow-chip">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary text-[11.5px] font-semibold text-onprimary">
            {initials(user.name)}
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate text-[12.5px] font-medium leading-tight text-ink">{user.name}</p>
            <p className="mt-0.5 flex items-center gap-1 text-[11px] leading-tight text-muted">
              {isTeacher ? "Teacher" : "Student"}
              <span className="text-muted/50">·</span>
              <span className="truncate">{user.email}</span>
            </p>
          </div>
          <IconButton icon="logout" label="Sign out" size={16} onClick={onLogout} />
        </div>
      </div>
    </aside>
  );
}
