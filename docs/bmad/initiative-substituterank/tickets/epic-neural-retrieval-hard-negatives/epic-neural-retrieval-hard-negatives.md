---
type: epic
title: "Neural retrieval with constraint-aware hard negatives"
parent: initiative-substituterank
covers: ["CAP-3", "CAP-4", "E03"]
okrs: ["OKR-1", "OKR-2"]
invariants: ["INV-1", "INV-2", "INV-3", "INV-6", "INV-8", "INV-9", "INV-10", "INV-16", "INV-22", "INV-24"]
sources: ["docs/bmad/initiative-substituterank/initiative-substituterank.md", "docs/bmad/initiative-substituterank/prd-substituterank/prd-substituterank.md", "docs/plans/TRAINING_PLAN.md", "docs/plans/BENCHMARK_PLAN.md", "docs/plans/BUILD_PLAN.md", "docs/ARCHITECTURE.md", "docs/RESEARCH_FOUNDATION.md", "docs/DECISIONS.md"]
companions: ["docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md", "docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md", "docs/bmad/initiative-substituterank/spine-prd-crosswalk.md"]
after: ["epic-data-foundation-and-splits"]
refined: false
risk: high
---

<!-- Refinement in progress: Requirements derived 2026-12-21 (headless Sofia run). `refined: false` stays because O-04, OQ-10 / SC-10, O-13 and O-14 are open and block S2 work (see Notes). -->

# Neural retrieval with constraint-aware hard negatives

## Description

This epic delivers a fine-tuned BGE bi-encoder and fused candidate pool that separate "semantically similar" from "functionally suitable". It is E03 of the [initiative](../../initiative-substituterank.md), adopted verbatim from the [PRD Epic Map](../../prd-substituterank/prd-substituterank.md); it advances in S2, S3 (fusion acceptance) (Core). Its Requirements below come from the parent capabilities it covers, the Epic Map detail, the PRD, the architecture spine and the settled plans ([training](../../../../plans/TRAINING_PLAN.md) §3–4, [benchmark](../../../../plans/BENCHMARK_PLAN.md), [build](../../../../plans/BUILD_PLAN.md) §2–3.1).

## Outcome

The owner can show, with the experiment A/B/C table and paired CIs, whether constraint-aware hard-negative mining helps a fine-tuned BGE bi-encoder separate semantically similar from functionally suitable products beyond semantic closeness, and the fused top-100 pool feeds the reranker.

## OKRs

| ID | Measure | Baseline | Passable | Good | Excellent | How Measured | Owning Stories |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **OKR-1 — Ranking quality** | nDCG@10 (and @20, MAP) with official ESCI gains | Not measured. Reference: Amazon 0.83 (P-A) | B4 beats B0 and B1 with a paired-bootstrap 95% CI of the delta excluding 0 (D-019) on validation (P-A, P-B) | Frozen final system (B8) beats B0 and B1 with a paired 95% CI of the delta excluding 0 (D-019) on the official test, opened once (P-A); P-E reported beside it | A stretch item (e.g. domain-adaptive MLM) adds a measured gain over its supervised baseline (B4 or B5) with CIs; threshold TARGET_ONLY | P-A, P-B, P-E; validation at S1–S5; test once at S6 | S1 (B2 nDCG vs B1), S4 (A/B/C nDCG); the bands themselves are read on B4 (E04) and B8 (E06) |
| **OKR-2 — Candidate recall** | Recall@10/50/100 and MRR, judged-recall lower bound | Not measured | S2 exit: B2/B3 beats B1 on validation Recall@100, or an error analysis explains why not | Experiment C (B3) beats experiment A (B2) with a paired 95% CI of the delta excluding 0 (D-019); Recall@100 "finds most known suitable products", exact threshold TARGET_ONLY (set after S1, OQ-2) | Pooled audit (about 50 queries) sizes the lower-bound bias; HNSW approximate-index recall reported against exact top-K | P-B, P-E; after each mining round (S2); S6 | S1, S2 (B2 vs B1), S3 (B vs A), S4 (A/B/C, C vs A), S5 (fused pool vs each branch); Excellent band owned by E02 (pooled audit) and E08 (HNSW) |

Counter-metrics that bind this epic (PRD, verbatim):

- **P-E unseen-product results beside the official test** keep **OKR-1** honest against memorized products.
- **Pooled audit of unjudged results** keeps **OKR-2** honest about the lower bound.

Bands are proposals the owner has not reviewed (PRD A-1, OQ-9); every value is TARGET_ONLY until a real run is recorded (D-002).

## Invariants

This epic inherits every INV-1 … INV-24 from the parent. These bind it most directly (PRD, verbatim):

