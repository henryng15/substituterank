---
id: 1
type: story
title: "B2 bi-encoder trains on CPU and beats or explains B1"
parent: epic-neural-retrieval-hard-negatives
covers: [E03-REQ-01, E03-REQ-02, E03-REQ-03, E03-REQ-04, E03-REQ-05, E03-REQ-06, E03-REQ-07, E03-REQ-08, E03-REQ-09, E03-REQ-10, E03-REQ-11, E03-REQ-12, E03-REQ-13, E03-REQ-14, E03-REQ-15, E03-REQ-16, E03-REQ-17, E03-REQ-18, E03-REQ-19, E03-REQ-20, E03-REQ-21, E03-REQ-22, E03-REQ-23, E03-REQ-24, E03-REQ-25, E03-REQ-26, E03-REQ-27, E03-REQ-28]
okrs: [OKR-1, OKR-2]
invariants: [INV-1, INV-2, INV-3, INV-6, INV-8, INV-10, INV-22, INV-24]
context: [docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, docs/plans/TRAINING_PLAN.md, docs/plans/BENCHMARK_PLAN.md]
after: [epic-evaluation-harness-and-baselines]
refined: false
hitl: false
risk: high
---

<!-- Refined Story draft (headless Sofia run, 2026-12-21): Requirements and Verification written; `refined: true` waits for the owner's approval. Test cases are specifications for bmad-build to write test-first; no test code exists yet. -->

# B2 bi-encoder trains on CPU and beats or explains B1

## Description

The owner fine-tunes one shared BGE-small encoder with masked InfoNCE through the smoke rung and a CPU-sized pilot, indexes the catalog with CT-09 and CT-10 manifests, and reads B2 (experiment A) against B1 on validation P-B. This story opens the E03 trainer, smoke tests and manifests that stories 2–5 extend.

## Requirements

