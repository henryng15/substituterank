---
type: epic
title: "Multi-task neural reranking"
parent: initiative-substituterank
covers: ["CAP-5", "E04"]
okrs: ["OKR-1", "OKR-3", "OKR-5", "OKR-7"]
invariants: ["INV-2", "INV-3", "INV-10", "INV-12", "INV-17", "INV-19", "INV-22", "INV-24"]
sources: ["docs/bmad/initiative-substituterank/initiative-substituterank.md", "docs/bmad/initiative-substituterank/prd-substituterank/prd-substituterank.md", "docs/plans/TRAINING_PLAN.md", "docs/plans/BENCHMARK_PLAN.md", "docs/plans/BUILD_PLAN.md", "docs/ARCHITECTURE.md", "docs/RESEARCH_FOUNDATION.md", "docs/DECISIONS.md"]
companions: ["docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md", "docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md", "docs/bmad/initiative-substituterank/spine-prd-crosswalk.md"]
after: []
refined: false
risk: high
---

# Multi-task neural reranking

## Description

This epic delivers the DeBERTa-v3-base teacher that reorders the candidate pool and outputs ESCI probabilities, constraint state and a rank score. It is E04 of the [initiative](../../initiative-substituterank.md), adopted verbatim from the [PRD Epic Map](../../prd-substituterank/prd-substituterank.md); it advances in S3, S4 (Core → Full). Its Requirements below were derived on 2026-12-21 from the parent capabilities it covers, the Epic Map detail, the PRD, the architecture spine and the training, benchmark and build plans; it stays `refined: false` until the blocking open questions in Notes are settled.

## Outcome

A DeBERTa-v3-base teacher reorders only its input pool and outputs ESCI probabilities, a rank score and (from S4) constraint-state probabilities, beats retrieval-only on top results, and its single- vs multi-task table shows what each head adds.

## OKRs

| ID | Measure | Baseline | Passable | Good | Excellent | How Measured | Owning Stories |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **OKR-1 — Ranking quality** | nDCG@10 (and @20, MAP) with official ESCI gains | Not measured. Reference: Amazon 0.83 (P-A) | B4 beats B0 and B1 with a paired-bootstrap 95% CI of the delta excluding 0 (D-019) on validation (P-A, P-B) | Frozen final system (B8) beats B0 and B1 with a paired 95% CI of the delta excluding 0 (D-019) on the official test, opened once (P-A); P-E reported beside it | A stretch item (e.g. domain-adaptive MLM) adds a measured gain over its supervised baseline (B4 or B5) with CIs; threshold TARGET_ONLY | P-A, P-B, P-E; validation at S1–S5; test once at S6 | S2 (Passable: B4 vs B0, B1 and fused retrieval); Good is read by E06 (B8) and E02 (S6 test); Excellent is E08's |
| **OKR-3 — ESCI classification** | Macro-F1, Micro-F1, per-class P/R, confusion matrix; Task 3 S-vs-not-S F1 | Not measured. Reference: 0.23/0.62 and 0.44/0.76 (P-C) | Cross-encoder ESCI head (S3) reported under P-C beside the Amazon references; chosen imbalance option beats plain cross-entropy on validation, or plain CE is kept | Multi-task B5 vs single-task heads, same candidates and seeds, with CIs (SR-T3) | Each extra head or loss keeps a measured gain in the sensitivity study (λ₁, λ₂); threshold TARGET_ONLY | P-C; S3, S4 on validation; S6 on test | S2 (Passable), S3 (Good, Excellent) |
| **OKR-5 — False eligibility** | False eligibility rate (shown eligible, gold says Violated) and constraint violation rate in top K | Not measured | B6-rules lowers the violation rate vs B4 on the first ~200-item challenge slice (S3 exit) | Measured drop in violation rate and false eligibility vs B4 on the frozen 500–1,000-item set, paired CIs (S4 exit, SR-T4) | Evaluator + Head 2 beats evaluator alone on P-D (Head 2 earns its place) | P-D, per constraint type (numeric, categorical, negation, compatibility, compound, unit, missing); S3, S4, S6 | S3 (Excellent: evaluator + Head 2); Passable and Good are read by E05 on B4 and B5 |
| **OKR-7 — Suitable substitutes** | Suitable@10 (top 10 that is E or S with no Violated hard constraint); Substitute P@K / R@K | Not measured | Suitable@10 reported for B4 and B6-rules on validation; O-07 filter vs demote picked by Suitable@10 and false eligibility | B6 beats B4 on Suitable@10 with a paired 95% CI of the delta excluding 0 (D-019); threshold TARGET_ONLY | Substitute-weighted nDCG (e.g. gains 1.0 / 0.5 / 0.01 / 0) reported next to, never instead of, official gains | P-A, P-B, P-D; S3–S6 | S2 (B4 per-query outputs for Passable), S3 (B5 vs B4 for Good); E05 reads B6-rules and B6 |

