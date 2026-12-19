# Selective prediction and confidence view — baseline eval

This is a post-hoc empirical view of the already frozen **keyword baseline** on the 1,490 eval items. It did not change the predictor. A caveat comes first: the baseline's `confidence` is a deterministic logistic transform of `score − threshold` (sigmoid), not a trained probability. It is useful for ranking and inspection, not as an uncertainty guarantee.

Source: [selective_analysis.json](../reports/selective_analysis.json) from [baseline_eval_predictions.jsonl](../reports/baseline_eval_predictions.jsonl).

## Coverage vs error at confidence thresholds

`coverage` = items kept / 1,490. `error` = (predicted presence != gold presence) among kept items. All baseline items are answered (no abstentions). A threshold of 0.5 is the positive decision boundary for this score-derived confidence: every item above it is a predicted positive, so the 0.5 row has precision-style error; adding low-confidence negative predictions lowers overall error but covers all items.

| min confidence | covered | coverage | errors | error rate | accuracy |
|---:|---:|---:|---:|---:|---:|
| 0.00 | 1,490 | 100.0% | 255 | 17.1% | 82.9% |
| 0.50 | 639 | 42.9% | 160 | 25.0% | 75.0% |
| 0.70 | 409 | 27.5% | 65 | 15.9% | 84.1% |
| 0.80 | 217 | 14.6% | 10 | 4.6% | 95.4% |
| 0.90 | 106 | 7.1% | 2 | 1.9% | 98.1% |
| 0.95 | 106 | 7.1% | 2 | 1.9% | 98.1% |

Reading: the top ~7% by confidence (threshold 0.9) had 2 wrong calls out of 106 (1.9% error); the full set has 255 wrong calls out of 1,490 (17.1%). At 0.7 coverage is 27.5% with 15.9% error. **This is not a monotone story about abstention quality** — the confidence is heuristic, and a system should abstain on low confidence only after independent validation. Covering fewer items by discarding low-confidence negatives is not the same as abstaining on uncertain positives.

## Reliability bins (predicted probability vs observed frequency)

For each confidence band: mean reported confidence for P(present=true), against the actual share of gold positives.

| confidence band | items | mean confidence | observed gold-positive rate | gap | decision errors |
|---|---:|---:|---:|---:|---:|
| 0.00–0.10 | 159 | 4.2% | 1.9% | +2.3 pp | 3 |
| 0.10–0.30 | 692 | 22.7% | 13.3% | +9.4 pp | 92 |
| 0.50–0.70 | 230 | 50.0% | 58.7% | -8.7 pp | 95 |
| 0.70–0.85 | 192 | 73.1% | 71.4% | +1.8 pp | 55 |
| 0.85–1.00 | 217 | 92.1% | 95.4% | -3.3 pp | 10 |

The `0.30–0.50` band is empty because the baseline's confidence takes only discrete values (sigmoid of integer score minus integer threshold). Summary numbers: Brier score 0.133; hand-binned expected calibration error (weighted by bin size) 0.067. The low-confidence bands are overconfident; the middle and high bands are close in this run but were not fitted or validated. Treat this as **exploratory**, not a calibrated uncertainty claim.

## What I would do next

- Fit a calibration map on **dev** (isotonic or Platt) if a probability is needed; evaluate on eval only once; report sample sizes and confidence intervals.
- Add abstention rules based on evidence support and contradiction, not on an arbitrary confidence cutoff. Because the baseline never abstains, this view is coverage-by-price, not an abstention evaluation.
- Compare with the live LLM's confidence on the small diagnostic slice separately, and never pool it with the baseline's uncalibrated probability.

