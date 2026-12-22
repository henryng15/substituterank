---
type: epic
title: "Evaluation harness and baselines"
parent: initiative-substituterank
covers: ["CAP-2", "CAP-3", "CAP-12", "E02"]
okrs: ["OKR-1", "OKR-2", "OKR-3", "OKR-4", "OKR-7", "OKR-11"]
invariants: ["INV-1", "INV-2", "INV-3", "INV-4", "INV-10", "INV-16", "INV-22", "INV-23", "INV-24"]
sources: ["docs/bmad/initiative-substituterank/initiative-substituterank.md", "docs/bmad/initiative-substituterank/prd-substituterank/prd-substituterank.md", "docs/plans/BENCHMARK_PLAN.md", "docs/plans/BUILD_PLAN.md", "docs/RESEARCH_FOUNDATION.md", "docs/DECISIONS.md"]
companions: ["docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md", "docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md", "docs/bmad/initiative-substituterank/spine-prd-crosswalk.md"]
after: []
refined: false
risk: high
---

# Evaluation harness and baselines

## Description

This epic delivers trusted offline metrics and the baselines every model is judged against. It is E02 of the [initiative](../../initiative-substituterank.md), adopted verbatim from the [PRD Epic Map](../../prd-substituterank/prd-substituterank.md); it advances in S1, S2, S3, S4, S5, S6 (Core → Full). Its Requirements below were derived on 2026-12-21 from the Epic Map detail, PRD A-3 and A-4, the architecture spine and contracts v1.1.0 (CT-10, CT-12, CT-13, CT-14, AD-7, Test architecture) and BENCHMARK_PLAN.md §1, §2, §5, §6 and §9; the four stories are in [tickets/tickets.toml](tickets/tickets.toml). It stays `refined: false` because the B-A0 comparison with the official 0.83 conflicts with INV-3 (SC-E02-2) and B-A0's compute location is open (see Notes).

## Outcome

Every comparison from S1 to S6 is judged by offline metrics that match hand calculations, against B0 and B1 baselines that reproduce from stored data and config, with paired-bootstrap CIs and per-query outputs, and the official test opens once in S6.

## OKRs

