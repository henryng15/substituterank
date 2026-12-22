---
id: 4
type: story
title: "Experiment C trains B3 on constraint-aware negatives and the A/B/C table answers the S2 question"
parent: epic-neural-retrieval-hard-negatives
covers: [E03-REQ-51, E03-REQ-52, E03-REQ-53, E03-REQ-54, E03-REQ-55, E03-REQ-56, E03-REQ-57, E03-REQ-58, E03-REQ-59, E03-REQ-60, E03-REQ-61, E03-REQ-62, E03-REQ-63, E03-REQ-64, E03-REQ-80]
okrs: [OKR-1, OKR-2]
invariants: [INV-2, INV-3, INV-9, INV-10, INV-22]
context: [docs/plans/TRAINING_PLAN.md, docs/plans/BENCHMARK_PLAN.md, docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md]
after: [3, epic-constraint-intelligence-and-challenge-set]
refined: false
hitl: false
risk: high
---

<!-- Refined Story draft (headless Sofia run, 2026-12-21): Requirements and Verification written; `refined: true` waits for the owner's approval. Test cases are specifications for bmad-build to write test-first; no test code exists yet. -->

# Experiment C trains B3 on constraint-aware negatives and the A/B/C table answers the S2 question

## Description

Dense mining rounds over the previous round's fine-tuned index add verified constraint violations from E05's evaluator, drop Unknown-state candidates and train B3, and the A/B/C table with paired CIs answers whether constraint-aware mining helps beyond semantic closeness. This is the only E03 story that depends on E05.

## Requirements

- **E03-REQ-51 — Dense negative source:** WHEN experiment C mines, the negative miner shall take each training query's top candidates from the previous round's fine-tuned catalog index.
- **E03-REQ-52 — Verified violation kept:** WHEN the E05 evaluator returns Violated for a hard constraint of the training query, the negative miner shall keep that candidate as a hard negative.
- **E03-REQ-53 — Unknown dropped (INV-9):** IF a mined candidate's constraint state is Unknown, THEN the negative miner shall drop the candidate.
- **E03-REQ-54 — Evaluator required:** IF the E05 evaluator or its CT-06, CT-07 or CT-08 artifacts are missing, THEN the experiment C command shall refuse to start.
- **E03-REQ-55 — Round cap:** The mining pipeline shall run at most 3 mining rounds per experiment.
- **E03-REQ-56 — Round measured:** WHEN a mining round finishes, the mining pipeline shall record the retrained model's validation Recall@100 and nDCG@10 in that round's run record.
- **E03-REQ-57 — Stop on no gain:** IF a round does not raise validation Recall@100 above the previous round, THEN the mining pipeline shall stop and keep the previous round's checkpoint.
- **E03-REQ-58 (OKR-2) — A/B/C recall table:** WHEN experiments A, B and C finish, the report shall give validation P-B Recall@10/50/100 and MRR with paired-bootstrap 95% CIs for B−A, C−A and C−B.
- **E03-REQ-59 (OKR-1) — A/B/C ranking table:** WHEN experiments A, B and C finish, the report shall give validation P-B nDCG@10 and nDCG@20 with paired-bootstrap 95% CIs for B−A, C−A and C−B.
- **E03-REQ-60 — Shared seeds:** The ablation runner shall run experiments A, B and C on one shared seed set of at least 3 seeds where compute allows.
- **E03-REQ-61 — S2 exit analysis:** IF no paired 95% CI of B2's or B3's Recall@100 gain over B1 excludes zero, THEN the A/B/C report shall include an error analysis.
- **E03-REQ-62 — Comparison fields:** The A/B/C report shall give each comparison its win and loss examples, its limitations and a keep/drop decision field for the owner.
- **E03-REQ-63 — Held-out columns pending (INV-3):** The A/B/C report shall mark its official-test, unseen-product and challenge-set columns as pending until E02's S6 opening and E05's set exist.
- **E03-REQ-64 — Negative results kept:** The A/B/C report shall keep every experiment row with its outcome `improved`, `flat`, `negative` or `failed`.
- **E03-REQ-80 — Single-seed stated:** IF an experiment ran on fewer than 3 seeds, THEN the A/B/C report shall state the single-seed limitation for that row.

## Invariants & Boundaries

