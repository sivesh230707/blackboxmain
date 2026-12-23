"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, errorMessage, getToken, openEventSocket, setToken as apiSetToken, type SocketHandle } from "@/lib/api";
import { bridge } from "@/lib/desktop";
import { formatMs } from "@/lib/format";
import type {
  AskOut,
  AskScope,
  GlobalView,
  Lecture,
  LectureDetail,
  PendingJump,
  Tab,
  User,
  View,
  WsEvent,
} from "@/lib/types";
import { AskPanel } from "./AskPanel";
import { AskCenter } from "./AskCenter";
import { Archive } from "./Archive";
import { Button, ToastProvider, useToast } from "./ui";
import { Record } from "./Record";
import { Settings } from "./Settings";
import { Sidebar } from "./Sidebar";
import { Summarize } from "./Summarize";
import { Teacher } from "./Teacher";
import { Understand } from "./Understand";
import { Welcome } from "./Welcome";
import { TitleBar } from "./TitleBar";

const TABS: Tab[] = ["record", "understand", "summarize", "ask"];
const GLOBAL_VIEWS: GlobalView[] = ["archive", "teacher", "settings"];

/** Default starter suggestions for an empty Ask panel. */
const STARTER_SUGGESTIONS: string[] = [
  "What was the main formula discussed?",
  "Explain the key takeaways.",
  "When was Belady's anomaly mentioned?",
  "Draw the two-level page table again.",
];