Counter-metrics that bind this epic (PRD, verbatim):

- **Official-gain nDCG@10 and Suitable@10** keep **OKR-5** honest: a system that filters everything has zero false eligibility and no useful results.
- **Unknown detection rate** (gold-Unknown cases reported as Unknown) keeps **OKR-5** honest: guessing Satisfied lowers apparent violations.
- **Macro-F1 beside Micro-F1** keeps **OKR-3** honest against majority-class E.
- **P-E unseen-product results beside the official test** keep **OKR-1** honest against memorized products.

Bands are proposals the owner has not reviewed (PRD A-1, OQ-9); every value is TARGET_ONLY until a real run is recorded (D-002).

## Invariants

This epic inherits every INV-1 … INV-24 from the parent. These bind it most directly (PRD, verbatim):

- **INV-2 — Validation-only selection:** The training and evaluation pipeline shall make every hyperparameter, checkpoint, K, threshold, λ, temperature and filter-vs-demote choice on the validation split.
- **INV-3 — Test opened once:** The owner shall open the official test and the unseen-product test once, in S6, with the configuration frozen.
- **INV-10 — Challenge set never trains:** The training pipeline shall exclude every human-reviewed challenge-set test item from every training set.
- **INV-12 — Deterministic hard checks:** The deterministic evaluator shall decide the state of every hard constraint (D-007).
- **INV-17 — Reranker reorders only:** The reranker shall return a permutation of its input candidate pool.
- **INV-19 — Reranker unavailable:** IF the student or reranker is unavailable, THEN the inference pipeline shall return the fused retrieval order with constraint evaluation and `degraded=no_rerank`.
- **INV-22 — Protocol-labelled numbers:** Each reported number shall name its protocol, split manifest hash, command, config, seed, hardware and raw per-query output path.
- **INV-24 — Owner-gated actions:** IF a download, training run, paid compute, commit, push or public deployment lacks the owner's explicit approval, THEN the agent shall not start the action.

## Requirements

Derived 2026-12-21 from the PRD Epic Map E04 entry and saved detail, TRAINING_PLAN.md §1.3, §5, §8, §9, BENCHMARK_PLAN.md §2, §5, §6, BUILD_PLAN.md §2 (S3, S4) and §3.1, ARCHITECTURE.md §4–§6, spine AD-3, AD-7, AD-8, AD-14, AD-15, AD-17, AD-21, FP-2 and contracts CT-08, CT-09, CT-11, CT-12, CT-14. "The teacher" is the DeBERTa-v3-base multi-task cross-encoder; "fused retrieval" is E03's RRF-fused, deduplicated pool order.

**Teacher model, losses and checkpoints**

