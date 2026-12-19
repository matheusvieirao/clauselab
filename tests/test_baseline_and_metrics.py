from __future__ import annotations

import math

from clauselab.baseline import BaselinePredictor, expand_to_clause
from clauselab.metrics import EvalRow, compute_metrics
from clauselab.predictions import EvidenceSpan, Prediction, abstention
from clauselab.validation import validate_prediction


def test_baseline_positive_has_exact_span_and_validates():
    predictor = BaselinePredictor()
    text = "This Agreement shall be governed by the laws of the State of New York."
    pred = predictor.predict(text, "governing_law")
    assert pred.present is True and pred.abstain is False
    assert pred.category_id == "governing_law"
    assert pred.evidence
    assert validate_prediction(text, pred) == []
    assert any("governed by" in e.quote for e in pred.evidence)
    assert 0 <= pred.confidence <= 1


def test_baseline_negative_has_no_evidence():
    predictor = BaselinePredictor()
    text = "This page intentionally has no legal rules at all."
    pred = predictor.predict(text, "governing_law")
    assert pred.present is False and pred.abstain is False
    assert pred.evidence == []
    assert validate_prediction(text, pred) == []
    assert pred.confidence < 0.5


def test_baseline_is_deterministic_and_spans_are_slices():
    predictor = BaselinePredictor()
    text = "Termination for Convenience. Either party may terminate this Agreement for convenience."
    a = predictor.predict(text, "termination_for_convenience")
    b = predictor.predict(text, "termination_for_convenience")
    assert a == b
    assert a.present
    for e in a.evidence:
        assert text[e.start : e.end] == e.quote
    assert len(a.evidence) <= 8


def test_expand_to_clause_keeps_exact_slice_and_bounds():
    text = "Intro. The law of Example governs this Agreement. Next sentence."
    start = text.index("governs")
    end = start + len("governs")
    s, e = expand_to_clause(text, start, end)
    assert 0 <= s <= start < end <= e <= len(text)
    assert text[s:e].startswith("The law")
    assert e - s < 600


def _row(doc, cat, gold, pred, spans=(), gspans=(), errors=(), pre=None, latency=1.0):
    return EvalRow(
        document_id=doc,
        category_id=cat,
        gold_present=gold,
        gold_spans=tuple(tuple(s) for s in gspans),
        prediction=pred,
        latency_ms=latency,
        validation_errors=tuple(errors),
        pre_validation_present=(pred.present if pre is None else pre),
    )


def _pred(cat, present, spans=(), *, abstain=False, conf=0.8):
    if abstain:
        return abstention(cat, "not sure", confidence=conf)
    ev = [EvidenceSpan(quote="x" * (e - s), start=s, end=e, confidence=conf) for s, e in spans]
    return Prediction(category_id=cat, present=present, evidence=ev, abstain=False, confidence=conf)


def test_metrics_confusion_and_evidence_definitions():
    a = _row("d1", "c1", True, _pred("c1", True, [[0, 5]]), gspans=[[0, 10]])
    b = _row("d2", "c1", False, _pred("c1", True, [[0, 5]]))
    c = _row("d3", "c1", True, _pred("c1", False))
    d = _row("d4", "c1", False, _pred("c1", False))
    m = compute_metrics([a, b, c, d], ["c1"])["micro"]
    assert (m["tp"], m["fp"], m["fn"], m["tn"]) == (1, 1, 1, 1)
    assert m["precision"] == 0.5 and m["recall"] == 0.5 and m["f1"] == 0.5
    assert m["false_positive_rate"] == 0.5
    assert m["predicted_positive"] == 2
    assert m["evidence_hit_count"] == 1
    assert m["evidence_hit_rate"] == 0.5
    assert m["exact_boundary_hit_count"] == 0
    assert m["unsupported_citation_rate"] == 0.5
    assert m["abstentions"] == 0


def test_abstention_is_counted_separately_not_as_negative():
    p = abstention("c1", "not enough confidence", confidence=0.4)
    r = _row("d1", "c1", True, p, latency=2.0)
    m = compute_metrics([r], ["c1"])["micro"]
    assert m["abstentions"] == 1 and m["abstain_gold_positive"] == 1
    assert m["answered"] == 0
    assert m["tp"] == 0 and m["fn"] == 0 and m["tn"] == 0 and m["fp"] == 0
    assert math.isclose(m["abstention_rate"], 1.0)
    assert m["precision"] is None and m["recall"] is None


def test_metrics_exact_boundary_and_invalid_submission_rate():
    r = _row(
        "d1",
        "c1",
        True,
        _pred("c1", True, [[2, 5]]),
        gspans=[[2, 5]],
        errors=("quote mismatch",),
        pre=True,
    )
    m = compute_metrics([r], ["c1"])["micro"]
    assert m["evidence_hit_count"] == 1
    assert m["exact_boundary_hit_count"] == 1
    assert m["invalid_citation_count"] == 1
    assert m["invalid_citation_rate"] == 1.0
    assert m["validation_rejections_any"] == 1


def test_macro_ignores_undefined_values():
    # c1 has one true positive, c2 is all abstention: its precision is undefined.
    rows = [
        _row("d1", "c1", True, _pred("c1", True, [[0, 2]]), gspans=[[0, 2]]),
        _row("d2", "c2", True, abstention("c2", "unsure")),
    ]
    out = compute_metrics(rows, ["c1", "c2"])
    assert out["macro"]["precision"] == 1.0
    assert out["macro"]["defined_counts"]["precision"] == 1
    assert out["macro"]["abstention_rate"] == 0.5
