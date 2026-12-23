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
- Decision (2026-12-22): Design check before code. The simplest design that meets CT-09, CT-11, CT-14 and CT-17: (1) a separate cache step, `training/teacher_cache.py`, loads the frozen teacher through its CT-09 manifest, reads train rows with the teacher trainer's guarded `load_split`, the same CT-16 exclusion and the same seeded whole-query subsample, re-checks every row against the train IDs and the freeze (E06-REQ-22), scores (query, product) pairs, and writes `scores.parquet` plus a CT-17 `MANIFEST.json` header that holds the file SHA-256. MarginMSE pairs are built at training time from same-query rows, so the cache stores pairs: 3 triplets give 6 rows. (2) The B7 student is the teacher's `MultiTaskRanker` with the ESCI head only, on the MiniLM-L-12 backbone that B-A0 already pins (`cross-encoder/ms-marco-MiniLM-L-12-v2` @ `7b02352…`, the same base folder). It has the teacher's interface and role `student_ce`, and `TeacherScorer` serves it once it is told which role to expect. (3) `training/distill.py` reuses `train_reranker.fit` through one new `step_fn` hook, with no fork. It implements the KD, MSE and MarginMSE losses (MarginMSE compares the student's Σ wₖ·pₖ with the teacher's `rank_score`). Before any step it refuses a cache whose SHA-256, teacher ID, serialization version or split hash differs from the config. It trains one candidate per (objective, α, T) on train and picks the candidate and checkpoint by validation P-A nDCG@10 (INV-2). Each candidate resumes from its own checkpoints. (4) `rerank_student` becomes the pipeline's B7 system with the FP-2 `no_rerank` fallback that the teacher already has. (5) Retention (paired bootstrap of the ratio over queries), speed-up (refused across hardware) and the `threshold_unset` verdicts are pure functions in `evaluation/distill_metrics.py`. The D-019 thresholds (0.95, 5×) live in `configs/distill.yaml`. (6) There are two pod jobs: `teacher-cache` pulls the cache back so its SHA-256 can be recomputed and written into the config (story Risk), then `student-ce` trains. The E03 3.2 guard already enforces E06-REQ-35 and REQ-36, so no launcher code changes.
- Decision (2026-12-22): Scope, part 1 of 2. This part covers E06-REQ-21 … 28, 31 … 40 and 45. Part 2 covers REQ-29 and 30 (the bi-encoder MarginMSE student and its CT-10 index). They need the B3 checkpoint from 3.4, which another agent is building in `retrieval/` (that folder is off limits here), a bi-encoder loop that belongs in `retrieval/`, and a full-catalog encode (~7 h on CPU, D-025). Part 2 also covers REQ-41 … 44 (the precision and backend table, ONNX parity). The requirement says the latency harness measures them, and the story 1 harness does not exist yet. ONNX would add `onnx` and `onnxruntime` as dependencies, which is an owner decision. Both items sit in the OKR-9 Excellent band. REQ-38's speed-up function is built here; its numbers come from the story 1 harness on the local CPU (AD-22).
- Decision (2026-12-22): Pilot size. `cache.max_pairs` is 50,000, the TRAINING_PLAN §8.1 pilot lower bound, and the grid has 6 candidates: kd × α {0.3, 0.7} × T {1, 2}, plus mse and margin_mse. The guard pre-estimates from CPU seconds/step. An ad hoc random-init MiniLM-L-12 shape ran at about 7.5 s/step at batch 32 on 4 CPU threads, so 64,000 pairs would put the 12,000-step estimate (about USD 4.25) above the USD 4 per-run cap. At 50,000 pairs the job is 9,400 steps and the estimate is about USD 3.4. The expected GPU time is about 0.6–0.8 h. The smoke runs on 6 threads. B7 stays on MiniLM-L-12, the plan's pin. If its CPU speed-up misses 5×, the owner may switch to `cross-encoder/ms-marco-MiniLM-L6-v2` @ `233902d…` by changing the config.
- Finding (2026-12-22): Part 1 is built and tested on fixtures only, with no real-data run. The run order: teacher pilot lands → `teacher_cache --config configs/distill_smoke.yaml` (CPU) → pod job `configs/jobs/teacher-cache.yaml` → recompute the cache SHA-256 and write it into `configs/distill.yaml` → MiniLM download (D-024) → `distill --config configs/distill_smoke.yaml` (CPU) → pod job `configs/jobs/student-ce.yaml` → retention in the run record → the speed-up from the story 1 harness.
- Risk (2026-12-22, D-031): the `student-ce` pre-estimate (USD 3.79) uses the CPU smoke's 8.46 s/step, so the job cannot finish inside the USD 4 per-run cap at its 1.5 x timeout, and the launcher now refuses it. Before any student pod, measure GPU seconds/step with a short pod smoke (owner-approved estimate), or approve an explicit `timeout_hours` and `max_usd`. The teacher-cache estimate (8.77 s/step on CPU) errs high the same way, but it still fits its cap.
- Build status (2026-12-23): MEASURED on validation, seed 13, pilot rung. Teacher = frozen B4 (`20261223-145513-reranker-b4-freeze-s13`, D-033). Cache: pod `20261223-151742-compute-runpod-teacher-cache-s13` (RTX A4000, USD 0.04; a first launch `20261223-151151` lost SSH, USD 0.02), 50,008 training pairs from 2,533 queries, SHA-256 `4895c622…d301`, rechecked locally. The same pod ran the student smoke on the GPU: 0.133 s/step. Student: pod `20261223-162549-compute-runpod-student-ce-s13` (RTX A5000 at USD 0.27/h, USD 0.12, 11 pod checks passed), run `20261223-163816-distill-student-ce-pilot-s13`, 0.105 s/step, 24 min. Validation P-A nDCG@10 for each candidate at step 1000 / 1562: kd α0.3 T1 0.7543 / 0.7586; kd α0.3 T2 0.7546 / 0.7604; kd α0.7 T1 0.7598 / **0.7631**; kd α0.7 T2 0.7569 / 0.7602; mse 0.7516 / 0.7597; margin_mse 0.7503 / 0.7521. Selected: kd α0.7 T1 step 1562 (`student_ce-b7-minilm-l12-esci`). Macro-F1 0.407; mse reaches 0.432, and margin_mse reaches only 0.24, because it learns score differences, not class probabilities. Retention (REQ-37): 0.7631 / 0.8063 = **0.9464**, paired-bootstrap 95% CI [0.9388, 0.9550], over 2,086 queries and 1000 resamples. That is below the TARGET_ONLY threshold of 0.95, so the verdict is `not_met`, and it is kept as a negative result. Every candidate is still improving at its last checkpoint, and the pilot used 50,008 pairs and 1 epoch. The speed-up (REQ-38) is not measured yet: it needs the P-F replay on the quiet local machine.
- Build status (2026-12-23, D-034): MEASURED, the precision and backend table (E06-REQ-41 … 43) and the speed-up (REQ-38). All runs are local (Core Ultra 7 255H, 6 threads, sequential replay of the 300-query validation trace `2229d0899854`, B0 + B3 pool, rerank_k 50), from a clean tree. Quality: `20261223-183240-bench-precision-quality-s13`, validation P-A, 42,452 pairs, one set of student weights. nDCG@10 is 0.7633 for PyTorch fp32, 0.7633 for ONNX fp32 (delta 0.0000) and 0.7612 for ONNX INT8 (delta −0.0022). Macro-F1 is 0.407, 0.407 and 0.404. P-F `20261223-201738-bench-pf-report-precision-s13`, p95 per variant, then speed-up against B4 (6,009 ms) in the same run: PyTorch fp32 1,421 ms, **4.23×**; ONNX fp32 2,050 ms, 2.93×; ONNX INT8 1,466 ms, 4.10×. No variant reaches the 5× target. INT8 cuts the model file from 128 MB to 34 MB but does not lower latency on this CPU. ONNX fp32 is slower than PyTorch, and that is a negative result, kept. Run to run, the PyTorch student's speed-up moved between 3.60× and 4.23× over the three P-F runs of 2026-12-23 (B4 p95 6,009–6,349 ms, B7 p95 1,421–1,764 ms), so one replay does not pin the ratio closer than about ±10%.
- Decision (2026-12-23, D-035, owner): the speed-up threshold is lowered from 5× to 3×. The original verdict against 5× stays recorded as not met (best 4.23×, range 3.60–4.23× for the PyTorch student). Against 3×, PyTorch fp32 and ONNX INT8 meet it and ONNX fp32 (2.93×) does not. The threshold was set after the result, so reports name both targets. Retention stays 0.95, `not_met`. B7 (`student_ce-b7-minilm-l12-esci`, PyTorch fp32) goes on to the cascade; the MiniLM-L6 fallback is not trained.
