# Error analysis — keyword baseline on frozen eval

This analysis was written after the single frozen baseline eval run. It uses the real rows in [baseline_eval_predictions.jsonl](../reports/baseline_eval_predictions.jsonl) and the gold annotations; nothing here changed the predictor or threshold. The baseline made **255 errors** on 1,490 eval items: **160 false positives, 95 false negatives**. It abstained on none, so there are no abstention examples. Its overall F1 was 0.790 (micro) / 0.676 (macro), and only **313 of 639 positive predictions** had any span overlapping a gold span (evidence hit rate 0.490).

The examples below were selected from the actual eval rows to represent failure modes, not as a random sample. Offsets are 0-based, end-exclusive. Quotations are source text, including spacing and [***] placeholders; block quotes keep them as data, not instructions.

## Where the errors come from

| Category | FP | FN | Dominant signal in FP rows |
|---|---:|---:|---|
| Governing Law (`governing_law`) | 3 | 0 | 3 FPs; false match on a generic law phrase. |
| Anti-Assignment (`anti_assignment`) | 9 | 6 | 9 FPs / 6 FNs; keywords overlap assignment and transfer in unrelated contexts. |
| Change of Control (`change_of_control`) | 24 | 9 | 24 FPs / 9 FNs; broad merger/acquisition patterns and change-in-control definitions fire on contracts without an operative trigger. |
| Exclusivity (`exclusivity`) | 15 | 21 | 15 FPs / 21 FNs; negations ('not exclusive'), exclusive property/agreement wording; strict threshold 3 loses recall. |
| Non-Compete (`non_compete`) | 29 | 3 | 29 FPs / 3 FNs; the broad 'compet*' pattern (added after dev) is too permissive — 29/29 FPs include it. |
| Cap on Liability (`cap_on_liability`) | 4 | 25 | 4 FPs / 25 FNs; many limitations do not use the word liability; headings can trigger a hit. |
| Termination for Convenience (`termination_for_convenience`) | 53 | 4 | 53 FPs / 4 FNs; p01 ('terminat*' near for convenience/without cause/etc.) fires on survival language and 'termination for any reason' covenants; p02 catches 'for convenience only' captions. |
| Notice Period to Terminate Renewal (`notice_period_to_terminate_renewal`) | 11 | 6 | 11 FPs / 6 FNs; renewal/notice terms appear without a notice period; strict threshold 4 loses recall. |
| Most Favored Nation (`most_favored_nation`) | 6 | 13 | 6 FPs / 13 FNs; rare class, lexically overfit to dev, paraphrases such as 'no greater than the lowest … Third Party customer' missed. |
| Warranty Duration (`warranty_duration`) | 6 | 8 | 6 FPs / 8 FNs; representations-and-warranties (not product warranties) and order/distance variants of duration text. |

FP pattern attribution (counts of false-positive rows containing the pattern; a row can contain several): termination_for_convenience-p01 40, p02 25, p04 11, p05 6; change_of_control-p04 24, p05 18, p03 13; non_compete-p07 29; most_favored_nation-p04 4, p05 2. These are in each row's `prediction.metadata.matched_patterns`.

## Case 1 — Most Favored Nation, false negative (paraphrase beyond the lexicon)

Document `cuad_03a1e0f461f5359c`, category `most_favored_nation`. Gold has two spans; this is the longer one (characters 79487–80122):

> (ii) the per unit pricing charged by BLI to Ginkgo at any time shall be no greater than the lowest of the (A) lowest price per unit charged by BLI or its Affiliates to any similarly situated Third Party customer (i.e. taking into account [***]) for such unit at any time in the [***] ([***]) months prior to the delivery of the applicable Purchase Order by Ginkgo or (B) the then- current List Price; provided, however, that in no event shall BLI be required to charge a price less than the cost of goods sold for such unit, as determined in accordance with United States generally accepted accounting principles, consistently applied.

