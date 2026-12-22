---
type: epic
title: "Constraint intelligence and challenge set"
parent: initiative-substituterank
covers: ["CAP-6", "CAP-7", "E05"]
okrs: ["OKR-5", "OKR-6", "OKR-7"]
invariants: ["INV-2", "INV-3", "INV-4", "INV-6", "INV-10", "INV-11", "INV-12", "INV-13", "INV-14", "INV-15", "INV-22", "INV-24"]
sources: ["docs/bmad/initiative-substituterank/initiative-substituterank.md", "docs/bmad/initiative-substituterank/prd-substituterank/prd-substituterank.md", "docs/ARCHITECTURE.md", "docs/plans/TRAINING_PLAN.md", "docs/plans/BENCHMARK_PLAN.md", "docs/plans/BUILD_PLAN.md", "docs/plans/IDEAL_EXPECTATIONS.md", "docs/RESEARCH_FOUNDATION.md", "docs/DECISIONS.md"]
companions: ["docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md", "docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md", "docs/bmad/initiative-substituterank/spine-prd-crosswalk.md"]
after: ["epic-data-foundation-and-splits"]
refined: false
risk: high
---

# Constraint intelligence and challenge set

## Description

This epic delivers typed constraints from queries, attributes from product text, a deterministic three-state evaluator, and the human-reviewed benchmark that grades them. It is E05 of the [initiative](../../initiative-substituterank.md), adopted verbatim from the [PRD Epic Map](../../prd-substituterank/prd-substituterank.md); it advances in S3 (Core) and S4 (Full). Requirements below are derived from the parent capabilities it covers, the PRD E05 entry, the architecture spine and its contracts, and the settled plans. It stays `refined: false` until the owner settles the items named in Notes (O-05, O-07 and three Source conflicts).

## Outcome

Typed query constraints, product attributes and a deterministic Satisfied / Violated / Unknown evaluator, graded on a frozen, hashed, human-reviewed challenge set, show a measured drop in violations and false eligibility versus the unconstrained B4.

## OKRs

| ID | Measure | Baseline | Passable | Good | Excellent | How Measured | Owning Stories |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **OKR-5 — False eligibility** | False eligibility rate (shown eligible, gold says Violated) and constraint violation rate in top K | Not measured | B6-rules lowers the violation rate vs B4 on the first ~200-item challenge slice (S3 exit) | Measured drop in violation rate and false eligibility vs B4 on the frozen 500–1,000-item set, paired CIs (S4 exit, SR-T4) | Evaluator + Head 2 beats evaluator alone on P-D (Head 2 earns its place) | P-D, per constraint type (numeric, categorical, negation, compatibility, compound, unit, missing); S3, S4, S6 | Passable S2; Good S5; Excellent S5 (with E04) |
| **OKR-6 — Attribute extraction** | Span F1 per attribute, query side and product side | Not measured | Rule-based extractor (regex + unit grammar) span F1 measured on a held-out set | Neural extractor beats the rule extractor on held-out span F1, or the reason is documented (S4) | MAVE-scale training and the WDC-PAVE normalization study report measured gains | Held-out span F1; S3, S4; S7 | Passable S2; Good S4; Excellent E08 |
| **OKR-7 — Suitable substitutes** | Suitable@10 (top 10 that is E or S with no Violated hard constraint); Substitute P@K / R@K | Not measured | Suitable@10 reported for B4 and B6-rules on validation; O-07 filter vs demote picked by Suitable@10 and false eligibility | B6 beats B4 on Suitable@10 with a paired 95% CI of the delta excluding 0 (D-019); threshold TARGET_ONLY | Substitute-weighted nDCG (e.g. gains 1.0 / 0.5 / 0.01 / 0) reported next to, never instead of, official gains | P-A, P-B, P-D; S3–S6 | Passable S2; Good S5; Excellent E02 |

Counter-metrics that bind this epic (PRD, verbatim):

- **Official-gain nDCG@10 and Suitable@10** keep **OKR-5** honest: a system that filters everything has zero false eligibility and no useful results.
- **Unknown detection rate** (gold-Unknown cases reported as Unknown) keeps **OKR-5** honest: guessing Satisfied lowers apparent violations.

Bands are proposals the owner has not reviewed (PRD A-1, OQ-9); every value is TARGET_ONLY until a real run is recorded (D-002). The metric code (span F1, violation rate, false eligibility, Unknown detection, Suitable@K, paired bootstrap) comes from E02's metric library; this epic produces the systems, states and gold data those metrics read.

## Invariants

This epic inherits every INV-1 … INV-24 from the parent. These bind it most directly (PRD, verbatim):