- **INV-1 — Query-grouped splits:** The split builder shall place each query_id and each near-duplicate query cluster in exactly one split.
- **INV-2 — Validation-only selection:** The training and evaluation pipeline shall make every hyperparameter, checkpoint, K, threshold, λ, temperature and filter-vs-demote choice on the validation split.
- **INV-3 — Test opened once:** The owner shall open the official test and the unseen-product test once, in S6, with the configuration frozen.
- **INV-6 — Signal-preserving text:** The preprocessing pipeline shall keep numbers, units, model numbers and the words *not*, *without* and *no*.
- **INV-8 — Positives masked:** The contrastive trainer shall remove each query's known positives from that query's in-batch denominator.
- **INV-9 — Unjudged is not negative:** IF a mined candidate is unjudged above the false-negative margin, or its constraint state is Unknown, THEN the negative miner shall drop the candidate.
- **INV-10 — Challenge set never trains:** The training pipeline shall exclude every human-reviewed challenge-set test item from every training set.
- **INV-16 — Manifest match:** IF the model/index manifest does not match the loaded model, THEN the inference pipeline shall refuse the dense index and serve with `degraded=lexical_only`.
- **INV-22 — Protocol-labelled numbers:** Each reported number shall name its protocol, split manifest hash, command, config, seed, hardware and raw per-query output path.
- **INV-24 — Owner-gated actions:** IF a download, training run, paid compute, commit, push or public deployment lacks the owner's explicit approval, THEN the agent shall not start the action.

## Requirements

Derived 2026-12-21 from the sources above. Each line is one atomic EARS clause. Thresholds stay TARGET_ONLY; no line holds a measured number.

### Bi-encoder training, ladder, manifests and index (S1 story)

- **E03-REQ-01 — Shared BGE encoder:** The retriever trainer shall fine-tune one shared `BAAI/bge-small-en-v1.5` encoder for queries and products at the revision pinned in config.
- **E03-REQ-02 — Embedding contract:** The bi-encoder shall output 384-dimension L2-normalized float32 vectors and score each query–product pair by inner product.
- **E03-REQ-03 — Contrastive loss:** The retriever trainer shall minimize an InfoNCE multiple-negatives loss over in-batch negatives at the temperature τ set in config.
- **E03-REQ-04 — Positive masking (INV-8):** WHEN a batch holds a product judged positive for query q, the retriever trainer shall remove that product from q's in-batch denominator.
- **E03-REQ-05 — Positive policy recorded (O-04):** The retriever trainer shall copy the positive policy, w_S and the multi-positive form from config into the run record.
- **E03-REQ-06 — Unset policy:** IF the config leaves the positive policy or the multi-positive form unset, THEN the retriever trainer shall stop before step 1 with an error.
- **E03-REQ-07 — Train split only (INV-1):** The training sampler shall draw examples only from query IDs listed in the CT-04 `train` split.
- **E03-REQ-08 — Sampler leak refused (AD-7):** IF the training sampler requests a query outside the CT-04 `train` split, THEN the split loader shall raise an error naming that split.
- **E03-REQ-09 — Frozen split refused (INV-3):** IF the retriever trainer requests labels from `test_official`, `test_unseen_product` or `challenge`, THEN the split loader shall raise an error.
- **E03-REQ-10 — Challenge items excluded (INV-10):** IF a training example's query matches a challenge-set item, THEN the retriever trainer shall stop before step 1 and name the item_id.
- **E03-REQ-11 — One serializer (INV-6, AD-14):** The retriever trainer and the catalog encoder shall build product text only through the CT-05 serializer.
- **E03-REQ-12 — Validation selection (INV-2):** The retriever trainer shall select τ, learning rate, early-stop step and checkpoint by a validation metric named in `selection_reason`.
- **E03-REQ-13 — Smoke rung:** WHEN the smoke rung runs offline on CPU with a tiny random-init model, the retriever trainer shall log a final loss below its first-step loss.
- **E03-REQ-14 — Checkpoint round-trip:** WHEN a saved bi-encoder checkpoint is reloaded, the bi-encoder shall return embeddings identical to the pre-save embeddings for the same inputs.
- **E03-REQ-15 — Checkpoint cadence (AD-21):** The retriever trainer shall write a checkpoint every N steps, with N from config, and at each epoch end.
- **E03-REQ-16 — Resume:** WHEN restarted after an interruption, the retriever trainer shall continue from the last checkpoint's step, optimizer state and data position.
- **E03-REQ-17 — Ladder rung recorded:** The retriever trainer shall record the ladder rung (smoke, pilot or full) and the number of training pairs in every run record.
- **E03-REQ-18 — Seconds per step:** The retriever trainer shall record `seconds_per_step` measured on the run's own hardware in every run record.
- **E03-REQ-19 — Run record (INV-22):** WHEN a training run ends with any outcome, the retriever trainer shall write a CT-11 run record that passes the E02 run-record gate.
- **E03-REQ-20 — Model manifest (CT-09):** WHEN a checkpoint is selected, the retriever trainer shall write a CT-09 manifest with role `bi_encoder`, its embedding dimension, `l2` normalization and `cosine` similarity.
- **E03-REQ-21 — Exact index (CT-10, AD-10):** WHEN a selected checkpoint encodes the CT-03 catalog, the index builder shall write a FAISS flat inner-product index with a CT-10 manifest.
- **E03-REQ-22 — Vector count mismatch:** IF the encoded vector count differs from the CT-03 catalog row count, THEN the index builder shall stop without writing a manifest.
- **E03-REQ-23 — Compatible index loads:** WHEN the pipeline starts with the fine-tuned index and its own encoder, the startup check shall report the dense branch healthy with no `degraded` code.
- **E03-REQ-24 — Artifacts outside git:** The retriever trainer and the index builder shall write checkpoints, embeddings and indexes only under git-ignored paths.
- **E03-REQ-25 (OKR-2) — B2 vs B1 recall:** WHEN B2 is selected, the evaluation run shall report validation P-B Recall@10/50/100 and MRR deltas against B1 with paired-bootstrap 95% CIs.
- **E03-REQ-26 (OKR-1) — B2 vs B1 ranking:** WHEN B2 is selected, the evaluation run shall report validation P-B nDCG@10, nDCG@20 and MAP deltas against B1 with paired-bootstrap 95% CIs.
- **E03-REQ-27 — No-gain error analysis:** IF the B2−B1 Recall@100 paired 95% CI includes zero, THEN the B2 report shall add an error analysis by category and source bucket.
- **E03-REQ-28 — Lower bound labelled:** The P-B report for each E03 system shall mark recall as a lower bound and name the positive policy it used.

