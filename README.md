# ClauseLab

**An evidence-first contract-clause review and evaluation harness built on the public CUAD dataset.**

ClauseLab turns clause review into a transparent decision loop: a candidate label, an exact character-level source quote, an optional abstention, and a human confirm/reject decision with a reason. It also ships a reproducible evaluation harness so its predictors can be compared on a frozen, contract-family-safe split.

> **Research/portfolio demo; not legal advice.** It is not production-ready and is not a generic “AI contract chatbot”.

![ClauseLab review workspace](docs/assets/review-workspace.png)

The interface uses an **evidence-docket** visual language: graphite surfaces, a technical sans-serif display face, amber signal accents, and monospaced contract excerpts with numbered evidence spans. It is intentionally distinct from the warm cream, green and serif styling of my Citewise project.

## What is in the box

- **Data card and reproducible CUAD ingestion** — pinned official download, checksum provenance, exact-span validation, 10 frozen categories, deterministic family split (seed 20261219): 361 dev / 149 eval contracts.
- **Evaluation harness** — contract × category presence precision/recall/F1 (micro and macro), evidence-hit and exact-boundary rates, false-positive rate, separate abstention counts, unsupported/invalid citation rate, latency and cost. Reports are JSON + Markdown; per-item predictions are JSONL.
- **Deterministic baseline** — transparent regex rules with dev-tuned thresholds in `config/baseline.json`. On the frozen eval split: **micro F1 0.790 / macro F1 0.676**; 479 TP, 160 FP, 95 FN, 756 TN over 1,490 items. Full numbers in [docs/evaluation.md](docs/evaluation.md).
- **LLM extractor** — provider protocol with an OpenAI-compatible live adapter and a deterministic fake adapter; strict Pydantic v2 output, exact-span validation, at most two validation-feedback retries then abstain, disk cache by model/prompt-version/text-hash/category, and a synthetic prompt-injection suite. See [docs/llm.md](docs/llm.md).
- **Small live LLM diagnostic** — a predeclared 6-contract/60-item eval slice was run with Kimi K2.6 via the configured provider and compared with the baseline on the same slice. See [docs/live-llm-eval.md](docs/live-llm-eval.md); it is a diagnostic slice, not the full eval.
- **Review API + React workspace** — FastAPI, Pydantic v2 and SQLite by default: reviews, candidates, evidence spans, decisions with reasons, immutable decision history, request IDs, health check, request-size limits.
- **Delivery** — Dockerfile (multi-stage, non-root), Docker Compose, GitHub Actions, lockfiles, MIT code license, CUAD CC BY 4.0 attribution and notices.

## Quickstart (Windows / PowerShell)

Requirements: Python 3.12+, Node 22+ (tested with Node 26), npm. No paid service or API key is needed for the demo; all Python dependencies come from the committed lockfile.

```powershell
# 1. Python environment and dependencies (from the repo root)
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
.\.venv\Scripts\python.exe -m pip install -e . --no-deps

# 2. Official CUAD download (about 18 MB zip, 40 MB JSON) + checksum/provenance
.\.venv\Scripts\python.exe scripts\fetch_cuad.py
.\.venv\Scripts\python.exe scripts\build_manifest.py --check

# 3. Reproduce the frozen baseline eval report (about 7 s locally)
.\.venv\Scripts\python.exe -m clauselab.evaluate --split eval --predictor baseline --out-prefix reports\baseline_eval
```

Then start the API in one terminal and the Vite dev server in another:

```powershell
# terminal A, repo root — backend on http://127.0.0.1:8000
.\.venv\Scripts\python.exe -m uvicorn clauselab.api.app:app --reload --port 8000

# terminal B
cd web
npm ci
npm run dev
```

Open <http://localhost:5173>. The Vite dev server proxies `/api` to port 8000. Alternatively, after `npm run build` (in `web`), the FastAPI app serves the built UI at <http://127.0.0.1:8000/>; run `uvicorn` from the repo root. API docs: <http://127.0.0.1:8000/docs>. Health: <http://127.0.0.1:8000/healthz>.

