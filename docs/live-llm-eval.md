# Live LLM diagnostic — predeclared eval slice

This is a **small, predeclared diagnostic slice** of the frozen eval split: **6 contracts / 60 items** (30 gold positive, 30 gold negative; at least one gold positive for each of the ten categories). It is **not the full eval, not a random sample**, and the per-class denominators are 1–5. Do not present its numbers as a headline result or generalise them.

Artifacts: [report JSON](../reports/llm_live_eval_slice.json) · [rendered report](../reports/llm_live_eval_slice.md) · [per-item predictions](../reports/llm_live_eval_slice_predictions.jsonl) · [frozen slice manifest](../data/manifests/live_eval_slice.json). Result: **live run complete**, not a projection.

## What actually ran

| Item | Value |
|---|---|
| Model | `kimi-k2.6` via Kimi API (Moonshot AI), OpenAI-compatible Chat Completions |
| Endpoint | `https://api.moonshot.ai/v1/chat/completions` |
| Prompt version | `clauselab-llm-extractor-v1` |
| Decoding | thinking disabled; temperature 0.6; max output 1800 tokens; max 2 validation retries (3 attempts max per item) |
| Provider credential | existing user-level `KIMI_API_KEY`, read into the process environment; never printed, logged or committed |
| Selection | predeclared before the run: first five eval documents by document_id, plus the earliest later eval document with a gold warranty_duration positive — see manifest |
| Fresh calls | 60 items, 114 total attempts; 18 items ended as abstention after all attempts; 42 answered |
| Wall time | 2,233.8 s (37.3 min), including provider rate-limit waits (organisation RPM 429 responses) |
| Cache | local cache hits: 0 for this fresh run; prompt-prefix caching reflected in provider usage (1,824,512 cached input tokens) |
| Cost estimate | **USD 0.811539** at list rates: input cache-miss 0.95, cached input 0.16, output 4.00 per 1M tokens; derived from API usage, not a bill |
| Token usage | input 2,248,467; cached 1,824,512; output 29,215 |

Command (after setting `CLAUSELAB_LLM_MODEL=kimi-k2.6`, `CLAUSELAB_LLM_BASE_URL=https://api.moonshot.ai/v1`, `CLAUSELAB_LLM_THINKING=disabled`, `CLAUSELAB_LLM_TEMPERATURE=0.6`, `CLAUSELAB_LLM_MAX_OUTPUT_TOKENS=1800`, and providing the key through the supported env variable):

```powershell
python -m clauselab.live_eval --slice-manifest data/manifests/live_eval_slice.json --out-prefix reports/llm_live_eval_slice --input-usd-per-1m 0.95 --cached-input-usd-per-1m 0.16 --output-usd-per-1m 4.0
```

## Metrics: live LLM vs baseline on the same 60 items

| Metric | Live LLM | Baseline (same slice) |
|---|---:|---:|
| Gold positives | 30 | 30 |
| Gold negatives | 30 | 30 |
| Answered | 42 (70.0%) | 60 (100%) |
| Abstentions | 18 (30.0%) | 0 |
| Abstain on gold positive | 14 of 30 | 0 |
| Abstain on gold negative | 4 of 30 | 0 |
| TP | 13 | 24 |
| FP | 1 | 5 |
| FN | 3 | 6 |
| TN | 25 | 25 |
| Precision (answered) | 0.929 | 0.828 |
| Recall (answered) | 0.813 | 0.800 |
| F1 (answered) | 0.867 | 0.814 |
| False-positive rate | 3.8% | 16.7% |
| Evidence hit rate (all positive predictions) | 92.9% | 55.2% |
| Exact-boundary hit rate | 57.1% | 0.0% |
| Unsupported citation rate | 7.1% | 44.8% |
| Invalid citation rate (accepted submissions) | 0.0% | 0.0% |

Definitions are the same as in [evaluation.md](evaluation.md). **Abstentions are excluded from the answered precision/recall/F1 and reported separately.** To make the cost of that explicit: only 13 of 30 gold-positive items ended as accepted positive predictions (43.3%, derived from the counts); 14 gold positives and 4 gold negatives were abstentions. The baseline answered everything.

