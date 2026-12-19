#!/usr/bin/env python3
"""Selective-prediction and reliability view for the frozen baseline eval predictions."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    rows = [
        json.loads(line)
        for line in (ROOT / "reports" / "baseline_eval_predictions.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line
    ]
    n = len(rows)
    if n == 0:
        raise SystemExit("no baseline eval predictions")
    correct = [bool(r["prediction"]["present"] == r["gold_present"]) for r in rows]
    confs = [float(r["prediction"]["confidence"]) for r in rows]
    y = [bool(r["gold_present"]) for r in rows]
    thresholds = [0.0, 0.5, 0.7, 0.8, 0.9, 0.95]
    selected_view = []
    for t in thresholds:
        idx = [i for i, c in enumerate(confs) if c >= t]
        errors = sum(not correct[i] for i in idx)
        selected_view.append(
            {
                "min_confidence": t,
                "covered": len(idx),
                "coverage": round(len(idx) / n, 4),
                "errors": errors,
                "error_rate": round(errors / len(idx), 4) if idx else None,
                "accuracy": round(1 - errors / len(idx), 4) if idx else None,
            }
        )
    bins = [(0.0, 0.1), (0.1, 0.3), (0.3, 0.5), (0.5, 0.7), (0.7, 0.85), (0.85, 1.00001)]
    reliability = []
    ece = 0.0
    for lo, hi in bins:
        idx = [i for i, c in enumerate(confs) if lo <= c < hi]
        if not idx:
            continue
        mean_conf = sum(confs[i] for i in idx) / len(idx)
        observed = sum(y[i] for i in idx) / len(idx)
        reliability.append(
            {
                "confidence_low_inclusive": lo,
                "confidence_high_exclusive": min(hi, 1.0),
                "items": len(idx),
                "mean_confidence": round(mean_conf, 4),
                "observed_gold_positive_rate": round(observed, 4),
                "gap_confidence_minus_observed": round(mean_conf - observed, 4),
                "among_these_errors": sum(not correct[i] for i in idx),
            }
        )
        ece += len(idx) / n * abs(mean_conf - observed)
    brier = sum((confs[i] - (1.0 if y[i] else 0.0)) ** 2 for i in range(n)) / n
    report = {
        "schema_version": 1,
        "source": "reports/baseline_eval_predictions.jsonl (frozen baseline eval, 1490 items)",
        "note": "Baseline confidence is a deterministic logistic transform of score minus threshold, NOT a trained calibrated probability. This is an empirical selective-prediction view after the single eval run; no predictor was changed.",
        "n": n,
        "overall_error_rate_1_accuracy": round(1 - sum(correct) / n, 4),
        "brier_score_for_present_probability": round(brier, 4),
        "expected_calibration_error_6_equal_style_bins_weighted": round(ece, 4),
        "coverage_thresholds": selected_view,
        "reliability_bins": reliability,
        "interpretation": "Higher confidence is associated with lower decision error at the top end (top ~7% coverage: 1.9% error) and the mid/high reliability bins are roughly close to observed frequencies. The low bins are overconfident; 0.3-0.5 is empty because of the discrete score. The heuristic confidence is not a safe probability and does not model uncertainty from distribution shift.",
    }
    out = ROOT / "reports" / "selective_analysis.json"
    out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