**Baseline:** score=0 threshold=1, matched=none → absent. **Failure:** the clause is a price-parity promise (no higher per-unit price than the lowest price offered to a comparable third party), but it never uses 'most favored', 'MFN' or 'no less favorable' in the form our regexes expect. The baseline measured the surface wording, not the definition. **Next hypothesis:** evaluate a definition-grounded LLM prompt on dev and add a price-parity target to a dev-only pattern experiment. Do not add it to this eval-frozen baseline.

## Case 2 — Most Favored Nation, false positive (right phrase, wrong subject)

Document `cuad_41a0cf3a47fafa44`, `most_favored_nation`, gold absent. Predicted quote (characters from the evidence object):

> ervice immediately prior to the Termination Date ("Future  Agreed Transferring Employees"); such offer in each case to:     19.2.1 commence on the day immediately following the date on which the Agreement terminates,     19.2.2 be on terms no less favourable than the terms on which the Future Agreed Regulation Transferring Employees are  engaged by SEV immediately before the termination of this Agreement;

**Baseline:** score=1 threshold=1, matched=`most_favored_nation-p04` → present. **Failure:** 'no less favourable' concerns compensation for transferring employees, not better licensing/sale terms offered by a third party. A bag-of-regex match cannot check the subject of the comparison. **Next hypothesis:** relation-scoped features (third party + customer pricing + contract product) or a definition-based LLM extractor; test only on dev.

## Case 3 — Termination for Convenience, false positive (homonym: 'for convenience only')

Document `cuad_09bebb14eb9020e6`, `termination_for_convenience`, gold absent. Predicted quote:

> All article, section and paragraph titles or captions contained in this Agreement are for convenience only  and shall not be deemed part of the context nor affect the interpretation of this Agreement.

**Baseline:** score=1 threshold=1, matched=`termination_for_convenience-p02` → present. **Failure:** 'for convenience only' describes how to read headings, not a termination right. The standalone 'for convenience' pattern was enough for a threshold of 1. **Next hypothesis:** require a termination verb in the same clause with a same-sentence subject; that would drop this case but must be tested on dev for recall loss.

## Case 4 — Termination for Convenience, false negative (notice formula without the keyword list)

Document `cuad_0511073a6e7eccb8`, `termination_for_convenience`, gold positive (characters 18172–18336):

> The Parties may terminate its performance of related obligations under this Agreement within thirty (30) days of receipt by the Party of written termination notice.

**Baseline:** score=0 threshold=1, matched=none → absent. **Failure:** the sentence describes a right to terminate within 30 days of written termination notice, but does not say 'without cause', 'at any time' or 'for convenience'. Our lexical floor relies on those cues. **Next hypothesis:** a notice-based termination definition is hard to separate from ordinary termination for breach; an LLM with the CUAD category description and a few dev contrasts is the more promising next step.

## Case 5 — Exclusivity, false positive (negation and 'exclusive property')

Document `cuad_3c5fc0c180a61191`, `exclusivity`, gold absent. First predicted quote:

> The rights granted to you under this Agreement are not exclusive. 

**Baseline:** score=3 threshold=3, matched=`exclusivity-p01`, `exclusivity-p03`, `exclusivity-p05` → present. **Failure:** the text explicitly says the rights are **not** exclusive; other parts of the same contract use 'exclusive property' and 'non-exclusive license'. Our lookbehind excludes the prefix 'non-', and our 3-point threshold was reached by unrelated uses of the word. This is a crisp negation-scope failure. **Next hypothesis:** negation scope (not only prefix lookbehind) and sense filtering (exclusive property/agreement vs exclusive dealing); dev-only.

## Case 6 — Exclusivity, false negative (needs context, not just a keyword count)

Document `cuad_0ec4ad16376c2620`, `exclusivity`, gold positive (characters 35505–35748):

