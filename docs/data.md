# Data card — CUAD v1 and the ClauseLab subset

This document describes the public dataset actually inspected for ClauseLab, how it was verified, and how it was reduced to a contract-level evaluation set. Companion machine-readable evidence: [`dataset_stats.json`](../data/manifests/dataset_stats.json), [`cuad_provenance.json`](../data/manifests/cuad_provenance.json) and [`split_manifest.json`](../data/manifests/split_manifest.json).

## Source and license verification

- Dataset: **CUAD — Contracts Understanding Atticus Dataset v1** (The Atticus Project, Inc.; NeurIPS 2021).
- Official repository: <https://github.com/The-Atticus-Project/cuad>.
- Official dataset page: <https://www.atticusprojectai.org/cuad> (shows a **CC BY 4.0** badge).
- Official legal page: <https://www.atticusprojectai.org/legal/> (pairs “CUAD” with the CC BY 4.0 link <https://creativecommons.org/licenses/by/4.0/>). Both checked on 2026-12-19.
- Citation: Hendrycks, Burns, Chen and Ball, *CUAD: An Expert-Annotated NLP Dataset for Legal Contract Review*, NeurIPS 2021, <https://arxiv.org/abs/2103.06268>.
- Pinned source commit: `67faa0e6023b04fcaae6cc09497ab00e5d63a2a2`; download: <https://raw.githubusercontent.com/The-Atticus-Project/cuad/67faa0e6023b04fcaae6cc09497ab00e5d63a2a2/data.zip>.
- Archive SHA-256: `f8161d18bea4e9c05e78fa6dda61c19c846fb8087ea969c172753bc2f45b999a`; 18,309,308 bytes. JSON member `CUADv1.json` SHA-256: `ed0b77d85bdf4014d7495800e8e4a70565b48ee6f8a2e5dca9cf8655dbf10eae`; 40,128,638 bytes. Retrieved 2026-12-19T15:39:03Z.
- Attribution: © The Atticus Project, Inc. — CUAD v1, licensed CC BY 4.0. ClauseLab code is MIT-licensed; CUAD data/annotations and excerpts remain under **CC BY 4.0** and are not relicensed. See [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).
- What we changed for this use: selected 10 of 41 labels, converted answers to contract-level presence labels, derived a family-level split, and included a few attributed excerpts under `data/samples/` for the UI demos. We did not rewrite contract text. No legal advice is offered.

## What is actually in the download

The download is the SQuAD-style `CUADv1.json`, not one text file per contract. Top-level keys are `version` and `data`. The observed version is `aok_v1.0`.

```text
data: list of 510 documents
  title: str                         e.g. "ACME_..._DISTRIBUTOR AGREEMENT"
  paragraphs: list of exactly 1
    context: str                     full contract text, immutable
    qas: list of 41                   one per CUAD clause category
      id: str                       "<title>__<Clause Label>"
      question: str                  natural-language question (details for one category)
      is_impossible: bool           true when no answer exists for this category
      answers: [] or [{text, answer_start}]   answer spans in context
```

Checks made over every QA pair and answer in the raw JSON:

| Check | Observed |
|---|---:|
| Documents | 510 |
| Paragraphs per document | 1 |
| QA pairs per document | 41 |
| QA pairs total | 20,910 |
| `is_impossible: true` | 14,208 |
| QA pairs with answers | 6,702 |
| Answer spans | 13,823 |
| Answer spans where `text[answer_start:answer_start+len(text)] != text` | 0 |
| Unique CUAD labels | 41 |
| Contract text length, characters | 645–338,211 |
| Total text characters | 26,807,133 |

Observed relationship: `answers` is empty exactly when `is_impossible` is true. There are no negative answer texts to interpret: an impossible question is a contract-category negative. The question text repeats the clause definition; labels come from the stable suffix of `id`, not from parsing the wording. A dataset quirk is that qa-id spelling is title-cased differently from the web CSV (e.g. `Change Of Control` in ids vs. “Change of Control” in `category_descriptions.csv`); `config/categories.json` stores the exact id suffix in `cuad_label`.

## Contract-level gold and evaluation unit

For each selected category and contract, gold `present = true` when the QA pair has at least one answer. Its evidence is the tuple of SQuAD answer spans after exact-slice validation. Duplicate `(start, end)` spans are collapsed; no text is altered. A gold positive may have several spans, possibly overlapping. Multiple separate answer snippets are evidence for one contract-level label; a predictor only needs to find at least one exact overlapping span for an evidence hit. Several CUAD categories ask for a value (e.g. governing-law state, warranty duration); ClauseLab evaluates **presence of the annotated clause**, not whether a generated answer names the correct state or duration.

The evaluation unit is `(document_id, category_id)`, so the frozen eval split has `149 × 10 = 1,490` items. The dataset has 2 negatives for every 1 positive: most gold labels on a contract are absent.