- **E04-REQ-01 — ESCI probabilities:** WHEN the teacher scores a (query, product) pair, the multi-task ranker shall return four ESCI probabilities in label order E, S, C, I.
- **E04-REQ-02 — Expected-gain score:** WHERE the ranking head is disabled, the teacher shall score each pair as Σₖ wₖ·pₖ with configured weights, default (1, 0.1, 0.01, 0).
- **E04-REQ-03 — Rank score:** WHERE the ranking head is enabled, the teacher shall return one scalar rank score per pair from Head 3.
- **E04-REQ-04 — Pairwise loss:** WHEN a batch holds two judged products of one query with different labels, the trainer shall add log(1 + exp(−(s⁺ − s⁻))) with E > S > C > I.
- **E04-REQ-05 — Same-query pairs:** IF two products belong to different queries, THEN the trainer shall form no ranking pair from them.
- **E04-REQ-06 — Equal-label pairs:** IF two products of one query share one ESCI label, THEN the trainer shall form no ranking pair from them.
- **E04-REQ-07 — Total loss:** The trainer shall compute L_total as L_ESCI + λ₁·L_constraint + λ₂·L_rank, with λ₁ and λ₂ read from config.
- **E04-REQ-08 — Imbalance options:** The trainer shall offer plain cross-entropy, inverse-frequency weights, square-root inverse-frequency weights, balanced E/S/C/I batch sampling and focal loss for L_ESCI.
- **E04-REQ-09 — Staged heads:** IF a teacher config enables all three heads without a recorded parent-stage run, THEN the trainer shall stop with an error naming the missing stage.
- **E04-REQ-10 — Frozen splits refused:** IF the teacher trainer requests labels of `test_official`, `test_unseen_product` or the challenge set, THEN the split loader shall raise an error.
- **E04-REQ-11 — Challenge items excluded:** The teacher training-set builder shall exclude every human-reviewed challenge-set (query_id, product_id) pair from every teacher training set.
- **E04-REQ-12 — Config-held tunables:** The teacher trainer shall read every tunable value from the reranker config and store the resolved config SHA-256 in the run record.
- **E04-REQ-13 — Teacher manifest:** WHEN the trainer saves a teacher checkpoint, the trainer shall write a CT-09 manifest with role `teacher`, `label_order`, head names and `serialization_version`.
- **E04-REQ-14 — Identical reload:** WHEN a saved teacher checkpoint is reloaded, the multi-task ranker shall return outputs identical to the pre-save outputs on the same inputs.
- **E04-REQ-15 — Checkpoint interval:** The trainer shall save a teacher checkpoint every N steps from config and at each epoch end.
- **E04-REQ-16 — Resume:** IF a teacher run stops before it ends, THEN the trainer shall resume from the last saved checkpoint.
- **E04-REQ-17 — CPU smoke:** The teacher trainer shall pass its smoke test on CPU with a tiny randomly initialized model, a fixture tokenizer and no network.
- **E04-REQ-18 — Run record:** WHEN a teacher run ends, the run command shall write a CT-11 run record naming command, config hash, seed, split hash, hardware and per-query path.

**Reranker stage in `SearchPipeline` (CT-14) and FP-2**

- **E04-REQ-19 — Rerank stage:** WHEN `SearchPipeline` runs a search with the teacher loaded, the `rerank_teacher` stage shall order the top `rerank_k` fused candidates by teacher score.
- **E04-REQ-20 — Permutation only:** The reranker shall return a permutation of its input candidate pool.
- **E04-REQ-21 — Tie-break:** IF two candidates get equal teacher scores, THEN the reranker shall order them by (`product_locale`, `product_id`) ascending.
- **E04-REQ-22 — Rerank deadline:** IF the rerank deadline passes, THEN `SearchPipeline` shall return the fused retrieval order with `degraded` containing `no_rerank`.
- **E04-REQ-23 — Teacher unavailable:** IF the teacher fails to load or fails the manifest check, THEN `SearchPipeline` shall return the fused retrieval order with `degraded` containing `no_rerank`.
- **E04-REQ-24 — Fallback keeps verification:** WHILE `degraded` contains `no_rerank`, `SearchPipeline` shall run the `verify` stage whenever that stage is built.
- **E04-REQ-25 — Startup health:** WHEN `SearchPipeline` starts without a loadable teacher, `SearchPipeline` shall record `no_rerank` in its startup health state.
- **E04-REQ-26 — Fallback count:** WHEN `SearchPipeline` serves a `no_rerank` result, `SearchPipeline` shall add one to the `no_rerank` fallback counter.

**B4 training on RunPod and S3 evaluation**

