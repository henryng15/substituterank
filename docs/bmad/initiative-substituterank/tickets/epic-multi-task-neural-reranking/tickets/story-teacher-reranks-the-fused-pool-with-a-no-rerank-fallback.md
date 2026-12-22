---
id: 1
type: story
title: "Teacher reranks the fused pool with a no_rerank fallback"
parent: epic-multi-task-neural-reranking
covers: ["E04-REQ-01", "E04-REQ-02", "E04-REQ-03", "E04-REQ-04", "E04-REQ-05", "E04-REQ-06", "E04-REQ-07", "E04-REQ-08", "E04-REQ-09", "E04-REQ-10", "E04-REQ-11", "E04-REQ-12", "E04-REQ-13", "E04-REQ-14", "E04-REQ-15", "E04-REQ-16", "E04-REQ-17", "E04-REQ-18", "E04-REQ-19", "E04-REQ-20", "E04-REQ-21", "E04-REQ-22", "E04-REQ-23", "E04-REQ-24", "E04-REQ-25", "E04-REQ-26"]
okrs: []
invariants: ["INV-3", "INV-10", "INV-17", "INV-19", "INV-22"]
context: ["docs/bmad/initiative-substituterank/tickets/epic-multi-task-neural-reranking/epic-multi-task-neural-reranking.md", "docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md", "docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md", "docs/plans/TRAINING_PLAN.md", "docs/ARCHITECTURE.md"]
after: ["3.5"]
refined: false
hitl: false
risk: medium
---

# Teacher reranks the fused pool with a no_rerank fallback

## Description

The teacher's whole CPU code path exists and is proven on fixtures: the multi-task ranker with the ESCI head and the ranking head, its losses and imbalance options, checkpoints with a CT-09 manifest, and the `rerank_teacher` stage that reorders E03's fused pool inside `SearchPipeline` and falls back to the fused order with `degraded=no_rerank` (FP-2). Story 2 trains it for real; nothing here downloads a model or rents a GPU.

## Requirements

- **E04-REQ-01 — ESCI probabilities:** WHEN the teacher scores a (query, product) pair, the multi-task ranker shall return four ESCI probabilities in label order E, S, C, I.
- **E04-REQ-02 — Expected-gain score:** WHERE the ranking head is disabled, the teacher shall score each pair as Σₖ wₖ·pₖ with configured weights, default (1, 0.1, 0.01, 0).
- **E04-REQ-03 — Rank score:** WHERE the ranking head is enabled, the teacher shall return one scalar rank score per pair from Head 3.
- **E04-REQ-04 — Pairwise loss:** WHEN a batch holds two judged products of one query with different labels, the trainer shall add log(1 + exp(−(s⁺ − s⁻))) with E > S > C > I.
- **E04-REQ-05 — Same-query pairs:** IF two products belong to different queries, THEN the trainer shall form no ranking pair from them.
- **E04-REQ-06 — Equal-label pairs:** IF two products of one query share one ESCI label, THEN the trainer shall form no ranking pair from them.
- **E04-REQ-07 — Total loss:** The trainer shall compute L_total as L_ESCI + λ₁·L_constraint + λ₂·L_rank, with λ₁ and λ₂ read from config.
- **E04-REQ-08 — Imbalance options:** The trainer shall offer plain cross-entropy, inverse-frequency weights, square-root inverse-frequency weights, balanced E/S/C/I batch sampling and focal loss for L_ESCI.
- **E04-REQ-09 — Staged heads:** IF a teacher config enables all three heads without a recorded parent-stage run, THEN the trainer shall stop with an error naming the missing stage.
- **E04-REQ-10 — Frozen splits refused:** IF the teacher trainer requests labels of `test_official`, `test_unseen_product` or the challenge set, THEN the split loader shall raise an error.
- **E04-REQ-11 — Challenge items excluded:** The teacher training-set builder shall exclude every human-reviewed challenge-set (query_id, product_id) pair from every teacher training set.
- **E04-REQ-12 — Config-held tunables:** The teacher trainer shall read every tunable value from the reranker config and store the resolved config SHA-256 in the run record.
- **E04-REQ-13 — Teacher manifest:** WHEN the trainer saves a teacher checkpoint, the trainer shall write a CT-09 manifest with role `teacher`, `label_order`, head names and `serialization_version`.
- **E04-REQ-14 — Identical reload:** WHEN a saved teacher checkpoint is reloaded, the multi-task ranker shall return outputs identical to the pre-save outputs on the same inputs.
- **E04-REQ-15 — Checkpoint interval:** The trainer shall save a teacher checkpoint every N steps from config and at each epoch end.
- **E04-REQ-16 — Resume:** IF a teacher run stops before it ends, THEN the trainer shall resume from the last saved checkpoint.
- **E04-REQ-17 — CPU smoke:** The teacher trainer shall pass its smoke test on CPU with a tiny randomly initialized model, a fixture tokenizer and no network.
- **E04-REQ-18 — Run record:** WHEN a teacher run ends, the run command shall write a CT-11 run record naming command, config hash, seed, split hash, hardware and per-query path.
- **E04-REQ-19 — Rerank stage:** WHEN `SearchPipeline` runs a search with the teacher loaded, the `rerank_teacher` stage shall order the top `rerank_k` fused candidates by teacher score.
- **E04-REQ-20 — Permutation only:** The reranker shall return a permutation of its input candidate pool.
- **E04-REQ-21 — Tie-break:** IF two candidates get equal teacher scores, THEN the reranker shall order them by (`product_locale`, `product_id`) ascending.
- **E04-REQ-22 — Rerank deadline:** IF the rerank deadline passes, THEN `SearchPipeline` shall return the fused retrieval order with `degraded` containing `no_rerank`.
- **E04-REQ-23 — Teacher unavailable:** IF the teacher fails to load or fails the manifest check, THEN `SearchPipeline` shall return the fused retrieval order with `degraded` containing `no_rerank`.
- **E04-REQ-24 — Fallback keeps verification:** WHILE `degraded` contains `no_rerank`, `SearchPipeline` shall run the `verify` stage whenever that stage is built.
- **E04-REQ-25 — Startup health:** WHEN `SearchPipeline` starts without a loadable teacher, `SearchPipeline` shall record `no_rerank` in its startup health state.
- **E04-REQ-26 — Fallback count:** WHEN `SearchPipeline` serves a `no_rerank` result, `SearchPipeline` shall add one to the `no_rerank` fallback counter.

