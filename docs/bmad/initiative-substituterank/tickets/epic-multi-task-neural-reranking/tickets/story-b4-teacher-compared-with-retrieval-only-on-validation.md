---
id: 2
type: story
title: "B4 teacher compared with retrieval-only on validation"
parent: epic-multi-task-neural-reranking
covers: ["E04-REQ-27", "E04-REQ-28", "E04-REQ-29", "E04-REQ-30", "E04-REQ-31", "E04-REQ-32", "E04-REQ-33", "E04-REQ-34", "E04-REQ-35", "E04-REQ-36", "E04-REQ-37", "E04-REQ-38", "E04-REQ-39", "E04-REQ-40", "E04-REQ-41", "E04-REQ-42", "E04-REQ-43", "E04-REQ-44", "E04-REQ-45", "E04-REQ-46", "E04-REQ-47", "E04-REQ-48", "E04-REQ-49"]
okrs: ["OKR-1", "OKR-3", "OKR-7"]
invariants: ["INV-2", "INV-3", "INV-22", "INV-24"]
context: ["docs/bmad/initiative-substituterank/tickets/epic-multi-task-neural-reranking/epic-multi-task-neural-reranking.md", "docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md", "docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md", "docs/plans/TRAINING_PLAN.md", "docs/plans/BENCHMARK_PLAN.md", "docs/plans/BUILD_PLAN.md"]
after: [1, "3.2"]
refined: false
hitl: true
risk: high
---

# B4 teacher compared with retrieval-only on validation

## Description

Owner-approved RunPod runs (D-011, D-013) train the teacher in the staged order — ESCI head alone, then the ranking objective beside the Σwₖpₖ baseline — choose the imbalance option, hyperparameters and `rerank_k` on validation, run the title-only vs full-text ablation, and report B4 against B0, B1 and fused retrieval with paired CIs; the frozen B4 goes to E05 (B6-rules) and E06. **Person steps (hitl):** the owner confirms the RunPod account (O-13) and spend caps (O-14), approves each pod run and its cost estimate, and the operator terminates each pod and deletes its network volume.

## Requirements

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

## Invariants & Boundaries

- Binding invariants: `INV-2` (validation-only selection), `INV-3` (test opened once, in S6, by E02), `INV-22` (protocol-labelled numbers), `INV-24` (owner-gated actions: downloads, pod runs, paid compute).
- Must not change: story 1's reranker, fallback and manifest behaviour; E02's metric definitions, paired bootstrap and report builder (cross-protocol rejection, AD-16); E03's fused pool.
- Must not do: open `test_official` or `test_unseen_product` (E02 opens them once in S6); measure latency on a pod (BUILD_PLAN.md §3.1 item 7, AD-22); rent an A100/H100 unless a measured run shows a 24 GB card cannot do the job (BUILD_PLAN.md §3.1 item 3); train the constraint head (story 3).
- Numbers recorded here are real-run values only (D-002, INV-22); this ticket states no expected metric value.

## Verification