- **INV-2 — Validation-only selection:** The training and evaluation pipeline shall make every hyperparameter, checkpoint, K, threshold, λ, temperature and filter-vs-demote choice on the validation split.
- **INV-3 — Test opened once:** The owner shall open the official test and the unseen-product test once, in S6, with the configuration frozen.
- **INV-4 — Unseen products stay unseen:** IF an unseen-product test product is in training pairs, the MLM corpus or MAVE training rows, THEN the leakage test shall fail the rebuild.
- **INV-6 — Signal-preserving text:** The preprocessing pipeline shall keep numbers, units, model numbers and the words *not*, *without* and *no*.
- **INV-10 — Challenge set never trains:** The training pipeline shall exclude every human-reviewed challenge-set test item from every training set.
- **INV-11 — Frozen challenge set:** IF a frozen challenge-set version needs a correction, THEN the owner shall release a new version with a new hash.
- **INV-12 — Deterministic hard checks:** The deterministic evaluator shall decide the state of every hard constraint (D-007).
- **INV-13 — Unknown is not Satisfied:** IF the evidence for a hard constraint is missing, THEN the deterministic evaluator shall return Unknown (D-007).
- **INV-14 — Unknown ranks below Satisfied:** The constraint-aware ranker shall rank a candidate with an Unknown hard constraint below every all-Satisfied candidate.
- **INV-15 — Soft preferences never remove:** The constraint-aware ranker shall use soft preferences only to adjust the score.
- **INV-22 — Protocol-labelled numbers:** Each reported number shall name its protocol, split manifest hash, command, config, seed, hardware and raw per-query output path.
- **INV-24 — Owner-gated actions:** IF a download, training run, paid compute, commit, push or public deployment lacks the owner's explicit approval, THEN the agent shall not start the action.

## Requirements

Atomic EARS clauses. Sources per group: ARCHITECTURE.md §3, §3.1, §3.2, §6; TRAINING_PLAN.md §5.3, §6.1–§6.6; BENCHMARK_PLAN.md §5.4, §6; contracts CT-06, CT-07, CT-08, CT-11, CT-12, CT-13, CT-14, CT-16; spine AD-3, AD-4, AD-7, AD-20, AD-21, FP-3, FP-4; PRD E05 saved detail; DECISIONS O-05, O-06, O-07, O-10, D-007, D-011, D-013.

**Attribute schema and unit normalization (S3)**

- **E05-REQ-01 — Schema registry:** The attribute schema registry shall load every schema v0 attribute with its type and canonical unit from `configs/attributes.yaml`.
- **E05-REQ-02 — Schema version cited:** Each CT-06 and CT-07 record shall carry the attribute schema version it was produced under.
- **E05-REQ-03 — Unregistered attribute:** IF an extractor emits an attribute absent from the schema registry, THEN the constraints library shall reject the record with a schema error.
- **E05-REQ-04 — Power units:** WHEN power text reads "100W", "100 watts" or "100-watt", the unit normalizer shall return 100 in canonical W.
- **E05-REQ-05 — Length units:** WHEN length text is in feet or centimetres, the unit normalizer shall return metres ("6.6 ft" → 2.01 m, "200 cm" → 2.0 m).
- **E05-REQ-06 — Decimal storage:** WHEN storage text reads "1TB", the unit normalizer shall return 1,000 GB under the decimal convention.
- **E05-REQ-07 — Binary storage:** WHEN storage text carries an explicit binary unit (GiB, TiB), the unit normalizer shall apply the 1,024 factor before converting to decimal GB.
- **E05-REQ-08 — Unrecognised unit:** IF a quantity carries an unrecognised unit, THEN the unit normalizer shall return no value.

**Rule-based query extractor (S3, CT-06)**

- **E05-REQ-09 — Query structure:** WHEN the rule query extractor parses a query, it shall return a CT-06 object with category, constraints, preferences, exclusions and `parse_status`.
- **E05-REQ-10 — Operator phrases:** The rule query extractor shall map "at least", "under", "more than", "up to" and "exactly" to `>=`, `<`, `>`, `<=` and `=`.
- **E05-REQ-11 — Soft preference:** WHEN a requirement carries a soft marker such as "preferably", the rule query extractor shall emit it in `preferences[]` with `hard` false.
- **E05-REQ-12 — Negation exclusion:** WHEN a query negates a feature with "not", "without" or "no", the rule query extractor shall list that feature in `exclusions[]`.
- **E05-REQ-13 — Negation constraint:** WHEN a query negates a feature, the rule query extractor shall emit a hard constraint that requires the feature's absence.
- **E05-REQ-14 — Price parses:** WHEN a query states a price bound, the rule query extractor shall emit a `price_usd` constraint with its value in USD.
- **E05-REQ-15 — Nothing found:** IF the rule query extractor finds no constraint, THEN it shall return `parse_status` `empty`.
- **E05-REQ-16 — Extractor error:** IF the query extractor raises an error, THEN the constraints library shall return `parse_status` `failed` with empty constraint lists.

**Rule-based product extractor (S3, CT-07)**

- **E05-REQ-17 — Product attribute rows:** WHEN the rule product extractor reads a CT-03 product, it shall emit CT-07 rows with canonical value, unit, raw text, evidence field and span.
- **E05-REQ-18 — No ESCI price:** The rule product extractor shall emit no `price_usd` row for an ESCI product.
- **E05-REQ-19 — Attribute store:** WHEN the owner runs product extraction on the US catalog, the command shall write the CT-07 store with a CT-11 run record.

**Deterministic evaluator (S3, CT-08)**

