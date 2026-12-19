"""Fail-closed validation of evidence offsets against the original text."""

from __future__ import annotations

from .predictions import EvidenceSpan, Prediction, PredictionPayload


def validate_span(text: str, span: EvidenceSpan) -> list[str]:
    """Return every reason an evidence span is invalid for *text* (empty means valid)."""
    errors: list[str] = []
    if span.start < 0:
        errors.append("start is negative")
    if span.end <= span.start:
        errors.append("end must be greater than start")
    if span.end > len(text):
        errors.append(f"end {span.end} is beyond text length {len(text)}")
    if not errors:
        actual = text[span.start : span.end]
        if actual != span.quote:
            errors.append("quote does not equal text[start:end]")
    return errors


def validate_prediction(text: str, prediction: Prediction | PredictionPayload) -> list[str]:
    """Validate the prediction's contract with the source. No repair is attempted."""
    errors: list[str] = []
    if prediction.abstain:
        if prediction.present:
            errors.append("abstention cannot also assert present=true")
        if prediction.evidence:
            errors.append("abstention must not carry evidence")
    elif prediction.present:
        if not prediction.evidence:
            errors.append("present=true requires at least one evidence span")
    elif prediction.evidence:
        errors.append("present=false requires empty evidence")

    for i, span in enumerate(prediction.evidence):
        for error in validate_span(text, span):
            errors.append(f"evidence[{i}]: {error}")
    return errors


def is_valid(text: str, prediction: Prediction | PredictionPayload) -> bool:
    return not validate_prediction(text, prediction)
