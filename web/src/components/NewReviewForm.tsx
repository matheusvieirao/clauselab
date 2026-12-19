import { useState } from "react";
import type { Category, PredictorName, ReviewCreatePayload, Sample } from "../types";

export interface NewReviewFormProps {
  categories: Category[];
  samples: Sample[];
  busy: boolean;
  onCreate: (payload: ReviewCreatePayload) => Promise<void>;
}

export function NewReviewForm({ categories, samples, busy, onCreate }: NewReviewFormProps) {
  const [mode, setMode] = useState<"sample" | "paste">("sample");
  const [sampleId, setSampleId] = useState(samples[0]?.id ?? "");
  const [pastedText, setPastedText] = useState("");
  const [selected, setSelected] = useState<Set<string>>(new Set(categories.map((category) => category.id)));
  const [predictor, setPredictor] = useState<PredictorName>("fake");
  const [error, setError] = useState<string | null>(null);
  const sample = samples.find((item) => item.id === sampleId) ?? samples[0] ?? null;

  function toggleCategory(id: string) {
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (selected.size === 0) {
      setError("Choose at least one clause category.");
      return;
    }
    let payload: ReviewCreatePayload;
    if (mode === "sample") {
      if (!sample) {
        setError("No sample is available. Switch to Paste text.");
        return;
      }
      payload = { text: sample.text, title: sample.title, categories: [...selected], predictor };
    } else {
      if (pastedText.trim().length < 20) {
        setError("Paste at least 20 characters of contract text.");
        return;
      }
      payload = { text: pastedText, title: "Pasted contract", categories: [...selected], predictor };
    }
    try {
      await onCreate(payload);
    } catch (createError) {
      setError(createError instanceof Error ? createError.message : "Could not create the review.");
    }
  }

  return (
    <form className="new-review-form" onSubmit={(event) => void handleSubmit(event)} aria-busy={busy}>
      <div className="source-tabs" role="tablist" aria-label="Contract source">
        <button
          type="button"
          role="tab"
          id="tab-sample"
          aria-selected={mode === "sample"}
          aria-controls="panel-source"
          onClick={() => setMode("sample")}
        >
          Use a sample
        </button>
        <button
          type="button"
          role="tab"
          id="tab-paste"
          aria-selected={mode === "paste"}
          aria-controls="panel-source"
          onClick={() => setMode("paste")}
        >
          Paste text
        </button>
      </div>

      <div id="panel-source" role="tabpanel" aria-labelledby={mode === "sample" ? "tab-sample" : "tab-paste"}>
        {mode === "sample" ? (
          <div className="sample-source">
            <label htmlFor="sample-select">Sample contract</label>
            <select id="sample-select" value={sampleId} onChange={(event) => setSampleId(event.target.value)}>
              {samples.map((item) => (
                <option key={item.id} value={item.id}>{item.title}</option>
              ))}
            </select>
            {sample && (
              <>
                <p className="sample-kind">{sample.kind === "cuad_excerpt" ? "Attributed CUAD excerpt" : "Synthetic demo text"}</p>
                <details className="sample-details" open>
                  <summary>Read the selected sample text</summary>
                  <pre className="sample-preview">{sample.text}</pre>
                </details>
                <p className="attribution">{sample.attribution}</p>
              </>
            )}
          </div>
        ) : (
          <div className="paste-source">
            <label htmlFor="contract-text">Paste a synthetic contract (do not use confidential or personal data)</label>
            <textarea
              id="contract-text"
              value={pastedText}
              onChange={(event) => setPastedText(event.target.value)}
              rows={9}
              spellCheck={false}
              placeholder="Example: 1. Governing Law. This Agreement is governed by the laws of ..."
            />
            <p className="small muted">{pastedText.length.toLocaleString("en-US")} characters · maximum 500,000</p>
          </div>
        )}
      </div>

      <fieldset className="category-fieldset">
        <legend>Clause categories ({selected.size} of {categories.length} selected)</legend>
        <div className="category-grid">
          {categories.map((category) => (
            <label key={category.id} className="category-check" title={category.definition}>
              <input
                type="checkbox"
                checked={selected.has(category.id)}
                onChange={() => toggleCategory(category.id)}
              />
              <span>{category.name}</span>
            </label>
          ))}
        </div>
        <div className="fieldset-actions">
          <button type="button" className="link-button" onClick={() => setSelected(new Set(categories.map((category) => category.id)))}>Select all</button>
          <button type="button" className="link-button" onClick={() => setSelected(new Set())}>Clear</button>
        </div>
      </fieldset>

      <div className="form-bottom">
        <div>
          <label htmlFor="predictor-select">Predictor</label>
          <select id="predictor-select" value={predictor} onChange={(event) => setPredictor(event.target.value as PredictorName)}>
            <option value="fake">Fake LLM demo — offline, deterministic, no API key</option>
            <option value="baseline">Keyword baseline — deterministic lexical floor</option>
          </select>
          <p className="small muted">The fake LLM uses the same strict schema and span-validation gate as the live adapter. It is a demo, not an LLM evaluation.</p>
        </div>
        <button type="submit" className="btn btn-primary" disabled={busy || selected.size === 0}>
          {busy ? "Running candidates…" : "Run candidate review"}
        </button>
      </div>

      {error && <p className="form-error" role="alert">{error}</p>}
      <p className="small muted">A review is stored locally in SQLite with candidates, exact evidence offsets and the human decision history.</p>
    </form>
  );
}