- **E05-REQ-20 — Satisfied:** WHEN a normalized product value meets the constraint's operator and target, the deterministic evaluator shall return Satisfied.
- **E05-REQ-21 — Violated:** WHEN a normalized product value fails the constraint's operator and target, the deterministic evaluator shall return Violated.
- **E05-REQ-22 — Missing evidence:** IF a product has no value for a hard constraint's attribute, THEN the deterministic evaluator shall return Unknown.
- **E05-REQ-23 — Every operator:** The deterministic evaluator shall implement every operator in the CT-06 operator set.
- **E05-REQ-24 — Three states only:** The deterministic evaluator shall emit only Satisfied, Violated or Unknown, serialized as lowercase strings.
- **E05-REQ-25 — Eligibility:** The deterministic evaluator shall mark a candidate eligible only when none of its hard constraints is Violated.
- **E05-REQ-26 — State counts:** The deterministic evaluator shall report `n_satisfied`, `n_unknown` and `n_violated` for every candidate.
- **E05-REQ-27 — Neural field separate:** The evaluation result shall keep any neural constraint output in `neural_constraint_probs`, separate from the evaluator's `state`.
- **E05-REQ-28 — Repeatable result:** WHEN the evaluator runs twice on identical inputs, it shall return identical results.
- **E05-REQ-29 — Unknown rate:** WHEN an evaluation run finishes, the evaluator shall record the Unknown rate per attribute in the run's metrics.

**Pipeline stages and constraint-aware ranking (S3, CT-14)**

- **E05-REQ-30 — Extract stage:** WHEN SearchPipeline handles a query, the `extract` stage shall produce the CT-06 parse that the `verify` stage reads.
- **E05-REQ-31 — Verify stage:** WHEN reranked candidates reach the `verify` stage, it shall attach a CT-08 result to every candidate.
- **E05-REQ-32 — Unknown below Satisfied:** The `rank_and_explain` stage shall rank every eligible candidate with an Unknown hard constraint below every all-Satisfied candidate.
- **E05-REQ-33 — Soft preferences adjust:** The `rank_and_explain` stage shall apply soft preferences only as score adjustments.
- **E05-REQ-34 — Filter policy:** WHILE `violation_policy` is `filter`, the `rank_and_explain` stage shall move Violated candidates from the results to the excluded list.
- **E05-REQ-35 — Demote policy:** WHILE `violation_policy` is `demote`, the `rank_and_explain` stage shall rank every Violated candidate below every eligible candidate.
- **E05-REQ-36 — Unparsed ranking:** IF `parse_status` is `failed` or `empty`, THEN the `rank_and_explain` stage shall return the reranked order without constraint changes.
- **E05-REQ-37 — Unparsed flag:** IF `parse_status` is `failed` or `empty`, THEN SearchPipeline shall add `query_unparsed` to `degraded`.
- **E05-REQ-38 — Policy recorded:** WHEN an evaluation runs through SearchPipeline, the run record shall name the `violation_policy` it used.

**Challenge set construction, review and freeze (S3 slice, CT-16)**

- **E05-REQ-39 — Item fields:** The challenge-set tooling shall reject an item that lacks any CT-16 item field.
- **E05-REQ-40 — Item construction:** The challenge-set generator shall build each item from verified product specifications, a query variant, and candidates that meet or violate each condition.
- **E05-REQ-41 — Counterfactual pairs:** The challenge-set generator shall link items whose candidates differ in exactly one attribute through `counterfactual_of`.
- **E05-REQ-42 — Real queries first:** The challenge-set generator shall take ESCI Negations and Parse Pattern queries before template or paraphrase queries.
- **E05-REQ-43 — Type coverage:** The S3 challenge slice shall hold items of each type: numeric, categorical, negation, compatibility, compound, unit and missing.
- **E05-REQ-44 — Human review:** The owner shall review every challenge item against the written guidelines before the item enters a frozen version.
- **E05-REQ-45 — Freeze manifest:** WHEN the owner freezes a challenge-set version, the freeze tool shall write the CT-16 manifest with item-file and guidelines SHA-256.
- **E05-REQ-46 — Edit detected:** IF a frozen version's item file differs from its manifest hash, THEN the freeze check shall fail the test run.
- **E05-REQ-47 — Correction is a new version:** WHEN a frozen item needs a correction, the freeze tool shall write a new version and leave the frozen version unchanged.
- **E05-REQ-48 — Never trains:** IF a trainer or training-set builder requests challenge-set items, THEN the frozen-test guard shall raise an error.
- **E05-REQ-49 — Split pointer:** The freeze tool shall publish the freeze manifest path and hash that the CT-04 `challenge` entry cites.

**S3 measurements (B6-rules = B4 + rules)**

