import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import { NewReviewForm } from "./components/NewReviewForm";
import { ReviewDetail } from "./components/ReviewDetail";
import { ReviewQueue } from "./components/ReviewQueue";
import type { Category, DecisionValue, Review, ReviewCreatePayload, ReviewSummary, Sample } from "./types";

export default function App() {
  const [categories, setCategories] = useState<Category[]>([]);
  const [samples, setSamples] = useState<Sample[]>([]);
  const [reviews, setReviews] = useState<ReviewSummary[]>([]);
  const [selected, setSelected] = useState<Review | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [deciding, setDeciding] = useState(false);
  const [openingId, setOpeningId] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const [categoryResponse, sampleResponse, reviewResponse] = await Promise.all([
        api.categories(),
        api.samples(),
        api.reviews(),
      ]);
      setCategories(categoryResponse.items);
      setSamples(sampleResponse.items);
      setReviews(reviewResponse.items);
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : "Could not load ClauseLab.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  async function refreshReviews() {
    try {
      const list = await api.reviews();
      setReviews(list.items);
    } catch {
      // A stale queue is preferable to hiding a successful review action.
    }
  }

  async function handleCreate(payload: ReviewCreatePayload) {
    setCreating(true);
    setActionError(null);
    try {
      const review = await api.createReview(payload);
      setSelected(review);
      await refreshReviews();
    } finally {
      setCreating(false);
    }
  }

  async function handleOpen(id: string) {
    if (selected?.id === id) return;
    setOpeningId(id);
    setActionError(null);
    try {
      setSelected(await api.review(id));
    } catch (error) {
      setActionError(error instanceof Error ? error.message : "Could not open the review.");
    } finally {
      setOpeningId(null);
    }
  }

  async function handleDecide(categoryId: string, decision: DecisionValue, reason: string) {
    if (!selected) return;
    setDeciding(true);
    setActionError(null);
    try {
      const updated = await api.decide(selected.id, categoryId, decision, reason);
      setSelected(updated);
      await refreshReviews();
    } finally {
      setDeciding(false);
    }
  }

  return (
    <div className="app-shell">
      <a className="skip-link" href="#review-desk">Skip to review desk</a>
      <header className="masthead">
        <div className="brand-lockup">
          <span className="brand-mark" aria-hidden="true">CL</span>
          <div>
            <span className="brand-name">ClauseLab</span>
            <span className="brand-tagline">evidence-first clause review</span>
          </div>
        </div>
        <span className="disclaimer-chip">Research portfolio demo · not legal advice</span>
      </header>

      <main>
        <section className="hero" aria-labelledby="hero-title">
          <div className="hero-copy">
            <p className="eyebrow">CUAD v1 · exact character spans · human audit trail</p>
            <h1 id="hero-title">Read the clause. See the evidence. Decide.</h1>
            <p className="lede">
              ClauseLab is an evidence-first contract-clause review and evaluation harness. It pairs a candidate label with an exact quote from the source, lets a reviewer confirm or reject it with a reason, and keeps the whole trail visible. Built on the public CUAD benchmark as a research and portfolio project.
            </p>
          </div>
          <dl className="hero-stats" aria-label="Evaluation snapshot">
            <div><dt>clause categories</dt><dd>10</dd></div>
            <div><dt>frozen eval contracts</dt><dd>149</dd></div>
            <div><dt>baseline micro F1</dt><dd>0.790</dd></div>
            <div><dt>eval items</dt><dd>1,490</dd></div>
          </dl>
        </section>

        {loading ? (
          <p className="loading-box" role="status">Loading categories, samples and the review queue…</p>
        ) : loadError ? (
          <div className="error-box" role="alert">
            <p>{loadError}</p>
            <button type="button" className="btn btn-primary" onClick={() => void loadAll()}>Retry</button>
          </div>
        ) : (
          <>
            <section className="builder card" aria-labelledby="new-review-heading">
              <div className="section-heading">
                <div>
                  <p className="eyebrow">Start here</p>
                  <h2 id="new-review-heading">Run a candidate review</h2>
                </div>
                <p className="section-note">Choose a sample or paste synthetic text, pick categories and run the offline fake LLM or the keyword baseline.</p>
              </div>
              <NewReviewForm categories={categories} samples={samples} busy={creating} onCreate={handleCreate} />
            </section>

            <div className="workspace">
              <ReviewQueue reviews={reviews} selectedId={selected?.id ?? null} loadingId={openingId} onOpen={(id) => void handleOpen(id)} />
              <section id="review-desk" className="review-desk" aria-label="Review desk" aria-live="polite" aria-busy={openingId !== null}>
                {actionError && <p className="form-error" role="alert">{actionError}</p>}
                {openingId && <p role="status" className="loading-box">Opening review…</p>}
                {selected ? (
                  <ReviewDetail key={selected.id} review={selected} busy={deciding} onDecide={handleDecide} />
                ) : (
                  <div className="empty-state card">
                    <p className="eyebrow">The review desk</p>
                    <h2>No review open yet</h2>
                    <p>Start with the synthetic Northwind supply agreement above, or open a review from the queue. Every positive candidate shows its exact source span; a reviewer makes the final confirm or reject call.</p>
                    <p className="small muted">The demo runs without an API key. The fake LLM is a deterministic stand-in, not an evaluated language-model result.</p>
                  </div>
                )}
              </section>
            </div>
          </>
        )}
      </main>

      <footer className="footer">
        <p><strong>ClauseLab</strong> is a research and portfolio demo and is not legal advice. Baselines and any future model results describe only the selected CUAD subset and frozen split; CUAD is a 2021 benchmark and may be in LLM pretraining. Predictions are candidates for human review.</p>
        <p className="footer-links"><a href="https://github.com/matheusvieirao/clauselab">Source and evaluation reports</a> · <a href="/docs">API docs</a> · <a href="https://www.atticusprojectai.org/cuad">CUAD dataset</a> · MIT code · CUAD data CC BY 4.0</p>
      </footer>
    </div>
  );
}
