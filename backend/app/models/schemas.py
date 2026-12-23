from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------
class UserOut(ORMModel):
    id: str
    email: str
    name: str
    role: Literal["student", "teacher"]
    created_at: str


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    # Basic shape check only: local demo accounts use the reserved ".local" suffix that
    # strict RFC email validators reject.
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=6, max_length=128)
    role: Literal["student", "teacher"] = "student"

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name cannot be empty.")
        return v

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        v = v.strip().lower()
        if not _EMAIL_RE.match(v):
            raise ValueError("Enter a valid email address.")
        return v


class LoginIn(BaseModel):
    # Plain string: the seeded local accounts use the reserved ".local" suffix, which
    # strict email validators reject, and login only needs to look up an existing user.
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class AuthResponse(BaseModel):
    token: str
    user: UserOut


class MeOut(BaseModel):
    user: UserOut


# ---------------------------------------------------------------------------
# Devices
# ---------------------------------------------------------------------------
class DeviceOut(BaseModel):
    id: str
    name: str
    key_prefix: str | None = None
    online: bool = False
    last_seen_at: str | None = None
    created_at: str
    revoked: bool = False


class DeviceCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    lecture_id: str | None = None


class DeviceCreatedOut(DeviceOut):
    api_key: str  # returned once only


# ---------------------------------------------------------------------------
# Lectures, transcript, board, summaries
# ---------------------------------------------------------------------------
class LectureCreateIn(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    course: str = Field(min_length=1, max_length=120)
    device_id: str | None = None


class LectureUpdateIn(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    course: str | None = Field(default=None, min_length=1, max_length=120)


class DeviceBrief(BaseModel):
    id: str
    name: str
    online: bool
    last_seen_at: str | None = None


class LectureOut(BaseModel):
    id: str
    title: str
    course: str
    started_at: str
    ended_at: str | None = None
    duration_seconds: int = 0
    duration_label: str = "0 min"
    date_label: str = ""
    status: Literal["draft", "live", "completed"]
    created_by: str | None = None
    device_id: str | None = None
    device: DeviceBrief | None = None
    is_demo: bool = False
    audio_available: bool = False
    summary_status: str = "none"
    summary_error: str | None = None
    formula_count: int = 0
    question_count: int = 0
    share_token: str | None = None
    share_path: str | None = None
    latest_board_url: str | None = None
    latest_board_at: str | None = None
    created_at: str
    updated_at: str


class TranscriptSegmentOut(BaseModel):
    id: str
    lecture_id: str
    start_ms: int
    end_ms: int
    timestamp: str
    text: str


class BoardItemOut(BaseModel):
    id: str
    lecture_id: str
    capture_id: str | None = None
    offset_ms: int
    timestamp: str
    kind: Literal["text", "formula", "diagram"]
    title: str = ""
    latex: str | None = None
    description: str = ""
    image_url: str | None = None
    source_text: str | None = None
    seq: int = 0


class KeyTermOut(BaseModel):
    term: str
    definition: str
    timestamp_ms: int | None = None


class FormulaSheetItemOut(BaseModel):
    name: str
    latex: str
    explanation: str = ""
    timestamp_ms: int | None = None


class SummaryOut(BaseModel):
    lecture_id: str
    overview: str
    takeaways: list[str] = Field(default_factory=list)
    key_terms: list[KeyTermOut] = Field(default_factory=list)
    formula_sheet: list[FormulaSheetItemOut] = Field(default_factory=list)
    model: str | None = None
    generated_at: str


class LectureDetailOut(LectureOut):
    transcript: list[TranscriptSegmentOut] = Field(default_factory=list)
    board_items: list[BoardItemOut] = Field(default_factory=list)
    summary: SummaryOut | None = None
    captures_count: int = 0
    pending_captures: int = 0


class CaptureOut(BaseModel):
    id: str
    lecture_id: str
    kind: str
    captured_at: str
    offset_ms: int
    original_name: str | None = None
    status: str
    error: str | None = None
    created_at: str


class IngestAck(BaseModel):
    capture_id: str
    lecture_id: str
    kind: Literal["audio", "image"]
    status: str
    deduplicated: bool = False


class SimulationOut(BaseModel):
    lecture_id: str
    status: str
    message: str


# ---------------------------------------------------------------------------
# Ask / search
# ---------------------------------------------------------------------------
class SourceOut(BaseModel):
    ref: str | None = None
    chunk_id: str
    lecture_id: str
    lecture_title: str
    course: str
    timestamp_ms: int
    timestamp: str
    kind: str
    quote: str | None = None
    seconds: float = 0


class AskIn(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    scope: Literal["lecture", "all"] = "lecture"
    lecture_id: str | None = None

    @field_validator("question")
    @classmethod
    def strip_question(cls, v: str) -> str:
        return v.strip()


class AskOut(BaseModel):
    id: str
    question: str
    answer: str
    answered: bool
    sources: list[SourceOut] = Field(default_factory=list)
    scope: str = "lecture"
    lecture_id: str | None = None
    topic: str | None = None
    created_at: str


class QuestionOut(BaseModel):
    id: str
    lecture_id: str | None = None
    question: str
    answer: str
    answered: bool
    sources: list[SourceOut] = Field(default_factory=list)
    topic: str | None = None
    created_at: str


class SearchResultOut(BaseModel):
    chunk_id: str
    lecture_id: str
    lecture_title: str
    course: str
    kind: Literal["transcript", "formula", "board"]
    timestamp_ms: int
    timestamp: str
    seconds: float
    text: str
    snippet: str
    score: float
    match: str


class SearchResponse(BaseModel):
    query: str
    results: list[SearchResultOut]
    total: int
    took_ms: int
    filters: dict[str, Any] = Field(default_factory=dict)


class FilterLecture(BaseModel):
    id: str
    title: str
    course: str
    started_at: str


class FiltersOut(BaseModel):
    courses: list[str]
    lectures: list[FilterLecture]


# ---------------------------------------------------------------------------
# Teacher
# ---------------------------------------------------------------------------
class TopicCount(BaseModel):
    topic: str
    count: int


class LectureQuestionCount(BaseModel):
    lecture_id: str
    title: str
    course: str
    started_at: str
    question_count: int
    answered_count: int
    share_token: str | None = None
    share_path: str | None = None


class TeacherAnalyticsOut(BaseModel):
    top_topics: list[TopicCount]
    lectures: list[LectureQuestionCount]
    total_questions: int
    answered_questions: int


class ShareOut(BaseModel):
    token: str
    path: str
    url: str | None = None


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
class ProviderKeyStatus(BaseModel):
    configured: bool
    source: Literal["settings", "env", "none"]
    masked: str | None = None


class ModelStatus(BaseModel):
    stt_backend: str
    stt_model: str
    stt_ready: bool
    embedding_backend: str
    embedding_model: str
    embedding_ready: bool


class SettingsOut(BaseModel):
    vision_provider: str
    llm_provider: str
    gemini_model: str
    openai_model: str
    anthropic_model: str
    allow_demo_fallback: bool
    keys: dict[str, ProviderKeyStatus]
    models: ModelStatus
    data_dir: str
    lan_host: str
    port: int


class SettingsUpdateIn(BaseModel):
    vision_provider: Literal["gemini", "openai", "anthropic", "demo"] | None = None
    llm_provider: Literal["gemini", "openai", "anthropic", "demo"] | None = None
    gemini_model: str | None = None
    openai_model: str | None = None
    anthropic_model: str | None = None
    allow_demo_fallback: bool | None = None


class ProviderKeyIn(BaseModel):
    provider: Literal["gemini", "openai", "anthropic"]
    api_key: str = Field(min_length=8, max_length=300)


class ProviderTestIn(BaseModel):
    provider: Literal["gemini", "openai", "anthropic", "demo"] | None = None


class ProviderTestOut(BaseModel):
    ok: bool
    provider: str
    message: str


class MessageOut(BaseModel):
    message: str


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------
class HealthOut(BaseModel):
    status: Literal["ok"] = "ok"
    version: str
    data_dir: str
    providers: dict[str, str]
    stt_backend: str
    embedding_backend: str
    demo_ai: bool
