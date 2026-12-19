import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "./App";
import { api } from "./api";
import { FIXTURE_CATEGORIES, FIXTURE_SAMPLE, makeFixtureReview, makeFixtureSummary } from "./test/fixtures";
import type { ReviewListResponse } from "./types";

vi.mock("./api", () => ({
  api: {
    categories: vi.fn(),
    samples: vi.fn(),
    reviews: vi.fn(),
    review: vi.fn(),
    createReview: vi.fn(),
    decide: vi.fn(),
  },
}));

const mockedApi = vi.mocked(api);
const emptyList: ReviewListResponse = { items: [], total: 0, limit: 50, offset: 0 };

beforeEach(() => {
  vi.clearAllMocks();
  mockedApi.categories.mockResolvedValue({ count: FIXTURE_CATEGORIES.length, items: FIXTURE_CATEGORIES });
  mockedApi.samples.mockResolvedValue({ count: 1, source: "synthetic fixture", items: [FIXTURE_SAMPLE] });
  mockedApi.reviews.mockResolvedValue(emptyList);
});

describe("App", () => {
  it("loads categories, samples and the empty review queue and renders the builder", async () => {
    render(<App />);
    expect(await screen.findByRole("heading", { name: "Run a candidate review" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Read the clause. See the evidence. Decide." })).toBeInTheDocument();
    expect(screen.getByLabelText("Sample contract")).toHaveValue(FIXTURE_SAMPLE.id);
    expect(screen.getByText(/No reviews yet/)).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "Governing Law" })).toBeChecked();
  });

  it("creates a review from the default sample and opens its review desk", async () => {
    const user = userEvent.setup();
    const review = makeFixtureReview({ title: FIXTURE_SAMPLE.title });
    mockedApi.createReview.mockResolvedValue(review);
    mockedApi.reviews.mockResolvedValueOnce(emptyList).mockResolvedValue({
      items: [makeFixtureSummary(review)], total: 1, limit: 50, offset: 0,
    });
    render(<App />);
    await screen.findByRole("heading", { name: "Run a candidate review" });
    await user.click(screen.getByRole("button", { name: "Run candidate review" }));
    expect(await screen.findByRole("heading", { name: FIXTURE_SAMPLE.title, level: 2 })).toBeInTheDocument();
    await waitFor(() => expect(mockedApi.createReview).toHaveBeenCalledTimes(1));
    const payload = mockedApi.createReview.mock.calls[0][0];
    expect(payload.text).toBe(FIXTURE_SAMPLE.text);
    expect(payload.title).toBe(FIXTURE_SAMPLE.title);
    expect(payload.predictor).toBe("fake");
    expect(payload.categories).toEqual(FIXTURE_CATEGORIES.map((category) => category.id));
    expect(screen.getByRole("heading", { name: "Decision audit trail" })).toBeInTheDocument();
    const queue = screen.getByRole("heading", { name: "Review queue" }).closest("aside")!;
    expect(within(queue).getByRole("button", { name: /Test synthetic sample/ })).toBeInTheDocument();
  });

  it("opens an existing review from the queue", async () => {
    const user = userEvent.setup();
    const review = makeFixtureReview();
    mockedApi.reviews.mockResolvedValue({ items: [makeFixtureSummary(review)], total: 1, limit: 50, offset: 0 });
    mockedApi.review.mockResolvedValue(review);
    render(<App />);
    const queue = (await screen.findByRole("heading", { name: "Review queue" })).closest("aside")!;
    await user.click(within(queue).getByRole("button", { name: /Test contract/ }));
    expect(await screen.findByRole("heading", { name: "Test contract", level: 2 })).toBeInTheDocument();
    expect(mockedApi.review).toHaveBeenCalledWith(review.id);
    expect(screen.getAllByTestId("evidence-highlight").length).toBeGreaterThan(0);
  });

  it("shows an error state with retry when the API cannot be loaded", async () => {
    mockedApi.categories.mockRejectedValueOnce(new Error("Could not reach the ClauseLab API."));
    render(<App />);
    expect((await screen.findByRole("alert")).textContent).toMatch(/Could not reach/);
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
    // Second call succeeds and the builder appears.
    mockedApi.categories.mockResolvedValue({ count: FIXTURE_CATEGORIES.length, items: FIXTURE_CATEGORIES });
    mockedApi.samples.mockResolvedValue({ count: 1, source: "synthetic fixture", items: [FIXTURE_SAMPLE] });
    mockedApi.reviews.mockResolvedValue(emptyList);
    await userEvent.setup().click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByRole("heading", { name: "Run a candidate review" })).toBeInTheDocument();
  });
});
