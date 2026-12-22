---
id: 2
type: story
title: "Owner distills the teacher into fast students"
parent: epic-efficient-inference
covers: [E06-REQ-21, E06-REQ-22, E06-REQ-23, E06-REQ-24, E06-REQ-25, E06-REQ-26, E06-REQ-27, E06-REQ-28, E06-REQ-29, E06-REQ-30, E06-REQ-31, E06-REQ-32, E06-REQ-33, E06-REQ-34, E06-REQ-35, E06-REQ-36, E06-REQ-37, E06-REQ-38, E06-REQ-39, E06-REQ-40, E06-REQ-41, E06-REQ-42, E06-REQ-43, E06-REQ-44, E06-REQ-45]
okrs: [OKR-9]
invariants: [INV-2, INV-3, INV-10, INV-22, INV-23, INV-24]
context: [docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, docs/plans/TRAINING_PLAN.md, docs/plans/BENCHMARK_PLAN.md, docs/plans/BUILD_PLAN.md, docs/RESEARCH_FOUNDATION.md]
after: [1, '4.3', '5.3']
refined: false
hitl: true
risk: high
---

# Owner distills the teacher into fast students

## Description

The owner builds the hashed teacher score cache from training rows, distills the MiniLM cross-encoder student (B7) and the B3-based bi-encoder student, and reads retention, speed-up and the precision and backend table. A person approves each RunPod run and its cost pre-estimate (O-13, O-14) before it starts.

## Requirements

- **E06-REQ-21 — Teacher score cache:** WHEN the owner builds the teacher score cache, the cache builder shall write CT-17 rows from the frozen E04 teacher checkpoint with the file SHA-256.
- **E06-REQ-22 — Training rows only:** IF a cache row is outside the training split or is a challenge-set item, THEN the cache builder shall stop naming the query ID.
- **E06-REQ-23 — Cache mismatch:** IF the cache SHA-256, teacher artifact ID or serialization version differs from the distillation config, THEN the distillation trainer shall refuse the cache.
- **E06-REQ-24 — Unknown cache schema:** IF a CT-17 cache has an unknown `schema_version`, THEN the cache reader shall stop with an error.
- **E06-REQ-25 — KD objective:** WHERE the KD objective is configured, the distillation trainer shall minimize (1 − α)·CE(y, p_S) + α·T²·KL(p_T ‖ p_S) on the ESCI head.
- **E06-REQ-26 — MSE objective:** WHERE the MSE objective is configured, the distillation trainer shall minimize the mean squared error between student logits and cached teacher logits.
- **E06-REQ-27 — MarginMSE objective:** WHERE the MarginMSE objective is configured, the distillation trainer shall minimize the mean of [(s_S⁺ − s_S⁻) − (s_T⁺ − s_T⁻)]² over triplets.
- **E06-REQ-28 — MiniLM student (B7):** WHEN the owner runs cross-encoder distillation, the trainer shall start from the pinned MiniLM-L-12 checkpoint and write a `student_ce` CT-09 manifest.
- **E06-REQ-29 — Bi-encoder student:** WHEN the owner runs bi-encoder distillation, the trainer shall start from the B3 checkpoint with MarginMSE and write a `student_bi` CT-09 manifest.
- **E06-REQ-30 — Student index:** WHEN the owner encodes the catalog with the bi-encoder student, the index builder shall write a new index with its own CT-10 manifest.
- **E06-REQ-31 — Validation choices:** The distillation trainer shall choose α, T, objective and checkpoint on validation and name the validation metric in the run record.
- **E06-REQ-32 — Frozen split in distillation:** IF the cache builder or the distillation trainer requests a frozen split, THEN the split loader shall raise before reading labels.
- **E06-REQ-33 — CPU smoke:** The distillation trainer shall run each objective on CPU with a tiny random-init model and fixture rows without network access.
- **E06-REQ-34 — Resume:** IF a distillation run stops before its last step, THEN the trainer shall resume from the last saved checkpoint.
- **E06-REQ-35 — Pod launch gate:** IF a RunPod distillation run lacks owner approval or a cost pre-estimate within the O-14 caps, THEN the agent shall not launch the pod.
- **E06-REQ-36 — Pod cost record:** WHEN a RunPod distillation run ends, the run record shall hold GPU type, pod hours, price, cost, pre-estimate, `pod_terminated` and `volume_deleted`.
- **E06-REQ-37 (OKR-9) — Retention:** WHEN a student is evaluated, the P-A validation report shall record student nDCG@10 ÷ teacher nDCG@10 with a paired-bootstrap 95% CI.
- **E06-REQ-38 (OKR-9) — Speed-up:** WHEN a student and the teacher replay one trace on one machine, the P-F report shall record teacher p95 ÷ student p95.
- **E06-REQ-39 — Speed-up across hardware:** IF the student and teacher traces name different hardware records, THEN the P-F report shall refuse the speed-up.
- **E06-REQ-40 (OKR-9) — Unset thresholds:** IF the OQ-2 retention or speed-up threshold is absent from config, THEN the report shall mark that verdict `threshold_unset`.
- **E06-REQ-41 (OKR-9) — Precision and backend table:** WHEN the owner runs the precision experiment, the latency harness shall measure each configured precision and backend pair on fixed student weights.
- **E06-REQ-42 — Unsupported pair:** IF the serving hardware does not support a precision and backend pair, THEN the table shall record that pair `unsupported` with its reason.
- **E06-REQ-43 (OKR-9) — Variant quality delta:** WHEN a precision or backend variant is measured, the report shall record its validation nDCG@10 delta against the FP32 PyTorch student.
- **E06-REQ-44 — ONNX parity:** IF an exported ONNX student's logits differ from its PyTorch logits beyond the configured tolerance, THEN the exporter shall fail the export.
- **E06-REQ-45 — No TensorServe dependency:** The distillation, quantization and ONNX code shall declare no dependency on TensorServe code, data or models.

