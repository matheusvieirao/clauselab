# RUN_LOG — ClauseLab autonomous build

Chronological evidence for the build. Times are UTC unless noted. Exact commands are shown
so metrics in the docs can be traced to an output. No secrets, API keys or contract text
are recorded here.

Environment: Windows; Python 3.12.10; Node 26.15.1; npm 11.21.3; GitHub CLI authenticated
as `matheusvieirao`; Docker CLI 29.10.2 available. `uv` was not installed, so a project-local
`.venv` plus pip/pip-compile was used, and npm for the frontend. No global packages were installed.

## 2026-12-19 — Scaffold and CUAD ingestion

- Created `C:\Users\Administrador\Documents\ClauseLab` and initialized a new Git repository on `main`. No changes were made to the Obsidian vault or any other project during this build.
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
