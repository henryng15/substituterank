---
id: 2
type: story
title: "B6-rules lowers violations on the challenge slice"
parent: epic-constraint-intelligence-and-challenge-set
covers: [E05-REQ-30, E05-REQ-31, E05-REQ-32, E05-REQ-33, E05-REQ-34, E05-REQ-35, E05-REQ-36, E05-REQ-37, E05-REQ-38, E05-REQ-39, E05-REQ-40, E05-REQ-41, E05-REQ-42, E05-REQ-43, E05-REQ-44, E05-REQ-45, E05-REQ-46, E05-REQ-47, E05-REQ-48, E05-REQ-49, E05-REQ-50, E05-REQ-51, E05-REQ-52, E05-REQ-53, E05-REQ-54, E05-REQ-55, E05-REQ-56, E05-REQ-57, E05-REQ-58, E05-REQ-59]
okrs: [OKR-5, OKR-6, OKR-7]
invariants: [INV-2, INV-3, INV-10, INV-11, INV-12, INV-13, INV-14, INV-15, INV-22, INV-24]
context: [docs/plans/TRAINING_PLAN.md, docs/plans/BENCHMARK_PLAN.md, docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md]
after: [1, '2.1', '2.2', '4.2']
refined: false
hitl: true
risk: high
plan_checkpoint: true
---

# B6-rules lowers violations on the challenge slice

## Description

`SearchPipeline` gains the `extract`, `verify` and `rank_and_explain` stages (CT-14, E05 row) on story 1's library, the owner reviews and freezes a ~200-item challenge slice as version `v0`, and B6-rules (E04's B4 + rules) is read against B4 on P-D, with rule span F1, Suitable@10 and filter vs demote on validation (S3 exit). It uses E02's metric library and frozen-test guard (2.1), the pipeline skeleton (2.2) and E04's B4 (4.2). Person steps: the owner reviews every slice item against the written guidelines, annotates the held-out extraction set, approves the evaluation runs and records the O-07 policy decision.

## Requirements

### Pipeline stages and constraint-aware ranking (CT-14)

- **E05-REQ-30 — Extract stage:** WHEN SearchPipeline handles a query, the `extract` stage shall produce the CT-06 parse that the `verify` stage reads.
- **E05-REQ-31 — Verify stage:** WHEN reranked candidates reach the `verify` stage, it shall attach a CT-08 result to every candidate.
- **E05-REQ-32 — Unknown below Satisfied:** The `rank_and_explain` stage shall rank every eligible candidate with an Unknown hard constraint below every all-Satisfied candidate.
- **E05-REQ-33 — Soft preferences adjust:** The `rank_and_explain` stage shall apply soft preferences only as score adjustments.
- **E05-REQ-34 — Filter policy:** WHILE `violation_policy` is `filter`, the `rank_and_explain` stage shall move Violated candidates from the results to the excluded list.
- **E05-REQ-35 — Demote policy:** WHILE `violation_policy` is `demote`, the `rank_and_explain` stage shall rank every Violated candidate below every eligible candidate.
- **E05-REQ-36 — Unparsed ranking:** IF `parse_status` is `failed` or `empty`, THEN the `rank_and_explain` stage shall return the reranked order without constraint changes.
- **E05-REQ-37 — Unparsed flag:** IF `parse_status` is `failed` or `empty`, THEN SearchPipeline shall add `query_unparsed` to `degraded`.
- **E05-REQ-38 — Policy recorded:** WHEN an evaluation runs through SearchPipeline, the run record shall name the `violation_policy` it used.

### Challenge set construction, review and freeze (CT-16)

