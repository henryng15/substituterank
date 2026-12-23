---
id: 3
type: story
title: "Owner picks a calibrated cascade on the Pareto frontier"
parent: epic-efficient-inference
covers: [E06-REQ-46, E06-REQ-47, E06-REQ-48, E06-REQ-49, E06-REQ-50, E06-REQ-51, E06-REQ-52, E06-REQ-53, E06-REQ-54, E06-REQ-55, E06-REQ-56, E06-REQ-57, E06-REQ-58, E06-REQ-59, E06-REQ-60, E06-REQ-61, E06-REQ-62, E06-REQ-63, E06-REQ-64, E06-REQ-65, E06-REQ-66, E06-REQ-67, E06-REQ-68, E06-REQ-69, E06-REQ-70, E06-REQ-71, E06-REQ-72]
okrs: [OKR-8, OKR-10]
invariants: [INV-2, INV-3, INV-17, INV-18, INV-19, INV-21, INV-22]
context: [docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, docs/plans/BENCHMARK_PLAN.md, docs/plans/BUILD_PLAN.md, docs/ARCHITECTURE.md]
after: [2, '5.1']
refined: false
hitl: true
risk: high
---

# Owner picks a calibrated cascade on the Pareto frontier

## Description

The owner fits temperature scaling on validation, runs the threshold-routed student–teacher cascade (B8) with its timeout and fallback paths, and reads the nDCG@10-vs-p95 Pareto plot with the chosen configuration and the S5 exit verdict. A person confirms the verdict, freezes the configuration for S6 and adds the evidence rows.

## Requirements

- **E06-REQ-46 — Temperature fit:** WHEN the owner calibrates a model, the calibrator shall fit one temperature on validation ESCI logits by minimizing negative log-likelihood.
- **E06-REQ-47 — Frozen split in calibration:** IF the calibrator or the threshold selector requests a frozen split, THEN the split loader shall raise before reading labels.
- **E06-REQ-48 (OKR-10) — ECE before and after:** WHEN calibration finishes, the calibration report shall record validation ECE before and after scaling for the student and the teacher.
- **E06-REQ-49 — Reliability data:** WHEN calibration finishes, the calibration report shall write reliability-diagram data with per-bin mean confidence, accuracy and count.
- **E06-REQ-50 (OKR-10) — Calibration negative kept:** IF temperature scaling does not lower validation ECE, THEN the calibration report shall record the outcome as `negative`.
- **E06-REQ-51 — Calibrator manifest:** WHEN a temperature is chosen, the calibrator shall write a `calibrator` CT-09 manifest that holds the temperature.
- **E06-REQ-52 — Uncertainty signals:** WHEN the student reranks a query, the router shall compute ESCI-head entropy, top-1/top-2 margin and student-versus-retrieval-order disagreement.
- **E06-REQ-53 — Route to teacher:** WHEN the configured uncertainty signal is past its threshold, the router shall send the query to the teacher.
- **E06-REQ-54 — Confident path:** WHEN the configured uncertainty signal is not past its threshold, the cascade shall return the calibrated student order.
- **E06-REQ-55 — Budget L required:** IF the latency budget L is absent from the config, THEN the threshold selector shall stop and name OQ-3.
- **E06-REQ-56 — Threshold on validation:** The threshold selector shall choose the signal and threshold with the highest validation nDCG@10 among those with p95 ≤ L.
- **E06-REQ-57 — No threshold meets L:** IF no signal and threshold give p95 ≤ L, THEN the threshold selector shall record `no_config_meets_L` and choose no threshold.
- **E06-REQ-58 — Teacher timeout (FP-1):** IF the teacher misses its deadline, THEN the cascade shall return the student order with `degraded=teacher_timeout`.
- **E06-REQ-59 — Student unavailable (FP-2):** IF the student is unavailable or its serialization version differs, THEN the pipeline shall return the fused order with constraint evaluation and `degraded=no_rerank`.
- **E06-REQ-60 — Teacher manifest mismatch:** IF only the teacher manifest differs, THEN the pipeline shall disable teacher escalation and record that in the startup health state.
- **E06-REQ-61 — Permutation only:** The student reranker and the cascade shall return a permutation of their input candidate pool.
- **E06-REQ-62 (OKR-10) — Cascade report:** WHEN the cascade is evaluated, the cascade report shall record nDCG@10, routed fraction, mean, p95 and p99 latency and wrong-route cost per threshold.
- **E06-REQ-63 (OKR-10) — Risk–coverage curve:** WHEN thresholds are swept, the cascade report shall plot validation nDCG@10 against the fraction of queries the student answers.
- **E06-REQ-64 (OKR-10) — Threshold shortfall:** IF the threshold router misses the OKR-10 Good target on validation, THEN the cascade report shall record the shortfall for the learned-router decision.
- **E06-REQ-65 — Learned router gate:** The cascade shall use a learned router only after a recorded threshold-router shortfall.
- **E06-REQ-66 (OKR-8) — Pareto frontier:** WHEN all configurations are measured, the Pareto report shall plot validation nDCG@10 against p95 and mark the non-dominated points.
- **E06-REQ-67 (OKR-8) — Chosen configuration:** The Pareto report shall mark as chosen the configuration with the highest validation nDCG@10 among those with p95 ≤ L.
- **E06-REQ-68 (OKR-10) — S5 exit verdict:** WHEN the Pareto report is built, the report shall state whether the chosen configuration beats teacher-only inference, with each criterion's value.
- **E06-REQ-69 — Frozen configuration:** WHEN the owner freezes the chosen configuration, the selector shall write a cascade config with artifact IDs, threshold, temperature, rerank K and SHA-256.
- **E06-REQ-70 (OKR-8) — Final efficiency table:** WHEN the frozen configuration reaches S6, the latency harness shall replay the trace on it and write the final P-F table.
- **E06-REQ-71 — No generative LLM:** The cascade path shall load no generative LLM.
- **E06-REQ-72 — Milestone evidence:** WHEN S5 exits, the owner shall add measured rows with command, config, seed, split hash, hardware and raw path to the evidence register.