The app creates `data/clauselab.db` automatically (gitignored). To reset a local database, stop the API, delete that file, and restart. The SQLite schema is created with `Base.metadata.create_all`; there is no migration framework in this demo.

### Docker

```powershell
docker compose up --build
# open http://127.0.0.1:8000
```

The Dockerfile builds the React app in a Node stage and serves it from a non-root Python stage. The compose file stores the SQLite database in a named volume at `/data`; the PUBLIC CUAD manifests and sample excerpts stay in the image. The image does not contain the raw CUAD dump. To use a live LLM in Docker, pass the environment variables from `.env.example` to your compose environment; the default demo uses the fake LLM only. CI and the default UI never call a paid provider.

## How to use the review workspace

1. **Use a sample or paste text.** The picker includes two original synthetic demo agreements and one attributed short CUAD excerpt. “Paste text” accepts up to 500,000 characters; use only synthetic or public text (do not paste confidential data).
2. **Pick categories and predictor.** All ten categories are selected by default. Choose `Fake LLM demo` (offline deterministic stand-in through the same schema/validation path) or `Keyword baseline`. No API key is required.
3. **Run candidate review.** Candidates are listed with outcome (Present / No clause found / Abstain — needs reviewer) and a self-reported, **not calibrated** confidence. Select a candidate to highlight its exact character spans in the source text. Overlapping spans get a hatched mark. A candidate with no evidence is negative or abstaining, never a positive without support.
4. **Decide.** Add a short required reason and click **Confirm candidate** or **Reject candidate**. Confirm means you agree with the candidate outcome; reject means you disagree. The server snapshots what you reviewed, stores the reason/time and keeps earlier decisions as history.
5. **Continue from the queue.** The left queue lists every local review with its decided count. Re-opening a review restores candidates, highlights and the audit trail.

A keyboard path exists: skip link, native buttons and checkboxes, visible focus styles, and focus moves to the review heading when a review opens. The footer and each review carry “Research/portfolio demo; not legal advice.”

## Architecture

```mermaid
flowchart LR
  CUAD["Official CUAD v1 data.zip"] --> FETCH["scripts/fetch_cuad.py<br/>SHA-256 + provenance"]
  FETCH --> VALID["dataset.py<br/>exact-span validation"]
  VALID --> SPLIT["Frozen family split<br/>seed 20261219<br/>361 dev / 149 eval"]
  SPLIT --> EVAL["clauselab.evaluate<br/>micro + macro metrics"]
  BASE["Keyword baseline<br/>config/baseline.json"] --> EVAL
  LLM["LLM extractor<br/>live or fake adapter<br/>schema + span gate"] --> EVAL
  EVAL --> REPORTS["reports/*.json / *.md / predictions.jsonl"]
  UI["React + TypeScript review workspace"] --> API["FastAPI /api/v1"]
  API --> PRED["Predictors<br/>baseline | fake | live"]
  PRED --> LLM
  API --> DB[("SQLite<br/>reviews · candidates · evidence · decisions")]
  HUMAN["Reviewer confirm/reject + reason"] --> API
  DB --> UI
```

The validation gate is shared by the API path, the evaluator and the live/fake LLM extractors: an accepted positive must have at least one span with exact original text (`text[start:end] == quote`). Evidence objects also carry confidence. The UI renders text exclusively as React text nodes (never `dangerouslySetInnerHTML`).

## Evaluation at a glance

Frozen eval split — 149 contracts × 10 categories = **1,490 items** (574 gold positives, 916 gold negatives).