- **E03-REQ-01 — Shared BGE encoder:** The retriever trainer shall fine-tune one shared `BAAI/bge-small-en-v1.5` encoder for queries and products at the revision pinned in config.
- **E03-REQ-02 — Embedding contract:** The bi-encoder shall output 384-dimension L2-normalized float32 vectors and score each query–product pair by inner product.
- **E03-REQ-03 — Contrastive loss:** The retriever trainer shall minimize an InfoNCE multiple-negatives loss over in-batch negatives at the temperature τ set in config.
- **E03-REQ-04 — Positive masking (INV-8):** WHEN a batch holds a product judged positive for query q, the retriever trainer shall remove that product from q's in-batch denominator.
- **E03-REQ-05 — Positive policy recorded (O-04):** The retriever trainer shall copy the positive policy, w_S and the multi-positive form from config into the run record.
- **E03-REQ-06 — Unset policy:** IF the config leaves the positive policy or the multi-positive form unset, THEN the retriever trainer shall stop before step 1 with an error.
- **E03-REQ-07 — Train split only (INV-1):** The training sampler shall draw examples only from query IDs listed in the CT-04 `train` split.
- **E03-REQ-08 — Sampler leak refused (AD-7):** IF the training sampler requests a query outside the CT-04 `train` split, THEN the split loader shall raise an error naming that split.
- **E03-REQ-09 — Frozen split refused (INV-3):** IF the retriever trainer requests labels from `test_official`, `test_unseen_product` or `challenge`, THEN the split loader shall raise an error.
- **E03-REQ-10 — Challenge items excluded (INV-10):** IF a training example's query matches a challenge-set item, THEN the retriever trainer shall stop before step 1 and name the item_id.
- **E03-REQ-11 — One serializer (INV-6, AD-14):** The retriever trainer and the catalog encoder shall build product text only through the CT-05 serializer.
- **E03-REQ-12 — Validation selection (INV-2):** The retriever trainer shall select τ, learning rate, early-stop step and checkpoint by a validation metric named in `selection_reason`.
- **E03-REQ-13 — Smoke rung:** WHEN the smoke rung runs offline on CPU with a tiny random-init model, the retriever trainer shall log a final loss below its first-step loss.
- **E03-REQ-14 — Checkpoint round-trip:** WHEN a saved bi-encoder checkpoint is reloaded, the bi-encoder shall return embeddings identical to the pre-save embeddings for the same inputs.
- **E03-REQ-15 — Checkpoint cadence (AD-21):** The retriever trainer shall write a checkpoint every N steps, with N from config, and at each epoch end.
- **E03-REQ-16 — Resume:** WHEN restarted after an interruption, the retriever trainer shall continue from the last checkpoint's step, optimizer state and data position.
- **E03-REQ-17 — Ladder rung recorded:** The retriever trainer shall record the ladder rung (smoke, pilot or full) and the number of training pairs in every run record.
- **E03-REQ-18 — Seconds per step:** The retriever trainer shall record `seconds_per_step` measured on the run's own hardware in every run record.
- **E03-REQ-19 — Run record (INV-22):** WHEN a training run ends with any outcome, the retriever trainer shall write a CT-11 run record that passes the E02 run-record gate.
- **E03-REQ-20 — Model manifest (CT-09):** WHEN a checkpoint is selected, the retriever trainer shall write a CT-09 manifest with role `bi_encoder`, its embedding dimension, `l2` normalization and `cosine` similarity.
- **E03-REQ-21 — Exact index (CT-10, AD-10):** WHEN a selected checkpoint encodes the CT-03 catalog, the index builder shall write a FAISS flat inner-product index with a CT-10 manifest.
- **E03-REQ-22 — Vector count mismatch:** IF the encoded vector count differs from the CT-03 catalog row count, THEN the index builder shall stop without writing a manifest.
- **E03-REQ-23 — Compatible index loads:** WHEN the pipeline starts with the fine-tuned index and its own encoder, the startup check shall report the dense branch healthy with no `degraded` code.
- **E03-REQ-24 — Artifacts outside git:** The retriever trainer and the index builder shall write checkpoints, embeddings and indexes only under git-ignored paths.
- **E03-REQ-25 (OKR-2) — B2 vs B1 recall:** WHEN B2 is selected, the evaluation run shall report validation P-B Recall@10/50/100 and MRR deltas against B1 with paired-bootstrap 95% CIs.
- **E03-REQ-26 (OKR-1) — B2 vs B1 ranking:** WHEN B2 is selected, the evaluation run shall report validation P-B nDCG@10, nDCG@20 and MAP deltas against B1 with paired-bootstrap 95% CIs.
- **E03-REQ-27 — No-gain error analysis:** IF the B2−B1 Recall@100 paired 95% CI includes zero, THEN the B2 report shall add an error analysis by category and source bucket.
- **E03-REQ-28 — Lower bound labelled:** The P-B report for each E03 system shall mark recall as a lower bound and name the positive policy it used.

## Invariants & Boundaries

