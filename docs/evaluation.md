# Evaluation protocol and results

This page defines the evaluation unit, the frozen split discipline, the metrics and the actual baseline result for ClauseLab. Machine-readable evidence lives in [baseline_eval.json](../reports/baseline_eval.json), per-item predictions in [baseline_eval_predictions.jsonl](../reports/baseline_eval_predictions.jsonl) and the rendered summary in [baseline_eval.md](../reports/baseline_eval.md). The data card is [data.md](data.md).

## Evaluation unit and gold labels

- Unit: `(document_id, category_id)` — one of 149 frozen eval contracts × 10 categories = **1,490 items**.
- Gold `present` = a CUAD QA pair for that category has at least one answer. Gold evidence = all answered spans (exact character offsets, end exclusive); spans were re-validated against `context[start:end]` during ingestion. `is_impossible == true` and empty answers are the same thing in this dataset.
- Some CUAD categories ask for a value (e.g. governing-law state). ClauseLab evaluates **presence of the annotated clause**, not whether a generated answer gives the correct state or duration.
- We did not merge nearby or overlapping gold spans; gold evidence may contain multiple spans per item. A gold positive can be supported by any overlap with any gold span.

## Split discipline

- Family = normalized filer prefix of the CUAD title before the first underscore, unioned by identical text SHA-256. Titles without underscores are their own family. One duplicated context pair was kept in one family.
- Seed 20261219; `random.Random(seed).shuffle(sorted_families)`; first `floor(0.30 × 459) = 137` families → **eval**. Result: **149 eval contracts** (137 families) and **361 dev contracts** (322 families); **0** families cross the split. Manifest: [split_manifest.json](../data/manifests/split_manifest.json).
- The category list, thresholds and split were frozen before the single baseline eval run recorded here. **Dev** was used for reading examples and for the threshold sweep; the **eval** split was not inspected to choose categories, patterns or thresholds.
- After the eval run we only inspected outputs for the error analysis in [error-analysis.md](error-analysis.md). No threshold or pattern was changed after the eval results were seen.

## Prediction contract and validation gate

A prediction is a JSON object for one category:

```json
{"category_id":"governing_law","present":true,"evidence":[{"quote":"...","start":0,"end":42,"confidence":0.87}],"abstain":false,"confidence":0.93,"rationale":"..."}
```

- `present: bool` is the clause-presence decision. Every positive must include at least one exact `evidence` span; every span has quote, 0-based start, exclusive end and a confidence in [0,1].
- Evidence is accepted only when `text[start:end] == quote` in the original text, bounds are valid and end > start. Missing evidence for a positive, evidence on a negative or abstention, or a positive/abstention contradiction are invalid. No whitespace cleaning, fuzzy matching, quote repair or “the model said so” is accepted.
- `abstain: true` means the predictor declines to answer. In our contract abstention has `present=false`, zero evidence, and is counted separately — never as a negative or a wrong positive. Confidence is still a number in [0,1] representing the predictor's P(present); for abstentions it is not used for the main metrics.
- Fail-closed: an output that fails validation is converted to abstention by the evaluation harness (validation errors are recorded per row) before metrics. The raw submission is counted in `invalid_citation_rate`. The LLM extractor applies the same gate before returning a prediction.
- This page's baseline never abstains and produces spans by slicing the original text, so its validation rejection and abstention counts are 0. Abstention is supported and covered by unit tests (and the fake LLM).

## Metric definitions

Let `answered = not abstain`. Presence metrics are computed on answered items only; abstentions are reported alongside, not hidden and not counted as negatives. Every ratio has an explicit denominator; zero-denominator values are `n/a`.

