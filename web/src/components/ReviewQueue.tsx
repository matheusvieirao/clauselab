import type { ReviewSummary } from "../types";

const STATUS_LABEL: Record<string, string> = { new: "New", in_review: "In review", reviewed: "Reviewed" };

export interface ReviewQueueProps {
  reviews: ReviewSummary[];
  selectedId: string | null;
  loadingId: string | null;
  onOpen: (id: string) => void;
}

export function ReviewQueue({ reviews, selectedId, loadingId, onOpen }: ReviewQueueProps) {
  return (
    <aside className="queue card" aria-labelledby="queue-heading">
      <p className="eyebrow">Local SQLite</p>
      <h2 id="queue-heading">Review queue</h2>
      <p className="small muted">{reviews.length} review{reviews.length === 1 ? "" : "s"} stored. Newest first.</p>
      {reviews.length === 0 ? (
        <p className="empty-queue">No reviews yet. Choose a sample above and run a candidate review to fill the queue.</p>
      ) : (
        <ul className="queue-list">
          {reviews.map((review) => (
            <li key={review.id}>
              <button
                type="button"
                className={"queue-item" + (selectedId === review.id ? " queue-item-active" : "")}
                aria-current={selectedId === review.id ? "true" : undefined}
                onClick={() => onOpen(review.id)}
                disabled={loadingId === review.id}
              >
                <span className="queue-title">{review.title ?? "Untitled review"}</span>
                <span className="queue-meta">
                  <span className={"status-badge status-" + review.status}>{STATUS_LABEL[review.status] ?? review.status}</span>
                  <span>{review.decided_count}/{review.candidate_count} decided</span>
                </span>
                <span className="queue-meta small muted">
                  {review.source === "cuad" ? "CUAD document" : "Pasted text"} · {review.created_at}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </aside>
  );
}