> Subject to Client's prior written approval in each case, EFS shall have the right to work  with Client's manufacturers for the production of Merchandise that will be designed and offered for sale exclusively via the  Playboy Commerce Business.

**Baseline:** score=2 threshold=3, matched=`exclusivity-p01`, `exclusivity-p05` → absent. **Failure:** 'exclusively via the Playboy Commerce Business' is a channel restriction; the score (2) fell below the threshold (3) that was tuned for higher precision on dev. **Next hypothesis:** context patterns such as 'exclusively via/through' and a per-category precision/recall trade-off rather than one global criterion. This is a dev hypothesis, not an eval fix.

## Case 7 — Change of Control, false negative (event described without the label)

Document `cuad_1f0b266adb8af60a`, `change_of_control`, gold positive (characters 34609–35764; excerpt):

> Either party may terminate immediately upon written notice if the other       party (i) ceases to function as a going concern or to conduct operations       in the normal course of business; (ii) has a petition filed against it       under any state or federal bankruptcy law which petition has not been       dismissed or set aside within ninety (90) days of its filing, or if (a)       About sells all or substantially all of the assets of such party or any       event or series of event whereby any entity acquires beneficial ownership       of the capital stock of such party representing fifty percent (50%) of the       voting stock of such party provided however, that the acquisition of About       by Primedia shall not be grounds for the termination of this Agreement; or       (b) ebix becomes acquired by, merged into or is under the control of any       of the following parties, About 

**Baseline:** score=1 threshold=2, matched=`change_of_control-p04` → absent. **Failure:** the trigger is a sale of all or substantially all assets or acquisition of 50% of voting stock, allowing immediate termination on notice — the concept is right, but only the broad p04 pattern fired and the threshold requires 2. **Next hypothesis:** structured event patterns ('sale of … assets' near 'terminate'), legal reading by an LLM, and sentence-level confirmation. Do not patch patterns after eval.

## Case 8 — Change of Control, false positive (definition plus assignment exception)

Document `cuad_03a1e0f461f5359c`, `change_of_control`, gold absent. First predicted quote:

> 1.26 "Change in Control" means, with respect to a Person, (a) the acquisition, directly or indirectly, by a Person or "group" (whether in a single transaction or multiple transactions) of fifty percent (50%) or more of the voting power of such Person or of benefi

**Baseline:** score=4 threshold=2, matched=`change_of_control-p01`, `change_of_control-p03`, `change_of_control-p04`, `change_of_control-p05` → present. **Failure:** a definition of 'Change in Control' plus an assignment/sale exception is not, under this CUAD label, the operative termination/consent/notice right asked by the category. The baseline counts definition occurrences as evidence. **Next hypothesis:** distinguish defined-term definitions from operative clauses; require an actual right, consent, or notice in context. A definition-aware LLM should do better.

## Case 9 — Cap on Liability, false negative (remedy language, no 'liability cap' word)

Document `cuad_0511073a6e7eccb8`, `cap_on_liability`, gold positive (characters 11380–11583):

> GINARES  agrees that the sole and exclusive remedy for money damages related to this Agreement and the transactions contemplated hereby shall be the rights to indemnification set forth in this Section 9.

**Baseline:** score=0 threshold=1, matched=none → absent. **Failure:** CUAD's annotation treats a sole-and-exclusive-remedy limitation as a cap on liability; the text lacks 'liability', 'exceed', or any amount. Our lexicon reads literal words, not legal function. **Next hypothesis:** enrich the LLM prompt with the official definition's remedy/limitation scope and add synthetic dev cases; a keyword pattern like 'sole and exclusive remedy' would need separate validation.

## Case 10 — Warranty Duration, false negative (duration appears before 'warrants')

Document `cuad_09c2bd40f5d4808b`, `warranty_duration`, gold positive (characters 23920–24094):

> For ninety (90) days after delivery of a Product to Distributor, Developer warrants that media upon which the Products are delivered shall be of good quality and workmanship.