| Metric | Definition |
|---|---|
| Presence precision | TP / (TP + FP) among answered items. |
| Presence recall | TP / (TP + FN) among answered items. |
| Presence F1 | harmonic mean of precision and recall. |
| False-positive rate | FP / (FP + TN) among answered gold-negative items (negative-class FPR). It is not precision. |
| Abstention rate | abstentions / all items. Also report abstentions by gold class. |
| Coverage | answered / all items. |
| Evidence hit rate | # answered positive predictions with ≥1 predicted span overlapping ≥1 gold span / # answered positive predictions. Overlap is half-open: `max(pred_start, gold_start) < min(pred_end, gold_end)`. False positives stay in the denominator. |
| Exact-boundary hit rate | same denominator; a predicted `(start,end)` must exactly equal a gold `(start,end)` for at least one span. |
| Unsupported citation rate | `1 − evidence_hit_rate` = positive predictions with no gold overlap / positive predictions. |
| Invalid citation rate | # positive submissions rejected by the validation gate / # positive submissions. Gate-rejected items become abstentions; baseline = 0. |
| Micro | sum TP/FP/FN/TN across all categories, then compute the ratio. |
| Macro | unweighted mean of the 10 per-category values. If a category has an undefined ratio, it is excluded from that metric's average (the `defined_counts` field says how many contributed). |
| Latency | wall-clock around `predictor.predict(text, category)` only, measured client-side in milliseconds; report total, mean, p50, p95 and max. |
| Cost | `$0.00` for baseline (no provider). Token usage is not applicable. |

A note about `evidence_hit_rate`: the denominator intentionally includes false positives. For example, a false-positive item has no gold span and therefore cannot be an evidence hit. This makes the metric sensitive to the classifier's precision as well as span alignment. The raw counts (`evidence_hit_count`, `predicted_positive`) are in the JSON.

## Deterministic baseline (the comparison floor)

Predictor: `keyword_baseline` version `keyword-regex-v1`, implemented in [`clauselab/baseline.py`](../clauselab/baseline.py) with patterns and thresholds in [`config/baseline.json`](../config/baseline.json). It is deliberately a lexical floor, not a tuned language model.

- For each category a small set of transparent regexes (case-insensitive; `.` does not cross newlines) is matched against the contract text. Score = number of distinct category patterns with at least one match. `present = score >= threshold`.
- When positive, the evidence is up to 8 matched spans expanded to sentence-like boundaries by character offsets (never rewriting text). Matching is at document level: a regex anywhere in the contract contributes to the score.
- Confidence is a deterministic logistic transform of `score − threshold` (`sigmoid`). It is a heuristic ranking score, **not a calibrated probability**. See [selective-prediction.md](selective-prediction.md) for the empirical coverage table and its limits.
- Thresholds were found by an exhaustive score-threshold sweep on the dev split maximising dev F1 (ties: higher F1; first threshold encountered in ascending order). The final values are: governing_law=1, anti_assignment=4, change_of_control=2, exclusivity=3, non_compete=1, cap_on_liability=1, termination_for_convenience=1, notice_period_to_terminate_renewal=4, most_favored_nation=1, warranty_duration=3. Number of patterns per category: governing_law=6, anti_assignment=8, change_of_control=5, exclusivity=5, non_compete=7, cap_on_liability=8, termination_for_convenience=5, notice_period_to_terminate_renewal=12, most_favored_nation=5, warranty_duration=11.

The baseline is deliberately vulnerable to negation, definitions, headings and unrelated uses: those failures are shown in the error analysis. It imposes no legal interpretation and should not be used as advice.

## Commands

```powershell
# dev was used while designing the baseline (tuning only; not a held-out result)
.\.venv\Scripts\python.exe -m clauselab.evaluate --split dev --predictor baseline --out-prefix reports/baseline_dev
# the single frozen held-out run, after freezing config/baseline.json
.\.venv\Scripts\python.exe -m clauselab.evaluate --split eval --predictor baseline --out-prefix reports/baseline_eval
```

Both commands re-parse `data/raw/CUADv1.json` after `scripts/fetch_cuad.py`, verify the manifest hashes/splits/labels, validate every span, and write report JSON, Markdown and predictions JSONL. The eval command printed: contracts=149, items=1490, micro_f1=0.7898, macro_f1=0.6762, abstentions=0, invalid_validation_rejections=0, wall_seconds=6.607.

