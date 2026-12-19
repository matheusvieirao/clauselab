export interface Category {
  id: string;
  name: string;
  cuad_label: string;
  definition: string;
  answer_format: string;
}

export interface CategoriesResponse {
  count: number;
  items: Category[];
}

export interface Evidence {
  quote: string;
  start: number;
  end: number;
  confidence: number;
}

export type DecisionValue = "confirm" | "reject";

export interface Decision {
  id: number;
  category_id: string;
  decision: DecisionValue;
  reason: string;
  created_at: string;
  candidate_snapshot: Record<string, unknown>;
}

export interface Candidate {
  id: number;
  category_id: string;
  category_name: string;
  present: boolean;
  abstain: boolean;
  confidence: number | null;
  rationale: string | null;
  evidence: Evidence[];
  metadata: Record<string, unknown>;
  latest_decision: Decision | null;
  decision_count: number;
}

export interface Review {
  id: string;
  document_id: string | null;
  title: string | null;
  source: string;
  predictor: string;
  created_at: string;
  text: string;
  text_sha256: string;
  text_length: number;
  status: string;
  candidates: Candidate[];
  decisions: Decision[];
  disclaimer: string;
}

export interface ReviewSummary {
  id: string;
  document_id: string | null;
  title: string | null;
  source: string;
  predictor: string;
  created_at: string;
  status: string;
  candidate_count: number;
  decided_count: number;
}

export interface ReviewListResponse {
  items: ReviewSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface Sample {
  id: string;
  title: string;
  text: string;
  kind: string;
  attribution: string;
  origin_document_id?: string | null;
  origin_title?: string | null;
  note?: string | null;
}

export interface SamplesResponse {
  count: number;
  source: string;
  items: Sample[];
}

export interface ReviewCreatePayload {
  text?: string;
  document_id?: string;
  categories?: string[];
  title?: string;
  predictor: "fake" | "baseline";
}

export type PredictorName = ReviewCreatePayload["predictor"];
