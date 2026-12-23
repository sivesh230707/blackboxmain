import type {
  AskOut,
  AskScope,
  AuthResponse,
  DeviceCreatedOut,
  DeviceOut,
  FiltersOut,
  Lecture,
  LectureDetail,
  MetaOut,
  ProviderTestOut,
  Question,
  SearchResponse,
  SettingsOut,
  ShareInfo,
  SimulationOut,
  User,
  WsEvent,
} from "./types";

export class ApiError extends Error {
  status: number;
  detail: string;
  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

const TOKEN_KEY = "blackbox.token";
const API_KEY = "blackbox.apiBase";

export function getApiBase(): string {
  if (typeof window === "undefined") return "http://127.0.0.1:8765";
  const fromBridge = window.blackbox?.apiBase;
  if (fromBridge) return fromBridge.replace(/\/+$/, "");
  try {
    const params = new URLSearchParams(window.location.search);
    const q = params.get("api");
    if (q) {
      const clean = q.replace(/\/+$/, "");
      window.localStorage.setItem(API_KEY, clean);
      return clean;
    }
    const saved = window.localStorage.getItem(API_KEY);
    if (saved) return saved;
  } catch {
    /* storage may be unavailable */
  }
  return (process.env.NEXT_PUBLIC_API_BASE || "http://127.0.0.1:8765").replace(/\/+$/, "");
}

// ---------------------------------------------------------------------------
// Session token (persisted locally so the desktop app stays signed in)
// ---------------------------------------------------------------------------
let memoryToken: string | null = null;

export function getToken(): string | null {
  if (memoryToken) return memoryToken;
  if (typeof window === "undefined") return null;
  try {
    memoryToken = window.localStorage.getItem(TOKEN_KEY);
  } catch {
    memoryToken = null;
  }
  return memoryToken;
}

export function setToken(token: string | null): void {
  memoryToken = token;
  if (typeof window === "undefined") return;
  try {
    if (token) window.localStorage.setItem(TOKEN_KEY, token);
    else window.localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* ignore */
  }
}

export function mediaUrl(path: string, token?: string | null): string {
  const base = getApiBase();
  const absolute = /^https?:\/\//i.test(path) ? path : `${base}${path.startsWith("/") ? "" : "/"}${path}`;
  const t = token ?? getToken();
  if (!t) return absolute;
  return `${absolute}${absolute.includes("?") ? "&" : "?"}token=${encodeURIComponent(t)}`;
}

export function wsUrl(token?: string | null): string {
  const base = getApiBase().replace(/^http/i, "ws");
  const t = token ?? getToken();
  return `${base}/ws${t ? `?token=${encodeURIComponent(t)}` : ""}`;
}

export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) return err.detail || `Request failed (${err.status})`;
  if (err instanceof Error) return err.message;
  return "Something went wrong.";
}

// ---------------------------------------------------------------------------
// Core request helper
// ---------------------------------------------------------------------------
interface RequestOptions {
  method?: string;
  body?: unknown;
  formData?: FormData;
  auth?: boolean;
  timeoutMs?: number;
}

async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, formData, auth = true, timeoutMs = 120_000 } = opts;
  const headers: Record<string, string> = { "X-Blackbox-Desktop": "1" };
  if (auth) {
    const token = getToken();
    if (token) headers["Authorization"] = `Bearer ${token}`;
  }
  let payload: BodyInit | undefined;
  if (formData) {
    payload = formData;
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  if (method !== "GET") headers["Accept"] = "application/json";

  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  let res: Response;
  try {
    res = await fetch(`${getApiBase()}${path}`, { method, headers, body: payload, signal: controller.signal });
  } catch (err) {
    window.clearTimeout(timer);
    if ((err as Error)?.name === "AbortError") {
      throw new ApiError(408, "The backend took too long to respond. It may still be loading a local model — try again in a moment.");
    }
    throw new ApiError(0, `Can't reach the Blackbox backend at ${getApiBase()}. Make sure it is running and try again.`);
  }
  window.clearTimeout(timer);

  const text = await res.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = text;
    }
  }
  if (!res.ok) {
    let detail = "";
    if (data && typeof data === "object" && "detail" in (data as Record<string, unknown>)) {
      const d = (data as Record<string, unknown>).detail;
      detail = typeof d === "string" ? d : JSON.stringify(d);
    } else if (typeof data === "string" && data.length < 400) {
      detail = data;
    }
    if (res.status === 401 && auth && typeof window !== "undefined") {
      window.dispatchEvent(new CustomEvent("blackbox:unauthorized"));
    }
    throw new ApiError(res.status, detail || `Request failed (${res.status})`);
  }
  return data as T;
}