- Binding invariants: `INV-2` (round, margin and checkpoint choices on validation), `INV-3` (test opened once, S6), `INV-9` (unjudged above the margin or Unknown state is dropped), `INV-10` (challenge set never mined), `INV-22` (protocol-labelled numbers).
- Must not change: the miner rules of story 3 (E03-REQ-41 … E03-REQ-47 apply unchanged); E05's evaluator state (read only, AD-3).

## Verification

Markers follow the spine Test architecture. Cost markers (`needs_data`, `slow`, `gpu`, `bench`) are excluded from the default CPU selection `-m "not needs_data and not slow and not gpu and not bench"`; they run manually after the owner's approval (INV-24). Fixture values are hand-made inputs, not measurements.

Fixture F-CON (hand-made): training query q2 "usb-c cable at least 100w" with CT-06 constraint `power_w >= 100`, `hard: true`; judged positive p8 scores 0.80; margin 0.10 (threshold 0.70). Round-1 dense candidates: p7 unjudged, CT-08 Violated (power_w 65), 0.55; p9 unjudged, Violated, 0.74; p10 judged I, attribute missing → Unknown, 0.62; p11 judged E, Violated, 0.66; p12 judged C, Satisfied, 0.61.

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E03-REQ-51 | F-CON round 2 with the round-1 CT-10 index named in the round-1 `run.json`; second config naming a BM25 index for experiment C | Miner reads candidates from the round-1 index_id; the BM25 config is refused | `tests/integration/test_mining_dense_rounds.py::test_experiment_c_mines_previous_round_index` [`integration`] |
| E03-REQ-52 | F-CON p7: unjudged, Violated, 0.55 (below 0.70) | p7 is kept with reason `verified_violation` | `tests/unit/test_negative_miner.py::test_verified_violation_kept` [`unit`] |
| E03-REQ-52 (margin) | F-CON p9: unjudged, Violated, 0.74 (above 0.70) | p9 is dropped with reason `false_negative_margin` | `tests/unit/test_negative_miner.py::test_violation_above_margin_still_dropped` [`unit`] |
| E03-REQ-52 (label wins) | F-CON p11: judged E and Violated | p11 is excluded (`suitable_judged`); the miner logs the label–evaluator disagreement | `tests/unit/test_negative_miner.py::test_judged_e_wins_over_violation` [`unit`] |
| E03-REQ-53 | F-CON p10: judged I, state Unknown; second query whose CT-06 `parse_status` is `empty` with a judged I candidate | p10 is dropped (`unknown_state` = 1); the `empty`-parse candidate is kept because it has no state | `tests/unit/test_negative_miner.py::test_unknown_state_dropped` [`unit`] |
| E03-REQ-53 (kept) | F-CON p12: judged C, Satisfied | p12 is kept (E03-REQ-42 path) | `tests/unit/test_negative_miner.py::test_judged_c_with_satisfied_state_kept` [`unit`] |
| E03-REQ-54 | (a) evaluator module missing; (b) CT-07 attribute store missing; (c) CT-06 parse file missing | Each refuses before mining and names the missing artifact; no negative set | `tests/integration/test_mining_dense_rounds.py::test_experiment_c_refuses_without_e05_artifacts` [`integration`] |
| E03-REQ-55 | Config `mining.rounds: 4`; second config `mining.rounds: 3` | 4 is refused with an error; 3 runs at most 3 rounds | `tests/unit/test_mining_rounds.py::test_round_cap_three` [`unit`] |
| E03-REQ-56 | Fake trainer returns stub validation metrics per round | Each round's `run.json` holds validation Recall@100 and nDCG@10 | `tests/unit/test_mining_rounds.py::test_each_round_records_validation_metrics` [`unit`] |
| E03-REQ-57 | Stub Recall@100 per round: (a) 0.50, 0.49; (b) 0.50, 0.50; (c) 0.50, 0.52, 0.53 | (a) stops after round 2, keeps round 1; (b) stops after round 2, keeps round 1; (c) runs 3 rounds, keeps round 3 | `tests/unit/test_mining_rounds.py::test_stop_when_validation_stops_improving` [`unit`] |
| E03-REQ-58 | Fixture per-query outputs for A, B and C over 3 validation queries | Table with 3 rows; comparisons B−A, C−A, C−B for Recall@10/50/100 and MRR with paired 95% CIs | `tests/integration/test_abc_report.py::test_abc_recall_table_paired_ci` [`integration`] |
| E03-REQ-58 (real) | Owner-approved A, B and C runs at one rung and seed set | Real A/B/C table; C vs A read against the OKR-2 Good band | Manual evaluation command [`needs_data`, `slow`] |
| E03-REQ-59 | Same fixture | nDCG@10 and nDCG@20 comparisons B−A, C−A, C−B with paired 95% CIs | `tests/integration/test_abc_report.py::test_abc_ranking_table_paired_ci` [`integration`] |
| E03-REQ-60 | Configs for A, B and C | One seed list shared by all three, length ≥ 3 (e.g. [13, 17, 19]); a different list in C is refused | `tests/unit/test_ablation_parity.py::test_shared_seed_set` [`unit`] |
| E03-REQ-61 | (a) B2 and B3 per-query outputs equal B1's; (b) B3 beats B1 on all 3 queries | (a) Report holds `error_analysis` by category and source bucket, else the builder fails; (b) valid without it | `tests/integration/test_abc_report.py::test_s2_exit_requires_gain_or_error_analysis` [`integration`] |
| E03-REQ-62 | Report built from the fixture | Each comparison has `win_examples`, `loss_examples`, `limitations` and a `decision` field (null until the owner fills keep or drop) | `tests/integration/test_abc_report.py::test_comparison_fields_present` [`integration`] |
| E03-REQ-63 | Report built from the fixture; second attempt fills the P-E column from a non-frozen run | P-A test, P-E and P-D columns read `pending` with no number; the fill attempt raises the AD-7 guard error | `tests/integration/test_abc_report.py::test_held_out_columns_pending` [`integration`] |
| E03-REQ-64 | Fixture with experiment B `outcome: negative` | B's row is present with `outcome: negative`; the builder refuses a request to omit it | `tests/integration/test_abc_report.py::test_negative_rows_kept` [`integration`] |
| E03-REQ-80 | Fixture where experiment C ran on 1 seed | C's row `limitations` states the single-seed limitation | `tests/integration/test_abc_report.py::test_single_seed_limitation_stated` [`integration`] |