### First RunPod GPU run (S2 story, person in the loop)

- **E03-REQ-29 — Owner gate (INV-24):** IF the RunPod account (O-13) or the per-run and project caps (O-14) are unrecorded, THEN the agent shall not launch a pod.
- **E03-REQ-30 — Pre-estimate gate:** IF a pod run lacks a pre-estimate from measured seconds/step, or exceeds the per-run or remaining project cap, THEN the launch check shall refuse it.
- **E03-REQ-31 — Credential source:** The pod tooling shall read the RunPod key only from the `RUNPOD_API_KEY` environment variable loaded from the git-ignored `.env`.
- **E03-REQ-32 — Key never written:** IF the RunPod key text appears in a run record, log, config or document, THEN the secret-leak gate shall fail.
- **E03-REQ-33 — Right-sized GPU:** The operator shall rent a 16–24 GB GPU for BGE-small runs unless a measured run shows a 24 GB card cannot finish the job.
- **E03-REQ-34 — Upload hash check:** IF pod data or config differs from the SHA-256 values in the run record, THEN the retriever trainer shall stop before step 1.
- **E03-REQ-35 — GPU checks first:** WHEN the first pod starts, the operator shall run the `gpu`-marked trainer tests before any pilot or full training step.
- **E03-REQ-36 — Ladder gate:** IF a full-subset run names no pilot run with outcome `improved` or a linked error analysis, THEN the training command shall refuse to start.
- **E03-REQ-37 — Pull back:** WHEN a pod run ends, the operator shall copy checkpoints and the run record from `/workspace` to `experiments/<run-id>/` before shutdown.
- **E03-REQ-38 — Teardown:** WHEN the copied files match their SHA-256 values, the operator shall terminate the pod and delete every network volume.
- **E03-REQ-39 — Cost fields:** IF a RunPod run record lacks gpu_type, pod_hours, hourly_price_usd, cost_usd, pre_estimate_usd, pod_terminated or volume_deleted, THEN the run-record gate shall reject it.
- **E03-REQ-40 (OKR-2) — Scaled B2 re-read:** WHEN the full-rung B2 checkpoint is pulled back, the evaluation run shall repeat the E03-REQ-25 and E03-REQ-26 comparisons against B1.

### Negative miner and experiment B (S3 story)