export function App() {
  const toast = useToast();
  const desktop = bridge()?.isDesktop ?? false;

  // ---- Auth ---------------------------------------------------------------
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<User | null>(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [authError, setAuthError] = useState<string | null>(null);

  const signIn = useCallback((t: string, u: User) => {
    apiSetToken(t);   // persist to localStorage + api module so requests carry the token
    setToken(t);      // React state
    setUser(u);
    setAuthError(null);
  }, []);

  const signOut = useCallback(async () => {
    try {
      await api.logout();
    } catch {
      /* ignore logout errors */
    } finally {
      setToken(null);
      setUser(null);
      socketRef.current?.close();
      setAuthLoading(false);
    }
  }, []);

  // Restore session on load.
  useEffect(() => {
    const restore = async () => {
      try {
        const saved = getToken();
        if (saved) {
          setToken(saved);
          const me = await api.me();
          setUser(me.user);
        }
      } catch {
        setToken(null);
        setUser(null);
      } finally {
        setAuthLoading(false);
      }
    };
    void restore();
  }, []);

  // ---- Workspace state ----------------------------------------------------
  const [lectures, setLectures] = useState<Lecture[]>([]);
  const [lecturesLoading, setLecturesLoading] = useState(false);
  const [lecturesError, setLecturesError] = useState<string | null>(null);

  const [view, setView] = useState<View>("understand");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [newLectureName, setNewLectureName] = useState("");

  // Ask state (shared across tabs via the right panel).
  const [askScope, setAskScope] = useState<AskScope>("lecture");
  const [lastQuestion, setLastQuestion] = useState("");
  const [answer, setAnswer] = useState<AskOut | null>(null);
  const [askError, setAskError] = useState<string | null>(null);
  const [asking, setAsking] = useState(false);

  // Pending jump from a citation: { lectureId, ms, nonce }
  const [pendingJump, setPendingJump] = useState<PendingJump | null>(null);
  const jumpNonceRef = useRef(0);

  const [simulating, setSimulating] = useState(false);

  // ---- WS -----------------------------------------------------------------
  const socketRef = useRef<SocketHandle | null>(null);

  const startSocket = useCallback(() => {
    if (!token) return;
    socketRef.current?.close();
    socketRef.current = openEventSocket(
      (event) => handleWsEvent(event),
      () => {
        // silent reconnect is handled inside openEventSocket
      },
    );
    return () => {
      socketRef.current?.close();
      socketRef.current = null;
    };
  }, [token]);

  useEffect(() => {
    return startSocket();
  }, [startSocket]);

  // ---- Data ---------------------------------------------------------------
  const loadLectures = useCallback(async () => {
    setLecturesLoading(true);
    setLecturesError(null);
    try {
      setLectures(await api.lectures());
    } catch (err) {
      setLecturesError(errorMessage(err));
    } finally {
      setLecturesLoading(false);
    }
  }, []);

  useEffect(() => {
    if (token && user) {
      void loadLectures();
    }
  }, [token, user, loadLectures]);

  // ---- Lecture detail -----------------------------------------------------
  const [detail, setDetail] = useState<LectureDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);
  const detailIdRef = useRef<string | null>(null);

  const loadDetail = useCallback(async (id: string) => {
    setDetailLoading(true);
    setDetailError(null);
    setDetail(null);
    detailIdRef.current = id;
    try {
      setDetail(await api.lecture(id));
    } catch (err) {
      setDetailError(errorMessage(err));
    } finally {
      setDetailLoading(false);
    }
  }, []);

  const onSelectLecture = useCallback((id: string, tab?: Tab) => {
    setSelectedId(id);
    setView(tab ?? "understand");
    void loadDetail(id);
  }, [loadDetail]);

  const onOpenLecture = useCallback((id: string) => {
    setSelectedId(id);
    setView("understand");
    void loadDetail(id);
  }, [loadDetail]);

  const onChanged = useCallback(() => {
    void loadLectures();
    if (detailIdRef.current) void loadDetail(detailIdRef.current);
  }, [loadLectures, loadDetail]);

  // ---- Ask -----------------------------------------------------------------
  const suggestions = useMemo(() => STARTER_SUGGESTIONS, []);

  const onAsk = useCallback(
    async (question: string, scope?: AskScope) => {
      if (!detail) return;
      const targetScope = scope ?? askScope;
      setLastQuestion(question);
      setAsking(true);
      setAskError(null);
      setAnswer(null);
      try {
        const res = await api.ask({ question, scope: targetScope, lecture_id: detail.id });
        setAskScope(res.scope as AskScope);
        setAnswer(res);
        setAsking(false);
        setLastQuestion("");
        void onChanged();
      } catch (err) {
        setAskError(errorMessage(err));
        setAsking(false);
      }
    },
    [detail, askScope, onChanged],
  );

  const handleWsEvent = useCallback((event: WsEvent) => {
    switch (event.type) {
      case "lecture_created": {
        const lectureId = event.lecture_id;
        if (lectureId) {
          void loadLectures();
          if (!selectedId) {
            setSelectedId(lectureId);
            setView("understand");
            void loadDetail(lectureId);
          }
        }
        break;
      }
      case "capture_received":
      case "transcript":
      case "board":
      case "capture":
      case "lecture":
      case "summary":
      case "job_failed":
      case "device":
      case "simulation": {
        const lectureId = event.lecture_id;
        if (lectureId && (lectureId === detailIdRef.current || lectureId === selectedId)) {
          void loadDetail(detailIdRef.current!);
          void loadLectures();
        }
        break;
      }
    }
  }, [detailIdRef.current, selectedId, loadDetail, loadLectures]);

  // ---- Jump handling ------------------------------------------------------
  const onJump = useCallback(
    (ms: number, lectureId?: string | null) => {
      const targetLectureId = lectureId || detail?.id || selectedId;
      if (!targetLectureId) return;
      if (targetLectureId !== selectedId || view !== "understand") {
        setSelectedId(targetLectureId);
        setView("understand");
      }
      setPendingJump({ lectureId: targetLectureId, ms, nonce: ++jumpNonceRef.current });
      if (targetLectureId !== detailIdRef.current) {
        void loadDetail(targetLectureId);
      }
    },
    [detail?.id, selectedId, view],
  );

  // ---- New lecture --------------------------------------------------------
  const createLecture = async () => {
    const title = newLectureName.trim();
    if (!title) return;
    try {
      const created = await api.createLecture({ title, course: "Untitled course" });
      setNewLectureName("");
      setSelectedId(created.id);
      setView("understand");
      void onChanged();
    } catch (err) {
      toast(errorMessage(err), "error");
    }
  };

  // ---- Derived ------------------------------------------------------------
  const isGlobal = GLOBAL_VIEWS.includes(view as GlobalView);
  const isTeacher = user?.role === "teacher";
  const detailForTab = detail && detail.id === selectedId ? detail : null;

  return (
    <ToastProvider>
      {/* Signed out: Welcome screen. */}
      {authLoading ? (
        <div className="flex h-full min-h-0 flex-col bg-bg">
          <TitleBar signedIn={false} backend="checking" />
          <div className="flex h-full items-center justify-center bg-bg">
            <div className="flex items-center gap-3 text-[13px] text-muted">
              <span className="material-symbols-outlined animate-spin" style={{ fontSize: 18 }} />
              Signing in…
            </div>
          </div>
        </div>
      ) : token && user ? (
        <>
          <TitleBar signedIn={true} backend="online" />
          <div className="flex h-full min-h-0 flex-col overflow-hidden bg-bg">
            <div className="flex h-full min-h-0 overflow-hidden">
              <Sidebar
                user={user}
                lectures={lectures}
                loading={lecturesLoading}
                error={lecturesError}
                selectedId={selectedId}
                view={view}
                onSelectLecture={onSelectLecture}
                onNavigate={(v) => {
                  setView(v);
                  if (!isGlobal) setSelectedId(null);
                }}
                onNewLecture={() => {
                  setView("record");
                  setSelectedId(null);
                }}
                onRetry={() => void loadLectures()}
                onLogout={signOut}
              />
              <main className="flex h-full min-h-0 flex-col overflow-hidden bg-bg">
                {!isGlobal ? (
                  <TabWorkspace />
                ) : (
                  <GlobalWorkspace />
                )}
              </main>
            </div>
          </div>
        </>
      ) : (
        <Welcome onAuthed={signIn} />
      )}
    </ToastProvider>
  );

  /* --------------------------------------------------------------------- */
  /* Tab workspace (record / understand / summarize / ask)                 */
  /* --------------------------------------------------------------------- */
  function TabWorkspace() {
    const activeTab = TABS.includes(view as Tab) ? (view as Tab) : "understand";
    const showAskPanel =
      activeTab === "understand" || activeTab === "record" || activeTab === "summarize";

    return (
      <div className="flex h-full min-h-0 flex-col overflow-hidden">
        <div className="flex h-full min-h-0 overflow-hidden">
          {/* Center content */}
          <div className="flex h-full min-h-0 flex-col overflow-hidden">
            <div className="shrink-0 border-b border-line/80 px-6 pb-5 pt-6 sm:px-8">
              <TabHeader activeTab={activeTab} />
            </div>

            <div className="min-h-0 flex-1 overflow-y-auto px-6 pb-8 sm:px-7">
              {activeTab === "understand" && <UnderstandView />}
              {activeTab === "record" && <RecordView />}
              {activeTab === "summarize" && <SummarizeView />}
              {activeTab === "ask" && <AskCenterView />}
            </div>
          </div>

          {/* Right Ask panel (persists across record / understand / summarize) */}
          {showAskPanel && detailForTab ? (
            <div className="flex h-full min-h-0 flex-col overflow-hidden">
              <AskPanelView />
            </div>
          ) : null}
        </div>
      </div>
    );
  }

  /* --------------------------------------------------------------------- */
  /* Tab header + per-tab content                                          */
  /* --------------------------------------------------------------------- */
  function TabHeader({ activeTab }: { activeTab: Tab }) {
    return (
      <div className="flex items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-panel text-ink">
            <span className="material-symbols-outlined" style={{ fontSize: 17 }}>{tabIcon(activeTab)}</span>
          </div>
          <h2 className="text-[17px] font-semibold leading-tight tracking-[-0.025em] text-ink">
            {tabTitle(activeTab)}
          </h2>
          {detailForTab && activeTab === "understand" ? (
            <span className="ml-2 inline-flex items-center gap-1 rounded-full border border-line bg-card px-2.5 py-[1px] font-mono text-[11px] font-medium text-muted">
              {formatMs((detailForTab.duration_seconds ?? 0) * 1000)}
            </span>
          ) : null}
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            aria-label="Help"
            className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-line bg-card text-muted transition-colors hover:bg-panel hover:text-ink"
          >
            <span className="material-symbols-outlined" style={{ fontSize: 16 }}>help</span>
          </button>
        </div>
      </div>
    );
  }

  function UnderstandView() {
    if (lecturesLoading && lectures.length === 0) return <SkeletonCenter />;
    if (lecturesError && lectures.length === 0) {
      return (
        <div className="flex min-h-0 flex-col items-center justify-center overflow-y-auto px-6 py-10 sm:px-8">
          <EmptyLocal title="Can't load lectures" body={lecturesError ?? undefined} onRetry={() => void loadLectures()} />
        </div>
      );
    }
    if (!detailForTab) {
      return (
        <div className="flex min-h-0 flex-col items-center justify-center overflow-y-auto px-6 py-10 sm:px-8">
          <EmptyLocal
            icon="schedule"
            title="Pick a lecture"
            body="Select a lecture from the sidebar, or create one with New lecture, to open its transcript, formulas and board notes."
          />
        </div>
      );
    }
    if (detailLoading) return <SkeletonCenter />;
    if (detailError) {
      return (
        <div className="flex min-h-0 flex-col items-center justify-center overflow-y-auto px-6 py-10 sm:px-8">
          <EmptyLocal title="Can't open this lecture" body={detailError ?? undefined} onRetry={() => void loadDetail(selectedId!)} />
        </div>
      );
    }

    return (
      <Understand
        detail={detailForTab}
        token={token!}
        pendingJump={pendingJump}
        onJumpHandled={() => setPendingJump(null)}
        onCopied={(msg) => toast(msg)}
      />
    );
  }

  function RecordView() {
    if (!detailForTab) {
      return (
        <div className="flex min-h-0 flex-col items-center justify-center overflow-y-auto px-6 py-10 sm:px-8">
          <EmptyLocal
            icon="record_circle"
            title="No lecture selected"
            body="Select a lecture from the sidebar to see its live capture stream, or simulate a device to watch the pipeline run."
          />
        </div>
      );
    }
    return (
      <Record
        detail={detailForTab}
        user={user!}
        token={token!}
        simulating={simulating}
        onSimulate={async () => {
          if (!isTeacher) return;
          setSimulating(true);
          try {
            await api.startSimulation();
            toast("Simulation queued — watch the stream arrive.");
            void onChanged();
          } catch (err) {
            toast(errorMessage(err), "error");
          } finally {
            setSimulating(false);
          }
        }}
        onChanged={onChanged}
        onJump={onJump}
        onOpenSettings={() => {
          setView("settings");
        }}
      />
    );
  }

  function SummarizeView() {
    if (!detailForTab) {
      return (
        <div className="flex min-h-0 flex-col items-center justify-center overflow-y-auto px-6 py-10 sm:px-8">
          <EmptyLocal
            icon="summarize"
            title="No lecture selected"
            body="Select a lecture to generate its summary, key terms and formula sheet."
          />
        </div>
      );
    }
    return (
      <Summarize detail={detailForTab} user={user!} onChanged={onChanged} onJump={onJump} />
    );
  }

  function AskCenterView() {
    if (!detailForTab) {
      return (
        <div className="flex min-h-0 flex-col items-center justify-center overflow-y-auto px-6 py-10 sm:px-8">
          <EmptyLocal
            icon="forum"
            title="No lecture selected"
            body="Select a lecture to ask questions about it and revisit past answers."
          />
        </div>
      );
    }
    return (
      <AskCenter
        detail={detailForTab}
        questions={[]}
        loading={false}
        error={null}
        onRetry={() => {}}
        asking={asking}
        askScope={askScope}
        suggestions={suggestions}
        onAsk={onAsk}
        jumpTo={onJump}
        onOpenAsk={() => {
          toast("Ask panel is open on the right.");
        }}
      />
    );
  }

  /* --------------------------------------------------------------------- */
  /* Ask panel view (right rail)                                           */
  /* --------------------------------------------------------------------- */
  function AskPanelView() {
    return (
      <AskPanel
        detail={detailForTab ?? null}
        askScope={askScope}
        onScopeChange={setAskScope}
        asking={asking}
        answer={answer}
        error={askError}
        lastQuestion={lastQuestion}
        suggestions={suggestions}
        onAsk={onAsk}
        onJump={onJump}
        className="flex h-full min-h-0 flex-col overflow-hidden"
      />
    );
  }

  /* --------------------------------------------------------------------- */
  /* Global views                                                          */
  /* --------------------------------------------------------------------- */
  function GlobalWorkspace() {
    if (view === "archive") return <Archive jumpTo={onJump} />;
    if (view === "teacher") return <Teacher user={user!} tick={lectures.length} onOpenLecture={onOpenLecture} />;
    if (view === "settings") return <Settings user={user!} />;
    return <EmptyLocal title="Unknown view" body={String(view)} />;
  }

  return null;
}

