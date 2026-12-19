import { describe, expect, it } from "vitest";
import { buildHighlightSegments } from "./highlight";

describe("buildHighlightSegments", () => {
  it("splits overlapping end-exclusive spans and reconstructs the text exactly", () => {
    const text = "abcdefghij";
    const segments = buildHighlightSegments(text, [{ start: 0, end: 5 }, { start: 3, end: 8 }]);
    expect(segments.map((s) => s.text).join("")).toBe(text);
    expect(segments).toEqual([
      { start: 0, end: 3, text: "abc", active: [0] },
      { start: 3, end: 5, text: "de", active: [0, 1] },
      { start: 5, end: 8, text: "fgh", active: [1] },
      { start: 8, end: 10, text: "ij", active: [] },
    ]);
  });

  it("treats touching spans as non-overlapping and preserves leading text", () => {
    const text = "0123456789";
    const segs = buildHighlightSegments(text, [{ start: 2, end: 4 }, { start: 4, end: 6 }]);
    expect(segs.map((s) => s.text).join("")).toBe(text);
    expect(segs.map((s) => s.active)).toEqual([[], [0], [1], []]);
  });

  it("returns one unhighlighted segment when there are no spans", () => {
    expect(buildHighlightSegments("text", [])).toEqual([{ start: 0, end: 4, text: "text", active: [] }]);
  });

  it("ignores invalid, reversed and out-of-bounds spans", () => {
    const text = "hello world";
    const segs = buildHighlightSegments(text, [
      { start: 0, end: 5 }, { start: 4, end: 3 }, { start: -1, end: 3 }, { start: 7, end: 100 }, { start: 2, end: 2 },
    ]);
    expect(segs.map((s) => s.text).join("")).toBe(text);
    expect(segs.find((s) => s.text === "hello")?.active).toEqual([0]);
    expect(segs.find((s) => s.text === " world")?.active).toEqual([]);
  });

  it("tracks three-way overlap without duplicating text", () => {
    const text = "abcdefghij";
    const segs = buildHighlightSegments(text, [{ start: 0, end: 8 }, { start: 2, end: 9 }, { start: 4, end: 10 }]);
    expect(segs.map((s) => s.text).join("")).toBe(text);
    expect(segs.find((s) => s.text === "efgh")?.active).toEqual([0, 1, 2]);
    expect(segs.find((s) => s.text === "j")?.active).toEqual([2]);
  });
});