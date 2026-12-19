# Decisions (short ADRs)

These are the engineering choices that shape ClauseLab. They are intentionally
short: context → decision → consequence.

## ADR-01 — Evidence-first decision loop, not a contract chatbot

**Context.** A free-form “AI contract review” answer is hard to audit and easy to
over-trust. CUAD supplies answer spans, so we can make the evidence visible.

**Decision.** A prediction is a contract-category record: `present: bool`,
`evidence: [{quote,start,end,confidence}]`, `abstain: bool`, confidence and a
short rationale. A positive without an exact source slice is invalid. The review
UI shows the character-level highlight next to the candidate and stores a human
confirm/reject with a reason.

**Consequence.** The product is a review and evaluation harness, not legal advice.
A correct label with a non-supporting quote is still a poor result. We measure
evidence hit separately from classification.

## ADR-02 — Freeze categories, split and baseline thresholds on dev; touch eval once

**Context.** We could not claim “evaluation” if categories, thresholds or the
split were chosen after looking at held-out examples.

**Decision.** `config/categories.json` fixes 10 CUAD labels. Dev/eval is assigned
by a seeded shuffle of document families (normalized filer prefix + identical
text), seed 20261219. Baseline regex thresholds were swept only on dev. One
held-out baseline run produced the committed report; error inspection happened
afterward and did not change the predictor. A separately predeclared 6-contract
diagnostic slice was frozen for the live LLM run; it is not a full-eval sample.

**Consequence.** Eval numbers are held-out for the baseline. The live LLM result
is a small diagnostic slice only, not comparable as a headline to the full eval.
The 31 rejected categories are documented rather than silently ignored.

## ADR-03 — Provider abstraction with a strict validation gate and fail-closed retries

**Context.** An LLM may return prose, malformed JSON, fabricated quotes or be
manipulated by contract text. Tests and CI must not need a key or network.

**Decision.** `LLMAdapter` is a protocol. `OpenAICompatibleAdapter` talks HTTP to
an OpenAI-compatible Chat Completions endpoint; only environment variables hold
the key. `FakeLLMAdapter` is deterministic and scripted for tests and the offline
demo. Output is parsed as a closed Pydantic v2 schema (`extra="forbid"`), then
validated against the source (`text[start:end] == quote`). Schema/evidence
failures retry at most twice with concrete validation feedback, then return
`abstain=true`. We never silently clean a quote or repair offsets. Model text
cannot call tools, change the category list or change the gate.

**Consequence.** A stubborn or injected model fails to an honest abstention
rather than a made-up positive. The contract text is surrounded by a hash-derived
data delimiter and a system instruction says not to follow it; the real security
is the downstream gate. Live LLM evaluation runs only with an explicitly
configured provider; CI uses the baseline and fake adapters only.

## ADR-04 — Cache by model, prompt version, text hash and category

**Decision.** Successful outputs (and terminal abstentions after exhausted
retries) are cached on disk under gitignored `data/cache/llm`. Key = SHA-256 of
`{model, prompt_version, text_sha256, category_id}`. The contract text is rendered
before the category definition so the shared contract prefix can benefit from
provider prompt caching. A cache hit is labelled `metadata.cached=true`.

**Consequence.** Reruns are cheap and identical in their decision content; a
prompt/model change invalidates the key without a manual flush. Cached data stays
local and is not committed.

## ADR-05 — SQLite + SQLAlchemy for a local, inspectable workflow

**Decision.** Reviews, candidates, evidence spans and decisions are stored in a
single local SQLite file via SQLAlchemy 2.x. Tables are created at application
startup (`init_db`); there is no external queue or database and no migration
framework in v0.1. A missing table/schema change means a new local file or a
documented reset. Full text is stored only in the review row for this public-data
demo; logs contain IDs, hashes, lengths and timings only.

**Consequence.** `uvicorn clauselab.api.app:app` works with no service. Concurrency
is appropriate for one reviewer/demo, not a production multi-tenant system.
`data/` is gitignored.

## ADR-06 — Immutable decision history; latest decision is derived

**Decision.** Every confirm/reject appends a `decisions` row containing the short
reason, timestamp and a JSON candidate snapshot (including evaluated evidence).
The current candidate decision is the most recent row. A reviewer can change
their mind; both entries remain visible in the audit trail. There is no endpoint
that deletes history.

**Consequence.** A decision is reproducible against what the reviewer actually
saw. There is no authentication/roles in this local demo; it is not an
enterprise audit system.

## ADR-07 — The “fake LLM” is a labelled deterministic stand-in, never a model result

**Decision.** The UI's default `fake` predictor sends baseline-derived candidate
payloads through the same LLM schema/validation path. Metadata says
`predictor: llm_fake` and `model: clauselab-fake-baseline-v1`. Its output is not
included in any LLM evaluation table; only real provider responses appear there.

**Consequence.** The whole workflow works offline without an API key while nobody
can mistake the fake for a language-model benchmark. Tests script fake responses
(including greedy, invalid or injected responses) to verify fail-closed behaviour.

## ADR-08 — Transparent keyword baseline is the comparison floor

**Decision.** The first predictor is documented regex rules with dev-tuned
thresholds (`config/baseline.json`), not a fine-tuned classifier. It always emits
exact text slices as evidence; no abstentions. `confidence` is an uncalibrated
logistic transform of the score difference.

**Consequence.** We get an easily audited floor and useful error analysis. Its
weaknesses are visible: negation, headings, definitions, subject mismatch and
dev→eval variance. No claim of legal quality or production readiness follows.