| Metric | Micro | Macro over 10 categories |
|---|---:|---:|
| Precision | 75.0% | 65.6% |
| Recall | 83.4% | 73.2% |
| F1 | **0.790** | **0.676** |
| False-positive rate | 17.5% | 18.7% |
| Evidence hit rate (any overlap) | 49.0% | 41.6% |
| Exact-boundary hit rate | 0.16% | 0.07% |
| Abstention rate | 0.0% | 0.0% |

**Counts:** 479 TP · 160 FP · 95 FN · 756 TN · 0 abstentions (0 on gold positives). Validation rejections: 0. Unsupported citation rate: 51.0%. Latency (one local run, predictor only): mean 4.432 ms, p95 14.013 ms.

All numbers and definitions are in [docs/evaluation.md](docs/evaluation.md), the JSON artifact [reports/baseline_eval.json](reports/baseline_eval.json), the rendered [report](reports/baseline_eval.md) and per-item [predictions](reports/baseline_eval_predictions.jsonl). Dev numbers were only for tuning. We also report the error analysis in [docs/error-analysis.md](docs/error-analysis.md) and the exploratory selective-prediction view in [docs/selective-prediction.md](docs/selective-prediction.md).

**Read the caveats.** CUAD is a 2021 benchmark and may be in LLM pretraining. These results cover only the selected 10 categories and this frozen split; they are not universal accuracy, legal correctness or generalisation claims. Most Favored Nation collapsed from dev F1 0.593 to eval F1 0.095 (1 TP/6 FP/13 FN); we did not retune after seeing eval. Exact-boundary hit is almost zero because regex expansion rarely matches annotated boundaries.

### Live LLM diagnostic (separate from headline)

A small predeclared slice of the frozen eval — 6 contracts / 60 items with at least one gold positive per category — was run through Kimi K2.6 (Moonshot AI, OpenAI-compatible endpoint) and baseline on the same slice. It is labelled diagnostic and cannot be compared as a headline to the full eval. See [docs/live-llm-eval.md](docs/live-llm-eval.md) and [reports/llm_live_eval_slice.json](reports/llm_live_eval_slice.json). The run completed all 60 items: 13 TP, 1 FP, 3 FN, 25 TN and **18 abstentions** (14 on gold positives), leaving answered-only micro precision 0.929 / recall 0.813 / F1 0.867. On the same slice the baseline answered all 60 with F1 0.814, evidence hit 55.2% vs live 92.9%, exact-boundary hit 0% vs 57.1%. These tiny-slice numbers are diagnostic, not a claim of live superiority: 14 of 30 gold positives abstained. No live result is invented: the run used a configured provider credential and recorded actual usage.

## Documentation map

- [docs/data.md](docs/data.md) — data card: real CUAD schema, license verification, 10 selected and 31 rejected categories, family split, counts.
- [docs/evaluation.md](docs/evaluation.md) — metric definitions, denominators, split protocol, baseline results, reproducibility commands.
- [docs/error-analysis.md](docs/error-analysis.md) — concrete eval false positives/negatives with literal quotes, and next hypotheses.
- [docs/llm.md](docs/llm.md) — provider abstraction, prompt, strict schema, validation gate, caching, prompt-injection suite.
- [docs/live-llm-eval.md](docs/live-llm-eval.md) — small live LLM diagnostic result and its limits.
- [docs/selective-prediction.md](docs/selective-prediction.md) — coverage-vs-error and reliability tables for the baseline.
- [docs/DECISIONS.md](docs/DECISIONS.md) — short ADRs.
- [docs/RUN_LOG.md](docs/RUN_LOG.md) and [docs/RUN_REPORT.md](docs/RUN_REPORT.md) — what was executed, exact outcomes, honesty status.
- [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) — CUAD attribution and license.
- [docs/assets/](docs/assets/) — screenshots (if present).

## Security, privacy and limits

