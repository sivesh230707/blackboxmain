"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { api, errorMessage, getApiBase } from "@/lib/api";
import { copyText } from "@/lib/clipboard";
import { bridge } from "@/lib/desktop";
import { formatDay, lectureNumber, shortTitle } from "@/lib/format";
import type { LectureQuestionCount, ShareInfo, TeacherAnalytics, User } from "@/lib/types";
import { Button, EmptyState, ErrorState, Icon, Modal, Pill, Skeleton, cx, useToast } from "./ui";

interface TeacherProps {
  user: User;
  tick: number;
  onOpenLecture: (lectureId: string) => void;
}

export function Teacher({ user, tick, onOpenLecture }: TeacherProps) {
  const toast = useToast();
  const isTeacher = user.role === "teacher";
  const [analytics, setAnalytics] = useState<TeacherAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Share dialog state
  const [shareTarget, setShareTarget] = useState<LectureQuestionCount | null>(null);
  const [share, setShare] = useState<ShareInfo | null>(null);
  const [shareLoading, setShareLoading] = useState(false);
  const [shareError, setShareError] = useState<string | null>(null);
  const [confirmRevoke, setConfirmRevoke] = useState(false);
  const [revoking, setRevoking] = useState(false);
  const [copied, setCopied] = useState(false);

  const load = useCallback(
    async (mode: "initial" | "refresh" | "silent" = "initial") => {
      if (!isTeacher) {
        setLoading(false);
        return;
      }
      if (mode === "initial") setLoading(true);
      if (mode === "refresh") setRefreshing(true);
      setError(null);
      try {
        const res = await api.analytics();
        setAnalytics(res);
      } catch (err) {
        if (mode !== "silent") setError(errorMessage(err));
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [isTeacher],
  );

  useEffect(() => {
    void load("initial");
  }, [load]);

  // Live refresh when questions arrive (or the user clicks refresh).
  useEffect(() => {
    if (tick === 0) return;
    void load("silent");
  }, [tick, load]);

  const shareUrl = useMemo(() => {
    if (!share) return "";
    return share.url || `${getApiBase()}${share.path}`;
  }, [share]);

  const localOnlyUrl = useMemo(() => /\/\/(127\.0\.0\.1|localhost|\[::1\])[:/]/i.test(shareUrl), [shareUrl]);

  const closeShare = () => {
    setShareTarget(null);
    setShare(null);
    setShareError(null);
    setConfirmRevoke(false);
    setCopied(false);
  };

  const openShare = async (lec: LectureQuestionCount) => {
    setShareTarget(lec);
    setShare(null);
    setShareError(null);
    setShareLoading(true);
    setConfirmRevoke(false);
    setCopied(false);
    try {
      let info: ShareInfo;
      if (lec.share_token) {
        try {
          info = await api.shareLink(lec.lecture_id);
        } catch {
          info = await api.createShare(lec.lecture_id);
        }
      } else {
        info = await api.createShare(lec.lecture_id);
      }
      setShare(info);
      void load("silent");
    } catch (err) {
      setShareError(errorMessage(err));
    } finally {
      setShareLoading(false);
    }
  };

  const copyLink = async () => {
    if (!shareUrl) return;
    const ok = await copyText(shareUrl);
    if (ok) {
      setCopied(true);
      toast("Share link copied to clipboard");
      window.setTimeout(() => setCopied(false), 2000);
    } else {
      toast("Couldn't copy the link — select it and copy manually", "error");
    }
  };

  const openLink = () => {
    if (!shareUrl) return;
    const ext = bridge()?.openExternal;
    if (ext) {
      void ext(shareUrl);
      return;
    }
    window.open(shareUrl, "_blank", "noopener,noreferrer");
  };

  const revokeLink = async () => {
    if (!shareTarget) return;
    setRevoking(true);
    try {
      await api.revokeShare(shareTarget.lecture_id);
      toast("Share link revoked");
      closeShare();
      void load("silent");
    } catch (err) {
      toast(errorMessage(err), "error");
      setConfirmRevoke(false);
    } finally {
      setRevoking(false);
    }
  };

  // ---------------------------------------------------------------- student lock
  if (!isTeacher) {
    return (
      <div className="flex h-full min-h-0 flex-col">
        <div className="shrink-0 border-b border-line/80 px-6 pb-5 pt-6 sm:px-8">
          <h1 className="text-[26px] font-semibold leading-tight tracking-[-0.04em] text-ink">Teacher view</h1>
          <p className="mt-1.5 text-[13.5px] leading-relaxed text-muted">
            Most-asked topics, per-lecture question counts and shareable notes.
          </p>
        </div>
        <div className="flex min-h-0 flex-1 items-center justify-center overflow-y-auto px-6 py-10 sm:px-8">
          <EmptyState
            icon="lock"
            title="Teacher view is for teachers"
            body={
              <>
                Sign in with a teacher account to see which topics your class asks about most, how many questions each
                lecture received, and to share read-only notes. The demo teacher is{" "}
                <span className="font-medium text-ink">teacher@blackbox.local</span>.
              </>
            }
          />
        </div>
      </div>
    );
  }

  const total = analytics?.total_questions ?? 0;
  const answered = analytics?.answered_questions ?? 0;
  const refused = Math.max(0, total - answered);
  const answeredPct = total > 0 ? Math.round((answered / total) * 100) : 0;
  const topTopic = analytics?.top_topics[0];
  const maxTopic = Math.max(1, ...(analytics?.top_topics.map((t) => t.count) ?? [1]));

  return (
    <div className="flex h-full min-h-0 flex-col">
      {/* Header */}
      <div className="shrink-0 border-b border-line/80 px-6 pb-5 pt-6 sm:px-8">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h1 className="text-[26px] font-semibold leading-tight tracking-[-0.04em] text-ink">Teacher view</h1>
            <p className="mt-1.5 max-w-[620px] text-[13.5px] leading-relaxed text-muted">
              See what your class is asking about, how each lecture is landing, and send read-only notes to students
              with a link you can revoke at any time.
            </p>
          </div>
          <Button
            size="sm"
            pill
            icon="refresh"
            loading={refreshing}
            onClick={() => void load("refresh")}
            disabled={loading}
          >
            Refresh
          </Button>
        </div>
      </div>

      {/* Body */}
      <div className="min-h-0 flex-1 overflow-y-auto px-6 py-5 sm:px-8">
        <div className="mx-auto max-w-[1080px] pb-8">
          {loading && !analytics ? (
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                {[0, 1, 2, 3].map((i) => (
                  <Skeleton key={i} className="h-[104px] rounded-[22px]" />
                ))}
              </div>
              <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
                <Skeleton className="h-[340px] rounded-[26px]" />
                <Skeleton className="h-[340px] rounded-[26px]" />
              </div>
            </div>
          ) : error && !analytics ? (
            <ErrorState title="Couldn't load teacher analytics" message={error} onRetry={() => void load("initial")} />
          ) : analytics ? (
            <>
              {error ? (
                <div className="mb-4 flex items-center justify-between gap-3 rounded-[16px] border border-error/15 bg-errorbg px-4 py-2.5 text-[12.5px] text-error">
                  <span>Couldn&apos;t refresh: {error}</span>
                  <Button size="sm" pill variant="ghost" onClick={() => void load("refresh")}>
                    Retry
                  </Button>
                </div>
              ) : null}

              {/* Stats */}
              <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                <StatTile icon="forum" label="Total questions" value={String(total)} note="Asked across all lectures" />
                <StatTile
                  icon="task_alt"
                  label="Answered from notes"
                  value={String(answered)}
                  note={total > 0 ? `${answeredPct}% grounded in the lecture` : "No questions yet"}
                />
                <StatTile
                  icon="block"
                  label="Refused as off-topic"
                  value={String(refused)}
                  note="Not covered in the lecture"
                />
                <div className="rounded-[22px] border border-line bg-panel/70 px-4 py-3.5">
                  <div className="flex items-center gap-2 text-[12px] font-medium text-muted">
                    <Icon name="local_fire_department" size={15} />
                    Top topic
                  </div>
                  <div className="mt-2 truncate text-[19px] font-semibold leading-tight tracking-[-0.03em] text-ink">
                    {topTopic ? topTopic.topic : "—"}
                  </div>
                  <div className="mt-1.5 text-[12px] text-muted">
                    {topTopic ? `${topTopic.count} ${topTopic.count === 1 ? "question" : "questions"}` : "No topics yet"}
                  </div>
                </div>
              </div>

              <div className="mt-4 grid items-start gap-4 lg:grid-cols-[minmax(0,0.95fr)_minmax(0,1.15fr)]">
                {/* Most-asked topics */}
                <section className="rounded-[26px] border border-line bg-card p-5 shadow-soft sm:p-6">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <h2 className="text-[16px] font-semibold tracking-[-0.02em] text-ink">Most-asked topics</h2>
                      <p className="mt-1 text-[12.5px] leading-relaxed text-muted">
                        Where the class needs the most help, counted from every answered question.
                      </p>
                    </div>
                    <Icon name="insights" size={20} className="mt-0.5 text-muted" />
                  </div>

                  {analytics.top_topics.length === 0 ? (
                    <EmptyState
                      icon="bar_chart"
                      title="No topics yet"
                      body="Topics appear here as students ask questions. Try one of the suggested questions in Ask Your Lecture."
                      compact
                    />
                  ) : (
                    <ol className="mt-5 space-y-4">
                      {analytics.top_topics.map((t, i) => (
                        <li key={t.topic} className="flex items-center gap-3">
                          <span className="w-5 shrink-0 font-mono text-[11.5px] tabular-nums text-muted">
                            {String(i + 1).padStart(2, "0")}
                          </span>
                          <div className="min-w-0 flex-1">
                            <div className="flex items-baseline justify-between gap-3">
                              <span className="truncate text-[13.5px] font-medium text-ink" title={t.topic}>
                                {t.topic}
                              </span>
                              <span className="shrink-0 text-[12px] tabular-nums text-muted">
                                {t.count} {t.count === 1 ? "question" : "questions"}
                              </span>
                            </div>
                            <div className="mt-2 h-[6px] overflow-hidden rounded-full bg-panel">
                              <div
                                className="h-full rounded-full bg-primary transition-[width] duration-500"
                                style={{ width: `${Math.max(6, Math.round((t.count / maxTopic) * 100))}%` }}
                              />
                            </div>
                          </div>
                        </li>
                      ))}
                    </ol>
                  )}

                  <div className="mt-6 flex items-start gap-2.5 rounded-[16px] border border-line bg-panel/60 px-3.5 py-3 text-[12px] leading-relaxed text-muted">
                    <Icon name="lightbulb" size={15} className="mt-0.5 shrink-0 text-ink" />
                    <span>
                      Off-topic refusals are left out of this list, so a popular topic means students are genuinely
                      asking about the material.
                    </span>
                  </div>
                </section>

                {/* Per-lecture counts + share */}
                <section className="rounded-[26px] border border-line bg-card p-5 shadow-soft sm:p-6">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <h2 className="text-[16px] font-semibold tracking-[-0.02em] text-ink">Questions by lecture</h2>
                      <p className="mt-1 text-[12.5px] leading-relaxed text-muted">
                        Share read-only notes with a link. Students don&apos;t need an account, and you can revoke it
                        whenever you like.
                      </p>
                    </div>
                    <Icon name="co_present" size={20} className="mt-0.5 text-muted" />
                  </div>

                  {analytics.lectures.length === 0 ? (
                    <EmptyState
                      icon="library_books"
                      title="No lectures yet"
                      body="Record or simulate a lecture to start collecting questions."
                      compact
                    />
                  ) : (
                    <ul className="mt-4 divide-y divide-line/70">
                      {analytics.lectures.map((lec) => {
                        const num = lectureNumber(lec.title);
                        return (
                          <li key={lec.lecture_id} className="flex flex-wrap items-center gap-x-4 gap-y-3 py-4 first:pt-1 last:pb-0">
                            <div className="min-w-0 flex-1 basis-[200px]">
                              <div className="flex items-center gap-2">
                                <button
                                  type="button"
                                  onClick={() => onOpenLecture(lec.lecture_id)}
                                  className="truncate text-left text-[13.5px] font-medium tracking-[-0.01em] text-ink underline-offset-4 hover:underline"
                                  title={`Open ${lec.title}`}
                                >
                                  {shortTitle(lec.title)}
                                </button>
                                {num ? (
                                  <span className="shrink-0 rounded-full border border-line bg-panel px-1.5 py-[1px] font-mono text-[10px] font-medium text-muted">
                                    {num.replace(/^Lecture\s+/i, "L")}
                                  </span>
                                ) : null}
                                {lec.share_token ? (
                                  <Pill tone="outline" icon="link" className="shrink-0 !py-0 !text-[10.5px]">
                                    Shared
                                  </Pill>
                                ) : null}
                              </div>
                              <p className="mt-1 truncate text-[12px] text-muted">
                                {lec.course} · {formatDay(lec.started_at)}
                              </p>
                            </div>

                            <div className="flex shrink-0 items-center gap-4">
                              <div className="text-right">
                                <p className="text-[15px] font-semibold leading-none tabular-nums tracking-[-0.02em] text-ink">
                                  {lec.question_count}
                                </p>
                                <p className="mt-1 text-[11px] leading-none text-muted">
                                  {lec.question_count === 1 ? "question" : "questions"}
                                </p>
                              </div>
                              <div className="text-right">
                                <p className="text-[15px] font-semibold leading-none tabular-nums tracking-[-0.02em] text-ink">
                                  {lec.answered_count}
                                </p>
                                <p className="mt-1 text-[11px] leading-none text-muted">answered</p>
                              </div>
                              <Button
                                size="sm"
                                pill
                                variant={lec.share_token ? "secondary" : "primary"}
                                icon={lec.share_token ? "link" : "share"}
                                onClick={() => void openShare(lec)}
                              >
                                {lec.share_token ? "Manage link" : "Share notes"}
                              </Button>
                            </div>
                          </li>
                        );
                      })}
                    </ul>
                  )}
                </section>
              </div>
            </>
          ) : null}
        </div>
      </div>

      {/* Share dialog */}
      <Modal
        open={shareTarget !== null}
        onClose={closeShare}
        title="Share lecture notes"
        subtitle={shareTarget ? `${shareTarget.title} · ${shareTarget.course}` : undefined}
        width={560}
      >
        {shareLoading ? (
          <div className="space-y-3">
            <Skeleton className="h-4 w-32" />
            <Skeleton className="h-11 w-full rounded-[12px]" />
            <Skeleton className="h-9 w-full rounded-full" />
          </div>
        ) : shareError ? (
          <div>
            <ErrorState
              title="Couldn't create a share link"
              message={shareError}
              onRetry={shareTarget ? () => void openShare(shareTarget) : undefined}
              compact
            />
          </div>
        ) : share ? (
          <div>
            <label className="mb-1.5 block text-[12.5px] font-medium text-ink" htmlFor="share-url">
              Shareable link
            </label>
            <div className="flex items-center gap-2">
              <input
                id="share-url"
                readOnly
                value={shareUrl}
                onFocus={(e) => e.currentTarget.select()}
                className="h-11 min-w-0 flex-1 rounded-[12px] border border-line bg-panel/70 px-3.5 font-mono text-[12px] text-ink focus:border-[#BDBBB5] focus:outline-none"
              />
              <Button variant="primary" pill icon={copied ? "check" : "content_copy"} onClick={() => void copyLink()}>
                {copied ? "Copied" : "Copy"}
              </Button>
            </div>

            {localOnlyUrl ? (
              <p className="mt-2.5 flex items-start gap-1.5 text-[12px] leading-relaxed text-muted">
                <Icon name="info" size={14} className="mt-0.5 shrink-0" />
                This address points to this computer. Students on the same classroom Wi-Fi can open it while Blackbox
                is running.
              </p>
            ) : null}

            <div className="mt-5 flex flex-wrap items-center gap-2">
              <Button variant="secondary" pill icon="open_in_new" onClick={openLink}>
                Preview shared page
              </Button>
              {confirmRevoke ? (
                <div className="flex items-center gap-1.5 rounded-full border border-error/20 bg-errorbg py-1 pl-3 pr-1">
                  <span className="text-[12.5px] font-medium text-error">Revoke this link?</span>
                  <Button size="sm" pill variant="danger" loading={revoking} onClick={() => void revokeLink()}>
                    Yes, revoke
                  </Button>
                  <Button size="sm" pill variant="ghost" onClick={() => setConfirmRevoke(false)} disabled={revoking}>
                    Cancel
                  </Button>
                </div>
              ) : (
                <Button variant="danger" pill icon="link_off" className="ml-auto" onClick={() => setConfirmRevoke(true)}>
                  Revoke link
                </Button>
              )}
            </div>

            <div className="mt-5 rounded-[16px] border border-line bg-panel/60 px-4 py-3 text-[12.5px] leading-relaxed text-muted">
              The shared page shows read-only notes: the overview, key takeaways, key terms, formula sheet and board
              diagrams. Nothing else — no audio, no questions, no account needed. The link is unguessable, and revoking
              it breaks the page immediately.
            </div>
          </div>
        ) : null}
      </Modal>
    </div>
  );
}

function StatTile({ icon, label, value, note }: { icon: string; label: string; value: string; note: string }) {
  return (
    <div className={cx("rounded-[22px] border border-line bg-card px-4 py-3.5")}>
      <div className="flex items-center gap-2 text-[12px] font-medium text-muted">
        <Icon name={icon} size={15} />
        {label}
      </div>
      <div className="mt-2 text-[28px] font-semibold leading-none tracking-[-0.04em] tabular-nums text-ink">{value}</div>
      <div className="mt-2 truncate text-[12px] text-muted">{note}</div>
    </div>
  );
}
