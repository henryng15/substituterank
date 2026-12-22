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
- Decision (2026-12-22): simplest design that meets E03-REQ-41 … REQ-50 (agent decision, owner review pending). (1) Mining is a separate CPU step, `python -m substituterank.retrieval.mine_negatives --config configs/expb.yaml` (`retrieval/` because the trainer lives there, not the spine's `training/`). It mines exactly the trainer's sampled train queries: it calls the trainer's `build_train_data` with the same config and seed, then the trainer's `check_train_only` (REQ-41) and `check_challenge` (REQ-46) before it writes anything. (2) Candidates are the top `negatives.top_k` rows of the index named by `negatives.index_id`. Its CT-10 manifest must say `index_kind: bm25` for `source: bm25`, so a vector index is refused (REQ-48). The miner streams one query at a time (one BM25 score vector each, about 7 ms) and writes JSONL line by line. (3) The rules run in this order. Judged E or S is dropped as `suitable_judged` (REQ-43). Judged C or I is kept (REQ-42). Unjudged with a score above anchor − margin is dropped as `false_negative_margin` (REQ-44, INV-9; the comparison is strict, so a score equal to the threshold is kept). Unjudged below the margin follows `negatives.unjudged_below_margin`: `keep` (default in `configs/expb.yaml`) or `drop` (reason `unjudged_below_margin`). Keep is the default because TRAINING_PLAN §3.3 lets mined negatives "pass the filters in §4", and §4.1 step 5 and INV-9 only drop unjudged candidates *above* the margin. This answers the open question provisionally; the owner can flip it with one config line. Up to `negatives.per_query` kept candidates per query are written, in BM25 rank order. (4) The anchor is per query: the lowest BM25 score among the query's sampled positive rows. This is the conservative per-query form of the epic assumption, so one negative list serves every row of the query; when no positive is in the index, the anchor is −inf and every unjudged candidate is dropped. (5) The margin is in raw BM25 score units (B0 top-1 median ≈ 13.5 and rank-100 median ≈ 8.0 on 200 real train queries, 2026-12-22). It is chosen on validation (REQ-45, INV-2) from `negatives.margin_grid` without any training run. The criterion is Youden's J (TPR − FPR) of the rule "score > anchor − margin" as a detector of judged-suitable products among the judged top-k BM25 candidates of each validation positive row; a tie goes to the smaller margin. Under the `drop` policy the margin only changes the drop reasons, not the set. (6) The output is `negatives.jsonl` plus `NEGATIVES.json` (SHA-256, `round: 1`, `source: bm25`, `index_id`, nonzero drop counts per reason, margin, selection reason, split hash) under the git-ignored `negatives.out_dir`; reruns give the same hash (REQ-47). (7) Trainer: an optional `negatives` section. `TrainData.negatives` maps a query to its hard negatives. Each batch row that has them adds one extra product column, chosen with the RNG `[seed, epoch, batch]` so resume stays exact. The existing `positive_mask` already masks a hard negative that is judged E or S for another row's query. The set's hash and source are checked against `NEGATIVES.json` before step 1 and recorded. (8) Parity (REQ-49): with `negatives.parity_with: configs/b2.yaml`, the trainer refuses to start if the raw configs differ in any key outside `negatives`, `dense.artifact_id` and `dense.index_id` (the output names, so experiment B never overwrites A's artifacts). (9) B vs A (REQ-50): `python -m substituterank.retrieval.ablation --config configs/expb.yaml --a-run <A train run> --b-run <B train run>` reads both runs' stored validation P-B per-query files and reuses `b2_report.compare_lines`, which now takes the two system names as a parameter. The GPU run is a pod job, `configs/jobs/expb-pilot.yaml`, which mirrors `b2-pilot.yaml`.
- Sanity run (2026-12-22, scratch only, not evidence): `OMP_NUM_THREADS=4 uv run python -m substituterank.retrieval.mine_negatives` on a scratch copy of `configs/expb.yaml` with `train.max_pairs: 3000`, seed 13, real ESCI US with the B0 index, local CPU, and a scratch output folder. It took 142 s with a peak RSS of 2.4 GB, about 13 ms per mined query. The margin chosen on validation was 2.0. Validation Youden's J was 0.069 / 0.081 / 0.083 / 0.054 for margins 0.5 / 1 / 2 / 4, so BM25 score closeness is only a weak signal of suitability. The run mined 2,912 queries: 1,059 got at least one negative, with 6,698 negatives in total (C 327, I 593, unjudged 5,778). Drops were `false_negative_margin` 215,090, `suitable_judged` 25,921 and `per_query_cap` 43,491. Many sampled positives rank low in BM25, so the margin drops the whole top 100. The real pilot sample (50,000 pairs) has 34,245 train queries, which is about 9–10 min and 2.5 GB.
- Risk: the per-query anchor (the lowest sampled positive) lowers coverage as a query gains more sampled positives. At the pilot rung most queries have one sampled row, but at the full rung (1,115,229 pairs, 67,177 queries) it may need a per-row anchor; this is for the owner to decide before the full rung.
- Run evidence (2026-12-22, MEASURED, pilot rung, seed 13, real ESCI US). Mining: `experiments/20261222-080357-retrieval-expb-mine-bm25-r1-s13`: 74,122 negatives for 12,053 of 34,245 queries, margin 2.0 chosen on validation (Youden's J 0.083). Training: pod job `configs/jobs/expb-pilot.yaml`, run `experiments/20261222-084614-compute-runpod-expb-pilot-s13` (inner `20261222-084920-retrieval-expb-train-pilot-s13`). RTX A4000 at USD 0.17/h, 1.27 pod-hours, USD 0.22, pod terminated. Selected step 782: validation P-B Recall@100 (E+S) 0.5527, against experiment A's 0.5557 (step 1564: 0.5526). B vs A: `python -m substituterank.retrieval.ablation --config configs/expb.yaml --a-run <A> --b-run <B>`, run from a clean worktree at d57eb87, record `experiments/20261222-100559-eval-expb-vs-expa-validation-s13`. The outcome is **negative**: on validation P-B (E+S), 7,464 queries, 1,000 paired resamples:
  - Recall@100: −0.0030 [−0.0047, −0.0012];
  - Recall@50: −0.0040 [−0.0059, −0.0022];
  - MAP: −0.0023 [−0.0034, −0.0010];
  - nDCG@10: +0.0012 [−0.0008, +0.0032], flat;
  - MRR: +0.0063 [+0.0020, +0.0112].

  BM25 hard negatives slightly sharpen the top rank but cost recall. This is kept as a negative result (REQ-50). Single seed.