- **E05-REQ-50 (OKR-6) — Rule span F1:** WHEN the rule extractors run on the held-out extraction annotations, the evaluation shall report span F1 per attribute, query side and product side.
- **E05-REQ-51 (OKR-5) — S3 exit reading:** WHEN B4 and B6-rules run on the frozen S3 slice, the P-D report shall record violation rate, false eligibility and Unknown detection per constraint type.
- **E05-REQ-52 (OKR-7) — Suitable@10:** WHEN B4 and B6-rules run on validation, the evaluation shall report Suitable@10 for both systems.
- **E05-REQ-53 (OKR-7) — Policy comparison:** WHEN filter and demote run on validation, the evaluation shall report Suitable@10 and false eligibility for each policy.
- **E05-REQ-54 — Policy decision:** WHEN the policy comparison finishes, the owner shall record the chosen default `violation_policy` as a dated decision.
- **E05-REQ-55 — Counter-metrics beside:** The P-D report shall show official-gain nDCG@10, Suitable@10 and Unknown detection rate beside each false eligibility figure.
- **E05-REQ-56 — Provenance:** Each number this epic reports shall name its protocol, split manifest hash, challenge freeze hash, command, config, seed, hardware and per-query path.
- **E05-REQ-57 — Per-query states:** WHEN a constrained system is evaluated, the per-query outputs shall carry `constraint_states` and `eligible` for every ranked product.
- **E05-REQ-58 — Shortfall kept:** IF a band reading falls short, THEN the run report shall record the shortfall with its error analysis.
- **E05-REQ-59 — Extractor failure rate:** WHEN an evaluation run finishes, SearchPipeline shall record the query extractor failure rate in the run's metrics.

**Final schema, frozen S4 set and constraint training set (S4)**

- **E05-REQ-60 — Final schema version:** WHEN the final attribute schema is adopted in S4, the registry shall publish it as a new schema version.
- **E05-REQ-61 — S4 set size:** WHEN the S4 version is frozen, the freeze manifest shall record its reviewed item count against the 500–1,000 target.
- **E05-REQ-62 — Agreement:** IF a second annotator reviews a sample, THEN the freeze tool shall record Cohen's κ on that sample in the freeze manifest.
- **E05-REQ-63 — No second annotator:** IF no second annotator exists, THEN the freeze tool shall record κ as null with its reason.
- **E05-REQ-64 — Weak-label content:** WHEN the constraint training set is built, it shall hold parsed queries, extracted attributes, evaluator states and training-portion counterfactual pairs.
- **E05-REQ-65 — Train split only:** The constraint training-set builder shall draw queries only from the CT-04 `train` split.
- **E05-REQ-66 — Disjoint from challenge:** The constraint training-set builder shall exclude every (query, product) pair present in any challenge-set version.
- **E05-REQ-67 — Unseen-product leakage:** IF a constraint training row holds an unseen-product test product, THEN the leakage test shall fail the build.
- **E05-REQ-68 — Untracked training set:** The constraint training-set builder shall write its output outside `data/challenge_sets/` to a git-ignored path.
- **E05-REQ-69 — Hand-off contract:** The constraint training set shall follow the OQ-6 hand-off contract agreed with E04.

**Neural BIO attribute extractor (S4)**

- **E05-REQ-70 — BIO tags:** The neural attribute extractor shall label query and product tokens with BIO attribute tags.
- **E05-REQ-71 — Operator and polarity:** The neural attribute extractor shall assign an operator and a polarity to each extracted span.
- **E05-REQ-72 — Same contracts:** The neural extractors shall emit CT-06 and CT-07 records with `extractor` set to `neural` and a confidence.
- **E05-REQ-73 — Pinned backbone:** The extractor trainer shall start from a DeBERTa-v3-small or -base checkpoint pinned by revision in its CT-09 manifest.
- **E05-REQ-74 — LLM drafts train only:** IF an LLM-drafted pre-annotation appears in evaluation or challenge data, THEN the data check shall fail the build.
- **E05-REQ-75 — MAVE leakage:** WHERE O-06 approves the MAVE subset, the training-set builder shall drop every MAVE row whose ASIN is in the unseen-product test.
- **E05-REQ-76 — WDC-PAVE evaluation:** WHERE the owner approves the WDC-PAVE download, the extraction evaluation shall report extraction and normalization scores on WDC-PAVE.
- **E05-REQ-77 (OKR-6) — Neural vs rule:** WHEN neural training finishes, the evaluation shall report span F1 per attribute for both extractors on the same held-out set.
- **E05-REQ-78 — Reason documented:** IF the neural extractor does not beat the rule extractor on held-out span F1, THEN the run report shall document the reason.
- **E05-REQ-79 — Extractor selection:** The `extract` stage shall use the extractor with the higher validation span F1, named in the run record.
- **E05-REQ-80 — Rule fallback:** IF the neural extractor fails to load or raises an error, THEN the `extract` stage shall use the rule extractor.
- **E05-REQ-81 — CPU smoke:** The extractor trainer shall pass a CPU smoke run on a tiny randomly initialized model without network access.
- **E05-REQ-82 — Resume:** WHEN a training run stops before its last step, the extractor trainer shall resume from its last checkpoint.
- **E05-REQ-83 — Pod record:** WHEN the extractor trains on a RunPod pod, the CT-11 run record shall hold GPU type, hours, price, pre-estimate and shutdown flags.

**S4 exit measurements (B6 = B5 + deterministic verification)**

- **E05-REQ-84 (OKR-5) — S4 exit reading:** WHEN B4 and B6 run on the frozen S4 version, the P-D report shall record violation-rate and false-eligibility deltas with paired-bootstrap 95% CIs.
- **E05-REQ-85 (OKR-7) — Suitable@10 delta:** WHEN B4 and B6 run on validation, the evaluation shall report the Suitable@10 delta with a paired-bootstrap 95% CI.
- **E05-REQ-86 (OKR-5) — Head 2 ablation:** WHEN B5's constraint head exists, the P-D report shall compare the evaluator alone with the evaluator plus Head 2.