## The ten frozen categories

Selected after counting positives and inspecting how the questions are phrased on the **dev** split only. Selection was not tuned on eval. Config: [`config/categories.json`](../config/categories.json).

| Category id | CUAD label (qa-id suffix) | Positives / 510 | Dev pos | Eval pos | Eval neg | Gold answer spans | Why selected |
|---|---|---:|---:|---:|---:|---:|---|
| `governing_law` | Governing Law | 437 | 303 | 134 | 15 | 464 | High-frequency, concrete and legally central; the phrasing varies a lot across contracts. |
| `anti_assignment` | Anti-Assignment | 374 | 261 | 113 | 36 | 654 | Common negotiating point; requires reading consent or notice language rather than one exact phrase. |
| `change_of_control` | Change Of Control | 121 | 88 | 33 | 116 | 253 | Frequent M&A-adjacent term and a useful lexical trap: merger language can appear without a change-of-control right. |
| `exclusivity` | Exclusivity | 180 | 123 | 57 | 92 | 410 | Yes/no commercial commitment with a common negation trap (non-exclusive wording). |
| `non_compete` | Non-Compete | 119 | 83 | 36 | 113 | 259 | Legally salient restriction with varied natural-language phrasing and many negatives. |
| `cap_on_liability` | Cap On Liability | 275 | 192 | 83 | 66 | 672 | Key commercial risk term; tests whether the harness finds limitation-of-liability language rather than a literal word. |
| `termination_for_convenience` | Termination For Convenience | 183 | 130 | 53 | 96 | 246 | Frequent, outcome-relevant right; often expressed as 'without cause' or unilateral notice rather than 'for convenience'. |
| `notice_period_to_terminate_renewal` | Notice Period To Terminate Renewal | 111 | 80 | 31 | 118 | 122 | Narrow but concrete timing question that requires linking a notice with renewal (a harder lexical baseline). |
| `most_favored_nation` | Most Favored Nation | 28 | 14 | 14 | 135 | 38 | Rare, high-specificity clause; tests the limits of a lexical baseline and small-positive-class reporting. |
| `warranty_duration` | Warranty Duration | 75 | 55 | 20 | 129 | 176 | Concrete duration question and a lower-prevalence category; a good source of ambiguous numeric spans. |

Eval positives total **574 / 1,490** items (38.5%); dev positives total 1329 / 3,610 (36.8%). All ten categories have both positive and negative examples in both splits; the rarest eval positive class is Most Favored Nation at 14 contracts.

## Rejected categories (all 31 remaining labels)

Every other CUAD label was considered and is recorded here with a short reason. Counts are positive documents among all 510; the same ordering used by the official dataset is not relevant.

| CUAD label | Positive docs | Why not selected |
|---|---:|---|
| Document Name | 510 | administrative metadata (contract title), not a substantive clause |
| Parties | 509 | administrative metadata (party names), not a substantive obligation |
| Agreement Date | 470 | administrative metadata (signing date) |
| Expiration Date | 413 | administrative duration metadata; notification timing is covered by the chosen renewal-notice category |
| Effective Date | 390 | administrative metadata (effective date) |
| License Grant | 255 | very broad licensing category (255 positives); would dominate and overlap licensing subtopics |
| Audit Rights | 214 | omitted: distinct but lower priority for the chosen commercial-terms review set |
| Post-Termination Services | 182 | omitted: overlaps the termination cluster already represented |
| Renewal Term | 176 | overlaps the chosen Notice Period To Terminate Renewal category; kept one renewal-related category |
| Insurance | 166 | omitted: operational requirement rather than the negotiation focus of this demo |
| Revenue/Profit Sharing | 166 | omitted: financial-economics category, lower priority for this clause-review scope |
| Minimum Commitment | 165 | omitted: ordering-commitment category; left out for balance with broader commercial terms |
| Non-Transferable License | 138 | licensing subtopic; overlaps the omitted licensing cluster |
| Ip Ownership Assignment | 124 | important but broad IP-ownership category; left for a separate IP-focused expansion |
| Uncapped Liability | 111 | the complement of chosen Cap On Liability; including both would duplicate one risk area |
| Covenant Not To Sue | 100 | omitted: narrower litigation-related concept (100/510) |
| Rofr/Rofo/Rofn | 85 | omitted: several related right-of-first-refusal variants make this label noisy; deferred |
| Volume Restriction | 82 | omitted: overlaps Minimum Commitment and is rarer |
| Competitive Restriction Exception | 76 | a carveout that only makes sense alongside a restriction; the core restrictions were selected instead |
| Irrevocable Or Perpetual License | 70 | licensing subtopic omitted for balance |
| Liquidated Damages | 61 | omitted: narrow remedies category with annotation subtlety |
| Affiliate License-Licensee | 59 | licensing subtopic with only 59 positive contracts |
| No-Solicit Of Employees | 59 | substantive restriction omitted to keep the set balanced (59/510 positive contracts) |
| Joint Ip Ownership | 46 | narrow IP-ownership subtopic with 46 positive contracts |
| Non-Disparagement | 38 | omitted: lower prevalence (38/510) and narrower review value |
| No-Solicit Of Customers | 34 | substantive restriction omitted to keep the set balanced; overlaps Exclusivity and Non-Compete in purpose |
| Third Party Beneficiary | 32 | omitted: lower prevalence (32/510) |
| Affiliate License-Licensor | 23 | licensing subtopic with only 23 positive contracts |
| Unlimited/All-You-Can-Eat-License | 17 | narrow licensing subtopic with only 17 positive contracts |
| Price Restrictions | 15 | omitted: only 15 positive contracts; too small for stable per-category estimates |
| Source Code Escrow | 13 | only 13 positive contracts; too small for stable per-category estimates |

