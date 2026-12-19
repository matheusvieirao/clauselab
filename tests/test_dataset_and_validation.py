from __future__ import annotations

import json
from pathlib import Path

import pytest

from clauselab.categories import load_categories
from clauselab.dataset import (
    REJECTION_REASONS,
    DatasetError,
    _gold_evidence,
    assign_splits,
    check_manifest,
    manifest_from_records,
    parse_contracts,
)
from clauselab.predictions import EvidenceSpan, Prediction, abstention
from clauselab.validation import validate_prediction, validate_span

ROOT = Path(__file__).resolve().parents[1]
CATEGORIES = load_categories()
ALL_LABELS = [c.cuad_label for c in CATEGORIES] + list(REJECTION_REASONS)
TITLE_TEXT = "The laws of the State of Example govern this agreement. "


def make_raw(n_documents: int = 510) -> dict:
    assert len(ALL_LABELS) == 41 and len(set(ALL_LABELS)) == 41
    documents = []
    for i in range(n_documents):
        title = f"COMPANY{i // 3:04d}_01_01_2020-EX-10.{i % 7}-TEST AGREEMENT"
        context = f"Agreement number {i}. " + TITLE_TEXT * 3 + f" Unique token tok{i}."
        qas = []
        for label in ALL_LABELS:
            answer = None
            if label == "Governing Law" and i % 2 == 0:
                start = context.index(TITLE_TEXT)
                answer = {"text": TITLE_TEXT.strip(), "answer_start": start}
            qas.append(
                {
                    "id": f"{title}__{label}",
                    "question": f"What about {label}?",
                    "is_impossible": answer is None,
                    "answers": [answer] if answer else [],
                }
            )
        documents.append({"title": title, "paragraphs": [{"context": context, "qas": qas}]})
    return {"version": "aok_v1.0", "data": documents}


def test_categories_are_frozen_ten():
    assert len(CATEGORIES) == 10
    assert len({c.id for c in CATEGORIES}) == 10
    assert len({c.cuad_label for c in CATEGORIES}) == 10


def test_parse_contracts_converts_to_contract_level_with_exact_gold_spans():
    raw = make_raw()
    records = parse_contracts(raw, CATEGORIES)
    assert len(records) == 510
    first = records[0]
    assert set(first.labels) == {c.id for c in CATEGORIES}
    assert first.labels["governing_law"].present
    assert len(first.labels["governing_law"].evidence) == 1
    ev = first.labels["governing_law"].evidence[0]
    assert first.text[ev.start : ev.end] == ev.quote
    assert sum(r.labels["governing_law"].present for r in records) == 255
    assert sum(r.labels["anti_assignment"].present for r in records) == 0


def test_gold_span_mismatch_is_rejected_not_repaired():
    text = "The laws of Example apply."
    good = [{"text": "The laws of Example", "answer_start": 0}]
    assert _gold_evidence(text, tuple(good), where="test")[0].end == 19
    bad = [{"text": "The laws of Example.", "answer_start": 0}]
    with pytest.raises(DatasetError):
        _gold_evidence(text, tuple(bad), where="test")


def test_is_impossible_flag_must_agree_with_answers():
    raw = make_raw()
    qa = next(
        q for q in raw["data"][0]["paragraphs"][0]["qas"] if q["id"].endswith("__Governing Law")
    )
    qa["is_impossible"] = not qa["is_impossible"]
    with pytest.raises(DatasetError):
        parse_contracts(raw, CATEGORIES)


def test_split_is_deterministic_family_level_and_leak_free():
    records = parse_contracts(make_raw(), CATEGORIES)
    first = assign_splits(records)
    second = assign_splits(records)
    assert [r.split for r in first] == [r.split for r in second]
    assert {r.split for r in first} == {"dev", "eval"}
    by_family: dict[str, set[str]] = {}
    for record in first:
        by_family.setdefault(record.family_key, set()).add(record.split)
    assert all(len(v) == 1 for v in by_family.values())
    assert len(by_family) == 170
    manifest = manifest_from_records(first, CATEGORIES)
    assert manifest["counts"]["documents"] == 510
    assert "text" not in manifest["documents"][0]
    assert manifest["counts"]["eval_documents"] == len([r for r in first if r.split == "eval"])
    check_manifest(first, manifest)


def test_duplicate_text_cannot_split_even_with_different_family_prefix():
    records = parse_contracts(make_raw(), CATEGORIES)
    records[1].text_sha256 = records[0].text_sha256
    records[1].family_key = "differentcompany"
    assigned = assign_splits(records)
    assert assigned[0].split == assigned[1].split