## Invariants & Boundaries

- Binding invariants: `INV-2` (validation-only selection), `INV-3` (test opened once), `INV-17` (reranker reorders only), `INV-18` (teacher timeout), `INV-19` (reranker unavailable), `INV-21` (no online LLM), `INV-22` (protocol-labelled numbers)
- Must not change: the CT-15 response shape and the `/search` API (E07); the evaluator's ownership of constraint `state` (AD-3).

## Verification

Fixture logits, stub student and teacher, and fixture configuration points live in `tests/fixtures/`; every expected value is hand-computed. ECE is top-label with 10 equal-width bins (epic Assumption).

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E06-REQ-46 | Fixture validation logits; split access recorded | One temperature T > 0; NLL at T ≤ NLL at T = 1; only `validation` was read | `tests/unit/test_calibration.py::test_temperature_fit_on_validation` · `unit` |
| E06-REQ-47 | Calibrator or threshold selector calls the loader with `split="test"` | Loader raises before any label is read | `tests/gates/test_frozen_guard_cascade.py::test_calibration_frozen_split_raises` · `gate` |
| E06-REQ-48 | Confidences `[0.9, 0.9, 0.6, 0.6]`, correct `[1, 0, 1, 1]` | ECE before = 0.40; report holds before and after for `student` and `teacher` | `tests/unit/test_calibration.py::test_ece_hand_value` · `unit` |
| E06-REQ-49 | Same fixture | Bin 0.9–1.0: confidence 0.9, accuracy 0.5, count 2; bin 0.6–0.7: 0.6, 1.0, 2 | `tests/unit/test_calibration.py::test_reliability_bins` · `unit` |
| E06-REQ-50 | Fixture where ECE after ≥ ECE before | Outcome `negative`; the row is kept in the report | `tests/unit/test_calibration.py::test_negative_outcome_kept` · `unit` |
| E06-REQ-51 | Chosen T = 1.5 | CT-09 manifest role `calibrator` with `temperature: 1.5` | `tests/unit/test_calibration.py::test_calibrator_manifest` · `unit` |
| E06-REQ-52 | Top-10 pair distributions all uniform `[0.25]×4`; scores `[0.9, 0.7, 0.1]`; orders `[a, b, c]` vs `[c, b, a]` | Entropy = ln 4 ≈ 1.386; margin = 0.2; disagreement = 1.0 | `tests/unit/test_router_signals.py::test_signal_hand_values` · `unit` |
| E06-REQ-53 | Entropy 1.386, threshold 1.0 | `routed_to_teacher=true`; teacher order returned | `tests/integration/test_cascade.py::test_uncertain_query_routes_to_teacher` · `integration` |
| E06-REQ-54 | Pair distribution `[0.97, 0.01, 0.01, 0.01]` (entropy ≈ 0.168), threshold 1.0 | `routed_to_teacher=false`; calibrated student order returned; teacher stub called 0 times | `tests/integration/test_cascade.py::test_confident_query_stays_on_student` · `integration` |
| E06-REQ-55 | Config without `latency_budget_ms` | Selector stops; message names `OQ-3` | `tests/unit/test_threshold_selector.py::test_missing_budget_names_oq3` · `unit` |
| E06-REQ-56 | Candidates t1 (0.50, 150 ms), t2 (0.55, 210 ms), t3 (0.48, 120 ms); L = 200 ms | Selector picks t1 | `tests/unit/test_threshold_selector.py::test_best_ndcg_within_budget` · `unit` |
| E06-REQ-57 | Same candidates; L = 100 ms | Record `no_config_meets_L`; no threshold chosen | `tests/unit/test_threshold_selector.py::test_no_config_meets_budget` · `unit` |
| E06-REQ-58 | Routed query; teacher stub sleeps past its deadline | Student order returned; `degraded=["teacher_timeout"]` | `tests/integration/test_degraded_paths.py::test_teacher_timeout_returns_student_order` · `integration` |
| E06-REQ-59 | Student artifact missing, or student `serialization_version` v2 vs index v1 | Fused order with constraint evaluation; `degraded=["no_rerank"]` | `tests/integration/test_degraded_paths.py::test_student_unavailable_no_rerank` · `integration` |
| E06-REQ-60 | Only the teacher manifest differs | Startup health state shows teacher escalation disabled; teacher stub called 0 times on an uncertain query | `tests/integration/test_degraded_paths.py::test_teacher_manifest_mismatch_disables_escalation` · `integration` |
| E06-REQ-61 | Input pool `[p1, p2, p3, p4, p5]` on routed and unrouted queries | Output has 5 IDs, the same set, no duplicates | `tests/integration/test_cascade.py::test_cascade_returns_permutation` · `integration` |
| E06-REQ-62 | Student-answered gaps teacher − student `[0.1, −0.05]`; 2 routed queries, teacher better on 1 | Wrong-route cost: missed gain 0.05, wasted-route fraction 0.5; row also has nDCG@10, routed fraction, mean, p95, p99 | `tests/unit/test_cascade_report.py::test_cascade_row_and_wrong_route_cost` · `unit` |
| E06-REQ-63 | 3 thresholds with routed fractions 0.1, 0.3, 0.6 | 3 curve points at coverage 0.9, 0.7, 0.4 with their nDCG@10 | `tests/unit/test_cascade_report.py::test_risk_coverage_points` · `unit` |
| E06-REQ-64 | Fixture Good-target config; best threshold row misses it | Report records `threshold_shortfall` with the gap | `tests/unit/test_cascade_report.py::test_shortfall_recorded` · `unit` |
| E06-REQ-65 | Learned-router config with no recorded shortfall | Cascade refuses to load the learned router | `tests/gates/test_router_gate.py::test_learned_router_needs_shortfall` · `gate` |
| E06-REQ-66 | Points A (0.50, 150 ms), B (0.55, 210 ms), C (0.48, 180 ms) | A and B marked non-dominated; C dominated | `tests/unit/test_pareto.py::test_non_dominated_points` · `unit` |
| E06-REQ-67 | Same points; L = 200 ms | A marked chosen | `tests/unit/test_pareto.py::test_chosen_within_budget` · `unit` |
| E06-REQ-68 | Chosen p95 150 ms, L 200 ms, teacher-only p95 400 ms, retention 0.90, fixture threshold 0.85; and threshold absent | Verdict `beats_teacher_only=true` listing all four values; with no threshold the retention criterion reads `threshold_unset` | `tests/unit/test_pareto.py::test_s5_verdict_lists_criteria` · `unit` |
| E06-REQ-69 | Freeze the chosen fixture configuration | Config holds artifact IDs, threshold, temperature, `rerank_k`; recomputed SHA-256 equals the stored one | `tests/unit/test_freeze.py::test_frozen_cascade_config_hash` · `unit` |
| E06-REQ-70 | S6 replay on the frozen config on the serving machine | Final P-F table; every CT-18 row's `config_sha256` equals the frozen SHA-256 | `tests/bench/test_pf_final.py::test_final_table_on_frozen_config` · `bench` + `needs_data` |
| E06-REQ-71 | Cascade construction with all modules loaded | No generative LLM class or checkpoint is loaded (module scan) | `tests/integration/test_cascade.py::test_no_generative_llm_loaded` · `integration` |
| E06-REQ-72 | S5 exit | Evidence register has one row per reported number with command, config, seed, split hash, hardware and raw path | Owner review of the evidence register (manual) |