## Invariants & Boundaries

- Binding invariants: `INV-2` (validation-only selection), `INV-3` (test opened once), `INV-10` (challenge set never trains), `INV-22` (protocol-labelled numbers), `INV-23` (TensorServe independence), `INV-24` (owner-gated actions)
- Must not change: the frozen E04 teacher checkpoint and its CT-09 manifest; the B3 checkpoint the bi-encoder student starts from.

## Verification

Fixture rows, a tiny random-init model and a fixture tokenizer live in `tests/fixtures/`; every expected value is hand-computed.

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E06-REQ-21 | Tiny teacher stand-in `teacher_artifact_id=t-fix` over 3 training triplets | 6 CT-17 rows with `query_id`, `product_id`, `logits[]` in `label_order`, `rank_score`; header holds `t-fix`, split hash, `serialization_version`; recomputed SHA-256 equals the stored one | `tests/training/test_teacher_cache.py::test_cache_rows_and_hash` · `smoke` |
| E06-REQ-22 | Fixture rows include `qv2` (validation) or `qc1` (challenge set) | Builder stops naming `qv2` or `qc1`; no cache file written | `tests/gates/test_teacher_cache_guard.py::test_cache_refuses_non_training_rows` · `gate` |
| E06-REQ-23 | Cache SHA-256, `teacher_artifact_id` or `serialization_version` differs from the config (parametrized) | Trainer refuses the cache naming the mismatched field; zero training steps run | `tests/unit/test_teacher_cache.py::test_trainer_refuses_mismatched_cache` · `unit` |
| E06-REQ-24 | Cache header `schema_version: "v99"` | Reader raises naming `v99` | `tests/unit/test_teacher_cache.py::test_unknown_schema_version_raises` · `unit` |
| E06-REQ-25 | α = 0, any T; and α = 1, p_T = p_S | KD loss equals CE(y, p_S) within 1e-6; with identical distributions KL = 0 and loss = 0 | `tests/unit/test_distill_losses.py::test_kd_loss_hand_values` · `unit` |
| E06-REQ-26 | Student logits `[1.0, 2.0]`, teacher logits `[1.0, 4.0]` | MSE = 2.0 | `tests/unit/test_distill_losses.py::test_mse_loss_hand_value` · `unit` |
| E06-REQ-27 | Student margin s_S⁺ − s_S⁻ = 0.5, teacher margin 0.8 | MarginMSE = 0.09 | `tests/unit/test_distill_losses.py::test_margin_mse_hand_value` · `unit` |
| E06-REQ-28 | Cross-encoder config with pinned checkpoint ID and revision; tiny stand-in weights | Run record names the pinned ID and revision; CT-09 manifest role is `student_ce` | `tests/training/test_distill_ce.py::test_student_ce_manifest` · `smoke`; real run `gpu` |
| E06-REQ-29 | Bi-encoder config with `init_from=b3-fix` | Manifest role `student_bi`, `init_from=b3-fix`, objective `margin_mse` | `tests/training/test_distill_bi.py::test_student_bi_from_b3` · `smoke`; real run `gpu` |
| E06-REQ-30 | Fixture catalog encoded with `student_bi` | New index folder whose CT-10 manifest names the `student_bi` artifact ID, not B3 | `tests/integration/test_student_index.py::test_student_index_own_manifest` · `integration` |
| E06-REQ-31 | Grid α ∈ {0.3, 0.7}, T ∈ {1, 2} on fixture data | Run record holds chosen α, T, objective, checkpoint, metric `nDCG@10` and the validation split hash | `tests/training/test_distill_selection.py::test_choices_on_validation` · `smoke` |
| E06-REQ-32 | Cache builder or trainer calls the split loader with `split="test"` | Loader raises before any label is read | `tests/gates/test_frozen_guard_distill.py::test_distill_frozen_split_raises` · `gate` |
| E06-REQ-33 | KD, MSE and MarginMSE each for 5 steps on CPU, sockets blocked | Each run finishes with finite loss; no network call | `tests/training/test_distill_smoke.py::test_each_objective_runs_on_cpu` · `smoke` |
| E06-REQ-34 | Seeded 6-step run stopped after step 3, then resumed | Resume starts at step 4; final weights equal the uninterrupted seeded run | `tests/training/test_distill_resume.py::test_resume_from_checkpoint` · `smoke`; pod path `gpu` |
| E06-REQ-35 | Launch request with no approval record, or estimate above the configured cap, or no cap set | Launcher refuses; no RunPod API call is made (mocked client records zero calls) | `tests/gates/test_pod_gate.py::test_pod_launch_requires_approval_and_cap` · `gate` |
| E06-REQ-36 | Fixture run record missing `volume_deleted` | Record validation fails naming `volume_deleted`; a complete record passes | `tests/gates/test_pod_gate.py::test_pod_cost_record_fields` · `gate` |
| E06-REQ-37 | Per-query fixture nDCG@10: student mean 0.45, teacher mean 0.50, bootstrap seed 0 | Retention = 0.90 with `ci_low` ≤ 0.90 ≤ `ci_high` | `tests/unit/test_retention.py::test_retention_ratio_with_ci` · `unit`; real `needs_data` |
| E06-REQ-38 | Teacher p95 400 ms, student p95 100 ms, same hardware ID | Speed-up = 4.0 | `tests/unit/test_pf_metrics.py::test_speedup_same_hardware` · `unit`; real `bench` |
| E06-REQ-39 | Teacher trace `hw-a`, student trace `hw-b` | Report refuses the speed-up with `hardware_mismatch` | `tests/unit/test_pf_metrics.py::test_speedup_refused_across_hardware` · `unit` |
| E06-REQ-40 | Config without `retention_threshold` | Retention verdict is `threshold_unset`; the ratio is still reported | `tests/unit/test_retention.py::test_threshold_unset_verdict` · `unit` |
| E06-REQ-41 | Pairs FP32/PyTorch, INT8/ONNX on one fixture student | One row per pair; every row names the same student weights SHA-256 | `tests/integration/test_precision_table.py::test_one_row_per_pair` · `integration`; real `bench` |
| E06-REQ-42 | FP16 on a CPU fixture that reports no FP16 support | Row `unsupported` with a reason string | `tests/integration/test_precision_table.py::test_unsupported_pair_recorded` · `integration` |
| E06-REQ-43 | Variant nDCG@10 0.44, FP32 PyTorch student 0.45 | Delta = −0.01 | `tests/unit/test_precision_table.py::test_quality_delta` · `unit` |
| E06-REQ-44 | ONNX logits off by 1e-2 with tolerance 1e-4; and off by 1e-6 | First export fails naming the max difference; second passes | `tests/integration/test_onnx_export.py::test_onnx_parity_tolerance` · `integration` |
| E06-REQ-45 | Project dependency list and import scan of distillation, quantization and ONNX modules | No `tensorserve` package, path or model ID appears | `tests/unit/test_independence.py::test_no_tensorserve_dependency` · `unit` |