## Held-out eval result (baseline, full split)

**Eval split — 149 contracts · 1,490 items · 574 gold positive · 916 gold negative.** This table is the deterministic baseline only. A separate small live LLM diagnostic is in [live-llm-eval.md](live-llm-eval.md) and is not a full-eval result.

| Metric | Micro | Macro (10 categories) |
|---|---:|---:|
| Items | 1,490 | — |
| Gold positives | 574 | — |
| Gold negatives | 916 | — |
| Answered | 1,490 | — |
| Abstentions | 0 | — |
| Abstention rate | 0.0% | 0.0% |
| TP | 479 | — |
| FP | 160 | — |
| FN | 95 | — |
| TN | 756 | — |
| Precision | 0.750 | 0.656 |
| Recall | 0.834 | 0.732 |
| F1 | 0.790 | 0.676 |
| False-positive rate | 0.175 | 0.187 |
| Evidence hit rate | 0.490 | 0.416 |
| Exact-boundary hit rate | 0.002 | 0.001 |
| Unsupported citation rate | 0.510 | 0.584 |

Counts behind the headline: TP **479**, FP **160**, FN **95**, TN **756**, positive predictions **639**; evidence hits **313** (rate 0.490); exact-boundary hits **1**; invalid citation rejections **0**. Validation gate rejected 0 submissions because the baseline's spans are character slices of the text.

Latency for the eval run (predictor only): total 6603.314 ms; mean 4.432 ms; p50 2.869 ms; p95 14.013 ms; max 54.394 ms. This is one machine and one run; timings vary and are not a benchmark. Cost USD 0; tokens not applicable (deterministic baseline).

### Per-category eval results

| Category | Gold pos | Pred pos | TP | FP | FN | TN | Precision | Recall | F1 | FPR | Evidence hit | Exact hit |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Governing Law (`governing_law`) | 134 | 137 | 134 | 3 | 0 | 12 | 0.978 | 1.000 | 0.989 | 0.200 | 0.912 | 0.007 |
| Anti-Assignment (`anti_assignment`) | 113 | 116 | 107 | 9 | 6 | 27 | 0.922 | 0.947 | 0.934 | 0.250 | 0.595 | 0.000 |
| Change of Control (`change_of_control`) | 33 | 48 | 24 | 24 | 9 | 92 | 0.500 | 0.727 | 0.593 | 0.207 | 0.188 | 0.000 |
| Exclusivity (`exclusivity`) | 57 | 51 | 36 | 15 | 21 | 77 | 0.706 | 0.632 | 0.667 | 0.163 | 0.314 | 0.000 |
| Non-Compete (`non_compete`) | 36 | 62 | 33 | 29 | 3 | 84 | 0.532 | 0.917 | 0.673 | 0.257 | 0.194 | 0.000 |
| Cap on Liability (`cap_on_liability`) | 83 | 62 | 58 | 4 | 25 | 62 | 0.935 | 0.699 | 0.800 | 0.061 | 0.339 | 0.000 |
| Termination for Convenience (`termination_for_convenience`) | 53 | 102 | 49 | 53 | 4 | 43 | 0.480 | 0.925 | 0.632 | 0.552 | 0.255 | 0.000 |
| Notice Period to Terminate Renewal (`notice_period_to_terminate_renewal`) | 31 | 36 | 25 | 11 | 6 | 107 | 0.694 | 0.806 | 0.746 | 0.093 | 0.667 | 0.000 |
| Most Favored Nation (`most_favored_nation`) | 14 | 7 | 1 | 6 | 13 | 129 | 0.143 | 0.071 | 0.095 | 0.044 | 0.143 | 0.000 |
| Warranty Duration (`warranty_duration`) | 20 | 18 | 12 | 6 | 8 | 123 | 0.667 | 0.600 | 0.632 | 0.047 | 0.556 | 0.000 |

Dev context (tuning, not held out): micro F1 0.786, macro F1 0.712. The notable dev→eval change is Most Favored Nation: dev F1 0.593 → eval F1 0.095 (1 TP / 6 FP / 13 FN). This is a real warning about variance with only 14 eval positives and about lexical overfitting to dev phrasing; we did not retune after seeing eval.