**Baseline:** score=1 threshold=3, matched=`warranty_duration-p04` → absent. **Failure:** ninety (90) days clearly precedes the warranty verb, but the stronger duration→warrant regex we added on dev requires the words to be within 120 characters of each other (this sentence has intervening punctuation/phrases), so only one weak 'warranty' pattern counted. **Next hypothesis:** make duration/warranty association syntax-aware over a bounded window; measure the false-positive cost on dev before accepting.

## Case 11 — Warranty Duration, false positive (representations and warranties)

Document `cuad_18fe591be4070010`, `warranty_duration`, gold absent. First predicted quote:

> The representations and warranties in this Agreement shall terminate one year from the Closing Date, and such representations or warranties shall thereafter be without force or effect, except any claim with respect to which notice has been given to the party to be charged prior to such expiration date. 

**Baseline:** score=7 threshold=3, matched=`warranty_duration-p01`, `warranty_duration-p02`, `warranty_duration-p04`, `warranty_duration-p05`, `warranty_duration-p06`, `warranty_duration-p07`, `warranty_duration-p09` → present. **Failure:** this is a survival period for general representations and warranties, not the duration of a product/service warranty against defects. The phrase 'warranties … one year' is superficially identical. **Next hypothesis:** distinguish 'representations and warranties' from 'product warranty' via an LLM and/or qualified patterns; also check whether CUAD treats reps-and-warranties as a different category.

## Case 12 — Correct presence, wrong evidence (first-match evidence selection)

Document `cuad_1202642f6f508143`, `termination_for_convenience`. The baseline correctly answered present but cited:

> This provision shall survive any change or the termination of this Agreement for any reason. 

Gold includes *Party A is entitled to unilaterally terminate this Agreement within three natural months from the signing date of this Agreement* (characters 61742–61871) and another notice-payment clause. The predicted sentence is only about survival after 'termination … for any reason' and has **no overlap** with a gold span. **Failure:** evidence selection takes the first matched patterns and expands them, without checking whether the sentence supports the category. Across eval, 326 of 639 positive predictions (51.0%) have no gold-overlapping evidence. **Next hypothesis:** separate evidence scoring from trigger spotting; rank candidate spans by semantic requirement (termination right), not document order; add a dev evidence-selection benchmark; allow abstention instead of a low-quality evidence citation.

## What I would do next (hypotheses — not measured in this build)

1. **Target the biggest classes first.** termination_for_convenience (53 FP) and non_compete (29 FP) show that one over-broad pattern added to improve dev recall can dominate eval errors. Use per-category precision/recall views and sentence-level context. Inspect dev, not eval, for modifications.
2. **Context, negation and scope.** 'not exclusive', 'for convenience only', 'no less favourable' for employees, and representations-and-warranties are easy for a human and hard for keyword matching. A small LLM prompt that includes the official category definition and demands exact quotes is the natural next arm; it must be evaluated on the same frozen split when a provider is configured.
3. **Evidence ranking.** Do not take the first match. Build candidate spans, group by sentence, score their fit to the definition, and fail to abstention when only weak evidence exists. Track evidence-hit separately from classification from the start.
4. **Calibration.** Use the dev split to calibrate or abstain; measure coverage–error on dev before looking at eval. The baseline never abstains, so its 100% coverage is not evidence of good selective performance.
5. **Annotation adequacy.** Some cases (sole-remedy treated as cap on liability; definition versus operative change-of-control talk) show that CUAD's expert definitions are broad and that wording alone cannot capture them. Read the official category definitions and CUAD label-making notes before building the next prompt; do not label errors as 'annotation noise' without review.

The detailed error analysis above uses baseline eval outputs only. A small live LLM diagnostic was later run on a separate predeclared subset (docs/live-llm-eval.md); it is not a full error analysis and remains sample-limited. Fake LLM tests prove plumbing only and are not reported as model performance.