function tabIcon(tab: Tab): string {
  switch (tab) {
    case "record": return "record_circle";
    case "understand": return "notes";
    case "summarize": return "summarize";
    case "ask": return "forum";
  }
}

function tabTitle(tab: Tab): string {
  switch (tab) {
    case "record": return "Live capture";
    case "understand": return "Today’s Class";
    case "summarize": return "Summary";
    case "ask": return "Questions";
  }
}

function SkeletonCenter() {
  return (
    <div className="flex min-h-0 flex-col items-center justify-center overflow-y-auto px-6 py-10 sm:px-8">
      <div className="space-y-3">
        <span className="skeleton h-3 w-1/3" />
        <span className="skeleton h-3 w-1/2" />
        <span className="skeleton h-3 w-3/4" />
      </div>
    </div>
  );
}

function EmptyLocal({
  icon,
  title,
  body,
  onRetry,
}: {
  icon?: string;
  title: string;
  body?: string;
  onRetry?: () => void;
}) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-14">
      {icon ? (
        <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl border border-line bg-panel text-ink">
          <span className="material-symbols-outlined" style={{ fontSize: 22 }}>{icon}</span>
        </div>
      ) : null}
      <h3 className="text-[15px] font-semibold tracking-[-0.015em] text-ink">{title}</h3>
      {body ? <p className="mt-1.5 max-w-[340px] text-[13px] leading-relaxed text-muted">{body}</p> : null}
      {onRetry ? (
        <Button size="sm" pill icon="refresh" onClick={onRetry} />
      ) : null}
    </div>
  );
}
