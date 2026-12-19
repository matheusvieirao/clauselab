# ClauseLab live LLM diagnostic — frozen eval slice

**Model:** kimi-k2.6 via Kimi API (Moonshot AI) — OpenAI-compatible Chat Completions endpoint · **temperature:** 0.6 · **thinking:** disabled · **prompt version:** clauselab-llm-extractor-v1

**Slice:** 6 contracts / 60 items — **not the full eval and not a random sample**. Gold positive: 30; gold negative: 30. Selection was frozen before the run: `First five documents of the frozen eval split sorted ascending by document_id, plus the earliest later eval document whose gold labels contain warranty_duration (none of the initial five do). Chosen to fit a small diagnostic run and cover all ten categories with at least one gold positive.`.

Command:

```powershell
python -m clauselab.live_eval --slice-manifest data/manifests/live_eval_slice.json --out-prefix reports/llm_live_eval_slice --input-usd-per-1m 0.95 --cached-input-usd-per-1m 0.16 --output-usd-per-1m 4.0
```

| Metric | Live LLM | Baseline (same slice) |
|---|---:|---:|
| Items | 60 | 60 |
| Gold positives | 30 | 30 |
| Gold negatives | 30 | 30 |
| Answered | 42 | 60 |
| Abstentions | 18 | 0 |
| Abstention rate | 0.300 | 0.000 |
| TP | 13 | 24 |
| FP | 1 | 5 |
| FN | 3 | 6 |
| TN | 25 | 25 |
| Precision | 0.929 | 0.828 |
| Recall | 0.812 | 0.800 |
| F1 | 0.867 | 0.814 |
| False-positive rate | 0.038 | 0.167 |
| Evidence hit rate | 0.929 | 0.552 |
| Exact-boundary hit rate | 0.571 | 0.000 |
| Unsupported citation rate | 0.071 | 0.448 |
| Invalid citation rate | 0.000 | 0.000 |

Live usage: input 2,248,467 tokens (cached 1,824,512), output 29,215 tokens; estimated cost USD 0.8115 at the rates listed below. Baseline cost: USD 0 (no tokens).

Pricing used for the estimate (list price observed 2026-12-19: Kimi API pricing page): input 0.95/1M, cached input 0.16/1M, output 4.0/1M USD. Estimate is derived from API usage; it is not a bill.

## Per category

| Category | Gold pos | Live TP | Live FP | Live FN | Live abstain | Live F1 | Baseline F1 | Live evidence hit |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Governing Law | 5 | 3 | 0 | 0 | 2 | 1.000 | 1.000 | 1.000 |
| Anti-Assignment | 5 | 2 | 0 | 0 | 3 | 1.000 | 0.889 | 1.000 |
| Change of Control | 1 | 0 | 0 | 0 | 2 | n/a | 0.667 | n/a |
| Exclusivity | 3 | 0 | 1 | 0 | 4 | n/a | 0.857 | 0.000 |
| Non-Compete | 3 | 1 | 0 | 0 | 3 | 1.000 | 0.750 | 1.000 |
| Cap on Liability | 5 | 2 | 0 | 2 | 1 | 0.667 | 0.750 | 1.000 |
| Termination for Convenience | 4 | 3 | 0 | 1 | 1 | 0.857 | 0.750 | 1.000 |
| Notice Period to Terminate Renewal | 2 | 0 | 0 | 0 | 2 | n/a | 1.000 | n/a |
| Most Favored Nation | 1 | 1 | 0 | 0 | 0 | 1.000 | n/a | 1.000 |
| Warranty Duration | 1 | 1 | 0 | 0 | 0 | 1.000 | n/a | 1.000 |

## Read this honestly

- This is a **6-contract diagnostic slice** of the 149-contract eval split. Per-category denominators are tiny (1–5 positives per class here). It is not comparable as a headline to the full eval baseline report and cannot support generalisation claims.
- The model, prompt, schema, validation gate and slice were frozen before the LLM run. The baseline rows on this same slice come from the already frozen `keyword-regex-v1`.
- Some model rows may abstain after schema/evidence validation retries, and those abstentions count in `abstentions` rather than as wrong negatives. The raw predictions file contains each attempt count and validation error in metadata.
- `confidence` is model-reported and not calibrated. The input model was Kimi K2.6 with thinking disabled and temperature 0.6 to fit rate/time limits; that is one procedural choice and not a SOTA claim.
- Research/portfolio demo; not legal advice. CUAD is a 2021 benchmark and may be in LLM pretraining.