Verify: With a forced teacher timeout the fixture pipeline returns the student order with `degraded=["teacher_timeout"]`; on validation the owner reads one chosen configuration with p95 ≤ L, the beats-teacher-only verdict with each criterion's value, and the frozen config's SHA-256.

## References

- parent — docs/bmad/initiative-substituterank/tickets/epic-efficient-inference/epic-efficient-inference.md, sections Requirements, Notes
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, sections Failure and degradation paths, Test architecture
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, sections CT-09, CT-14, CT-18
- plan — docs/plans/BENCHMARK_PLAN.md, sections 3 Quality–latency optimization, 4 Adaptive reranking, 8 Experimental success criteria

## Notes

- Open question: OQ-3 — L stays open; the threshold selector stops while it is unset (E06-REQ-55).
- Open question: OQ-1 — this story is the unit a cascade deferral would cut.
- Open question: The beats-teacher-only reading, the teacher-disabled `degraded` code and the calibrated `confidence` event stay open (epic Notes).
- Assumption: The fixture threshold 0.85 and Good target are test values, not product thresholds (OQ-2 open).
- Risk: high — this story fixes the configuration S6 opens the test with. Extra check: the owner reruns the selector from the stored validation traces and gets the same chosen configuration and SHA-256.
- Decision (2026-12-22): Design check before code. This is the smallest design that meets CT-09, CT-14, CT-15 and CT-18 and forks nothing. (1) Calibration: `training/calibrate.py` fits one temperature per model (student and teacher) by NLL on validation, using golden-section search on 1/T, where NLL is convex. It reads the validation P-A per-query files that the B7 distill run and the B4 run already write. Their `esci_probs` give the logits up to a constant (log p), so no model runs. ECE and the reliability bins reuse `evaluation/calibration.py`, with the bin count from `configs/evaluation.yaml`. Each model gets a CT-09 `calibrator` manifest, `models/calibrator-<artifact_id>/`. (2) Router: `ranking/router.py`, the package named in the spine module map, holds three pure signals (entropy, margin, disagreement), the threshold rule and the learned-router gate. (3) Cascade: system `B8` in the same `SearchPipeline`. `rerank_cascade` scores the top K once with the student's raw logits (`TeacherScorer.esci_logits`) at the calibrator's T, orders by Σ wₖ·softmax(z/T)ₖ and returns the signals. A routed query then goes through the existing `_rerank` with the teacher deadline, so FP-1 and FP-2 reuse the deadline and failure path. `SearchResponse` is unchanged (CT-15). Routing shows as the `rerank_teacher` timing, which the P-F harness already reads as `routed_to_teacher`. (4) Sweep (`evaluation/cascade_report.py sweep`): runs the student once per validation query on the stored RRF pools through `rerank_cascade` (AD-2). The teacher reranks the same top K, so a routed query serves the stored B4 pool-run list. Every threshold is then post-processing. (5) Latency is measured, never derived. The sweep writes `pf_cascade.yaml`, a P-F config with teacher-only (reference), student-only and one variant per threshold, each with quality linked back to the sweep. The story 1 harness replays it unchanged, with one new `mean_ms` summary key. (6) `select` (no model) joins that one P-F report, so all points share one trace and one hardware record. It produces the cascade report, the threshold choice, the Pareto flags, the S5 verdict, the retention paired-bootstrap CI and any shortfall. (7) `freeze` writes the chosen variant's resolved pipeline config plus a `frozen` block (artifact IDs, signal, threshold, temperature, rerank_k, quality link) and `config_sha256`. The pf.yaml `final` experiment replays it unchanged and stamps every CT-18 row with that hash (E06-REQ-70).
- Decision (2026-12-22): ECE bins stay (lower, upper], as E02-REQ-26 fixes and tests them. Under that convention the Verification row for E06-REQ-49 reads bins (0.8, 0.9] and (0.5, 0.6], not "0.9–1.0" and "0.6–0.7". The confidence, accuracy and count of each bin are the same. Bin assignment now rounds values and edges to 9 decimals: a float-noise 0.8999999999999999 from softmax otherwise split one bin in two (ECE 0.5 instead of 0.4). The E02 tests still pass.
- Decision (2026-12-22): The logits are log of the stored `esci_probs`, which are rounded to 6 decimals, with a floor of 1e-7. Only tail probabilities below 5e-7 are distorted. At serving time the cascade applies T to the raw logits.
- Decision (2026-12-22): The threshold grid uses validation quantiles of each signal at target routed fractions `sweep.routed_fractions` [0.1, 0.2, 0.3, 0.5]. Labels are `<signal>-r<percent>`, so dotted quality keys stay valid. Entropy and disagreement route above the threshold, margin below it. The actual routed fraction is reported.
- Decision (2026-12-22): The student-only Pareto point is B8 with no teacher, which is the calibrated student order. B7 is not used because its order is uncalibrated. Teacher-only is B4 at the B4 pool run's K. Both are replayed in the same P-F run as the thresholds.
- Decision (2026-12-22): Cascade failure paths. A teacher that fails, not only one that times out, also serves the student order with `teacher_timeout`, because CT-15's code set is closed. As with the existing FP-2 rerank deadline, the deadline is checked after the teacher call returns. A slow teacher is not pre-empted, so a timed-out request still waits for it (limitation). If the teacher is refused at startup, `health["cascade"]["teacher_escalation"]` reads `disabled` with the refused field, and responses carry no `degraded` code (the code is still an open epic question). `health["degraded"]` still lists `no_rerank` because a reranker was refused (existing system-agnostic rule, kept for backward compatibility). A calibrator whose `calibrates` differs from the loaded student stops startup.
- Decision (2026-12-22): B8 runs `extract`, `verify` and `rank_and_explain` when the pipeline has the constraint stage (FP-2 test: fused order with constraint evaluation). `from_config` builds no constraint stage (E05/E07 wiring), so S5 validation B8 numbers are unconstrained, like the B4 pool numbers they are compared with.
- Decision (2026-12-22): S5 verdict as the epic Assumption states it: p95 ≤ L, p95 below the teacher-only p95 on the same trace, and retention (chosen ÷ teacher-only validation nDCG@10) ≥ `okr9.retention_threshold` (0.95, TARGET_ONLY, as in configs/distill.yaml). `beats_teacher_only` is `true`, `false` or `threshold_unset`. The threshold shortfall (E06-REQ-64) is the set of S5 criteria that the best threshold row misses, each with its gap, or `no_config_meets_L`. A learned router is refused both without a shortfall and with one (parked, SC-9).
- Decision (2026-12-22): No plotting dependency is added. "Plot" means plot data (Pareto points with `non_dominated` and `chosen` flags, risk–coverage points per signal) in `metrics.json`, plus Markdown tables in `cascade_report.md`. Fixtures follow repository practice in `tests/cascade_fixture.py`, not `tests/fixtures/`. The frozen-split gate uses the real frozen split names (`test_official`, `test_unseen_product`, `challenge`).
- Build status: 2026-12-22 — IMPLEMENTED_UNVERIFIED. Every CI row of the Verification table is implemented and passes. One extra fixture chain test, `tests/integration/test_cascade_sweep.py`, covers sweep → P-F rows → select, the AD-2 check that the sweep reproduces the B8 pipeline order, and the refusals while the student, the calibrator or L is missing. The default selection passes: `OMP_NUM_THREADS=4 uv run pytest -q -m "not needs_data and not slow and not gpu and not bench" -p no:cacheprovider` → 671 passed (645 before). E06-REQ-70 `tests/bench/test_pf_final.py` skips cleanly until `configs/cascade.frozen.yaml` exists. Nothing has been run on real data. B7 is not trained, the final B4 is training on a pod, and latency waits for a quiet serving machine (AD-22). No pod is needed.
- Build status: 2026-12-22 — Run order once B7 and the frozen B4 exist (validation only): (1) set `calibration.<model>.per_query_validation` in configs/cascade.yaml, then `uv run python -m substituterank.training.calibrate --config configs/cascade.yaml`; (2) set `sweep.rrf_run` and `sweep.b4_run`, then `uv run python -m substituterank.evaluation.cascade_report sweep --config configs/cascade.yaml` (CPU, the student over validation × K pairs); (3) on the quiet serving machine, `uv run python -m benchmarks.pf run --config experiments/<sweep run>/pf_cascade.yaml --experiment cascade`; (4) set `cascade.latency_budget_ms` (OQ-3), then `uv run python -m substituterank.evaluation.cascade_report select --config configs/cascade.yaml --pf-report experiments/<P-F report run>`; (5) the owner reads `cascade_report.md` and the verdict, then `uv run python -m substituterank.evaluation.cascade_report freeze --config configs/cascade.yaml --select-run experiments/<select run> --approved-by <owner>`; (6) S6: `uv run pytest -m bench tests/bench/test_pf_final.py -p no:cacheprovider -s`; (7) the owner adds the evidence rows (E06-REQ-72). The Risk's extra check is to rerun step 4 on the same inputs and compare the chosen label, then step 5 into a scratch `freeze.output` and compare the SHA-256.
- Owner question (2026-12-22): L for p95 (OQ-3). `select` stops until `cascade.latency_budget_ms` is set.
- Owner question (2026-12-22): The S5 retention threshold (OQ-2; 0.95 placeholder). Does the epic Assumption's reading of "beats teacher-only" hold?
- Owner question (2026-12-22): When temperature scaling is `negative` for the student, should the cascade serve the fitted T (as built, recorded in the calibrator manifest) or T = 1?
- Owner question (2026-12-22): Replay budget. 3 signals × 4 routed fractions plus 2 references give 14 P-F variants × 300 queries on the CPU, and the teacher variants are the slow ones. Keep the grid, or cut it (for example, entropy only)?
- Owner question (2026-12-22): The served teacher deadline for FP-1 (`cascade.teacher_deadline_ms`, null = no deadline while measuring). Should a rendered plot (matplotlib as a dev dependency) be added, or are tables enough?
- Owner question (2026-12-22): Commit approval. The work sits uncommitted in a worktree branch.
- Build status (2026-12-23, D-035): MEASURED, step 1, calibration on validation P-A (42,452 pairs per model), run `20261223-215351-calibrate-temperature-validation-s13`, clean. Student B7 (`student_ce-b7-minilm-l12-esci`): T = 1.125, ECE 0.0497 → 0.0234, NLL 0.9932 → 0.9898, `improved`. Teacher B4 (`teacher-b4-deberta-v3-base-full`): T = 1.155, ECE 0.0461 → 0.0119, NLL 0.8732 → 0.8675, `improved`. Both T > 1: both models were overconfident. The negative-T owner question does not arise. Step 2, the sweep, runs next on the B0 + B3 fused pool (`20261222-220501-eval-rrf-b3-validation-s13`) against the frozen B4 pool run (`20261223-004014-eval-b4-pool-validation-s13`, rerank_k 50).
- Decision (2026-12-23, D-036, owner): L = 2,000 ms p95 (was 200 ms, D-019; no reranked system meets 200 ms on the serving CPU). The replay keeps the full grid of 20 variants. This answers the OQ-3 and replay-budget owner questions above.