CI rows use hand-made fixture run records under `tests/fixtures/runs/` and a fake RunPod client that makes no network call. Real-run rows (`gate` + `needs_data` + `slow`) read the owner-approved run folders under `experiments/` and are run by hand before the S3 exit; `gpu` rows run on a pod inside an approved run's estimate. Fixture caps and prices are test inputs, not the owner's O-14 values.

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E04-REQ-27 | Launch plan with (a) no owner approval, (b) no pre-estimate, (c) estimate $0.45 above a fixture per-run cap of $0.40, (d) O-13 account not confirmed | Each launch is refused with the missing gate named; the fake RunPod client records 0 calls | `tests/unit/test_runpod_guard.py::test_teacher_pod_run_refused_without_gates` · `unit` |
| E04-REQ-27 | All gates present; estimate $0.45 within a fixture cap of $1.00 | Launch allowed; the fake client records exactly 1 create call | `tests/unit/test_runpod_guard.py::test_teacher_pod_run_allowed_with_all_gates` · `unit` |
| E04-REQ-28 | Full-run plan with (a) no pilot record, (b) a pilot record with outcome `flat` and no error-analysis path | Both refused; the error names the missing pilot gain or explanation | `tests/unit/test_runpod_guard.py::test_full_run_needs_pilot_gain_or_explanation` · `unit` |
| E04-REQ-28 | Pilot record with outcome `improved` | Full run allowed | `tests/unit/test_runpod_guard.py::test_full_run_allowed_after_pilot_gain` · `unit` |
| E04-REQ-28 | Smoke rung on the rented pod: tiny teacher, CUDA, mixed precision, interrupted then resumed | Loss decreases; resume continues from the last checkpoint on GPU | `tests/training/test_teacher_gpu.py::test_mixed_precision_step_and_resume_on_pod` · `gpu` |
| E04-REQ-28 | Real B4 run folders | Smoke, pilot and full run records exist in that `started_at` order for each stage | `tests/gates/test_teacher_runs.py::test_b4_ladder_order` · `gate`, `needs_data`, `slow` |
| E04-REQ-29 | Pilot record: `seconds_per_step` 0.8; plan 3,125 steps (100,000 pairs at effective batch 32); fixture price $0.50/h; overhead $0.10 | `pre_estimate_usd` = 0.45 (3,125 × 0.8 ÷ 3600 × 0.50 + 0.10 = 0.4472) | `tests/unit/test_runpod_guard.py::test_cost_estimate_from_measured_step_time` · `unit` |
| E04-REQ-29 | Pilot record without `seconds_per_step` | Estimate refuses to compute; full launch refused | `tests/unit/test_runpod_guard.py::test_estimate_needs_measured_step_time` · `unit` |
| E04-REQ-30 | Fixture RunPod run record missing `gpu_type`, then a complete one | Missing field rejected by validation; complete record accepted (`provider`, `gpu_type`, `pod_hours`, `hourly_price_usd`, `cost_usd`, `pre_estimate_usd`) | `tests/gates/test_teacher_run_record.py::test_runpod_record_cost_fields` · `gate` |
| E04-REQ-30 | Real B4 pod run records | Every pod record carries all cost fields with non-null values | `tests/gates/test_teacher_runs.py::test_b4_pod_records_have_cost_fields` · `gate`, `needs_data`, `slow` |
| E04-REQ-31 | Fixture pod record with `pod_terminated` false, then `volume_deleted` false | Validation rejects both | `tests/gates/test_teacher_run_record.py::test_pod_record_requires_shutdown_flags` · `gate` |
| E04-REQ-31 | Real B4 pod records after the operator's shutdown | `pod_terminated` and `volume_deleted` are true; `experiments/<run_id>/` holds `run.json` and the checkpoint `MANIFEST.json` | `tests/gates/test_teacher_runs.py::test_b4_pods_shut_down_and_results_pulled` · `gate`, `needs_data`, `slow` |
| E04-REQ-32 | `RUNPOD_API_KEY=rp_fixture_SECRET_123` in the test env; fake launch writes its log, resolved config and run record | The string `rp_fixture_SECRET_123` occurs 0 times in those files; the config names only the env var | `tests/unit/test_runpod_guard.py::test_runpod_key_never_written` · `unit` |
| E04-REQ-32 | Real B4 run folders and `docs/` | The live key value occurs 0 times | `tests/gates/test_teacher_runs.py::test_runpod_key_absent_from_outputs` · `gate`, `needs_data`, `slow` |
| E04-REQ-33 | Real ESCI-only (Σwₖpₖ) and ESCI + ranking B4 runs | `metrics.json` holds a P-A `validation` comparison of the two on nDCG@10 with `ci95_low`, `ci95_high`, `paired: true`, `n_resamples` ≥ 1,000 and a keep / drop decision | `tests/gates/test_teacher_reports.py::test_ranking_objective_comparison_present` · `gate`, `needs_data`, `slow` |
| E04-REQ-34 | Real imbalance runs | Imbalance table has one row per tested option, plain cross-entropy included, each with validation Macro-F1, Micro-F1 and per-class F1 for E, S, C, I | `tests/gates/test_teacher_reports.py::test_imbalance_table_complete` · `gate`, `needs_data`, `slow` |
| E04-REQ-35 | Fixture deltas vs plain CE on validation Macro-F1: CI (−0.010, 0.030) | Plain cross-entropy kept; the reason cites the CI | `tests/unit/test_teacher_selection.py::test_plain_ce_kept_when_ci_crosses_zero` · `unit` |
| E04-REQ-35 | Fixture CI (0.005, 0.040) for class weighting | Class weighting chosen; the reason cites the CI | `tests/unit/test_teacher_selection.py::test_option_chosen_when_ci_above_zero` · `unit` |
| E04-REQ-36 | Experiment plan [plain CE, focal] with no weighting or sampling results | Plan refused; the error names the missing class-weighting and balanced-sampling results | `tests/unit/test_teacher_selection.py::test_focal_refused_before_weighting_and_sampling` · `unit` |
| E04-REQ-36 | Same plan after both have validation results | Plan accepted | `tests/unit/test_teacher_selection.py::test_focal_allowed_after_weighting_and_sampling` · `unit` |
| E04-REQ-37 | Selection call given metrics keyed by `test_official` | Selection raises; nothing is chosen | `tests/unit/test_teacher_selection.py::test_selection_refuses_non_validation_metrics` · `unit` |
| E04-REQ-37 | Real B4 run records | Every choice field (LR, max length, batch, epochs, checkpoint, imbalance option, λ, `rerank_k`) cites split `validation`; the frozen-test guard log shows 0 openings | `tests/gates/test_teacher_runs.py::test_b4_choices_cite_validation_only` · `gate`, `needs_data`, `slow` |
| E04-REQ-38 | Fixture record with `selection_reason` "validation macro_f1 at step 3000", then an empty reason, then a reason citing `test_official` | First accepted; the other two rejected | `tests/gates/test_teacher_run_record.py::test_selection_reason_names_validation_metric` · `gate` |
| E04-REQ-39 | Fixture validation curve 0.30, 0.35, 0.34, 0.33 with patience 2, metric `macro_f1` | Training stops after the fourth pass; the 0.35 checkpoint is selected | `tests/unit/test_teacher_selection.py::test_early_stop_on_configured_metric` · `unit` |
| E04-REQ-39 | Config early-stop metric `accuracy` | Config error listing `macro_f1` and `ndcg@10` | `tests/unit/test_teacher_config.py::test_unknown_early_stop_metric_rejected` · `unit` |
| E04-REQ-40 | Fixture validation nDCG@10: K 10 → 0.70, 20 → 0.72, 50 → 0.74, 100 → 0.73 | `rerank_k` = 50 selected and recorded with the four values | `tests/unit/test_teacher_selection.py::test_rerank_k_picked_by_validation_ndcg` · `unit` |
| E04-REQ-40 | Sweep config lists K = 30 | Config error: K must be one of 10, 20, 50, 100 | `tests/unit/test_teacher_selection.py::test_rerank_k_outside_sweep_rejected` · `unit` |
| E04-REQ-41 | Two teacher configs with seed sets {13, 42, 7} and {13, 42} | Comparison refused; the error names the seed mismatch | `tests/unit/test_teacher_selection.py::test_compared_configs_need_one_seed_set` · `unit` |
| E04-REQ-42 | Report built from B4 runs with seeds [13] | `limitations[]` holds the single-seed statement; with seeds [13, 42, 7] it does not | `tests/unit/test_teacher_selection.py::test_single_seed_limitation_stated` · `unit` |
| E04-REQ-43 | Real B4, B0, B1 and fused-retrieval per-query outputs on validation | P-A and P-B sections each hold B4 vs B0, B4 vs B1 and B4 vs fused comparisons on nDCG@10, nDCG@20 and MAP with paired 95% CIs; no comparison crosses protocols | `tests/gates/test_teacher_reports.py::test_b4_compared_with_b0_b1_and_fused` · `gate`, `needs_data`, `slow` |
| E04-REQ-44 | Fixture comparison B4 vs fused on validation nDCG@10 with `ci95_low` = −0.004 | Report build fails unless an error analysis by product category and query source bucket is attached | `tests/unit/test_teacher_selection.py::test_shortfall_requires_error_analysis` · `unit` |
| E04-REQ-45 | Real B4 validation run | P-C block holds Macro-F1, Micro-F1, per-class P and R, a 4 × 4 confusion matrix summing to `n_pairs`, and S-vs-not-S Macro / Micro F1; the Amazon 0.23 / 0.62 and 0.44 / 0.76 values appear as test-split references, not as comparable rows | `tests/gates/test_teacher_reports.py::test_b4_p_c_block_complete` · `gate`, `needs_data`, `slow` |
| E04-REQ-46 | Real B4 validation per-query files | Line count equals the validation `n_queries` in the split manifest; each ranked item holds `esci_probs` of length 4 summing to 1 within 1e-6; `system_id` is `B4` | `tests/gates/test_teacher_reports.py::test_b4_per_query_outputs_complete` · `gate`, `needs_data`, `slow` |
| E04-REQ-47 | Real title-only and full-text teacher runs | Two CT-09 manifests with different `serialization_version`, one seed set, and a paired-CI comparison on validation nDCG@10 and Macro-F1 | `tests/gates/test_teacher_reports.py::test_title_only_vs_full_text_ablation` · `gate`, `needs_data`, `slow` |
| E04-REQ-48 | Fixture report input with one run of outcome `negative` | Built report keeps a row for that run with its run-record link | `tests/unit/test_teacher_selection.py::test_negative_result_kept_in_report` · `unit` |
| E04-REQ-49 | Real B4 freeze record | Holds `artifact_id`, a manifest SHA-256 equal to the hash of `MANIFEST.json`, and `selection_reason`; loading by `artifact_id` passes the AD-9 manifest check | `tests/gates/test_teacher_runs.py::test_b4_freeze_record_complete` · `gate`, `needs_data`, `slow` |