- **E04-REQ-27 — Owner-gated pod runs:** IF a teacher pod run lacks owner approval, a confirmed O-13 account or an O-14-capped pre-estimate, THEN the agent shall not start it.
- **E04-REQ-28 — Scale ladder:** The training pipeline shall run teacher smoke, pilot and full runs in order, starting full only after a pilot gain or explained failure.
- **E04-REQ-29 — Measured step time:** WHEN a teacher pilot ends, the run record shall store the measured seconds per step behind the full-run cost estimate.
- **E04-REQ-30 — Pod cost record:** WHEN a teacher run executes on RunPod, the run record shall store GPU type, pod hours, hourly price, cost and pre-estimate.
- **E04-REQ-31 — Pod shutdown:** WHEN a teacher pod run ends, the operator shall terminate the pod and delete every network volume after pulling results to `experiments/<run_id>/`.
- **E04-REQ-32 — Key never written:** The teacher run tooling shall keep the RunPod key out of every log, config, run record and document.
- **E04-REQ-33 (OKR-1) — Ranking objective measured:** WHEN the ranking head is added, the evaluation shall report validation P-A nDCG@10 for ESCI-only Σwₖpₖ and ESCI plus ranking, with paired CIs.
- **E04-REQ-34 (OKR-3) — Imbalance table:** WHEN the imbalance experiments end, the evaluation shall report validation Macro-F1, Micro-F1 and per-class F1 for each tested L_ESCI option.
- **E04-REQ-35 (OKR-3) — Imbalance choice:** The training pipeline shall keep plain cross-entropy unless another option's paired 95% CI on validation Macro-F1 lies wholly above zero.
- **E04-REQ-36 — Focal loss last:** IF class weighting or balanced sampling lacks a validation result, THEN the training pipeline shall refuse to run the focal-loss option.
- **E04-REQ-37 — Validation-only choices:** The training pipeline shall choose learning rate, max length, batch size, epochs, checkpoint, imbalance option, λ₁, λ₂ and `rerank_k` on validation only.
- **E04-REQ-38 — Selection reason:** WHEN the trainer selects a teacher checkpoint, the run record shall name the validation metric and value behind the choice.
- **E04-REQ-39 — Early stop:** WHEN a validation pass ends, the trainer shall apply early stopping on the configured validation metric, Macro-F1 or nDCG@10.
- **E04-REQ-40 — Rerank K choice:** WHEN the B4 `rerank_k` sweep ends, the training pipeline shall pick `rerank_k` from 10, 20, 50 and 100 by validation nDCG@10.
- **E04-REQ-41 — One seed set:** The training pipeline shall train every compared teacher configuration on one shared seed set.
- **E04-REQ-42 — Single-seed limitation:** IF fewer than three seeds run for B4 or B5, THEN the report shall state the single-seed limitation.
- **E04-REQ-43 (OKR-1) — B4 against baselines:** WHEN B4 is evaluated, the evaluation shall report paired-CI comparisons of B4 against B0, B1 and fused retrieval on validation nDCG@10, nDCG@20 and MAP.
- **E04-REQ-44 — Shortfall analysis:** IF B4 does not beat fused retrieval on validation nDCG@10, THEN the report shall add an error analysis by product category and query source bucket.
- **E04-REQ-45 (OKR-3) — Classification report:** WHEN B4 is evaluated, the evaluation shall report P-C metrics on validation beside the Amazon references 0.23 / 0.62 and 0.44 / 0.76.
- **E04-REQ-46 (OKR-7) — Per-query outputs:** WHEN B4 is evaluated, the evaluation shall write CT-12 per-query outputs with ranked scores and `esci_probs` for every validation query.
- **E04-REQ-47 — Input ablation:** WHEN the input ablation runs, the evaluation shall report title-only against full-text teacher input on validation nDCG@10 and Macro-F1 with paired CIs.
- **E04-REQ-48 — Flat results kept:** IF a teacher stage shows no validation gain, THEN the report shall keep the flat or negative result with its run record.
- **E04-REQ-49 — B4 hand-off:** WHEN the owner freezes B4, the run record shall store the B4 `artifact_id`, manifest SHA-256 and selection reason for E05 and E06.

**Constraint head (Head 2), λ selection and the multi-task ablation (S4)**