- **E03-REQ-41 — Miner train split only (INV-1):** The negative miner shall mine candidates only for query IDs listed in the CT-04 `train` split.
- **E03-REQ-42 — Judged unsuitable kept:** WHEN a mined candidate is judged C or I for the training query, the negative miner shall keep it as that query's hard negative.
- **E03-REQ-43 — Suitable never negative:** IF a mined candidate is judged E or S for the training query, THEN the negative miner shall exclude it from that query's negatives.
- **E03-REQ-44 — False-negative margin (INV-9):** IF a mined candidate is unjudged for the query and scores above the positive's score minus the margin, THEN the negative miner shall drop it.
- **E03-REQ-45 — Margin chosen on validation (INV-2):** The mining run record shall name the false-negative margin and the validation metric that chose it.
- **E03-REQ-46 — Challenge items excluded (INV-10):** IF a mining query matches a challenge-set item, THEN the negative miner shall stop with an error naming the item_id.
- **E03-REQ-47 — Negative-set provenance:** WHEN a mining run finishes, the negative miner shall write the negative set with its SHA-256, round, source and per-reason drop counts.
- **E03-REQ-48 — BM25 negative source:** WHEN experiment B mines, the negative miner shall take candidates from E02's B0 BM25 index named by its CT-10 manifest.
- **E03-REQ-49 — Ablation parity:** IF two experiment configs differ in any key besides the negative source, THEN the ablation runner shall refuse to start the second experiment.
- **E03-REQ-50 (OKR-2) — B vs A:** WHEN experiment B finishes, the evaluation run shall report its validation P-B metric deltas against experiment A with paired-bootstrap 95% CIs.

### Experiment C and the A/B/C table (S4 story)

- **E03-REQ-51 — Dense negative source:** WHEN experiment C mines, the negative miner shall take each training query's top candidates from the previous round's fine-tuned catalog index.
- **E03-REQ-52 — Verified violation kept:** WHEN the E05 evaluator returns Violated for a hard constraint of the training query, the negative miner shall keep that candidate as a hard negative.
- **E03-REQ-53 — Unknown dropped (INV-9):** IF a mined candidate's constraint state is Unknown, THEN the negative miner shall drop the candidate.
- **E03-REQ-54 — Evaluator required:** IF the E05 evaluator or its CT-06, CT-07 or CT-08 artifacts are missing, THEN the experiment C command shall refuse to start.
- **E03-REQ-55 — Round cap:** The mining pipeline shall run at most 3 mining rounds per experiment.
- **E03-REQ-56 — Round measured:** WHEN a mining round finishes, the mining pipeline shall record the retrained model's validation Recall@100 and nDCG@10 in that round's run record.
- **E03-REQ-57 — Stop on no gain:** IF a round does not raise validation Recall@100 above the previous round, THEN the mining pipeline shall stop and keep the previous round's checkpoint.
- **E03-REQ-58 (OKR-2) — A/B/C recall table:** WHEN experiments A, B and C finish, the report shall give validation P-B Recall@10/50/100 and MRR with paired-bootstrap 95% CIs for B−A, C−A and C−B.
- **E03-REQ-59 (OKR-1) — A/B/C ranking table:** WHEN experiments A, B and C finish, the report shall give validation P-B nDCG@10 and nDCG@20 with paired-bootstrap 95% CIs for B−A, C−A and C−B.
- **E03-REQ-60 — Shared seeds:** The ablation runner shall run experiments A, B and C on one shared seed set of at least 3 seeds where compute allows.
- **E03-REQ-61 — S2 exit analysis:** IF no paired 95% CI of B2's or B3's Recall@100 gain over B1 excludes zero, THEN the A/B/C report shall include an error analysis.
- **E03-REQ-62 — Comparison fields:** The A/B/C report shall give each comparison its win and loss examples, its limitations and a keep/drop decision field for the owner.
- **E03-REQ-63 — Held-out columns pending (INV-3):** The A/B/C report shall mark its official-test, unseen-product and challenge-set columns as pending until E02's S6 opening and E05's set exist.
- **E03-REQ-64 — Negative results kept:** The A/B/C report shall keep every experiment row with its outcome `improved`, `flat`, `negative` or `failed`.
- **E03-REQ-80 — Single-seed stated:** IF an experiment ran on fewer than 3 seeds, THEN the A/B/C report shall state the single-seed limitation for that row.

### Fused candidate pool and degraded retrieval (S5 story, S3 fusion gate)