Verify: after the owner-approved S3 runs, `uv run pytest -m "gate and needs_data" tests/gates/test_teacher_runs.py tests/gates/test_teacher_reports.py` passes, and the validation report shows B4 against B0, B1 and fused retrieval with paired CIs, the ESCI-only vs ESCI + ranking row, the imbalance table, the P-C block and the title-only vs full-text row, each linked to its run record and per-query file.

## References

- parent — docs/bmad/initiative-substituterank/tickets/epic-multi-task-neural-reranking/epic-multi-task-neural-reranking.md, sections Requirements, OKRs, Notes
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, sections Invariants and decisions (AD-7, AD-8, AD-16, AD-21, AD-22), Structural seed and operations (cost envelope), Test architecture
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, sections CT-09, CT-11, CT-12, CT-13
- plan — docs/plans/TRAINING_PLAN.md, sections 1.3 Class imbalance, 5.2 Losses, 5.4 Training order, 8 Hyperparameter starting points, 8.1 Scale-up ladder
- plan — docs/plans/BENCHMARK_PLAN.md, sections 1 Evaluation protocols, 2 Mandatory baselines, 5 Metrics, 6 Statistical evaluation, 9 Report template
- plan — docs/plans/BUILD_PLAN.md, sections 2 Milestones (S3), 3 Compute plan, 3.1 RunPod guardrails

