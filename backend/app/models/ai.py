from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from ..utils import clean_latex, normalize_ws


class BoardBlockModel(BaseModel):
    kind: Literal["text", "formula", "diagram"] = "text"
    title: str = ""
    latex: str | None = None
    description: str = ""
    source_text: str | None = None

    @field_validator("latex")
    @classmethod
    def _clean_latex(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = clean_latex(v)
        return cleaned or None

    @field_validator("title", "description", "source_text")
    @classmethod
    def _clean_text(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return normalize_ws(v)


class BoardExtractionModel(BaseModel):
    blocks: list[BoardBlockModel] = Field(default_factory=list)


class KeyTermModel(BaseModel):
    term: str
    definition: str = ""
    timestamp_ms: int | None = None


class FormulaSheetItemModel(BaseModel):
    name: str
    latex: str
    explanation: str = ""
    timestamp_ms: int | None = None

    @field_validator("latex")
    @classmethod
    def _clean_latex(cls, v: str) -> str:
        return clean_latex(v)


class SummaryDraftModel(BaseModel):
    overview: str
    takeaways: list[str] = Field(default_factory=list)
    key_terms: list[KeyTermModel] = Field(default_factory=list)
    formula_sheet: list[FormulaSheetItemModel] = Field(default_factory=list)


class CitationDraftModel(BaseModel):
    ref: str | None = None
    chunk_id: str | None = None
    quote: str | None = None


class RagDraftModel(BaseModel):
    answerable: bool = False
    answer: str = ""
    citations: list[CitationDraftModel] = Field(default_factory=list)
    topic: str | None = None
