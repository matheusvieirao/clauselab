"""Pydantic request/response schemas for the ClauseLab HTTP API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MAX_TEXT_CHARS = 500_000
MAX_CATEGORIES = 10
DISCLAIMER = "Research/portfolio demo; not legal advice."


class ReviewCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str | None = Field(default=None, min_length=20, max_length=MAX_TEXT_CHARS)
    document_id: str | None = Field(default=None, min_length=3, max_length=80)
    categories: list[str] | None = Field(default=None, max_length=MAX_CATEGORIES)
    title: str | None = Field(default=None, max_length=300)
    predictor: Literal["fake", "baseline", "live"] = "fake"

    @model_validator(mode="after")
    def exactly_one_source(self) -> ReviewCreateRequest:
        if (self.text is None) == (self.document_id is None):
            raise ValueError("Provide exactly one of 'text' or 'document_id'")
        if self.text is not None and len(self.text.strip()) < 20:
            raise ValueError("text must contain at least 20 non-whitespace characters")
        return self

    @field_validator("categories")
    @classmethod
    def dedupe_categories(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return value
        if not value:
            raise ValueError("categories must not be an empty list")
        deduped = list(dict.fromkeys(value))
        if len(deduped) > MAX_CATEGORIES:
            raise ValueError("too many categories")
        return deduped

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class DecisionCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category_id: str = Field(min_length=1, max_length=60)
    decision: Literal["confirm", "reject"]
    reason: str = Field(min_length=1, max_length=500)

    @field_validator("reason")
    @classmethod
    def reason_not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("reason must not be blank")
        return cleaned


class EvidenceOut(BaseModel):
    quote: str
    start: int
    end: int
    confidence: float


class DecisionOut(BaseModel):
    id: int
    category_id: str
    decision: str
    reason: str
    created_at: str
    candidate_snapshot: dict[str, Any]


class CandidateOut(BaseModel):
    id: int
    category_id: str
    category_name: str
    present: bool
    abstain: bool
    confidence: float | None
    rationale: str | None
    evidence: list[EvidenceOut]
    metadata: dict[str, Any]
    latest_decision: DecisionOut | None = None
    decision_count: int = 0


class ReviewOut(BaseModel):
    id: str
    document_id: str | None
    title: str | None
    source: str
    predictor: str
    created_at: str
    text: str
    text_sha256: str
    text_length: int
    status: str
    candidates: list[CandidateOut]
    decisions: list[DecisionOut]
    disclaimer: str = DISCLAIMER


class ReviewSummaryOut(BaseModel):
    id: str
    document_id: str | None
    title: str | None
    source: str
    predictor: str
    created_at: str
    status: str
    candidate_count: int
    decided_count: int


class ReviewListOut(BaseModel):
    items: list[ReviewSummaryOut]
    total: int
    limit: int
    offset: int


class CategoryOut(BaseModel):
    id: str
    name: str
    cuad_label: str
    definition: str
    answer_format: str


class CategoriesOut(BaseModel):
    count: int
    items: list[CategoryOut]


class SampleOut(BaseModel):
    id: str
    title: str
    text: str
    kind: str
    attribution: str
    origin_document_id: str | None = None
    origin_title: str | None = None
    note: str | None = None


class SamplesOut(BaseModel):
    count: int
    source: str
    items: list[SampleOut]


class HealthOut(BaseModel):
    status: str
    service: str = "clauselab"
    database: str
