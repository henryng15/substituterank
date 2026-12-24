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
- Decision: 2026-12-22 — Two new modules, each one capability: `evaluation/final_eval.py` (`leakage`, `freeze`, `open`, and the `tables` entry point) and `evaluation/final_tables.py` (CT-13 reports of the opening and the final tables). `run_baselines.py` stays the S1 module. Existing code is reused rather than copied: protocols `run_pa` / `run_pb` / `run_pe` / `run_pd` / `run_ranking`, `evaluate_ranking`, `build_comparison` / `build_report`, the guard, `calibration`, `classification_metrics`, b6_report `pd_system`, b2_report `breakdown_inputs`, and E07's `final_report.Build` (`cite`, `record`, `reports`) for the INV-22 link check. Three existing modules got small extensions: `load_eval_data` accepts the guard's frozen-evaluation arguments and then reads `split == test` rows; `build_comparison(experiments_root=None)` skips the file check, so the opening can build its comparisons before its run record exists (they are link-checked when the tables are built); and E01's real-split leakage test body moved into `data_processing.leakage.check_split_build`, which that test and the `leakage` command both call.
- Decision: 2026-12-22 — The freeze record is one `freeze.json` covering every system. Its `config_sha256` is the SHA-256 of the record itself, and it is the one hash the guard accepts. The opening's CT-11 `config` is that record, so the run's `config_sha256` equals the freeze hash (E07 `check_test_numbers` relies on this). For each system the record holds its config SHA-256, every CT-09 / CT-10 manifest path with its SHA-256, the artifact and index IDs, and the split manifest hash. B-A0 can be frozen as `deferred: <b_a0 defer file>`; its row then shows DEFERRED with the reason.
- Decision: 2026-12-22 — `open` runs every check that needs no test data first: the flag, the owner, the freeze record's self-hash, the leakage status, the split and challenge hashes, and each system's config hash and manifest hashes. It then loads every system, and only then does the guard open `test_official`, `test_unseen_product` and the challenge set. A crash after the opening leaves no run record, and a rerun under the same hash is logged by the guard as `repeat: true`. A new freeze (new hash) is refused by the ledger (`FrozenSplitError`).
- Decision: 2026-12-22 — One frozen-system interface: `PipelineRunner` wraps the system's frozen `SearchPipeline` config (AD-2; B2, B3 and the A/B/C experiments serve as `B1`, B5 as `B4`, B6 as `B6-rules`). It writes CT-12 `score` as 1 / rank, the served order, with the pipeline score kept as `rerank_score`. P-C probabilities come from the system's own head: the teacher for B4 / B6, the student for B7, and the student at the calibrator's temperature for B8. `BA0Runner` scores B-A0's judged lists (P-A, P-E) with its cross-encoder. P-C runs only for systems with an ESCI head. P-D runs for every pipeline system, using gold states.
- Decision: 2026-12-22 — Each CT-12 line carries `metrics`, `source_bucket` and `category`, and each P-C item carries `esci_label`, `esci_probs` and `predicted`. With these, `tables` (and E07) rebuild every table from files and never reopen a split. Files are per system (`per_query/<system>/<protocol>-<split>.jsonl`). CT-13 keys are `P-A`, `P-B`, `P-C`, `P-D`, `P-E` and `P-A/B-A0` (`comparable_to: amazon-task1-baseline-0.83`). Comparisons: B1 vs B0, every other system vs B0 and vs B1, and each B system vs its ladder predecessor. They cover nDCG@10 (and Recall@100 on P-B) with a paired bootstrap. Each comparison's `decision` is "report only: test numbers choose nothing (INV-2)". The label set is the evaluation config's `relevant_labels` ([E, S]) only.
- Decision: 2026-12-22 — The ablation and sensitivity rows are fixed in code (BENCHMARK_PLAN §6, each with its owning epic). `configs/final.yaml` maps each row to a CT-13 report (`run: opening` or a validation run ID) or to a validation run. A row with no mapping shows `missing — <epic>`. A mapped run that is missing, or that read a test split, fails the build naming it. The evidence proposal holds one row per cited number (BUILD_PLAN §5 fields, `current_label` as recorded), and no run record is edited.
- Decision: 2026-12-22 — The fixture is the builder `tests/final_fixture.py` (`opening_workspace`, `tables_workspace`), not a tracked `tests/fixtures/final_tiny/` folder. The content is the same: esci_tiny with `test_official` [5, 6] and `test_unseen_product` [5], B0 / B1 built, stub CT-09 folders for B4 / B8, a tiny B-A0 and a one-item CT-16 set. Hand-made CT-12 files and validation runs come from module constants, with fewer files to keep in sync. B4 and B8 serve through a real `SearchPipeline` with stub scorers.
- Build status (2026-12-22): Built and fixture-tested. Every CI row of the Verification table passes in `tests/gates/test_final_opening.py` (with an extra refusal test for the missing flag or owner, and an E07 `check_test_numbers` check on the fixture opening) and in `tests/gates/test_final_tables.py`. `tests/gates/test_final_runs.py` holds the two real-data rows and skips until the S6 opening exists. The default selection passes (759 passed, 2026-12-22). The real opening has not been run, and no real test split was read. It waits on the owner: frozen B4 … B8 pipeline configs, the frozen challenge set, the final freeze and the approval.
- Owner question (2026-12-22): Frozen pipeline configs for B4, B5, B6, B6-rules and B7 do not exist yet; `configs/final.yaml` lists them commented out under `configs/final/`. B8 points at `configs/cascade.frozen.yaml`, which E06's freeze writes. Should the E04 to E06 S6 work write these configs, and should B6-rules and experiment B (`ExpB`) be tabled?
- Owner question (2026-12-22): OQ-4 is still open: `b_a0_tolerance` is null, so the B-A0 row reads `pending OQ-4`.
- Owner question (2026-12-22): The final tables use the [E, S] label set only, where S1 also reported [E]. Should the opening add an [E] P-B report as well?
- Owner question (2026-12-22): The freeze covers CT-09 / CT-10 manifests only. The B6 / B8 CT-07 attribute store is pinned only through the pipeline config's path and hash. Should its file SHA-256 also go into the freeze record?
- Decision (2026-12-24, D-037, D-038, owner): the final systems are B0, B1, B2, ExpB, B3 (round 3, `configs/retrieval_b3.yaml`), B4 (`configs/final/b4.yaml`), B7 (`configs/final/b7.yaml`) and B8 (`configs/cascade.frozen.yaml`, the student alone, D-037). B5, B6, B6-rules and B-A0 are DEFERRED with reason files in `configs/final/deferred/`. `final_eval` treats B8's teacher as optional (`OPTIONAL_DIRS`); B4 and B6-rules still need theirs. The ablation, sensitivity and calibration mappings in `configs/final.yaml` name only records that hold the comparison or scalar metric the tables read; the rest stay `missing`. This answers the 2026-12-22 owner question on B4 … B7 configs; OQ-4 stays open.
- Build status (2026-12-24): pre-flight checked without test data. `final_eval leakage` passed on split `5e7a0c4e` (`20261224-151633-data-final-leakage-s13`, five checks, clean). Every system in `configs/final.yaml` resolves to its config hash and CT-09 / CT-10 manifests; every validation mapping resolves to its report and passes the INV-2 check. The frozen ledger `experiments/frozen-openings.jsonl` does not exist: no test split has been opened. Blocking: the challenge set is not reviewed (0 of 1,988 rows) or frozen, so `challenge_freeze` is null and `final_eval freeze` refuses. The final freeze and the opening wait for the owner. Compute note: the opening runs every system on the CPU over 22,458 `test_official` and 1,778 `test_unseen_product` queries; B4 reranking 50 candidates took about 4.9 s per query (P-F p50), so B4 alone is in the order of a day or more on this machine.
