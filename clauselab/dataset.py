"""CUAD ingestion, span validation, deterministic family split and dataset statistics."""

from __future__ import annotations

import hashlib
import json
import random
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from .categories import Category

DEFAULT_SEED = 20261219
DEFAULT_EVAL_FRACTION = 0.30
EXPECTED_DOCUMENTS = 510
EXPECTED_QUESTIONS_PER_DOCUMENT = 41


class DatasetError(ValueError):
    """The raw CUAD shape or an annotation failed integrity checks."""


@dataclass(frozen=True)
class GoldEvidence:
    quote: str
    start: int
    end: int


@dataclass(frozen=True)
class GoldLabel:
    present: bool
    evidence: tuple[GoldEvidence, ...] = ()


@dataclass
class ContractRecord:
    document_id: str
    title: str
    family_key: str
    text: str
    text_sha256: str
    text_length: int
    labels: dict[str, GoldLabel]
    split: str = ""


@dataclass(frozen=True)
class RawQuestion:
    label: str
    qid: str
    question: str
    is_impossible: bool
    answers: tuple[dict[str, Any], ...]


@dataclass
class RawDocument:
    title: str
    context: str
    questions: list[RawQuestion]
    paragraph_count: int
    field_notes: dict[str, Any] = field(default_factory=dict)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def document_id_for(title: str) -> str:
    """Stable public id derived from the unique CUAD title (not from array position)."""
    return "cuad_" + hashlib.sha256(title.encode("utf-8")).hexdigest()[:16]


def family_key_for(title: str) -> str:
    """Conservative document-family proxy: the normalized SEC filer prefix.

    Almost all CUAD titles begin with the filing company before the first '_'
    (e.g. 'ACMEINC_09_09_1999-EX-10-...'). We normalize that prefix and keep
    every title with the same prefix together. The 23 titles without an
    underscore become their own family (their normalized title).
    """
    prefix = title.split("_", 1)[0]
    ascii_prefix = unicodedata.normalize("NFKD", prefix).encode("ascii", "ignore").decode()
    key = re.sub(r"[^a-z0-9]+", "", ascii_prefix.lower())
    if not key:
        key = "untitled" + hashlib.sha256(title.encode("utf-8")).hexdigest()[:12]
    return key


