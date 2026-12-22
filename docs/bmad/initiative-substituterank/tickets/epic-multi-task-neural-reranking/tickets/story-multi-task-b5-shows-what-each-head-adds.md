---
id: 3
type: story
title: "Multi-task B5 shows what each head adds"
parent: epic-multi-task-neural-reranking
covers: ["E04-REQ-50", "E04-REQ-51", "E04-REQ-52", "E04-REQ-53", "E04-REQ-54", "E04-REQ-55", "E04-REQ-56", "E04-REQ-57", "E04-REQ-58", "E04-REQ-59", "E04-REQ-60", "E04-REQ-61", "E04-REQ-62", "E04-REQ-63", "E04-REQ-64", "E04-REQ-65", "E04-REQ-66"]
okrs: ["OKR-3", "OKR-5", "OKR-7"]
invariants: ["INV-2", "INV-10", "INV-12", "INV-22", "INV-24"]
context: ["docs/bmad/initiative-substituterank/tickets/epic-multi-task-neural-reranking/epic-multi-task-neural-reranking.md", "docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md", "docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md", "docs/plans/TRAINING_PLAN.md", "docs/plans/BENCHMARK_PLAN.md"]
after: [2, "5.3"]
refined: false
hitl: true
risk: high
---

# Multi-task B5 shows what each head adds

## Description

The teacher gains Head 2, the constraint head, trained with a masked loss on E05's training-portion weak labels and counterfactuals; λ₁ and λ₂ are chosen on validation with a sensitivity table; and two ablations show what each head adds — B5 against B4 and each single-task head, and "evaluator alone" against "evaluator + Head 2" on the frozen human-reviewed challenge set. Head 2 only ever writes `neural_constraint_probs`; the deterministic evaluator keeps every `state` (AD-3). **Person steps (hitl):** the owner approves each pod run and its cost estimate under story 2's guardrails, and the operator shuts each pod down.

## Requirements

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

## Invariants & Boundaries

