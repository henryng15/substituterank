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
- Risk: high — this table is the hard-negative claim. Extra check: a second reader recomputes one C−A paired CI from the raw per-query files with the bootstrap seed in the run record.
- Decision (2026-12-22): OQ-10 / SC-10 are settled by D-014 option (a): E05 story 5.1's rule extractor and evaluator are built, so E03-REQ-52 and E03-REQ-54 stand as written.
- Decision (2026-12-22): Simplest design that meets the requirements (agent, before code; owner review pending). (1) No new pipeline: `mine_negatives` gains source `dense`, which reads the CT-10 `vector` index named by `negatives.previous_run`'s `run.json` (round 1: experiment A's B2 pilot run), and a constraint filter that runs only for that source. Candidates come from `faiss.knn` over the memory-mapped embeddings: the same exact flat inner-product top-k with ties broken by row (AD-19), without the second in-RAM copy that `DenseIndex` makes, so mining fits in about 2–3 GB. (2) CT-06 parses come from the deterministic rules-v0 extractor at mining time, so no parse file is written. E03-REQ-54's CT-06 check is therefore the extractor and the attribute schema registry: the miner refuses when the evaluator or query extractor cannot be imported (CT-08 / CT-06), when the CT-07 store is missing, when the schema registry is missing, or when the store's `schema_version` differs from the registry's. (3) Candidate state: Violated if any hard constraint is Violated, else Unknown if any is Unknown, else Satisfied (CT-08 `eligible`). Queries whose parse is `empty` or `failed`, or that have no hard constraint, have no state, so story 3's rules apply unchanged. (4) Rule order per candidate: judged E/S → `suitable_judged` (the label wins; a Violated E/S pair is counted as a label–evaluator disagreement); state Unknown → `unknown_state`, judged C/I included (INV-9); unjudged above anchor − margin → `false_negative_margin`, violations included; Violated → kept as `verified_violation`; judged C/I → kept; otherwise `unjudged_below_margin` applies (`keep`, as in experiment B, so B and C differ only in the source). (5) The round cap lives at `negatives.max_rounds` (≤ 3), not at `mining.rounds`, because `negatives` is the only section allowed to differ from experiment A (E03-REQ-49). `mining_rounds` runs mine → train for each round. Round r mines from round r−1's training run. Each round's validation P-B Recall@100 and nDCG@10 are recomputed from that training run's CT-12 file and stored in that round's entry of the rounds run record. The runner stops when Recall@100 is not strictly higher than the previous round's and keeps the previous round. The margin is re-chosen on validation in every round, in cosine units. (6) `abc_report` reuses `b2_report`'s comparison helper. It reports B−A, C−A and C−B for every P-B metric, plus A−B1 and C−B1 on Recall@100 for the S2 gate, so B1's stored run is required. Each comparison's `decision` is null until the owner fills it. (7) `seeds: [13, 17, 19]` is declared in b2/expb/expc. Every run so far uses seed 13 only, so each row states the single-seed limitation (E03-REQ-80).
- Build status (2026-12-22, agent, uncommitted): built test-first. `retrieval/mine_negatives.py` gains the `dense` source and the constraint filter, `retrieval/mining_rounds.py` holds the round loop, and `retrieval/abc_report.py` builds the A/B/C table. `b2_report.py` gains the `evaluate_systems` and `pair_comparison` helpers, which `compare_lines` now uses unchanged. `ablation.check_seed_set` is added. New configs: `configs/expc.yaml` and `configs/jobs/expc-pilot.yaml`; `seeds: [13, 17, 19]` is added to b2/expb. Tests: `tests/unit/test_negative_miner.py` (+7), `tests/unit/test_mining_rounds.py` (6), `tests/unit/test_ablation_parity.py` (+3), `tests/integration/test_mining_dense_rounds.py` (5), `tests/integration/test_abc_report.py` (7). The default selection is green. Not run yet: the pod job (no launch), the real A/B/C table (needs the experiment B pilot, the experiment C rounds and B1's `eval-b1-validation` run; B1's index is still being built), and the second reader's recomputed C−A CI.
- Real-data mining run, round 1 (2026-12-22, MEASURED; code uncommitted, so `git_dirty: true`). Command: `OMP_NUM_THREADS=4 /usr/bin/time -v uv run python -m substituterank.retrieval.mine_negatives --config configs/expc.yaml --tracker none`. Seed 13, ESCI US train split (the trainer's pilot sample: 34,245 queries and 50,000 positive rows) and validation for the margin. Index: experiment A's B2 pilot (`b2-bge-small-ft-flatip`, step 1564), on local CPU with 4 threads while B1 encoding ran beside it. Wall time 7:03 and max RSS 3.70 GB. Raw log in `experiments/20261222-093346-retrieval-expc-mine-dense-r1-s13/`; the set is in `data/processed/negatives/expc-dense-r1/` (SHA-256 `674cb7c5…944e`). Margin 0.05 cosine (validation Youden J 0.148; grid 0.02 / 0.05 / 0.1 / 0.2 → 0.135 / 0.148 / 0.115 / 0.038). Negatives: 94,812 over 13,786 of 34,245 queries. Drops: false_negative_margin 2,227,084, per_query_cap 603,479, suitable_judged 347,487, unknown_state 151,638. CT-06: 1,989 train queries (5.8%) parse with a hard constraint, and 32,256 are `empty`. Kept on those queries: 619 verified violations, 49 judged C/I, 832 unjudged below the margin. There are 439 label–evaluator disagreements (judged E/S but Violated).
- Risk (from that run): about 76% of the candidates of constrained queries are Unknown (151,638 of about 198,900) and are dropped. Verified violations are 0.65% of the set (619 of 94,812). The 439 E/S-but-Violated pairs point to rules-v0 extraction noise. So C − B mostly measures dense against BM25 candidates, and the constraint-aware effect may be too small to show at the pilot rung. Owner question: accept this as the S2 answer, or first raise attribute coverage (E05) or upweight violation negatives?
- Build status (2026-12-22): MEASURED on validation P-B with seed 13. The rounds ran on pod job `experiments/20261222-131240-compute-runpod-expc-pilot-s13` (RTX 4000 Ada, 4.37 h, USD 0.87 in the ledger). The first pod, `20261222-095359`, lost its container in round 1, and its record is kept. Every round fine-tunes pretrained BGE-small for 1,564 steps, as experiment A does. Only the negatives change: round r mines from the index of round r−1. Validation Recall@100 per round is 0.56897, 0.56966 and 0.57075. Each round improved, so the runner reached the `max_rounds` cap, and round 3 is B3 (`bi_encoder-b3-expc-r3-bge-small-ft`, index `b3-expc-r3-bge-small-ft-flatip`). The report is `experiments/20261222-173816-eval-abc-validation-s13`, built from the clean main repo with `git_dirty` false. Paired deltas with 95% CI on P-B (E+S), 1000 resamples, bootstrap seed 7:
  - C−A: Recall@100 +0.0151 [0.0134, 0.0168], nDCG@10 +0.0179 [0.0159, 0.0199].
  - C−B: Recall@100 +0.0181 [0.0164, 0.0198].
  - B−A: Recall@100 −0.0030 [−0.0047, −0.0012]. This negative row is kept.
  - S2 gate passed: A−B1 is +0.0369 [0.0337, 0.0404] and C−B1 is +0.0520 [0.0488, 0.0554].
- Check (2026-12-22, the story Risk's second reader): an independent script recomputed C−A Recall@100 from the raw per-query files and the validation qrels (E+S, large_version), without the project's metric or bootstrap code. It finds 7,464 queries, A 0.555664, C 0.570752 and a delta of 0.015088, the same as the report. Its 95% CI is [0.01347, 0.01681] (numpy seed 12345, 2000 resamples), close to the report's [0.01340, 0.01683]. The agent ran this check, not a person.
- Known limitations (2026-12-22): (1) There is one seed (13). (2) The round was chosen on the same validation split the table reports, so C's validation numbers are slightly optimistic; round 1 alone already gives Recall@100 0.56897 (C−A about +0.013). (3) Verified violations are only 0.65% of the mined negatives (D-026 point 4), so C−B mostly measures dense against BM25 negatives, not the constraint filter. (4) The test, unseen-product and challenge columns are still pending (INV-3).
- Open question (owner): Write keep or drop into each comparison's `decision`. The agent recommends keep for C (B3 becomes the dense branch) and drop for B.
- Decision (2026-12-22, owner, D-029): Experiment A stays the baseline. C is kept for further testing, and B is not the main direction given its Recall@100. The negative B row stays in every report. No claim is made that constraint-aware mining causes C's gain, because verified violations are only 0.65% of its negatives. The stored report's `decision` fields stay null in the committed run record, and this note is their answer.