| ID | Measure | Baseline | Passable | Good | Excellent | How Measured | Owning Stories |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **OKR-1 — Ranking quality** | nDCG@10 (and @20, MAP) with official ESCI gains | Not measured. Reference: Amazon 0.83 (P-A) | B4 beats B0 and B1 with a paired-bootstrap 95% CI of the delta excluding 0 (D-019) on validation (P-A, P-B) | Frozen final system (B8) beats B0 and B1 with a paired 95% CI of the delta excluding 0 (D-019) on the official test, opened once (P-A); P-E reported beside it | A stretch item (e.g. domain-adaptive MLM) adds a measured gain over its supervised baseline (B4 or B5) with CIs; threshold TARGET_ONLY | P-A, P-B, P-E; validation at S1–S5; test once at S6 | 2 (B0, B1 validation baselines), 4 (B8 vs B0/B1 on the one test opening, P-E beside it) |
| **OKR-2 — Candidate recall** | Recall@10/50/100 and MRR, judged-recall lower bound | Not measured | S2 exit: B2/B3 beats B1 on validation Recall@100, or an error analysis explains why not | Experiment C (B3) beats experiment A (B2) with a paired 95% CI of the delta excluding 0 (D-019); Recall@100 "finds most known suitable products", exact threshold TARGET_ONLY (set after S1, OQ-2) | Pooled audit (about 50 queries) sizes the lower-bound bias; HNSW approximate-index recall reported against exact top-K | P-B, P-E; after each mining round (S2); S6 | 2 (B0, B1 Recall@K and MRR), 3 (pooled audit, Excellent) |
| **OKR-3 — ESCI classification** | Macro-F1, Micro-F1, per-class P/R, confusion matrix; Task 3 S-vs-not-S F1 | Not measured. Reference: 0.23/0.62 and 0.44/0.76 (P-C) | Cross-encoder ESCI head (S3) reported under P-C beside the Amazon references; chosen imbalance option beats plain cross-entropy on validation, or plain CE is kept | Multi-task B5 vs single-task heads, same candidates and seeds, with CIs (SR-T3) | Each extra head or loss keeps a measured gain in the sensitivity study (λ₁, λ₂); threshold TARGET_ONLY | P-C; S3, S4 on validation; S6 on test | 1 (P-C metrics on the fixture), 4 (final P-C table beside the Amazon references) |
| **OKR-4 — Evaluator validity** | Agreement of our metrics with hand calculation and with the official baseline | Not measured | Metrics match hand calculations on the 3-query fixture (perfect order, reversed, ties, empty, duplicates) | B-A0 (fine-tuned MS MARCO MiniLM-L-12, query + title) reproduced under P-A beside the official 0.83; agreement tolerance TARGET_ONLY (OQ-4) | — | Fixture test on every rebuild; B-A0 in S1 if compute allows | 1 (3-query fixture, Passable), 3 (B-A0 on validation), 4 (B-A0 on the official test beside 0.83) |
| **OKR-7 — Suitable substitutes** | Suitable@10 (top 10 that is E or S with no Violated hard constraint); Substitute P@K / R@K | Not measured | Suitable@10 reported for B4 and B6-rules on validation; O-07 filter vs demote picked by Suitable@10 and false eligibility | B6 beats B4 on Suitable@10 with a paired 95% CI of the delta excluding 0 (D-019); threshold TARGET_ONLY | Substitute-weighted nDCG (e.g. gains 1.0 / 0.5 / 0.01 / 0) reported next to, never instead of, official gains | P-A, P-B, P-D; S3–S6 | 1 (Suitable@K, Substitute P/R@K, substitute-weighted nDCG), 4 (final Suitable@10 table) |
| **OKR-11 — Completion and traceability** | 12-item completion tracker ([expectations §8](../../../../plans/IDEAL_EXPECTATIONS.md#8-completion-tracker-012)); share of reported numbers linked to raw outputs | 0/12 | Core items done: 1, 2, 3, 4, plus the Core parts of 5, 7 and 10 | 12/12 done with gaps recorded (S6 exit) | Each chosen S7 item has its own question, baseline, ablation and leakage check | Tracker review after each milestone (build plan §5) | 2 (tracker item 2, S1 evidence rows), 4 (tracker item 10, every final number linked) |

Counter-metrics that bind this epic (PRD, verbatim):

- **Macro-F1 beside Micro-F1** keeps **OKR-3** honest against majority-class E.
- **P-E unseen-product results beside the official test** keep **OKR-1** honest against memorized products.
- **Pooled audit of unjudged results** keeps **OKR-2** honest about the lower bound.
- **Negative and flat results kept in every report** keep **OKR-11** honest.

Bands are proposals the owner has not reviewed (PRD A-1, OQ-9); every value is TARGET_ONLY until a real run is recorded (D-002).

## Invariants

This epic inherits every INV-1 … INV-24 from the parent. These bind it most directly (PRD, verbatim):

- **INV-1 — Query-grouped splits:** The split builder shall place each query_id and each near-duplicate query cluster in exactly one split.
- **INV-2 — Validation-only selection:** The training and evaluation pipeline shall make every hyperparameter, checkpoint, K, threshold, λ, temperature and filter-vs-demote choice on the validation split.
- **INV-3 — Test opened once:** The owner shall open the official test and the unseen-product test once, in S6, with the configuration frozen.
- **INV-4 — Unseen products stay unseen:** IF an unseen-product test product is in training pairs, the MLM corpus or MAVE training rows, THEN the leakage test shall fail the rebuild.
- **INV-10 — Challenge set never trains:** The training pipeline shall exclude every human-reviewed challenge-set test item from every training set.
- **INV-16 — Manifest match:** IF the model/index manifest does not match the loaded model, THEN the inference pipeline shall refuse the dense index and serve with `degraded=lexical_only`.
- **INV-22 — Protocol-labelled numbers:** Each reported number shall name its protocol, split manifest hash, command, config, seed, hardware and raw per-query output path.
- **INV-23 — TensorServe independence:** SubstituteRank shall share no code, data, model or gate with TensorServe (D-006).
- **INV-24 — Owner-gated actions:** IF a download, training run, paid compute, commit, push or public deployment lacks the owner's explicit approval, THEN the agent shall not start the action.

## Requirements

Derived on 2026-12-21 from the Epic Map detail above, PRD A-3 and A-4, BENCHMARK_PLAN.md §1, §2, §5, §6 and §9, BUILD_PLAN.md §2 (S1, S6) and §5, the spine (AD-2, AD-7, AD-8, AD-9, AD-10, AD-16, AD-17, AD-19, FP-7, Test architecture) and contracts CT-04, CT-09, CT-10, CT-11, CT-12, CT-13, CT-14, CT-16 and CT-18. Formulas, fields and file layouts stay in the [contracts companion](../../arch-spine-substituterank/arch-spine-substituterank-contracts.md).

### Metric library, protocols, statistics and frozen-test guard (story 1)

- **E02-REQ-01 — Official gains:** The metric library shall compute nDCG@K with gains E 1.0, S 0.1, C 0.01, I 0 and discount log2(rank + 1).
- **E02-REQ-02 — Ideal ranking:** The metric library shall compute ideal DCG@K from every judged product of the query, sorted by gain.
- **E02-REQ-03 — Unjudged gain:** The metric library shall give zero gain to every unjudged product.
- **E02-REQ-04 — Ranking set:** Each ranking report shall include nDCG@10, nDCG@20 and MAP.
- **E02-REQ-05 (OKR-7) — Substitute-weighted nDCG:** WHERE `substitute_gains` is configured, the ranking report shall show substitute-weighted nDCG beside the official-gain nDCG.
- **E02-REQ-06 — Official gains stay primary:** IF a report holds substitute-weighted nDCG without official-gain nDCG, THEN the report builder shall reject the report.
- **E02-REQ-07 — Recall@K:** The metric library shall compute Recall@10, @50 and @100 as relevant judged products in the top K divided by all relevant judged products.
- **E02-REQ-08 — Relevant label set:** Each metrics report shall record the relevant label set that Recall@K, MRR and MAP used.
- **E02-REQ-09 — MRR:** The metric library shall compute MRR from the rank of the first relevant product within the cutoff, scoring zero when none appears.
- **E02-REQ-10 — MAP:** The metric library shall compute average precision over every relevant judged product of a query, then average it over queries.
- **E02-REQ-11 — Substitute P@K and R@K:** The metric library shall compute Substitute Precision@K and Recall@K over the S-labelled judged products.
- **E02-REQ-12 (OKR-7) — Suitable@K:** The metric library shall compute Suitable@K as the share of the top K that is E or S with no Violated hard constraint.
- **E02-REQ-13 — Missing constraint states:** IF a top-K product carries no constraint states, THEN the metric library shall return null Suitable@K for that query with reason `missing_constraint_states`.
- **E02-REQ-14 — Tie-break:** WHEN two ranked products have equal scores, the metric library shall order them by (`product_locale`, `product_id`) ascending.
- **E02-REQ-15 — Duplicate IDs:** IF a ranked list repeats a product, THEN the metric library shall keep the first occurrence and count the repeat in `duplicate_ids`.
- **E02-REQ-16 — Empty ranked list:** IF a ranked list is empty, THEN the metric library shall score that query zero and keep it in the mean.
- **E02-REQ-17 — No relevant judgment:** IF a query has no relevant judged product for a metric, THEN the metric library shall exclude it from that mean and report the count.
- **E02-REQ-18 (OKR-3) — ESCI classification:** The metric library shall compute Macro-F1, Micro-F1, per-class precision, per-class recall and the E/S/C/I confusion matrix.
- **E02-REQ-19 — Task 3:** The metric library shall compute S-vs-not-S Macro-F1 and Micro-F1, mapping E, C and I to not-S.
- **E02-REQ-20 — Zero division:** IF a class has no predicted or no gold items, THEN the metric library shall set its undefined precision or recall to zero.
- **E02-REQ-21 — Violation rate:** The metric library shall compute violation rate as the share of top-K results with at least one gold Violated hard constraint.
- **E02-REQ-22 — False eligibility:** The metric library shall compute false eligibility rate as the share of results shown eligible whose gold state is Violated.
- **E02-REQ-23 — Unknown detection:** The metric library shall compute Unknown detection rate as the share of gold-Unknown cases that the system reports as Unknown.
- **E02-REQ-24 — Per constraint type:** The metric library shall report each P-D metric per constraint type: numeric, categorical, negation, compatibility, compound, unit, missing.
- **E02-REQ-25 — Span F1:** The metric library shall compute span F1 per attribute for query-side and product-side extraction, counting exact (attribute, start, end) matches.
- **E02-REQ-26 — Calibration:** The metric library shall compute expected calibration error and reliability-diagram bins with the bin count from `configs/evaluation.yaml`.
- **E02-REQ-27 (OKR-4) — Fixture agreement:** WHEN the default CPU selection runs, the fixture tests shall match every hand-computed value of the 3-query fixture to six decimals.
- **E02-REQ-28 — Per-query output:** WHEN a system is evaluated, the evaluation command shall write one CT-12 line per query with every spine-fixed field.
- **E02-REQ-29 — Failed query (FP-7):** IF retrieval raises `retrieval_unavailable` for a query, THEN the evaluation command shall write an empty ranked list marked failed.
- **E02-REQ-30 — P-A candidates:** WHEN protocol P-A runs, the evaluator shall rank only the judged products of each query from the reduced US version.
- **E02-REQ-31 — P-B candidates:** WHEN protocol P-B runs, the evaluator shall score retrieval over every US product in the CT-03 catalog.
- **E02-REQ-32 — P-C pairs:** WHEN protocol P-C runs, the evaluator shall score ESCI class predictions on the judged pairs of the large US version.
- **E02-REQ-33 — P-D gold:** WHEN protocol P-D runs, the evaluator shall read gold constraint states only from a CT-16 freeze manifest and record its hash.
- **E02-REQ-34 — P-E scope:** WHEN protocol P-E runs, the evaluator shall score each `test_unseen_product` query over its judged products listed in `unseen_product_ids`.
- **E02-REQ-35 — Report header:** WHEN an evaluation finishes, the report builder shall write CT-13 `metrics.json` with every common-header field.
- **E02-REQ-36 — Required metrics:** IF a report lacks a required metric of its protocol, THEN the report builder shall fail, naming the metric.
- **E02-REQ-37 — Lower-bound flag:** The report builder shall write `recall_is_lower_bound: true` on every P-B and P-E report.
- **E02-REQ-38 — Comparable-to:** IF a report other than P-A sets `comparable_to`, THEN the report builder shall reject the report.
- **E02-REQ-39 — Cross-protocol (AD-16):** IF a comparison pairs two different protocols, THEN the report builder shall reject it, naming both protocols.
- **E02-REQ-40 — Provenance (INV-22):** IF a report row lacks a CT-11 run record or a CT-12 per-query file, THEN the report builder shall reject the row.
- **E02-REQ-41 — Template fields:** IF a comparison report leaves a BENCHMARK_PLAN §9 template field empty, THEN the report builder shall fail, naming the field.
- **E02-REQ-42 — Negative results kept:** The report builder shall keep every comparison whose outcome is flat, negative or inconclusive, or whose decision is drop.
- **E02-REQ-43 — Recompute:** WHEN the evaluator recomputes a report from its stored CT-12 file, the evaluator shall reproduce the stored `metrics.json` values exactly.
- **E02-REQ-44 — Paired bootstrap (INV-1):** WHEN two systems are compared on one protocol and split, the statistics module shall resample whole queries for a paired 95% delta CI.
- **E02-REQ-45 — Resample record:** The statistics module shall record `n_resamples` and the bootstrap seed from `configs/evaluation.yaml` in each `comparisons[]` entry.
- **E02-REQ-46 — Unpaired queries:** IF two compared systems have different query ID sets, THEN the statistics module shall raise, naming the unmatched queries.
- **E02-REQ-47 — Per-system intervals:** Each `comparisons[]` entry shall record each system's own bootstrap 95% CI beside the delta CI.
- **E02-REQ-48 — Seeds:** WHEN a system has runs with several seeds, the report builder shall list the per-seed values, their mean and sample standard deviation.
- **E02-REQ-49 — Few seeds:** IF a reported main model has fewer than 3 seeds, THEN the report builder shall add a limitation naming the seed count.
- **E02-REQ-50 — Source buckets:** WHEN a ranking report is built, the evaluator shall break each ranking metric down by query `source` bucket.
- **E02-REQ-51 — Category breakdown:** WHERE per-query records carry a category field, the evaluator shall break each ranking metric down by category.
- **E02-REQ-52 — Wins and losses:** WHEN a comparison is reported, the report builder shall list the queries with the largest positive and negative per-query deltas.
- **E02-REQ-53 — Training loader (AD-7, INV-10):** IF a trainer, the negative miner, the calibrator or the router requests a frozen split, THEN the split loader shall raise `FrozenSplitError`.
- **E02-REQ-54 — Evaluation flag:** IF a frozen-split request lacks the frozen-evaluation flag or a resolved config hash, THEN the evaluation loader shall raise `FrozenSplitError`.
- **E02-REQ-55 — Before freeze (INV-3):** IF `test_official` or `test_unseen_product` is requested before a freeze record exists, THEN the guard shall raise `FrozenSplitError`.
- **E02-REQ-56 — Hash mismatch:** IF the request's resolved config hash differs from the freeze record, THEN the guard shall raise, naming both hashes.
- **E02-REQ-57 — Opening log:** WHEN the guard opens a frozen split, the guard shall append split, config hash, run ID and time to the run record and opening ledger.
- **E02-REQ-58 — Opened once (INV-3):** IF the opening ledger holds an opening of that test split under another config hash, THEN the guard shall raise `FrozenSplitError`.
- **E02-REQ-59 — Challenge-set reads:** WHEN a flagged P-D evaluation requests the frozen challenge set, the guard shall allow the read and log the opening.
- **E02-REQ-60 — Run-record gate:** IF a CT-11 run record lacks `seed` or `split_manifest_sha256`, THEN the run-record gate shall fail, naming the field.
- **E02-REQ-61 — Validation selection (INV-2):** IF a run record's `selection_reason` names a metric from a split other than validation, THEN the run-record gate shall fail.
- **E02-REQ-62 — TensorServe boundary (INV-23):** IF an `evaluation/`, `retrieval/` or `inference/` module imports a TensorServe package, THEN the import-boundary test shall fail.

### B0 and B1 baselines, pipeline skeleton and first benchmark (story 2)

- **E02-REQ-63 — B0 index:** WHEN the B0 build runs, the BM25 indexer shall index the CT-05 serialization of every CT-03 catalog product.
- **E02-REQ-64 — B0 tuning (INV-2):** WHEN B0 tuning runs, the tuner shall choose k1 and b from the config grid by the validation metric that `configs/retrieval.yaml` names.
- **E02-REQ-65 — B0 manifest:** The BM25 indexer shall write a CT-10 manifest holding library and version, k1, b, tokenizer settings, `catalog_sha256` and `serialization_version`.
- **E02-REQ-66 — BGE download gate (INV-24):** IF the owner has not approved the `BAAI/bge-small-en-v1.5` download, THEN the B1 builder shall stop before any network call.
- **E02-REQ-67 — B1 model manifest:** WHEN B1 loads its encoder, the B1 builder shall write a CT-09 manifest with the exact Hugging Face revision and query-prefix setting.
- **E02-REQ-68 — B1 exact index (AD-10):** The B1 builder shall build a flat inner-product index over L2-normalized float32 embeddings of every catalog product.
- **E02-REQ-69 — B1 index manifest:** The B1 builder shall write a CT-10 manifest holding model revision, dimension, normalization, distance, ID-map hash, `catalog_sha256` and `serialization_version`.
- **E02-REQ-70 — Pipeline construction (CT-14):** WHEN `SearchPipeline.from_config` runs, the pipeline shall load the CT-09 and CT-10 manifests and record its startup health state.
- **E02-REQ-71 — Manifest check (AD-9, INV-16):** IF an encoder–index compatibility field differs, THEN the pipeline shall refuse the dense index and record the mismatched field.
- **E02-REQ-72 — Refused B1:** IF the dense index is refused during a B1 evaluation, THEN the evaluation command shall stop, naming the mismatched field.
- **E02-REQ-73 — Unknown manifest version:** IF a CT-09 or CT-10 manifest has an unknown `schema_version`, THEN the manifest reader shall stop with an error naming it.
- **E02-REQ-74 — Absent stages:** The pipeline shall list every unbuilt stage as absent in its health state and in the run record.
- **E02-REQ-75 — Stage timer:** The pipeline shall return elapsed milliseconds for each built stage and `total`, keyed by the CT-18 stage names.
- **E02-REQ-76 — One branch per system:** WHEN an evaluation names B0 or B1, the pipeline shall run only that system's retrieval branch.
- **E02-REQ-77 — Deterministic order (AD-19):** WHEN the same request runs twice on fixed artifacts, the pipeline shall return the identical ranked list.
- **E02-REQ-78 — P-B through the pipeline (AD-2):** The P-B evaluation command shall obtain every ranked list through `SearchPipeline.search`.
- **E02-REQ-79 (OKR-1) — First ranking benchmark:** WHEN the S1 benchmark runs, the evaluator shall report B0 and B1 validation nDCG@10, nDCG@20 and MAP under P-A and P-B.
- **E02-REQ-80 (OKR-2) — First recall benchmark:** WHEN the S1 benchmark runs, the evaluator shall report B0 and B1 validation Recall@10, @50, @100 and MRR under P-B.
- **E02-REQ-81 — B1 against B0:** WHEN the S1 benchmark runs, the report builder shall report B1 − B0 with a paired 95% CI for each ranking and recall metric.
- **E02-REQ-82 — B0 reproducibility:** WHEN preprocess, split, B0 build and evaluation rerun from raw files with one config, the reproducibility gate shall reproduce B0 metrics exactly.
- **E02-REQ-83 — B1 reproducibility:** WHEN B1 reruns with one config, the reproducibility gate shall match its metrics within the tolerance in `configs/evaluation.yaml`.
- **E02-REQ-84 — Missing tolerance:** IF the B1 tolerance key is missing from `configs/evaluation.yaml`, THEN the reproducibility gate shall fail, naming the key.
- **E02-REQ-85 (OKR-11) — S1 evidence rows:** WHEN both reproducibility gates pass, the evaluation shall propose B0 and B1 evidence rows with every INV-22 field for owner approval.
- **E02-REQ-86 — Validation labels only (INV-3):** The S1 benchmark shall read labels only from the `train` and `validation` splits.

### Evaluator validity: B-A0 and the pooled audit (story 3)

- **E02-REQ-87 — B-A0 approval gate (INV-24):** IF the owner has not approved the MiniLM download and the B-A0 compute plan, THEN the B-A0 trainer shall not start.
- **E02-REQ-88 — B-A0 training data:** WHEN the B-A0 run starts, the trainer shall fine-tune `cross-encoder/ms-marco-MiniLM-L-12-v2` on reduced-version US train pairs.
- **E02-REQ-89 — B-A0 input:** The B-A0 trainer shall feed the query and the product title only, through the title-only serialization variant.
- **E02-REQ-90 — B-A0 selection (INV-2):** The B-A0 trainer shall select its checkpoint by validation P-A nDCG and name that metric in `selection_reason`.
- **E02-REQ-91 (OKR-4) — B-A0 on validation:** WHEN B-A0 is selected, the evaluator shall report its validation P-A nDCG beside B0 and B1, with `comparable_to` unset.
- **E02-REQ-92 — B-A0 deferred:** IF the owner rules out compute for B-A0, THEN the evaluation shall record B-A0 as DEFERRED with the owner's reason.
- **E02-REQ-93 — B-A0 manifest:** WHEN B-A0 training ends, the trainer shall write a CT-09 manifest naming the base checkpoint revision and the title-only `serialization_version`.
- **E02-REQ-94 — B-A0 run record:** WHEN B-A0 training ends with any outcome, the trainer shall write a CT-11 run record that passes the run-record gate.
- **E02-REQ-95 — Audit sample:** WHEN the owner starts the pooled audit, the audit command shall sample `audit.n_queries` validation queries, default 50, with the config seed.
- **E02-REQ-96 — Audit split guard (INV-3):** IF an audit sample holds a query outside validation, THEN the audit command shall raise, naming the query.
- **E02-REQ-97 — Audit pool:** The audit command shall pool the top-10 unjudged products of every listed system per sampled query, deduplicated by product key.
- **E02-REQ-98 — Label sheet:** The audit command shall write a label sheet with query text, product serialization and an empty E/S/C/I label column.
- **E02-REQ-99 — Blind sheet:** The audit command shall omit from the label sheet which system retrieved each product.
- **E02-REQ-100 — Label check:** IF a label sheet row is empty or holds a label outside E/S/C/I, THEN the audit scorer shall fail, naming the row.
- **E02-REQ-101 (OKR-2) — Bias estimate:** WHEN the sheet is complete, the audit scorer shall report each system's share of pooled unjudged top-10 products labelled E or S, with 95% CI.
- **E02-REQ-102 — Audit in P-B reports:** WHEN an audit estimate exists, the report builder shall attach it as `pooled_audit` to the P-B reports of the audited systems.

### One-time test opening, final, ablation and sensitivity tables (story 4)

- **E02-REQ-103 — Freeze record:** WHEN the owner freezes the final configuration, the freeze command shall record each system's config SHA-256, artifact IDs, index IDs and split manifest hash.
- **E02-REQ-104 — Artifact pre-flight:** IF a system in the freeze record lacks an artifact or manifest, THEN the opening command shall stop before loading test labels, naming the system.
- **E02-REQ-105 — Leakage pre-flight (INV-4):** IF E01's leakage tests have not passed on the frozen split manifest, THEN the opening command shall stop before loading test labels.
- **E02-REQ-106 — Owner opening (INV-3):** WHEN the owner runs the opening command with the frozen-evaluation flag, the evaluator shall evaluate every frozen system on both test splits.
- **E02-REQ-107 — Protocols at opening:** The opening command shall run P-A, P-B and P-C on `test_official`, P-E on `test_unseen_product` and P-D on the frozen challenge version.
- **E02-REQ-108 (OKR-1) — Final system table:** WHEN the opening finishes, the report builder shall write one B0–B8 table per protocol with paired 95% CIs against B0 and B1.
- **E02-REQ-109 (OKR-1) — Unseen beside official:** The final report shall place each system's P-E row beside its official-test row.
- **E02-REQ-110 (OKR-3) — Classification table:** The final P-C table shall list Macro-F1, Micro-F1 and Task 3 F1 beside the Amazon references 0.23 / 0.62 and 0.44 / 0.76.
- **E02-REQ-111 (OKR-4) — B-A0 against 0.83:** WHERE B-A0 is frozen, the final P-A table shall report its official-test nDCG with `comparable_to: amazon-task1-baseline-0.83`.
- **E02-REQ-112 — Agreement tolerance:** The B-A0 row shall show its delta to 0.83 beside the configured tolerance, or `pending OQ-4` when the tolerance is unset.
- **E02-REQ-113 (OKR-7) — Suitable table:** The final report shall list Suitable@10, Substitute P@10 and Substitute R@10 for every frozen system that has constraint states.
- **E02-REQ-114 — Ablation table:** The ablation table shall report each one-change step from B0 to B8, experiments A/B/C, single- vs multi-task and title-only vs full text.
- **E02-REQ-115 — Ablation provenance:** The ablation table shall cite each row's CT-13 report and run record and label the row's split.
- **E02-REQ-116 — Sensitivity table (INV-2):** The sensitivity table shall report λ₁, λ₂, α, T, cascade threshold, RRF k and rerank K from validation runs only.
- **E02-REQ-117 — Missing study:** IF an ablation or sensitivity row has no run, THEN the table builder shall show the row as missing, naming its owning epic.
- **E02-REQ-118 — Calibration on test:** The final report shall include ECE and reliability-diagram bins for the frozen teacher and student on `test_official`.
- **E02-REQ-119 — Final error analysis:** The final report shall break official-test nDCG@10 down by query `source` bucket for B0, B1 and B8.
- **E02-REQ-120 (OKR-11) — Every number linked (INV-22):** IF a final-table number has no CT-11 run record or CT-12 file, THEN the table build shall fail, naming the number.
- **E02-REQ-121 — Final evidence rows:** WHEN the final tables pass the link check, the evaluation shall propose evidence rows for owner approval without moving any evidence label.

## Story Coverage Matrix

| Story | Chunky Vertical Slice | Requirements Covered | Binding Invariants | OKRs Moved |
| --- | --- | --- | --- | --- |
| **S1** (id 1) [Evaluator matches hand calculations and guards the frozen tests](tickets/story-evaluator-matches-hand-calculations-and-guards-the-frozen-te.md) | Metric library, P-A … P-E, CT-12 writer, CT-13 report builder, paired bootstrap and seeds, frozen-test guard and run-record gate, all on the hand-made 3-query fixture | E02-REQ-01 … E02-REQ-62 | INV-1, INV-2, INV-3, INV-10, INV-22, INV-23 | OKR-3, OKR-4, OKR-7 |
| **S2** (id 2, hitl) [B0 and B1 baselines reproduce from stored data and config](tickets/story-b0-and-b1-baselines-reproduce-from-stored-data-and-config.md) | B0 BM25 tuned on validation, B1 exact BGE index, CT-09/CT-10, retrieval-only `SearchPipeline` skeleton, first validation benchmark, reproducibility gate, S1 evidence | E02-REQ-63 … E02-REQ-86 | INV-2, INV-3, INV-16, INV-22, INV-24 | OKR-1, OKR-2, OKR-11 |
| **S3** (id 3, hitl) [Evaluator validity checked against B-A0 and a pooled audit](tickets/story-evaluator-validity-checked-against-b-a0-and-a-pooled-audit.md) | B-A0 trained and read on validation under P-A (or DEFERRED), blind pooled audit of about 50 validation queries | E02-REQ-87 … E02-REQ-102 | INV-2, INV-3, INV-22, INV-24 | OKR-2, OKR-4 |
| **S4** (id 4, hitl) [Frozen tests open once for the final B0-B8 tables](tickets/story-frozen-tests-open-once-for-the-final-b0-b8-tables.md) | Freeze record, pre-flight, single owner opening, final B0–B8 tables per protocol, ablation and sensitivity tables, link check, evidence | E02-REQ-103 … E02-REQ-121 | INV-2, INV-3, INV-4, INV-10, INV-22, INV-24 | OKR-1, OKR-3, OKR-4, OKR-7, OKR-11 |

## Done when

- Exit gate (PRD Epic Map, verbatim): S1 — "Metrics match hand calculations on a 3-query fixture (perfect order, reversed, ties, empty, duplicates). Re-running from raw files reproduces the split hashes and baseline numbers. Leakage tests pass. **Exit:** baseline results reproduce from stored data and config." S6 (shared with E07) — "Every reported number links to raw outputs."
- Check when done (PRD Epic Map): B0 and B1 numbers reproduce from stored data and config.
- The OKR-1, OKR-2, OKR-3, OKR-4, OKR-7, OKR-11 bands named in the OKRs table for this epic's tier are read on validation (INV-2), with paired-bootstrap 95% CIs over queries, and any shortfall is recorded with its error analysis.
- The default CPU test selection (`-m "not needs_data and not slow and not gpu and not bench"`) passes, including this epic's tests: `unit` (nDCG with official gains, Recall@K, MRR, MAP, Suitable@K, Macro-F1, paired bootstrap on known inputs), `fixture` (3-query fixture: perfect order, reversed, ties, empty, duplicates, with hand-computed expected values), `gate` (frozen-test guard raises for trainers, miner, calibrator and router; report builder rejects cross-protocol comparisons; a run record without seed or split hash fails) and the reproducibility gate for B0.
- Every number this epic reports names its protocol, split manifest hash, command, config, seed, hardware and raw per-query output path (INV-22), and the after-milestone checklist (BUILD_PLAN.md §5) has run: README, diagrams, limitations, evidence rows, negative results kept.
- S6 (PRD A-4): the opening ledger holds exactly one `test_official` and one `test_unseen_product` opening under the freeze hash (INV-3), and the final B0–B8, ablation and sensitivity tables pass the link check (E02-REQ-120) before E07 presents them.

## Boundaries

- Non-goal: the P-F latency harness and Pareto plot; epic-efficient-inference owns CAP-10 (Source conflict SC-4).
- Non-goal: the technical report, model card and data card; epic-serving-demo-and-report presents E02's final tables (PRD A-4).
- Non-goal: fine-tuned retrieval and fusion; epic-neural-retrieval-hard-negatives extends B0/B1 into the online retrieval branch (PRD A-3).
- Non-goal: beating the KDD Cup 2022 winner (0.9043) as a goal; it is reference only.
- Touch point: Hugging Face `BAAI/bge-small-en-v1.5` (B1) and `cross-encoder/ms-marco-MiniLM-L-12-v2` (B-A0) — download needs owner approval (INV-24); owner: epic-evaluation-harness-and-baselines.
- Touch point: experiment tracker (O-09) — mirrors CT-11 through a thin adapter (AD-13); owner: epic-data-foundation-and-splits opens it.
- Touch point: `SearchPipeline` (CT-14) for end-to-end P-B evaluation — owner unresolved (Source conflict SC-2).

## Epic Map detail

Copied verbatim from the PRD Epic Map so this epic stands alone for refinement.

- **Milestones / tier / after:** S1 (harness, B0, B1, B-A0), S2–S5 (evaluates every comparison), S6 (one-time test opening, final tables) · Core → Full · after: E01.
- **Owns / moves:** CAP-2, CAP-3 (B0/B1 build), CAP-12 (statistics) · OKR-1, OKR-2, OKR-3, OKR-4, OKR-7, OKR-11 · tracker items 2 and 10 · supports SR-T1…SR-T6 protocol labels.
- **Outputs:** `src/substituterank/evaluation/` metrics and protocols P-A…P-E; 3-query fixture tests; paired-bootstrap module; BM25 index tuned on validation (B0); pretrained BGE-small exact search (B1); B-A0 reproduction (if compute allows); first benchmark; pooled audit of about 50 queries for P-B; per-category and source-bucket error analysis; final B0–B8 tables; ablation and sensitivity tables; per-query output files.

Saved for this epic:

- Metrics: Recall@10/50/100, MRR, approximate-index recall; nDCG@10/@20 with official gains, MAP; Substitute P@K, R@K, Suitable@K, optional substitute-weighted nDCG (1.0 / 0.5 / 0.01 / 0) next to official; Macro/Micro F1, per-class P/R, confusion matrix, Task 3 S-vs-not-S; P-D metrics (span F1, violation rate, false eligibility, Unknown detection, per type).
- Statistics: paired bootstrap 1,000–10,000 query resamples; at least 3 seeds where compute allows; error analysis by product category and query source bucket; P-E beside the official test; reliability diagrams; one change at a time (B0→B8, A/B/C, single vs multi-task, title-only vs full text); sensitivity of λ₁, λ₂, α, T, cascade threshold, RRF k, rerank K.
- Report template per comparison: question · B-IDs · protocol · split manifest hash · model and data revisions · command and config · seeds · hardware · values with units and n · paired 95% CI · per-query path · win/loss examples · keep/drop decision · limitations; negative and inconclusive results stay.
- B-A0 = fine-tuned `cross-encoder/ms-marco-MiniLM-L-12-v2` on query + title (Amazon US Task 1 baseline, nDCG 0.83 with Terrier 5.5). Published references: Task 2 0.23/0.62, Task 3 0.44/0.76 (MLP over multilingual BERT); Task 1 winner 0.9043 (Zhang et al., arXiv:2208.02958) is reference only.
- Comparisons carry "same released split, protocol P-A"; the released `split=test` differs from the competition private test.
- Related-work baseline to read: Jeronymo et al., "A Boring-yet-effective Approach for the Product Ranking Task".
- BM25 library (`bm25s` or Pyserini) picked in S1; k1 and b tuned on validation.

Architecture anchors (spine and contracts; the crosswalk translates the spine's provisional capability ids):

- Spine capability: spine CAP-6 (evaluation and reporting) without reports and cards (E07), plus the B0 part of spine CAP-1 and the B1 part of spine CAP-2 (Source conflict SC-1).
- Architecture decisions: AD-7, AD-8, AD-10, AD-13, AD-16, AD-17, AD-19.
- Contracts: CT-10 for the B0 BM25 and B1 exact indexes (SC-1), CT-11 run record (extends E01's writer), CT-12 per-query outputs, CT-13 metrics report for P-A…P-E (P-F: SC-4).
- Failure paths: FP-7 counts a query as failed in evaluation.

## References

- parent — docs/bmad/initiative-substituterank/initiative-substituterank.md, sections Capabilities, Invariants, Notes
- prd — docs/bmad/initiative-substituterank/prd-substituterank/prd-substituterank.md, section Epic map › E02: Evaluation harness and baselines
- prd — docs/bmad/initiative-substituterank/prd-substituterank/prd-substituterank.md, sections OKRs, Invariants, Shared nouns and seams, Journeys, Deferred decisions and risks
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, sections Invariants and decisions, Failure and degradation paths, Test architecture, Contract index, Explicitly deferred decisions
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md
- crosswalk — docs/bmad/initiative-substituterank/spine-prd-crosswalk.md, rows for E02
- plan — docs/plans/BUILD_PLAN.md, section 2 Milestones
- plan — docs/plans/TRAINING_PLAN.md; docs/plans/BENCHMARK_PLAN.md; docs/ARCHITECTURE.md; docs/RESEARCH_FOUNDATION.md
- decisions — docs/DECISIONS.md

## Notes

- Waits on epic-data-foundation-and-splits because: B0, B1 and every protocol read the processed parquet and the split manifest; the metrics module and the 3-query fixture can start in parallel (phase table: S1 is "E01 ‖ E02"), so the epic file carries no whole-epic gate.
- Open question: OQ-2 — Exact thresholds for Recall@100 "most known suitable" and the distillation retention and speed-up bands; owner, after S1 measurements.
- Open question: OQ-4 — How close B-A0 must be to the official 0.83 to call the evaluator trusted; owner, S1.
- Open question: OQ-9 — Owner review of every proposed Passable / Good / Excellent band (PRD A-1); before S1.
- Open question: O-03 — Scope tier and calendar; blocks S1 start. Owner.
- Open question: O-09 — Experiment tracking; blocks S1. Owner.
- Open question: Reproducibility tolerance values for neural metrics (spine deferred decision); evaluation arch-epic at the first S2 rerun.
- Assumption: PRD A-3 — E02 builds the BM25 index and exact BGE search as baselines; E03 extends them into the online retrieval branch.
- Assumption: PRD A-4 — E02 owns the one-time S6 test opening and final tables; E07 owns the report that presents them.
- Open question: E02 reads later epics' outputs (S2–S6 comparisons, S6 final B0–B8 tables, OKR-1 Good on B8, OKR-3 on E04, OKR-7 on B4 and B6-rules), so those story-level waits point at later epics — see the initiative Notes.
- Open question: Where B-A0 (a fine-tuning run in S1) runs while S0–S1 is set to local CPU — see the initiative Notes.
- Source conflict: SC-1, SC-2, SC-4, SC-13 — see the initiative Notes.
- Decision: 2026-12-21 — Scope, name, covers, okrs and after adopted verbatim from the PRD Epic Map; epic left `refined: false` with no Requirements (slice.md, Initiative into epics).
- Decision: 2026-12-21 — PRD judgment gate: no `prd-epic` is needed. The Epic Map detail, PRD A-3 / A-4, spine and contracts v1.1.0 and BENCHMARK_PLAN.md settle behaviour, failure paths and measurement; the remaining gaps are owner calls recorded below, not product discovery.
- Decision: 2026-12-21 — Requirements E02-REQ-01 … E02-REQ-121 derived (see Requirements). Sliced into four journey stories in one `evaluation/` lane, ordered riskiest first: 1 harness on the 3-query fixture (no real data, so it runs beside E01), 2 B0/B1 with the pipeline skeleton and S1 reproducibility, 3 evaluator validity (B-A0, pooled audit), 4 the S6 opening and final tables. Sofia's cut; no slice map exists.
- Decision: 2026-12-21 — The pooled audit sits with B-A0 in story 3 because both check the evaluator against outside judgment. If B-A0 stays blocked by its Unknown, the audit can move into story 2 without changing any E02-REQ line.
- Decision: 2026-12-21 — Cross-epic `after`: story 1 → `1.1` (E01 scaffold, markers, CT-11 writer), story 2 → `1.3` (frozen split manifest). Story 4 also needs `3.4`, `3.5`, `4.3`, `5.5` and `6.3`, but declaring them now closes a cycle that `tickets.py` rejects for the whole tree, because E03 entries 1, 3, 5 and E05 entry 2 wait on this whole epic. Story 4 carries an `unknown` until they are declared.
- Decision: 2026-12-21 — Repoint requests for the coordinator (not edited here): E03 entries 1, 3 and 5 → `2.2` (B0 index, B1 baseline, skeleton); E05 entry 2 → `2.1` (P-D metrics, CT-12 format); E07 entry 2 → `2.4` (opening and final tables). After that, story 4 declares its five waits; they stay `undeclared_after` / `order_conflict` at initiative level, which is option (a) of the initiative question below.
- Decision: 2026-12-21 — Initiative question "E02 reads later epics' outputs": S2–S5 comparisons follow option (b), since E03 … E06 run them with story 1's harness; the S6 opening and final tables stay in E02 (story 4) under PRD A-4, option (a). Option (c) and SC-E07-1 stay with John and the owner.
- Decision: 2026-12-21 — Contracts v1.1.0 state that they resolve SC-1 (B0, B1 and their CT-10 manifests in E02), SC-2 (CT-14 skeleton introduced by E02 in S1, story 2) and SC-4 (P-A … P-E in E02, P-F in E06). This epic follows v1.1.0; the Boundaries touch point on SC-2 and the initiative Notes still read as open until synced.
- Decision: 2026-12-21 — Epic risk raised to high (the stories' highest). `plan_checkpoint` on stories 1, 2 and 4; `done_checkpoint` on 2 (S1 exit) and 4 (single opening).
- Decision: 2026-12-21 — Epic stays `refined: false`: SC-E02-2 is a conflict with INV-3 on the OKR-4 Good reading, and B-A0's compute location is open. Every other line is settled. All four stories stay `refined: false` until the owner approves them.
- Decision: 2026-12-21 — Validation checks ran inline, without subagents, following the owner's request to avoid parallel agents. Commit skipped: the owner has not approved commits (INV-24, O-12).
- Source conflict: SC-E02-1 Error analysis by product category — BENCHMARK_PLAN.md §6 asks for it; RESEARCH_FOUNDATION.md §2.3 says ESCI has no category tree. E02-REQ-51 groups by category only where a per-query category field exists (for example E05's query extractor `category`). Owner, with John.
- Source conflict: SC-E02-2 B-A0 against 0.83 before S6 — BENCHMARK_PLAN.md §1–§2 ("reproduce B-A0 before other claims") and OKR-4 Good ("B-A0 in S1 if compute allows") need P-A on `split=test`, which INV-3 opens only once, in S6. Options: (a) read B-A0 on validation in S1 and beside 0.83 at the S6 opening (the current lines, E02-REQ-91, E02-REQ-111); (b) the owner records a B-A0-only test read in S1 as an INV-3 exception; (c) compare validation with 0.83 in S1, labelled not comparable. Owner, with John. Blocks `refined: true`.
- Open question: Default relevant label set for Recall@K, MRR and MAP until O-04 is answered; E02 records the set (E02-REQ-08) and the S1 benchmark reports E-only and E + S side by side. Owner (O-04).
- Open question: How "a paired-bootstrap 95% CI of the delta excluding 0 (D-019)" in the OKR bands is read — the paired delta CI excluding zero, or the two systems' own CIs not overlapping. E02-REQ-47 records both. Owner, with OQ-9.
- Open question: The CT-09 `role` for B-A0 and the CT-12 `system_id` for the experiment B intermediate model; neither closed set lists them (see also E03's fused-pool question). Winston.
- Open question: Which systems the pooled audit pools beyond B0 and B1, and whether it reruns in S6 with the final systems. Owner.
- Open question: Where the pooled-audit label sheet is stored (tracked like `data/challenge_sets/` or git-ignored), together with the spine's open question on `experiments/` tracking. Owner, by S1.
- Assumption: Metric mechanics the sources leave open, each reversible: linear gains with log2(rank + 1) discount; duplicates kept once with a count; no-relevant queries excluded with a count; undefined precision or recall zero; exact-match span F1; percentile bootstrap; Suitable@K counts Unknown as not Violated (BENCHMARK_PLAN.md §5.2 verbatim) and is null without states.
- Assumption: A repeat opening under the same frozen config hash counts as the same opening (it reproduces a row, as E07's demo step 5 needs) and is logged as a repeat; any other hash is refused (E02-REQ-58).
- Assumption: E02-REQ-34 scores each unseen-product query over its judged products in `unseen_product_ids`, which holds under either reading of SC-E01-1, so that conflict does not block this epic.
- Assumption: OQ-10 / SC-10 and the E04 ↔ E05 ordering question stay open in the initiative Notes; no E02 line depends on their outcome.