## Invariants & Boundaries

- Binding invariants: `INV-3` (test opened once: the teacher trainer cannot read frozen splits), `INV-10` (challenge set never trains), `INV-17` (reranker reorders only), `INV-19` (reranker unavailable → `no_rerank`), `INV-22` (protocol-labelled numbers: run records carry provenance).
- Must not change: E03's `fuse` stage output and its deterministic dedupe; E02's CT-14 skeleton, stage timer keys and manifest check (AD-9); the closed `degraded` code set (CT-15).
- Must not add: a `rerank_student` stage, a router or `teacher_timeout` (E06); a constraint head (story 3); any real training, model download or pod run (story 2, INV-24).
- All tests here run in the default CPU selection: no network, no model download, fixtures only, no real ESCI rows.

## Verification

Fixtures (hand-made, tracked, no real ESCI rows): `tests/fixtures/` gains a tiny teacher config (2-layer random-init encoder, seed 13, fixture tokenizer), five synthetic US products `B001` … `B005` keyed (`us`, id), queries `q1`, `q2`, `q7`, a fused pool for `q1` in order `[B003, B001, B002, B005, B004]`, and a one-item fixture challenge list holding (`q7`, `B010`).

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E04-REQ-01 | Tiny teacher (seed 13) scores 3 fixture pairs | Probability tensor of shape (3, 4); every value ≥ 0; each row sums to 1 within 1e-6; column order equals manifest `label_order` `["E","S","C","I"]` | `tests/unit/test_multitask_ranker.py::test_esci_probs_shape_order_and_sum` · `unit` |
| E04-REQ-02 | Ranking head off; p = (0.2, 0.75, 0.04, 0.01) with default w = (1, 0.1, 0.01, 0) | Score 0.2754 (within 1e-9) | `tests/unit/test_multitask_ranker.py::test_expected_gain_score_default_weights` · `unit` |
| E04-REQ-02 | Same p for product A; product B p = (0.7, 0.2, 0.05, 0.05) | B scores 0.7205 and ranks above A (0.2754) | `tests/unit/test_multitask_ranker.py::test_expected_gain_score_orders_products` · `unit` |
| E04-REQ-02 | Config weights (1.0, 0.5, 0.01, 0) on product A's p | Score 0.5754: weights come from config, not code | `tests/unit/test_multitask_ranker.py::test_expected_gain_score_config_weights` · `unit` |
| E04-REQ-02 | Config gives three weights instead of four | Config error naming the gain-weights key; no scoring runs | `tests/unit/test_teacher_config.py::test_gain_weights_need_four_values` · `unit` |
| E04-REQ-03 | Ranking head on; tiny teacher scores 3 pairs | Rank-score tensor of shape (3,), all finite; the Σwₖpₖ path is not used for ordering | `tests/unit/test_multitask_ranker.py::test_rank_head_returns_one_scalar_per_pair` · `unit` |
| E04-REQ-04 | Pair (E product, S product) of `q1` with s⁺ = 0.0, s⁻ = 1.0 | Loss 1.3133 (= ln(1 + e)), greater than ln 2 = 0.6931 | `tests/unit/test_teacher_losses.py::test_pairwise_loss_misordered_pair` · `unit` |
| E04-REQ-04 | Same pair with s⁺ = s⁻ = 0.5, then s⁺ = 2.0, s⁻ = 0.0 | Loss 0.6931 (ln 2), then 0.1269; ∂L/∂s⁺ < 0 in both | `tests/unit/test_teacher_losses.py::test_pairwise_loss_values_and_gradient_sign` · `unit` |
| E04-REQ-04 | Pair (S product, C product) of one query | The S product is taken as s⁺ (label order E > S > C > I) | `tests/unit/test_teacher_losses.py::test_pair_orientation_follows_esci_order` · `unit` |
| E04-REQ-05 | Batch `q1`: {B001: E}, `q2`: {B002: I} | Zero ranking pairs; L_rank = 0.0 | `tests/unit/test_teacher_losses.py::test_no_pairs_across_queries` · `unit` |
| E04-REQ-06 | `q1`: {B001: E, B002: E, B003: S} | Exactly the pairs (B001, B003) and (B002, B003); no (B001, B002) pair | `tests/unit/test_teacher_losses.py::test_no_pairs_between_equal_labels` · `unit` |
| E04-REQ-06 | `q1` holds one product of each label E, S, C, I | Exactly 6 ordered pairs | `tests/unit/test_teacher_losses.py::test_four_labels_give_six_pairs` · `unit` |
| E04-REQ-07 | L_ESCI = 1.2, L_constraint = 0.6, L_rank = 0.4, config λ₁ = 0.5, λ₂ = 2.0 | L_total = 2.3 | `tests/unit/test_teacher_losses.py::test_total_loss_uses_config_lambdas` · `unit` |
| E04-REQ-07 | Same values, constraint head disabled | L_total = 2.0 (no constraint term) | `tests/unit/test_teacher_losses.py::test_total_loss_without_constraint_head` · `unit` |
| E04-REQ-08 | Class counts E = 600, S = 200, C = 100, I = 100; option inverse frequency | Weight ratios w_S/w_E = 3.0, w_C/w_E = 6.0, w_I/w_E = 6.0 | `tests/unit/test_teacher_losses.py::test_class_weights_inverse_frequency` · `unit` |
| E04-REQ-08 | Same counts; option square-root inverse frequency | Ratios 1.7321, 2.4495, 2.4495 (within 1e-4) | `tests/unit/test_teacher_losses.py::test_class_weights_sqrt_inverse_frequency` · `unit` |
| E04-REQ-08 | 1,000-row fixture with those counts; balanced sampling, batch size 8, 50 batches | Every batch holds 2 rows of each class | `tests/unit/test_teacher_losses.py::test_balanced_sampler_stratifies_batches` · `unit` |
| E04-REQ-08 | Uniform logits over 4 classes; plain CE, then focal loss with γ = 0 | Plain CE = 1.3863 (ln 4); focal with γ = 0 equals plain CE | `tests/unit/test_teacher_losses.py::test_focal_gamma_zero_equals_cross_entropy` · `unit` |
| E04-REQ-08 | Config names imbalance option `smote` | Config error listing the five valid options | `tests/unit/test_teacher_config.py::test_unknown_imbalance_option_rejected` · `unit` |
| E04-REQ-09 | Config heads [esci, rank, constraint] with no parent-stage run id | Trainer stops before step 1; error names the missing stage (ESCI + ranking) | `tests/unit/test_teacher_config.py::test_three_heads_without_parent_stage_refused` · `unit` |
| E04-REQ-09 | Configs [esci] alone; [esci, rank] with a parent [esci] run id; [constraint] alone (single-task baseline) | All three are accepted | `tests/unit/test_teacher_config.py::test_staged_and_single_task_configs_accepted` · `unit` |
| E04-REQ-10 | Teacher trainer asks the split loader for `test_official`, `test_unseen_product`, then `challenge` | Each call raises the frozen-split error before any label is read; `train` and `validation` load | `tests/gates/test_teacher_split_access.py::test_teacher_trainer_refuses_frozen_splits` · `gate` |
| E04-REQ-11 | 10 fixture training rows, one of them (`q7`, `B010`) from the fixture challenge list | Built training set has 9 rows and no (`q7`, `B010`); the run record counts 1 excluded pair | `tests/data/test_teacher_training_set.py::test_challenge_pairs_excluded` · `data` |
| E04-REQ-12 | Two runs with one config, then `lambda_2` changed from 0.5 to 1.0 | Identical `config_sha256` for the first two; a different hash after the change | `tests/unit/test_teacher_config.py::test_config_hash_tracks_tunables` · `unit` |
| E04-REQ-12 | Config with the max sequence length key removed | Config error naming the key; no code default is used | `tests/unit/test_teacher_config.py::test_missing_tunable_fails` · `unit` |
| E04-REQ-13 | Smoke run saves a checkpoint | `MANIFEST.json` has `schema_version` 1, `role` `teacher`, `label_order` `["E","S","C","I"]`, heads `["esci","rank"]`, `serialization_version`, base revision, `run_id`, `split_manifest_sha256`; each `files[].sha256` matches the file bytes | `tests/training/test_teacher_smoke.py::test_checkpoint_writes_ct09_manifest` · `smoke` |
| E04-REQ-13 | Reader loads a teacher manifest with `schema_version` 99 | Reader stops with an error (AD-9); no model is built | `tests/unit/test_teacher_manifest.py::test_unknown_manifest_schema_version_stops` · `unit` |
| E04-REQ-14 | Save the tiny teacher, reload it, score the same 3 pairs | ESCI probabilities and rank scores are bit-identical before and after (exact tensor equality on CPU) | `tests/training/test_teacher_smoke.py::test_save_reload_outputs_identical` · `smoke` |
| E04-REQ-15 | One epoch of 10 steps with N = 4 | Checkpoints exist for steps 4, 8 and 10 (epoch end), no others | `tests/training/test_teacher_smoke.py::test_checkpoint_every_n_steps_and_epoch_end` · `smoke` |
| E04-REQ-16 | Run interrupted after step 6, then restarted | Resume starts from the step-4 checkpoint; final weights equal an uninterrupted 10-step run with seed 13 | `tests/training/test_teacher_smoke.py::test_resume_matches_uninterrupted_run` · `smoke` |
| E04-REQ-17 | Smoke training on a 32-pair fixture batch with sockets blocked and offline model loading | Loss at step 20 is below loss at step 1; no network call or download is attempted | `tests/training/test_teacher_smoke.py::test_smoke_loss_decreases_on_cpu_without_network` · `smoke` |
| E04-REQ-18 | Smoke run ends | `experiments/<run_id>/run.json` holds `command`, `config_sha256`, `seed` 13, `split_manifest_sha256`, `hardware`, `per_query_outputs`, `evidence_label` | `tests/gates/test_teacher_run_record.py::test_teacher_run_record_fields` · `gate` |
| E04-REQ-18 | Same record with `seed` removed | Run-record validation rejects it | `tests/gates/test_teacher_run_record.py::test_teacher_run_record_without_seed_rejected` · `gate` |
| E04-REQ-19 | Fused pool `[B003, B001, B002, B005, B004]`, `rerank_k` = 3, stub teacher scores B001 = 0.9, B003 = 0.5, B002 = 0.1 | Ranked list `[B001, B003, B002, B005, B004]`; `rerank_teacher` appears in stage timings; `degraded` is empty | `tests/integration/test_rerank_stage.py::test_rerank_teacher_orders_top_k_by_score` · `integration` |
| E04-REQ-20 | Property test: pools of 0 to 100 unique product keys with random scores | Output has the same length and the same key set as the input, with no duplicates | `tests/integration/test_rerank_stage.py::test_reranker_output_is_permutation_of_input` · `integration` |
| E04-REQ-20 | Stub scorer also returns a score for `B999`, which is not in the pool | `B999` is absent from the output; output is still a permutation of the input | `tests/unit/test_reranker.py::test_scores_for_unknown_keys_are_ignored` · `unit` |
| E04-REQ-20 | Empty input pool | Empty output list, no error | `tests/unit/test_reranker.py::test_empty_pool_returns_empty` · `unit` |
| E04-REQ-21 | `B002` and `B001` both score 0.5; two repeated calls | Order `B001`, `B002` in both calls | `tests/unit/test_reranker.py::test_equal_scores_tie_break_by_product_key` · `unit` |
| E04-REQ-22 | Fixture rerank deadline 50 ms; stub teacher overruns it on an injected clock | Ranked list equals the fused order `[B003, B001, B002, B005, B004]`; `degraded` == `["no_rerank"]` | `tests/integration/test_rerank_stage.py::test_rerank_deadline_returns_fused_order_no_rerank` · `integration` |
| E04-REQ-23 | Teacher checkpoint folder missing at startup | Pipeline starts; search returns the fused order with `degraded` == `["no_rerank"]` | `tests/integration/test_rerank_stage.py::test_missing_teacher_serves_no_rerank` · `integration` |
| E04-REQ-23 | Teacher manifest `serialization_version` `v2`, serving serializer `v1` | Teacher refused; search returns the fused order with `degraded` == `["no_rerank"]` | `tests/integration/test_rerank_stage.py::test_teacher_serialization_mismatch_serves_no_rerank` · `integration` |
| E04-REQ-24 | `no_rerank` forced; a stub `verify` stage is registered | Every returned result carries the stub's constraint states | `tests/integration/test_rerank_stage.py::test_no_rerank_still_runs_verify_stage` · `integration` |
| E04-REQ-24 | `no_rerank` forced; no `verify` stage built yet | Results carry no constraint states; startup health lists `verify` as absent, not faked | `tests/integration/test_rerank_stage.py::test_no_rerank_without_verify_stage` · `integration` |
| E04-REQ-25 | Startup with the teacher checkpoint missing | Startup health state lists `no_rerank` | `tests/integration/test_rerank_stage.py::test_startup_health_records_no_rerank` · `integration` |
| E04-REQ-26 | Three searches with the forced deadline, then one healthy search | `no_rerank` fallback counter reads 3 after the fallbacks and stays 3 after the healthy search | `tests/integration/test_rerank_stage.py::test_no_rerank_fallback_counter` · `integration` |

