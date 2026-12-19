# API and persistence

Local base URL: `http://127.0.0.1:8000`. Interactive OpenAPI docs: `/docs`. Health: `GET /healthz` (also `/api/v1/health`). The API has no authentication: it is intended for a single local reviewer/demo, not a multi-user deployment.

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/healthz` | `{status:"ok", database:"ok"}` or 503 if SQLite is unavailable |
| GET | `/api/v1/categories` | The 10 frozen categories with CUAD label, definition and answer format |
| GET | `/api/v1/samples` | Two synthetic demo agreements plus one attributed short CUAD excerpt |
| POST | `/api/v1/reviews` | Create a review from pasted text or a CUAD `document_id`; run a predictor for the chosen categories |
| GET | `/api/v1/reviews?limit=&offset=` | Paginated newest-first review queue (limit 1–100, default 20; offset ≥ 0) |
| GET | `/api/v1/reviews/{id}` | Full review: contract text, candidates, evidence spans, latest decisions + complete decision history |
| POST | `/api/v1/reviews/{id}/decisions` | Append a confirm/reject decision with a required short reason; returns the updated review |

### Create a review

```http
POST /api/v1/reviews
Content-Type: application/json

{
  "text": "1. Governing Law. This Agreement is governed by the laws of New York...",
  "categories": ["governing_law", "anti_assignment"],
  "title": "My synthetic review",
  "predictor": "fake"
}
```

- Send **exactly one** of `text` (20–500,000 chars after trim) or `document_id` (the stable `cuad_...` id in `data/manifests/split_manifest.json`). Using a `document_id` requires local raw CUAD (`scripts/fetch_cuad.py`); otherwise 404 with an explanatory detail.
- `categories` optional: defaults to all 10; must be non-empty, known ids, max 10. Invalid input returns 422 with a Pydantic detail list.
- `predictor`: `fake` (default; offline deterministic stand-in), `baseline` (keyword baseline), or `live`. `live` requires configured provider env keys; otherwise 409 and a clear message. The UI only offers fake/baseline.
- Response 201 is the full `ReviewOut`: id, source (`text` / `cuad`), title, `created_at`, text hash/length, status (`new` / `in_review` / `reviewed`), candidates, decisions and disclaimer.
- A candidate contains `category_id`, `category_name`, `present`, `abstain`, `confidence`, `rationale`, `evidence` spans (`quote,start,end,confidence`), provider metadata, `latest_decision` and `decision_count`.

### Create a decision

```json
{"category_id": "governing_law", "decision": "confirm", "reason": "The sentence names New York law."}
```

- `decision` is exactly `confirm` or `reject`. `reason` is required (1–500 chars after trim).
- **Confirm** means the reviewer agrees with the candidate outcome; **reject** means disagreement. This applies to present, absent and abstain candidates alike.
- The server appends a new row; the previous decision is never deleted. `latest_decision` is the newest row for that category; `decision_count` is the history length. `candidate_snapshot` in the row captures present/abstain/confidence/evidence/metadata at the moment of review.
- Unknown review/category-candidate → 404; bad decision value or blank reason → 422.
- The status becomes `in_review` when some candidates have a decision and `reviewed` when every candidate has at least one.

## Persistence (SQLite via SQLAlchemy)

Default file: `data/clauselab.db` (gitignored; `CLAUSELAB_DB_PATH` overrides). Tables are created on startup with `Base.metadata.create_all`; there is no migration framework in v0.1. For a clean local reset, stop the server, delete that file and restart.

| Table | Important columns |
|---|---|
| `reviews` | id, document_id, title, source, text, text_sha256, text_length, predictor, created_at |
| `candidates` | id, review_id, category_id, present, abstain, confidence, rationale, metadata_json, created_at; unique (review_id, category_id) |
| `evidence_spans` | candidate_id, quote, start, end, confidence |
| `decisions` | id, review_id, category_id, decision, reason, candidate_snapshot (JSON), created_at |

Evidence spans are accepted only after the same exact-slice validation used by the evaluator. For the public-data demo, the full text is stored in the review row. Application logs contain IDs, SHA-256, lengths and timings only, not text (nor secrets). A request is logged with its `X-Request-ID`, method, path, status and duration.

## Request limits and examples

- Contract text ≤ 500,000 characters; ≤ 10 categories; reason ≤ 500 characters; `Content-Length` body ≤ 3 MB → otherwise 413.
- `X-Request-ID`: a supplied id matching `[A-Za-z0-9._-]{1,64}` is echoed; otherwise a generated id is returned on every response.
- Errors use FastAPI's `{"detail": ...}` shape. Unexpected errors return `{"detail":"Internal server error","request_id":...}` without echoing the body.

```powershell
$r = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/reviews -ContentType application/json -Body (@{
  text = "Governing Law. This Agreement is governed by the laws of the State of New York without regard to conflict of laws."
  categories = @("governing_law")
  predictor = "baseline"
} | ConvertTo-Json)
$r.candidates[0] | ConvertTo-Json -Depth 8
Invoke-RestMethod -Method Post -Uri ("http://127.0.0.1:8000/api/v1/reviews/" + $r.id + "/decisions") -ContentType application/json -Body (@{
  category_id = "governing_law"; decision = "confirm"; reason = "Explicit governing-law sentence."
} | ConvertTo-Json)
```

Tests: `tests/test_api.py` uses FastAPI TestClient + a temporary SQLite file; covers health, request IDs, categories/samples, create/get/list/pagination, decisions/history, validation errors, fake/live availability and the document_id lookup when raw data is present.
