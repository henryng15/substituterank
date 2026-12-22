---
id: 3
type: story
title: "Experiment B trains on BM25 hard negatives that pass the false-negative filters"
parent: epic-neural-retrieval-hard-negatives
covers: [E03-REQ-41, E03-REQ-42, E03-REQ-43, E03-REQ-44, E03-REQ-45, E03-REQ-46, E03-REQ-47, E03-REQ-48, E03-REQ-49, E03-REQ-50]
okrs: [OKR-2]
invariants: [INV-1, INV-2, INV-9, INV-10, INV-22]
context: [docs/plans/TRAINING_PLAN.md, docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md]
after: [1, epic-evaluation-harness-and-baselines]
refined: false
hitl: false
risk: medium
---

<!-- Refined Story draft (headless Sofia run, 2026-12-21): Requirements and Verification written; `refined: true` waits for the owner's approval. Test cases are specifications for bmad-build to write test-first; no test code exists yet. -->

# Experiment B trains on BM25 hard negatives that pass the false-negative filters

## Description

The negative miner keeps judged C and I candidates from E02's B0 BM25 index for each training query, drops suitable and near-positive unjudged candidates, writes a hashed negative set, and experiment B is compared with experiment A on validation with paired CIs. Experiment B does not depend on E05.

## Requirements

- **E03-REQ-41 — Miner train split only (INV-1):** The negative miner shall mine candidates only for query IDs listed in the CT-04 `train` split.
- **E03-REQ-42 — Judged unsuitable kept:** WHEN a mined candidate is judged C or I for the training query, the negative miner shall keep it as that query's hard negative.
- **E03-REQ-43 — Suitable never negative:** IF a mined candidate is judged E or S for the training query, THEN the negative miner shall exclude it from that query's negatives.
- **E03-REQ-44 — False-negative margin (INV-9):** IF a mined candidate is unjudged for the query and scores above the positive's score minus the margin, THEN the negative miner shall drop it.
- **E03-REQ-45 — Margin chosen on validation (INV-2):** The mining run record shall name the false-negative margin and the validation metric that chose it.
- **E03-REQ-46 — Challenge items excluded (INV-10):** IF a mining query matches a challenge-set item, THEN the negative miner shall stop with an error naming the item_id.
- **E03-REQ-47 — Negative-set provenance:** WHEN a mining run finishes, the negative miner shall write the negative set with its SHA-256, round, source and per-reason drop counts.
- **E03-REQ-48 — BM25 negative source:** WHEN experiment B mines, the negative miner shall take candidates from E02's B0 BM25 index named by its CT-10 manifest.
- **E03-REQ-49 — Ablation parity:** IF two experiment configs differ in any key besides the negative source, THEN the ablation runner shall refuse to start the second experiment.
- **E03-REQ-50 (OKR-2) — B vs A:** WHEN experiment B finishes, the evaluation run shall report its validation P-B metric deltas against experiment A with paired-bootstrap 95% CIs.

## Invariants & Boundaries

- Binding invariants: `INV-1` (miner reads train queries only), `INV-2` (margin chosen on validation), `INV-9` (unjudged above the margin is dropped), `INV-10` (challenge set never mined), `INV-22` (protocol-labelled numbers).
- Must not change: experiment A's config (story 1) except the negative source; E02's B0 index (read only).

## Verification

Markers follow the spine Test architecture. Cost markers (`needs_data`, `slow`, `gpu`, `bench`) are excluded from the default CPU selection `-m "not needs_data and not slow and not gpu and not bench"`; they run manually after the owner's approval (INV-24). Fixture values are hand-made inputs, not measurements.

