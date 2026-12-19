"""Metric calculations for contract-category predictions.

Definitions (also documented in docs/evaluation.md):

* An **answered** item is a prediction with abstain=false. Abstentions are excluded
  from the presence confusion matrix and reported separately in their own counts
  (overall and by gold class).
* Precision = TP/(TP+FP), recall = TP/(TP+FN), F1 = harmonic mean; a ratio with a
  zero denominator is reported as null rather than as zero.
* False-positive rate (negative class) = FP/(FP+TN) over answered negatives.
* Evidence hit = a predicted-positive item with at least one predicted span that
  overlaps at least one gold span (max(start) < min(end)). Exact-boundary hit =
  same, but start and end must match a gold span exactly. Both denominators are
  all answered positive predictions (including false positives).
* unsupported_citation_rate = 1 - evidence_hit_rate (a positive prediction with
  no gold-overlap is unsupported by gold).
* invalid_citation_rate = share of positive submissions rejected by the fail-closed
  validation gate (missing/out-of-range/mismatched quote). Rejected submissions
  are converted to abstentions before metrics are computed.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from statistics import mean
from typing import Any

from .predictions import Prediction


@dataclass(frozen=True)
class EvalRow:
    document_id: str
    category_id: str
    gold_present: bool
    gold_spans: tuple[tuple[int, int], ...]
    prediction: Prediction
    latency_ms: float = 0.0
    validation_errors: tuple[str, ...] = ()
    pre_validation_present: bool | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "document_id": self.document_id,
            "category_id": self.category_id,
            "gold_present": self.gold_present,
            "gold_spans": [{"start": s, "end": e} for s, e in self.gold_spans],
            "prediction": self.prediction.model_dump(),
            "latency_ms": round(self.latency_ms, 4),
            "validation_errors": list(self.validation_errors),
            "pre_validation_present": self.pre_validation_present,
        }


def _ratio(numerator: float, denominator: float) -> float | None:
    if denominator == 0:
        return None
    return numerator / denominator


def _mean_defined(values: Iterable[float | None]) -> float | None:
    vals = [v for v in values if v is not None]
    return sum(vals) / len(vals) if vals else None


def _percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = (len(ordered) - 1) * q
    lower = math.floor(index)
    upper = math.ceil(index)
    if lower == upper:
        return ordered[lower]
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (index - lower)


def _overlaps(a_start: int, a_end: int, b_start: int, b_end: int) -> bool:
    return max(a_start, b_start) < min(a_end, b_end)


def _summarize(rows: list[EvalRow]) -> dict[str, Any]:
    n = len(rows)
    gold_pos = sum(1 for r in rows if r.gold_present)
    gold_neg = n - gold_pos

    abstain_rows = [r for r in rows if r.prediction.abstain]
    abstain = len(abstain_rows)
    abstain_pos = sum(1 for r in abstain_rows if r.gold_present)
    abstain_neg = abstain - abstain_pos
    answered = [r for r in rows if not r.prediction.abstain]

    tp = sum(1 for r in answered if r.prediction.present and r.gold_present)
    fp = sum(1 for r in answered if r.prediction.present and not r.gold_present)
    fn = sum(1 for r in answered if not r.prediction.present and r.gold_present)
    tn = len(answered) - tp - fp - fn
    precision = _ratio(tp, tp + fp)
    recall = _ratio(tp, tp + fn)
    f1 = (
        None
        if precision is None or recall is None or precision + recall == 0
        else 2 * precision * recall / (precision + recall)
    )
    fpr = _ratio(fp, fp + tn)

    predicted_positive = tp + fp
    hit = 0
    exact = 0
    for r in answered:
        if not r.prediction.present:
            continue
        spans = [(s.start, s.end) for s in r.prediction.evidence]
        if any(_overlaps(ps, pe, gs, ge) for ps, pe in spans for gs, ge in r.gold_spans):
            hit += 1
        gold_exact = {tuple(span) for span in r.gold_spans}
        if any((ps, pe) in gold_exact for ps, pe in spans):
            exact += 1
    evidence_hit_rate = _ratio(hit, predicted_positive)
    exact_boundary_hit_rate = _ratio(exact, predicted_positive)
    unsupported = predicted_positive - hit
    unsupported_rate = _ratio(unsupported, predicted_positive)

    positive_submissions = 0
    invalid_positive = 0
    invalid_any = 0
    for r in rows:
        raw_positive = (
            r.pre_validation_present
            if r.pre_validation_present is not None
            else r.prediction.present
        )
        if raw_positive:
            positive_submissions += 1
        if r.validation_errors:
            invalid_any += 1
            if raw_positive:
                invalid_positive += 1

    latency = [r.latency_ms for r in rows]

    return {
        "items": n,
        "gold_positive": gold_pos,
        "gold_negative": gold_neg,
        "answered": len(answered),
        "coverage": _ratio(len(answered), n),
        "abstentions": abstain,
        "abstain_gold_positive": abstain_pos,
        "abstain_gold_negative": abstain_neg,
        "abstention_rate": _ratio(abstain, n),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "predicted_positive": predicted_positive,
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "false_positive_rate": fpr,
        "evidence_hit_count": hit,
        "evidence_hit_rate": evidence_hit_rate,
        "exact_boundary_hit_count": exact,
        "exact_boundary_hit_rate": exact_boundary_hit_rate,
        "unsupported_citation_count": unsupported,
        "unsupported_citation_rate": unsupported_rate,
        "positive_submissions": positive_submissions,
        "invalid_citation_count": invalid_positive,
        "invalid_citation_rate": _ratio(invalid_positive, positive_submissions),
        "validation_rejections_any": invalid_any,
        "latency_ms": {
            "total": round(sum(latency), 3),
            "mean": round(mean(latency), 3) if latency else None,
            "p50": round(_percentile(latency, 0.50), 3) if latency else None,
            "p95": round(_percentile(latency, 0.95), 3) if latency else None,
            "max": round(max(latency), 3) if latency else None,
        },
    }


def compute_metrics(rows: list[EvalRow], category_ids: list[str]) -> dict[str, Any]:
    """Return micro, macro and per-category summaries for an evaluated split."""
    per_category: dict[str, dict[str, Any]] = {}
    for category_id in category_ids:
        subset = [r for r in rows if r.category_id == category_id]
        if not subset:
            raise ValueError(f"No evaluation rows for category {category_id}")
        per_category[category_id] = _summarize(subset)

    macro_keys = (
        "precision",
        "recall",
        "f1",
        "false_positive_rate",
        "abstention_rate",
        "evidence_hit_rate",
        "exact_boundary_hit_rate",
        "unsupported_citation_rate",
    )
    macro = {key: _mean_defined(per_category[c][key] for c in category_ids) for key in macro_keys}
    macro["defined_counts"] = {
        key: sum(per_category[c][key] is not None for c in category_ids) for key in macro_keys
    }
    micro = _summarize(rows)
    return {"schema_version": 1, "micro": micro, "macro": macro, "per_category": per_category}