- **E04-REQ-50 — Head 2 field:** WHERE the constraint head is enabled, the teacher shall write its Satisfied, Violated and Unknown probabilities to `neural_constraint_probs` only.
- **E04-REQ-51 — State untouched:** The teacher shall write no value to the CT-08 `state` field.
- **E04-REQ-52 — Masked constraint loss:** IF a training row has no constraint label, THEN the trainer shall give that row zero weight in L_constraint.
- **E04-REQ-53 — Empty constraint batch:** IF a batch holds no constraint-labelled row, THEN the trainer shall set L_constraint to 0.
- **E04-REQ-54 — Weak-label source:** WHEN the constraint head trains, the trainer shall read constraint labels only from E05's training-portion constraint set under the OQ-6 contract.
- **E04-REQ-55 — Weak-label contract check:** IF the constraint set's `schema_version`, file hash or `split_manifest_sha256` differs from the config, THEN the trainer shall stop with an error.
- **E04-REQ-56 — Train-split rows only:** IF a constraint training row's query_id is outside the train split, THEN the trainer shall stop with an error naming the row.
- **E04-REQ-57 — Head 2 failure:** IF the constraint head fails or is absent at inference, THEN `SearchPipeline` shall return evaluator states unchanged with `neural_constraint_probs` null.
- **E04-REQ-58 — λ selection:** WHEN the λ search ends, the training pipeline shall select λ₁ and λ₂ on validation and record the searched grid or Optuna budget.
- **E04-REQ-59 (OKR-3) — λ sensitivity:** WHEN λ₁ and λ₂ are selected, the evaluation shall report validation nDCG@10 and Macro-F1 for every searched (λ₁, λ₂) point.
- **E04-REQ-60 (OKR-3) — Single- vs multi-task:** WHEN B5 is trained, the evaluation shall compare B5 with B4 and each single-task head on shared candidates and seeds, with paired CIs.
- **E04-REQ-61 — Head 2 gold:** The evaluation shall measure Head 2 constraint-state quality only against the human-reviewed challenge set.
- **E04-REQ-62 — Weak gold rejected:** IF a Head 2 quality row uses weak labels as gold, THEN the report builder shall reject the row.
- **E04-REQ-63 (OKR-5) — Evaluator plus Head 2:** WHEN the challenge set is frozen, the evaluation shall report false eligibility and violation rate per constraint type for evaluator alone and with Head 2.
- **E04-REQ-64 (OKR-5) — Counter-metrics:** WHEN the Head 2 ablation is reported, the evaluation shall report Unknown detection rate, nDCG@10 and Suitable@10 beside false eligibility.
- **E04-REQ-65 (OKR-7) — Suitable substitutes:** WHEN B5 is evaluated, the evaluation shall report validation Suitable@10, Substitute P@10 and Substitute R@10 for B5 against B4, with paired CIs.
- **E04-REQ-66 — B5 hand-off:** WHEN the owner freezes B5, the run record shall store the B5 `artifact_id`, manifest SHA-256 and selection reason for E05 and E06.

## Story Coverage Matrix

| Story | Chunky Vertical Slice | Requirements Covered | Binding Invariants | OKRs Moved |
| --- | --- | --- | --- | --- |
| **S1** — [Teacher reranks the fused pool with a no_rerank fallback](tickets/story-teacher-reranks-the-fused-pool-with-a-no-rerank-fallback.md) | CPU code path end to end: ESCI and ranking heads, losses and imbalance options, checkpoints and manifests, the `rerank_teacher` stage with deadline and FP-2 fallback, proven on fixtures with a tiny random-init model | E04-REQ-01 … E04-REQ-26 | INV-3, INV-10, INV-17, INV-19, INV-22 | — (enables OKR-1, OKR-3) |
| **S2** — [B4 teacher compared with retrieval-only on validation](tickets/story-b4-teacher-compared-with-retrieval-only-on-validation.md) | Owner-approved RunPod ladder (smoke → pilot → full) for ESCI-only then ESCI + ranking, imbalance and input ablations, validation-only selection, B4 vs B0 / B1 / fused retrieval, frozen B4 for E05 and E06 | E04-REQ-27 … E04-REQ-49 | INV-2, INV-3, INV-22, INV-24 | OKR-1, OKR-3, OKR-7 |
| **S3** — [Multi-task B5 shows what each head adds](tickets/story-multi-task-b5-shows-what-each-head-adds.md) | Head 2 on E05 weak labels with masked loss, λ₁ / λ₂ selection and sensitivity, single- vs multi-task ablation, evaluator alone vs evaluator + Head 2 on the frozen challenge set, frozen B5 | E04-REQ-50 … E04-REQ-66 | INV-2, INV-10, INV-12, INV-22, INV-24 | OKR-3, OKR-5, OKR-7 |

## Done when

