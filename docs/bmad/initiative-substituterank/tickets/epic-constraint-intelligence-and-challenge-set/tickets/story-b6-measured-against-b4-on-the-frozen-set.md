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
