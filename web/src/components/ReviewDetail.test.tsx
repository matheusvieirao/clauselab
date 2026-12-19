import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { Decision, Review } from "../types";
import { FIXTURE_TEXT, makeFixtureReview } from "../test/fixtures";
import { ReviewDetail } from "./ReviewDetail";

function renderDetail(review: Review = makeFixtureReview(), busy = false) {
  const onDecide = vi.fn().mockResolvedValue(undefined);
  const result = render(<ReviewDetail review={review} busy={busy} onDecide={onDecide} />);
  return { ...result, onDecide };
}

describe("ReviewDetail", () => {
  it("shows the candidate outcome, confidence and exact highlighted contract text", () => {
    const { onDecide } = renderDetail();
    expect(screen.getByRole("heading", { name: "Test contract", level: 2 })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Governing Law: Present/ })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText(/Confidence 92%/)).toBeInTheDocument();
    expect(screen.getAllByText(/predictor-reported, not calibrated/).length).toBeGreaterThan(0);

    const marks = screen.getAllByTestId("evidence-highlight");
    expect(marks.length).toBeGreaterThan(0);
    for (const mark of marks) {
      expect(FIXTURE_TEXT.slice(Number(mark.dataset.start), Number(mark.dataset.end))).toBe(mark.textContent);
    }
    expect(marks.map((mark) => mark.textContent).join("")).toContain("governed by the laws of the State of New York");
    expect(screen.getByText(/Research\/portfolio demo; not legal advice/)).toBeInTheDocument();
    expect(onDecide).not.toHaveBeenCalled();
  });

  it("switches the highlight when another candidate is selected and explains abstention", async () => {
    const user = userEvent.setup();
    renderDetail();
    await user.click(screen.getByRole("button", { name: /Exclusivity: Abstain/ }));
    expect(screen.getByRole("heading", { name: /Decision for Exclusivity/ })).toBeInTheDocument();
    expect(screen.getByText(/This candidate cites no evidence span/)).toBeInTheDocument();
    expect(screen.queryAllByTestId("evidence-highlight")).toHaveLength(0);
    expect(screen.getByRole("button", { name: /Exclusivity: Abstain/ })).toHaveAttribute("aria-pressed", "true");
  });

  it("requires a reason and records a trimmed confirm decision", async () => {
    const user = userEvent.setup();
    const { onDecide } = renderDetail();
    const textarea = screen.getByLabelText(/Short reason/);
    await user.click(screen.getByRole("button", { name: "Confirm candidate" }));
    expect((await screen.findByRole("alert")).textContent).toMatch(/short reason/i);
    expect(onDecide).not.toHaveBeenCalled();

    await user.type(textarea, "  The sentence is explicit.  ");
    await user.click(screen.getByRole("button", { name: "Confirm candidate" }));
    await waitFor(() => expect(onDecide).toHaveBeenCalledWith("governing_law", "confirm", "The sentence is explicit."));
    expect(await screen.findByRole("status")).toHaveTextContent(/Decision recorded/);
    expect(textarea).toHaveValue("");
  });

  it("can reject a candidate and passes the reject decision", async () => {
    const user = userEvent.setup();
    const { onDecide } = renderDetail();
    await user.type(screen.getByLabelText(/Short reason/), "The quote is about a different clause");
    await user.click(screen.getByRole("button", { name: "Reject candidate" }));
    await waitFor(() => expect(onDecide).toHaveBeenCalledWith("governing_law", "reject", "The quote is about a different clause"));
  });

  it("disables decisions while a decision is being saved", () => {
    renderDetail(makeFixtureReview(), true);
    expect(screen.getByRole("button", { name: "Confirm candidate" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Reject candidate" })).toBeDisabled();
  });

  it("renders the decision audit trail and latest-decision summary", () => {
    const decision: Decision = {
      id: 9,
      category_id: "governing_law",
      decision: "confirm",
      reason: "The sentence names New York law.",
      created_at: "2026-12-19T17:02:03Z",
      candidate_snapshot: { present: true, abstain: false, confidence: 0.92 },
    };
    const review = makeFixtureReview({
      status: "in_review",
      decisions: [decision],
      candidates: makeFixtureReview().candidates.map((candidate) =>
        candidate.category_id === "governing_law"
          ? { ...candidate, latest_decision: decision, decision_count: 1 }
          : candidate,
      ),
    });
    renderDetail(review);
    expect(screen.getByRole("heading", { name: "Decision audit trail" })).toBeInTheDocument();
    expect(screen.getByText("The sentence names New York law.")).toBeInTheDocument();
    expect(screen.getByText(/Last decision:/)).toHaveTextContent("confirm");
    expect(screen.getByText(/2 of 3 left to decide/)).toBeInTheDocument();
  });

  it("updates the highlight for a second candidate with different spans", async () => {
    const user = userEvent.setup();
    renderDetail();
    await user.click(screen.getByRole("button", { name: /Anti-Assignment: Present/ }));
    const marks = screen.getAllByTestId("evidence-highlight");
    expect(marks.map((mark) => mark.textContent).join("")).toContain("without the prior written consent of the other party");
    expect(screen.getByRole("heading", { name: /Decision for Anti-Assignment/ })).toBeInTheDocument();
  });
});