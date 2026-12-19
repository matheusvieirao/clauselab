#!/usr/bin/env python3
"""Build the frozen CUAD split manifest and dataset statistics from the raw JSON.

Usage:
    python scripts/build_manifest.py
    python scripts/build_manifest.py --check   # regenerate in memory and compare with committed files
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from clauselab.categories import load_categories
from clauselab.dataset import (
    DEFAULT_EVAL_FRACTION,
    DEFAULT_SEED,
    assign_splits,
    check_manifest,
    compute_dataset_stats,
    load_raw_cuad,
    manifest_from_records,
    parse_contracts,
)

ROOT = Path(__file__).resolve().parents[1]


def build(raw_path: Path, categories_path: Path, seed: int, eval_fraction: float):
    categories = load_categories(categories_path)
    raw = load_raw_cuad(raw_path)
    records = parse_contracts(raw, categories)
    records = assign_splits(records, seed=seed, eval_fraction=eval_fraction)
    manifest = manifest_from_records(records, categories, seed=seed, eval_fraction=eval_fraction)
    check_manifest(records, manifest)
    stats = compute_dataset_stats(raw, records, categories)
    return manifest, stats


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=ROOT / "data" / "raw" / "CUADv1.json")
    parser.add_argument("--categories", type=Path, default=ROOT / "config" / "categories.json")
    parser.add_argument(
        "--manifest-out", type=Path, default=ROOT / "data" / "manifests" / "split_manifest.json"
    )
    parser.add_argument(
        "--stats-out", type=Path, default=ROOT / "data" / "manifests" / "dataset_stats.json"
    )
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--eval-fraction", type=float, default=DEFAULT_EVAL_FRACTION)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)

    if not args.raw.exists():
        print(
            f"Raw CUAD not found at {args.raw}. Run scripts/fetch_cuad.py first.", file=sys.stderr
        )
        return 2
    manifest, stats = build(args.raw, args.categories, args.seed, args.eval_fraction)

    if args.check:
        for path, obj in ((args.manifest_out, manifest), (args.stats_out, stats)):
            committed = json.loads(path.read_text(encoding="utf-8"))
            if committed != obj:
                print(f"CHECK FAILED: {path} differs from a fresh regeneration", file=sys.stderr)
                return 1
        print("OK: split manifest and dataset stats match a fresh regeneration")
        return 0

    args.manifest_out.parent.mkdir(parents=True, exist_ok=True)
    args.stats_out.parent.mkdir(parents=True, exist_ok=True)
    args.manifest_out.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    args.stats_out.write_text(
        json.dumps(stats, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "counts": manifest["counts"],
                "selected": {
                    c["id"]: c["eval"]["positive_documents"] for c in stats["selected_categories"]
                },
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