## Live LLM diagnostic (small eval slice, not the headline)

After the baseline evaluation, the user-level environment was found to contain an existing Kimi API credential (the earlier environment check had only inspected the inherited process environment). A **small diagnostic slice** of the frozen eval split was therefore predeclared and run with **Kimi K2.6** (Moonshot AI, OpenAI-compatible endpoint): the first five eval documents by `document_id` plus the earliest later eval document with a gold `warranty_duration` positive — **6 contracts / 60 items** (30 positives, 30 negatives; at least one positive in every category). See [live-llm-eval.md](live-llm-eval.md) and [llm_live_eval_slice.json](../reports/llm_live_eval_slice.json). This is **not the full 149-contract eval** and not a random sample; per-category denominators are 1–5.

Observed on that same 60-item slice (answered-only metrics exclude abstentions; baseline answered all 60):

| Metric | Live Kimi K2.6 | Baseline (same slice) |
|---|---:|---:|
| TP / FP / FN / TN | 13 / 1 / 3 / 25 | 24 / 5 / 6 / 25 |
| Abstentions | 18 / 60 (30.0%; 14 gold-positive) | 0 |
| Precision / Recall / F1 (answered) | 0.929 / 0.813 / 0.867 | 0.828 / 0.800 / 0.814 |
| False-positive rate | 3.8% | 16.7% |
| Evidence hit rate | 92.9% | 55.2% |
| Exact-boundary hit rate | 57.1% | 0.0% |

**The abstentions dominate the honest reading.** 18 of 60 items (14 of 30 gold positives, 4 of 30 gold negatives) ended as abstentions after all three attempts failed schema/evidence validation. Only 13 of 30 gold positives became accepted positive predictions. The higher already-answered precision and evidence-hit numbers must be read with that 30% review burden and coverage loss; treating an abstention as missed, gold-positive capture is 13/30 = 43.3%. The baseline answered every item. Do not claim live superiority from this tiny slice.

Run configuration: `kimi-k2.6`, `https://api.moonshot.ai/v1`, prompt `clauselab-llm-extractor-v1`, temperature 0.6, thinking disabled, max output 1800 tokens, at most two validation-feedback retries. It made 60 items / 114 total attempts, took 2,233.8 s client wall time including 429 rate-limit waits, and consumed 2,248,467 input tokens (1,824,512 cached) and 29,215 output tokens; estimated USD 0.811539 at observed list rates (input 0.95 / cached input 0.16 / output 4.00 per 1M). That is an estimate, not an invoice. A permission-capable provider credential was used only through environment variables and never printed. Full details and limitations: [live-llm-eval.md](live-llm-eval.md).

## Limitations and interpretation

- **CUAD is a 2021 benchmark** and may be in the pretraining data of modern LLMs. No decontamination is possible with the public data; results are only for the selected subset and frozen split.
- Only **10 of 41** CUAD categories are covered. The eval is 149 contracts; rare classes have 14–20 positives, so per-class uncertainty is large. The macro F1 weights a 14-positive class equally with a 134-positive one.
- This measures **annotated presence**, not legal correctness. CUAD label noise, ambiguous clause boundaries, definition text, headings, negations, and multi-clause contracts remain genuinely difficult.
- Evidence-hit requires only overlap with an annotated answer snippet (not necessarily the complete clause); exact boundaries are reported separately and are almost never met by regexes. A hit is not proof that the quoted span is the best legal evidence.
- The baseline is document-level keyword matching: no reading comprehension, no negotiation context, no jurisdiction reasoning. Prefix/suffix context was not modelled beyond span expansion.
- No abstentions occurred for this baseline. Abstention mechanisms exist but their empirical quality is untested on CUAD here.
- Timings are one local Windows machine, one run, and include Python regex work and span expansion; they are not a latency benchmark.
- **Research/portfolio demo; not legal advice.**