- **E03-REQ-65 — RRF score:** WHEN both branches return ranked lists, the fuse stage shall score each product as the sum of 1/(k + rank) over the branches that return it.
- **E03-REQ-66 — Branch depth:** The pipeline shall request 100 candidates from each retrieval branch and pass at most 100 fused products to the next stage.
- **E03-REQ-67 — Deterministic dedupe (AD-19):** The fuse stage shall output each (`product_locale`, `product_id`) key at most once.
- **E03-REQ-68 — Tie-break (AD-19):** WHEN two fused products have equal scores, the fuse stage shall order them by (`product_locale`, `product_id`) ascending.
- **E03-REQ-69 — Repeatable order:** WHEN the same artifacts and query run twice, the pipeline shall return an identical fused order.
- **E03-REQ-70 — RRF k on validation (INV-2):** The fusion run record shall name the RRF k value, the dense index_id it was tuned with and the validation metric that chose it.
- **E03-REQ-71 (OKR-2) — Fused recall:** WHEN RRF k is chosen, the evaluation run shall report validation P-B Recall@100 of the fused pool beside each single branch with paired 95% CIs.
- **E03-REQ-72 — Lexical only on mismatch (INV-16, FP-5):** IF any encoder–index manifest field differs at startup, THEN the pipeline shall refuse the dense index and serve BM25 results with `degraded` = [`lexical_only`].
- **E03-REQ-73 — Lexical only on missing index (FP-5):** IF the dense index or its manifest is missing, THEN the pipeline shall serve BM25 results with `degraded` = [`lexical_only`].
- **E03-REQ-74 — Dense only (FP-6):** IF the BM25 branch fails, THEN the pipeline shall serve dense results with `degraded` = [`dense_only`].
- **E03-REQ-75 — Both branches fail (FP-7):** IF both retrieval branches fail, THEN the pipeline shall raise the error `retrieval_unavailable`.
- **E03-REQ-76 — Failed query counted (FP-7):** IF the pipeline raises `retrieval_unavailable` during an evaluation run, THEN the evaluation run shall count that query as failed.
- **E03-REQ-77 — Unknown schema version (AD-9):** IF a CT-09 or CT-10 manifest carries an unknown `schema_version`, THEN the pipeline shall stop at startup with an error.
- **E03-REQ-78 — Fuse timing (AD-22):** The fuse stage shall record its elapsed time under the CT-18 key `fuse` for every request.
- **E03-REQ-79 — Startup health:** WHEN the pipeline starts, the pipeline shall record its startup degraded modes and loaded index IDs in its health state.

## Story Coverage Matrix

| Story | Chunky Vertical Slice | Requirements Covered | Binding Invariants | OKRs Moved |
| --- | --- | --- | --- | --- |
| **S1** (id 1) | BGE-small fine-tuned with masked InfoNCE through smoke and CPU pilot, catalog indexed with CT-09/CT-10, B2 read against B1 on validation P-B | E03-REQ-01 … E03-REQ-28 | INV-1, INV-2, INV-3, INV-6, INV-8, INV-10, INV-22, INV-24 | OKR-1, OKR-2 |
| **S2** (id 2, hitl) | First guarded RunPod run: GPU checks, pre-estimate, full-rung B2, pull-back, teardown, cost record | E03-REQ-29 … E03-REQ-40 | INV-2, INV-22, INV-24 | OKR-2 |
| **S3** (id 3) | Negative miner with false-negative filters, experiment B on BM25 negatives, B vs A | E03-REQ-41 … E03-REQ-50 | INV-1, INV-2, INV-9, INV-10, INV-22 | OKR-2 |
| **S4** (id 4) | Dense mining rounds with verified violations (E05 evaluator), B3, A/B/C table, S2 exit | E03-REQ-51 … E03-REQ-64, E03-REQ-80 | INV-2, INV-3, INV-9, INV-10, INV-22 | OKR-1, OKR-2 |
| **S5** (id 5) | RRF fusion with deterministic dedupe and tie-break in `SearchPipeline`, FP-5/FP-6/FP-7, RRF k on validation | E03-REQ-65 … E03-REQ-79 | INV-2, INV-16, INV-22 | OKR-2 |

## Done when

- Exit gate (PRD Epic Map, verbatim): S2 — "A unit test shows known positives are masked out of the in-batch denominator. The sampler never reads validation/test labels. Smoke → pilot → full ladder followed. Seconds/step recorded. **Exit:** a measurable improvement over B1, **or** an error analysis that explains why there is none." S3 clause — "Fusion deduplicates IDs deterministically."
- Check when done (PRD Epic Map): the A/B/C table answers whether constraint-aware mining helps beyond semantic closeness.
- The OKR-1, OKR-2 bands named in the OKRs table for this epic's tier are read on validation (INV-2), with paired-bootstrap 95% CIs over queries, and any shortfall is recorded with its error analysis.
- The default CPU test selection (`-m "not needs_data and not slow and not gpu and not bench"`) passes, including this epic's tests: `smoke` (loss decreases on a tiny batch, known positives masked out of the in-batch denominator, the sampler never reads validation or test labels, checkpoint save → reload and resume), `unit` (RRF dedupe and tie-break), `integration` (a mismatched index manifest starts `lexical_only`); `gpu` checks are manual.
- Every number this epic reports names its protocol, split manifest hash, command, config, seed, hardware and raw per-query output path (INV-22), and the after-milestone checklist (BUILD_PLAN.md §5) has run: README, diagrams, limitations, evidence rows, negative results kept.

