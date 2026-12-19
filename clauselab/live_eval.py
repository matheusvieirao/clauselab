"""Live LLM diagnostic evaluation on a predeclared small slice of the frozen eval split.

Usage:
    python -m clauselab.live_eval --slice-manifest data/manifests/live_eval_slice.json \
        --out-prefix reports/llm_live_eval_slice \
        --input-usd-per-1m 0.95 --cached-input-usd-per-1m 0.16 --output-usd-per-1m 4.0

The slice is not the full eval and is not a random sample. It was frozen before
the run. The same slice is also evaluated with the deterministic baseline so a
like-for-like comparison exists. Live results appear only after a real provider
call; there are no invented LLM metrics.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path
from typing import Any

from .baseline import BaselinePredictor
from .categories import Category
from .dataset import ContractRecord
from .evaluate import load_split_records, run_predictor
from .llm import LLMExtractor, adapter_from_env, default_cache
from .metrics import EvalRow, compute_metrics
from .paths import PROJECT_ROOT

logger = logging.getLogger("clauselab.live_eval")


class _ExtractorPredictor:
    name = "llm_live"

    def __init__(self, extractor: LLMExtractor):
        self.extractor = extractor

    def predict(self, text: str, category: Category):
        return self.extractor.extract(text, category)


def _fmt(value: float | None, digits: int = 3) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def _fmt_int(value: int | None) -> str:
    return "n/a" if value is None else f"{value:,}"


def _usage_from_rows(rows: list[EvalRow]) -> dict[str, Any]:
    total = {"input_tokens": 0, "output_tokens": 0, "cached_tokens": 0}
    cost = 0.0
    attempts = 0
    cache_hits = 0
    validation_fail_row = 0
    any_cost = False
    for row in rows:
        metadata = row.prediction.metadata or {}
        usage = metadata.get("usage") or {}
        for key in total:
            value = usage.get(key)
            if isinstance(value, int):
                total[key] += value
        if metadata.get("cached") is True:
            cache_hits += 1
        if isinstance(metadata.get("attempts"), int):
            attempts += metadata["attempts"]
        c = metadata.get("estimated_cost_usd")
        if isinstance(c, (int, float)):
            cost += float(c)
            any_cost = True
        if metadata.get("validation_errors"):
            validation_fail_row += 1
    return {
        "usage": total,
        "estimated_cost_usd": round(cost, 6) if any_cost else None,
        "sum_attempts": attempts,
        "cached_rows": cache_hits,
        "rows_with_validation_failures": validation_fail_row,
    }


def render_markdown(report: dict[str, Any]) -> str:
    live = report["metrics"]["live"]
    base = report["metrics"]["baseline_on_same_slice"]
    cats = report["categories"]
    lines = [
        "# ClauseLab live LLM diagnostic — frozen eval slice",
        "",
        f"**Model:** {report['predictor']['model']} via {report['predictor']['provider']} · "
        f"**temperature:** {report['predictor']['temperature']} · **thinking:** {report['predictor']['thinking']} · "
        f"**prompt version:** {report['predictor']['prompt_version']}",
        "",
        f"**Slice:** {report['contracts']} contracts / {report['items']} items — **not the full eval and not a random sample**. "
        f"Gold positive: {live['micro']['gold_positive']}; gold negative: {live['micro']['gold_negative']}. "
        f"Selection was frozen before the run: `{report['slice']['selection_rule']}`.",
        "",
        "Command:",
        "",
        "```powershell",
        report["command"],
        "```",
        "",
        "| Metric | Live LLM | Baseline (same slice) |",
        "|---|---:|---:|",
    ]
    for label, key in [
        ("Items", "items"),
        ("Gold positives", "gold_positive"),
        ("Gold negatives", "gold_negative"),
        ("Answered", "answered"),
        ("Abstentions", "abstentions"),
        ("Abstention rate", "abstention_rate"),
        ("TP", "tp"),
        ("FP", "fp"),
        ("FN", "fn"),
        ("TN", "tn"),
        ("Precision", "precision"),
        ("Recall", "recall"),
        ("F1", "f1"),
        ("False-positive rate", "false_positive_rate"),
        ("Evidence hit rate", "evidence_hit_rate"),
        ("Exact-boundary hit rate", "exact_boundary_hit_rate"),
        ("Unsupported citation rate", "unsupported_citation_rate"),
        ("Invalid citation rate", "invalid_citation_rate"),
    ]:
        lv, bv = live["micro"].get(key), base["micro"].get(key)
        ls = _fmt_int(lv) if isinstance(lv, int) else _fmt(lv)
        bs = _fmt_int(bv) if isinstance(bv, int) else _fmt(bv)
        lines.append(f"| {label} | {ls} | {bs} |")
    lines += [
        "",
        f"Live usage: input {_fmt_int(report['usage']['live']['usage']['input_tokens'])} tokens "
        f"(cached {_fmt_int(report['usage']['live']['usage']['cached_tokens'])}), "
        f"output {_fmt_int(report['usage']['live']['usage']['output_tokens'])} tokens; "
        f"estimated cost USD {_fmt(report['usage']['live']['estimated_cost_usd'], 4)} at the rates listed below. "
        f"Baseline cost: USD 0 (no tokens).",
        "",
        "Pricing used for the estimate (list price observed 2026-12-19: Kimi API pricing page): "
        f"input {report['pricing']['input_usd_per_1m']}/1M, cached input {report['pricing']['cached_input_usd_per_1m']}/1M, "
        f"output {report['pricing']['output_usd_per_1m']}/1M USD. Estimate is derived from API usage; it is not a bill.",
        "",
        "## Per category",
        "",
        "| Category | Gold pos | Live TP | Live FP | Live FN | Live abstain | Live F1 | Baseline F1 | Live evidence hit |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for c in cats:
        live_m = live["per_category"][c["id"]]
        base_m = base["per_category"][c["id"]]
        lines.append(
            f"| {c['name']} | {live_m['gold_positive']} | {live_m['tp']} | {live_m['fp']} | {live_m['fn']} | {live_m['abstentions']} | "
            f"{_fmt(live_m['f1'])} | {_fmt(base_m['f1'])} | {_fmt(live_m['evidence_hit_rate'])} |"
        )
    lines += [
        "",
        "## Read this honestly",
        "",
        "- This is a **6-contract diagnostic slice** of the 149-contract eval split. Per-category denominators are tiny (1–5 positives per class here). It is not comparable as a headline to the full eval baseline report and cannot support generalisation claims.",
        "- The model, prompt, schema, validation gate and slice were frozen before the LLM run. The baseline rows on this same slice come from the already frozen `keyword-regex-v1`.",
        "- Some model rows may abstain after schema/evidence validation retries, and those abstentions count in `abstentions` rather than as wrong negatives. The raw predictions file contains each attempt count and validation error in metadata.",
        "- `confidence` is model-reported and not calibrated. The input model was Kimi K2.6 with thinking disabled and temperature 0.6 to fit rate/time limits; that is one procedural choice and not a SOTA claim.",
        "- Research/portfolio demo; not legal advice. CUAD is a 2021 benchmark and may be in LLM pretraining.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--slice-manifest",
        type=Path,
        default=PROJECT_ROOT / "data" / "manifests" / "live_eval_slice.json",
    )
    parser.add_argument("--out-prefix", default="reports/llm_live_eval_slice")
    parser.add_argument("--raw", type=Path, default=PROJECT_ROOT / "data" / "raw" / "CUADv1.json")
    parser.add_argument(
        "--categories", type=Path, default=PROJECT_ROOT / "config" / "categories.json"
    )
    parser.add_argument(
        "--manifest", type=Path, default=PROJECT_ROOT / "data" / "manifests" / "split_manifest.json"
    )
    parser.add_argument("--input-usd-per-1m", type=float, default=None)
    parser.add_argument("--cached-input-usd-per-1m", type=float, default=None)
    parser.add_argument("--output-usd-per-1m", type=float, default=None)
    parser.add_argument("--max-cost-usd", type=float, default=4.0)
    parser.add_argument(
        "--skip-live", action="store_true", help="only run the baseline on the slice"
    )
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)

    slice_manifest = json.loads(args.slice_manifest.read_text(encoding="utf-8"))
    categories, manifest, eval_records = load_split_records(
        args.raw, args.categories, args.manifest, "eval"
    )
    wanted = list(slice_manifest["document_ids"])
    by_id = {r.document_id: r for r in eval_records}
    missing = [doc_id for doc_id in wanted if doc_id not in by_id]
    if missing:
        raise SystemExit(f"slice document ids not in frozen eval split: {missing}")
    records: list[ContractRecord] = [by_id[doc_id] for doc_id in wanted]
    for record in records:
        assert record.split == "eval"

    out_prefix = Path(args.out_prefix)
    if not out_prefix.is_absolute():
        out_prefix = PROJECT_ROOT / out_prefix
    out_prefix = out_prefix.resolve()
    out_prefix.parent.mkdir(parents=True, exist_ok=True)

    baseline_pred = BaselinePredictor()
    base_rows, _ = run_predictor(records, categories, baseline_pred)
    base_metrics = compute_metrics(base_rows, [c.id for c in categories])

    if args.skip_live:
        print("skip-live requested: baseline-only slice evaluation")
        return 0

    adapter = adapter_from_env()
    if adapter is None:
        print(
            "Live provider is not configured (need an API key and CLAUSELAB_LLM_MODEL).",
            file=sys.stderr,
        )
        return 2

    extractor = LLMExtractor(
        adapter,
        cache=default_cache(),
        input_usd_per_1m=args.input_usd_per_1m,
        cached_input_usd_per_1m=args.cached_input_usd_per_1m,
        output_usd_per_1m=args.output_usd_per_1m,
    )
    rows: list[EvalRow] = []
    started = time.perf_counter()
    for index, record in enumerate(records, start=1):
        row_batch, invalid = run_predictor([record], categories, _ExtractorPredictor(extractor))
        rows.extend(row_batch)
        used = _usage_from_rows(rows)
        print(
            json.dumps(
                {
                    "progress": f"{index}/{len(records)} contracts",
                    "document_id": record.document_id,
                    "rows_so_far": len(rows),
                    "live_units_so_far": used["usage"],
                    "estimated_cost_usd_so_far": used["estimated_cost_usd"],
                    "wall_seconds_so_far": round(time.perf_counter() - started, 1),
                }
            ),
            flush=True,
        )
        if (
            args.max_cost_usd is not None
            and (used["estimated_cost_usd"] or 0.0) >= args.max_cost_usd
        ):
            raise SystemExit(
                f"Stopped because estimated cost reached USD {args.max_cost_usd:.2f}; no report was written. "
                "Cached responses remain in data/cache/llm and will be reused."
            )
    wall_seconds = round(time.perf_counter() - started, 1)
    live_metrics = compute_metrics(rows, [c.id for c in categories])
    usage = _usage_from_rows(rows)

    command = (
        "python -m clauselab.live_eval --slice-manifest data/manifests/live_eval_slice.json "
        "--out-prefix reports/llm_live_eval_slice --input-usd-per-1m 0.95 "
        "--cached-input-usd-per-1m 0.16 --output-usd-per-1m 4.0"
    )
    report: dict[str, Any] = {
        "schema_version": 1,
        "artifact": "clauselab_live_llm_evaluation",
        "scope": "predeclared diagnostic slice of the frozen eval split; NOT the full eval and NOT a random sample",
        "split": "eval",
        "slice": slice_manifest,
        "contracts": len(records),
        "items": len(rows),
        "categories": [
            {"id": c.id, "name": c.name, "cuad_label": c.cuad_label} for c in categories
        ],
        "predictor": {
            "name": "llm_live",
            "provider": "Kimi API (Moonshot AI) — OpenAI-compatible Chat Completions endpoint",
            "model": adapter.model,
            "base_url": adapter.base_url,
            "prompt_version": extractor.prompt_version,
            "temperature": adapter.temperature,
            "thinking": "disabled",
            "max_output_tokens": adapter.max_output_tokens,
            "max_schema_retries": extractor.max_schema_retries,
            "cache": "data/cache/llm (gitignored; key = model + prompt_version + text_sha256 + category_id)",
            "cache_hits": usage["cached_rows"],
        },
        "command": command,
        "metrics": {"live": live_metrics, "baseline_on_same_slice": base_metrics},
        "usage": {"live": usage, "baseline": {"tokens": 0, "estimated_cost_usd": 0.0}},
        "pricing": {
            "currency": "USD",
            "input_usd_per_1m": args.input_usd_per_1m,
            "cached_input_usd_per_1m": args.cached_input_usd_per_1m,
            "output_usd_per_1m": args.output_usd_per_1m,
            "source": "https://platform.kimi.ai/docs/pricing/chat (observed 2026-12-19; kimi-k2.6 list price: input cache miss 0.95, cache hit 0.16, output 4.00 per MTok). Estimate, not a bill.",
            "note": "Cost is computed from API usage in metadata and the rates passed to LLMExtractor; cached tokens use the cache-hit rate.",
        },
        "wall_seconds": wall_seconds,
        "artifacts": {
            "report_json": out_prefix.name + ".json",
            "report_markdown": out_prefix.name + ".md",
            "live_predictions": out_prefix.name + "_predictions.jsonl",
        },
        "notes": [
            "No LLM metric exists unless the provider returned it; the numbers here came from actual provider responses.",
            "Slice has tiny per-category denominators (1-5 gold positives). Do not treat as a full eval result.",
            "Thinking disabled and temperature 0.6 were required by the provider for this model; costs/time are one run.",
        ],
    }
    Path(str(out_prefix) + ".json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    Path(str(out_prefix) + ".md").write_text(render_markdown(report), encoding="utf-8")
    with Path(str(out_prefix) + "_predictions.jsonl").open(
        "w", encoding="utf-8", newline="\n"
    ) as handle:
        for row in rows:
            handle.write(json.dumps(row.as_dict(), ensure_ascii=False) + "\n")
    print(
        json.dumps(
            {
                "done": True,
                "live_micro_f1": live_metrics["micro"]["f1"],
                "live_macro_f1": live_metrics["macro"]["f1"],
                "live_abstentions": live_metrics["micro"]["abstentions"],
                "baseline_micro_f1": base_metrics["micro"]["f1"],
                "usage": usage,
                "wall_seconds": wall_seconds,
                "artifacts": [
                    str(out_prefix) + ".json",
                    str(out_prefix) + ".md",
                    str(out_prefix) + "_predictions.jsonl",
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