// ---------------------------------------------------------------------------
// Endpoints
// ---------------------------------------------------------------------------
export const api = {
  // system
  meta: () => request<MetaOut>("/api/meta", { auth: false }),
  health: () => request<Record<string, unknown>>("/health", { auth: false }),

  // auth
  login: (email: string, password: string) =>
    request<AuthResponse>("/api/auth/login", { method: "POST", body: { email, password }, auth: false }),
  register: (body: { name: string; email: string; password: string; role: "student" | "teacher" }) =>
    request<AuthResponse>("/api/auth/register", { method: "POST", body, auth: false }),
  me: () => request<{ user: User }>("/api/auth/me"),
  logout: () => request<{ message: string }>("/api/auth/logout", { method: "POST" }),

  // lectures
  lectures: () => request<Lecture[]>("/api/lectures"),
  lecture: (id: string) => request<LectureDetail>(`/api/lectures/${encodeURIComponent(id)}`),
  createLecture: (body: { title: string; course: string; device_id?: string | null }) =>
    request<LectureDetail>("/api/lectures", { method: "POST", body }),
  updateLecture: (id: string, body: { title?: string; course?: string }) =>
    request<Lecture>(`/api/lectures/${encodeURIComponent(id)}`, { method: "PATCH", body }),
  deleteLecture: (id: string) =>
    request<{ message: string }>(`/api/lectures/${encodeURIComponent(id)}`, { method: "DELETE" }),
  finishLecture: (id: string) =>
    request<LectureDetail>(`/api/lectures/${encodeURIComponent(id)}/finish`, { method: "POST" }),
  regenerateSummary: (id: string) =>
    request<LectureDetail>(`/api/lectures/${encodeURIComponent(id)}/summary`, { method: "POST" }),

  // ask + questions
  ask: (body: { question: string; scope: AskScope; lecture_id?: string | null }) =>
    request<AskOut>("/api/ask", { method: "POST", body }),
  questions: (lectureId: string, limit = 50) =>
    request<Question[]>(`/api/questions?lecture_id=${encodeURIComponent(lectureId)}&limit=${limit}`),

  // archive search
  search: (params: { q: string; course?: string; type?: string; date_from?: string; date_to?: string; limit?: number }) => {
    const qs = new URLSearchParams();
    qs.set("q", params.q);
    if (params.course) qs.set("course", params.course);
    if (params.type) qs.set("type", params.type);
    if (params.date_from) qs.set("date_from", params.date_from);
    if (params.date_to) qs.set("date_to", params.date_to);
    if (params.limit) qs.set("limit", String(params.limit));
    return request<SearchResponse>(`/api/search?${qs.toString()}`);
  },
  filters: () => request<FiltersOut>("/api/search/filters"),

  // teacher
  analytics: () => request<import("./types").TeacherAnalytics>("/api/teacher/analytics"),
  createShare: (lectureId: string) =>
    request<ShareInfo>(`/api/lectures/${encodeURIComponent(lectureId)}/share`, { method: "POST" }),
  shareLink: (lectureId: string) =>
    request<ShareInfo>(`/api/lectures/${encodeURIComponent(lectureId)}/share-link`),
  revokeShare: (lectureId: string) =>
    request<{ message: string }>(`/api/lectures/${encodeURIComponent(lectureId)}/share`, { method: "DELETE" }),

  // settings
  settings: () => request<SettingsOut>("/api/settings"),
  updateSettings: (body: Partial<{
    vision_provider: string;
    llm_provider: string;
    gemini_model: string;
    openai_model: string;
    anthropic_model: string;
    allow_demo_fallback: boolean;
  }>) => request<SettingsOut>("/api/settings", { method: "PUT", body }),
  setKey: (provider: "gemini" | "openai" | "anthropic", apiKey: string) =>
    request<SettingsOut>("/api/settings/keys", { method: "PUT", body: { provider, api_key: apiKey } }),
  removeKey: (provider: "gemini" | "openai" | "anthropic") =>
    request<SettingsOut>(`/api/settings/keys/${provider}`, { method: "DELETE" }),
  testProvider: (provider?: string) =>
    request<ProviderTestOut>("/api/settings/test", { method: "POST", body: provider ? { provider } : {} }),

  // devices
  devices: () => request<DeviceOut[]>("/api/devices"),
  createDevice: (body: { name: string; lecture_id?: string | null }) =>
    request<DeviceCreatedOut>("/api/devices", { method: "POST", body }),
  rotateDevice: (id: string) =>
    request<DeviceCreatedOut>(`/api/devices/${encodeURIComponent(id)}/rotate`, { method: "POST" }),
  revokeDevice: (id: string) =>
    request<{ message: string }>(`/api/devices/${encodeURIComponent(id)}`, { method: "DELETE" }),

  // simulation
  startSimulation: () => request<SimulationOut>("/api/simulations", { method: "POST" }),

  // photo import from local photos folder
  importPhotos: (lectureId: string) =>
    request<{ imported: number; skipped: number; found: number; errors: string[] }>(
      `/lectures/${encodeURIComponent(lectureId)}/import-photos`,
      { method: "POST" }
    ),
};