def test_committed_manifest_is_consistent_and_contains_no_text():
    manifest = json.loads(
        (ROOT / "data" / "manifests" / "split_manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["split_seed"] == 20261219
    assert manifest["counts"]["documents"] == 510
    assert manifest["counts"]["eval_documents"] == 149
    assert manifest["counts"]["dev_documents"] == 361
    assert manifest["counts"]["families"] == 459
    assert manifest["categories"] == [c.id for c in CATEGORIES]
    by_family: dict[str, set[str]] = {}
    for doc in manifest["documents"]:
        assert len(doc["text_sha256"]) == 64
        by_family.setdefault(doc["family_key"], set()).add(doc["split"])
    assert all(len(v) == 1 for v in by_family.values())
    assert len({d["document_id"] for d in manifest["documents"]}) == 510
    assert all("text" not in set(d) for d in manifest["documents"])


def test_real_manifest_checksum_matches_current_raw_if_downloaded():
    raw_path = ROOT / "data" / "raw" / "CUADv1.json"
    if not raw_path.exists():
        pytest.skip("raw CUAD not downloaded in this environment")
    raw = json.loads(raw_path.read_text(encoding="utf-8"))
    records = assign_splits(parse_contracts(raw, CATEGORIES))
    manifest = json.loads(
        (ROOT / "data" / "manifests" / "split_manifest.json").read_text(encoding="utf-8")
    )
    check_manifest(records, manifest)


def test_max_limits_from_real_stats_are_sane():
    stats = json.loads(
        (ROOT / "data" / "manifests" / "dataset_stats.json").read_text(encoding="utf-8")
    )
    assert stats["raw"]["answer_span_mismatches"] == 0
    assert stats["raw"]["documents"] == 510
    assert stats["raw"]["unique_labels"] == 41
    assert stats["split"]["family_overlap"] == 0
    assert stats["rejection_reason_coverage"]["with_explicit_reason"] == 31


# ---- prediction / span validation ---------------------------------------------------------


def test_exact_span_valid_and_rewritten_quote_rejected():
    text = "The Company shall not assign this Agreement without prior written consent."
    start = text.index("shall not assign")
    span = EvidenceSpan(
        quote=text[start : start + len("shall not assign")],
        start=start,
        end=start + len("shall not assign"),
        confidence=0.9,
    )
    assert validate_span(text, span) == []
    for bad in (
        EvidenceSpan(quote=" shall not assign", start=start, end=start + 17, confidence=0.9),
        EvidenceSpan(quote=text[start : start + 16], start=start, end=start + 15, confidence=0.9),
        EvidenceSpan(quote="absent", start=999, end=1006, confidence=0.9),
        EvidenceSpan(
            quote=text[start : start + 15], start=start + 1, end=start + 16, confidence=0.9
        ),
    ):
        assert validate_span(text, bad), bad


def test_present_requires_exact_support_and_abstention_is_clean():
    text = "Nothing about the clause is here."
    assert validate_prediction(text, abstention("governing_law", "not sure")) == []
    bad_positive = Prediction(
        category_id="governing_law", present=True, evidence=[], abstain=False, confidence=0.9
    )
    assert any("requires" in e for e in validate_prediction(text, bad_positive))
    fabricate = Prediction(
        category_id="governing_law",
        present=True,
        evidence=[EvidenceSpan(quote="made up", start=0, end=7, confidence=0.9)],
        abstain=False,
        confidence=0.9,
    )
    assert any("does not equal" in e for e in validate_prediction(text, fabricate))
    contradictory = Prediction(
        category_id="governing_law",
        present=True,
        evidence=[EvidenceSpan(quote="Nothing", start=0, end=7, confidence=0.9)],
        abstain=True,
        confidence=0.1,
    )
    assert validate_prediction(text, contradictory)


def test_absent_prediction_must_not_carry_evidence():
    text = "The laws of Example apply."
    ev = EvidenceSpan(quote="The laws of Example", start=0, end=18, confidence=0.5)
    p = Prediction(
        category_id="governing_law", present=False, evidence=[ev], abstain=False, confidence=0.1
    )
    assert validate_prediction(text, p)


def test_span_end_must_be_inside_text():
    text = "short"
    ev = EvidenceSpan(quote="short", start=0, end=6, confidence=0.9)
    assert validate_span(text, ev)
