# RUN_LOG — ClauseLab autonomous build

Chronological evidence for the build. Times are UTC unless noted. Exact commands are shown
so metrics in the docs can be traced to an output. No secrets, API keys or contract text
are recorded here.

Environment: Windows; Python 3.12.10; Node 26.15.1; npm 11.21.3; GitHub CLI authenticated
as `matheusvieirao`; Docker CLI 29.10.2 available. `uv` was not installed, so a project-local
`.venv` plus pip/pip-compile was used, and npm for the frontend. No global packages were installed.

## 2026-12-19 — Scaffold and CUAD ingestion

- Created `C:\Users\Administrador\Documents\ClauseLab` and initialized a new Git repository on `main`. No changes were made to the vault or any other project during this build.
- Created project-local `.venv`, installed FastAPI/Pydantic/SQLAlchemy/httpx/uvicorn/pytest/ruff/pip-tools and generated `requirements.lock` with `python -m piptools compile --extra dev --strip-extras --output-file requirements.lock pyproject.toml`.
- Inspected the official repository `The-Atticus-Project/cuad`: default branch commit `67faa0e6023b04fcaae6cc09497ab00e5d63a2a2`; root has `data.zip`, `category_descriptions.csv`, `readme.md`, no license file at root. The official legal page `https://www.atticusprojectai.org/legal/` and dataset page both show CUAD → CC BY 4.0 (link https://creativecommons.org/licenses/by/4.0/), checked 2026-12-19.
- Downloaded the pinned official `data.zip` and verified SHA-256 `f8161d18bea4e9c05e78fa6dda61c19c846fb8087ea969c172753bc2f45b999a`, 18,309,308 bytes; `CUADv1.json` SHA-256 `ed0b77d85bdf4014d7495800e8e4a70565b48ee6f8a2e5dca9cf8655dbf10eae`, 40,128,638 bytes. Raw files live in gitignored `data/raw/`; provenance is committed in `data/manifests/cuad_provenance.json`.

```powershell
.\.venv\Scripts\python.exe scripts/fetch_cuad.py
.\.venv\Scripts\python.exe scripts\build_manifest.py
.\.venv\Scripts\python.exe scripts\build_manifest.py --check
.\.venv\Scripts\python.exe -m pytest tests\test_dataset_and_validation.py -q
```

Observed: `scripts/fetch_cuad.py` reported retrieval at 2026-12-19T15:39:03Z and both checksums above. `build_manifest.py` reported 510 documents, 459 families, 361 dev / 149 eval documents, 322 dev / 137 eval families; eval positives per category: governing_law 134, anti_assignment 113, change_of_control 33, exclusivity 57, non_compete 36, cap_on_liability 83, termination_for_convenience 53, notice_period_to_terminate_renewal 31, most_favored_nation 14, warranty_duration 20. `--check` printed `OK: split manifest and dataset stats match a fresh regeneration`. Tests: **13 passed**. ruff check and format check: clean after autoformat.

- Real schema verified from raw: top-level `version` = `aok_v1.0`, `data` = 510 documents; each has exactly one paragraph and 41 qas; 20,910 QA pairs; 14,208 `is_impossible=true`; 6,702 with answers; 13,823 answer spans; **0** spans where `text[answer_start:answer_start+len(text)] != text`. Contract text length 645–338,211 characters; total 26,807,133. Details in `docs/data.md` and `data/manifests/dataset_stats.json`.
- Frozen ten categories in `config/categories.json` with their exact CUAD qa-id suffix (`Change Of Control`, `Termination For Convenience`, etc.); reasons for all 41 labels are in `docs/data.md` and `dataset_stats.json`.
- Wrote `docs/data.md` (data card), `THIRD_PARTY_NOTICES.md`, MIT `LICENSE`, `.env.example`, `.gitignore`, `pyproject.toml`, `requirements.lock` and unit tests for conversion, family-level split, and exact-span validation.

## 2026-12-19 — Deterministic baseline and frozen eval

- Implemented `clauselab/baseline.py` (keyword/regex baseline), `clauselab/metrics.py` and `clauselab/evaluate.py`; added Pydantic prediction/evidence models and fail-closed validation. `config/baseline.json` contains the frozen patterns and thresholds.
- Tuning used the **dev** split only: regex candidates were inspected from dev positives/errors, then thresholds were chosen by an exhaustive threshold sweep (maximise dev F1). No eval examples were used to select categories, patterns or thresholds.
- Ran `python -m clauselab.evaluate --split dev --predictor baseline --out-prefix reports/baseline_dev`: 361 contracts, 3,610 items; micro F1 0.7858, macro F1 0.7115, precision 0.7580, recall 0.8157, abstentions 0. These are tuning-context numbers, not held-out results.
- After freezing `config/baseline.json`, ran the single held-out baseline run: `python -m clauselab.evaluate --split eval --predictor baseline --out-prefix reports/baseline_eval`: 149 contracts, 1,490 items; TP 479, FP 160, FN 95, TN 756; micro precision 0.7496, recall 0.8345, F1 0.7898; macro F1 0.6762; abstentions 0; validation rejections 0; evidence-hit rate 0.4898 (313/639); exact-boundary hit rate 0.0016 (1/639); unsupported citation rate 0.5102; latency mean 4.432 ms, p95 14.013 ms; wall time 6.607 s. Per-category table and definitions: `docs/evaluation.md`; raw artifacts: `reports/baseline_eval.json`, `reports/baseline_eval.md`, `reports/baseline_eval_predictions.jsonl`.
- Wrote `docs/evaluation.md` (metric definitions, protocol, counts, live-LLM-not-run status) and `docs/error-analysis.md` (12 representative eval rows with literal gold/predicted text and next hypotheses). Reviewed post-eval only for analysis; did not change thresholds after seeing eval. The dev→eval drop for most_favored_nation (dev F1 0.593 → eval F1 0.095; 1 TP / 6 FP / 13 FN) is reported rather than hidden.
- Unit tests after this slice: 21 passed. ruff check and format check pass. Baseline config is committed before the eval report files.

## 2026-12-19 — LLM extractor, provider validation and injection suite

- Implemented `clauselab/prompts.py` (versioned, text-first prompt with a hash-derived data delimiter), `clauselab/llm.py` (protocol, OpenAI-compatible live client, deterministic fake, strict Pydantic payload, exact-span validation gate, max 2 validation-feedback retries then abstain, disk cache by model/prompt_version/text_sha256/category_id, 429 wait/retry, usage/cost metadata), and detailed `explain_validation_errors` feedback (shows where a literal quote exists without repairing it). Added tests in `tests/test_llm_and_prompt_injection.py`; all Python tests now 54 passed.
- Provider discovery (no secret value printed or written): the user-level environment had a `KIMI_API_KEY`; with it, `GET https://api.moonshot.ai/v1/models` returned the available models. Full process environment did not include that user-level variable, so later runs read it into the process env only. No paid resource/account was created.
- Early live smoke attempts revealed provider constraints: `kimi-k2.6` requires temperature 1 with thinking enabled (or 0.6 with thinking disabled), and thinking can consume the output budget leaving empty content. Final live configuration used `kimi-k2.6`, base `https://api.moonshot.ai/v1`, thinking disabled, temperature 0.6, max_output_tokens 1800, with prompt ordering that shares the contract prefix across categories (observed cached prompt tokens).
- A dev smoke of one contract × 10 categories succeeded after the fixes (10/10 matching gold on that dev document; stored in `reports/llm_smoke_dev.json`). It is plumbing evidence only, not an evaluation. A sequence of 429 responses from the provider rate limit was handled by waiting and retrying the same attempt; this is logged in the run transcript and handled in code with tests.
- Synthetic prompt-injection suite: 5 gullible-fake-provider cases, 5/5 blocked with fail-closed abstention; a valid literal quote of an injection sentence remains accepted (documented limit). Report: `reports/prompt_injection_suite.json`; command: `python scripts/run_injection_suite.py`.

## 2026-12-19 — API, frontend, delivery artifacts

- Implemented FastAPI app + SQLAlchemy SQLite tables for reviews/candidates/evidence/decisions; request IDs, limit checks, health endpoint, categories/samples endpoints, review create/get/list, decision append with candidate snapshot and history. Tests: `tests/test_api.py` (10 tests with TestClient/temp SQLite) passed.
- Implemented Vite + React + TypeScript workspace in `web/` with sample picker, category checkboxes, predictor select, candidate cards, exact-offset highlights (overlap-aware), decision form with required reason, queue and audit trail, skip link and focus handling. Vitest + Testing Library: **16 passed**; `npm run build` (tsc noEmit + Vite build) passed. Added screenshot files under `docs/assets/` captured with Edge headless from the running local app after creating and confirming a candidate decision.
- Added `.github/workflows/ci.yml` (3 jobs: Python lint/offline tests, frontend tests/build, baseline report with CUAD fetch and artifact upload; no live provider in CI), `Dockerfile` (Node build stage, Python runtime, non-root user), `.dockerignore`, `docker-compose.yml`.
- `docker build -t clauselab:local .` succeeded (exit 0); `docker run` on port 8001 returned HTTP 200 for `/healthz` and `/` and ran as user `clauselab`; container stopped/removed after the check. Docker daemon version 29.10.2 was available.
- Added `docs/api.md`, `docs/DECISIONS.md`, `docs/llm.md`, `docs/selective-prediction.md`, `reports/selective_analysis.json` (coverage & reliability diagnostics of baseline; exploratory), README final draft. `scripts/selective_analysis.py` reproduces the selective view. Python tests/lint use a fresh `_scratch/venv-clean` created from `requirements.lock` and passed 54 tests (one Starlette TestClient deprecation warning only). `ruff check` and format pass; workflow YAML parsed with PyYAML (jobs: python, web, evaluation).
- Secret audit over tracked files: no real key value in any tracked file (compared directly to the env value without printing it); 0 private-key/OpenAI-like/GitHub-token/AWS-key regex hits; one benign test placeholder `api_key="dummy-not-a-real-key"` matched a permissive pattern. `git grep` for forbidden employer terms will be rechecked after final edits.

## 2026-12-19 — Live LLM diagnostic completed (all 6 contracts)

- Ran `python -m clauselab.live_eval --slice-manifest data/manifests/live_eval_slice.json --out-prefix reports/llm_live_eval_slice --input-usd-per-1m 0.95 --cached-input-usd-per-1m 0.16 --output-usd-per-1m 4.0 --max-cost-usd 4.0` against Kimi K2.6. It completed 6/6 contracts / 60 items in 2,233.8 s (including provider 429 waits) using 60 items / 114 attempts; no local cache hits on this fresh run. Usage: input 2,248,467 tokens (1,824,512 cached), output 29,215; estimated USD 0.811539 at the rates above (not an invoice).
- Live observed: TP 13, FP 1, FN 3, TN 25, answered 42/60, **abstentions 18/60 (14 gold-positive, 4 gold-negative)**. Answered-only micro precision 0.9286, recall 0.8125, F1 0.8667; evidence hit 0.9286 (13/14 positive predictions), exact boundary 0.5714 (8/14), unsupported 0.0714. Baseline on the same slice: TP 24, FP 5, FN 6, TN 25, abstentions 0, micro F1 0.8136, evidence hit 0.5517, exact boundary 0. Both were measured on the same predeclared 60-item slice. The live abstentions include 14 of 30 gold positives, so gold-positive capture without human help is only 13/30 (43.3%); we do not claim live superiority from this tiny diagnostic slice.
- Components: the 18 abstentions were all caused by exhausted JSON-schema or exact-evidence validation retries (18 rows with validation failures; 0 accepted invalid submissions by construction). The one live false positive is Exclusivity on document `cuad_06394bd0cd5327dd` (ArcGroup sponsorship agreement), confidence 0.75: the quotes were exact but the clause reasoning contradicts the CUAD gold absent label. This is model error, not a validator bug.
- Wrote `docs/live-llm-eval.md` and replaced the obsolete 'not run' section in `docs/evaluation.md` with the diagnostic results. Updated README/doc links. Temporary prefix-2 intermediate reports from the still-running run were deleted after the full slice completed (never committed).

## 2026-12-19 — GitHub publication and CI

- Verified the personal GitHub auth account `matheusvieirao` (scopes include repo/workflow) and created **https://github.com/matheusvieirao/clauselab** as a public repository. `gh repo create --source . --remote origin --push` created the repo but its push returned HTTP 401; two subsequent normal `git push` attempts also failed at the POST git-receive-pack with 401 (ls-remote and an unauthenticated probe still worked; a probe with Basic auth returned 200).
- Resolved without exposing the token: the token was read at runtime from `gh auth token` into a PowerShell variable, encoded as Basic auth, and passed only via a temporary `git -c http.extraHeader=... push -u origin main` invocation. Push succeeded (`fa0a084a99cbd70bcce6ea1fe4441b492aef43d0 refs/heads/main`), `main` now tracks `origin/main`, remote is `https://github.com/matheusvieirao/clauselab.git`; `git status` clean. No force-push. No token value appears in repo, notes or logs.
- GitHub Actions run **50513054603** on commit fa0a084 completed **success**: Frontend tests and build; Python lint and tests (offline); Baseline evaluation artifacts (no live LLM) all success. These are the first observed GitHub CI results; final docs follow-up note goes through the same workflow.

## 2026-12-19 — Evidence-docket visual identity (owner-approved)

- The owner found the Citewise and ClauseLab interfaces too similar (warm cream background, green accents, serif display headings, rounded editorial cards) and approved differentiating ClauseLab.
- Replaced `web/src/styles.css` with a new dark "evidence docket" theme: graphite/blue-black grid, technical sans display stack, amber signal accents, hard-edged ledger panels, monospaced contract excerpts and numbered evidence markers. Component markup, routes, labels and behavior are unchanged; added `theme-color` and `web/public/favicon.svg`, and a short identity note in README.
- Recaptured `docs/assets/review-workspace.png` at **1500×3969** (Playwright + Edge, clean temporary SQLite DB, one synthetic review) and `docs/assets/review-workspace-decided.png` at **1500×4034**. The decided screenshot is not used in the Upwork portfolio because it exceeds Upwork's 4000 px limit.
- Checks after the change: `npm test` → **16 Vitest passed**; `npm run build` → `tsc --noEmit` and Vite production build passed. Python code was not changed.