- Exit gate (PRD Epic Map, verbatim): S3 clauses — "The reranker only reorders its input pool. … Reranker timeout → retrieval order + `degraded` flag (tested). **Exit:** the reranker improves top results vs retrieval-only, and B6-rules lowers the violation rate on the challenge slice. **Core tier complete.**" S4 — "**Exit:** a measured drop in violations / false eligibility vs the unconstrained system (B4)." (shared with E05).
- Check when done (PRD Epic Map): B4 beats retrieval-only on top results, and the multi-task table shows what each head adds.
- The S3 exit clause "B6-rules lowers the violation rate on the challenge slice" is shared with epic-constraint-intelligence-and-challenge-set, which builds B6-rules on this epic's B4.
- The OKR-1, OKR-3, OKR-5, OKR-7 bands named in the OKRs table for this epic's tier are read on validation (INV-2), with paired-bootstrap 95% CIs over queries, and any shortfall is recorded with its error analysis.
- The default CPU test selection (`-m "not needs_data and not slow and not gpu and not bench"`) passes, including this epic's tests: `smoke` (masked constraint loss ignores unlabelled rows, checkpoint save → reload gives identical outputs), `integration` (the reranker returns a permutation of its input pool; reranker timeout → retrieval order + `degraded` flag); `gpu` checks are manual.
- Every number this epic reports names its protocol, split manifest hash, command, config, seed, hardware and raw per-query output path (INV-22), and the after-milestone checklist (BUILD_PLAN.md §5) has run: README, diagrams, limitations, evidence rows, negative results kept.
- Each story's `Verify:` line passes: S1 on the default CPU selection, S2 and S3 through their owner-approved runs and the `gate` + `needs_data` checks on the recorded run folders; the frozen B4 and B5 artifact IDs are recorded for E05 (B6-rules, B6) and E06 (distillation, CT-17).

## Boundaries

- Non-goal: deciding any hard-constraint state; the deterministic evaluator owns it (INV-12, AD-3).
- Non-goal: training three heads at once; heads are added one at a time and measured.
- Non-goal: distilled students, calibration and the cascade (epic-efficient-inference).
- Non-goal: evaluating Head 2 anywhere except on the human-reviewed challenge set.
- Touch point: constraint weak labels and training-portion counterfactuals for Head 2 — owner: epic-constraint-intelligence-and-challenge-set (hand-off contract OQ-6).
- Touch point: the human-reviewed challenge set (P-D) for the "evaluator alone" vs "evaluator + Head 2" ablation — owner: epic-constraint-intelligence-and-challenge-set.
- Touch point: P-A and P-C protocols, paired bootstrap and per-query outputs — owner: epic-evaluation-harness-and-baselines.
- Touch point: RunPod paid GPU under the BUILD_PLAN.md §3.1 guardrails (D-011) — owner: epic-neural-retrieval-hard-negatives opens the first GPU run.

## Epic Map detail

Copied verbatim from the PRD Epic Map so this epic stands alone for refinement.

- **Milestones / tier / after:** S3 (ESCI head + ranking), S4 (+ constraint head, multi-task ablation) · Core → Full · after: E03; the S4 constraint head after E05's weak labels (hand-off contract OQ-6).
- **Owns / moves:** CAP-5 · OKR-1, OKR-3, OKR-5, OKR-7 · tracker item 5 · SR-T3.
- **Outputs:** B4 checkpoint (ESCI head, then ranking objective, with the Σ wₖ pₖ baseline); imbalance experiment table; B5 checkpoint (+ constraint head); single- vs multi-task ablation table; λ₁/λ₂ sensitivity; reranker timeout fallback test; `src/models/multitask_ranker.py` with unit tests.

Saved for this epic:

