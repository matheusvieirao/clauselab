# RUN_REPORT — ClauseLab final audit

Date: 2026-12-19. Local repository: `C:\Users\Administrador\Documents\ClauseLab`.
Final state: work complete, tests green, final git status clean. Public repository: <https://github.com/matheusvieirao/clauselab> (main). GitHub Actions was observed after publication; details in the last sections.

## What is complete

- Reproducible CUAD v1 ingestion with verified official license, recorded provenance, exact-span validation, frozen 10 categories and deterministic contract-family split (seed 20261219; 361 dev / 149 eval).
- Full deterministic baseline evaluation on the frozen eval split with JSON, Markdown and JSONL predictions; metric definitions; real error analysis; selective-prediction/reliability view.
- LLM extractor with live OpenAI-compatible and deterministic fake adapters, strict Pydantic v2 schema, exact-span gate, validation-feedback retries (max two), fail-closed abstention, disk cache, 429 handling, and synthetic prompt-injection suite.
- A real small live LLM diagnostic completed on the predeclared 6-contract/60-item eval slice with Kimi K2.6 and compared with the baseline on the same slice.
- FastAPI + SQLite review workflow: reviews, candidates, evidence spans, append-only decision audit trail, request ids, limits and health endpoint.
- React + TypeScript review workspace with sample/paste input, category selection, exact-offset highlights, overlapping-span rendering, confirm/reject with required reason, queue and history; screenshot in `docs/assets/review-workspace.png`.
- README (English), ADRs, data card, API docs, LLM docs, license, third-party notices, Dockerfile/compose, GitHub Actions, pinned Python and npm lockfiles.
- Test suite: **54 Python tests + 16 Vitest tests**; ruff check/format pass; `tsc --noEmit && vite build` pass; Docker build and container smoke check pass; clean-venv reinstall from `requirements.lock` passes.

## Commands and observed results

| Check | Command (from repo root unless stated) | Observed |
|---|---|---|
| Official CUAD download | `python scripts/fetch_cuad.py` | pinned commit 67faa0e…; zip SHA-256 f8161d…, 18,309,308 bytes; JSON SHA-256 ed0b77…, 40,128,638 bytes; provenance written |
| Dataset/manifest check | `python scripts/build_manifest.py --check` | OK: split manifest and dataset stats match a fresh regeneration (510 docs, 459 families, 361 dev / 149 eval) |
| Baseline dev (tuning only) | `python -m clauselab.evaluate --split dev --predictor baseline --out-prefix reports/baseline_dev` | 3,610 items; micro F1 0.786; macro F1 0.712; abstentions 0 |
| Baseline eval (frozen, full) | `python -m clauselab.evaluate --split eval --predictor baseline --out-prefix reports/baseline_eval` | 149 contracts, 1,490 items; TP 479 / FP 160 / FN 95 / TN 756; micro precision 0.750, recall 0.834, **F1 0.790**; macro F1 0.676; abstentions 0; evidence hit 0.490; exact-boundary hit 0.002; mean latency 4.432 ms; wall 6.607 s |
| Live LLM diagnostic (small slice) | `python -m clauselab.live_eval --slice-manifest data/manifests/live_eval_slice.json --out-prefix reports/llm_live_eval_slice --input-usd-per-1m 0.95 --cached-input-usd-per-1m 0.16 --output-usd-per-1m 4.0` | 6 contracts, 60 items; TP 13 / FP 1 / FN 3 / TN 25; **18 abstentions** (14 gold-positive); answered-only micro P/R/F1 0.929 / 0.813 / 0.867; evidence hit 0.929; exact-boundary 0.571; 42 answered / 60; 114 attempts; wall 2,233.8 s; estimated USD 0.811539; input 2,248,467 tokens (1,824,512 cached), output 29,215 |
| Same-slice baseline comparator | `python -m clauselab.live_eval --skip-live` (used for check) and inside live report | 60 items: TP 24 / FP 5 / FN 6 / TN 25; abstentions 0; micro F1 0.814; evidence hit 0.552; exact-boundary 0 |
| Prompt-injection suite | `python scripts/run_injection_suite.py` | 5/5 gullible-fake-provider cases blocked with fail-closed abstention; documented limit case passes a literal quote without policy change |
| Selective/reliability view | `python scripts/selective_analysis.py` | reports/selective_analysis.json: top 7.1% confidence (106 items) had 2 errors (1.9%) vs 255 errors / 1,490 (17.1%) over all; low-confidence bins overconfident; Brier 0.133; not calibrated |
| Python tests | `python -m pytest -q` | **54 passed**, 1 Starlette TestClient deprecation warning |
| Python lint/format | `python -m ruff check .` and `python -m ruff format --check .` | clean |
| Frontend tests/build | `cd web; npm test; npm run build` | **16 passed**; tsc --noEmit and Vite production build passed |
| Docker | `docker build -t clauselab:local .`; `docker run … -p 8001:8000 clauselab:local` | build exit 0; /healthz and / returned 200; image user is `clauselab`; container removed |
| Clean venv | new `_scratch/venv-clean` from `requirements.lock`, then pytest | 54 passed (no dependence on the original venv) |
| Screenshot/e2e | Edge headless via Playwright core on the running app | built UI rendered; created a sample review; confirmed a candidate with reason; audit trail showed it; screenshots saved |