- **E05-REQ-39 — Item fields:** The challenge-set tooling shall reject an item that lacks any CT-16 item field.
- **E05-REQ-40 — Item construction:** The challenge-set generator shall build each item from verified product specifications, a query variant, and candidates that meet or violate each condition.
- **E05-REQ-41 — Counterfactual pairs:** The challenge-set generator shall link items whose candidates differ in exactly one attribute through `counterfactual_of`.
- **E05-REQ-42 — Real queries first:** The challenge-set generator shall take ESCI Negations and Parse Pattern queries before template or paraphrase queries.
- **E05-REQ-43 — Type coverage:** The S3 challenge slice shall hold items of each type: numeric, categorical, negation, compatibility, compound, unit and missing.
- **E05-REQ-44 — Human review:** The owner shall review every challenge item against the written guidelines before the item enters a frozen version.
- **E05-REQ-45 — Freeze manifest:** WHEN the owner freezes a challenge-set version, the freeze tool shall write the CT-16 manifest with item-file and guidelines SHA-256.
- **E05-REQ-46 — Edit detected:** IF a frozen version's item file differs from its manifest hash, THEN the freeze check shall fail the test run.
- **E05-REQ-47 — Correction is a new version:** WHEN a frozen item needs a correction, the freeze tool shall write a new version and leave the frozen version unchanged.
- **E05-REQ-48 — Never trains:** IF a trainer or training-set builder requests challenge-set items, THEN the frozen-test guard shall raise an error.
- **E05-REQ-49 — Split pointer:** The freeze tool shall publish the freeze manifest path and hash that the CT-04 `challenge` entry cites.

### S3 measurements (B6-rules = B4 + rules)

- **E05-REQ-50 (OKR-6) — Rule span F1:** WHEN the rule extractors run on the held-out extraction annotations, the evaluation shall report span F1 per attribute, query side and product side.
- **E05-REQ-51 (OKR-5) — S3 exit reading:** WHEN B4 and B6-rules run on the frozen S3 slice, the P-D report shall record violation rate, false eligibility and Unknown detection per constraint type.
- **E05-REQ-52 (OKR-7) — Suitable@10:** WHEN B4 and B6-rules run on validation, the evaluation shall report Suitable@10 for both systems.
- **E05-REQ-53 (OKR-7) — Policy comparison:** WHEN filter and demote run on validation, the evaluation shall report Suitable@10 and false eligibility for each policy.
- **E05-REQ-54 — Policy decision:** WHEN the policy comparison finishes, the owner shall record the chosen default `violation_policy` as a dated decision.
- **E05-REQ-55 — Counter-metrics beside:** The P-D report shall show official-gain nDCG@10, Suitable@10 and Unknown detection rate beside each false eligibility figure.
- **E05-REQ-56 — Provenance:** Each number this epic reports shall name its protocol, split manifest hash, challenge freeze hash, command, config, seed, hardware and per-query path.
- **E05-REQ-57 — Per-query states:** WHEN a constrained system is evaluated, the per-query outputs shall carry `constraint_states` and `eligible` for every ranked product.
- **E05-REQ-58 — Shortfall kept:** IF a band reading falls short, THEN the run report shall record the shortfall with its error analysis.
- **E05-REQ-59 — Extractor failure rate:** WHEN an evaluation run finishes, SearchPipeline shall record the query extractor failure rate in the run's metrics.

## Invariants & Boundaries

- Binding invariants: `INV-2` (filter vs demote and every threshold read on validation, E05-REQ-52, E05-REQ-53), `INV-3` (the S3 exit opens no official or unseen-product test), `INV-10` (challenge items never train, E05-REQ-48), `INV-11` (corrections are new versions, E05-REQ-46, E05-REQ-47), `INV-12` and `INV-13` (story 1's evaluator decides every state; missing evidence stays Unknown through the pipeline), `INV-14` (E05-REQ-32), `INV-15` (E05-REQ-33), `INV-22` (E05-REQ-56), `INV-24` (no evaluation run, commit or download without the owner's approval).
- Must not change: story 1's states and counts; E02's skeleton stages, stage timer and report rules; E04's reranker scores and its `no_rerank` path.
- Must not do: explanation template text (SC-E05-3 is unassigned); the S4 expansion, κ or the training set (story 3); the neural extractor (story 4).

## Verification