- Binding invariants: `INV-2` (λ₁, λ₂ and the B5 checkpoint chosen on validation), `INV-10` (challenge set never trains), `INV-12` (deterministic hard checks: Head 2 never decides a state), `INV-22` (protocol-labelled numbers), `INV-24` (owner-gated pod runs, under story 2's E04-REQ-27 … E04-REQ-32 guardrails).
- Must not change: story 1's reranker and `no_rerank` fallback; story 2's frozen B4 artifact; E05's evaluator `state`, `eligible` and the violation policy (AD-3, AD-4, AD-20).
- Must not do: train all three heads in one first run (E04-REQ-09); grade Head 2 on weak labels; edit or train on the frozen challenge set (INV-11, CT-16); open `test_official` or `test_unseen_product`.
- The S4 exit "a measured drop in violations / false eligibility vs B4" is read by E05 on B6 (B5 + deterministic verification); this story supplies B5 and the Head 2 ablation.

## Verification

Fixtures: a tiny random-init teacher with all three heads; a hand-made weak-label file in the shape E05 proposes under OQ-6 (rows with `query_id`, `product_id`, constraint label or null, `schema_version` 1, file SHA-256, `split_manifest_sha256`); a stub evaluator; a fixture split list where `q_val_3` is a validation query; a fixture challenge freeze manifest. Real-run rows read the owner-approved S4 run folders and the frozen CT-16 set.

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E04-REQ-50 | Tiny three-head teacher scores 3 fixture pairs | `neural_constraint_probs` of shape (3, 3), each row summing to 1 within 1e-6, in order satisfied, violated, unknown; no other result field changes | `tests/unit/test_constraint_head.py::test_head2_writes_neural_constraint_probs_only` · `unit` |
| E04-REQ-51 | Stub evaluator returns `satisfied` for (`q1`, `B001`, `power_w >= 100`); stub Head 2 gives P(violated) = 0.99 for that pair | Response `state` stays `satisfied`; `neural_constraint_probs` shows 0.99 for violated; `eligible` unchanged | `tests/integration/test_head2_boundary.py::test_head2_never_overwrites_evaluator_state` · `integration` |
| E04-REQ-52 | 4 rows with constraint labels [null, null, violated, null]; Head 2 logits for row 3 = (0, 0, 0) | L_constraint = 1.0986 (ln 3), from row 3 only; changing the logits of rows 1, 2 and 4 leaves it unchanged; their Head 2 gradients are 0 | `tests/unit/test_teacher_losses.py::test_masked_constraint_loss_ignores_unlabelled_rows` · `unit` |
| E04-REQ-52 | Smoke training on a fixture batch where 3 of 4 rows have no constraint label | Loss decreases; Head 2 receives gradient only from the labelled row | `tests/training/test_teacher_smoke.py::test_masked_constraint_loss_smoke` · `smoke` |
| E04-REQ-53 | 4 rows, every constraint label null; L_ESCI = 1.2, L_rank = 0.4, λ₂ = 2.0 | L_constraint = 0.0 and finite (not NaN); L_total = 2.0 | `tests/unit/test_teacher_losses.py::test_all_unlabelled_batch_gives_zero_constraint_loss` · `unit` |
| E04-REQ-54 | Config points the constraint set at a file not written by E05's constraint-set producer | Trainer stops before step 1 with an error naming the expected producer contract | `tests/data/test_constraint_training_set.py::test_labels_only_from_e05_training_portion` · `data` |
| E04-REQ-54 | Valid fixture weak-label file with 12 rows, 5 labelled | Loader returns 12 rows; 5 carry a constraint label, 7 are masked | `tests/data/test_constraint_training_set.py::test_valid_weak_label_file_loads` · `data` |
| E04-REQ-55 | Fixture set with `schema_version` 2 vs config 1; then a file SHA-256 mismatch; then a `split_manifest_sha256` mismatch | Trainer stops with an error naming the mismatched field in each case | `tests/data/test_constraint_training_set.py::test_contract_mismatch_stops` · `data` |
| E04-REQ-56 | Weak-label row (`q_val_3`, `B020`) where `q_val_3` is a validation query | Trainer stops with an error naming (`q_val_3`, `B020`) | `tests/data/test_constraint_training_set.py::test_non_train_rows_stop_the_run` · `data` |
| E04-REQ-56 | Weak-label row equal to a fixture challenge item (`q7`, `B010`) | Trainer stops with an error naming the row (INV-10) | `tests/data/test_constraint_training_set.py::test_challenge_item_rows_stop_the_run` · `data` |
| E04-REQ-57 | Head 2 raises at inference; then the loaded checkpoint has no constraint head | Constraint states equal the stub evaluator's; `neural_constraint_probs` is null; `degraded` gains no code | `tests/integration/test_head2_boundary.py::test_head2_failure_leaves_evaluator_states` · `integration` |
| E04-REQ-58 | Fixture grid λ₁ ∈ {0.1, 0.5, 1.0}, λ₂ ∈ {0.1, 0.5, 1.0} with a fixture validation metric table | Selected pair is the validation-metric maximum; the run record lists all 9 points and the metric name | `tests/unit/test_teacher_selection.py::test_lambda_pair_selected_on_validation` · `unit` |
| E04-REQ-58 | Same selection given metrics keyed by `test_official` | Selection raises; nothing is chosen | `tests/unit/test_teacher_selection.py::test_lambda_selection_refuses_test_metrics` · `unit` |
| E04-REQ-58 | One three-head training step on the rented pod | Step runs under mixed precision; checkpoint holds heads `["esci","rank","constraint"]` | `tests/training/test_teacher_gpu.py::test_three_head_step_on_pod` · `gpu` |
| E04-REQ-59 | Real λ search runs | Sensitivity table has one row per searched (λ₁, λ₂) point, each with validation nDCG@10 and Macro-F1 | `tests/gates/test_head2_reports.py::test_lambda_sensitivity_table_complete` · `gate`, `needs_data`, `slow` |
| E04-REQ-60 | Fixture ablation rows with two different candidate-set hashes | Report build refuses the table, naming the mismatched rows | `tests/unit/test_teacher_selection.py::test_ablation_needs_one_candidate_set_and_seed_set` · `unit` |
| E04-REQ-60 | Real runs: ESCI alone, ranking alone, constraint alone, B4 (ESCI + ranking), B5 (all three) | Ablation table holds the 5 rows on one candidate-set hash and seed set; B5 vs each row carries a paired 95% CI on validation | `tests/gates/test_head2_reports.py::test_single_vs_multi_task_ablation` · `gate`, `needs_data`, `slow` |
| E04-REQ-61 | Fixture Head 2 quality row whose gold is the CT-16 freeze SHA-256 | Row accepted | `tests/gates/test_head2_report_rules.py::test_head2_quality_against_challenge_set_accepted` · `gate` |
| E04-REQ-62 | Fixture Head 2 quality row whose gold source is the weak-label file | Report builder rejects the row with an error naming the gold source | `tests/gates/test_head2_report_rules.py::test_head2_quality_on_weak_labels_rejected` · `gate` |
| E04-REQ-63 | Real B5 on the frozen challenge set | P-D table has rows for numeric, categorical, negation, compatibility, compound, unit and missing, each with false eligibility and violation rate for evaluator alone and evaluator + Head 2, paired CIs, and the CT-16 freeze hash | `tests/gates/test_head2_reports.py::test_evaluator_alone_vs_evaluator_plus_head2` · `gate`, `needs_data`, `slow` |
| E04-REQ-64 | Fixture Head 2 ablation report without `unknown_detection_rate` | Report builder rejects it | `tests/gates/test_head2_report_rules.py::test_head2_ablation_requires_counter_metrics` · `gate` |
| E04-REQ-64 | Real Head 2 ablation report | Unknown detection rate, nDCG@10 and Suitable@10 appear beside false eligibility in every row | `tests/gates/test_head2_reports.py::test_head2_counter_metrics_present` · `gate`, `needs_data`, `slow` |
| E04-REQ-65 | Real B5 and B4 validation per-query outputs with E05 constraint states | Comparisons of B5 vs B4 on Suitable@10, Substitute P@10 and Substitute R@10, each with a paired 95% CI | `tests/gates/test_head2_reports.py::test_b5_vs_b4_suitable_at_10` · `gate`, `needs_data`, `slow` |
| E04-REQ-66 | Real B5 freeze record | Holds `artifact_id`, a manifest SHA-256 equal to the hash of `MANIFEST.json`, heads `["esci","rank","constraint"]` and `selection_reason`; loading by `artifact_id` passes the AD-9 check | `tests/gates/test_head2_reports.py::test_b5_freeze_record_complete` · `gate`, `needs_data`, `slow` |

Verify: after the owner-approved S4 runs, the default CPU selection passes (including the masked-loss smoke test and the Head 2 boundary integration tests), and `uv run pytest -m "gate and needs_data" tests/gates/test_head2_reports.py` passes; the S4 report shows the single- vs multi-task table, the λ sensitivity table and evaluator alone vs evaluator + Head 2 per constraint type on the frozen challenge set, each linked to its run record.

## References

- parent — docs/bmad/initiative-substituterank/tickets/epic-multi-task-neural-reranking/epic-multi-task-neural-reranking.md, sections Requirements, OKRs, Boundaries, Notes
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, sections AI and probabilistic boundaries, Invariants and decisions (AD-3, AD-4, AD-7, AD-8), Test architecture
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, sections CT-08, CT-09, CT-12, CT-16
- plan — docs/plans/TRAINING_PLAN.md, sections 5.2 Losses, 5.3 Where Head 2 labels come from, 5.4 Training order, 6.5 Constraint benchmark
- plan — docs/plans/BENCHMARK_PLAN.md, sections 5.4 Constraint reasoning, 6 Statistical evaluation

## Notes

- Unknown: OQ-6 — the contract E05 hands E04 for constraint weak labels and counterfactuals (format, granularity, confidence cut-off); Winston with E04 / E05, by S4 start. The E04-REQ-54 … E04-REQ-56 fixtures follow that contract once it exists.
- Waits on epic-constraint-intelligence-and-challenge-set because: Head 2 trains on E05's training-portion constraint set and is graded on E05's frozen 500–1,000-item challenge set; E05 entry 3 ("Frozen challenge set and constraint training set") delivers both, so `after` pins `5.3`. This `after` is the initiative's open E04 ↔ E05 ordering question and shows as `undeclared_after` and `order_conflict` until it is settled.
- Open question: Head 2 granularity — one three-state distribution per (query, product) pair or one per (pair, hard constraint); E04-REQ-50 holds for either. Owner: Winston, inside OQ-6.
- Open question: How "evaluator + Head 2" combines the two signals for E04-REQ-63 without changing `state` (for example, ordering Unknown candidates by Head 2's Violated probability). Owner: owner with Winston, by S4 start.
- Assumption: Risk high (proposed; the owner decides) — Head 2 can only imitate the evaluator (circularity risk) and the ablation is the only proof it earns its place. Extra check beyond the criteria: the owner reviews a sample of the challenge items where evaluator alone and evaluator + Head 2 disagree before keeping Head 2.