## Story Coverage Matrix

| Story | Chunky Vertical Slice | Requirements Covered | Binding Invariants | OKRs Moved |
| --- | --- | --- | --- | --- |
| **S1** — Rule checks grade a product against a query | Schema v0 registry, unit grammar, rule query and product extractors, the CT-07 store over the catalog, and the three-state evaluator, all on CPU; buildable right after E01 (keeps OQ-10 option (a) open) | E05-REQ-01 … E05-REQ-29 | INV-6, INV-12, INV-13, INV-22 | — (instrumentation for OKR-5, OKR-6) |
| **S2** — B6-rules lowers violations on the challenge slice | `extract` / `verify` / `rank_and_explain` in SearchPipeline, the ~200-item reviewed slice frozen as a version, the guard, rule span F1, B6-rules vs B4 on P-D, Suitable@10, filter vs demote (S3 exit) | E05-REQ-30 … E05-REQ-59 | INV-2, INV-3, INV-10, INV-11, INV-12, INV-13, INV-14, INV-15, INV-22, INV-24 | OKR-5, OKR-6, OKR-7 (Passable) |
| **S3** — Frozen challenge set and constraint training set | Final schema version, expansion to 500–1,000 reviewed items with final guidelines and κ, freeze, and the disjoint weak-label + counterfactual training set handed to E04 | E05-REQ-60 … E05-REQ-69 | INV-2, INV-4, INV-10, INV-11, INV-22 | OKR-5 (enables Good) |
| **S4** — Neural extractor measured against the rule extractor | DeBERTa-v3 BIO tagger for query and product, training data rules (own labels, MAVE under O-06), WDC-PAVE evaluation, CPU smoke, RunPod run, selection and rule fallback | E05-REQ-70 … E05-REQ-83 | INV-2, INV-4, INV-6, INV-22, INV-24 | OKR-6 (Good) |
| **S5** — B6 measured against B4 on the frozen set | B6 (B5 + verification, chosen extractor) vs B4 on the frozen set and on validation with paired CIs, plus the Head 2 ablation (S4 exit) | E05-REQ-84 … E05-REQ-86 (its numbers pass S2's E05-REQ-55, E05-REQ-56, E05-REQ-58 rules) | INV-2, INV-3, INV-12, INV-14, INV-22 | OKR-5 (Good, Excellent), OKR-7 (Good) |

## Done when

- Exit gate (PRD Epic Map, verbatim): S3 clauses — "Evaluator unit tests cover every operator, unit conversion and the Unknown path. **Exit:** … B6-rules lowers the violation rate on the challenge slice." S4 — "The neural extractor beats the rule extractor on held-out span F1, or the reason is documented. Challenge set frozen with a hash and guidelines. Agreement measured if a second annotator exists. **Exit:** a measured drop in violations / false eligibility vs the unconstrained system (B4)."
- Check when done (PRD Epic Map): the frozen challenge set exists with a hash, and B6 vs B4 on P-D is reported with CIs.
- The OKR-5, OKR-6, OKR-7 bands named in the OKRs table for this epic's tier are read on validation (INV-2), with paired-bootstrap 95% CIs over queries, and any shortfall is recorded with its error analysis.
- The default CPU test selection (`-m "not needs_data and not slow and not gpu and not bench"`) passes, including this epic's tests: `unit` (every operator, unit conversion such as 1 TB = 1,000 GB and 6.6 ft → 2.01 m, and the Unknown path), `integration` (FP-3 `query_unparsed`, FP-4 Unknown, filter and demote ordering), `gate` (challenge-set items never reach training; a frozen version is never edited), `smoke` (extractor trainer on CPU).
- Every number this epic reports names its protocol, split manifest hash, command, config, seed, hardware and raw per-query output path (INV-22), and the after-milestone checklist (BUILD_PLAN.md §5) has run: README, diagrams, limitations, evidence rows, negative results kept.

## Boundaries

- Non-goal: evaluating price beyond Unknown on ESCI (O-05 recommendation; `price_usd` parses and always evaluates Unknown).
- Non-goal: MAVE at scale and the WDC-PAVE normalization study (epic-stretch-extensions); WDC-PAVE as an extraction evaluation set is in.
- Non-goal: a neural model deciding a numeric comparison or overwriting `state` (AD-3).
- Non-goal: LLM-drafted pre-annotations outside training data.
- Non-goal: the metric and bootstrap code itself (epic-evaluation-harness-and-baselines); this epic calls it.
- Non-goal: opening the official test or the unseen-product test (S6, epic-evaluation-harness-and-baselines, INV-3).
- Touch point: B4 checkpoint for B6-rules and B5 checkpoint for B6 — owner: epic-multi-task-neural-reranking.
- Touch point: E02's metric library (span F1, violation rate, false eligibility, Unknown detection, Suitable@K), paired bootstrap, CT-12 / CT-13 writers, frozen-test guard (AD-7) and the SearchPipeline skeleton (CT-14) — owner: epic-evaluation-harness-and-baselines.
- Touch point: CT-03 catalog, CT-04 split manifest (incl. `challenge` pointer and unseen-product list), CT-05 serialization, shared test setup — owner: epic-data-foundation-and-splits.
- Touch point: MAVE + Amazon Review Data 2018 (access request and Beam pipeline, O-06) and WDC-PAVE (24,582 pairs, evaluation) — owner: epic-constraint-intelligence-and-challenge-set; the access request and each download need owner approval.
- Touch point: a second annotator on a sample for Cohen's κ (O-10) — owner: the owner.
- Touch point: template explanations filled from CT-08 states — owner: epic-serving-demo-and-report (see the Source conflict on the template owner below).
- Touch point: GPU training of the S4 neural extractor (DeBERTa-v3-small/base) — on RunPod, the default for GPU training from S2 (D-011, D-013), under the BUILD_PLAN.md §3.1 guardrails; waits on O-13 and O-14; owner: epic-neural-retrieval-hard-negatives opens the first GPU run.

## Epic Map detail

Copied verbatim from the PRD Epic Map so this epic stands alone for refinement.

- **Milestones / tier / after:** S3 (rule extractor, evaluator, B6-rules, ~200-item slice), S4 (neural extractor, constraint training set, frozen 500–1,000 items) · Core → Full · after: E01, E02; B6-rules needs E04's B4.
- **Owns / moves:** CAP-6, CAP-7 · OKR-5, OKR-6, OKR-7 · tracker items 6, 7 · SR-T4.
- **Outputs:** attribute schema v0 → final; unit normalization grammar; rule-based extractor (Core baseline and weak labeller); `constraints/` evaluator with unit tests; B6-rules and B6 results; filter-vs-demote result for O-07; neural BIO extractor (query + product) with span F1 per attribute; constraint training set (weak labels + counterfactuals, training portion only) handed to E04; challenge set with guidelines, hash, agreement statistic if a second annotator exists.

Saved for this epic:

- Query structure: `{category, constraints[{attribute, operator, value, hard}], preferences[], exclusions[]}`; operators "at least, under, more than, up to, exactly"; hard ("must be") vs soft ("preferably").
- Evaluator: missing value → Unknown; compare(normalize(v), op, normalize(value)) → Satisfied, else Violated; eligible = no Violated; Unknown allowed but ranked below all-Satisfied. Worked example: RAM 16 GB, SSD 512 GB, $699 → all Satisfied; on ESCI the price row reads Unknown.
- Normalization: "100W"/"100 watts"/"100-watt"; "6.6 ft" → 2.01 m, "200 cm" → 2.0 m; "1TB" → 1,000 GB decimal, with the binary 1,024 convention noted and unit-tested.
- BIO tags (e.g. B-RAM, I-RAM, B-STORAGE) on DeBERTa-v3-small/base, plus operator and polarity classification per span (or tags such as B-OP_GE); query and product extractors share or split the backbone, decided in S4.
- Extraction data: MAVE subset if O-06 approves (remove unseen-test ASINs); WDC-PAVE for evaluation (24,582 pairs); own query annotations, LLM-drafted pre-annotations allowed in training data only, then corrected, expanded with templates.
- Head 2 weak labels: high-confidence parsed queries, extracted product attributes, evaluator state, counterfactual pairs (training portion only).
- Challenge set construction: products with verified specifications → query variants (templates + paraphrase) → products that meet or violate each condition → counterfactual pairs differing in exactly one attribute (100W vs 65W) → human review with written guidelines, owner as reviewer, ideally a second annotator on a sample for Cohen's κ (O-10) → freeze and hash.
- Constraint types: numeric, categorical, negation, compatibility, compound, unit normalization, missing information; categories consumer electronics, computer accessories, household appliances. Real ESCI queries from the Negations and Parse Pattern buckets come before synthetic ones.
- Targets (TARGET_ONLY): a few thousand training pairs; 500–1,000 reviewed items; first slice about 200 in S3.
- Negation basis: Merra, Zaidan & Nascimento (2023) — ND4Q detector (above 95% accuracy) and FIP filter (+9.41% nDCG@16 on "without" queries); detect-then-filter is the rule baseline for negation.
- Price: `price_usd` parses but always evaluates Unknown on ESCI (O-05).
- Extractor failure → unconstrained ranking with every constraint reported "not parsed".

Architecture anchors (spine and contracts; the crosswalk translates the spine's provisional capability ids):

- Spine capability: spine CAP-4 (constraint intelligence); the spine's capability map now uses PRD ids (E05 → CAP-6, CAP-7).
- Architecture decisions: AD-3, AD-4, AD-7, AD-20, AD-21 (CPU smoke, RunPod checkpoint and resume).
- Contracts: CT-06 structured query constraints, CT-07 product attribute record, CT-08 constraint state and evaluation result, CT-16 challenge set item and freeze manifest (the only tracked data, `data/challenge_sets/`); E05 adds the CT-14 stages `extract`, `verify` and `rank_and_explain`.
- Failure paths: FP-3 extractor fails or finds nothing → unconstrained ranking with every constraint reported "not parsed" (spine code `query_unparsed` is an assumption), FP-4 missing product attribute → Unknown.
- Module homes (spine Capability map): `src/substituterank/constraints/`, `models/attribute_extractor.py`, `training/train_attributes.py`, `data/challenge_sets/`, `configs/attributes.yaml`.

## References

- parent — docs/bmad/initiative-substituterank/initiative-substituterank.md, sections Capabilities, Invariants, Notes
- prd — docs/bmad/initiative-substituterank/prd-substituterank/prd-substituterank.md, section Epic map › E05: Constraint intelligence and challenge set
- prd — docs/bmad/initiative-substituterank/prd-substituterank/prd-substituterank.md, sections OKRs, Invariants, Shared nouns and seams, Journeys, Deferred decisions and risks
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, sections AI and probabilistic boundaries, Invariants and decisions (AD-3, AD-4, AD-7, AD-20, AD-21), Failure and degradation paths, Telemetry and provenance, Test architecture, Contract index, Explicitly deferred decisions
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, sections CT-06, CT-07, CT-08, CT-11, CT-12, CT-13, CT-14, CT-16
- crosswalk — docs/bmad/initiative-substituterank/spine-prd-crosswalk.md, rows for E05
- design — docs/ARCHITECTURE.md, sections 3 Structured constraint representation, 3.1 Attribute schema v0, 3.2 Deterministic evaluator, 6 Failure and degradation paths
- plan — docs/plans/TRAINING_PLAN.md, sections 5.3 Where Head 2 labels come from, 6 Stage 5, 8.1 Scale-up ladder, 9 Required record
- plan — docs/plans/BENCHMARK_PLAN.md, sections 5.4 Constraint reasoning (P-D), 6 Statistical evaluation, 9 Report template
- plan — docs/plans/BUILD_PLAN.md, sections 2 Milestones, 3.1 RunPod guardrails, 4 Demo gate, 5 Checklist after each milestone
- plan — docs/plans/IDEAL_EXPECTATIONS.md, section 5 Three-state constraint semantics
- research — docs/RESEARCH_FOUNDATION.md, sections 3 Google MAVE, 4 WDC-PAVE, 6 Amazon Science: product search with negations, 8 Corrections to the source brief
- decisions — docs/DECISIONS.md, D-007, D-011, D-013, O-05, O-06, O-07, O-10, O-13, O-14

## Notes

- Waits on epic-data-foundation-and-splits because: attribute extraction and challenge-set construction read the processed products and the split manifest.
- Waits on epic-multi-task-neural-reranking because: B6-rules is B4 + rules and B6 is B5 + verification; only S2 and S5 need it, so it is a story-level need.
- Decision: 2026-12-21 — PRD judgment gate: no `prd-epic`. The PRD E05 entry, TRAINING_PLAN.md §6, ARCHITECTURE.md §3 and contracts CT-06/07/08/16 settle behaviour, business rules and failure paths; what remains open are owner decisions with source-defined procedures, not product discovery.
- Decision: 2026-12-21 — Sliced into five journeys (S1 … S5) without a slice map. S1 is pure CPU library work with only E01 as prerequisite, so OQ-10 option (a) stays possible without choosing it. S3 and S4 stay separate because E04's constraint head waits on S3's training set while S5 waits on E04's B5; merging them would make S3 wait on E04. S4 stays apart from S5 so the GPU extractor run does not wait on B5.
- Decision: 2026-12-21 — Story `after` lines name E02 and E04 at epic level (`epic-evaluation-harness-and-baselines`, `epic-multi-task-neural-reranking`) because their stories are not yet written. Each must be repointed to the exact entry (E02: P-D metrics, guard, pipeline skeleton; E04: B4 for S2, B5 for S5) once those `tickets.toml` files exist; a whole-epic wait on E04 or E02 would deadlock with E04's constraint head and E02's S6 tables, which wait on this epic.
- Decision: 2026-12-21 — Supersedes the epic-level `after` decision above: the stories now pin exact sibling entries. S1 → E01 1.2 (CT-03 catalog and fixture; no split needed, so S1 stays buildable right after E01/E02 and OQ-10 option (a) stays open); S2 → E02 2.1 (metric library, frozen-test guard) and 2.2 (SearchPipeline skeleton) plus E04 4.2; S4 → E03 3.2; S5 → E04 4.3. No story waits on E02 2.4, which waits on S5 (5.5). No pin created a cycle.
- Decision: 2026-12-21 — E05-REQ-55, E05-REQ-56 and E05-REQ-58 were listed in both S2 and S5; each requirement now has exactly one owning story (S2, which builds the report rules); S5's numbers pass through them.
- Decision: 2026-12-21 — One Refined Story file per entry written (headless); every story stays `refined: false` until the owner approves it and, for S2, settles O-05, O-07 and SC-E05-1.
- Open question: The initiative `tickets.toml` declares E05 after E01, E02 and E04 but not E03, so `tickets.py status` reports S4's pin on 3.2 (first RunPod run) as `undeclared_after`. The initiative needs `{ epic = 3, needs = "the first RunPod run (3.2) before the S4 extractor trains on a pod" }`. Owner: Sofia (initiative pass); this run writes only inside the E05 folder.
- Open question: E02's `tickets.toml` comment says E05 entry 2 waits on the whole of E02; it now pins 2.1 and 2.2, so E02 2.4 can declare `5.5` in `after` once E03 entries 1, 3 and 5 are repointed too. Owner: Sofia (E02 pass).
- Decision: 2026-12-21 — The commit step was skipped: the owner has not approved commits (AGENTS.md, O-12, INV-24).
- Assumption: A bare quantity ("512GB SSD", "2m") parses to `>=`, following the ARCHITECTURE.md §3 laptop example; a constraint is hard unless a soft marker ("preferably", "ideally") is present.
- Assumption: Explicit binary units (GiB, TiB) are the way the "binary 1,024 convention" is unit-tested: "1 TiB" → 1,099.511627776 GB; "1TB" stays 1,000 GB.
- Assumption: "6.6 ft" normalizes to 2.01168 m, compared unrounded; tests assert the value rounded to two decimals (2.01).
- Assumption: A `compatible_with` list that omits the target model gives Unknown, not Violated, because a listing is not evidence of incompatibility (INV-13; TRAINING_PLAN §6.5 compatibility type).
- Assumption: The S3 slice is frozen as version `v0` so that the S3 P-D number cites a freeze hash (CT-13 requires one); the S4 expansion and any correction are later versions (`v1`, …).
- Assumption: The degraded code `query_unparsed`, the operator set beyond `>=`, `<`, `=`, the CT-06 `span` field and lowercase wire states are spine assumptions until this epic's arch-epic confirms them.
- Assumption: Rule-extractor span F1 (OKR-6 Passable) is read on a held-out set of owner-annotated queries and ESCI product texts, separate from the challenge set; WDC-PAVE is used in S4 (RESEARCH_FOUNDATION.md §4).
- Source conflict: SC-E05-1 O-07 metric needs gold on validation — O-07 and OKR-7 pick filter vs demote "on validation by Suitable@10 and false eligibility", but false eligibility needs gold constraint states, and the only gold (the challenge set) is a test set that never drives a choice (INV-2, INV-10). Options: (a) a reviewed validation portion of challenge items; (b) pick by Suitable@10 on validation and report false eligibility on the slice only; (c) owner picks with both readings shown. E05-REQ-53 keeps the source wording until the owner decides. Owner, with John.
- Source conflict: SC-E05-2 Negation attribute missing from schema v0 — the demo gate and UJ-2 use "phone case without ring", but schema v0 (ARCHITECTURE.md §3.1) has no ring attribute; CT-06 draws attributes from the registry. The stories use a `feature:<term>` boolean as an Assumption. Owner: this epic's arch-epic (final schema, S4) or the owner for S3.
- Source conflict: SC-E05-3 Explanation template owner — the contracts CT-14 stage table gives E05 `rank_and_explain` with "violation policy, templates", while this epic's Boundaries (from the PRD E07 entry) give template explanations to E07. The Requirements here cover the violation policy and CT-08 fields only; template text is unassigned until Winston or the owner decides.
- Source conflict: SC-E05-4 Stale initiative notes — the initiative's SC-2 (CT-14 timing) and SC-13 (RunPod default vs fallback) are resolved in the contracts companion v1.1.0 and DECISIONS.md D-013; the initiative Notes still list them open. Sofia updates the initiative in its own pass. Owner: Sofia (initiative).
- Open question: O-05 — Price constraints (drop / synthetic prices clearly labelled / external metadata after a license check); blocks S3. The ESCI rule (no `price_usd` row → Unknown, E05-REQ-14, E05-REQ-18, E05-REQ-22) holds under every option; O-05 decides whether price items enter the challenge set and whether a non-ESCI price source is added. Owner.
- Open question: O-07 — Violated hard constraint: filter / demote / user toggle, picked on validation by Suitable@10 and false eligibility; blocks S3. Both policies are built (AD-20), so the pick is a config value (see SC-E05-1). Owner.
- Open question: O-06 — MAVE use (subset with access request / own labels plus WDC-PAVE eval); decide in S4 after rule-extractor F1; blocks S4. Owner.
- Open question: O-10 — Challenge-set review (owner alone / owner + second annotator on about 100 items for κ); blocks S4. E05-REQ-62 and E05-REQ-63 cover both answers. Owner.
- Open question: OQ-6 — Head 2 label hand-off contract to E04 (format, confidence cut-off); gates S3's E05-REQ-64 and E05-REQ-69. Winston with E04/E05, by S4 start.
- Open question: Shared vs separate extractor backbone, final attribute schema and the operator set beyond `>=`, `<`, `=` (spine deferred decisions); this epic's arch-epic at S4 start. Recommendation: a fresh chat with Winston (`bmad-agent-architect`, `arch-epic`) before S1 starts, because CT-06/07/08/16 are shared with E03, E04, E06 and E07.
- Open question: E04 ↔ E05 ordering — S2 needs E04's B4, E04's constraint head needs S3's training set, and S5 needs E04's B5 (see the initiative Notes for options). Owner, with John.
- Open question: OQ-10 / SC-10 — E03's experiment C wants S1's rule extractor and evaluator in S2. S1 depends only on E01, so option (a) stays buildable; the owner decides, with Winston.
