---
id: 4
type: story
title: "Frozen tests open once for the final B0-B8 tables"
parent: epic-evaluation-harness-and-baselines
covers: [E02-REQ-103, E02-REQ-104, E02-REQ-105, E02-REQ-106, E02-REQ-107, E02-REQ-108, E02-REQ-109, E02-REQ-110, E02-REQ-111, E02-REQ-112, E02-REQ-113, E02-REQ-114, E02-REQ-115, E02-REQ-116, E02-REQ-117, E02-REQ-118, E02-REQ-119, E02-REQ-120, E02-REQ-121]
okrs: [OKR-1, OKR-3, OKR-4, OKR-7, OKR-11]
invariants: [INV-2, INV-3, INV-4, INV-10, INV-22, INV-24]
context: [docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, docs/plans/BENCHMARK_PLAN.md, docs/plans/BUILD_PLAN.md]
after: [3]
refined: false
hitl: true
risk: high
---

# Frozen tests open once for the final B0-B8 tables

## Description

In S6 the owner freezes the final configuration of every system (B0 … B8, B-A0, B6-rules and the A/B/C experiments), the opening command checks artifacts and E01's leakage tests, and the owner opens `test_official` and `test_unseen_product` once (INV-3, PRD A-4). The evaluator writes the final per-protocol B0–B8 tables with paired CIs, the P-E rows beside the official ones, the P-C table beside Amazon's references, B-A0 beside 0.83, the ablation and sensitivity tables and every per-query file. E07 entry 2 checks and presents these tables; it does not rerun the opening (SC-E07-1). Person steps: the owner freezes the configuration, runs the single opening and approves the proposed evidence rows. This story also waits on E03 entries 4 and 5, E04 entry 3, E05 entry 5 and E06 entry 3 (see the epic Notes).

## Requirements

### Freeze and pre-flight

- **E02-REQ-103 — Freeze record:** WHEN the owner freezes the final configuration, the freeze command shall record each system's config SHA-256, artifact IDs, index IDs and split manifest hash.
- **E02-REQ-104 — Artifact pre-flight:** IF a system in the freeze record lacks an artifact or manifest, THEN the opening command shall stop before loading test labels, naming the system.
- **E02-REQ-105 — Leakage pre-flight (INV-4):** IF E01's leakage tests have not passed on the frozen split manifest, THEN the opening command shall stop before loading test labels.

### The single opening

- **E02-REQ-106 — Owner opening (INV-3):** WHEN the owner runs the opening command with the frozen-evaluation flag, the evaluator shall evaluate every frozen system on both test splits.
- **E02-REQ-107 — Protocols at opening:** The opening command shall run P-A, P-B and P-C on `test_official`, P-E on `test_unseen_product` and P-D on the frozen challenge version.

### Final tables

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

### Links and evidence

- **E02-REQ-120 (OKR-11) — Every number linked (INV-22):** IF a final-table number has no CT-11 run record or CT-12 file, THEN the table build shall fail, naming the number.
- **E02-REQ-121 — Final evidence rows:** WHEN the final tables pass the link check, the evaluation shall propose evidence rows for owner approval without moving any evidence label.

## Invariants & Boundaries