- L_total = L_ESCI + λ₁·L_constraint + λ₂·L_rank; L_rank = log(1 + exp(−(s⁺ − s⁻))) over products of the same query, ordered E > S > C > I; L_constraint masked on rows without constraint annotation.
- Training order: ESCI head alone → add ranking, measure → add constraint head, measure → compare against single-task heads. Never train three heads at once.
- Ranking baseline from the KDD Cup Task 1 winner: score = Σₖ wₖ·p(k), e.g. w = gains (1, 0.1, 0.01, 0).
- Imbalance options must beat plain cross-entropy on validation: class weighting (inverse frequency or its square root), balanced sampling, focal loss only if S and C stay low.
- Head 2 circularity risk: if it only imitates the evaluator it adds nothing; evaluate it only on the human-reviewed challenge set; ablate "evaluator alone" vs "evaluator + Head 2".
- Hyperparameter starts: max length 256–512, LR 1e-5 to 2e-5, effective batch 16–64, 2–3 trial epochs, AdamW, mixed precision, early stop on Macro-F1 / nDCG; λ via grid or small Optuna budget.
- E vs S already encodes part of the constraint signal; the ablation must show what the explicit head adds.
- Related work: Lin et al. (winning all-task solution), Qin et al. (ranking-head design), ZhichunRoad multi-task pre-training (Cui et al.).
- Title-only vs full-text input is an ablation (the Amazon baseline used title only).

