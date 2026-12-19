import { buildHighlightSegments, type HighlightSpan } from "../highlight";

export interface HighlightedTextProps {
  text: string;
  spans: HighlightSpan[];
}

/** Renders contract text as React text nodes (never HTML) with offset-based marks. */
export function HighlightedText({ text, spans }: HighlightedTextProps) {
  const segments = buildHighlightSegments(text, spans);
  return (
    <div className="contract-text" data-testid="contract-text" role="document"
         aria-label="Contract text with evidence highlights">
      {segments.map((segment) => {
        if (segment.active.length === 0) {
          return <span key={segment.start + ":" + segment.end}>{segment.text}</span>;
        }
        const overlap = segment.active.length > 1;
        const className = "hl" + (overlap ? " hl-overlap" : "") + " hl-" + (segment.active[0] % 5);
        return (
          <mark
            key={segment.start + ":" + segment.end}
            className={className}
            data-testid="evidence-highlight"
            data-start={segment.start}
            data-end={segment.end}
            data-span-indexes={segment.active.join(",")}
            title={overlap ? "Overlapping evidence spans: " + segment.active.map((i) => i + 1).join(", ") : "Evidence span " + (segment.active[0] + 1)}
          >
            {segment.text}
          </mark>
        );
      })}
    </div>
  );
}