Fixture inputs: story 1's `tests/fixtures/constraints/` rows plus K-100 (title `100W USB-C Cable`, not braided) and K-65 (title `65W USB-C Cable`, otherwise identical to K-100). The pipeline fixture uses E02's skeleton with tiny artifacts and a stub reranker that returns, for Q-CABLE `usb-c cable at least 100W`, P002 0.9, K-NOWATT 0.8, P001 0.7, K-100 0.6. The challenge fixture `tests/fixtures/challenge/` holds seven reviewed items, one per constraint type, a counterfactual pair built from K-100 and K-65, and `guidelines.md`. Real-data rows run after the owner's approvals and read `data/challenge_sets/` and `data/processed/`.

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E05-REQ-30 | Pipeline search for Q-CABLE | The `extract` output has `parse_status` `parsed` and `power_w >= 100`; the `verify` stage receives an equal CT-06 object | `tests/integration/test_pipeline_constraints.py::test_extract_feeds_verify [integration, fixture]` |
| E05-REQ-31 | Same search | Each of the 4 candidates carries a CT-08 result; P002 `violated`, K-NOWATT `unknown`, P001 and K-100 `satisfied` | `tests/integration/test_pipeline_constraints.py::test_verify_attaches_result_to_every_candidate [integration, fixture]` |
| E05-REQ-32 | Same search, `violation_policy` `filter` | K-NOWATT (0.8) ranks below P001 (0.7) and K-100 (0.6) | `tests/integration/test_pipeline_constraints.py::test_unknown_ranks_below_all_satisfied [integration, fixture]` |
| E05-REQ-33 | `usb-c cable at least 100W, preferably braided` with the same stub scores | Result count unchanged; P001 (braided) has `soft_score_adjustment` above 0; K-100 has 0; no candidate is removed for missing the preference | `tests/integration/test_pipeline_constraints.py::test_soft_preference_only_adjusts_score [integration, fixture]` |
| E05-REQ-34 | Q-CABLE with `violation_policy` `filter` | Results P001, K-100, K-NOWATT; `excluded` holds P002 only | `tests/integration/test_pipeline_constraints.py::test_filter_moves_violated_to_excluded [integration, fixture]` |
| E05-REQ-35 | Q-CABLE with `violation_policy` `demote` | Results P001, K-100, K-NOWATT, P002; `excluded` empty | `tests/integration/test_pipeline_constraints.py::test_demote_ranks_violated_last [integration, fixture]` |
| E05-REQ-36 | Q-NONE `gift ideas for dad` (`empty`); Q-CABLE with a raising stub extractor (`failed`) | Both return the stub reranker order P002, K-NOWATT, P001, K-100 unchanged; nothing excluded | `tests/integration/test_pipeline_constraints.py::test_unparsed_query_keeps_reranked_order [integration, fixture]` |
| E05-REQ-37 | Same two searches (FP-3) | `degraded` contains `query_unparsed` in both responses; a parsed query has no such code | `tests/integration/test_pipeline_constraints.py::test_unparsed_query_flagged_degraded [integration, fixture]` |
| E05-REQ-38 | Fixture evaluation through the pipeline with `filter`, then `demote` | Each `run.json` names its `violation_policy` (`filter`, `demote`) | `tests/integration/test_pipeline_constraints.py::test_run_record_names_policy [integration, fixture]` |
| E05-REQ-39 | A fixture item without `candidates[0].gold_eligible`; one without `origin` | Item error naming the missing field; the item is not written | `tests/unit/challenge/test_items.py::test_item_missing_field_rejected [unit]` |
| E05-REQ-40 | Generate from verified specs P001, P002, K-100, K-NOWATT with template `usb-c cable at least {power}W` and power 100 | One item; `gold_constraints` `power_w >= 100`; candidates include at least one `satisfied` and one `violated` for `power_w`; every CT-16 field present | `tests/unit/challenge/test_generator.py::test_item_built_from_specs [unit, fixture]` |
| E05-REQ-41 | Generate items from K-100 and K-65 (differ only in `power_w`); then from P001 and P002 (differ in power and braiding) | The K pair links through `counterfactual_of`; the P pair has `counterfactual_of` null | `tests/unit/challenge/test_generator.py::test_counterfactual_link_one_attribute_only [unit, fixture]` |
| E05-REQ-42 | Inputs: ESCI Negations `phone case without ring`, ESCI Parse Pattern `usb c cable 100w 2m`, two template queries; cap 3 items | Items 1 and 2 carry `origin` `esci_source_bucket`; item 3 is `template` | `tests/unit/challenge/test_generator.py::test_real_queries_before_templates [unit, fixture]` |
| E05-REQ-43 | The seven-item fixture; then a copy without the `compound` item | First passes; the copy fails the type-coverage check naming `compound` | `tests/gates/test_challenge_freeze.py::test_slice_covers_every_type [gate]` |
| E05-REQ-44 | Freeze with one item `review_status` `pending`; one with `reviewers` []; then the owner's real review of every slice item | Freeze refuses, naming each `item_id`; real slice: every item has `review_status` approved and the owner in `reviewers` | `tests/gates/test_challenge_freeze.py::test_unreviewed_item_blocks_freeze [gate]`; owner review (hitl) |
| E05-REQ-45 | Freeze the fixture as `v0` | Manifest `version` `v0`, `n_items` 7, `sha256` equal to the SHA-256 of the item file (64 lowercase hex), `guidelines_file` and its hash, `frozen_at` ISO-8601 | `tests/gates/test_challenge_freeze.py::test_freeze_writes_manifest [gate]` |
| E05-REQ-46 | Change one byte of the frozen `v0` item file | The freeze check fails, naming `v0`, the manifest hash and the file hash | `tests/gates/test_challenge_freeze.py::test_one_byte_edit_fails [gate]` |
| E05-REQ-47 | Correct one `v0` item through the freeze tool | A `v1` file and manifest with a new hash; `v0` file and manifest bytes unchanged | `tests/gates/test_challenge_freeze.py::test_correction_writes_new_version [gate]` |
| E05-REQ-48 | A trainer and the training-set builder request the `challenge` split | The frozen-test guard raises `FrozenSplitError`; no item is read | `tests/gates/test_challenge_never_trains.py::test_trainer_request_raises [gate]` |
| E05-REQ-49 | Freeze `v0`; then a CT-04 `challenge` entry with a changed hash | The CT-04 entry cites the manifest path and hash; the changed hash fails the manifest check | `tests/gates/test_challenge_freeze.py::test_split_pointer_matches_manifest [gate]` |
| E05-REQ-50 (OKR-6) | Fixture held-out set: gold `power_w` 2 spans (stub predicts both exactly), gold `length_m` 1 span (stub predicts wrong offsets); then the real owner-annotated set | Fixture: `power_w` F1 1.0, `length_m` F1 0.0, shown separately for query side and product side; real: per-attribute F1 for both sides with a CT-11 record, value as measured | `tests/unit/challenge/test_extraction_eval.py::test_span_f1_per_attribute [unit, fixture]`; real reading: manual P-D/extraction run (owner-approved) |
| E05-REQ-51 (OKR-5) | Fixture per-query outputs for B4 and B6-rules on fixture `v0`; then the real frozen S3 slice | Fixture: one row per system and constraint type (7 types) with violation rate, false eligibility and Unknown detection, citing the `v0` hash; real: the same table with measured values | `tests/gates/test_pd_report.py::test_s3_exit_report_rows [gate]`; real reading: manual P-D run (owner-approved) |
| E05-REQ-52 (OKR-7) | Fixture validation outputs for B4 and B6-rules; a request on `test_official` | Suitable@10 row for each system; the `test_official` request raises `FrozenSplitError` | `tests/gates/test_pd_report.py::test_suitable_at_10_on_validation_only [gate]` |
| E05-REQ-53 (OKR-7) | Fixture validation outputs for `filter` and `demote` | One row per policy with Suitable@10 and false eligibility | `tests/gates/test_pd_report.py::test_policy_comparison_rows [gate]` |
| E05-REQ-54 | The finished real comparison | `docs/DECISIONS.md` holds a dated O-07 decision naming the default `violation_policy`, and `configs/` uses that value | Owner review (hitl) |
| E05-REQ-55 | A P-D row with false eligibility but no Unknown detection column | The report builder rejects it, naming the missing column; a row with nDCG@10, Suitable@10 and Unknown detection passes | `tests/gates/test_pd_report.py::test_counter_metrics_required [gate]` |
| E05-REQ-56 | A report row without the challenge freeze hash; one without `seed` | Each is rejected, naming the missing field | `tests/gates/test_pd_report.py::test_provenance_fields_required [gate]` |
| E05-REQ-57 | Fixture B6-rules per-query file; a copy with one product missing `constraint_states` | Every ranked product carries `constraint_states` and `eligible`; the copy fails validation naming the product | `tests/integration/test_pipeline_constraints.py::test_per_query_states_present [integration, fixture]` |
| E05-REQ-58 | A fixture reading where B6-rules does not lower the violation rate vs B4; the same without an error-analysis file | Report holds a `shortfall` entry with the error-analysis path; without the file the build fails | `tests/gates/test_pd_report.py::test_shortfall_recorded_with_analysis [gate]` |
| E05-REQ-59 | Fixture evaluation of 4 queries, 1 with a raising stub extractor | `metrics.json` holds query extractor failure rate 0.25 | `tests/integration/test_pipeline_constraints.py::test_extractor_failure_rate_recorded [integration, fixture]` |
| INV-3 | The S3 exit evaluation on the fixture | The opening ledger stays empty; only `validation` and `challenge` are read | `tests/gates/test_frozen_guard.py::test_s3_exit_reads_no_frozen_test [gate]` |

