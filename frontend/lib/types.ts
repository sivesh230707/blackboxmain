// Shared API types — mirror backend/app/models/schemas.py.

export type Role = "student" | "teacher";

export interface User {
  id: string;
  email: string;
  name: string;
  role: Role;
  created_at: string;
}

export interface AuthResponse {
  token: string;
  user: User;
}

export interface DeviceBrief {
  id: string;
  name: string;
  online: boolean;
  last_seen_at: string | null;
}

export interface DeviceOut {
  id: string;
  name: string;
  key_prefix: string | null;
  online: boolean;
  last_seen_at: string | null;
  created_at: string;
  revoked: boolean;
}

export interface DeviceCreatedOut extends DeviceOut {
  api_key: string;
}

export type LectureStatus = "draft" | "live" | "completed";
export type SummaryStatus = "none" | "pending" | "generating" | "ready" | "failed" | string;

export interface Lecture {
  id: string;
  title: string;
  course: string;
  started_at: string;
  ended_at: string | null;
  duration_seconds: number;
  duration_label: string;
  date_label: string;
  status: LectureStatus;
  created_by: string | null;
  device_id: string | null;
  device: DeviceBrief | null;
  is_demo: boolean;
  audio_available: boolean;
  summary_status: SummaryStatus;
  summary_error: string | null;
  formula_count: number;
  question_count: number;
  share_token: string | null;
  share_path: string | null;
  latest_board_url: string | null;
  latest_board_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface TranscriptSegment {
  id: string;
  lecture_id: string;
  start_ms: number;
  end_ms: number;
  timestamp: string;
  text: string;
}

export type BoardKind = "text" | "formula" | "diagram";

export interface BoardItem {
  id: string;
  lecture_id: string;
  capture_id: string | null;
  offset_ms: number;
  timestamp: string;
  kind: BoardKind;
  title: string;
  latex: string | null;
  description: string;
  image_url: string | null;
  source_text: string | null;
  seq: number;
}

export interface KeyTerm {
  term: string;
  definition: string;
  timestamp_ms: number | null;
}

export interface FormulaSheetItem {
  name: string;
  latex: string;
  explanation: string;
  timestamp_ms: number | null;
}

export interface Summary {
  lecture_id: string;
  overview: string;
  takeaways: string[];
  key_terms: KeyTerm[];
  formula_sheet: FormulaSheetItem[];
  model: string | null;
  generated_at: string;
}

export interface LectureDetail extends Lecture {
  transcript: TranscriptSegment[];
  board_items: BoardItem[];
  summary: Summary | null;
  captures_count: number;
  pending_captures: number;
}

export interface Source {
  ref?: string | null;
  chunk_id: string;
  lecture_id: string;
  lecture_title: string;
  course: string;
  timestamp_ms: number;
  timestamp: string;
  kind: string;
  quote?: string | null;
  seconds: number;
}

export type AskScope = "lecture" | "all";

export interface AskOut {
  id: string;
  question: string;
  answer: string;
  answered: boolean;
  sources: Source[];
  scope: string;
  lecture_id: string | null;
  topic: string | null;
  created_at: string;
}

export interface Question {
  id: string;
  lecture_id: string | null;
  question: string;
  answer: string;
  answered: boolean;
  sources: Source[];
  topic: string | null;
  created_at: string;
}

export interface SearchResult {
  chunk_id: string;
  lecture_id: string;
  lecture_title: string;
  course: string;
  kind: "transcript" | "formula" | "board";
  timestamp_ms: number;
  timestamp: string;
  seconds: number;
  text: string;
  snippet: string;
  score: number;
  match: "hybrid" | "keyword" | "semantic" | string;
}

export interface SearchResponse {
  query: string;
  results: SearchResult[];
  total: number;
  took_ms: number;
  filters: Record<string, unknown>;
}

export interface FilterLecture {
  id: string;
  title: string;
  course: string;
  started_at: string;
}

export interface FiltersOut {
  courses: string[];
  lectures: FilterLecture[];
}

export interface TopicCount {
  topic: string;
  count: number;
}

export interface LectureQuestionCount {
  lecture_id: string;
  title: string;
  course: string;
  started_at: string;
  question_count: number;
  answered_count: number;
  share_token: string | null;
  share_path: string | null;
}

export interface TeacherAnalytics {
  top_topics: TopicCount[];
  lectures: LectureQuestionCount[];
  total_questions: number;
  answered_questions: number;
}

export interface ShareInfo {
  token: string;
  path: string;
  url: string | null;
}

export interface ProviderKeyStatus {
  configured: boolean;
  source: "settings" | "env" | "none";
  masked: string | null;
}

export interface ModelStatus {
  stt_backend: string;
  stt_model: string;
  stt_ready: boolean;
  embedding_backend: string;
  embedding_model: string;
  embedding_ready: boolean;
}

export interface SettingsOut {
  vision_provider: string;
  llm_provider: string;
  gemini_model: string;
  openai_model: string;
  anthropic_model: string;
  allow_demo_fallback: boolean;
  keys: Record<"gemini" | "openai" | "anthropic", ProviderKeyStatus>;
  models: ModelStatus;
  data_dir: string;
  lan_host: string;
  port: number;
}

export interface ProviderTestOut {
  ok: boolean;
  provider: string;
  message: string;
}

export interface MetaOut {
  version: string;
  server_time: string;
  providers: Record<string, string>;
  demo_ai: boolean;
  vector_backend: string;
  vector_count: number;
}

export interface SimulationOut {
  lecture_id: string;
  status: string;
  message: string;
}

export interface WsEvent {
  type: string;
  lecture_id?: string | null;
  [key: string]: unknown;
}

export type Tab = "record" | "understand" | "summarize" | "ask";
export type GlobalView = "archive" | "teacher" | "settings";
export type View = Tab | GlobalView;

export interface PendingJump {
  lectureId: string;
  ms: number;
  nonce: number;
}