// ---------------------------------------------------------------------------
// Live event socket (auto-reconnect + heartbeat)
// ---------------------------------------------------------------------------
export interface SocketHandle {
  close: () => void;
}

export function openEventSocket(
  onEvent: (event: WsEvent) => void,
  onStatus: (status: "connecting" | "open" | "closed") => void,
): SocketHandle {
  let closed = false;
  let ws: WebSocket | null = null;
  let retry = 0;
  let reconnectTimer: number | null = null;
  let pingTimer: number | null = null;

  const connect = () => {
    if (closed) return;
    onStatus(retry === 0 ? "connecting" : "closed");
    try {
      ws = new WebSocket(wsUrl());
    } catch {
      schedule();
      return;
    }
    ws.onopen = () => {
      retry = 0;
      onStatus("open");
      pingTimer = window.setInterval(() => {
        if (ws?.readyState === WebSocket.OPEN) ws.send("ping");
      }, 25_000);
    };
    ws.onmessage = (ev) => {
      try {
        const data = JSON.parse(ev.data);
        if (data && typeof data === "object" && typeof data.type === "string" && data.type !== "pong") {
          onEvent(data as WsEvent);
        }
      } catch {
        /* ignore malformed frames */
      }
    };
    ws.onclose = () => {
      if (pingTimer) window.clearInterval(pingTimer);
      pingTimer = null;
      onStatus("closed");
      schedule();
    };
    ws.onerror = () => {
      try {
        ws?.close();
      } catch {
        /* ignore */
      }
    };
  };

  const schedule = () => {
    if (closed) return;
    retry += 1;
    const delay = Math.min(10_000, 800 * 2 ** Math.min(retry, 4));
    reconnectTimer = window.setTimeout(connect, delay);
  };

  connect();
  return {
    close: () => {
      closed = true;
      if (reconnectTimer) window.clearTimeout(reconnectTimer);
      if (pingTimer) window.clearInterval(pingTimer);
      try {
        ws?.close();
      } catch {
        /* ignore */
      }
    },
  };
}
