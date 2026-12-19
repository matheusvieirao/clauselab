export interface HighlightSpan {
  start: number;
  end: number;
}

export interface HighlightSegment {
  start: number;
  end: number;
  text: string;
  /** Indexes into the spans argument for every span covering this segment. */
  active: number[];
}

/**
 * Split text into non-overlapping segments with the set of covering spans.
 * Spans are end-exclusive; overlapping spans are allowed. The original text is
 * never changed: concatenating segment.text reconstructs the input exactly.
 */
export function buildHighlightSegments(text: string, spans: HighlightSpan[]): HighlightSegment[] {
  const valid = spans
    .map((span, index) => ({ span, index }))
    .filter(({ span }) => Number.isInteger(span.start) && Number.isInteger(span.end)
      && span.start >= 0 && span.end <= text.length && span.start < span.end);

  if (valid.length === 0) {
    return text.length === 0 ? [] : [{ start: 0, end: text.length, text, active: [] }];
  }

  const boundaries = Array.from(new Set([0, text.length, ...valid.flatMap(({ span }) => [span.start, span.end])])).sort((a, b) => a - b);
  const segments: HighlightSegment[] = [];
  for (let i = 0; i < boundaries.length - 1; i += 1) {
    const start = boundaries[i];
    const end = boundaries[i + 1];
    if (end <= start) continue;
    const active = valid
      .filter(({ span }) => span.start <= start && span.end >= end)
      .map(({ index }) => index);
    segments.push({ start, end, text: text.slice(start, end), active });
  }
  return segments;
}
