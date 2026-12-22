---
id: 5
type: story
title: "B6 measured against B4 on the frozen set"
parent: epic-constraint-intelligence-and-challenge-set
covers: [E05-REQ-84, E05-REQ-85, E05-REQ-86]
okrs: [OKR-5, OKR-7]
invariants: [INV-2, INV-3, INV-12, INV-14, INV-22]
context: [docs/plans/BENCHMARK_PLAN.md, docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md]
after: [3, 4, '4.3']
refined: false
hitl: false
risk: medium
---

# B6 measured against B4 on the frozen set

## Description

B6 (E04's B5 from 4.3 plus deterministic verification with story 4's selected extractor) is compared with B4 on story 3's frozen S4 challenge version and on validation with paired-bootstrap CIs, and the evaluator-alone vs evaluator-plus-Head-2 ablation is reported (S4 exit). The report builder, counter-metric and provenance rules are story 2's; E02 2.4 later reads this story's frozen B6 for the final tables.

## Requirements

- **E05-REQ-84 (OKR-5) — S4 exit reading:** WHEN B4 and B6 run on the frozen S4 version, the P-D report shall record violation-rate and false-eligibility deltas with paired-bootstrap 95% CIs.
- **E05-REQ-85 (OKR-7) — Suitable@10 delta:** WHEN B4 and B6 run on validation, the evaluation shall report the Suitable@10 delta with a paired-bootstrap 95% CI.
- **E05-REQ-86 (OKR-5) — Head 2 ablation:** WHEN B5's constraint head exists, the P-D report shall compare the evaluator alone with the evaluator plus Head 2.

## Invariants & Boundaries

