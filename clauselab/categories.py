"""Frozen clause-category contract loaded from config/categories.json."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from .paths import CONFIG_DIR


class Category(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str = Field(pattern=r"^[a-z0-9_]+$")
    name: str
    cuad_label: str
    definition: str
    answer_format: str
    selection_rationale: str


class CategoryConfig(BaseModel):
    schema_version: int
    dataset: str
    frozen_on: str
    notes: str
    categories: list[Category]


@lru_cache(maxsize=4)
def load_categories(path: str | Path | None = None) -> tuple[Category, ...]:
    """Load and validate the frozen list of ten categories."""
    cfg_path = Path(path) if path is not None else CONFIG_DIR / "categories.json"
    raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg = CategoryConfig.model_validate(raw)
    if len(cfg.categories) != 10:
        raise ValueError(f"Expected exactly 10 frozen categories, got {len(cfg.categories)}")
    ids = [c.id for c in cfg.categories]
    labels = [c.cuad_label for c in cfg.categories]
    if len(set(ids)) != len(ids) or len(set(labels)) != len(labels):
        raise ValueError("Category ids and cuad_label values must be unique")
    return tuple(cfg.categories)


def categories_by_id(path: str | Path | None = None) -> dict[str, Category]:
    return {c.id: c for c in load_categories(path)}


def categories_by_cuad_label(path: str | Path | None = None) -> dict[str, Category]:
    return {c.cuad_label: c for c in load_categories(path)}