- Binding invariants: `INV-2` (sensitivity and every choice from validation; test numbers choose nothing, E02-REQ-116), `INV-3` (one owner opening under one frozen hash, enforced by story 1's guard, E02-REQ-106), `INV-4` (opening refused unless the leakage tests passed, E02-REQ-105), `INV-10` (the challenge set is read by P-D evaluation only, E02-REQ-107), `INV-22` (every final number linked, E02-REQ-120), `INV-24` (the owner runs the opening and approves evidence, E02-REQ-106, E02-REQ-121).
- Must not change: any frozen config, checkpoint, index, threshold or violation policy after the freeze record; the validation reports of E03 … E06 that the ablation and sensitivity rows cite.
- Must not do: write the technical report prose, model card or data card (E07 entry 2); run P-F latency or the Pareto plot (E06); retune anything on test numbers.

## Verification

Fixture `tests/fixtures/final_tiny/`: a freeze record for systems B0, B1, B4, B8 and B-A0 with fixture manifests; E01's `esci_tiny` frozen split (`test_official` [5, 6], `test_unseen_product` [5]); hand-made CT-12 files per system and protocol; one validation sensitivity run per parameter except RRF k; a leakage status file. Real-data rows run once, in S6, by the owner.

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E02-REQ-103 | Freeze the fixture systems | Freeze record lists 5 systems, each with `config_sha256`, artifact IDs, index IDs and the split manifest hash; the record has its own SHA-256 | `tests/gates/test_final_opening.py::test_freeze_record_fields [gate]` |
| E02-REQ-104 | Delete B8's CT-09 manifest, then run the opening | Stops naming B8 and the missing file; opening ledger empty; no test label file opened | `tests/gates/test_final_opening.py::test_preflight_missing_artifact_stops [gate]` |
| E02-REQ-105 | Leakage status `failed`; then the status file missing | Both stop before loading labels, naming the leakage check; ledger empty | `tests/gates/test_final_opening.py::test_preflight_leakage_must_pass [gate]` |
| E02-REQ-106 | Flagged opening on the fixture; real S6 run | Every frozen system has CT-12 files on both test splits; ledger holds one `test_official` and one `test_unseen_product` line under the freeze hash; a second run under a new hash raises `FrozenSplitError` | `tests/gates/test_final_opening.py::test_opening_evaluates_every_frozen_system [gate]`; `tests/gates/test_final_runs.py::test_single_opening_ledger [gate, needs_data]` |
| E02-REQ-107 | Same fixture opening | Reports exist for P-A, P-B, P-C on `test_official`, P-E on `test_unseen_product`, P-D with the challenge freeze hash; no `validation` report is rewritten | `tests/gates/test_final_opening.py::test_protocols_at_opening [gate]` |
| E02-REQ-108 (OKR-1) | Fixture CT-12 files with per-query nDCG@10 for B0, B1, B4, B8 | One table per protocol; each non-baseline row has `ci95` against B0 and against B1; B8 vs B0 delta matches the mean of the fixture per-query deltas | `tests/gates/test_final_tables.py::test_b0_b8_table_per_protocol [gate]` |
| E02-REQ-109 (OKR-1) | Same tables | Each system's P-E row sits next to its P-A and P-B official rows, labelled `test_unseen_product` | `tests/gates/test_final_tables.py::test_pe_beside_official [gate]` |
| E02-REQ-110 (OKR-3) | Fixture P-C files for B4 and B8 | Table columns Macro-F1, Micro-F1, Task 3 Macro-F1, Task 3 Micro-F1, with reference rows 0.23 / 0.62 and 0.44 / 0.76 marked "Amazon reference, not comparable split" | `tests/gates/test_final_tables.py::test_pc_table_with_amazon_references [gate]` |
| E02-REQ-111 (OKR-4) | B-A0 frozen; then B-A0 recorded DEFERRED | First: P-A row with `comparable_to: amazon-task1-baseline-0.83`; second: the row shows DEFERRED with the reason and no number | `tests/gates/test_final_tables.py::test_ba0_beside_083 [gate]` |
| E02-REQ-112 | B-A0 fixture nDCG 0.8100; tolerance 0.03; then the tolerance unset | Delta −0.0200 shown beside 0.03; unset gives `pending OQ-4` | `tests/gates/test_final_tables.py::test_ba0_tolerance_or_pending [gate]` |
| E02-REQ-113 (OKR-7) | B8 with constraint states, B0 without | B8 row lists Suitable@10, Substitute P@10 and R@10; B0 row shows Suitable@10 null with `missing_constraint_states` | `tests/gates/test_final_tables.py::test_suitable_table [gate]` |
| E02-REQ-114 | Fixture ablation inputs | Rows B0→B1, B1→B2, B2→B3, B3→B4, B4→B5, B5→B6, B6→B7, B7→B8, A/B/C, single vs multi-task, title-only vs full text | `tests/gates/test_final_tables.py::test_ablation_steps_listed [gate]` |
| E02-REQ-115 | Same table | Every row names a CT-13 path, a run ID and `split` validation or `test_official` | `tests/gates/test_final_tables.py::test_ablation_rows_cite_reports_and_split [gate]` |
| E02-REQ-116 | Sensitivity inputs; then one λ₁ row sourced from a `test_official` run | Rows λ₁, λ₂, α, T, cascade threshold, RRF k, rerank K from validation; the test-sourced row is rejected naming the run | `tests/gates/test_final_tables.py::test_sensitivity_validation_only [gate]` |
| E02-REQ-117 | No RRF k run in the fixture | RRF k row shows "missing — epic-neural-retrieval-hard-negatives"; the build still succeeds | `tests/gates/test_final_tables.py::test_missing_study_named [gate]` |
| E02-REQ-118 | Fixture teacher and student ESCI probabilities on `test_official` | ECE and 10 reliability bins for each; the calibration temperature cited from the validation run record | `tests/gates/test_final_tables.py::test_calibration_on_test [gate]` |
| E02-REQ-119 | Fixture sources: query 5 Negations, query 6 Behavioral | nDCG@10 rows per bucket for B0, B1, B8, each with n | `tests/gates/test_final_tables.py::test_final_source_buckets [gate]` |
| E02-REQ-120 (OKR-11) | Delete B4's P-A per-query file; then restore it | Build fails naming the B4 P-A number and the missing path; restored build prints linked count = reported count | `tests/gates/test_final_tables.py::test_every_number_linked [gate]` |
| E02-REQ-121 | Link check passed on the fixture; real S6 tables | Proposal file lists one row per final number with the INV-22 fields; every run record keeps its `evidence_label` | `tests/gates/test_final_tables.py::test_final_evidence_proposed [gate]`; `tests/gates/test_final_runs.py::test_final_evidence_rows [gate, needs_data]` |

Verify: after the owner's single S6 opening, the opening ledger holds exactly one `test_official` and one `test_unseen_product` entry under the freeze hash, the final P-A table shows B8 against B0 and B1 with paired 95% CIs next to its P-E row, and deleting one per-query file makes the table build fail naming that number.

## References

- parent — docs/bmad/initiative-substituterank/tickets/epic-evaluation-harness-and-baselines/epic-evaluation-harness-and-baselines.md, section Requirements
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md (AD-7, AD-8, AD-16)
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md (CT-04, CT-11, CT-12, CT-13, CT-16)
- plan — docs/plans/BENCHMARK_PLAN.md, sections 1, 5, 6, 7, 9
- plan — docs/plans/BUILD_PLAN.md, sections 2 (S6), 5

## Notes

- Unknown: cross-epic waits on 3.4, 3.5, 4.3, 5.5 and 6.3 are not in `after` yet, because declaring them closes a cycle while E03 entries 1, 3, 5 and E05 entry 2 wait on this whole epic; see the epic Notes.
- Source conflict: SC-E07-1 (final evaluation ownership) — this story follows PRD A-4 and the settled tree; see the epic Notes.
- Assumption: the A/B/C experiments, B-A0 and B6-rules are frozen and opened beside B0 … B8, so E03-REQ-63's pending test columns fill from this one opening.
- Assumption: P-C on the test lists only systems with ESCI probabilities (B4 onward); P-D lists every system with a ranked list, using gold states for violation rate.