## Notes

- Unknown: O-13 (RunPod account and key) and O-14 (per-run and project spend caps) must be answered by the owner before the first teacher pod run; E03 owns both questions.
- Waits on epic-neural-retrieval-hard-negatives because: E03 entry 2 ("First RunPod run trains B2 at scale inside the spend guardrails") settles O-13 and O-14 and builds the pod launch, cost-estimate and teardown tooling this story reuses; `after` pins `3.2`.
- Assumption: System ids for the two B4 stages are `B4-esci` (Σwₖpₖ) and `B4` (ESCI + ranking), and fused retrieval is recorded under E03's fused-system id; E02's report builder names them.
- Assumption: When two imbalance options both clear plain cross-entropy, the higher validation Macro-F1 point estimate wins; the owner may override with a dated `Decision:`.
- Assumption: The Amazon P-C references are official-test numbers, so on validation they are shown beside B4, never as a comparable row (BENCHMARK_PLAN.md §7).
- Assumption: Risk high (proposed; the owner decides) — paid compute and the S3 exit gate depend on this story. Extra check beyond the criteria: before the full run, the owner compares the pilot's measured seconds per step and cost with the pre-estimate and stops if the estimate was off by more than the O-14 margin the owner sets.
- Decision (2026-12-22): The pilot comparisons run as one pod job (`configs/jobs/teacher-pilots.yaml`) driven by `substituterank.training.teacher_runs` over `configs/teacher_pilots.yaml`, so they share one bootstrap, GPU type, code revision and seed set (REQ-41). The plan holds 8 runs: a 20-step ESCI + ranking smoke run on the pod, then B4-esci with ce, inverse_frequency, sqrt_inverse_frequency, balanced_sampling and title-only, and ESCI + ranking with λ₂ 0.3 and 1.0. Every run is at pilot scale (2,000 steps, seed 13). The ce rerun is the in-job baseline. It also checks GPU run-to-run noise against the measured pilot (P-A nDCG@10 0.7883).
- Decision (2026-12-22): Each pilot changes one setting against B4-esci (ce, full text), so interactions between the chosen settings are not measured. The report states this limitation.
- Decision (2026-12-22): Focal loss is not in the plan (REQ-36). `teacher_runs` and `train_reranker` refuse a focal run until class-weighting and balanced-sampling runs with validation P-C results exist (`loss.focal_after`). It is added only if S and C F1 stay low after those runs, and the owner decides.
- Decision (2026-12-22): Every teacher run with selection enabled also scores the large_version US validation pairs (139,674) and writes `per_query/P-C-validation.jsonl` with `esci_probs`, so the imbalance and title-only Macro-F1 rows follow the P-C protocol. This costs about 461 s of GPU time per run, estimated from the measured ~303 pairs/s validation pass. The trainer also copies `MANIFEST.json` into the run folder, so the AD-9 manifest returns with the run records without the weights.
- Decision (2026-12-22): The full run and the B4 pool scoring share one pod job (`configs/jobs/teacher-full.yaml`). P-B and the rerank_k sweep {10, 20, 50, 100} come from scoring the stored RRF validation top-100 once (`teacher_report pool`) and applying the serving `rerank` rule for each K. A fixture test shows the result matches the SearchPipeline B4 order exactly. Ties keep the smaller K.
- Decision (2026-12-22): The full run gets a new artifact id `teacher-b4-deberta-v3-base-full` and does not overwrite `teacher-b4-deberta-v3-base-esci`, which E06 still reads. The template `configs/teacher_full.yaml` uses small_version train, 2 epochs, validation every 2,000 steps and early-stop patience 3 on validation nDCG@10. It is refused until every choice (LR, max length, batch, epochs, imbalance, λ, heads, input fields) has a validation-citing `selection_reason`.
- Decision (2026-12-22): Report system ids are assigned when the report is built: `B4-esci[-<imbalance>][-title]`, `B4-rank-l<λ₂>`, and `B4` for the frozen full run. The trainer keeps writing `B4`.
- Decision (2026-12-22): Pod jobs may declare `approved_by`. When it is declared but empty, `runpod launch` refuses and the dry-run prints "approval: missing". Jobs that do not declare it behave as before.
- Decision (2026-12-22): Paired CIs for P-C Macro-F1 use a new whole-query bootstrap over per-query confusion counts (`evaluation/bootstrap.py::paired_f1_bootstrap`), with the same n_resamples (1000) and bootstrap_seed (7) as the ranking CIs.
- Build status (2026-12-22): IMPLEMENTED_UNVERIFIED. Code, configs, the two pod jobs and the tests are written. No pod was launched and nothing was committed. The default test selection passes (557 passed, 1 skipped). Every CI row of the Verification table is implemented. The GPU row skips without CUDA. Of the `gate, needs_data, slow` rows, the three that read the existing pod records pass (cost fields, shutdown and pull-back, key absent). The others skip until the pilot plan, full run, pool and freeze runs exist. `teacher_runs --check` accepts `configs/teacher_pilots.yaml` and refuses `configs/teacher_full.yaml` as intended.
- Build status (2026-12-22): Dry-run pre-estimates use the measured 0.426 s/step from `experiments/20261222-091425-compute-runpod-teacher-pilot-s13`. teacher-pilots (34,600 step-equivalents) costs $0.91 on an RTX A5000 at $0.16/h and $1.07 on an RTX 4000 Ada. teacher-full (36,000) costs $0.93 on an A5000 and $1.10 on an RTX 4000 Ada. Both are under the USD 4 per-run cap. The s/step was measured on an RTX 4000 Ada, so the A5000 figure assumes equal speed.
- Open question (owner): Approve each pod job and its estimate by setting `approved_by`, and choose the GPU (A5000 is cheaper; RTX 4000 Ada is the measured one).
- Open question (owner): Which dense branch the fused baseline uses (B1, B2, or B3 from E03 experiment C), and whether to wait for B1 and B3 before the report. The report needs B0, B1 and RRF validation runs (P-A and P-B).
- Open question (owner): Should the pilot plan be trimmed? Dropping sqrt_inverse_frequency and λ₂ 0.3 saves about $0.23.
- Open question (owner): Is the full-run scale right (small_version, 2 epochs, patience 3)? LR, max length and batch are not swept to save budget, so their `selection_reason` must cite the validation pilot as is. Should any of them be swept?
- Open question (owner): Should `approved_by` be required for all pod jobs, not only these two?
- Open question (owner): Should the serving `rerank_k` in `configs/retrieval.yaml` be set from the sweep? When is the frozen B4 handed to E06, given that `distill.yaml` still points at the pilot artifact?
- Open question (owner): Every B4 result has one seed, 13 (REQ-42 limitation). Should any comparison get more seeds?
- Build status (2026-12-22): MEASURED on validation, seed 13. The full run is `experiments/20261222-151059-compute-runpod-teacher-full-s13` (RTX 3090, USD 0.37 in the ledger). Its config (D-028: 1 epoch, ESCI + ranking heads, λ₂ 1.0, ce, full text) cites the pilot validation results. The pool is `experiments/20261222-162408-eval-b4-pool-validation-s13` and the report is `experiments/20261222-165321-eval-b4-validation-report-s13`, run from the clean main repo with `git_dirty` false. B4 P-A nDCG@10 is 0.8063 (pilot B4-rank-l1.0: 0.795). The rerank_k sweep picks K = 100, which gives P-B nDCG@10 0.4335. Paired deltas, 95% CI, 1000 resamples, bootstrap seed 7: B4 vs RRF is P-A nDCG@10 +0.0816 [0.0742, 0.0899] and P-B nDCG@10 +0.0595 [0.0550, 0.0640]; B4 vs B1 is P-B +0.0882 [0.0832, 0.0933]; B4 vs B0 is P-B +0.1064 [0.1011, 0.1115]. Every B4 comparison row has its CI above zero. Pilot selections: the ranking head is kept (λ₂ 1.0 vs B4-esci: +0.0076 [0.0036, 0.0121]); ce is kept, because inverse_frequency, sqrt_inverse_frequency and balanced_sampling all lower P-C Macro-F1 with CIs below zero; full text is kept (vs title-only, Macro-F1 +0.0374 [0.0301, 0.0450]). Story verify command: `uv run pytest -m "gate and needs_data" tests/gates/test_teacher_runs.py tests/gates/test_teacher_reports.py` gives 11 passed and 1 skipped. The skipped test waits for the owner's `teacher_report freeze` (REQ-49).
- Known limitations (2026-12-22): (1) There was one epoch, and validation nDCG@10 was still rising at the last check, so B4 is not converged. (2) K = 100 is the edge of the {10, 20, 50, 100} grid and also the size of the stored pool, so a larger K was not tested. (3) There is one seed (13). (4) Each pilot changes one setting, so interactions are not measured. (5) All numbers are validation numbers; no test split was opened.
- Open question (owner): Freeze B4 now with `uv run python -m substituterank.evaluation.teacher_report freeze --config configs/b4_eval.yaml --approved-by <owner>`, or wait for B5 (E04 story 4.3)? The E06 cache waits on the frozen E04 teacher chosen between B4 and B5 (E06 story 2 Notes, 2026-12-21).