- Binding invariants: `INV-1` (query-grouped splits), `INV-2` (validation-only selection), `INV-3` (test opened once), `INV-6` (signal-preserving text), `INV-8` (positives masked), `INV-10` (challenge set never trains), `INV-22` (protocol-labelled numbers), `INV-24` (owner-gated actions: the BGE download and every real pilot run need the owner's approval).
- Must not change: E01's CT-04 split manifest and CT-05 serializer (read only); E02's B0 and B1 single-branch runs, its evaluator and its run-record gate (consumed, not edited).
- Must not change: no pod is rented in this story; the first RunPod run is story 2.

## Verification

Markers follow the spine Test architecture. Cost markers (`needs_data`, `slow`, `gpu`, `bench`) are excluded from the default CPU selection `-m "not needs_data and not slow and not gpu and not bench"`; they run manually after the owner's approval (INV-24). Fixture values are hand-made inputs, not measurements.

Shared fixture F-RET (planned under `tests/fixtures/retrieval/`, hand-made, no real ESCI rows): CT-04 splits `train` = {q1, q2, q5}, `validation` = {q3}, `test_official` = {q4}, `test_unseen_product` = {q6}, `challenge` → CT-16 item `ch-001` with query "usb c cable 100w 2m braided"; six US products p1…p6 keyed (`us`, `P1`…`P6`); q1 judgments p1 E, p2 S, p3 C, p4 I; product p1 serialized from title "100W Braided USB-C Cable" and description "not right-angle".

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E03-REQ-01 | `configs/retrieval.yaml` loaded by the config schema; tiny model built from it | `base_checkpoint` = `BAAI/bge-small-en-v1.5`, `revision` is a 40-character hex SHA, `shared_encoder: true`; the query and product towers are one module object | `tests/unit/test_retrieval_config.py::test_bge_small_shared_encoder_pinned` [`unit`] |
| E03-REQ-01 (real model) | Approved BGE-small download at the pinned revision; 3 fixture texts | Output shape (3, 384) | `tests/training/test_bi_encoder_real_model.py::test_bge_small_outputs_384_dims` [`smoke`, `slow`], manual |
| E03-REQ-02 | Tiny random-init encoder; query "usb c cable 100w" and products p1, p3 | Embeddings are float32; each row has L2 norm 1 ± 1e-6; pair score equals the NumPy cosine to 1e-6 | `tests/unit/test_bi_encoder.py::test_embeddings_l2_normalized_float32_inner_product` [`unit`] |
| E03-REQ-03 | Batch rows (q1, p1), (q2, p2); scores s11 = 0.9, s12 = 0.8, s21 = 0.1, s22 = 0.7; τ = 0.05 from `loss.temperature`; p2 judged I for q1 | q1 row loss = log(1 + e^−2) = 0.1269 ± 1e-4; the loss reads τ from config | `tests/unit/test_contrastive_loss.py::test_infonce_matches_hand_value` [`unit`] |
| E03-REQ-04 | Same batch of 2 queries, but q2's in-batch product p2 is also judged E for q1 | p2 is masked out of q1's denominator: q1 row loss = 0.0 exactly; gradient of q1's row loss with respect to z_p2 is zero; q2 row loss unchanged | `tests/training/test_retriever_smoke.py::test_known_positive_masked_from_in_batch_denominator` [`smoke`] |
| E03-REQ-04 (control) | Same batch; p2 judged I for q1 | p2 stays in q1's denominator: q1 row loss = 0.1269 ± 1e-4 | `tests/training/test_retriever_smoke.py::test_judged_negative_stays_in_denominator` [`smoke`] |
| E03-REQ-04 (policy) | Policy `e_plus_weighted_s`, w_S = 0.5; p2 judged S for q1 | p2 is masked out of q1's denominator (q1 row loss = 0.0) | `tests/training/test_retriever_smoke.py::test_s_positive_masked_under_e_plus_s_policy` [`smoke`] |
| E03-REQ-05 | Config `positive_policy: e_plus_weighted_s`, `w_s: 0.5`, `multi_positive_form: one_row_per_positive`; smoke run | `run.json` holds the three values verbatim | `tests/training/test_retriever_smoke.py::test_positive_policy_copied_to_run_record` [`smoke`] |
| E03-REQ-06 | Config with `positive_policy: null`; second case with `multi_positive_form` missing | Command exits non-zero naming the missing key; step counter 0; no checkpoint folder | `tests/training/test_retriever_smoke.py::test_unset_positive_policy_stops_before_step_1` [`smoke`] |
| E03-REQ-07 | F-RET; one smoke epoch with a spy on the split loader | Every sampled example has query_id in {q1, q2, q5}; the spy records zero sampler label reads for `validation` or any frozen split | `tests/gates/test_frozen_split_guard.py::test_retriever_sampler_reads_train_split_only` [`gate`] |
| E03-REQ-08 | Training input with one q3 (validation) example; second case with one q4 (test_official) example | Split loader raises `SplitAccessError` naming `validation`, then `test_official`; no step runs | `tests/gates/test_frozen_split_guard.py::test_retriever_sampler_raises_on_non_train_query` [`gate`] |
| E03-REQ-09 | Trainer early-stop metric pointed at `test_official`, `test_unseen_product`, `challenge` (parametrized) | Split loader raises `FrozenSplitError` for each of the three; the run record is not marked complete | `tests/gates/test_frozen_split_guard.py::test_retriever_trainer_refuses_frozen_splits` [`gate`] |
| E03-REQ-10 | F-RET training input adds q5 = "USB-C cable 100W 2m braided", which normalizes to `ch-001`'s query | Trainer exits before step 1 with an error naming `ch-001`; no checkpoint | `tests/gates/test_challenge_exclusion.py::test_retriever_trainer_stops_on_challenge_query` [`gate`] |
| E03-REQ-11 | Spy around the CT-05 `serialize()`; smoke training plus catalog encoding of p1…p6 | 6 of 6 product texts come from `serialize()`; "100W" and "not" reach the tokenizer for p1; CT-09 and CT-10 `serialization_version` = `v1` | `tests/training/test_retriever_smoke.py::test_product_text_only_via_ct05_serializer` [`smoke`] |
| E03-REQ-12 | Stub evaluator returns validation Recall@100 0.40 / 0.55 / 0.50 for checkpoints at steps 2 / 4 / 5 | `selected_checkpoint` = step 4; `selection_reason` names `validation` and `Recall@100` | `tests/training/test_retriever_smoke.py::test_checkpoint_selected_on_validation_metric` [`smoke`] |
| E03-REQ-12 (failure) | Hand-edited `run.json` whose `selection_reason` names a `test_official` metric | E02 run-record gate rejects it | `tests/gates/test_run_record.py::test_selection_reason_on_test_split_rejected` [`gate`] |
| E03-REQ-13 | Tiny random-init 2-layer encoder (hidden 32), fixture tokenizer, 8 (q, p⁺) pairs, batch 4, 20 steps, seed 13, network blocked | Logged final loss < first-step loss; zero network calls; CPU device | `tests/training/test_retriever_smoke.py::test_loss_decreases_on_tiny_batch` [`smoke`] |
| E03-REQ-14 | Tiny model after 5 steps saved, reloaded into a new object | Embeddings of 3 fixture texts are bit-identical (`torch.equal`) before and after | `tests/training/test_retriever_smoke.py::test_checkpoint_save_reload_identical_embeddings` [`smoke`] |
| E03-REQ-15 | N = 2; one epoch of 5 steps | Checkpoints exist for steps 2, 4 and 5 (epoch end), and no others | `tests/training/test_retriever_smoke.py::test_checkpoint_every_n_steps_and_epoch_end` [`smoke`] |
| E03-REQ-16 | Run A: 6 uninterrupted steps, seed 13. Run B: same config, exception injected at step 5 after the step-4 checkpoint, then restarted | Run B logs `resumed_from_step: 4`; its final weights, optimizer state and sampler position equal run A's (`torch.equal`) | `tests/training/test_retriever_smoke.py::test_resume_after_interruption_matches_uninterrupted_run` [`smoke`] |
| E03-REQ-17 | Smoke run on 8 pairs; second record with `rung: medium` | `run.json` has `rung: smoke`, `n_train_pairs: 8`; the gate rejects a rung outside {smoke, pilot, full} | `tests/training/test_retriever_smoke.py::test_run_record_carries_rung_and_pair_count` [`smoke`] |
| E03-REQ-17 (pilot) | Owner-approved CPU pilot on real ESCI | `run.json` shows `rung: pilot` and its pair count (the source range is 50,000–100,000) | Manual review of `experiments/<run-id>/run.json` [`needs_data`, `slow`] |
| E03-REQ-18 | Smoke run | `seconds_per_step` > 0; `hardware` names CPU model, logical CPUs and RAM | `tests/training/test_retriever_smoke.py::test_seconds_per_step_recorded_with_hardware` [`smoke`] |
| E03-REQ-19 | (a) Successful smoke run. (b) Smoke run forced to raise at step 3 | (a) `run.json` passes E02's run-record validator. (b) `run.json` still exists with `outcome: failed` and passes the validator | `tests/training/test_retriever_smoke.py::test_run_record_written_on_success_and_failure` [`smoke`] |
| E03-REQ-20 | Selected smoke checkpoint | `MANIFEST.json`: role `bi_encoder`, `embedding_dim` = model output dim, `normalization: l2`, `similarity: cosine`, base revision, `run_id`, `split_manifest_sha256` = F-RET CT-04 hash, `serialization_version: v1`, `files[]` SHA-256 = files on disk | `tests/training/test_retriever_smoke.py::test_ct09_manifest_fields` [`smoke`] |
| E03-REQ-21 | F-RET catalog p1…p6 encoded by the tiny model | FAISS `IndexFlatIP` with `ntotal` 6; CT-10: `index_kind: vector`, `index_type: flat_ip`, `distance: inner_product`, `normalization: l2`, `n_items: 6`, `catalog_sha256` = F-RET CT-03 hash, `id_map` rows → (`us`, `P1`…`P6`) with matching `id_map_sha256`; p3's own vector returns p3 at rank 1 | `tests/unit/test_vector_index.py::test_flat_ip_index_and_ct10_manifest` [`unit`] |
| E03-REQ-22 | Stub encoder returns 5 vectors for the 6-product catalog | Builder exits non-zero naming 5 vs 6; no `MANIFEST.json` in the index folder | `tests/unit/test_vector_index.py::test_vector_count_mismatch_writes_no_manifest` [`unit`] |
| E03-REQ-23 | E02 `SearchPipeline.from_config` with the F-RET fine-tuned encoder and its own index | Health `degraded` = []; dense branch healthy; `artifacts` lists both IDs; query "usb c cable" returns fixture products | `tests/integration/test_pipeline_dense_branch.py::test_finetuned_index_loads_healthy` [`integration`] |
| E03-REQ-24 | `git check-ignore` on `models/x`, `checkpoints/x`, `indexes/x/MANIFEST.json`, `experiments/r1/checkpoints/x` and the configured embeddings path | Every path is ignored; the trainer's and index builder's output roots all sit under these | `tests/gates/test_artifact_paths.py::test_e03_artifacts_git_ignored` [`gate`] |
| E03-REQ-25 | Fixture CT-12 per-query files for B1 and B2 over 3 validation queries; B2 ranks the E product higher on all 3 | CT-13 `comparisons[]` rows B2 vs B1 for Recall@10, @50, @100 and MRR with `delta`, `ci95_low`, `ci95_high`, `n_resamples` ≥ 1,000, `paired: true`; protocol `P-B`, split `validation` | `tests/integration/test_retriever_eval_report.py::test_b2_vs_b1_recall_paired_ci` [`integration`] |
| E03-REQ-25 (real) | Owner-approved pilot B2 and E02's B1 on the real validation split | Report rows as above; values enter evidence docs only from this run, with command, config, seed, split hash, hardware and per-query path | Manual evaluation command [`needs_data`, `slow`] |
| E03-REQ-26 | Same fixture as E03-REQ-25 | Comparison rows for nDCG@10, nDCG@20 and MAP with paired CIs, using gains 1.0 / 0.1 / 0.01 / 0 | `tests/integration/test_retriever_eval_report.py::test_b2_vs_b1_ranking_paired_ci` [`integration`] |
| E03-REQ-27 | (a) B2 and B1 per-query outputs identical (delta 0, CI [0, 0]). (b) B2 better on all 3 queries | (a) Report holds `error_analysis` with `by_category` and `by_source_bucket`; without it the report builder fails. (b) Report is valid without an error analysis | `tests/integration/test_retriever_eval_report.py::test_no_gain_requires_error_analysis` [`integration`] |
| E03-REQ-28 | B2 P-B report built from the fixture | Header has `recall_is_lower_bound: true` and `positive_policy` equal to the config value | `tests/integration/test_retriever_eval_report.py::test_pb_report_marks_lower_bound_and_policy` [`integration`] |

Verify: On local CPU the owner runs the smoke and pilot commands: each `experiments/<run-id>/run.json` shows rung, seconds/step, positive policy and a validation `selection_reason`; `SearchPipeline` loads the fine-tuned index with no `degraded` code; the validation P-B report shows B2 vs B1 with paired 95% CIs, or an error analysis when the CI includes zero.

## References

- parent — docs/bmad/initiative-substituterank/tickets/epic-neural-retrieval-hard-negatives/epic-neural-retrieval-hard-negatives.md, sections Requirements (E03-REQ-01 … E03-REQ-28), Notes
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, AD-6, AD-7, AD-8, AD-9, AD-10, AD-14, AD-17, AD-19, AD-21; section Test architecture
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, CT-04, CT-05, CT-09, CT-10, CT-11, CT-12, CT-13, CT-14
- plan — docs/plans/TRAINING_PLAN.md, sections 3 Stage 2 (3.1–3.3), 8 Hyperparameters, 8.1 Scale-up ladder, 9 Required record
- plan — docs/plans/BENCHMARK_PLAN.md, sections 1 Protocols (P-B), 5.1–5.2 Metrics, 6 Statistics
- plan — docs/plans/BUILD_PLAN.md, section 2 Milestones (S2)

## Notes

- Unknown: O-04: which retrieval positive policy does the owner choose (E only / E + S equally / E + S with w_S chosen on validation)?
- Open question: O-04 detail — under "E only", is an in-batch S product masked or kept as a negative in that query's denominator? The E03-REQ-04 rows test E and the E + S policy only; a row for "E only" is added once answered (epic Notes).
- Open question: Multi-positive numerator vs one row per positive, w_S value, BGE query prefix — E03 arch-epic at S2 start, after O-04 (spine deferred decisions).
- Waits on epic-evaluation-harness-and-baselines because: B1 and its exact index, the P-B evaluator, paired bootstrap, the CT-12/CT-13 report builder, the run-record gate and the `SearchPipeline` skeleton come from E02. Repoint to E02's S1 entry once it exists.
- Assumption: The pilot runs on local CPU (D-013 "CPU-sized pilots"); if the owner wants a GPU pilot, it moves to story 2 under the guardrails.
- Assumption: The Sentence Transformers multiple-negatives loss is used only if it supports per-query positive masking; the exact API is pinned in S2 (Epic Map detail).
- Assumption: Hyperparameter starts (max length 128–256, LR 2e-5, effective batch 64–128, 2–3 trial epochs, AdamW, mixed precision on GPU) live in `configs/retrieval.yaml` (AD-17); they are starts, not tuned values.
- Risk: high — every later E03 and E04 result inherits this story's masking, split guard and manifests. Extra check: before the first real pilot, a reviewer recomputes the masked and unmasked q1 losses of the F-RET batch by hand and compares them with the smoke test values.
- Decision (2026-12-22): simplest design that meets E03-REQ-01 … REQ-28. (1) A plain PyTorch loop over one shared Hugging Face `AutoModel` replaces Sentence Transformers: its multiple-negatives losses cannot mask judged positives per query, and its Trainer cannot resume bit-exactly at our data position (E03-REQ-16). The loss is `masked_infonce(scores, mask, τ)` on cosine scores; masked cells get `-inf` through `masked_fill`, so their gradient is zero. (2) Only `multi_positive_form: one_row_per_positive` is built; any other value stops before step 1 until the E03 arch-epic picks otherwise. Rows per policy: `e_only` = E rows; `e_plus_s` = E and S rows, weight 1; `e_plus_weighted_s` = E rows weight 1 and S rows weight w_S (w_S = 0 drops S rows). Under all three policies every in-batch product judged E or S for a row's query leaves that row's denominator, so an S product is never a negative for its own query (as E03-REQ-43 for the miner); O-04's "E only" detail can flip this later. (3) Code lives in `retrieval/train_biencoder.py` (train, resume, select, CT-09, CT-10) and `retrieval/b2_report.py` (B2 vs B1), with `configs/b2.yaml`; `Encoder` in `retrieval/dense.py` gains a `device` argument and a shared `pool()` so the trainer and the index use one pooling. (4) Checkpoints are selected after training: each candidate (`selection.checkpoints: all` or `epoch_end`) encodes the full CT-03 catalog and runs validation P-B; the best candidate's vectors become the CT-10 index, with no second encode. τ and learning rate are chosen across runs by the same recorded validation metric; no sweep runner is built. (5) `SearchPipeline` is not edited: B2 serves through its dense branch loaded from `configs/b2.yaml`, and CT-12 lines are relabelled `B2` (`SearchRequest.system` gains B2/B3 in story 5, fusion). (6) The rung and positive-policy fields are checked by a trainer-side record check on top of E02's run-record gate, which is consumed and not edited. (7) Tests reuse the esci_tiny S1 workspace (its query 1 is the F-RET challenge query) instead of a new `tests/fixtures/retrieval/` folder, and hand-made score matrices for the loss rows. (8) B2 keeps B1's BGE query prefix, so B2 − B1 measures fine-tuning only.
