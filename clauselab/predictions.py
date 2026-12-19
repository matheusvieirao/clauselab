"""Prediction and evidence models shared by predictors, evaluation and API."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class EvidenceSpan(BaseModel):
    """An exact quote and its half-open character offsets in the source text."""

    model_config = ConfigDict(extra="forbid")

    quote: str = Field(min_length=1, max_length=5000)
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    confidence: float = Field(ge=0, le=1, allow_inf_nan=False)


class PredictionPayload(BaseModel):
    """Structured answer returned by a predictor for one (contract, category) item."""

    model_config = ConfigDict(extra="forbid")

    present: bool = Field(
        description="Whether the clause described by the category appears in the contract."
    )
    evidence: list[EvidenceSpan] = Field(
        default_factory=list,
        max_length=12,
        description="Exact source spans supporting a positive prediction; empty otherwise.",
    )
    abstain: bool = Field(
        default=False,
        description="True when the predictor declines to make a present/absent decision.",
    )
    confidence: float = Field(
        ge=0,
        le=1,
        allow_inf_nan=False,
        description="Predictor-reported probability that present is true; not assumed calibrated.",
    )
    rationale: str | None = Field(default=None, max_length=800)


class Prediction(PredictionPayload):
    """A payload tied to a category, plus non-model bookkeeping metadata."""

    category_id: str
    metadata: dict[str, Any] = Field(default_factory=dict)


def abstention(
    category_id: str, reason: str, *, confidence: float = 0.5, **metadata: Any
) -> Prediction:
    """Build a fail-closed abstention (never a fabricated positive)."""
    return Prediction(
        category_id=category_id,
        present=False,
        evidence=[],
        abstain=True,
        confidence=confidence,
        rationale=reason,
        metadata=dict(metadata),
    )