Verify: The default CPU selection passes the KD, MSE and MarginMSE hand values and the cache-refusal tests; after an approved pod run, the owner reads student ÷ teacher nDCG@10 with its 95% CI and teacher ÷ student p95 on one hardware record.

## References

- parent — docs/bmad/initiative-substituterank/tickets/epic-efficient-inference/epic-efficient-inference.md, sections Requirements, Notes
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, section Test architecture
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, sections CT-09, CT-10, CT-17
- plan — docs/plans/TRAINING_PLAN.md, sections 7 Stage 6: knowledge distillation, 9 Required record
- plan — docs/plans/BUILD_PLAN.md, section 3.1 RunPod guardrails

## Notes

- Open question: O-13 (RunPod account) and O-14 (spend caps) stay open; no pod starts until the owner answers both (INV-24).
- Open question: OQ-2 — retention and speed-up thresholds; verdicts read `threshold_unset` until set.
- Open question: Does the student carry Head 2? See the epic Notes (Winston, E06 arch-epic).
- Unknown: 3.4 (B3 checkpoint) is an unpinned E03 edge no declared edge reaches (epic Notes); the bi-encoder student cannot start without it.
- Decision: 2026-12-21 — The cache waits on 4.3: CT-17 reads the frozen E04 teacher, chosen between B4 and B5 on validation after 4.3 (epic Notes).
- Risk: high — a leaked or mismatched cache would invalidate every student number. Extra check: recompute the cache SHA-256 on the pod output and compare with the run record before training.