The full 41-label machine-readable table, including per-split counts, is in [`dataset_stats.json`](../data/manifests/dataset_stats.json).

## Deterministic contract-family split

- Seed: **20261219**. Eval fraction: **0.30** of families.
- Family proxy: the normalized prefix of the title before the first `_` (the SEC filer/company name). Titles without an underscore become their own family using the full normalized title. We also union contracts with identical text hashes. This catches the one duplicated context pair. This is a conservative proxy, not a legal corporate-structure graph.
- Algorithm: sort family groups, `random.Random(20261219).shuffle(groups)`, put the first `floor(0.30 × 459) = 137` families in eval; every remaining family is dev. Document ids are `cuad_` + the first 16 hex chars of SHA-256(title); text hashes are SHA-256 of the exact Python `str` context encoded as UTF-8.
- Result: **361 dev** documents (322 families) and **149 eval** documents (137 families). Family overlap: **0**. No family appears on both sides.
- The split was frozen (manifest committed) before the final baseline eval run. We did not tune on eval. The eval split was not used to pick categories, patterns or thresholds; dev was used for baseline threshold selection. After the first and only baseline eval run we only inspected errors for qualitative error analysis; the predictor thresholds were not changed on eval.
- Manifest: [`data/manifests/split_manifest.json`](../data/manifests/split_manifest.json) contains id, title, family key, split, text hash, text length and gold-positive category ids — no contract text. Regenerate with `python scripts/build_manifest.py` (add `--check` to compare a fresh build).

## Reproducing the raw download and manifest

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
.\.venv\Scripts\python.exe -m pip install -e . --no-deps
.\.venv\Scripts\python.exe scripts/fetch_cuad.py
.\.venv\Scripts\python.exe scripts/build_manifest.py --check
```

`scripts/fetch_cuad.py` pins the official raw.githubusercontent URL to the commit above, checks the archive and JSON SHA-256 and sizes, and writes `data/manifests/cuad_provenance.json` (URL, retrieval time, checksums, license evidence). The raw files land under `data/raw/`, which is gitignored. `scripts/build_manifest.py` parses the raw data, validates every selected answer span, applies the seeded split and writes the manifest and stats. Neither script mutates the raw context.

## Limitations and responsible reading

- **Not legal advice.** ClauseLab is a research/portfolio demo. It does not provide legal conclusions and has no lawyer review.
- **CUAD is a 2021 benchmark** and may be in the pretraining data of later LLMs. This design cannot rule that out. No generalization, contamination-free, or universal-accuracy claim is made; metrics describe only the selected CUAD subset and this split.
- **Selection bias.** Ten of 41 labels were chosen partly for frequency and programmatic usefulness. The remaining 31 are not represented. The eval set is only 149 contracts and certain classes have 14–20 positives, so per-category estimates are noisy.
- **Gold is annotated answers, not complete clause boundaries.** For evaluation, overlap with any gold answer span counts as an evidence hit. Exact boundary agreement is tracked separately and is strict. This rewards finding the relevant snippet, not delineating exactly the legally complete clause.
- **Family proxy is heuristic.** Same normalized company prefix + identical text are grouped; subsidiaries or amendments under unrelated filers might not be. It is deliberately conservative (over-groups same-company contracts).
- **No gold answer-content grading.** A positive prediction with an overlapping evidence span is not graded on whether its explanation or classification reasoning is fully legally correct.
- **Duplicated context**: one pair shares the exact same context (509 unique contexts of 510) and is kept in one family/split.
- **License**: CC BY 4.0 requires attribution and indication of changes; see THIRD_PARTY_NOTICES.md. This repository does not redistribute the raw dataset. Short quoted excerpts in data/samples are attributed.

