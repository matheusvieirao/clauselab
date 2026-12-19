"""Deterministic keyword/regex baseline predictor.

The baseline is deliberately simple and transparent: a category score is the
number of its regexes that appear at least once. If the score reaches a
dev-tuned threshold the prediction is positive and offsets are taken verbatim
from the contract text. No LLM is involved.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from .categories import Category, categories_by_id
from .paths import CONFIG_DIR
from .predictions import EvidenceSpan, Prediction

MAX_EVIDENCE_SPANS = 8


class PatternSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    regex: str


class CategoryBaseline(BaseModel):
    model_config = ConfigDict(extra="forbid")
    threshold: float = Field(gt=0)
    patterns: list[PatternSpec]


class BaselineConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: int
    version: str
    frozen_on: str
    description: str
    categories: dict[str, CategoryBaseline]


@lru_cache(maxsize=4)
def load_baseline_config(path: str | Path | None = None) -> BaselineConfig:
    cfg_path = Path(path) if path is not None else CONFIG_DIR / "baseline.json"
    return BaselineConfig.model_validate_json(cfg_path.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class _RuleMatch:
    pattern_id: str
    start: int
    end: int


@dataclass(frozen=True)
class _CategoryRules:
    threshold: float
    compiled: tuple[tuple[str, re.Pattern[str]], ...]


def _sigmoid(value: float) -> float:
    # Numerically safe logistic squashing of (score - threshold).
    if value >= 0:
        return 1.0 / (1.0 + math.exp(-value))
    z = math.exp(value)
    return z / (1.0 + z)


_BOUNDARY_BEFORE = re.compile(r"(?:^|\n|[.!?][ \t]+)")
_BOUNDARY_AFTER = re.compile(r"[.!?](?:\s|$)|\n|;")
_LEADING_WS = re.compile(r"\s+")


def expand_to_clause(
    text: str, start: int, end: int, *, window: int = 240, max_len: int = 600
) -> tuple[int, int]:
    """Expand a match to a readable, exact source span without rewriting text."""
    left = max(0, start - window)
    prefix = text[left:start]
    boundaries = list(_BOUNDARY_BEFORE.finditer(prefix))
    new_start = left + boundaries[-1].end() if boundaries else left
    while new_start < start and text[new_start].isspace():
        new_start += 1

    right = min(len(text), end + window)
    after = _BOUNDARY_AFTER.search(text, end, right)
    new_end = after.end() if after is not None else right
    if new_end - new_start > max_len:
        return start, end
    return new_start, new_end


class BaselinePredictor:
    """A transparent lexical floor for the ClauseLab evaluation."""

    name = "keyword_baseline"

    def __init__(self, config_path: str | Path | None = None):
        self.config = load_baseline_config(str(config_path) if config_path is not None else None)
        self.version = self.config.version
        expected = set(categories_by_id())
        if set(self.config.categories) != expected:
            raise ValueError(
                f"Baseline config categories {sorted(self.config.categories)} do not match config/categories.json"
            )
        self._rules: dict[str, _CategoryRules] = {}
        for category_id, spec in self.config.categories.items():
            compiled = []
            for pattern in spec.patterns:
                try:
                    compiled.append((pattern.id, re.compile(pattern.regex, re.IGNORECASE)))
                except re.error as exc:  # pragma: no cover - invalid static config
                    raise ValueError(f"Invalid regex for {pattern.id}: {exc}") from exc
            self._rules[category_id] = _CategoryRules(
                threshold=spec.threshold, compiled=tuple(compiled)
            )

    def score(self, text: str, category_id: str) -> tuple[float, list[_RuleMatch]]:
        rules = self._rules[category_id]
        matches: list[_RuleMatch] = []
        for pattern_id, rx in rules.compiled:
            found = rx.search(text)
            if found is not None and found.end() > found.start():
                matches.append(
                    _RuleMatch(pattern_id=pattern_id, start=found.start(), end=found.end())
                )
        score = float(len(matches))
        return score, matches

    def predict(self, text: str, category: Category | str) -> Prediction:
        category_id = category.id if isinstance(category, Category) else category
        rules = self._rules[category_id]
        score, matches = self.score(text, category_id)
        probability = _sigmoid(score - rules.threshold)
        present = score >= rules.threshold
        metadata = {
            "predictor": self.name,
            "version": self.version,
            "score": score,
            "threshold": rules.threshold,
            "matched_patterns": [m.pattern_id for m in matches],
        }
        if not present:
            return Prediction(
                category_id=category_id,
                present=False,
                evidence=[],
                abstain=False,
                confidence=probability,
                rationale=(
                    f"Keyword baseline: {len(matches)} rule(s) matched; "
                    f"score {score:.0f} is below threshold {rules.threshold:.0f}."
                ),
                metadata=metadata,
            )

        spans: list[EvidenceSpan] = []
        seen: set[tuple[int, int]] = set()
        for match in matches:
            s, e = expand_to_clause(text, match.start, match.end)
            if (s, e) in seen:
                continue
            seen.add((s, e))
            quote = text[s:e]
            if len(quote) != e - s:
                raise AssertionError("span slice length mismatch")
            spans.append(EvidenceSpan(quote=quote, start=s, end=e, confidence=probability))
            if len(spans) >= MAX_EVIDENCE_SPANS:
                break
        if not spans:
            # Impossible for present=true because score >= threshold > 0 implies a match.
            raise AssertionError("positive baseline prediction without evidence")
        return Prediction(
            category_id=category_id,
            present=True,
            evidence=spans,
            abstain=False,
            confidence=probability,
            rationale=(
                f"Keyword baseline: {len(matches)} rule(s) matched; "
                f"score {score:.0f} >= threshold {rules.threshold:.0f}."
            ),
            metadata=metadata,
        )
