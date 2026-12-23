// Formatting helpers shared by the renderer.

export function formatMs(ms: number): string {
  const total = Math.max(0, Math.floor(ms / 1000));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const mm = String(m).padStart(2, "0");
  const ss = String(s).padStart(2, "0");
  return h > 0 ? `${h}:${mm}:${ss}` : `${mm}:${ss}`;
}

export function formatClock(seconds: number): string {
  return formatMs(Math.max(0, seconds) * 1000);
}

export function parseDate(value: string | null | undefined): Date | null {
  if (!value) return null;
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? null : d;
}

export function formatDateTime(value: string | null | undefined): string {
  const d = parseDate(value);
  if (!d) return "";
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

export function formatTime(value: string | null | undefined): string {
  const d = parseDate(value);
  if (!d) return "";
  return d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
}

export function formatDay(value: string | null | undefined): string {
  const d = parseDate(value);
  if (!d) return "";
  return d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

export function relativeFromNow(value: string | null | undefined): string {
  const d = parseDate(value);
  if (!d) return "";
  const diff = Date.now() - d.getTime();
  const sec = Math.round(diff / 1000);
  if (sec < 45) return "just now";
  const min = Math.round(sec / 60);
  if (min < 60) return `${min} min ago`;
  const hr = Math.round(min / 60);
  if (hr < 24) return `${hr} hr ago`;
  return formatDateTime(value);
}

/** "Lecture 14: Memory & Paging" → "Memory & Paging" for compact rows. */
export function shortTitle(title: string): string {
  const stripped = title.replace(/^Lecture\s+\d+\s*[:·—–-]\s*/i, "").trim();
  return stripped || title;
}

/** "Lecture 14: Memory & Paging" → "Lecture 14" (or "" when absent). */
export function lectureNumber(title: string): string {
  const m = title.match(/^(Lecture\s+\d+)/i);
  return m ? m[1] : "";
}

export function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return "?";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

export function pluralize(n: number, singular: string, plural?: string): string {
  return `${n} ${n === 1 ? singular : plural ?? `${singular}s`}`;
}

export function kindLabel(kind: string): string {
  switch (kind) {
    case "formula":
      return "Formula";
    case "transcript":
      return "Transcript";
    case "board":
      return "Board";
    case "diagram":
      return "Diagram";
    case "text":
      return "Note";
    default:
      return kind ? kind[0].toUpperCase() + kind.slice(1) : "Note";
  }
}

export function kindIcon(kind: string): string {
  switch (kind) {
    case "formula":
      return "function";
    case "transcript":
      return "graphic_eq";
    case "board":
    case "diagram":
      return "image";
    case "text":
      return "sticky_note_2";
    default:
      return "notes";
  }
}

export function providerLabel(provider: string | null | undefined): string {
  switch (provider) {
    case "gemini":
      return "Google Gemini";
    case "openai":
      return "OpenAI";
    case "anthropic":
      return "Anthropic";
    case "demo":
      return "Demo AI";
    default:
      return provider || "—";
  }
}
