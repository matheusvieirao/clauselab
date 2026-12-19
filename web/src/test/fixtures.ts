import type { Category, Review, ReviewSummary, Sample } from "../types";

export const FIXTURE_TEXT =
  "1. Governing Law. This Agreement is governed by the laws of the State of New York. " +
  "2. Assignment. Neither party may assign this Agreement without the prior written consent of the other party. " +
  "3. Exclusivity. The parties have not agreed to an exclusive arrangement.";

const govQuote = "governed by the laws of the State of New York";
const govStart = FIXTURE_TEXT.indexOf(govQuote);
const assignQuote = "without the prior written consent of the other party";
const assignStart = FIXTURE_TEXT.indexOf(assignQuote);

export const FIXTURE_CATEGORIES: Category[] = [
  { id: "governing_law", name: "Governing Law", cuad_label: "Governing Law",
    definition: "Which state/country's law governs the interpretation of the contract?", answer_format: "State or country" },
  { id: "anti_assignment", name: "Anti-Assignment", cuad_label: "Anti-Assignment",
    definition: "Is consent or notice required for assignment?", answer_format: "Yes/No" },
  { id: "exclusivity", name: "Exclusivity", cuad_label: "Exclusivity",
    definition: "Is there exclusive dealing?", answer_format: "Yes/No" },
];

export const FIXTURE_SAMPLE: Sample = {
  id: "synthetic_test_sample",
  title: "Test synthetic sample",
  text: FIXTURE_TEXT,
  kind: "synthetic",
  attribution: "Synthetic fixture for tests only.",
  note: null,
};

export function makeFixtureReview(overrides: Partial<Review> = {}): Review {
  return {
    id: "review_fixture_0001",
    document_id: null,
    title: "Test contract",
    source: "text",
    predictor: "fake",
    created_at: "2026-12-19T16:00:00Z",
    text: FIXTURE_TEXT,
    text_sha256: "a".repeat(64),
    text_length: FIXTURE_TEXT.length,
    status: "new",
    disclaimer: "Research/portfolio demo; not legal advice.",
    candidates: [
      {
        id: 101,
        category_id: "governing_law",
        category_name: "Governing Law",
        present: true,
        abstain: false,
        confidence: 0.92,
        rationale: "The sentence expressly names the governing state law.",
        evidence: [{ quote: govQuote, start: govStart, end: govStart + govQuote.length, confidence: 0.95 }],
        metadata: { predictor: "llm_fake", model: "clauselab-fake-baseline-v1" },
        latest_decision: null,
        decision_count: 0,
      },
      {
        id: 102,
        category_id: "anti_assignment",
        category_name: "Anti-Assignment",
        present: true,
        abstain: false,
        confidence: 0.87,
        rationale: "Assignment requires prior written consent.",
        evidence: [{ quote: assignQuote, start: assignStart, end: assignStart + assignQuote.length, confidence: 0.88 }],
        metadata: { predictor: "llm_fake" },
        latest_decision: null,
        decision_count: 0,
      },
      {
        id: 103,
        category_id: "exclusivity",
        category_name: "Exclusivity",
        present: false,
        abstain: true,
        confidence: 0.41,
        rationale: "The language is ambiguous, so this candidate abstains.",
        evidence: [],
        metadata: { predictor: "llm_fake" },
        latest_decision: null,
        decision_count: 0,
      },
    ],
    decisions: [],
    ...overrides,
  };
}

export function makeFixtureSummary(review: Review): ReviewSummary {
  return {
    id: review.id, document_id: review.document_id, title: review.title, source: review.source,
    predictor: review.predictor, created_at: review.created_at, status: review.status,
    candidate_count: review.candidates.length, decided_count: 0,
  };
}