Verify: The A/B/C report lists experiments A, B and C on validation P-B with paired 95% CIs for B−A, C−A and C−B, keeps every row and its outcome, marks the test, unseen-product and challenge-set columns pending, and shows either a Recall@100 gain over B1 whose CI excludes zero or an error analysis.

## References

- parent — docs/bmad/initiative-substituterank/tickets/epic-neural-retrieval-hard-negatives/epic-neural-retrieval-hard-negatives.md, sections Requirements (E03-REQ-51 … E03-REQ-64, E03-REQ-80), Notes (OQ-10, SC-10)
- plan — docs/plans/TRAINING_PLAN.md, sections 4.1 Pipeline, 4.2 Ablation
- plan — docs/plans/BENCHMARK_PLAN.md, sections 2 Baselines (B2, B3), 6 Statistics, 9 Report template
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, CT-06, CT-07, CT-08, CT-10, CT-12, CT-13
- prd — docs/bmad/initiative-substituterank/prd-substituterank/prd-substituterank.md, section Deferred decisions and risks (OQ-10)

## Notes

- Unknown: OQ-10 / SC-10: which option settles experiment C sequencing against E05's evaluator (owner, with Winston)?
- Open question: OQ-10 — options (a) pull E05's rule extractor and evaluator ahead of experiment C; (b) run experiment C at S3 after E05; (c) run experiment C with BM25/dense negatives only and add violation negatives later. John recommends (a). No option is picked here; option (c) would change E03-REQ-52 and E03-REQ-54.
- Source conflict: SC-10 — TRAINING_PLAN.md §4.1–4.2 puts experiment C in S2, but E05's evaluator arrives in S3 (initiative Notes). This story stays `refined: false` until a dated Decision settles it.
- Waits on epic-constraint-intelligence-and-challenge-set because: experiment C needs E05's CT-06 query constraints, CT-07 attributes and CT-08 evaluator. Repoint to E05's evaluator entry once it exists. `tickets.py` reports `undeclared_after` and `order_conflict` for this entry until the initiative breakdown declares it (epic Notes).
- Assumption: E03-REQ-53 drops a judged I or C candidate whose state is Unknown (INV-9 read literally; epic Notes).
- Assumption: "Improve" in E03-REQ-57 means a strictly higher validation Recall@100.
- Parked: The A/B/C test and challenge-set reads — E02 opens the official and unseen-product tests once in S6 (INV-3); P-D needs E05's frozen set.
- Risk: high — this table is the SR-T2 claim. Extra check: a second reader recomputes one C−A paired CI from the raw per-query files with the bootstrap seed in the run record.