## Boundaries

- Non-goal: HNSW or any approximate index before a measured approximate-index recall against exact top-K (AD-10); larger-scale HNSW is epic-stretch-extensions.
- Non-goal: asymmetric encoders or the BGE query instruction prefix without experimental justification.
- Non-goal: cross-encoder reranking (epic-multi-task-neural-reranking) and distillation into the bi-encoder (epic-efficient-inference).
- Non-goal: full-scale training before a pilot gain or an explained failure (smoke → pilot → full ladder).
- Touch point: the rule extractor and deterministic evaluator that experiment C uses to verify constraint violations and to drop Unknown-state candidates (INV-9) — owner: epic-constraint-intelligence-and-challenge-set (Source conflict SC-10).
- Touch point: RunPod paid GPU (D-011; BUILD_PLAN.md §3 still recommends B or C first, Source conflict SC-13) under the BUILD_PLAN.md §3.1 guardrails — credential read only from `RUNPOD_API_KEY` in the git-ignored `.env`, never committed, logged or pasted into docs; a cost estimate from measured seconds/step before renting; a right-sized 16–24 GB card for BGE-small; data uploaded per run; checkpoints every N steps; run records and checkpoints pulled back to `experiments/<run-id>/`; pod terminated and network volume deleted; run cost written into the run record. This epic holds the first GPU run; owner: epic-neural-retrieval-hard-negatives.
- Touch point: `SearchPipeline` (CT-14) retrieval and fusion stages — owner unresolved (Source conflict SC-2).
- Touch point: E02's evaluator (P-B metrics, paired bootstrap, CT-12/CT-13 report builder, run-record gate), B0 BM25 index, B1 exact index and `SearchPipeline` skeleton — consumed by every story here; owner: epic-evaluation-harness-and-baselines.
- Touch point: the one-time test opening (P-A, P-E) of B2/B3 in S6 and the challenge-set (P-D) read of A/B/C — owners: epic-evaluation-harness-and-baselines (S6) and epic-constraint-intelligence-and-challenge-set (frozen set).
- Must not change: E02's single-branch B0 and B1 runs; the reranker stages that E04 adds after `fuse`.

## Epic Map detail

Copied verbatim from the PRD Epic Map so this epic stands alone for refinement.

- **Milestones / tier / after:** S2 (fusion acceptance in S3) · Core · after: E01, E02.
- **Owns / moves:** CAP-3 (fine-tuned index, fusion), CAP-4 · OKR-1, OKR-2 · tracker items 3, 4 · SR-T2.
- **Outputs:** B2 (experiment A) and B3 (experiment C) checkpoints with run records; experiment B (BM25 negatives) as the intermediate ablation; mined-negative sets per round; catalog embeddings; FAISS exact index + manifest; RRF fusion with deterministic dedupe; A/B/C ablation table with paired CIs.

Saved for this epic:

- BGE-small-en-v1.5, 384-dim, cosine similarity, one shared encoder first; asymmetric encoders or the query instruction prefix only with experimental justification.
- InfoNCE / multiple-negatives loss with temperature τ tuned on validation; in-batch negatives; multi-positive variant or one row per positive with masking (pick one and record it).
- Positive policy is O-04 (recommendation in source: E positive, S with weight w_S ∈ {0, 0.1, 0.5, 1} chosen on validation); C and I are negatives.
- Mining pipeline: train v1 → encode catalog → retrieve top candidates per training query → keep high-scoring judged I/C or verified constraint violations → drop unjudged above a margin and Unknown-state candidates → retrain → at most 2–3 rounds, stop when validation stops improving.
- Experiments A/B/C share base model, steps, batch size and seed set; reported on validation, then once on test, plus the challenge set.
- Hyperparameter starts: max length 128–256, LR 2e-5, effective batch 64–128, 2–3 trial epochs, AdamW, mixed precision, early stop on validation Recall / nDCG.
- Scale ladder: smoke (a few thousand samples) → pilot (50,000–100,000 pairs) → full English subset only after a pilot gain or explained failure; 100,000 examples at batch 32 ≈ 3,125 steps per epoch; seconds/step measured on real hardware.
- Sentence Transformers hard-negative mining utility; exact API pinned in S2.
- RRF k tuned on validation; 100 candidates per branch, top 100 after fusion.

