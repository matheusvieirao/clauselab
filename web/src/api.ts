import type {
  CategoriesResponse,
  DecisionValue,
  Review,
  ReviewCreatePayload,
  ReviewListResponse,
  SamplesResponse,
} from "./types";

const API_BASE = String(import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(API_BASE + path, init);
  } catch {
    throw new Error("Could not reach the ClauseLab API. Is the backend running on port 8000?");
  }
  if (!response.ok) {
    let message = "Request failed (" + response.status + ")";
    try {
      const body = await response.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail)) message = body.detail.map((x: { msg?: string }) => x.msg ?? "Invalid input").join("; ");
    } catch {
      // Keep the status fallback when the response is not JSON.
    }
    throw new Error(message);
  }
  return (await response.json()) as T;
}

export const api = {
  categories: () => request<CategoriesResponse>("/api/v1/categories"),
  samples: () => request<SamplesResponse>("/api/v1/samples"),
  reviews: (limit = 50, offset = 0) => request<ReviewListResponse>("/api/v1/reviews?limit=" + limit + "&offset=" + offset),
  review: (id: string) => request<Review>("/api/v1/reviews/" + encodeURIComponent(id)),
  createReview: (payload: ReviewCreatePayload) =>
    request<Review>("/api/v1/reviews", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  decide: (reviewId: string, categoryId: string, decision: DecisionValue, reason: string) =>
    request<Review>("/api/v1/reviews/" + encodeURIComponent(reviewId) + "/decisions", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ category_id: categoryId, decision, reason }),
    }),
};