Verify: `uv run pytest -m "not needs_data and not slow and not gpu and not bench"` passes on the owner's CPU machine with no network, and its integration output shows the fixture pool reranked to `[B001, B003, B002, B005, B004]` and the forced-deadline search returning `[B003, B001, B002, B005, B004]` with `degraded=["no_rerank"]`.

## References

- parent — docs/bmad/initiative-substituterank/tickets/epic-multi-task-neural-reranking/epic-multi-task-neural-reranking.md, sections Requirements, Epic Map detail, Notes
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, sections Invariants and decisions (AD-3, AD-7, AD-9, AD-14, AD-15, AD-17, AD-19, AD-21), Failure and degradation paths (FP-2), Test architecture
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, sections CT-09, CT-11, CT-14 (E04 stage row)
- plan — docs/plans/TRAINING_PLAN.md, sections 1.3 Class imbalance, 5 Stage 4, 8 Hyperparameter starting points, 9 Required record
- plan — docs/ARCHITECTURE.md, sections 1 Components, 4 Online request path and budgets, 6 Failure and degradation paths

## Notes

- Waits on epic-neural-retrieval-hard-negatives because: the integration tests rerank E03's fused, deduplicated top 100 through the CT-14 `fuse` stage, which E03 entry 5 ("Fused top-100 candidate pool serves with deterministic dedupe and degraded paths") builds; `after` pins `3.5`.
- Assumption: Candidates below `rerank_k` keep their fused order after the reranked block (E04-REQ-19 test); the sources fix "rerank 20–50, return 10" but not the order of the remainder.
- Assumption: `configs/reranker.yaml` starts from TRAINING_PLAN.md §8 pilot values (max length 256–512, LR 1e-5 to 2e-5, effective batch 16–64, 2–3 epochs, AdamW, mixed precision); story 2 tunes them on validation.
- Assumption: The PRD's `src/models/multitask_ranker.py` is the spine's `src/substituterank/models/multitask_ranker.py` (spine Capability map, ARCHITECTURE.md §7).
- Assumption: Fixture values (probabilities, scores, counts, deadlines) are hand-made test inputs, not measurements (D-002).
- Assumption: Risk medium (proposed; the owner decides) — wrong reranker or fallback behaviour corrupts every later B4/B5 number and the demo's degraded path, but all of it is caught by CPU tests before any paid run.
- Decision (2026-12-22): Layout follows the spine capability map with no new abstraction layer: `models/cross_encoder.py` holds the cross-encoder helpers that B-A0 already had (device, pair encoding, batched scoring, CT-05 pair loading, base checkpoint, linear schedule, optimizer step, P-A lines, compute record), moved out of `evaluation/b_a0.py` so B-A0 and the teacher share them; `models/multitask_ranker.py` holds the ranker (shared backbone, [CLS] pooling, ESCI head, optional ranking head), the Σwₖpₖ score, the losses, the samplers and the CT-09 teacher manifest check; `training/train_reranker.py` holds the config check, the training set, the train loop and the CLI. The checkpoint writer (`save_checkpoint`, `list_checkpoints`) is the E03 one from `retrieval/train_biencoder.py`, made public, not copied.
- Decision (2026-12-22): The teacher is served as a new `SearchRequest.system` value `B4` = the RRF pool plus the `rerank_teacher` stage. `RRF` stays retrieval-only, so E03's `fuse` output, its degraded codes and its tests do not change, and "fused retrieval" stays a separate comparable system for story 2 (AD-2: evaluation and serving call the same `fused` path). A pipeline config without `rerank.teacher_dir` has the stage absent (CT-14: absent, not faked), not degraded; a configured teacher that is missing, has an unknown manifest schema, a non-teacher role, another `label_order` or a different `serialization_version` is refused at startup and health lists `no_rerank` (E04-REQ-23, REQ-25). A `B4` request without a loaded teacher, with a scorer error or past `rerank.deadline_ms` returns the fused order with `degraded=["no_rerank"]` and adds one to `fallback_counts["no_rerank"]`.
- Decision (2026-12-22): The rerank deadline is checked after the teacher call on an injectable clock (no thread preemption): a slow teacher still costs its time, but its order is never served late. Preemption and the served deadline value stay with E06/E07; `configs/retrieval.yaml` sets `rerank.deadline_ms: null` (no deadline) so validation evaluation measures quality, not CPU speed.
- Decision (2026-12-22): The `verify` slot is a seam only: `SearchPipeline(verify=...)` takes an optional callable that E05 fills; it runs on every fused / `B4` response, including `no_rerank` ones (E04-REQ-24). `SearchResult.constraints` is optional and stays null without it.
- Decision (2026-12-22): Batches keep each query's judged rows together (queries shuffled per epoch, rows chunked), so L_rank sees same-query pairs without a separate pair sampler; `balanced_sampling` draws batch_size/4 rows of each class instead. The per-epoch order comes from `rng([seed, epoch])` and the torch RNG state is checkpointed, so a resumed run equals an uninterrupted one (E04-REQ-16).
- Decision (2026-12-22): Validation runs at each checkpoint save (P-A nDCG@10 on the reduced US judged lists and Macro-F1 over the same rows); the best checkpoint by `selection.metric` is copied to `models/<artifact_id>/` with its CT-09 manifest. `checkpoint.prune: true` keeps only the best and the last checkpoint (pod disk: a DeBERTa-v3-base checkpoint with optimizer state is ~2.2 GB). `selection.enabled: false` (smoke rung) trains and checkpoints without validation, to measure seconds per step.
- Decision (2026-12-22): Challenge exclusion (E04-REQ-11) drops training rows whose (normalized query text, product_id) matches a CT-16 item candidate, with the E03 query normalizer; CT-16 items carry query text, not ESCI query IDs. With no frozen challenge set the count is 0 and the record says so.
- Decision (2026-12-22): Staged heads (E04-REQ-09) are a config rule: three heads need `parent_run_id`; `[esci]`, `[esci, rank]` and `[constraint]` alone pass the config check. The ranker itself refuses to build the `constraint` head until story 3 adds it.