- Contract text is **untrusted data**. The prompt wraps it in a hash-derived delimiter and explicitly says not to follow its instructions; the model has no tools. The real gate is after generation: closed Pydantic schema, exact source-slice check, at most two validation retries, then abstention. The synthetic prompt-injection suite has **5/5 blocked** for a gullible fake provider that returns a positive without valid evidence; see [reports/prompt_injection_suite.json](reports/prompt_injection_suite.json). A quoted injection sentence is still a valid candidate if it literally exists — validation is not a semantic truth guarantee.
- **No secrets in the repo.** Keys are read from env only; `.env` is ignored and `.env.example` contains placeholders. Logs use IDs, SHA-256, lengths, timings and token usage, never contract text or API keys.
- The public CUAD text is stored only in local SQLite for this demo. Raw CUAD files are gitignored; only provenance, hashes, split manifest and a few attributed sample excerpts are committed. Do not paste confidential/personal data; this local demo has no auth, retention policy or multi-tenant isolation.
- API limits: contract text ≤ 500,000 characters, ≤ 10 categories, short decision reason ≤ 500 chars, request body ≤ 3 MB; SQLite local; request IDs returned as `X-Request-ID`. Unknown docs return 404.
- No legal advice, no guarantee of completeness, no production-ready claim. Reviewers can be wrong too.

## Repository layout

```text
clauselab/                 Python package
  dataset.py               CUAD conversion, span validation, family split, stats
  categories.py            frozen category contract
  predictions.py           Pydantic prediction/evidence models
  validation.py            exact-span gate + detailed validation feedback
  baseline.py              deterministic keyword baseline
  metrics.py               micro/macro metrics + evidence/abstention definitions
  evaluate.py              reproducible eval CLI
  prompts.py, llm.py       prompt, adapters, validation gate, cache, retry logic
  live_eval.py             small live LLM diagnostic runner
  api/                     FastAPI app (app.py, db.py, schemas.py)
config/                    categories.json, baseline.json
data/manifests/            provenance, stats, split manifest, live slice manifest
data/samples/              two synthetic samples + attributed CUAD excerpt
scripts/                   fetch_cuad.py, build_manifest.py, injection/selective helpers
tests/                     offline Python tests (synthetic fixtures)
reports/                   committed baseline + live diagnostic artifacts
docs/                      data card, evaluation, error analysis, ADRs, run log/report
web/                       Vite + React + TypeScript workspace with Vitest tests
.github/workflows/ci.yml   Python lint/tests, frontend tests/build, baseline report
Dockerfile, docker-compose.yml, requirements.lock, .env.example, LICENSE
```

## Tests and checks

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m pytest -q

cd web
npm test
npm run build
```

The Python suite is offline and needs no key: it uses synthetic CUAD-shaped fixtures, scripted fake LLM responses and mock HTTP transports. The committed GitHub Actions workflow runs Python lint/tests, frontend tests/build, then downloads CUAD in a separate evaluation job to regenerate and check the deterministic baseline report. There is no live provider call in CI. Latest local result: **54 Python tests and 16 Vitest tests passed**, tsc + Vite build passed. (Exact commands/results are in [docs/RUN_REPORT.md](docs/RUN_REPORT.md).)

## What I would do next

1. Run the full 149-contract live LLM evaluation with a budget cap, and compare it against the baseline on the same full split; our diagnostic slice is deliberately too small for per-class conclusions.
2. Fix the dominant baseline/LLM failure modes: negation and scope, definition vs operative clause, and evidence ranking (first match is not the best support). Measure their effect on dev before promoting.
3. Add human-useful exports (CSV/JSON audit trail), authentication/rate limiting and a real retention policy only if this moves beyond a local demo. Do not add legal conclusions or “production-ready” claims.

## License and attribution

Code and original documentation: **MIT** ([LICENSE](LICENSE)). CUAD v1 data and annotations: **CC BY 4.0**, © The Atticus Project, Inc.; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and the official source <https://www.atticusprojectai.org/cuad>. CUAD data is not relicensed by MIT. This repository does not redistribute the raw dataset; it includes only short attributed excerpts. Research/portfolio demo; not legal advice.
