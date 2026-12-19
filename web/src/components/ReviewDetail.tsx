import { useEffect, useRef, useState } from "react";
import type { DecisionValue, Review } from "../types";
import { CandidateCard, outcomeLabel } from "./CandidateCard";
import { HighlightedText } from "./HighlightedText";

const PREDICTOR_LABEL: Record<string, string> = {
  fake: "Fake LLM demo (offline)",
  baseline: "Keyword baseline",
  live: "Live LLM",
};

const STATUS_LABEL: Record<string, string> = {
  new: "New",
  in_review: "In review",
  reviewed: "Reviewed",
};

function decisionSnapshotLabel(snapshot: Record<string, unknown>): string {
  if (snapshot.abstain) return "Abstain";
  return snapshot.present ? "Present" : "No clause found";
}

export interface ReviewDetailProps {
  review: Review;
  busy: boolean;
  onDecide: (categoryId: string, decision: DecisionValue, reason: string) => Promise<void>;
}

export function ReviewDetail({ review, busy, onDecide }: ReviewDetailProps) {
  const headingRef = useRef<HTMLHeadingElement>(null);
  const initialCategory =
    review.candidates.find((candidate) => candidate.latest_decision === null)?.category_id ??
    review.candidates[0]?.category_id ??
    "";
  const [activeCategoryId, setActiveCategoryId] = useState(initialCategory);
  const [reason, setReason] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState("");

  useEffect(() => {
    headingRef.current?.focus();
  }, [review.id]);

  useEffect(() => {
    setReason("");
    setFormError(null);
    setStatusMessage("");
  }, [activeCategoryId]);

  const activeCandidate = review.candidates.find((candidate) => candidate.category_id === activeCategoryId) ?? review.candidates[0] ?? null;
  const decidedCategories = new Set(review.decisions.map((decision) => decision.category_id));
  const remaining = review.candidates.filter((candidate) => !decidedCategories.has(candidate.category_id)).length;
  const categoryNames = Object.fromEntries(review.candidates.map((candidate) => [candidate.category_id, candidate.category_name]));

  async function submitDecision(decision: DecisionValue) {
    if (!activeCandidate) return;
    const trimmed = reason.trim();
    if (!trimmed) {
      setFormError("Please add a short reason (required).");
      return;
    }
    setFormError(null);
    setStatusMessage("");
    try {
      await onDecide(activeCandidate.category_id, decision, trimmed);
      setReason("");
      setStatusMessage("Decision recorded. The audit trail now shows your reason.");
    } catch (error) {
      setFormError(error instanceof Error ? error.message : "Could not record the decision.");
    }
  }

  return (
    <section className="review-detail card" aria-labelledby="review-title">
      <header className="review-head">
        <div>
          <p className="eyebrow">Review {review.id.slice(0, 8)} · {review.source === "cuad" ? "CUAD document" : "Pasted text"}</p>
          <h2 id="review-title" tabIndex={-1} ref={headingRef}>{review.title ?? "Untitled review"}</h2>
          <p className="review-subtitle">
            {review.text_length.toLocaleString("en-US")} characters · predictor: {PREDICTOR_LABEL[review.predictor] ?? review.predictor} · {review.created_at}
          </p>
        </div>
        <div className="review-status-block">
          <span className={"status-badge status-" + review.status}>{STATUS_LABEL[review.status] ?? review.status}</span>
          <span className="review-count">{remaining} of {review.candidates.length} left to decide</span>
        </div>
      </header>

      <p className="review-intro">
        Candidates are machine suggestions, not legal conclusions. Select a candidate to see its cited source spans, then confirm or reject it with a short reason. Decisions and the candidate snapshot are kept in the audit trail.
      </p>

      <div className="review-columns">
        <section className="contract-panel" aria-labelledby="contract-heading">
          <div className="panel-head">
            <div>
              <p className="eyebrow">Source text</p>
              <h3 id="contract-heading">Evidence in context</h3>
            </div>
            {activeCandidate && (
              <span className="active-candidate-legend">
                Showing highlights for <strong>{activeCandidate.category_name}</strong>
              </span>
            )}
          </div>
          {activeCandidate && activeCandidate.evidence.length > 0 ? (
            <>
              <p className="highlight-help">Exact character spans for the selected candidate are highlighted below. Hatched marks mean two or more spans overlap.</p>
              <HighlightedText text={review.text} spans={activeCandidate.evidence} />
              <ol className="evidence-list" aria-label="Evidence spans for the selected candidate">
                {activeCandidate.evidence.map((span, index) => (
                  <li key={index}>
                    <span className="evidence-number">{index + 1}</span>
                    <span className="evidence-location">characters {span.start}–{span.end} · confidence {Math.round(span.confidence * 100)}%</span>
                    <q>{span.quote}</q>
                  </li>
                ))}
              </ol>
            </>
          ) : (
            <>
              <p className="highlight-help">This candidate cites no evidence span (a negative result or an abstention).</p>
              <HighlightedText text={review.text} spans={[]} />
            </>
          )}
          <p className="panel-note">
            A positive candidate without an exact span is rejected by validation. Offsets are 0-based with an exclusive end. The contract text is displayed unchanged.
          </p>
        </section>

        <div className="review-side">
          <section aria-labelledby="candidates-heading">
            <div className="panel-head">
              <div>
                <p className="eyebrow">The ten frozen categories</p>
                <h3 id="candidates-heading">Candidate queue</h3>
              </div>
              <span className="muted small">{review.candidates.length} candidates</span>
            </div>
            <div className="candidate-list">
              {review.candidates.map((candidate) => (
                <CandidateCard
                  key={candidate.id}
                  candidate={candidate}
                  selected={candidate.category_id === activeCategoryId}
                  onSelect={() => setActiveCategoryId(candidate.category_id)}
                />
              ))}
            </div>
          </section>

          {activeCandidate && (
            <section className="decision-panel" aria-labelledby="decision-heading">
              <p className="eyebrow">Human review</p>
              <h3 id="decision-heading">Decision for {activeCandidate.category_name}</h3>
              <p className="decision-context">
                Candidate result: <strong>{outcomeLabel(activeCandidate)}</strong>. Confirm means you agree with this candidate outcome; reject means you disagree.
              </p>
              <label htmlFor="decision-reason">Short reason (required)</label>
              <textarea
                id="decision-reason"
                value={reason}
                maxLength={500}
                rows={3}
                placeholder="Example: The highlighted sentence is the governing-law clause; the citation is exact."
                onChange={(event) => setReason(event.target.value)}
              />
              {formError && <p className="form-error" role="alert">{formError}</p>}
              <div className="decision-buttons">
                <button type="button" className="btn btn-confirm" disabled={busy} onClick={() => void submitDecision("confirm")}>
                  Confirm candidate
                </button>
                <button type="button" className="btn btn-reject" disabled={busy} onClick={() => void submitDecision("reject")}>
                  Reject candidate
                </button>
              </div>
              <p className="small muted">The reason is stored with the candidate snapshot and timestamp. A later decision creates a new history entry.</p>
              {statusMessage && <p role="status" className="status-message">{statusMessage}</p>}
            </section>
          )}
        </div>
      </div>

      <section className="audit-trail" aria-labelledby="audit-heading">
        <p className="eyebrow">Immutable review history</p>
        <h3 id="audit-heading">Decision audit trail</h3>
        {review.decisions.length === 0 ? (
          <p className="muted">No reviewer decisions yet. Your confirmations, rejections and reasons will appear here.</p>
        ) : (
          <ol className="audit-list">
            {review.decisions.slice().reverse().map((decision) => (
              <li key={decision.id}>
                <div className="audit-topline">
                  <span className={"badge decision-badge-" + decision.decision}>{decision.decision}</span>
                  <strong>{categoryNames[decision.category_id] ?? decision.category_id}</strong>
                  <span className="muted small">{decisionSnapshotLabel(decision.candidate_snapshot)} · {decision.created_at}</span>
                </div>
                <p>{decision.reason}</p>
              </li>
            ))}
          </ol>
        )}
      </section>
      <p className="disclaimer">{review.disclaimer}</p>
    </section>
  );
}