- Binding invariants: `INV-2` (the Suitable@10 delta is read on validation), `INV-3` (no official or unseen-product test is opened), `INV-12` (Head 2 never changes an evaluator `state`), `INV-14` (B6 ranks Unknown below all-Satisfied), `INV-22` (every number passes story 2's provenance check, E05-REQ-56).
- Must not change: story 2's report rules (E05-REQ-55, E05-REQ-56, E05-REQ-58 apply to every number here); story 3's frozen S4 files; E04's B5 checkpoint.
- Must not do: the final B0–B8 test tables (E02 2.4).

## Verification

Fixture inputs: hand-made per-query outputs for B4, B6 and B6 + Head 2 over story 2's seven-item challenge fixture frozen as an S4 version, and over the `esci_tiny` validation queries; E02's paired bootstrap with a fixed seed of 13 and its known-input expected CI from E02 2.1. Real rows read the frozen S4 version and E04's B5 after the owner approves the runs.

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E05-REQ-84 (OKR-5) | Fixture B4 and B6 outputs on the frozen S4 fixture; then the same on an unfrozen version; then the real frozen S4 version | Fixture: violation-rate delta and false-eligibility delta, each with a 95% CI from the paired bootstrap and the S4 freeze hash; unfrozen version: the report build fails naming the version; real: values as measured | `tests/gates/test_pd_report.py::test_s4_exit_deltas_with_ci [gate]`; real reading: manual P-D run (owner-approved) |
| E05-REQ-85 (OKR-7) | Fixture B4 and B6 validation outputs; then a request on `test_official` | Suitable@10 delta with a 95% paired-bootstrap CI; the `test_official` request raises `FrozenSplitError` | `tests/gates/test_pd_report.py::test_suitable_delta_on_validation [gate]` |
| E05-REQ-86 (OKR-5) | Fixture B5 with a constraint head; then a B5 manifest with no constraint head | With head: rows for evaluator alone and evaluator + Head 2 side by side; without: no ablation rows, and the report states the head is absent | `tests/gates/test_pd_report.py::test_head2_ablation_rows [gate]` |
| INV-12 | Evaluator alone and evaluator + Head 2 on the same fixture candidates | Every `state` is equal between the two runs; Head 2 output appears only in `neural_constraint_probs` | `tests/integration/test_pipeline_constraints.py::test_head2_never_changes_state [integration, fixture]` |
| INV-14 | B6 fixture per-query file | In every query, each eligible product with an Unknown ranks below every all-Satisfied product | `tests/integration/test_pipeline_constraints.py::test_b6_unknown_below_satisfied [integration, fixture]` |
| INV-3 | The S4 exit evaluation on the fixture | The opening ledger stays empty | `tests/gates/test_frozen_guard.py::test_s4_exit_reads_no_frozen_test [gate]` |

Verify: after the owner-approved runs, the P-D report shows B6 vs B4 violation-rate and false-eligibility deltas with paired-bootstrap 95% CIs on the frozen S4 version, the Suitable@10 delta on validation with its CI, and the Head 2 ablation rows, each passing story 2's provenance check.

## References

- parent — docs/bmad/initiative-substituterank/tickets/epic-constraint-intelligence-and-challenge-set/epic-constraint-intelligence-and-challenge-set.md, section Requirements
- plan — docs/plans/BENCHMARK_PLAN.md, sections 5.4, 6, 9
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md (CT-08, CT-12, CT-13)

## Notes

- Open question: E04 ↔ E05 ordering — this story waits on E04 4.3 (B5), which waits on story 3's training set (initiative Notes).
- Decision: 2026-12-21 — E05-REQ-55, E05-REQ-56 and E05-REQ-58 are covered once, by story 2, which builds those report rules; this story's numbers pass through them (epic Notes).
- Assumption: "the report states the head is absent" is the observable form of E05-REQ-86's WHEN condition not holding; no extra status code is added.
- Decision (2026-12-22): No new module. `evaluation/b6_report.py` takes the constrained system from the config's `system` key (default `B6-rules`, so story 2 is unchanged), and `configs/b6.yaml` sets `system: B6`. The `run` and `report` commands, the CT-12 files, `check_pd_row`, the counter-metrics and the shortfall rule are story 2's. Two side effects on story 2: its run folders are now named `b6-rules-<split>-<policy>`, and every run also stores `deltas` against B4.
- Decision (2026-12-22): B6 is an evaluation system id. Its per-query lines say `system_id: B6`. The pipeline runs B6 on the `B6-rules` path with the B5 teacher loaded in `rerank_teacher` (`PIPELINE_SYSTEM`), so `SearchRequest`, CT-15 and the OpenAPI snapshot stay unchanged. Serving B6 (loading B5 and the extractor selection in `from_config`) is E07 work. Reason: B6 differs from B6-rules only in which teacher is loaded and which query extractor is used.
- Decision (2026-12-22): Validation (INV-2). B6 replays a stored B5 P-B pool (`b6_pool_run`: E04's `teacher_report pool` run of the frozen B5) with its stored scores, the same way story 2 replays B4. The run refuses when the two pool runs differ in split manifest, RRF run (`rrf_run_id`) or query set. B4's Suitable@10 is judged with B6's stage (the same parse and evaluator states for both systems; SC-E05-1). Challenge: the B4 teacher (`teacher`) scores the B4 lines, and the B5 teacher (`b6_teacher`, `load_scorer(section=...)`) scores the B6 lines.
- Decision (2026-12-22): B6's query extractor is chosen by story 4's `select_extractor`, using `validation_micro_f1.query` from the `extraction_eval compare` run (`extractor_compare_run`). The rules are the fallback, and the selection goes into the run record (`extractor_selection`). The run refuses when the compare run is not set (see the owner question below).
- Decision (2026-12-22): The deltas are computed in each run, because one run holds both systems, and the report copies them into rows that pass `check_pd_row` (INV-22). The validation row's provenance check leaves out `challenge_freeze_sha256`. Validation: `paired_bootstrap` over queries on Suitable@10 (B6 − B4), using the queries where both values are defined. P-D: the new `bootstrap.paired_ratio_bootstrap`, which resamples whole items and recomputes the pooled rates (violation rate over shown top-K results; false eligibility over shown eligible results). The delta is therefore exactly the difference between the two rates in the table. It uses the same draws as `paired_bootstrap`, and with one result per item it reproduces E02 2.1's known-input CI (`tests/unit/test_bootstrap.py::test_paired_ratio_bootstrap_known_inputs`). The bootstrap settings come from `configs/evaluation.yaml` (`n_resamples`, `bootstrap_seed`), as in every E02 and E04 report. The "seed of 13" in the Verification text is read as the run seed.
- Decision (2026-12-22): The S4 version is named by `s4_version` in `configs/b6.yaml`. `report` raises a `ReportError` that names the version when the challenge run's version is not `s4_version`, or when that version's FREEZE.json is missing or its hashes changed (`check_s4`). The fixture S4 version is the seven-item fixture frozen as `v1` with base `v0`.
- Decision (2026-12-22): Head 2 (D-027 stays open, no rule is invented). B6's challenge lines get pair-level `neural_constraint_probs` on every ranked and excluded candidate, through E04's `with_head2` inside `run_lines`. This is the evaluation side only: `inference/pipeline.py` does not place Head 2, because that placement is part of D-027. Whether Head 2 is present comes from the B5 manifest's `heads`. Validation runs attach no Head 2, because REQ-86 is a P-D reading. The report's `head2_ablation` shows the "evaluator alone" row (the B6 P-D figures with counter-metrics and provenance) beside an "evaluator + Head 2" row whose metrics are null, with `status: pending`, the reason D-027 / E04-REQ-63, and `n_with_head2_probs`. The report's `pending` list also names that row. Without a constraint head, `rows` is `[]` and a `statement` says the head is absent.
- Build status (2026-12-22): IMPLEMENTED_UNVERIFIED. Every CI row of the Verification table is built and fixture-tested: `tests/gates/test_pd_report.py::test_s4_exit_deltas_with_ci`, `::test_suitable_delta_on_validation`, `::test_head2_ablation_rows`; `tests/integration/test_pipeline_constraints.py::test_head2_never_changes_state`, `::test_b6_unknown_below_satisfied`; `tests/gates/test_frozen_guard.py::test_s4_exit_reads_no_frozen_test`; plus `tests/unit/test_bootstrap.py::test_paired_ratio_bootstrap_known_inputs`. The default selection passed on 2026-12-22 (746 passed, 1 skipped, 1 xfailed). Nothing ran on real data, because none of the inputs exist yet: the challenge set is not frozen (owner review pending), and neither is the S4 version; B5 is not trained or frozen; no B5 pool run exists; no extractor compare run exists. The real S4 reading (REQ-84 "real") waits for the owner-approved runs below. No pod was launched and nothing was downloaded.
- Run order once the inputs exist (each run needs the owner's approval, INV-24): (1) Story 2's S3 challenge runs on `v0` must come **before** the S4 freeze, because `run --split challenge` reads the single CT-04 pointer and the S4 freeze moves that pointer to the new version. (2) The owner freezes the S4 version (`constraints.freeze freeze --version v1 --base data/challenge_sets/v0/FREEZE.json --target 500-1000 ...`) and sets `s4_version: v1`. (3) E04 4.3: B5 is trained and frozen (`teacher_report freeze --system B5`); set `b6_teacher.artifact_dir`. (4) E04 `teacher_report pool` with the frozen B5 artifact on the same `pool.rrf_run` as B4 (a pod run, needs approval); set `b6_pool_run`, and set `b4_pool_run` to the B4 pool run. (5) Story 4's `extraction_eval compare`; set `extractor_compare_run`. (6) `uv run python -m substituterank.evaluation.b6_report run --config configs/b6.yaml --split validation`. (7) `uv run python -m substituterank.evaluation.b6_report run --config configs/b6.yaml --split challenge`. (8) Set `runs.validation.filter` and `runs.challenge.filter` (and `demote` if wanted), then run `uv run python -m substituterank.evaluation.b6_report report --config configs/b6.yaml`.
- Hand-off (2026-12-22) to E02 2.4 (not changed here): B6 for the final tables is `SearchPipeline(teacher=<frozen B5 TeacherScorer>, constraints=ConstraintStage(rows, **b6_report.stage_options(cfg)))` with request `system="B6-rules"` and the lines labelled `B6`. `b6_report` itself refuses every test split (INV-3). Hand-off to E04 (not changed here): `teacher_report pool` names its run `b4-pool-validation` and labels its lines `B4` whichever teacher it loads. B6's replay ignores the label, but a B5 pool run would read more clearly with its own name.
- Owner question (2026-12-22): REQ-63 / D-027. Choose how the evaluator and Head 2 combine without changing `state` (for example, demote or flag eligible candidates with an Unknown whose P(violated) ≥ τ, with τ chosen on validation). Until then the evaluator + Head 2 row stays `pending`. Once a rule is chosen, only CPU report work remains: the Head 2 probabilities are already in the B6 challenge lines.
- Owner question (2026-12-22): Should B6 refuse to run without an extractor compare run (built), or run with the rules and record "no compare run" as the reason? Recommendation: refuse, because B6 is defined as using story 4's selected extractor. If the owner drops the neural extractor, allow the rules with a dated Decision.
- Owner question (2026-12-22): Bootstrap seed. The Verification text says seed 13, and the build uses `configs/evaluation.yaml` `bootstrap_seed` (7), like every other paired CI. Recommendation: keep 7 for comparability across reports.
- Owner question (2026-12-22): Approve the B5 validation pool run (a pod run, about the cost of the B4 pool run). Without it, B6 has no validation Suitable@10 (REQ-85).