Macro numbers in the JSON are computed only over categories with a defined metric (for live F1: 7 categories; the two-field `defined_counts` says so). They are not directly comparable to the baseline's 10-category macro and are not the headline here. The micro row above has the same denominators for both systems only for items answered by live.

**The one false positive:** document `cuad_06394bd0cd5327dd` (ArcGroup Inc. sponsorship agreement), category **Exclusivity**, confidence 0.75. The model cited (a) a restriction on using the granted rights to promote other products and (b) a clause in which Club reserves the right to sell competing products. Its own rationale admits the second clause “confirms the non-exclusive nature,” yet it answered present. Both quotes were exact slices, so the validator correctly accepted the form of its evidence; the label is semantically wrong. This is a model error for a reviewer to reject, not a validator bug.

### Per category

| Category | Gold pos | Live TP | Live FP | Live FN | Live TN | Live abstain | Live F1 (answered) | Baseline F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Governing Law | 5 | 3 | 0 | 0 | 1 | 2 | 1.000 | 1.000 |
| Anti-Assignment | 5 | 2 | 0 | 0 | 1 | 3 | 1.000 | 0.889 |
| Change of Control | 1 | 0 | 0 | 0 | 4 | 2 | n/a | 0.667 |
| Exclusivity | 3 | 0 | 1 | 0 | 1 | 4 | n/a | 0.857 |
| Non-Compete | 3 | 1 | 0 | 0 | 2 | 3 | 1.000 | 0.750 |
| Cap on Liability | 5 | 2 | 0 | 2 | 1 | 1 | 0.667 | 0.750 |
| Termination for Convenience | 4 | 3 | 0 | 1 | 1 | 1 | 0.857 | 0.750 |
| Notice Period to Terminate Renewal | 2 | 0 | 0 | 0 | 4 | 2 | n/a | 1.000 |
| Most Favored Nation | 1 | 1 | 0 | 0 | 5 | 0 | 1.000 | n/a |
| Warranty Duration | 1 | 1 | 0 | 0 | 5 | 0 | 1.000 | n/a |

## What went wrong / how to read it

- **Abstention is the dominant story.** 18 of 60 items (30%) ended in an abstention after three attempts failed the strict JSON schema or exact-span validation. That includes 14 of 30 gold positives, so an answered-only F1 of 0.867 overstates how much of the gold set was correctly captured without human help. The honest picture is high precision on what it answered, plus a large abstention bucket that needs review.
- **Validation gate is doing real work.** In those 18 items the model repeatedly supplied a quote that did not equal `text[start:end]` (or a schema error such as rationale over 800 chars). We did not silently fix quotes. Validation feedback told it where the literal quote occurred; after two retries it still failed the gate. All 18 became abstain with empty evidence; none became a fake positive.
- **Evidence quality when it succeeds is clearer than the baseline.** On 14 positive predictions: evidence-hit 13/14 and exact-boundary 8/14 (57.1%) versus the keyword baseline's 0 exact hits. That is why the live path exists: a model that can copy exact spans can produce better-aligned evidence, but only if the validation gate is enforced.
- **Tiny denominator.** Per-class gold positives 1–5. Several classes had no answered positive (F1 n/a). Any apparent lead of live over baseline is not statistically meaningful here; the full 149-contract eval is the next experiment.
- **Latency includes waiting.** Mean 37.2 s per item, p95 62.6 s; this is wall time of the client call including 429 sleeps and retries, not model-only inference. The deterministic baseline was ~5.8 ms per item on this slice.
- **Provider variance/cost.** One run only; temperature 0.6 with thinking disabled; the model provider may change. The cost estimate assumes official list rates for `kimi-k2.6` (0.95 input miss, 0.16 cache hit, 4.00 output per 1M). The provider's actual invoice is authoritative.

## Not run / limits of this result

- Not the full 149-contract eval. No claim of generalisation, universal accuracy or legal correctness. Earlier failures with temperature=1/thinking on are logged in RUN_LOG; this result is from the final documented configuration only.
- No multiple seeds/repeats, no human evaluation of rationale quality.
- The fake LLM is not included here; it is a plumbing test and never reported as a model result.
- Research/portfolio demo; not legal advice.