Architecture anchors (spine and contracts; the crosswalk translates the spine's provisional capability ids):

- Spine capability: spine CAP-2 (neural retrieval) without B1, which the PRD gives to E02 (Source conflict SC-1).
- Architecture decisions: AD-7, AD-8, AD-9, AD-10, AD-14, AD-19, AD-21.
- Contracts: CT-09 model artifact manifest (role `bi_encoder`), CT-10 vector index manifest (FAISS flat inner product on L2-normalized float32), RRF fusion with deterministic dedupe by (`product_locale`, `product_id`).
- Failure paths: FP-5 `lexical_only` (index manifest mismatch), FP-6 `dense_only` (spine assumption), FP-7 both branches fail.

## References

- parent — docs/bmad/initiative-substituterank/initiative-substituterank.md, sections Capabilities, Invariants, Notes
- prd — docs/bmad/initiative-substituterank/prd-substituterank/prd-substituterank.md, section Epic map › E03: Neural retrieval with constraint-aware hard negatives
- prd — docs/bmad/initiative-substituterank/prd-substituterank/prd-substituterank.md, sections OKRs, Invariants, Shared nouns and seams, Journeys, Deferred decisions and risks
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, sections Invariants and decisions, Failure and degradation paths, Test architecture, Contract index, Explicitly deferred decisions
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, sections CT-04, CT-05, CT-09, CT-10, CT-11, CT-12, CT-13, CT-14
- crosswalk — docs/bmad/initiative-substituterank/spine-prd-crosswalk.md, rows for E03
- plan — docs/plans/TRAINING_PLAN.md, sections 3 Stage 2, 4 Stage 3, 8 Hyperparameters and 8.1 ladder, 9 Required record
- plan — docs/plans/BUILD_PLAN.md, sections 2 Milestones (S2, S3), 3 Compute plan, 3.1 RunPod guardrails, 5 Checklist
- plan — docs/plans/BENCHMARK_PLAN.md, sections 1 Protocols (P-B, P-E), 2 Baselines, 5.1–5.2 Metrics, 6 Statistics, 9 Report template
- architecture — docs/ARCHITECTURE.md, sections 1 Components, 4 Budgets, 5 Contracts, 6 Failure paths
- research — docs/RESEARCH_FOUNDATION.md, sections 2.3, 7, 8
- decisions — docs/DECISIONS.md, D-001 … D-013 and O-01 … O-14

## Notes

- Waits on epic-data-foundation-and-splits because: S2 "requires S1"; every trainer reads split membership from CT-04 only (AD-6).
- Waits on epic-evaluation-harness-and-baselines because: the S2 exit gate compares B2/B3 against B1 and experiment B mines BM25 negatives from B0.
- Waits on epic-constraint-intelligence-and-challenge-set because: experiment C (story 4) needs E05's rule extractor and deterministic evaluator (CT-06, CT-07, CT-08); story 4's `after` names it (SC-10, OQ-10). The initiative breakdown does not declare E05 in E03's `after`, so `tickets.py` reports `undeclared_after` and `order_conflict` for story 4 until OQ-10 settles; Sofia (initiative) records the fix there.
- Open question: O-13 — Which RunPod account and key to use: (a) the `RUNPOD_API` key found in another project's `.env`, whose notes suggest a work or client account; (b) a personal RunPod key in this repo's git-ignored `.env`. Source recommendation: (b), unless the owner confirms (a) is a personal account allowed for this project. Blocks this epic's first GPU run (S2, story 2). Owner.
- Open question: O-14 — GPU spend caps: a per-run cap and a total project cap in USD; every run is pre-estimated from measured seconds/step. The owner sets both. Blocks this epic's first GPU run (S2, story 2). Owner.
- Decision: 2026-12-21 — O-02 (compute) is resolved → D-011: paid GPU training on RunPod is authorized; nothing is rented during planning, and the first rental waits on O-13 and O-14.
- Open question: O-04 — Retrieval positive policy (E only / E + S equally / E + S with w_S chosen on validation); blocks S2 (story 1 and everything that shares its training config). Owner.
- Open question: O-04 detail — under the "E only" policy, does an in-batch product judged S for the query stay in that query's denominator as a negative, or is it masked? TRAINING_PLAN.md §3.3 masks "E (or S, under policy O-04)" and leaves this case open. Owner, with the E03 arch-epic.
- Open question: OQ-7 — Least certain epic (the sources point at E06); owner, before S2.
- Open question: Multi-positive loss vs one row per positive, w_S value, asymmetric encoders or BGE query prefix (spine deferred decisions); this epic's arch-epic at S2 start, after O-04.
- Open question: OQ-10 / SC-10 — Experiment C sequencing: (a) pull E05's rule extractor and evaluator ahead of experiment C; (b) run experiment C at S3 after E05; (c) run experiment C with BM25/dense negatives only and add constraint-violation negatives later. John recommends (a); the owner decides with Winston. No option is picked here. Story 4 carries it as `unknown`; stories 1–3 and 5 do not depend on it.
- Open question: Unjudged candidates below the margin — TRAINING_PLAN.md §4.1 step 4 keeps only judged I/C or verified violations, while §3.3 lets mined negatives "pass the filters in §4". Does an unjudged candidate that scores below the positive minus the margin, with no verified violation, count as a hard negative? Owner, with the E03 arch-epic, before story 3 starts.
- Open question: The CT-12 system ID for the fused retrieval-only pool (S3 exit compares "the reranker … vs retrieval-only"); CT-12's closed `system_id` set has no fused-pool entry. Winston, with E02.
- Source conflict: SC-10 (experiment C needs the E05 evaluator in S2) and SC-1, SC-2 — see the initiative Notes.
- Assumption: Spine and contracts v1.1.0 (2026-12-21) state they resolve SC-1 (E02 builds B0/B1 and their CT-10 manifests; E03 builds the fine-tuned index) and SC-2 (CT-14 staged per epic; E03 adds `fuse`, FP-5, FP-6, FP-7). This epic follows v1.1.0; the initiative Notes and the SC-2 touch point above still read as open until the coordinator syncs them.
- Assumption: D-013 (2026-12-21) makes RunPod the default for GPU training from S2 and resolves SC-12 and SC-13; BUILD_PLAN.md §3 now says the same, so the SC-13 remark in Boundaries is stale.
- Assumption: "Measurable improvement over B1" (S2 exit) reads as a paired-bootstrap 95% CI of the Recall@100 delta that excludes zero; the owner confirms when reviewing bands (OQ-9).
- Assumption: "The positive's score" in E03-REQ-44 is the score of the positive in the same (q, p⁺) training row; under the multi-positive form it is the lowest-scoring judged positive of q.
- Assumption: E03-REQ-53 applies INV-9 literally: any mined candidate with an Unknown hard-constraint state is dropped, including a judged I or C candidate; a query whose constraints parse `empty` or `failed` has no state, so the clause does not apply to it.
- Assumption: A challenge-set match (E03-REQ-10, E03-REQ-46) compares normalized query text against CT-16 `query` values; the exact match key is fixed in the E03 arch-epic.
- Assumption: Mining rounds (E03-REQ-55 … E03-REQ-57) apply to experiment C's dense mining; experiment B's BM25 negatives come from a fixed index and need one round.
- Assumption: Fixture values in the story Verification tables (scores, prices, step counts) are hand-made test inputs, not measurements or RunPod prices.
- Decision: 2026-12-21 — Scope, name, covers, okrs and after adopted verbatim from the PRD Epic Map; epic left `refined: false` with no Requirements (slice.md, Initiative into epics).
- Decision: 2026-12-21 — PRD judgment gate: no `prd-epic` is needed. The PRD Epic Map, the initiative, the spine and TRAINING_PLAN.md §3–4 settle the behaviour, failure paths and measures; the remaining items are owner decisions already listed (O-04, O-13, O-14, OQ-10), not product discovery. Requirements E03-REQ-01 … E03-REQ-80 derived in this run.
- Decision: 2026-12-21 — Epic stays `refined: false`: O-04 and OQ-10 / SC-10 block S2 work and SC-10 has no settling Decision; O-13 and O-14 block the first GPU run.
- Decision: 2026-12-21 — Sliced into five stories (Sofia's cut, no prd-epic slice map). The RunPod run is its own story (id 2, `hitl`) so the CPU-first work in story 1 does not wait on O-13 / O-14. Experiment C is its own story (id 4) so experiments A and B (stories 1 and 3) do not depend on E05. Fusion (id 5) waits only on story 1, because RRF works with any CT-10 dense index.
- Decision: 2026-12-21 — Cross-epic prerequisites use `epic-<slug>` because E02 and E05 have no stories yet; repoint story 1, 3 and 5 to E02's S1 harness/B0/B1 entry and story 4 to E05's evaluator entry once those exist, since an `epic-<slug>` prerequisite waits for the whole epic to be done.
- Decision: 2026-12-21 — Stories stay `refined: false` until the owner approves them (headless run); the commit step was skipped because the owner has not approved commits (AGENTS.md, O-12, INV-24).