Architecture anchors (spine and contracts; the crosswalk translates the spine's provisional capability ids):

- Spine capability: spine CAP-3 (reranking teacher).
- Architecture decisions: AD-3, AD-7, AD-8, AD-14, AD-15, AD-21.
- Contracts: CT-09 (role `teacher`, `label_order` E/S/C/I, head names), CT-08 field `neural_constraint_probs` (never `state`), CT-17 teacher score cache (producer disputed, Source conflict SC-5).
- Failure paths: FP-2 `no_rerank` (reranker unavailable or rerank deadline passes → fused retrieval order with constraint evaluation).

## References

- parent — docs/bmad/initiative-substituterank/initiative-substituterank.md, sections Capabilities, Invariants, Notes
- prd — docs/bmad/initiative-substituterank/prd-substituterank/prd-substituterank.md, section Epic map › E04: Multi-task neural reranking
- prd — docs/bmad/initiative-substituterank/prd-substituterank/prd-substituterank.md, sections OKRs, Invariants, Shared nouns and seams, Journeys, Deferred decisions and risks
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, sections Invariants and decisions, Failure and degradation paths, Test architecture, Contract index, Explicitly deferred decisions
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md
- crosswalk — docs/bmad/initiative-substituterank/spine-prd-crosswalk.md, rows for E04
- plan — docs/plans/BUILD_PLAN.md, section 2 Milestones
- plan — docs/plans/TRAINING_PLAN.md; docs/plans/BENCHMARK_PLAN.md; docs/ARCHITECTURE.md; docs/RESEARCH_FOUNDATION.md
- decisions — docs/DECISIONS.md

## Notes

- Waits on epic-neural-retrieval-hard-negatives because: the teacher reranks the fused pool; E03's fusion acceptance runs in S3 beside this epic, so the epic file carries no whole-epic gate.
- Waits on epic-constraint-intelligence-and-challenge-set because: the S4 constraint head trains on E05's weak labels and counterfactuals, and the S3 exit clause and the OKR-5 and OKR-7 Passable bands read E05's B6-rules result on the ~200-item slice; these are story-level needs, not declared at epic level, because E05 follows E04 in build order (initiative Open question on E04 ↔ E05 ordering).
- Open question: OQ-6 — The contract E05 hands E04 for constraint weak labels and counterfactuals (format, confidence cut-off); Winston with E04/E05, by S4 start.
- Waits on O-13 and O-14 if the teacher trains on RunPod (D-011 authorizes it; BUILD_PLAN.md §3 still recommends B or C first, Source conflict SC-13; 24 GB card with mixed precision and gradient accumulation at 256–512 tokens, A100/H100 only if a measured run shows 24 GB cannot do the job), and no GPU run starts before the account and the spend caps are set; E03 owns both questions.
- Open question: E04 ↔ E05 mutual hand-off ordering — see the initiative Notes.
- Source conflict: SC-5 (teacher score cache producer) and SC-2 — see the initiative Notes.
- Decision: 2026-12-21 — Scope, name, covers, okrs and after adopted verbatim from the PRD Epic Map; epic left `refined: false` with no Requirements (slice.md, Initiative into epics).
- Decision: 2026-12-21 — D-013 (owner, DECISIONS.md) makes RunPod the default for GPU training from S2 and resolves SC-13; BUILD_PLAN.md §3 now says so. Teacher pod runs still wait on O-13, O-14 and a per-run cost estimate (BUILD_PLAN.md §3.1).
- Decision: 2026-12-21 — PRD judgment gate: no `prd-epic` is needed. The PRD Epic Map entry, its saved detail, TRAINING_PLAN.md §1.3 and §5, BENCHMARK_PLAN.md and the spine settle behaviour, failure paths and OKR measurement; the open items below are ordering, contract and research-design questions, not product discovery.
- Decision: 2026-12-21 — Story split is Sofia's cut (no `prd-epic` slice map): S1 CPU code path, S2 B4 training on RunPod, S3 constraint head and multi-task ablation. S1 and S2 are split by failure domain (CI-verifiable code vs owner-gated paid runs); S3 is separate because it waits on E05's weak labels and frozen challenge set. Not split further: imbalance, input and `rerank_k` ablations share the B4 runs.
- Decision: 2026-12-21 — Story `after` lines pin exact sibling entries: S1 after `3.5` (E03 fused top-100 pool), S2 after `3.2` (E03 first RunPod run: O-13, O-14 and pod tooling), S3 after `5.3` (E05 frozen challenge set and constraint training set). A whole-epic `after` on E03 made a cycle, because E03 entry 4 waits on E05, whose entry 2 waits on this epic's S2.
- Decision: 2026-12-21 — Story S3's `after` on E05 is recorded as the initiative's open E04 ↔ E05 ordering question predicts: `tickets.py status` reports it as `undeclared_after` and `order_conflict` until John and the owner settle that question; this epic's folder cannot clear it.
- Open question: E04 ↔ E05 ordering blocks `refined: true` — option (b) in the initiative Notes would move E04-REQ-50 … E04-REQ-66 (story S3) into a new epic after E05, changing this epic's scope. Owner: John with the owner.
- Open question: OQ-6 also fixes Head 2 granularity — one Satisfied / Violated / Unknown distribution per (query, product) pair or one per (pair, hard constraint) — which E04-REQ-50 and the S3 tests assume open. Owner: Winston with E04 / E05, by S4 start.
- Open question: How "evaluator + Head 2" combines the two signals for E04-REQ-63 (for example, ordering Unknown candidates by Head 2's Violated probability) without changing `state` (AD-3). Owner: owner, with Winston, by S4 start.
- Open question: INV-10 and B4 — if E05's ~200-item S3 challenge slice draws queries from the ESCI train split that B4 already trained on, is B4 retrained without them before P-D numbers are read? Owner: owner with E05, by the S3 slice.
- Assumption: "Retrieval-only" in the S3 exit clause is E03's fused retrieval order (RRF over B3 and BM25, deduplicated); OKR-1 Passable also compares B4 with B0 and B1.
- Assumption: E04 follows spine v1.1.0, which states SC-2 and SC-5 resolved: E04 adds the `rerank_teacher` stage to E02's CT-14 skeleton (no router, `rerank_student` absent) and E06 builds CT-17 from E04's frozen checkpoint. The initiative Notes still list both as open.
- Assumption: In S3 the teacher is the only reranker, so a missed rerank deadline is FP-2 `no_rerank`; FP-1 `teacher_timeout` applies only once E06 adds the student and router.
- Assumption: The S3 fallback tests use a fixture rerank deadline; the served deadline value stays with the E07 `arch-epic` (spine Explicitly deferred decisions).
- Assumption: E04 needs E02's P-A / P-B / P-C harness, CT-12 writer and CT-14 skeleton; E03's stories already wait on them, so the stories declare no direct `after` on E02.
- Assumption: E04 reuses the RunPod run tooling E03 builds for the first GPU run (spine Explicitly deferred decisions: pod image, GPU type, checkpoint interval N); S2 adds teacher-specific checks only.
- Assumption: Test node ids, file names and error names in the story Verification tables are planned names for bmad-build, following the spine Test architecture directories and markers.
- Source conflict: SC-E04-1 Evaluator alone vs evaluator + Head 2 ownership — this epic's saved detail and E04-REQ-63 / E04-REQ-64 (story S3) report the ablation; E05 entry 5 ("B6 measured against B4 on the frozen set") also reports it; crosswalk §7 gives OKR-5 Excellent to "E04 + E05". Proposed split (ordering mechanics only): E04 S3 produces Head 2 outputs and the ablation rows, E05 entry 5 cites them beside B6. Owner: owner, with the E05 refiner.