def load_raw_cuad(path: str | Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as handle:
        raw = json.load(handle)
    if not isinstance(raw, dict) or not isinstance(raw.get("data"), list):
        raise DatasetError("CUAD JSON must be an object with a 'data' list")
    return raw


def parse_raw_documents(raw: dict[str, Any]) -> list[RawDocument]:
    """Read the real SQuAD-style shape without assuming undocumented fields."""
    docs: list[RawDocument] = []
    for index, doc in enumerate(raw["data"]):
        title = doc.get("title")
        paragraphs = doc.get("paragraphs")
        if not isinstance(title, str) or not isinstance(paragraphs, list):
            raise DatasetError(f"document {index}: title/paragraphs missing")
        if len(paragraphs) != 1:
            raise DatasetError(f"{title!r}: expected exactly one paragraph, got {len(paragraphs)}")
        paragraph = paragraphs[0]
        context = paragraph.get("context")
        qas = paragraph.get("qas")
        if not isinstance(context, str) or not isinstance(qas, list):
            raise DatasetError(f"{title!r}: context/qas missing")
        questions: list[RawQuestion] = []
        for qa in qas:
            qid = qa.get("id")
            if not isinstance(qid, str) or "__" not in qid:
                raise DatasetError(f"{title!r}: malformed qa id {qid!r}")
            label = qid.rsplit("__", 1)[1]
            questions.append(
                RawQuestion(
                    label=label,
                    qid=qid,
                    question=str(qa.get("question", "")),
                    is_impossible=bool(qa.get("is_impossible", False)),
                    answers=tuple(qa.get("answers") or []),
                )
            )
        docs.append(
            RawDocument(
                title=title, context=context, questions=questions, paragraph_count=len(paragraphs)
            )
        )
    return docs


def _gold_evidence(
    text: str, answers: tuple[dict[str, Any], ...], *, where: str
) -> tuple[GoldEvidence, ...]:
    evidence: list[GoldEvidence] = []
    seen: set[tuple[int, int]] = set()
    for answer in answers:
        quote = answer.get("text")
        start = answer.get("answer_start")
        if not isinstance(quote, str) or not isinstance(start, int) or isinstance(start, bool):
            raise DatasetError(f"{where}: answer must have text and integer answer_start")
        end = start + len(quote)
        if not quote:
            raise DatasetError(f"{where}: empty answer text")
        if start < 0 or end > len(text):
            raise DatasetError(f"{where}: span [{start}, {end}) is out of bounds")
        if text[start:end] != quote:
            raise DatasetError(f"{where}: answer text does not match text[start:end]")
        if (start, end) not in seen:
            seen.add((start, end))
            evidence.append(GoldEvidence(quote=quote, start=start, end=end))
    return tuple(evidence)


def parse_contracts(raw: dict[str, Any], categories: tuple[Category, ...]) -> list[ContractRecord]:
    """Convert selected CUAD questions to contract-level gold labels, validating every span."""
    docs = parse_raw_documents(raw)
    if len(docs) != EXPECTED_DOCUMENTS:
        raise DatasetError(f"Expected {EXPECTED_DOCUMENTS} documents, got {len(docs)}")
    by_label = {c.cuad_label: c for c in categories}
    records: list[ContractRecord] = []
    seen_ids: set[str] = set()
    for doc in docs:
        if len(doc.questions) != EXPECTED_QUESTIONS_PER_DOCUMENT:
            raise DatasetError(
                f"{doc.title!r}: expected {EXPECTED_QUESTIONS_PER_DOCUMENT} qas, got {len(doc.questions)}"
            )
        labels: dict[str, GoldLabel] = {}
        for q in doc.questions:
            category = by_label.get(q.label)
            if category is None:
                continue
            if category.id in labels:
                raise DatasetError(f"{doc.title!r}: duplicate category {q.label!r}")
            evidence = _gold_evidence(doc.context, q.answers, where=f"{doc.title!r}::{q.label}")
            if q.is_impossible == bool(evidence):
                raise DatasetError(f"{doc.title!r}::{q.label}: is_impossible and answers disagree")
            labels[category.id] = GoldLabel(present=bool(evidence), evidence=evidence)
        missing = [c.cuad_label for c in categories if c.id not in labels]
        if missing:
            raise DatasetError(f"{doc.title!r}: missing selected categories: {missing}")
        document_id = document_id_for(doc.title)
        if document_id in seen_ids:
            raise DatasetError(f"document id collision for {doc.title!r}")
        seen_ids.add(document_id)
        records.append(
            ContractRecord(
                document_id=document_id,
                title=doc.title,
                family_key=family_key_for(doc.title),
                text=doc.context,
                text_sha256=sha256_text(doc.context),
                text_length=len(doc.context),
                labels=labels,
            )
        )
    return records


def _union_find_groups(records: list[ContractRecord]) -> list[list[int]]:
    parent = list(range(len(records)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    by_family: dict[str, int] = {}
    by_text: dict[str, int] = {}
    for i, record in enumerate(records):
        if record.family_key in by_family:
            union(i, by_family[record.family_key])
        else:
            by_family[record.family_key] = i
        if record.text_sha256 in by_text:
            union(i, by_text[record.text_sha256])
        else:
            by_text[record.text_sha256] = i
    groups: dict[int, list[int]] = defaultdict(list)
    for i in range(len(records)):
        groups[find(i)].append(i)
    return list(groups.values())


def assign_splits(
    records: list[ContractRecord],
    *,
    seed: int = DEFAULT_SEED,
    eval_fraction: float = DEFAULT_EVAL_FRACTION,
) -> list[ContractRecord]:
    """Assign whole document families to dev/eval with a fixed seeded shuffle."""
    groups = _union_find_groups(records)
    groups.sort(key=lambda members: min(records[i].family_key for i in members))
    random.Random(seed).shuffle(groups)
    eval_groups = int(len(groups) * eval_fraction)
    if eval_groups < 1 or eval_groups >= len(groups):
        raise DatasetError("eval fraction leaves an empty split")
    eval_indices = {i for group in groups[:eval_groups] for i in group}
    return [
        replace(record, split="eval" if i in eval_indices else "dev")
        for i, record in enumerate(records)
    ]


def manifest_from_records(
    records: list[ContractRecord],
    categories: tuple[Category, ...],
    *,
    seed: int = DEFAULT_SEED,
    eval_fraction: float = DEFAULT_EVAL_FRACTION,
) -> dict[str, Any]:
    """Small, source-controlled split manifest without contract text."""
    ordered = sorted(records, key=lambda r: r.document_id)
    families: dict[str, set[str]] = defaultdict(set)
    for record in ordered:
        families[record.family_key].add(record.split)
    leaking = sorted(k for k, v in families.items() if len(v) > 1)
    if leaking:
        raise DatasetError(f"families cross splits: {leaking[:5]}")
    if any(r.split not in {"dev", "eval"} for r in ordered):
        raise DatasetError("every document needs a dev/eval split")
    docs = [
        {
            "document_id": r.document_id,
            "title": r.title,
            "family_key": r.family_key,
            "split": r.split,
            "text_sha256": r.text_sha256,
            "text_length": r.text_length,
            "gold_positive_categories": [c.id for c in categories if r.labels[c.id].present],
        }
        for r in ordered
    ]
    return {
        "schema_version": 1,
        "dataset": "CUAD v1",
        "split_seed": seed,
        "eval_fraction": eval_fraction,
        "split_unit": "document family (union by normalized filer prefix and identical text)",
        "split_method": "sorted family keys; random.Random(seed).shuffle; first floor(eval_fraction * n_families) families are eval",
        "categories": [c.id for c in categories],
        "counts": {
            "documents": len(ordered),
            "families": len(families),
            "dev_documents": sum(r.split == "dev" for r in ordered),
            "eval_documents": sum(r.split == "eval" for r in ordered),
            "dev_families": len({r.family_key for r in ordered if r.split == "dev"}),
            "eval_families": len({r.family_key for r in ordered if r.split == "eval"}),
        },
        "documents": docs,
    }


def check_manifest(records: list[ContractRecord], manifest: dict[str, Any]) -> None:
    """Fail if the manifest no longer matches the parsed records."""
    by_id = {r.document_id: r for r in records}
    entries = {d["document_id"]: d for d in manifest["documents"]}
    if set(by_id) != set(entries):
        raise DatasetError("manifest document ids do not match parsed CUAD")
    for doc_id, record in by_id.items():
        entry = entries[doc_id]
        if record.text_sha256 != entry["text_sha256"] or record.text_length != entry["text_length"]:
            raise DatasetError(f"manifest text hash mismatch for {doc_id}")
        if record.split != entry["split"]:
            raise DatasetError(f"manifest split mismatch for {doc_id}")
        expected_pos = [c for c in record.labels if record.labels[c].present]
        if sorted(expected_pos) != sorted(entry.get("gold_positive_categories", expected_pos)):
            raise DatasetError(f"manifest labels mismatch for {doc_id}")


REJECTION_REASONS: dict[str, str] = {
    "Document Name": "administrative metadata (contract title), not a substantive clause",
    "Parties": "administrative metadata (party names), not a substantive obligation",
    "Agreement Date": "administrative metadata (signing date)",
    "Effective Date": "administrative metadata (effective date)",
    "Expiration Date": "administrative duration metadata; notification timing is covered by the chosen renewal-notice category",
    "Renewal Term": "overlaps the chosen Notice Period To Terminate Renewal category; kept one renewal-related category",
    "No-Solicit Of Customers": "substantive restriction omitted to keep the set balanced; overlaps Exclusivity and Non-Compete in purpose",
    "Competitive Restriction Exception": "a carveout that only makes sense alongside a restriction; the core restrictions were selected instead",
    "No-Solicit Of Employees": "substantive restriction omitted to keep the set balanced (59/510 positive contracts)",
    "Non-Disparagement": "omitted: lower prevalence (38/510) and narrower review value",
    "Rofr/Rofo/Rofn": "omitted: several related right-of-first-refusal variants make this label noisy; deferred",
    "Revenue/Profit Sharing": "omitted: financial-economics category, lower priority for this clause-review scope",
    "Price Restrictions": "omitted: only 15 positive contracts; too small for stable per-category estimates",
    "Minimum Commitment": "omitted: ordering-commitment category; left out for balance with broader commercial terms",
    "Volume Restriction": "omitted: overlaps Minimum Commitment and is rarer",
    "Ip Ownership Assignment": "important but broad IP-ownership category; left for a separate IP-focused expansion",
    "Joint Ip Ownership": "narrow IP-ownership subtopic with 46 positive contracts",
    "License Grant": "very broad licensing category (255 positives); would dominate and overlap licensing subtopics",
    "Non-Transferable License": "licensing subtopic; overlaps the omitted licensing cluster",
    "Affiliate License-Licensor": "licensing subtopic with only 23 positive contracts",
    "Affiliate License-Licensee": "licensing subtopic with only 59 positive contracts",
    "Unlimited/All-You-Can-Eat-License": "narrow licensing subtopic with only 17 positive contracts",
    "Irrevocable Or Perpetual License": "licensing subtopic omitted for balance",
    "Source Code Escrow": "only 13 positive contracts; too small for stable per-category estimates",
    "Post-Termination Services": "omitted: overlaps the termination cluster already represented",
    "Audit Rights": "omitted: distinct but lower priority for the chosen commercial-terms review set",
    "Uncapped Liability": "the complement of chosen Cap On Liability; including both would duplicate one risk area",
    "Liquidated Damages": "omitted: narrow remedies category with annotation subtlety",
    "Insurance": "omitted: operational requirement rather than the negotiation focus of this demo",
    "Covenant Not To Sue": "omitted: narrower litigation-related concept (100/510)",
    "Third Party Beneficiary": "omitted: lower prevalence (32/510)",
}


def compute_dataset_stats(
    raw: dict[str, Any],
    records: list[ContractRecord],
    categories: tuple[Category, ...],
) -> dict[str, Any]:
    """Describe the real raw shape, answerability, and all category counts/split counts."""
    selected_by_label = {c.cuad_label: c for c in categories}
    raw_docs = raw["data"]
    label_stats: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"positive_documents": 0, "answers": 0}
    )
    total_qas = 0
    impossible = 0
    answer_count = 0
    mismatches = 0
    examples_bad: list[str] = []
    for doc in raw_docs:
        for paragraph in doc["paragraphs"]:
            text = paragraph["context"]
            for qa in paragraph["qas"]:
                total_qas += 1
                label = qa["id"].rsplit("__", 1)[1]
                answers = qa.get("answers") or []
                if qa.get("is_impossible"):
                    impossible += 1
                if answers:
                    label_stats[label]["positive_documents"] += 1
                    label_stats[label]["answers"] += len(answers)
                    answer_count += len(answers)
                    for answer in answers:
                        s = answer["answer_start"]
                        if text[s : s + len(answer["text"])] != answer["text"]:
                            mismatches += 1
                            if len(examples_bad) < 3:
                                examples_bad.append(f"{doc['title']}::{label}@{s}")
    selected_ids = {c.id for c in categories}
    all_categories: list[dict[str, Any]] = []
    for label, stat in sorted(
        label_stats.items(), key=lambda kv: (-kv[1]["positive_documents"], kv[0])
    ):
        cat = selected_by_label.get(label)
        is_selected = cat is not None and cat.id in selected_ids
        all_categories.append(
            {
                "cuad_label": label,
                "selected": is_selected,
                "category_id": cat.id if is_selected else None,
                "positive_documents": stat["positive_documents"],
                "negative_documents": len(raw_docs) - stat["positive_documents"],
                "answer_spans": stat["answers"],
                "reason": cat.selection_rationale
                if is_selected
                else REJECTION_REASONS.get(label, "not selected"),
            }
        )
    missing = [c.cuad_label for c in categories if c.cuad_label not in label_stats]
    if missing:
        raise DatasetError(f"selected labels absent from raw data: {missing}")

    per_split: dict[str, dict[str, dict[str, int]]] = {}
    for split in ("dev", "eval"):
        split_records = [r for r in records if r.split == split]
        per_split[split] = {}
        for c in categories:
            pos = sum(1 for r in split_records if r.labels[c.id].present)
            spans = sum(
                len(r.labels[c.id].evidence) for r in split_records if r.labels[c.id].present
            )
            per_split[split][c.id] = {
                "positive_documents": pos,
                "negative_documents": len(split_records) - pos,
                "answer_spans": spans,
            }

    return {
        "schema_version": 1,
        "dataset": "CUAD v1",
        "raw": {
            "top_level_keys": sorted(raw.keys()),
            "version": raw.get("version"),
            "documents": len(raw_docs),
            "paragraphs_per_document": sorted({len(d["paragraphs"]) for d in raw_docs}),
            "questions_per_document": sorted({len(d["paragraphs"][0]["qas"]) for d in raw_docs}),
            "qa_pairs": total_qas,
            "is_impossible_true": impossible,
            "qas_with_answers": total_qas - impossible,
            "answer_spans": answer_count,
            "answer_span_mismatches": mismatches,
            "answer_span_check": "text[answer_start:answer_start+len(text)] == text for every answer",
            "answer_span_mismatch_examples": examples_bad,
            "unique_labels": len(label_stats),
            "text_chars_total": sum(r.text_length for r in records),
            "text_chars_min": min(r.text_length for r in records),
            "text_chars_max": max(r.text_length for r in records),
        },
        "split": {
            "seed": DEFAULT_SEED,
            "eval_fraction": DEFAULT_EVAL_FRACTION,
            "documents": len(records),
            "dev_documents": sum(r.split == "dev" for r in records),
            "eval_documents": sum(r.split == "eval" for r in records),
            "families": len({r.family_key for r in records}),
            "dev_families": len({r.family_key for r in records if r.split == "dev"}),
            "eval_families": len({r.family_key for r in records if r.split == "eval"}),
            "family_overlap": 0,
        },
        "selected_categories": [
            {
                "id": c.id,
                "name": c.name,
                "cuad_label": c.cuad_label,
                "definition": c.definition,
                "answer_format": c.answer_format,
                "selection_rationale": c.selection_rationale,
                "all": {
                    "positive_documents": label_stats[c.cuad_label]["positive_documents"],
                    "negative_documents": len(raw_docs)
                    - label_stats[c.cuad_label]["positive_documents"],
                    "answer_spans": label_stats[c.cuad_label]["answers"],
                },
                "dev": per_split["dev"][c.id],
                "eval": per_split["eval"][c.id],
            }
            for c in categories
        ],
        "all_categories": all_categories,
        "rejection_reason_coverage": {
            "rejected_labels": sum(1 for x in all_categories if not x["selected"]),
            "with_explicit_reason": sum(
                1 for x in all_categories if not x["selected"] and x["reason"] != "not selected"
            ),
        },
    }