Verify: after the owner reviews and freezes slice `v0` and approves the runs, the P-D report for B4 and B6-rules on `v0` shows violation rate, false eligibility and Unknown detection per constraint type with the freeze hash, and `uv run pytest -m gate tests/gates/test_challenge_freeze.py` fails after one byte of the `v0` item file is edited.

## References

- parent — docs/bmad/initiative-substituterank/tickets/epic-constraint-intelligence-and-challenge-set/epic-constraint-intelligence-and-challenge-set.md, section Requirements
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md (AD-7, AD-20), Failure and degradation paths (FP-3, FP-4), Test architecture
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md (CT-04, CT-12, CT-13, CT-14, CT-16)
- plan — docs/plans/TRAINING_PLAN.md, section 6
- plan — docs/plans/BENCHMARK_PLAN.md, sections 5.4, 6, 9

## Notes

- Open question: O-05 — whether price items enter the slice and whether a non-ESCI price source is added; blocks S3 (epic Notes). The pipeline rows hold under every option.
- Open question: O-07 — the default `violation_policy`; E05-REQ-54 records it. Both policies are built (AD-20).
- Source conflict: SC-E05-1 (epic Notes) — false eligibility on validation needs gold states that only the challenge test set holds. E05-REQ-53 keeps the source wording; the fixture row checks the report shape only. This story stays `refined: false` until the owner records a Decision.
- Source conflict: SC-E05-3 (epic Notes) — explanation templates are unassigned; this story builds the policy and CT-08 fields only.
- Open question: E04 ↔ E05 ordering — this story waits on E04 4.2 (B4); see the initiative Notes.
- Assumption: the slice is frozen as `v0` (epic Notes); the stub reranker scores are fixture values, not measurements.
- Assumption: the challenge tooling reuses E02's `FrozenSplitError`; the guard names `challenge` as a protected split.
- High-risk check beyond the criteria: before the S3 exit reading, the owner spot-checks 20 slice items' gold states against the product pages' text.
- Decision (2026-12-22): The challenge tooling of E05-REQ-39 … REQ-47 and REQ-49 (items, generator, blind review sheet, freeze, hash check, CT-04 pointer) was built with story 3, which needs it; see that story's Notes. Its tests: `tests/unit/challenge/`, `tests/gates/test_challenge_freeze.py`, `tests/gates/test_challenge_never_trains.py::test_trainer_request_raises`. The pipeline stages and S3 measurement rows of this story are not built yet.
- Decision (2026-12-22): The three stages live in one object, `constraints/stage.py::ConstraintStage` (`extract` = story 1's `parse_query`, `verify` = story 1's `evaluate` plus `soft_score_adjustment`, `rank_and_explain` = tiers all-Satisfied, then Unknown, then Violated under `demote`; `filter` moves Violated to `excluded`). `SearchPipeline(constraints=...)` replaces the earlier bare `verify` callable; E04's `test_no_rerank_still_runs_verify_stage` now uses the real stage (E04-REQ-24 kept). Reason: one implementation for serving and evaluation (AD-2, AD-20).
- Decision (2026-12-22): B6-rules is its own system id (`SearchRequest.system="B6-rules"`: the B4 rerank plus the three stages); B4 never runs them, so E04's scores and `no_rerank` path are unchanged. B6-rules without a loaded stage raises instead of serving B4 under its name (CT-14: not faked). `SearchRequest.violation_policy` is the CT-15 override; `SearchResponse` gains `parsed` and `excluded`, `SearchResult` gains `eligible` and `soft_score_adjustment` (CT-15 fields). The API snapshot `tests/api/snapshots/openapi-ct15.json` was regenerated for these four fields.
- Decision (2026-12-22): B6-rules verifies and orders the whole reranked pool (`max(top_k, rerank_k)`), then cuts to `top_k`, so `filter` backfills from the pool. Within a tier only the reranked head (one score scale) sorts by score + adjustment; the fused tail keeps its order below it (teacher and RRF scores are not comparable).
- Decision (2026-12-22): `soft_score_adjustment` = `soft_weight` × (Satisfied − Violated preferences), Unknown adds 0; `soft_weight: 0.05` in `configs/b6_rules.yaml` is a placeholder, not tuned (any tuning reads validation only, INV-2).
- Decision (2026-12-22): `SearchPipeline.rank_pool(request, pool)` runs the stages after `fuse` on a given pool. The validation run replays the stored B4 P-B top 100 of the E04 `pool` run with its stored teacher scores (no model, CPU) and checks that the replay reproduces the stored B4 order; the challenge run scores each frozen item's candidates with the B4 teacher (the `rerank_teacher` scorer, texts of those products only). Reason: no re-scoring of validation on a pod, one code path.
- Decision (2026-12-22): Readings. Validation Suitable@10 judges Violated with the rule evaluator's states for both B4 and B6-rules (the only states validation has; SC-E05-1). On P-D, B4 makes no eligibility call: every result it shows counts as shown-eligible and it reports no Unknown. System states are matched to each gold constraint by attribute and operator; a constraint the rules did not parse has no state. `pd_results` now uses the system's rank and skips candidates the system did not show (filtered). P-D top-K is `suitable_k` (10).
- Decision (2026-12-22): The CT-12 `score` of B4 and B6-rules lines in these runs is the served order (1 / rank) and the pipeline score is kept as `rerank_score`, because the metric library orders by `score` (`ranking.order_ranked`). Without this the metric re-sorted B6-rules by teacher score and undid `demote`.
- Decision (2026-12-22): Span F1 (E05-REQ-50): `constraints/extraction_eval.py`; `sample` writes a blank, git-ignored sheet (`data/audit/extraction/heldout.jsonl`) of validation queries plus one judged US title each, normalized; the owner writes spans as `{attribute, span_text}` and marks lines `annotated: true`. Product side reads titles only. `challenge.store_rows` now returns `evidence_span` as Python ints (numpy ints broke JSON output).
- Build status (2026-12-22): built and fixture-tested: every CI row of the Verification table (`tests/integration/test_pipeline_constraints.py`, `tests/unit/challenge/test_extraction_eval.py`, `tests/gates/test_pd_report.py`, `tests/gates/test_frozen_guard.py::test_s3_exit_reads_no_frozen_test`), plus a refusal before the freeze. Not run on real data: the challenge set is not frozen (owner review pending), B4 is not frozen, `b4_pool_run` is unset, the held-out extraction set does not exist. The S3 exit reading, the owner spot-check of 20 items and E05-REQ-54 stay open.
- Owner question (2026-12-22): SC-E05-1 — the report shows false eligibility per policy from the challenge slice (option b/c). Finding from the build: false eligibility cannot separate `filter` from `demote`, because both mark the same candidates eligible; only what is shown differs (violation rate, Suitable@10). Confirm the O-07 pick reads Suitable@10 on validation with the slice false eligibility beside it.
- Owner question (2026-12-22): E04's B4 P-B lines hold teacher scores in the top `rerank_k` and fused RRF scores below, and `ranking.order_ranked` sorts by score, so a B4 P-B metric may score a different order from the one served (a teacher score under about 0.03, or a negative ranking logit, drops below the fused tail). The B6 runs here score the served order. Suggest the E02/E04 owners decide whether `order_ranked` should honour `rank` or `b4_lines` should write a served-order score.
- Decision (2026-12-22): `SearchPipeline.from_config` does not load the attribute store yet, so the API cannot serve B6-rules; nothing in the Verification table needs it. Serving B6-rules (an in-memory CT-07 lookup, `serving.yaml` `system: B6-rules`, the O-07 default) is left to the E07 demo path after O-07.
- Run order once the inputs exist (each run needs the owner's approval, INV-24): (1) the E04 `teacher_report pool` run, then set `b4_pool_run` and `teacher.artifact_dir` (the frozen B4) in `configs/b6_rules.yaml`; (2) `python -m substituterank.evaluation.b6_report run --split validation --policy filter`, then `--policy demote`; (3) after the owner freezes `v0`: `run --split challenge --policy filter`, then `--policy demote`; (4) `python -m substituterank.constraints.extraction_eval sample --n 100`, the owner annotates, then `extraction_eval run`; (5) set `runs.*` and run `b6_report report`; (6) the owner records O-07 in `docs/DECISIONS.md` and sets `violation_policy` (E05-REQ-54).