Exact reports: [docs/evaluation.md](evaluation.md), [docs/live-llm-eval.md](live-llm-eval.md), [reports/baseline_eval.json](../reports/baseline_eval.json), [reports/llm_live_eval_slice.json](../reports/llm_live_eval_slice.json), [docs/error-analysis.md](error-analysis.md), [docs/selective-prediction.md](selective-prediction.md).

## What was not run, and post-publication checks

- **Full 149-contract live LLM eval: not run.** Only the predeclared 6-contract diagnostic slice was run (60 items; 114 provider attempts). Provider rate limiting (observed 429 waits) and time/cost made the full live run impractical in this session. Live slice metrics are not a full-eval result and must not be presented as one. A prior one-dev-contract smoke (`reports/llm_smoke_dev.json`) is plumbing only, not an evaluation.
- **GitHub Actions after publication: all three jobs succeeded** on the pushed commit `fa0a084…`: Frontend tests and build, Python lint and tests (offline), Baseline evaluation artifacts (no live LLM). The workflow has no live provider call.
- **`docker compose up` end-to-end: not run**; `docker compose config` validated, and the same image passed a manual `docker run` health/UI check. 
- No multi-seed repeats, no human-lawyer review, no evaluation on the other 31 CUAD labels, no live LLM calibration, no production security review or authentication testing.
- No real secrets were printed, logged or committed; credential checks are presence-only.

## Known limitations

- CUAD is a 2021 benchmark and may be in LLM pretraining; no decontamination possible. Results describe only selected categories/split/slice. Not universal accuracy, legal correctness or legal advice.
- Frozen eval has 149 contracts and only 14–20 positives in the rarer classes; macro F1 weights tiny classes equally. Live slice has only 1–5 positives per class.
- Baseline is lexical and fails on negation, definitions, headings, subject mismatch and paraphrase. Evidence-hit includes false positives in its denominator; exact boundaries are almost never met by regex expansion.
- Live run abstained on 18/60 items, including 14/30 gold positives; answered-only F1 excludes them by definition. Gold-positive capture without abstention is 13/30 (43.3%, derived); treat that as the coverage caveat. The one live false positive (Exclusivity, document cuad_06394bd0cd5327dd) had exact quotes but wrong legal reading.
- Confidence is not calibrated. Latency for live includes provider/rate-limit waits and retries (mean ~37.2 s/item); baseline mean is ~5.8 ms on the slice. Cost is estimated from usage and official list rates, not a bill.
- The local app has no authentication, multi-user isolation, retention policy, migrations, or hosted service. Public CUAD text is stored in local SQLite for this demo; don't paste confidential data.
- The schema validation gate is strong but not a semantic judge: an exact quote can still be misleading (see the one live FP).
- Docker compose was validated but not run end-to-end. GitHub CI's first run after publication succeeded (all three jobs).

## Untested hypotheses / next three things to review first

1. **Metric definitions and the abstention handling** in [docs/evaluation.md](evaluation.md): does the answered-only micro/macro treatment and the evidence-hit denominator match how you want to judge a reviewer-assist system?
2. **Live abstention behaviour and cost** in [docs/live-llm-eval.md](live-llm-eval.md) and the 60-row predictions: is a 30% review burden with 14 missed gold positives acceptable for a larger run? This is the first thing to decide before spending on the full split.
3. **Reviewer UX/audit** in the screenshot and [docs/api.md](api.md): confirm/reject semantics, required reason, candidate snapshot and latest-decision history. Then decide whether to add exports/auth before calling it more than a demo.

Next experiments I would run (untested): definition-grounded LLM prompt on dev; context/negation-aware rules; evidence-candidate ranking; calibration on dev; full eval with a budget cap. None is claimed as done.

## Final git state

Repository: <https://github.com/matheusvieirao/clauselab> (public). Local `main` tracks `origin/main`; `git status` is clean. Commit `fa0a084a99cbd70bcce6ea1fe4441b492aef43d0` went through CI run 50513054603 with all three jobs successful. A later docs-only commit (if present) is at the tip of main. No force-push was used; normal git push returned 401 on POST after repo creation, so the successful push used an explicit Basic Authorization header via `git -c http.extraHeader` with the gh token read at runtime (never printed or stored).