Fixture F-MINE (hand-made): training query q1 with judged p1 E (positive, score 0.80), p2 S (0.78), p3 C (0.75), p4 I (0.60); unjudged p5 (0.72), p6 (0.65), p7 (0.70); margin 0.10, so the drop threshold is 0.80 − 0.10 = 0.70.

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E03-REQ-41 | Mining input with q1 (train) and q3 (validation) | Miner raises `SplitAccessError` naming `validation`; with q1 only it mines q1 | `tests/gates/test_frozen_split_guard.py::test_miner_raises_on_non_train_query` [`gate`] |
| E03-REQ-42 | F-MINE candidates for q1 | p3 (C) and p4 (I) are in q1's negative set | `tests/unit/test_negative_miner.py::test_judged_c_and_i_kept` [`unit`] |
| E03-REQ-43 | F-MINE: p1 (E) and p2 (S, 0.78) appear in q1's candidate list | Neither is in q1's negatives; drop count `suitable_judged` = 2 | `tests/unit/test_negative_miner.py::test_judged_e_and_s_never_negative` [`unit`] |
| E03-REQ-44 | F-MINE: unjudged p5 scores 0.72, above the positive − margin (0.70) | p5 is dropped; drop count `false_negative_margin` = 1; p7 at exactly 0.70 is not dropped by this rule | `tests/unit/test_negative_miner.py::test_unjudged_above_margin_dropped` [`unit`] |
| E03-REQ-44 (open) | Unjudged p6 at 0.65 with no verified violation | Not asserted until the open question on unjudged candidates below the margin is answered (epic Notes) | Pending: `tests/unit/test_negative_miner.py::test_unjudged_below_margin_policy` [`unit`] |
| E03-REQ-45 | Margin chosen from a stub validation sweep over {0.05, 0.10, 0.20} | Mining `run.json` names `false_negative_margin: 0.10` and a `selection_reason` with the validation metric; a record without the reason fails the gate | `tests/unit/test_negative_miner.py::test_margin_and_reason_recorded` [`unit`] |
| E03-REQ-46 | CT-16 item `ch-001` matches training query q5 | Miner exits with an error naming `ch-001`; no negative set written | `tests/gates/test_challenge_exclusion.py::test_miner_stops_on_challenge_query` [`gate`] |
| E03-REQ-47 | F-MINE run, then a rerun with the same inputs and seed | Negative-set metadata holds its SHA-256, `round: 1`, `source: bm25` and drop counts {`suitable_judged`: 2, `false_negative_margin`: 1}; the rerun gives the same SHA-256 | `tests/unit/test_negative_miner.py::test_negative_set_provenance_and_repeatable_hash` [`unit`] |
| E03-REQ-48 | Fixture B0 BM25 index with CT-10 `index_kind: bm25`; q1's BM25 top 5 = p3, p2, p4, p5, p1; second config naming a vector index for experiment B | Miner reads candidates from that index and the metadata names its `index_id`; the vector-index config is refused | `tests/integration/test_mining_bm25_source.py::test_experiment_b_mines_from_b0_index` [`integration`] |
| E03-REQ-49 | Configs A and B: (a) differ only in `negatives.source` (random vs bm25); (b) also `train.max_steps` 3,125 vs 3,000; (c) seeds [13, 17, 19] vs [13, 17] | (a) allowed; (b) refused naming `train.max_steps`; (c) refused naming `seeds` | `tests/unit/test_ablation_parity.py::test_configs_differ_only_in_negative_source` [`unit`] |
| E03-REQ-50 | Fixture per-query outputs for A and B over 3 validation queries | Comparison rows B vs A for the P-B metric set with paired 95% CIs and `paired: true` | `tests/integration/test_retriever_eval_report.py::test_experiment_b_vs_a_paired_ci` [`integration`] |
| E03-REQ-50 (real) | Owner-approved experiment B run at the same rung as A | Report rows as above from real per-query files | Manual evaluation command [`needs_data`, `slow`] |

Verify: The owner runs experiment B with A's config except the negative source; the mining record shows the negative-set hash, the B0 index_id and drop counts per reason; the validation P-B report shows B vs A with paired 95% CIs.

## References

- parent — docs/bmad/initiative-substituterank/tickets/epic-neural-retrieval-hard-negatives/epic-neural-retrieval-hard-negatives.md, sections Requirements (E03-REQ-41 … E03-REQ-50), Notes
- plan — docs/plans/TRAINING_PLAN.md, sections 3.3 Multiple positives and false negatives, 4.1 Pipeline, 4.2 Ablation
- plan — docs/plans/BENCHMARK_PLAN.md, sections 2 Baselines, 6 Statistics
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, CT-04, CT-10, CT-11, CT-12, CT-13, CT-16

## Notes

- Open question: Unjudged candidates below the margin with no verified violation — hard negatives or not? (TRAINING_PLAN.md §4.1 step 4 vs §3.3; epic Notes.) Owner with the E03 arch-epic, before this story starts.
- Waits on epic-evaluation-harness-and-baselines because: experiment B mines from E02's B0 BM25 index and its CT-10 manifest, and its comparison uses E02's report builder. Repoint to E02's B0 entry once it exists.
- Assumption: The Sentence Transformers hard-negative mining utility may produce candidates, but the miner's keep and drop rules above decide the set; its API is pinned in S2.
- Assumption: Experiment B uses one mining pass because BM25 candidates do not change between rounds (epic Notes).
- Risk: medium — a wrong filter teaches the model to push suitable products away, but the A/B comparison exposes it.
