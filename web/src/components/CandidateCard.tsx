import type { Candidate } from "../types";

export type CandidateOutcome = "present" | "absent" | "abstain";

export function candidateOutcome(candidate: Candidate): CandidateOutcome {
  if (candidate.abstain) return "abstain";
  return candidate.present ? "present" : "absent";
}

export function outcomeLabel(candidate: Candidate): string {
  const outcome = candidateOutcome(candidate);
  if (outcome === "abstain") return "Abstain — needs reviewer";
  if (outcome === "present") return "Present";
  return "No clause found";
}

export interface CandidateCardProps {
  candidate: Candidate;
  selected: boolean;
  onSelect: () => void;
}

export function CandidateCard({ candidate, selected, onSelect }: CandidateCardProps) {
  const outcome = candidateOutcome(candidate);
  const confidence = candidate.confidence === null ? "n/a" : Math.round(candidate.confidence * 100) + "%";
  const latest = candidate.latest_decision;
  return (
    <article className={"candidate" + (selected ? " candidate-selected" : "")}>
      <button
        type="button"
        className="candidate-select"
        aria-pressed={selected}
        onClick={onSelect}
        aria-label={candidate.category_name + ": " + outcomeLabel(candidate) + ". Show evidence and review decision."}
      >
        <span className="candidate-topline">
          <span className="candidate-name">{candidate.category_name}</span>
          <span className={"badge outcome-" + outcome}>{outcomeLabel(candidate)}</span>
        </span>
        <span className="candidate-meta">
          Confidence {confidence} <span className="muted">(predictor-reported, not calibrated)</span>
          {candidate.evidence.length > 0 && <span> · {candidate.evidence.length} evidence span{candidate.evidence.length === 1 ? "" : "s"}</span>}
        </span>
        {candidate.rationale && <span className="candidate-rationale">{candidate.rationale}</span>}
      </button>
      {latest && (
        <p className={"candidate-decision-line decision-" + latest.decision}>
          Last decision: <strong>{latest.decision}</strong> — {latest.reason}
          {candidate.decision_count > 1 ? " (" + candidate.decision_count + " decisions in history)" : ""}
        </p>
      )}
      {candidate.decision_count === 0 && <p className="candidate-decision-line muted">No reviewer decision yet.</p>}
    </article>
  );
}
