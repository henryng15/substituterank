# Test Plan: SubstituteRank

Status: TARGET_ONLY. These are test **specifications** compiled from the BMAD Refined Stories under [docs/bmad/initiative-substituterank/tickets/](../bmad/initiative-substituterank/tickets/). No test code exists yet; `bmad-build` writes each test first, then the code. Fixture values, inputs and expected outputs live in each story's Verification table; this file is the index. Regenerate it with `python3 scripts/build_test_plan.py` after any story changes.

Compiled 2026-12-21.

## 1. How tests run

Markers come from the architecture spine (test architecture section). Default CI on CPU runs `unit`, `fixture`, `smoke`, `api` and `integration` tests on hand-made fixtures only. Cost markers gate the rest:

| Marker | Meaning | Runs in default CI |
|---|---|---|
| `unit` | pure function, no I/O | yes | 
| `data` | data contract, schema or leakage check | yes | 
| `fixture` | uses a hand-made tiny fixture | yes | 
| `smoke` | end-to-end on fixtures in seconds | yes | 
| `integration` | several stages together | yes | 
| `api` | FastAPI `/search`, `/health` | yes | 
| `gate` | milestone gate or freeze check | no | 
| `needs_data` | needs approved ESCI/MAVE downloads | no | 
| `slow` | minutes or more | no | 
| `gpu` | needs a GPU (RunPod, D-013) | no | 
| `bench` | latency benchmark on the serving machine | no | 
| `manual` | owner check, no pytest | no | 

Rows without a pytest node id (manual or owner checks): 13.

## 2. Summary

| Epic | Stories | Test cases |
|---|---|---|
| E01 Data foundation and splits | 3 | 78 |
| E02 Evaluation harness and baselines | 4 | 121 |
| E03 Neural retrieval with constraint-aware hard negatives | 5 | 95 |
| E04 Multi-task neural reranking | 3 | 105 |
| E05 Constraint intelligence and challenge set | 5 | 97 |
| E06 Efficient inference — distillation, calibration and cascade | 3 | 72 |
| E07 Serving, demo and research report | 3 | 85 |
| E08 Stretch extensions | 0 | 0 |
| **Total** | **26** | **653** |

Marker counts (a test can carry several): `unit` 231, `data` 48, `fixture` 86, `smoke` 37, `integration` 127, `api` 20, `gate` 178, `needs_data` 48, `slow` 32, `gpu` 7, `bench` 5, `manual` 9.

Planned test files: 169.

## 3. Planned test files

| File | Cases |
|---|---|
| `tests/api/test_bounds.py` | 4 |
| `tests/api/test_errors.py` | 2 |
| `tests/api/test_health.py` | 1 |
| `tests/api/test_openapi.py` | 1 |
| `tests/api/test_search.py` | 9 |
| `tests/api/test_violation_policy.py` | 2 |
| `tests/bench/test_pf_final.py` | 1 |
| `tests/bench/test_pf_replay.py` | 1 |
| `tests/data/test_attribute_store.py` | 1 |
| `tests/data/test_constraint_training_set.py` | 8 |
| `tests/data/test_data_contract.py` | 4 |
| `tests/data/test_leakage.py` | 8 |
| `tests/data/test_preprocess.py` | 10 |
| `tests/data/test_raw_manifest.py` | 1 |
| `tests/data/test_real_contracts.py` | 1 |
| `tests/data/test_s0_profile.py` | 6 |
| `tests/data/test_splits.py` | 8 |
| `tests/data/test_teacher_training_set.py` | 1 |
| `tests/gates/test_artifact_paths.py` | 1 |
| `tests/gates/test_ba0_runs.py` | 1 |
| `tests/gates/test_baseline_runs.py` | 1 |
| `tests/gates/test_cards.py` | 2 |
| `tests/gates/test_challenge_exclusion.py` | 2 |
| `tests/gates/test_challenge_freeze.py` | 10 |
| `tests/gates/test_challenge_never_trains.py` | 3 |
| `tests/gates/test_completion_tracker.py` | 1 |
| `tests/gates/test_docs_layout.py` | 1 |
| `tests/gates/test_docs_links.py` | 1 |
| `tests/gates/test_evidence_rows.py` | 1 |
| `tests/gates/test_final_opening.py` | 5 |
| `tests/gates/test_final_tables.py` | 14 |
| `tests/gates/test_frozen_guard.py` | 10 |
| `tests/gates/test_frozen_guard_cascade.py` | 1 |
| `tests/gates/test_frozen_guard_distill.py` | 1 |
| `tests/gates/test_frozen_split_guard.py` | 4 |
| `tests/gates/test_head2_report_rules.py` | 3 |
| `tests/gates/test_head2_reports.py` | 6 |
| `tests/gates/test_independence.py` | 1 |
| `tests/gates/test_ladder_gate.py` | 1 |
| `tests/gates/test_llm_drafts_train_only.py` | 1 |
| `tests/gates/test_pd_report.py` | 9 |
| `tests/gates/test_pf_frozen_guard.py` | 1 |
| `tests/gates/test_pf_hardware_gate.py` | 1 |
| `tests/gates/test_pf_report_labels.py` | 1 |
| `tests/gates/test_pod_gate.py` | 2 |
| `tests/gates/test_readme_quickstart.py` | 3 |
| `tests/gates/test_report_build.py` | 23 |
| `tests/gates/test_report_builder.py` | 13 |
| `tests/gates/test_report_real.py` | 1 |
| `tests/gates/test_reproducibility.py` | 6 |
| `tests/gates/test_claims_check.py` | 4 |
| `tests/gates/test_router_gate.py` | 1 |
| `tests/gates/test_run_record.py` | 4 |
| `tests/gates/test_run_record_gate.py` | 2 |
| `tests/gates/test_runpod_guard.py` | 2 |
| `tests/gates/test_s0_note.py` | 7 |
| `tests/gates/test_secret_leak.py` | 1 |
| `tests/gates/test_secrets.py` | 1 |
| `tests/gates/test_teacher_cache_guard.py` | 1 |
| `tests/gates/test_teacher_reports.py` | 6 |
| `tests/gates/test_teacher_run_record.py` | 5 |
| `tests/gates/test_teacher_runs.py` | 6 |
| `tests/gates/test_teacher_split_access.py` | 1 |
| `tests/gates/test_training_instructions.py` | 2 |
| `tests/integration/test_abc_report.py` | 7 |
| `tests/integration/test_api_determinism.py` | 1 |
| `tests/integration/test_api_failure_paths.py` | 8 |
| `tests/integration/test_b0_bm25.py` | 2 |
| `tests/integration/test_b1_exact.py` | 2 |
| `tests/integration/test_ba0_report.py` | 1 |
| `tests/integration/test_cascade.py` | 4 |
| `tests/integration/test_degraded_paths.py` | 5 |
| `tests/integration/test_demo_gate.py` | 9 |
| `tests/integration/test_head2_boundary.py` | 2 |
| `tests/integration/test_metrics_3q_fixture.py` | 1 |
| `tests/integration/test_mining_bm25_source.py` | 1 |
| `tests/integration/test_mining_dense_rounds.py` | 2 |
| `tests/integration/test_onnx_export.py` | 1 |
| `tests/integration/test_pf_replay.py` | 5 |
| `tests/integration/test_pf_sweep.py` | 2 |
| `tests/integration/test_pipeline_constraints.py` | 15 |
| `tests/integration/test_pipeline_degraded_retrieval.py` | 6 |
| `tests/integration/test_pipeline_dense_branch.py` | 1 |
| `tests/integration/test_pipeline_retrieval_fusion.py` | 3 |
| `tests/integration/test_pipeline_skeleton.py` | 6 |
| `tests/integration/test_pooled_audit.py` | 7 |
| `tests/integration/test_precision_table.py` | 2 |
| `tests/integration/test_protocols.py` | 13 |
| `tests/integration/test_rerank_stage.py` | 9 |
| `tests/integration/test_retriever_eval_report.py` | 7 |
| `tests/integration/test_s1_benchmark.py` | 3 |
| `tests/integration/test_student_index.py` | 1 |
| `tests/training/test_ba0_smoke.py` | 5 |
| `tests/training/test_bi_encoder_real_model.py` | 1 |
| `tests/training/test_distill_bi.py` | 1 |
| `tests/training/test_distill_ce.py` | 1 |
| `tests/training/test_distill_resume.py` | 1 |
| `tests/training/test_distill_selection.py` | 1 |
| `tests/training/test_distill_smoke.py` | 1 |
| `tests/training/test_retriever_gpu.py` | 1 |
| `tests/training/test_retriever_smoke.py` | 16 |
| `tests/training/test_teacher_cache.py` | 1 |
| `tests/training/test_teacher_gpu.py` | 2 |
| `tests/training/test_teacher_smoke.py` | 6 |
| `tests/training/test_train_attributes.py` | 3 |
| `tests/unit/challenge/test_extraction_eval.py` | 4 |
| `tests/unit/challenge/test_generator.py` | 3 |
| `tests/unit/challenge/test_items.py` | 1 |
| `tests/unit/constraints/test_evaluator.py` | 11 |
| `tests/unit/constraints/test_product_rules.py` | 2 |
| `tests/unit/constraints/test_query_rules.py` | 9 |
| `tests/unit/constraints/test_schema.py` | 5 |
| `tests/unit/constraints/test_units.py` | 5 |
| `tests/unit/models/test_attribute_extractor.py` | 5 |
| `tests/unit/test_ablation_parity.py` | 2 |
| `tests/unit/test_api_imports.py` | 2 |
| `tests/unit/test_bi_encoder.py` | 1 |
| `tests/unit/test_bootstrap.py` | 4 |
| `tests/unit/test_budget.py` | 1 |
| `tests/unit/test_calibration.py` | 6 |
| `tests/unit/test_cascade_report.py` | 3 |
| `tests/unit/test_classification_metrics.py` | 3 |
| `tests/unit/test_config.py` | 2 |
| `tests/unit/test_constraint_head.py` | 1 |
| `tests/unit/test_constraint_metrics.py` | 5 |
| `tests/unit/test_contrastive_loss.py` | 1 |
| `tests/unit/test_demo_static.py` | 3 |
| `tests/unit/test_distill_losses.py` | 3 |
| `tests/unit/test_download.py` | 2 |
| `tests/unit/test_download_gate.py` | 2 |
| `tests/unit/test_freeze.py` | 1 |
| `tests/unit/test_hardware_probe.py` | 3 |
| `tests/unit/test_import_boundary.py` | 1 |
| `tests/unit/test_independence.py` | 1 |
| `tests/unit/test_index_manifest.py` | 2 |
| `tests/unit/test_index_recall.py` | 1 |
| `tests/unit/test_latency_trace.py` | 1 |
| `tests/unit/test_manifest_check.py` | 2 |
| `tests/unit/test_manifest_readers.py` | 1 |
| `tests/unit/test_mining_rounds.py` | 3 |
| `tests/unit/test_multitask_ranker.py` | 5 |
| `tests/unit/test_negative_miner.py` | 11 |
| `tests/unit/test_pareto.py` | 3 |
| `tests/unit/test_pf_config.py` | 1 |
| `tests/unit/test_pf_imports.py` | 1 |
| `tests/unit/test_pf_metrics.py` | 5 |
| `tests/unit/test_precision_table.py` | 1 |
| `tests/unit/test_ranking_metrics.py` | 14 |
| `tests/unit/test_raw_loader.py` | 1 |
| `tests/unit/test_reranker.py` | 3 |
| `tests/unit/test_retention.py` | 2 |
| `tests/unit/test_retrieval_config.py` | 1 |
| `tests/unit/test_router_signals.py` | 1 |
| `tests/unit/test_rrf_fusion.py` | 5 |
| `tests/unit/test_run_record.py` | 4 |
| `tests/unit/test_runpod_credentials.py` | 1 |
| `tests/unit/test_runpod_guard.py` | 7 |
| `tests/unit/test_scaffold.py` | 8 |
| `tests/unit/test_seeding.py` | 1 |
| `tests/unit/test_serialize.py` | 6 |
| `tests/unit/test_teacher_cache.py` | 2 |
| `tests/unit/test_teacher_config.py` | 7 |
| `tests/unit/test_teacher_losses.py` | 14 |
| `tests/unit/test_teacher_manifest.py` | 1 |
| `tests/unit/test_teacher_selection.py` | 15 |
| `tests/unit/test_text_normalize.py` | 2 |
| `tests/unit/test_threshold_selector.py` | 3 |
| `tests/unit/test_tracking.py` | 2 |
| `tests/unit/test_vector_index.py` | 2 |

## 4. Catalog by epic and story

### E01 Data foundation and splits

#### 1.1 S0 note from an approved, hashed ESCI snapshot

Story: [story-s0-note-from-an-approved-hashed-esci-snapshot.md](../bmad/initiative-substituterank/tickets/epic-data-foundation-and-splits/tickets/story-s0-note-from-an-approved-hashed-esci-snapshot.md). After: []. Owner step: yes.

| Case | Check method |
|---|---|
| E01-REQ-01 | `tests/unit/test_scaffold.py::test_package_imports_from_src_layout [unit]` |
| E01-REQ-02 | `tests/unit/test_scaffold.py::test_markers_registered [unit]` |
| E01-REQ-03 | `tests/unit/test_scaffold.py::test_unregistered_marker_fails [unit]` |
| E01-REQ-04 | `tests/unit/test_scaffold.py::test_default_selection_blocks_network [unit]` |
| E01-REQ-05 | `tests/unit/test_scaffold.py::test_data_root_is_fixture_dir [unit]` |
| E01-REQ-06 | `tests/unit/test_scaffold.py::test_gitignore_blocks_artifacts [unit]` |
| E01-REQ-07 | `tests/unit/test_scaffold.py::test_gitignore_keeps_hand_made_data [unit]` |
| E01-REQ-08 | `tests/unit/test_scaffold.py::test_no_tensorserve_dependency [unit]` |
| E01-REQ-09 | `tests/unit/test_config.py::test_config_hash_is_key_order_independent [unit]` |
| E01-REQ-10 | `tests/unit/test_seeding.py::test_same_seed_same_draws [unit]` |
| E01-REQ-11 | `tests/unit/test_run_record.py::test_writer_emits_ct11_fields [unit]` |
| E01-REQ-12 | `tests/unit/test_run_record.py::test_writer_rejects_missing_seed [unit]` |
| E01-REQ-13 | `tests/unit/test_run_record.py::test_writer_handles_repo_without_commits [unit]` |
| E01-REQ-14 | `tests/unit/test_run_record.py::test_secret_never_written [unit]` |
| E01-REQ-15 | `tests/unit/test_tracking.py::test_adapter_mirrors_params_and_metrics [unit]` |
| E01-REQ-16 | `tests/unit/test_tracking.py::test_backend_failure_keeps_run_record [unit]` |
| E01-REQ-17 | `tests/unit/test_hardware_probe.py::test_probe_records_host_fields [unit]` |
| E01-REQ-18 | `tests/unit/test_hardware_probe.py::test_probe_records_visible_gpu [unit]` |
| E01-REQ-19 | `tests/unit/test_hardware_probe.py::test_probe_without_nvidia_smi [unit]` |
| E01-REQ-20 | `tests/gates/test_s0_note.py::test_python_pin_recorded [gate]`; real note `[gate, needs_data]` |
| E01-REQ-21 | `tests/gates/test_s0_note.py::test_license_table_complete [gate]` |
| E01-REQ-22 | `tests/gates/test_s0_note.py::test_unconfirmed_license_blocks_download [gate]` |
| E01-REQ-23 | `tests/unit/test_download.py::test_download_refuses_without_approval [unit]` |
| E01-REQ-24 | `tests/unit/test_download.py::test_manifest_written_after_download [unit]` |
| E01-REQ-24 (real) | `tests/data/test_raw_manifest.py::test_real_esci_hashes_match_manifest [data, needs_data]` |
| E01-REQ-25 | `tests/unit/test_raw_loader.py::test_hash_mismatch_stops [unit]` |
| E01-REQ-26 | `tests/data/test_s0_profile.py::test_us_counts_on_fixture [data]` |
| E01-REQ-26 (real) | `tests/data/test_s0_profile.py::test_real_counts_reported_beside_published [data, needs_data]` |
| E01-REQ-27 | `tests/data/test_s0_profile.py::test_discrepancy_fields_on_fixture [data]` |
| E01-REQ-28 | `tests/data/test_s0_profile.py::test_raw_label_distribution_on_fixture [data]` |
| E01-REQ-29 | `tests/data/test_s0_profile.py::test_source_values_on_fixture [data]` |
| E01-REQ-30 | `tests/data/test_s0_profile.py::test_embedding_storage_budget [data]` |
| E01-REQ-31 | `tests/unit/test_budget.py::test_pilot_steps_per_epoch [unit]`; `tests/gates/test_s0_note.py::test_pilot_budget_row [gate]` |
| E01-REQ-32 (OKR-8) | `tests/gates/test_s0_note.py::test_latency_budget_recorded [gate]` |
| E01-REQ-33 | `tests/gates/test_s0_note.py::test_compute_decision_recorded [gate]` |
| E01-REQ-34 | `tests/gates/test_s0_note.py::test_no_open_decision_blocks_s1 [gate]`; real note `[gate, needs_data]` |
| E01-REQ-35 (OKR-11) | `tests/gates/test_s0_note.py::test_every_number_cites_run_id [gate]`; real note `[gate, needs_data]` |

#### 1.2 Raw ESCI files rebuild into clean US examples and catalog

Story: [story-raw-esci-files-rebuild-into-clean-us-examples-and-catalog.md](../bmad/initiative-substituterank/tickets/epic-data-foundation-and-splits/tickets/story-raw-esci-files-rebuild-into-clean-us-examples-and-catalog.md). After: [1]. Owner step: no.

| Case | Check method |
|---|---|
| E01-REQ-36 | `tests/data/test_preprocess.py::test_only_us_rows_written [data]` |
| E01-REQ-37 | `tests/data/test_data_contract.py::test_non_us_row_fails_build [data]` |
| E01-REQ-38 | `tests/data/test_preprocess.py::test_join_uses_locale_and_product_id [data]` |
| E01-REQ-39 | `tests/data/test_data_contract.py::test_missing_product_fails_build [data]` |
| E01-REQ-40 | `tests/data/test_preprocess.py::test_exact_duplicate_removed [data]` |
| E01-REQ-41 | `tests/data/test_preprocess.py::test_conflict_rule_majority [data]`; `::test_conflict_rule_drop [data]`; `::test_majority_tie_drops_pair [data]` |
| E01-REQ-42 | `tests/unit/test_config.py::test_conflict_rule_must_be_drop_or_majority [unit]` |
| E01-REQ-43 | `tests/data/test_data_contract.py::test_label_outside_esci_fails_build [data]` |
| E01-REQ-44 | `tests/data/test_preprocess.py::test_data_quality_report_on_fixture [data]` |
| E01-REQ-45 | `tests/unit/test_text_normalize.py::test_html_normalization [unit]` |
| E01-REQ-46 | `tests/unit/test_text_normalize.py::test_signal_tokens_survive [unit]` |
| E01-REQ-47 | `tests/data/test_data_contract.py::test_signal_loss_fails_build [data]` |
| E01-REQ-48 | `tests/unit/test_serialize.py::test_field_order_v1 [unit]` |
| E01-REQ-49 | `tests/unit/test_serialize.py::test_empty_field_omitted [unit]` |
| E01-REQ-50 | `tests/unit/test_serialize.py::test_title_only_variant [unit]` |
| E01-REQ-51 | `tests/unit/test_serialize.py::test_truncation_priority [unit]` |
| E01-REQ-52 | `tests/unit/test_serialize.py::test_serialization_version_stamped [unit]` |
| E01-REQ-53 | `tests/unit/test_serialize.py::test_unknown_serialization_version_raises [unit]` |
| E01-REQ-54 (OKR-2) | `tests/data/test_preprocess.py::test_catalog_holds_every_us_product [data]` |
| E01-REQ-55 | `tests/data/test_preprocess.py::test_candidate_groups [data]` |
| E01-REQ-56 | `tests/data/test_preprocess.py::test_source_attached [data]` |
| E01-REQ-57 | `tests/data/test_preprocess.py::test_processed_label_distribution [data]` |
| INV-22 | `tests/data/test_preprocess.py::test_preprocess_run_record_provenance [data]` |
| E01-REQ-36 … E01-REQ-57 (real) | `tests/data/test_real_contracts.py::test_real_processed_tables_pass_contracts [data, needs_data]` |

#### 1.3 Frozen split manifest rebuilds leakage-free from raw files

Story: [story-frozen-split-manifest-rebuilds-leakage-free-from-raw-files.md](../bmad/initiative-substituterank/tickets/epic-data-foundation-and-splits/tickets/story-frozen-split-manifest-rebuilds-leakage-free-from-raw-files.md). After: [2]. Owner step: no.

| Case | Check method |
|---|---|
| E01-REQ-58 | `tests/data/test_splits.py::test_official_test_unchanged [data]` |
| E01-REQ-59 | `tests/data/test_splits.py::test_validation_is_query_grouped_ten_percent [data]` |
| E01-REQ-60 | `tests/data/test_splits.py::test_near_duplicates_share_split [data]` |
| E01-REQ-61 | `tests/data/test_splits.py::test_cross_boundary_cluster_keeps_test_side [data]` |
| E01-REQ-62 | `tests/data/test_splits.py::test_unseen_product_split [data]` |
| E01-REQ-63 (OKR-1) | `tests/data/test_splits.py::test_manifest_fields_per_split [data]` |
| E01-REQ-64 | `tests/data/test_splits.py::test_manifest_hash_recomputes [data]` |
| E01-REQ-65 | `tests/data/test_splits.py::test_frozen_flags [data]` |
| E01-REQ-66 | `tests/unit/test_manifest_readers.py::test_unknown_schema_version_stops [unit]` |
| E01-REQ-67 | `tests/data/test_leakage.py::test_query_in_two_splits_fails [data]`; `::test_cluster_across_splits_fails [data]` |
| E01-REQ-67 (real) | `tests/data/test_leakage.py::test_real_splits_leakage_free [data, needs_data]` |
| E01-REQ-68 | `tests/data/test_leakage.py::test_row_carved_validation_fails [data]` |
| E01-REQ-69 | `tests/data/test_leakage.py::test_unseen_product_leakage_guards [data]` |
| E01-REQ-70 | `tests/data/test_leakage.py::test_trec_overlap_guard [data]` |
| E01-REQ-71 | `tests/gates/test_reproducibility.py::test_fixture_rebuild_reproduces_hashes [gate]` |
| E01-REQ-71 (real) | `tests/gates/test_reproducibility.py::test_real_rebuild_reproduces_hashes [gate, needs_data, slow]` |
| E01-REQ-72 (OKR-11) | `tests/gates/test_reproducibility.py::test_real_rebuild_records_measured_evidence [gate, needs_data, slow]` |

### E02 Evaluation harness and baselines

#### 2.1 Evaluator matches hand calculations and guards the frozen tests

Story: [story-evaluator-matches-hand-calculations-and-guards-the-frozen-te.md](../bmad/initiative-substituterank/tickets/epic-evaluation-harness-and-baselines/tickets/story-evaluator-matches-hand-calculations-and-guards-the-frozen-te.md). After: ['1.1']. Owner step: no.

| Case | Check method |
|---|---|
| E02-REQ-01 | `tests/unit/test_ranking_metrics.py::test_ndcg_official_gains_3q [unit, fixture]` |
| E02-REQ-02 | `tests/unit/test_ranking_metrics.py::test_ideal_dcg_uses_all_judged_sorted_by_gain [unit, fixture]` |
| E02-REQ-03 | `tests/unit/test_ranking_metrics.py::test_unjudged_product_zero_gain [unit]` |
| E02-REQ-04 | `tests/integration/test_protocols.py::test_ranking_report_metric_set [integration, fixture]` |
| E02-REQ-05 | `tests/unit/test_ranking_metrics.py::test_substitute_weighted_ndcg_beside_official [unit, fixture]` |
| E02-REQ-06 | `tests/gates/test_report_builder.py::test_reject_substitute_only_ndcg [gate]` |
| E02-REQ-07 | `tests/unit/test_ranking_metrics.py::test_recall_at_k_3q [unit, fixture]` |
| E02-REQ-08 | `tests/integration/test_protocols.py::test_relevant_label_set_recorded [integration, fixture]` |
| E02-REQ-09 | `tests/unit/test_ranking_metrics.py::test_mrr_3q [unit, fixture]` |
| E02-REQ-10 | `tests/unit/test_ranking_metrics.py::test_map_3q [unit, fixture]` |
| E02-REQ-11 | `tests/unit/test_ranking_metrics.py::test_substitute_precision_recall_3q [unit, fixture]` |
| E02-REQ-12 | `tests/unit/test_ranking_metrics.py::test_suitable_at_k [unit]` |
| E02-REQ-13 | `tests/unit/test_ranking_metrics.py::test_suitable_null_without_states [unit]` |
| E02-REQ-14 | `tests/unit/test_ranking_metrics.py::test_tie_break_by_product_key [unit, fixture]` |
| E02-REQ-15 | `tests/unit/test_ranking_metrics.py::test_duplicate_ids_kept_once [unit, fixture]` |
| E02-REQ-16 | `tests/unit/test_ranking_metrics.py::test_empty_lists_score_zero [unit, fixture]` |
| E02-REQ-17 | `tests/unit/test_ranking_metrics.py::test_no_relevant_query_excluded_and_counted [unit, fixture]` |
| E02-REQ-18 | `tests/unit/test_classification_metrics.py::test_esci_macro_micro_f1 [unit, fixture]` |
| E02-REQ-19 | `tests/unit/test_classification_metrics.py::test_task3_s_vs_not_s [unit, fixture]` |
| E02-REQ-20 | `tests/unit/test_classification_metrics.py::test_zero_division_is_zero [unit]` |
| E02-REQ-21 | `tests/unit/test_constraint_metrics.py::test_violation_rate [unit, fixture]` |
| E02-REQ-22 | `tests/unit/test_constraint_metrics.py::test_false_eligibility_rate [unit, fixture]` |
| E02-REQ-23 | `tests/unit/test_constraint_metrics.py::test_unknown_detection_rate [unit, fixture]` |
| E02-REQ-24 | `tests/unit/test_constraint_metrics.py::test_per_type_breakdown [unit, fixture]` |
| E02-REQ-25 | `tests/unit/test_constraint_metrics.py::test_span_f1_exact_match [unit]` |
| E02-REQ-26 | `tests/unit/test_calibration.py::test_ece_and_reliability_bins [unit]` |
| E02-REQ-27 (OKR-4) | `tests/integration/test_metrics_3q_fixture.py::test_all_expected_values [fixture]` |
| E02-REQ-28 | `tests/integration/test_protocols.py::test_ct12_lines_have_spine_fields [integration, fixture]` |
| E02-REQ-29 | `tests/integration/test_protocols.py::test_failed_query_counted [integration, fixture]` |
| E02-REQ-30 | `tests/integration/test_protocols.py::test_pa_judged_list_only [integration, fixture]` |
| E02-REQ-31 | `tests/integration/test_protocols.py::test_pb_full_catalog [integration, fixture]` |
| E02-REQ-32 | `tests/integration/test_protocols.py::test_pc_large_version_pairs [integration, fixture]` |
| E02-REQ-33 | `tests/integration/test_protocols.py::test_pd_reads_frozen_gold_only [integration, fixture]` |
| E02-REQ-34 | `tests/integration/test_protocols.py::test_pe_unseen_products_only [integration, fixture]` |
| E02-REQ-35 | `tests/gates/test_report_builder.py::test_common_header_complete [gate]` |
| E02-REQ-36 | `tests/gates/test_report_builder.py::test_missing_required_metric_fails [gate]` |
| E02-REQ-37 | `tests/gates/test_report_builder.py::test_lower_bound_flag [gate]` |
| E02-REQ-38 | `tests/gates/test_report_builder.py::test_comparable_to_pa_only [gate]` |
| E02-REQ-39 | `tests/gates/test_report_builder.py::test_cross_protocol_rejected [gate]` |
| E02-REQ-40 | `tests/gates/test_report_builder.py::test_row_needs_run_record_and_per_query [gate]` |
| E02-REQ-41 | `tests/gates/test_report_builder.py::test_template_fields_required [gate]` |
| E02-REQ-42 | `tests/gates/test_report_builder.py::test_negative_results_kept [gate]` |
| E02-REQ-43 | `tests/integration/test_protocols.py::test_recompute_from_per_query [integration, fixture]` |
| E02-REQ-44 | `tests/unit/test_bootstrap.py::test_paired_bootstrap_known_inputs [unit, fixture]` |
| E02-REQ-45 | `tests/unit/test_bootstrap.py::test_resample_settings_recorded_and_deterministic [unit]` |
| E02-REQ-46 | `tests/unit/test_bootstrap.py::test_unpaired_queries_raise [unit]` |
| E02-REQ-47 | `tests/unit/test_bootstrap.py::test_per_system_intervals_recorded [unit, fixture]` |
| E02-REQ-48 | `tests/gates/test_report_builder.py::test_multi_seed_summary [gate]` |
| E02-REQ-49 | `tests/gates/test_report_builder.py::test_few_seeds_limitation [gate]` |
| E02-REQ-50 | `tests/integration/test_protocols.py::test_source_bucket_breakdown [integration, fixture]` |
| E02-REQ-51 | `tests/integration/test_protocols.py::test_category_breakdown_when_present [integration, fixture]` |
| E02-REQ-52 | `tests/gates/test_report_builder.py::test_win_loss_examples [gate]` |
| E02-REQ-53 | `tests/gates/test_frozen_guard.py::test_training_loader_refuses_frozen [gate]` |
| E02-REQ-54 | `tests/gates/test_frozen_guard.py::test_evaluation_needs_flag_and_hash [gate]` |
| E02-REQ-55 | `tests/gates/test_frozen_guard.py::test_test_split_before_freeze_raises [gate]` |
| E02-REQ-56 | `tests/gates/test_frozen_guard.py::test_config_hash_mismatch_raises [gate]` |
| E02-REQ-57 | `tests/gates/test_frozen_guard.py::test_opening_logged [gate]` |
| E02-REQ-58 | `tests/gates/test_frozen_guard.py::test_second_opening_other_hash_raises [gate]` |
| E02-REQ-59 | `tests/gates/test_frozen_guard.py::test_challenge_reads_logged [gate]` |
| E02-REQ-60 | `tests/gates/test_run_record_gate.py::test_missing_seed_or_split_hash_fails [gate]` |
| E02-REQ-61 | `tests/gates/test_run_record_gate.py::test_selection_on_validation_only [gate]` |
| E02-REQ-62 | `tests/unit/test_import_boundary.py::test_no_tensorserve_imports [unit]` |

#### 2.2 B0 and B1 baselines reproduce from stored data and config

Story: [story-b0-and-b1-baselines-reproduce-from-stored-data-and-config.md](../bmad/initiative-substituterank/tickets/epic-evaluation-harness-and-baselines/tickets/story-b0-and-b1-baselines-reproduce-from-stored-data-and-config.md). After: [1, '1.3']. Owner step: yes.

| Case | Check method |
|---|---|
| E02-REQ-63 | `tests/integration/test_b0_bm25.py::test_index_covers_catalog [integration, fixture]` |
| E02-REQ-64 | `tests/integration/test_b0_bm25.py::test_k1_b_chosen_on_validation [integration, fixture]` |
| E02-REQ-65 | `tests/unit/test_index_manifest.py::test_bm25_manifest_fields [unit]` |
| E02-REQ-66 | `tests/unit/test_download_gate.py::test_bge_download_needs_approval [unit]` |
| E02-REQ-67 | `tests/integration/test_b1_exact.py::test_model_manifest_revision_and_prefix [integration, fixture]` |
| E02-REQ-68 | `tests/integration/test_b1_exact.py::test_flat_ip_matches_brute_force [integration, fixture]` |
| E02-REQ-69 | `tests/unit/test_index_manifest.py::test_vector_manifest_fields [unit]` |
| E02-REQ-70 | `tests/integration/test_pipeline_skeleton.py::test_from_config_health [integration, fixture]` |
| E02-REQ-71 | `tests/unit/test_manifest_check.py::test_mismatch_refuses_dense [unit]` |
| E02-REQ-72 | `tests/integration/test_pipeline_skeleton.py::test_b1_eval_stops_on_refused_index [integration, fixture]` |
| E02-REQ-73 | `tests/unit/test_manifest_check.py::test_unknown_schema_version_stops [unit]` |
| E02-REQ-74 | `tests/integration/test_pipeline_skeleton.py::test_absent_stages_listed [integration, fixture]` |
| E02-REQ-75 | `tests/integration/test_pipeline_skeleton.py::test_stage_timer_keys [integration, fixture]` |
| E02-REQ-76 | `tests/integration/test_pipeline_skeleton.py::test_one_branch_per_system [integration, fixture]` |
| E02-REQ-77 | `tests/integration/test_pipeline_skeleton.py::test_deterministic_order [integration, fixture]` |
| E02-REQ-78 | `tests/integration/test_protocols.py::test_pb_calls_pipeline_search [integration, fixture]` |
| E02-REQ-79 (OKR-1) | `tests/integration/test_s1_benchmark.py::test_ranking_reports_shape [integration, fixture]`; `tests/gates/test_baseline_runs.py::test_s1_ranking_reports [gate, needs_data]` |
| E02-REQ-80 (OKR-2) | `tests/integration/test_s1_benchmark.py::test_recall_reports_shape [integration, fixture]`; `tests/gates/test_baseline_runs.py::test_s1_recall_reports [gate, needs_data]` |
| E02-REQ-81 | `tests/integration/test_s1_benchmark.py::test_b1_minus_b0_comparisons [integration, fixture]` |
| E02-REQ-82 | `tests/gates/test_reproducibility.py::test_b0_rerun_exact [gate, needs_data, slow]` |
| E02-REQ-83 | `tests/gates/test_reproducibility.py::test_b1_rerun_within_tolerance [gate, needs_data, slow]` |
| E02-REQ-84 | `tests/gates/test_reproducibility.py::test_missing_tolerance_key_fails [gate]` |
| E02-REQ-85 (OKR-11) | `tests/gates/test_baseline_runs.py::test_evidence_rows_proposed [gate, needs_data]` |
| E02-REQ-86 | `tests/gates/test_frozen_guard.py::test_s1_benchmark_reads_no_frozen_split [gate]` |

#### 2.3 Evaluator validity checked against B-A0 and a pooled audit

Story: [story-evaluator-validity-checked-against-b-a0-and-a-pooled-audit.md](../bmad/initiative-substituterank/tickets/epic-evaluation-harness-and-baselines/tickets/story-evaluator-validity-checked-against-b-a0-and-a-pooled-audit.md). After: [2]. Owner step: yes.

| Case | Check method |
|---|---|
| E02-REQ-87 | `tests/unit/test_download_gate.py::test_ba0_needs_download_and_compute_approval [unit]` |
| E02-REQ-88 | `tests/training/test_ba0_smoke.py::test_ba0_reads_reduced_us_train_only [smoke]` |
| E02-REQ-89 | `tests/training/test_ba0_smoke.py::test_ba0_title_only_input [smoke]` |
| E02-REQ-90 | `tests/training/test_ba0_smoke.py::test_ba0_selection_on_validation [smoke]` |
| E02-REQ-91 (OKR-4) | `tests/integration/test_ba0_report.py::test_ba0_beside_b0_b1 [integration, fixture]`; `tests/gates/test_ba0_runs.py::test_ba0_validation_report [gate, needs_data]` |
| E02-REQ-92 | `tests/gates/test_ba0_runs.py::test_ba0_deferred_record [gate]` |
| E02-REQ-93 | `tests/training/test_ba0_smoke.py::test_ba0_manifest_fields [smoke]` |
| E02-REQ-94 | `tests/training/test_ba0_smoke.py::test_ba0_run_record_on_any_outcome [smoke]` |
| E02-REQ-95 | `tests/integration/test_pooled_audit.py::test_sample_validation_queries_seeded [integration, fixture]` |
| E02-REQ-96 | `tests/integration/test_pooled_audit.py::test_non_validation_query_raises [integration, fixture]` |
| E02-REQ-97 | `tests/integration/test_pooled_audit.py::test_pool_unjudged_top10_dedup [integration, fixture]` |
| E02-REQ-98 | `tests/integration/test_pooled_audit.py::test_label_sheet_columns [integration, fixture]` |
| E02-REQ-99 | `tests/integration/test_pooled_audit.py::test_label_sheet_blind [integration, fixture]` |
| E02-REQ-100 | `tests/integration/test_pooled_audit.py::test_bad_label_fails [integration, fixture]` |
| E02-REQ-101 (OKR-2) | `tests/integration/test_pooled_audit.py::test_bias_estimate [integration, fixture]` |
| E02-REQ-102 | `tests/gates/test_report_builder.py::test_pooled_audit_attached [gate]` |

#### 2.4 Frozen tests open once for the final B0-B8 tables

Story: [story-frozen-tests-open-once-for-the-final-b0-b8-tables.md](../bmad/initiative-substituterank/tickets/epic-evaluation-harness-and-baselines/tickets/story-frozen-tests-open-once-for-the-final-b0-b8-tables.md). After: [3]. Owner step: yes.

| Case | Check method |
|---|---|
| E02-REQ-103 | `tests/gates/test_final_opening.py::test_freeze_record_fields [gate]` |
| E02-REQ-104 | `tests/gates/test_final_opening.py::test_preflight_missing_artifact_stops [gate]` |
| E02-REQ-105 | `tests/gates/test_final_opening.py::test_preflight_leakage_must_pass [gate]` |
| E02-REQ-106 | `tests/gates/test_final_opening.py::test_opening_evaluates_every_frozen_system [gate]`; `tests/gates/test_final_runs.py::test_single_opening_ledger [gate, needs_data]` |
| E02-REQ-107 | `tests/gates/test_final_opening.py::test_protocols_at_opening [gate]` |
| E02-REQ-108 (OKR-1) | `tests/gates/test_final_tables.py::test_b0_b8_table_per_protocol [gate]` |
| E02-REQ-109 (OKR-1) | `tests/gates/test_final_tables.py::test_pe_beside_official [gate]` |
| E02-REQ-110 (OKR-3) | `tests/gates/test_final_tables.py::test_pc_table_with_amazon_references [gate]` |
| E02-REQ-111 (OKR-4) | `tests/gates/test_final_tables.py::test_ba0_beside_083 [gate]` |
| E02-REQ-112 | `tests/gates/test_final_tables.py::test_ba0_tolerance_or_pending [gate]` |
| E02-REQ-113 (OKR-7) | `tests/gates/test_final_tables.py::test_suitable_table [gate]` |
| E02-REQ-114 | `tests/gates/test_final_tables.py::test_ablation_steps_listed [gate]` |
| E02-REQ-115 | `tests/gates/test_final_tables.py::test_ablation_rows_cite_reports_and_split [gate]` |
| E02-REQ-116 | `tests/gates/test_final_tables.py::test_sensitivity_validation_only [gate]` |
| E02-REQ-117 | `tests/gates/test_final_tables.py::test_missing_study_named [gate]` |
| E02-REQ-118 | `tests/gates/test_final_tables.py::test_calibration_on_test [gate]` |
| E02-REQ-119 | `tests/gates/test_final_tables.py::test_final_source_buckets [gate]` |
| E02-REQ-120 (OKR-11) | `tests/gates/test_final_tables.py::test_every_number_linked [gate]` |
| E02-REQ-121 | `tests/gates/test_final_tables.py::test_final_evidence_proposed [gate]`; `tests/gates/test_final_runs.py::test_final_evidence_rows [gate, needs_data]` |

### E03 Neural retrieval with constraint-aware hard negatives

#### 3.1 B2 bi-encoder trains on CPU and beats or explains B1

Story: [story-b2-bi-encoder-trains-on-cpu-and-beats-or-explains-b1.md](../bmad/initiative-substituterank/tickets/epic-neural-retrieval-hard-negatives/tickets/story-b2-bi-encoder-trains-on-cpu-and-beats-or-explains-b1.md). After: ['epic-evaluation-harness-and-baselines']. Owner step: no.

| Case | Check method |
|---|---|
| E03-REQ-01 | `tests/unit/test_retrieval_config.py::test_bge_small_shared_encoder_pinned` [`unit`] |
| E03-REQ-01 (real model) | `tests/training/test_bi_encoder_real_model.py::test_bge_small_outputs_384_dims` [`smoke`, `slow`], manual |
| E03-REQ-02 | `tests/unit/test_bi_encoder.py::test_embeddings_l2_normalized_float32_inner_product` [`unit`] |
| E03-REQ-03 | `tests/unit/test_contrastive_loss.py::test_infonce_matches_hand_value` [`unit`] |
| E03-REQ-04 | `tests/training/test_retriever_smoke.py::test_known_positive_masked_from_in_batch_denominator` [`smoke`] |
| E03-REQ-04 (control) | `tests/training/test_retriever_smoke.py::test_judged_negative_stays_in_denominator` [`smoke`] |
| E03-REQ-04 (policy) | `tests/training/test_retriever_smoke.py::test_s_positive_masked_under_e_plus_s_policy` [`smoke`] |
| E03-REQ-05 | `tests/training/test_retriever_smoke.py::test_positive_policy_copied_to_run_record` [`smoke`] |
| E03-REQ-06 | `tests/training/test_retriever_smoke.py::test_unset_positive_policy_stops_before_step_1` [`smoke`] |
| E03-REQ-07 | `tests/gates/test_frozen_split_guard.py::test_retriever_sampler_reads_train_split_only` [`gate`] |
| E03-REQ-08 | `tests/gates/test_frozen_split_guard.py::test_retriever_sampler_raises_on_non_train_query` [`gate`] |
| E03-REQ-09 | `tests/gates/test_frozen_split_guard.py::test_retriever_trainer_refuses_frozen_splits` [`gate`] |
| E03-REQ-10 | `tests/gates/test_challenge_exclusion.py::test_retriever_trainer_stops_on_challenge_query` [`gate`] |
| E03-REQ-11 | `tests/training/test_retriever_smoke.py::test_product_text_only_via_ct05_serializer` [`smoke`] |
| E03-REQ-12 | `tests/training/test_retriever_smoke.py::test_checkpoint_selected_on_validation_metric` [`smoke`] |
| E03-REQ-12 (failure) | `tests/gates/test_run_record.py::test_selection_reason_on_test_split_rejected` [`gate`] |
| E03-REQ-13 | `tests/training/test_retriever_smoke.py::test_loss_decreases_on_tiny_batch` [`smoke`] |
| E03-REQ-14 | `tests/training/test_retriever_smoke.py::test_checkpoint_save_reload_identical_embeddings` [`smoke`] |
| E03-REQ-15 | `tests/training/test_retriever_smoke.py::test_checkpoint_every_n_steps_and_epoch_end` [`smoke`] |
| E03-REQ-16 | `tests/training/test_retriever_smoke.py::test_resume_after_interruption_matches_uninterrupted_run` [`smoke`] |
| E03-REQ-17 | `tests/training/test_retriever_smoke.py::test_run_record_carries_rung_and_pair_count` [`smoke`] |
| E03-REQ-17 (pilot) | Manual review of `experiments/<run-id>/run.json` [`needs_data`, `slow`] |
| E03-REQ-18 | `tests/training/test_retriever_smoke.py::test_seconds_per_step_recorded_with_hardware` [`smoke`] |
| E03-REQ-19 | `tests/training/test_retriever_smoke.py::test_run_record_written_on_success_and_failure` [`smoke`] |
| E03-REQ-20 | `tests/training/test_retriever_smoke.py::test_ct09_manifest_fields` [`smoke`] |
| E03-REQ-21 | `tests/unit/test_vector_index.py::test_flat_ip_index_and_ct10_manifest` [`unit`] |
| E03-REQ-22 | `tests/unit/test_vector_index.py::test_vector_count_mismatch_writes_no_manifest` [`unit`] |
| E03-REQ-23 | `tests/integration/test_pipeline_dense_branch.py::test_finetuned_index_loads_healthy` [`integration`] |
| E03-REQ-24 | `tests/gates/test_artifact_paths.py::test_e03_artifacts_git_ignored` [`gate`] |
| E03-REQ-25 | `tests/integration/test_retriever_eval_report.py::test_b2_vs_b1_recall_paired_ci` [`integration`] |
| E03-REQ-25 (real) | Manual evaluation command [`needs_data`, `slow`] |
| E03-REQ-26 | `tests/integration/test_retriever_eval_report.py::test_b2_vs_b1_ranking_paired_ci` [`integration`] |
| E03-REQ-27 | `tests/integration/test_retriever_eval_report.py::test_no_gain_requires_error_analysis` [`integration`] |
| E03-REQ-28 | `tests/integration/test_retriever_eval_report.py::test_pb_report_marks_lower_bound_and_policy` [`integration`] |

#### 3.2 First RunPod run trains B2 at scale inside the spend guardrails

Story: [story-first-runpod-run-trains-b2-at-scale-inside-the-spend-guardra.md](../bmad/initiative-substituterank/tickets/epic-neural-retrieval-hard-negatives/tickets/story-first-runpod-run-trains-b2-at-scale-inside-the-spend-guardra.md). After: [1]. Owner step: yes.

| Case | Check method |
|---|---|
| E03-REQ-29 | `tests/gates/test_runpod_guard.py::test_launch_refused_without_account_or_caps` [`gate`] |
| E03-REQ-29 (person) | Manual (hitl): owner review |
| E03-REQ-30 | `tests/gates/test_runpod_guard.py::test_pre_estimate_against_caps` [`gate`] |
| E03-REQ-31 | `tests/unit/test_runpod_credentials.py::test_key_from_env_only` [`unit`] |
| E03-REQ-32 | `tests/gates/test_secret_leak.py::test_runpod_key_never_written` [`gate`] |
| E03-REQ-33 | Manual (hitl): owner reviews `experiments/<run-id>/run.json` before the next pod |
| E03-REQ-34 | `tests/training/test_retriever_smoke.py::test_upload_hash_mismatch_stops_before_step_1` [`smoke`] |
| E03-REQ-35 | `tests/training/test_retriever_gpu.py::test_mixed_precision_step_finite_loss` [`gpu`], `tests/training/test_retriever_gpu.py::test_cuda_resume_after_interrupt` [`gpu`]; manual on the pod |
| E03-REQ-36 | `tests/gates/test_ladder_gate.py::test_full_rung_requires_pilot_gain_or_analysis` [`gate`] |
| E03-REQ-37 | `tests/gates/test_run_record.py::test_pulled_checkpoint_hashes_match_manifest` [`gate`] |
| E03-REQ-37 (person) | Manual (hitl) |
| E03-REQ-38 | Manual (hitl): owner checks the console and billing page |
| E03-REQ-39 | `tests/gates/test_run_record.py::test_runpod_record_requires_cost_and_teardown_fields` [`gate`] |
| E03-REQ-40 | `tests/integration/test_retriever_eval_report.py::test_b2_vs_b1_recall_paired_ci` [`integration`] on the fixture; manual owner-approved evaluation [`needs_data`, `slow`] |

#### 3.3 Experiment B trains on BM25 hard negatives that pass the false-negative filters

Story: [story-experiment-b-trains-on-bm25-hard-negatives-that-pass-the-fal.md](../bmad/initiative-substituterank/tickets/epic-neural-retrieval-hard-negatives/tickets/story-experiment-b-trains-on-bm25-hard-negatives-that-pass-the-fal.md). After: [1, 'epic-evaluation-harness-and-baselines']. Owner step: no.

| Case | Check method |
|---|---|
| E03-REQ-41 | `tests/gates/test_frozen_split_guard.py::test_miner_raises_on_non_train_query` [`gate`] |
| E03-REQ-42 | `tests/unit/test_negative_miner.py::test_judged_c_and_i_kept` [`unit`] |
| E03-REQ-43 | `tests/unit/test_negative_miner.py::test_judged_e_and_s_never_negative` [`unit`] |
| E03-REQ-44 | `tests/unit/test_negative_miner.py::test_unjudged_above_margin_dropped` [`unit`] |
| E03-REQ-44 (open) | Pending: `tests/unit/test_negative_miner.py::test_unjudged_below_margin_policy` [`unit`] |
| E03-REQ-45 | `tests/unit/test_negative_miner.py::test_margin_and_reason_recorded` [`unit`] |
| E03-REQ-46 | `tests/gates/test_challenge_exclusion.py::test_miner_stops_on_challenge_query` [`gate`] |
| E03-REQ-47 | `tests/unit/test_negative_miner.py::test_negative_set_provenance_and_repeatable_hash` [`unit`] |
| E03-REQ-48 | `tests/integration/test_mining_bm25_source.py::test_experiment_b_mines_from_b0_index` [`integration`] |
| E03-REQ-49 | `tests/unit/test_ablation_parity.py::test_configs_differ_only_in_negative_source` [`unit`] |
| E03-REQ-50 | `tests/integration/test_retriever_eval_report.py::test_experiment_b_vs_a_paired_ci` [`integration`] |
| E03-REQ-50 (real) | Manual evaluation command [`needs_data`, `slow`] |

#### 3.4 Experiment C trains B3 on constraint-aware negatives and the A/B/C table answers the S2 question

Story: [story-experiment-c-trains-b3-on-constraint-aware-negatives-and-the.md](../bmad/initiative-substituterank/tickets/epic-neural-retrieval-hard-negatives/tickets/story-experiment-c-trains-b3-on-constraint-aware-negatives-and-the.md). After: [3, '5.1']. Owner step: no.

| Case | Check method |
|---|---|
| E03-REQ-51 | `tests/integration/test_mining_dense_rounds.py::test_experiment_c_mines_previous_round_index` [`integration`] |
| E03-REQ-52 | `tests/unit/test_negative_miner.py::test_verified_violation_kept` [`unit`] |
| E03-REQ-52 (margin) | `tests/unit/test_negative_miner.py::test_violation_above_margin_still_dropped` [`unit`] |
| E03-REQ-52 (label wins) | `tests/unit/test_negative_miner.py::test_judged_e_wins_over_violation` [`unit`] |
| E03-REQ-53 | `tests/unit/test_negative_miner.py::test_unknown_state_dropped` [`unit`] |
| E03-REQ-53 (kept) | `tests/unit/test_negative_miner.py::test_judged_c_with_satisfied_state_kept` [`unit`] |
| E03-REQ-54 | `tests/integration/test_mining_dense_rounds.py::test_experiment_c_refuses_without_e05_artifacts` [`integration`] |
| E03-REQ-55 | `tests/unit/test_mining_rounds.py::test_round_cap_three` [`unit`] |
| E03-REQ-56 | `tests/unit/test_mining_rounds.py::test_each_round_records_validation_metrics` [`unit`] |
| E03-REQ-57 | `tests/unit/test_mining_rounds.py::test_stop_when_validation_stops_improving` [`unit`] |
| E03-REQ-58 | `tests/integration/test_abc_report.py::test_abc_recall_table_paired_ci` [`integration`] |
| E03-REQ-58 (real) | Manual evaluation command [`needs_data`, `slow`] |
| E03-REQ-59 | `tests/integration/test_abc_report.py::test_abc_ranking_table_paired_ci` [`integration`] |
| E03-REQ-60 | `tests/unit/test_ablation_parity.py::test_shared_seed_set` [`unit`] |
| E03-REQ-61 | `tests/integration/test_abc_report.py::test_s2_exit_requires_gain_or_error_analysis` [`integration`] |
| E03-REQ-62 | `tests/integration/test_abc_report.py::test_comparison_fields_present` [`integration`] |
| E03-REQ-63 | `tests/integration/test_abc_report.py::test_held_out_columns_pending` [`integration`] |
| E03-REQ-64 | `tests/integration/test_abc_report.py::test_negative_rows_kept` [`integration`] |
| E03-REQ-80 | `tests/integration/test_abc_report.py::test_single_seed_limitation_stated` [`integration`] |

#### 3.5 Fused top-100 candidate pool serves with deterministic dedupe and degraded paths

Story: [story-fused-top-100-candidate-pool-serves-with-deterministic-dedup.md](../bmad/initiative-substituterank/tickets/epic-neural-retrieval-hard-negatives/tickets/story-fused-top-100-candidate-pool-serves-with-deterministic-dedup.md). After: [1, 'epic-evaluation-harness-and-baselines']. Owner step: no.

| Case | Check method |
|---|---|
| E03-REQ-65 | `tests/unit/test_rrf_fusion.py::test_rrf_scores_and_order` [`unit`] |
| E03-REQ-66 | `tests/unit/test_rrf_fusion.py::test_branch_depth_and_top_100` [`unit`] |
| E03-REQ-67 | `tests/unit/test_rrf_fusion.py::test_dedupe_by_locale_and_product_id` [`unit`] |
| E03-REQ-68 | `tests/unit/test_rrf_fusion.py::test_equal_scores_break_by_product_key` [`unit`] |
| E03-REQ-69 | `tests/integration/test_pipeline_retrieval_fusion.py::test_fused_order_repeatable` [`integration`] |
| E03-REQ-70 | `tests/unit/test_rrf_fusion.py::test_rrf_k_choice_recorded` [`unit`] |
| E03-REQ-71 | `tests/integration/test_retriever_eval_report.py::test_fused_vs_branch_recall` [`integration`] |
| E03-REQ-71 (real) | Manual evaluation command [`needs_data`, `slow`] |
| E03-REQ-72 | `tests/integration/test_pipeline_degraded_retrieval.py::test_mismatched_index_manifest_starts_lexical_only` [`integration`] |
| E03-REQ-73 | `tests/integration/test_pipeline_degraded_retrieval.py::test_missing_dense_index_starts_lexical_only` [`integration`] |
| E03-REQ-74 | `tests/integration/test_pipeline_degraded_retrieval.py::test_bm25_failure_serves_dense_only` [`integration`] |
| E03-REQ-75 | `tests/integration/test_pipeline_degraded_retrieval.py::test_both_branches_fail_raise_retrieval_unavailable` [`integration`] |
| E03-REQ-76 | `tests/integration/test_pipeline_degraded_retrieval.py::test_evaluation_counts_retrieval_unavailable_as_failed` [`integration`] |
| E03-REQ-77 | `tests/integration/test_pipeline_degraded_retrieval.py::test_unknown_manifest_schema_version_stops` [`integration`] |
| E03-REQ-78 | `tests/integration/test_pipeline_retrieval_fusion.py::test_fuse_stage_timing_recorded` [`integration`] |
| E03-REQ-79 | `tests/integration/test_pipeline_retrieval_fusion.py::test_startup_health_lists_modes_and_index_ids` [`integration`] |

### E04 Multi-task neural reranking

#### 4.1 Teacher reranks the fused pool with a no_rerank fallback

Story: [story-teacher-reranks-the-fused-pool-with-a-no-rerank-fallback.md](../bmad/initiative-substituterank/tickets/epic-multi-task-neural-reranking/tickets/story-teacher-reranks-the-fused-pool-with-a-no-rerank-fallback.md). After: ['3.5']. Owner step: no.

| Case | Check method |
|---|---|
| E04-REQ-01 | `tests/unit/test_multitask_ranker.py::test_esci_probs_shape_order_and_sum` · `unit` |
| E04-REQ-02 | `tests/unit/test_multitask_ranker.py::test_expected_gain_score_default_weights` · `unit` |
| E04-REQ-02 | `tests/unit/test_multitask_ranker.py::test_expected_gain_score_orders_products` · `unit` |
| E04-REQ-02 | `tests/unit/test_multitask_ranker.py::test_expected_gain_score_config_weights` · `unit` |
| E04-REQ-02 | `tests/unit/test_teacher_config.py::test_gain_weights_need_four_values` · `unit` |
| E04-REQ-03 | `tests/unit/test_multitask_ranker.py::test_rank_head_returns_one_scalar_per_pair` · `unit` |
| E04-REQ-04 | `tests/unit/test_teacher_losses.py::test_pairwise_loss_misordered_pair` · `unit` |
| E04-REQ-04 | `tests/unit/test_teacher_losses.py::test_pairwise_loss_values_and_gradient_sign` · `unit` |
| E04-REQ-04 | `tests/unit/test_teacher_losses.py::test_pair_orientation_follows_esci_order` · `unit` |
| E04-REQ-05 | `tests/unit/test_teacher_losses.py::test_no_pairs_across_queries` · `unit` |
| E04-REQ-06 | `tests/unit/test_teacher_losses.py::test_no_pairs_between_equal_labels` · `unit` |
| E04-REQ-06 | `tests/unit/test_teacher_losses.py::test_four_labels_give_six_pairs` · `unit` |
| E04-REQ-07 | `tests/unit/test_teacher_losses.py::test_total_loss_uses_config_lambdas` · `unit` |
| E04-REQ-07 | `tests/unit/test_teacher_losses.py::test_total_loss_without_constraint_head` · `unit` |
| E04-REQ-08 | `tests/unit/test_teacher_losses.py::test_class_weights_inverse_frequency` · `unit` |
| E04-REQ-08 | `tests/unit/test_teacher_losses.py::test_class_weights_sqrt_inverse_frequency` · `unit` |
| E04-REQ-08 | `tests/unit/test_teacher_losses.py::test_balanced_sampler_stratifies_batches` · `unit` |
| E04-REQ-08 | `tests/unit/test_teacher_losses.py::test_focal_gamma_zero_equals_cross_entropy` · `unit` |
| E04-REQ-08 | `tests/unit/test_teacher_config.py::test_unknown_imbalance_option_rejected` · `unit` |
| E04-REQ-09 | `tests/unit/test_teacher_config.py::test_three_heads_without_parent_stage_refused` · `unit` |
| E04-REQ-09 | `tests/unit/test_teacher_config.py::test_staged_and_single_task_configs_accepted` · `unit` |
| E04-REQ-10 | `tests/gates/test_teacher_split_access.py::test_teacher_trainer_refuses_frozen_splits` · `gate` |
| E04-REQ-11 | `tests/data/test_teacher_training_set.py::test_challenge_pairs_excluded` · `data` |
| E04-REQ-12 | `tests/unit/test_teacher_config.py::test_config_hash_tracks_tunables` · `unit` |
| E04-REQ-12 | `tests/unit/test_teacher_config.py::test_missing_tunable_fails` · `unit` |
| E04-REQ-13 | `tests/training/test_teacher_smoke.py::test_checkpoint_writes_ct09_manifest` · `smoke` |
| E04-REQ-13 | `tests/unit/test_teacher_manifest.py::test_unknown_manifest_schema_version_stops` · `unit` |
| E04-REQ-14 | `tests/training/test_teacher_smoke.py::test_save_reload_outputs_identical` · `smoke` |
| E04-REQ-15 | `tests/training/test_teacher_smoke.py::test_checkpoint_every_n_steps_and_epoch_end` · `smoke` |
| E04-REQ-16 | `tests/training/test_teacher_smoke.py::test_resume_matches_uninterrupted_run` · `smoke` |
| E04-REQ-17 | `tests/training/test_teacher_smoke.py::test_smoke_loss_decreases_on_cpu_without_network` · `smoke` |
| E04-REQ-18 | `tests/gates/test_teacher_run_record.py::test_teacher_run_record_fields` · `gate` |
| E04-REQ-18 | `tests/gates/test_teacher_run_record.py::test_teacher_run_record_without_seed_rejected` · `gate` |
| E04-REQ-19 | `tests/integration/test_rerank_stage.py::test_rerank_teacher_orders_top_k_by_score` · `integration` |
| E04-REQ-20 | `tests/integration/test_rerank_stage.py::test_reranker_output_is_permutation_of_input` · `integration` |
| E04-REQ-20 | `tests/unit/test_reranker.py::test_scores_for_unknown_keys_are_ignored` · `unit` |
| E04-REQ-20 | `tests/unit/test_reranker.py::test_empty_pool_returns_empty` · `unit` |
| E04-REQ-21 | `tests/unit/test_reranker.py::test_equal_scores_tie_break_by_product_key` · `unit` |
| E04-REQ-22 | `tests/integration/test_rerank_stage.py::test_rerank_deadline_returns_fused_order_no_rerank` · `integration` |
| E04-REQ-23 | `tests/integration/test_rerank_stage.py::test_missing_teacher_serves_no_rerank` · `integration` |
| E04-REQ-23 | `tests/integration/test_rerank_stage.py::test_teacher_serialization_mismatch_serves_no_rerank` · `integration` |
| E04-REQ-24 | `tests/integration/test_rerank_stage.py::test_no_rerank_still_runs_verify_stage` · `integration` |
| E04-REQ-24 | `tests/integration/test_rerank_stage.py::test_no_rerank_without_verify_stage` · `integration` |
| E04-REQ-25 | `tests/integration/test_rerank_stage.py::test_startup_health_records_no_rerank` · `integration` |
| E04-REQ-26 | `tests/integration/test_rerank_stage.py::test_no_rerank_fallback_counter` · `integration` |

#### 4.2 B4 teacher compared with retrieval-only on validation

Story: [story-b4-teacher-compared-with-retrieval-only-on-validation.md](../bmad/initiative-substituterank/tickets/epic-multi-task-neural-reranking/tickets/story-b4-teacher-compared-with-retrieval-only-on-validation.md). After: [1, '3.2']. Owner step: yes.

| Case | Check method |
|---|---|
| E04-REQ-27 | `tests/unit/test_runpod_guard.py::test_teacher_pod_run_refused_without_gates` · `unit` |
| E04-REQ-27 | `tests/unit/test_runpod_guard.py::test_teacher_pod_run_allowed_with_all_gates` · `unit` |
| E04-REQ-28 | `tests/unit/test_runpod_guard.py::test_full_run_needs_pilot_gain_or_explanation` · `unit` |
| E04-REQ-28 | `tests/unit/test_runpod_guard.py::test_full_run_allowed_after_pilot_gain` · `unit` |
| E04-REQ-28 | `tests/training/test_teacher_gpu.py::test_mixed_precision_step_and_resume_on_pod` · `gpu` |
| E04-REQ-28 | `tests/gates/test_teacher_runs.py::test_b4_ladder_order` · `gate`, `needs_data`, `slow` |
| E04-REQ-29 | `tests/unit/test_runpod_guard.py::test_cost_estimate_from_measured_step_time` · `unit` |
| E04-REQ-29 | `tests/unit/test_runpod_guard.py::test_estimate_needs_measured_step_time` · `unit` |
| E04-REQ-30 | `tests/gates/test_teacher_run_record.py::test_runpod_record_cost_fields` · `gate` |
| E04-REQ-30 | `tests/gates/test_teacher_runs.py::test_b4_pod_records_have_cost_fields` · `gate`, `needs_data`, `slow` |
| E04-REQ-31 | `tests/gates/test_teacher_run_record.py::test_pod_record_requires_shutdown_flags` · `gate` |
| E04-REQ-31 | `tests/gates/test_teacher_runs.py::test_b4_pods_shut_down_and_results_pulled` · `gate`, `needs_data`, `slow` |
| E04-REQ-32 | `tests/unit/test_runpod_guard.py::test_runpod_key_never_written` · `unit` |
| E04-REQ-32 | `tests/gates/test_teacher_runs.py::test_runpod_key_absent_from_outputs` · `gate`, `needs_data`, `slow` |
| E04-REQ-33 | `tests/gates/test_teacher_reports.py::test_ranking_objective_comparison_present` · `gate`, `needs_data`, `slow` |
| E04-REQ-34 | `tests/gates/test_teacher_reports.py::test_imbalance_table_complete` · `gate`, `needs_data`, `slow` |
| E04-REQ-35 | `tests/unit/test_teacher_selection.py::test_plain_ce_kept_when_ci_crosses_zero` · `unit` |
| E04-REQ-35 | `tests/unit/test_teacher_selection.py::test_option_chosen_when_ci_above_zero` · `unit` |
| E04-REQ-36 | `tests/unit/test_teacher_selection.py::test_focal_refused_before_weighting_and_sampling` · `unit` |
| E04-REQ-36 | `tests/unit/test_teacher_selection.py::test_focal_allowed_after_weighting_and_sampling` · `unit` |
| E04-REQ-37 | `tests/unit/test_teacher_selection.py::test_selection_refuses_non_validation_metrics` · `unit` |
| E04-REQ-37 | `tests/gates/test_teacher_runs.py::test_b4_choices_cite_validation_only` · `gate`, `needs_data`, `slow` |
| E04-REQ-38 | `tests/gates/test_teacher_run_record.py::test_selection_reason_names_validation_metric` · `gate` |
| E04-REQ-39 | `tests/unit/test_teacher_selection.py::test_early_stop_on_configured_metric` · `unit` |
| E04-REQ-39 | `tests/unit/test_teacher_config.py::test_unknown_early_stop_metric_rejected` · `unit` |
| E04-REQ-40 | `tests/unit/test_teacher_selection.py::test_rerank_k_picked_by_validation_ndcg` · `unit` |
| E04-REQ-40 | `tests/unit/test_teacher_selection.py::test_rerank_k_outside_sweep_rejected` · `unit` |
| E04-REQ-41 | `tests/unit/test_teacher_selection.py::test_compared_configs_need_one_seed_set` · `unit` |
| E04-REQ-42 | `tests/unit/test_teacher_selection.py::test_single_seed_limitation_stated` · `unit` |
| E04-REQ-43 | `tests/gates/test_teacher_reports.py::test_b4_compared_with_b0_b1_and_fused` · `gate`, `needs_data`, `slow` |
| E04-REQ-44 | `tests/unit/test_teacher_selection.py::test_shortfall_requires_error_analysis` · `unit` |
| E04-REQ-45 | `tests/gates/test_teacher_reports.py::test_b4_p_c_block_complete` · `gate`, `needs_data`, `slow` |
| E04-REQ-46 | `tests/gates/test_teacher_reports.py::test_b4_per_query_outputs_complete` · `gate`, `needs_data`, `slow` |
| E04-REQ-47 | `tests/gates/test_teacher_reports.py::test_title_only_vs_full_text_ablation` · `gate`, `needs_data`, `slow` |
| E04-REQ-48 | `tests/unit/test_teacher_selection.py::test_negative_result_kept_in_report` · `unit` |
| E04-REQ-49 | `tests/gates/test_teacher_runs.py::test_b4_freeze_record_complete` · `gate`, `needs_data`, `slow` |

#### 4.3 Multi-task B5 shows what each head adds

Story: [story-multi-task-b5-shows-what-each-head-adds.md](../bmad/initiative-substituterank/tickets/epic-multi-task-neural-reranking/tickets/story-multi-task-b5-shows-what-each-head-adds.md). After: [2, '5.3']. Owner step: yes.

| Case | Check method |
|---|---|
| E04-REQ-50 | `tests/unit/test_constraint_head.py::test_head2_writes_neural_constraint_probs_only` · `unit` |
| E04-REQ-51 | `tests/integration/test_head2_boundary.py::test_head2_never_overwrites_evaluator_state` · `integration` |
| E04-REQ-52 | `tests/unit/test_teacher_losses.py::test_masked_constraint_loss_ignores_unlabelled_rows` · `unit` |
| E04-REQ-52 | `tests/training/test_teacher_smoke.py::test_masked_constraint_loss_smoke` · `smoke` |
| E04-REQ-53 | `tests/unit/test_teacher_losses.py::test_all_unlabelled_batch_gives_zero_constraint_loss` · `unit` |
| E04-REQ-54 | `tests/data/test_constraint_training_set.py::test_labels_only_from_e05_training_portion` · `data` |
| E04-REQ-54 | `tests/data/test_constraint_training_set.py::test_valid_weak_label_file_loads` · `data` |
| E04-REQ-55 | `tests/data/test_constraint_training_set.py::test_contract_mismatch_stops` · `data` |
| E04-REQ-56 | `tests/data/test_constraint_training_set.py::test_non_train_rows_stop_the_run` · `data` |
| E04-REQ-56 | `tests/data/test_constraint_training_set.py::test_challenge_item_rows_stop_the_run` · `data` |
| E04-REQ-57 | `tests/integration/test_head2_boundary.py::test_head2_failure_leaves_evaluator_states` · `integration` |
| E04-REQ-58 | `tests/unit/test_teacher_selection.py::test_lambda_pair_selected_on_validation` · `unit` |
| E04-REQ-58 | `tests/unit/test_teacher_selection.py::test_lambda_selection_refuses_test_metrics` · `unit` |
| E04-REQ-58 | `tests/training/test_teacher_gpu.py::test_three_head_step_on_pod` · `gpu` |
| E04-REQ-59 | `tests/gates/test_head2_reports.py::test_lambda_sensitivity_table_complete` · `gate`, `needs_data`, `slow` |
| E04-REQ-60 | `tests/unit/test_teacher_selection.py::test_ablation_needs_one_candidate_set_and_seed_set` · `unit` |
| E04-REQ-60 | `tests/gates/test_head2_reports.py::test_single_vs_multi_task_ablation` · `gate`, `needs_data`, `slow` |
| E04-REQ-61 | `tests/gates/test_head2_report_rules.py::test_head2_quality_against_challenge_set_accepted` · `gate` |
| E04-REQ-62 | `tests/gates/test_head2_report_rules.py::test_head2_quality_on_weak_labels_rejected` · `gate` |
| E04-REQ-63 | `tests/gates/test_head2_reports.py::test_evaluator_alone_vs_evaluator_plus_head2` · `gate`, `needs_data`, `slow` |
| E04-REQ-64 | `tests/gates/test_head2_report_rules.py::test_head2_ablation_requires_counter_metrics` · `gate` |
| E04-REQ-64 | `tests/gates/test_head2_reports.py::test_head2_counter_metrics_present` · `gate`, `needs_data`, `slow` |
| E04-REQ-65 | `tests/gates/test_head2_reports.py::test_b5_vs_b4_suitable_at_10` · `gate`, `needs_data`, `slow` |
| E04-REQ-66 | `tests/gates/test_head2_reports.py::test_b5_freeze_record_complete` · `gate`, `needs_data`, `slow` |

### E05 Constraint intelligence and challenge set

#### 5.1 Rule checks grade a product against a query

Story: [story-rule-checks-grade-a-product-against-a-query.md](../bmad/initiative-substituterank/tickets/epic-constraint-intelligence-and-challenge-set/tickets/story-rule-checks-grade-a-product-against-a-query.md). After: ['1.2']. Owner step: no.

| Case | Check method |
|---|---|
| E05-REQ-01 | `tests/unit/constraints/test_schema.py::test_registry_loads_schema_v0 [unit]` |
| E05-REQ-01 (failure) | `tests/unit/constraints/test_schema.py::test_registry_rejects_incomplete_attribute [unit]` |
| E05-REQ-02 | `tests/unit/constraints/test_schema.py::test_records_cite_schema_version [unit]` |
| E05-REQ-03 | `tests/unit/constraints/test_schema.py::test_unregistered_attribute_rejected [unit]` |
| E05-REQ-04 | `tests/unit/constraints/test_units.py::test_power_variants_to_watts [unit]` |
| E05-REQ-05 | `tests/unit/constraints/test_units.py::test_length_to_metres [unit]` |
| E05-REQ-06 | `tests/unit/constraints/test_units.py::test_storage_decimal_convention [unit]` |
| E05-REQ-07 | `tests/unit/constraints/test_units.py::test_storage_binary_units [unit]` |
| E05-REQ-08 | `tests/unit/constraints/test_units.py::test_unrecognised_unit_returns_none [unit]` |
| E05-REQ-09 | `tests/unit/constraints/test_query_rules.py::test_laptop_query_matches_architecture_json [unit]` |
| E05-REQ-10 | `tests/unit/constraints/test_query_rules.py::test_operator_phrases [unit]` |
| E05-REQ-11 | `tests/unit/constraints/test_query_rules.py::test_soft_marker_goes_to_preferences [unit]` |
| E05-REQ-12 | `tests/unit/constraints/test_query_rules.py::test_negation_words_fill_exclusions [unit]` |
| E05-REQ-13 | `tests/unit/constraints/test_query_rules.py::test_negation_emits_absence_constraint [unit]` |
| E05-REQ-14 | `tests/unit/constraints/test_query_rules.py::test_price_bound_parses [unit]` |
| E05-REQ-15 | `tests/unit/constraints/test_query_rules.py::test_no_constraint_is_empty [unit]` |
| E05-REQ-16 | `tests/unit/constraints/test_query_rules.py::test_extractor_error_is_failed_status [unit]` |
| E05-REQ-17 | `tests/unit/constraints/test_product_rules.py::test_p001_attribute_rows [unit, fixture]` |
| E05-REQ-18 | `tests/unit/constraints/test_product_rules.py::test_no_price_row_on_esci [unit, fixture]` |
| E05-REQ-19 | `tests/data/test_attribute_store.py::test_store_written_with_run_record [data, fixture]`; `tests/data/test_attribute_store.py::test_store_on_real_catalog [data, needs_data, slow]` |
| E05-REQ-20 | `tests/unit/constraints/test_evaluator.py::test_worked_example_all_satisfied [unit]` |
| E05-REQ-21 | `tests/unit/constraints/test_evaluator.py::test_failing_value_is_violated [unit]` |
| E05-REQ-22 | `tests/unit/constraints/test_evaluator.py::test_missing_evidence_is_unknown [unit]` |
| E05-REQ-22 (ESCI price, O-05) | `tests/unit/constraints/test_evaluator.py::test_price_always_unknown_on_esci [unit, fixture]` |
| E05-REQ-23 | `tests/unit/constraints/test_evaluator.py::test_every_operator [unit]` |
| E05-REQ-24 | `tests/unit/constraints/test_evaluator.py::test_three_lowercase_states_only [unit]` |
| E05-REQ-25 | `tests/unit/constraints/test_evaluator.py::test_eligible_means_no_violated [unit]` |
| E05-REQ-26 | `tests/unit/constraints/test_evaluator.py::test_state_counts [unit]` |
| E05-REQ-27 | `tests/unit/constraints/test_evaluator.py::test_neural_probs_never_overwrite_state [unit]` |
| E05-REQ-28 | `tests/unit/constraints/test_evaluator.py::test_repeatable_result [unit]` |
| E05-REQ-29 | `tests/unit/constraints/test_evaluator.py::test_unknown_rate_per_attribute [unit, fixture]` |
| INV-6 | `tests/unit/constraints/test_query_rules.py::test_query_normalizer_keeps_signal [unit]` |

#### 5.2 B6-rules lowers violations on the challenge slice

Story: [story-b6-rules-lowers-violations-on-the-challenge-slice.md](../bmad/initiative-substituterank/tickets/epic-constraint-intelligence-and-challenge-set/tickets/story-b6-rules-lowers-violations-on-the-challenge-slice.md). After: [1, '2.1', '2.2', '4.2']. Owner step: yes.

| Case | Check method |
|---|---|
| E05-REQ-30 | `tests/integration/test_pipeline_constraints.py::test_extract_feeds_verify [integration, fixture]` |
| E05-REQ-31 | `tests/integration/test_pipeline_constraints.py::test_verify_attaches_result_to_every_candidate [integration, fixture]` |
| E05-REQ-32 | `tests/integration/test_pipeline_constraints.py::test_unknown_ranks_below_all_satisfied [integration, fixture]` |
| E05-REQ-33 | `tests/integration/test_pipeline_constraints.py::test_soft_preference_only_adjusts_score [integration, fixture]` |
| E05-REQ-34 | `tests/integration/test_pipeline_constraints.py::test_filter_moves_violated_to_excluded [integration, fixture]` |
| E05-REQ-35 | `tests/integration/test_pipeline_constraints.py::test_demote_ranks_violated_last [integration, fixture]` |
| E05-REQ-36 | `tests/integration/test_pipeline_constraints.py::test_unparsed_query_keeps_reranked_order [integration, fixture]` |
| E05-REQ-37 | `tests/integration/test_pipeline_constraints.py::test_unparsed_query_flagged_degraded [integration, fixture]` |
| E05-REQ-38 | `tests/integration/test_pipeline_constraints.py::test_run_record_names_policy [integration, fixture]` |
| E05-REQ-39 | `tests/unit/challenge/test_items.py::test_item_missing_field_rejected [unit]` |
| E05-REQ-40 | `tests/unit/challenge/test_generator.py::test_item_built_from_specs [unit, fixture]` |
| E05-REQ-41 | `tests/unit/challenge/test_generator.py::test_counterfactual_link_one_attribute_only [unit, fixture]` |
| E05-REQ-42 | `tests/unit/challenge/test_generator.py::test_real_queries_before_templates [unit, fixture]` |
| E05-REQ-43 | `tests/gates/test_challenge_freeze.py::test_slice_covers_every_type [gate]` |
| E05-REQ-44 | `tests/gates/test_challenge_freeze.py::test_unreviewed_item_blocks_freeze [gate]`; owner review (hitl) |
| E05-REQ-45 | `tests/gates/test_challenge_freeze.py::test_freeze_writes_manifest [gate]` |
| E05-REQ-46 | `tests/gates/test_challenge_freeze.py::test_one_byte_edit_fails [gate]` |
| E05-REQ-47 | `tests/gates/test_challenge_freeze.py::test_correction_writes_new_version [gate]` |
| E05-REQ-48 | `tests/gates/test_challenge_never_trains.py::test_trainer_request_raises [gate]` |
| E05-REQ-49 | `tests/gates/test_challenge_freeze.py::test_split_pointer_matches_manifest [gate]` |
| E05-REQ-50 (OKR-6) | `tests/unit/challenge/test_extraction_eval.py::test_span_f1_per_attribute [unit, fixture]`; real reading: manual P-D/extraction run (owner-approved) |
| E05-REQ-51 (OKR-5) | `tests/gates/test_pd_report.py::test_s3_exit_report_rows [gate]`; real reading: manual P-D run (owner-approved) |
| E05-REQ-52 (OKR-7) | `tests/gates/test_pd_report.py::test_suitable_at_10_on_validation_only [gate]` |
| E05-REQ-53 (OKR-7) | `tests/gates/test_pd_report.py::test_policy_comparison_rows [gate]` |
| E05-REQ-54 | Owner review (hitl) |
| E05-REQ-55 | `tests/gates/test_pd_report.py::test_counter_metrics_required [gate]` |
| E05-REQ-56 | `tests/gates/test_pd_report.py::test_provenance_fields_required [gate]` |
| E05-REQ-57 | `tests/integration/test_pipeline_constraints.py::test_per_query_states_present [integration, fixture]` |
| E05-REQ-58 | `tests/gates/test_pd_report.py::test_shortfall_recorded_with_analysis [gate]` |
| E05-REQ-59 | `tests/integration/test_pipeline_constraints.py::test_extractor_failure_rate_recorded [integration, fixture]` |
| INV-3 | `tests/gates/test_frozen_guard.py::test_s3_exit_reads_no_frozen_test [gate]` |

#### 5.3 Frozen challenge set and constraint training set

Story: [story-frozen-challenge-set-and-constraint-training-set.md](../bmad/initiative-substituterank/tickets/epic-constraint-intelligence-and-challenge-set/tickets/story-frozen-challenge-set-and-constraint-training-set.md). After: [2]. Owner step: yes.

| Case | Check method |
|---|---|
| E05-REQ-60 | `tests/unit/constraints/test_schema.py::test_final_schema_is_new_version [unit]` |
| E05-REQ-61 | `tests/gates/test_challenge_freeze.py::test_s4_manifest_records_count_vs_target [gate]`; owner freeze (hitl) |
| E05-REQ-62 | `tests/gates/test_challenge_freeze.py::test_kappa_recorded [gate]` |
| E05-REQ-63 | `tests/gates/test_challenge_freeze.py::test_kappa_null_with_reason [gate]` |
| E05-REQ-64 | `tests/data/test_constraint_training_set.py::test_rows_hold_weak_label_fields [data, fixture]` |
| E05-REQ-65 | `tests/data/test_constraint_training_set.py::test_train_split_only [data, fixture]` |
| E05-REQ-66 | `tests/gates/test_challenge_never_trains.py::test_training_set_disjoint_from_challenge [gate]` |
| E05-REQ-67 | `tests/data/test_leakage.py::test_constraint_training_set_has_no_unseen_product [data, fixture]` |
| E05-REQ-68 | `tests/gates/test_challenge_never_trains.py::test_training_set_untracked_path [gate]` |
| E05-REQ-69 | `tests/data/test_constraint_training_set.py::test_rows_match_handoff_contract [data, fixture]` |
| INV-11 | `tests/gates/test_challenge_freeze.py::test_one_byte_edit_fails [gate]` |
| INV-4 (real data) | `tests/data/test_leakage.py::test_real_constraint_training_set [data, needs_data, slow]` |

#### 5.4 Neural extractor measured against the rule extractor

Story: [story-neural-extractor-measured-against-the-rule-extractor.md](../bmad/initiative-substituterank/tickets/epic-constraint-intelligence-and-challenge-set/tickets/story-neural-extractor-measured-against-the-rule-extractor.md). After: [2, '3.2']. Owner step: yes.

| Case | Check method |
|---|---|
| E05-REQ-70 | `tests/unit/models/test_attribute_extractor.py::test_bio_decode_and_tag_vocabulary [unit]` |
| E05-REQ-71 | `tests/unit/models/test_attribute_extractor.py::test_span_operator_and_polarity [unit]` |
| E05-REQ-71 (failure) | `tests/unit/models/test_attribute_extractor.py::test_unknown_operator_rejected [unit]` |
| E05-REQ-72 | `tests/unit/models/test_attribute_extractor.py::test_neural_records_follow_contracts [unit]` |
| E05-REQ-73 | `tests/training/test_train_attributes.py::test_backbone_pinned_by_revision [smoke]` |
| E05-REQ-74 | `tests/gates/test_llm_drafts_train_only.py::test_llm_draft_outside_training_fails [gate]` |
| E05-REQ-75 | `tests/data/test_leakage.py::test_mave_unseen_asins_dropped [data, fixture]` |
| E05-REQ-76 | `tests/unit/challenge/test_extraction_eval.py::test_wdc_pave_section [unit, fixture]` |
| E05-REQ-77 (OKR-6) | `tests/unit/challenge/test_extraction_eval.py::test_both_extractors_same_held_out_set [unit, fixture]`; real reading: manual run (owner-approved) |
| E05-REQ-78 | `tests/unit/challenge/test_extraction_eval.py::test_reason_required_when_neural_not_better [unit]` |
| E05-REQ-79 | `tests/integration/test_pipeline_constraints.py::test_extractor_selected_by_validation_f1 [integration, fixture]` |
| E05-REQ-80 | `tests/integration/test_pipeline_constraints.py::test_rule_fallback_on_neural_failure [integration, fixture]` |
| E05-REQ-81 | `tests/training/test_train_attributes.py::test_cpu_smoke_run [smoke]` |
| E05-REQ-82 | `tests/training/test_train_attributes.py::test_resume_from_checkpoint [smoke]`; `tests/training/test_train_attributes.py::test_resume_on_gpu [gpu]` |
| E05-REQ-83 | `tests/gates/test_run_record.py::test_pod_fields_required [gate]` |
| INV-6 | `tests/unit/models/test_attribute_extractor.py::test_tokenizer_keeps_signal [unit]` |

#### 5.5 B6 measured against B4 on the frozen set

Story: [story-b6-measured-against-b4-on-the-frozen-set.md](../bmad/initiative-substituterank/tickets/epic-constraint-intelligence-and-challenge-set/tickets/story-b6-measured-against-b4-on-the-frozen-set.md). After: [3, 4, '4.3']. Owner step: no.

| Case | Check method |
|---|---|
| E05-REQ-84 (OKR-5) | `tests/gates/test_pd_report.py::test_s4_exit_deltas_with_ci [gate]`; real reading: manual P-D run (owner-approved) |
| E05-REQ-85 (OKR-7) | `tests/gates/test_pd_report.py::test_suitable_delta_on_validation [gate]` |
| E05-REQ-86 (OKR-5) | `tests/gates/test_pd_report.py::test_head2_ablation_rows [gate]` |
| INV-12 | `tests/integration/test_pipeline_constraints.py::test_head2_never_changes_state [integration, fixture]` |
| INV-14 | `tests/integration/test_pipeline_constraints.py::test_b6_unknown_below_satisfied [integration, fixture]` |
| INV-3 | `tests/gates/test_frozen_guard.py::test_s4_exit_reads_no_frozen_test [gate]` |

### E06 Efficient inference — distillation, calibration and cascade

#### 6.1 Owner replays a latency trace on the serving machine

Story: [story-owner-replays-a-latency-trace-on-the-serving-machine.md](../bmad/initiative-substituterank/tickets/epic-efficient-inference/tickets/story-owner-replays-a-latency-trace-on-the-serving-machine.md). After: ['1.1', '4.3']. Owner step: no.

| Case | Check method |
|---|---|
| E06-REQ-01 | `tests/unit/test_latency_trace.py::test_trace_is_seeded_and_hashed` · `unit` |
| E06-REQ-02 | `tests/gates/test_pf_frozen_guard.py::test_trace_with_frozen_query_stops` · `gate` |
| E06-REQ-03 | `tests/integration/test_pf_replay.py::test_replay_follows_trace_file_order` · `integration` |
| E06-REQ-04 | `tests/unit/test_pf_imports.py::test_harness_imports_only_inference` · `unit` |
| E06-REQ-05 | `tests/integration/test_pf_replay.py::test_one_ct18_row_per_request` · `integration` |
| E06-REQ-06 | `tests/integration/test_pf_replay.py::test_absent_stage_key_omitted` · `integration` |
| E06-REQ-07 | `tests/unit/test_pf_metrics.py::test_warm_percentiles_hand_values` · `unit` |
| E06-REQ-08 | `tests/integration/test_pf_replay.py::test_first_request_tagged_cold` · `integration` |
| E06-REQ-09 | `tests/unit/test_pf_metrics.py::test_per_stage_percentiles` · `unit` |
| E06-REQ-10 | `tests/unit/test_pf_metrics.py::test_throughput_and_sizes` · `unit` |
| E06-REQ-11 | `tests/gates/test_pf_hardware_gate.py::test_no_pf_numbers_off_serving_machine` · `gate` |
| E06-REQ-12 | `tests/gates/test_pf_report_labels.py::test_pf_report_requires_labels` · `gate` |
| E06-REQ-13 | `tests/integration/test_pf_sweep.py::test_rerank_k_sweep_holds_factors` · `integration` |
| E06-REQ-14 | `tests/unit/test_pf_config.py::test_rerank_k_outside_set_rejected` · `unit` |
| E06-REQ-15 | `tests/unit/test_index_recall.py::test_hnsw_recall_recorded` · `unit` |
| E06-REQ-16 | `tests/integration/test_degraded_paths.py::test_hnsw_without_recall_lexical_only` · `integration` |
| E06-REQ-17 | `tests/integration/test_pf_sweep.py::test_embedding_size_table_columns` · `integration`; real rows `bench` + `needs_data` |
| E06-REQ-18 | `tests/integration/test_degraded_paths.py::test_dimension_mismatch_lexical_only` · `integration` |
| E06-REQ-19 | `tests/integration/test_pf_replay.py::test_teacher_only_reference_row` · `integration` |
| E06-REQ-20 | `tests/bench/test_pf_replay.py::test_bench_run_writes_trace_and_run_record` · `bench` + `needs_data` |

#### 6.2 Owner distills the teacher into fast students

Story: [story-owner-distills-the-teacher-into-fast-students.md](../bmad/initiative-substituterank/tickets/epic-efficient-inference/tickets/story-owner-distills-the-teacher-into-fast-students.md). After: [1, '4.3', '5.3']. Owner step: yes.

| Case | Check method |
|---|---|
| E06-REQ-21 | `tests/training/test_teacher_cache.py::test_cache_rows_and_hash` · `smoke` |
| E06-REQ-22 | `tests/gates/test_teacher_cache_guard.py::test_cache_refuses_non_training_rows` · `gate` |
| E06-REQ-23 | `tests/unit/test_teacher_cache.py::test_trainer_refuses_mismatched_cache` · `unit` |
| E06-REQ-24 | `tests/unit/test_teacher_cache.py::test_unknown_schema_version_raises` · `unit` |
| E06-REQ-25 | `tests/unit/test_distill_losses.py::test_kd_loss_hand_values` · `unit` |
| E06-REQ-26 | `tests/unit/test_distill_losses.py::test_mse_loss_hand_value` · `unit` |
| E06-REQ-27 | `tests/unit/test_distill_losses.py::test_margin_mse_hand_value` · `unit` |
| E06-REQ-28 | `tests/training/test_distill_ce.py::test_student_ce_manifest` · `smoke`; real run `gpu` |
| E06-REQ-29 | `tests/training/test_distill_bi.py::test_student_bi_from_b3` · `smoke`; real run `gpu` |
| E06-REQ-30 | `tests/integration/test_student_index.py::test_student_index_own_manifest` · `integration` |
| E06-REQ-31 | `tests/training/test_distill_selection.py::test_choices_on_validation` · `smoke` |
| E06-REQ-32 | `tests/gates/test_frozen_guard_distill.py::test_distill_frozen_split_raises` · `gate` |
| E06-REQ-33 | `tests/training/test_distill_smoke.py::test_each_objective_runs_on_cpu` · `smoke` |
| E06-REQ-34 | `tests/training/test_distill_resume.py::test_resume_from_checkpoint` · `smoke`; pod path `gpu` |
| E06-REQ-35 | `tests/gates/test_pod_gate.py::test_pod_launch_requires_approval_and_cap` · `gate` |
| E06-REQ-36 | `tests/gates/test_pod_gate.py::test_pod_cost_record_fields` · `gate` |
| E06-REQ-37 | `tests/unit/test_retention.py::test_retention_ratio_with_ci` · `unit`; real `needs_data` |
| E06-REQ-38 | `tests/unit/test_pf_metrics.py::test_speedup_same_hardware` · `unit`; real `bench` |
| E06-REQ-39 | `tests/unit/test_pf_metrics.py::test_speedup_refused_across_hardware` · `unit` |
| E06-REQ-40 | `tests/unit/test_retention.py::test_threshold_unset_verdict` · `unit` |
| E06-REQ-41 | `tests/integration/test_precision_table.py::test_one_row_per_pair` · `integration`; real `bench` |
| E06-REQ-42 | `tests/integration/test_precision_table.py::test_unsupported_pair_recorded` · `integration` |
| E06-REQ-43 | `tests/unit/test_precision_table.py::test_quality_delta` · `unit` |
| E06-REQ-44 | `tests/integration/test_onnx_export.py::test_onnx_parity_tolerance` · `integration` |
| E06-REQ-45 | `tests/unit/test_independence.py::test_no_tensorserve_dependency` · `unit` |

#### 6.3 Owner picks a calibrated cascade on the Pareto frontier

Story: [story-owner-picks-a-calibrated-cascade-on-the-pareto-frontier.md](../bmad/initiative-substituterank/tickets/epic-efficient-inference/tickets/story-owner-picks-a-calibrated-cascade-on-the-pareto-frontier.md). After: [2, '5.1']. Owner step: yes.

| Case | Check method |
|---|---|
| E06-REQ-46 | `tests/unit/test_calibration.py::test_temperature_fit_on_validation` · `unit` |
| E06-REQ-47 | `tests/gates/test_frozen_guard_cascade.py::test_calibration_frozen_split_raises` · `gate` |
| E06-REQ-48 | `tests/unit/test_calibration.py::test_ece_hand_value` · `unit` |
| E06-REQ-49 | `tests/unit/test_calibration.py::test_reliability_bins` · `unit` |
| E06-REQ-50 | `tests/unit/test_calibration.py::test_negative_outcome_kept` · `unit` |
| E06-REQ-51 | `tests/unit/test_calibration.py::test_calibrator_manifest` · `unit` |
| E06-REQ-52 | `tests/unit/test_router_signals.py::test_signal_hand_values` · `unit` |
| E06-REQ-53 | `tests/integration/test_cascade.py::test_uncertain_query_routes_to_teacher` · `integration` |
| E06-REQ-54 | `tests/integration/test_cascade.py::test_confident_query_stays_on_student` · `integration` |
| E06-REQ-55 | `tests/unit/test_threshold_selector.py::test_missing_budget_names_oq3` · `unit` |
| E06-REQ-56 | `tests/unit/test_threshold_selector.py::test_best_ndcg_within_budget` · `unit` |
| E06-REQ-57 | `tests/unit/test_threshold_selector.py::test_no_config_meets_budget` · `unit` |
| E06-REQ-58 | `tests/integration/test_degraded_paths.py::test_teacher_timeout_returns_student_order` · `integration` |
| E06-REQ-59 | `tests/integration/test_degraded_paths.py::test_student_unavailable_no_rerank` · `integration` |
| E06-REQ-60 | `tests/integration/test_degraded_paths.py::test_teacher_manifest_mismatch_disables_escalation` · `integration` |
| E06-REQ-61 | `tests/integration/test_cascade.py::test_cascade_returns_permutation` · `integration` |
| E06-REQ-62 | `tests/unit/test_cascade_report.py::test_cascade_row_and_wrong_route_cost` · `unit` |
| E06-REQ-63 | `tests/unit/test_cascade_report.py::test_risk_coverage_points` · `unit` |
| E06-REQ-64 | `tests/unit/test_cascade_report.py::test_shortfall_recorded` · `unit` |
| E06-REQ-65 | `tests/gates/test_router_gate.py::test_learned_router_needs_shortfall` · `gate` |
| E06-REQ-66 | `tests/unit/test_pareto.py::test_non_dominated_points` · `unit` |
| E06-REQ-67 | `tests/unit/test_pareto.py::test_chosen_within_budget` · `unit` |
| E06-REQ-68 | `tests/unit/test_pareto.py::test_s5_verdict_lists_criteria` · `unit` |
| E06-REQ-69 | `tests/unit/test_freeze.py::test_frozen_cascade_config_hash` · `unit` |
| E06-REQ-70 | `tests/bench/test_pf_final.py::test_final_table_on_frozen_config` · `bench` + `needs_data` |
| E06-REQ-71 | `tests/integration/test_cascade.py::test_no_generative_llm_loaded` · `integration` |
| E06-REQ-72 | Owner review of the evidence register (manual) |

### E07 Serving, demo and research report

#### 7.1 Viewers search the local API

Story: [story-viewers-search-the-local-api.md](../bmad/initiative-substituterank/tickets/epic-serving-demo-and-report/tickets/story-viewers-search-the-local-api.md). After: ['epic-efficient-inference']. Owner step: no.

| Case | Check method |
|---|---|
| E07-REQ-01 | `tests/api/test_search.py::test_valid_query_returns_ranked_results` [`api`] |
| E07-REQ-01 | `tests/api/test_search.py::test_top_k_limits_result_count` [`api`] |
| E07-REQ-02 | `tests/api/test_search.py::test_result_fields_match_ct15` [`api`] |
| E07-REQ-03 | `tests/api/test_search.py::test_confidence_is_calibrated_pipeline_value` [`api`] |
| E07-REQ-04 | `tests/unit/test_api_imports.py::test_api_imports_only_inference` [`unit`]; `tests/api/test_search.py::test_search_calls_pipeline_once` [`api`] |
| E07-REQ-05 | `tests/api/test_health.py::test_health_reports_artifacts_and_schema_versions` [`api`] |
| E07-REQ-06 | `tests/api/test_search.py::test_response_carries_request_id_and_artifacts` [`api`] |
| E07-REQ-07, INV-20 | `tests/api/test_bounds.py::test_empty_query_returns_422_without_pipeline_call` [`api`] |
| E07-REQ-08, INV-20 | `tests/api/test_bounds.py::test_query_over_n_chars_returns_422` [`api`] |
| E07-REQ-09 | `tests/api/test_bounds.py::test_top_k_out_of_range_returns_422` [`api`] |
| E07-REQ-10 | `tests/api/test_bounds.py::test_rerank_k_outside_set_returns_422` [`api`] |
| E07-REQ-11 | `tests/api/test_errors.py::test_every_error_uses_ct15_envelope` [`api`] |
| E07-REQ-12, INV-20 | `tests/api/test_errors.py::test_both_branches_down_returns_503` [`api`]; `tests/integration/test_api_failure_paths.py::test_fp7_retrieval_unavailable` [`integration`] |
| E07-REQ-13 | `tests/integration/test_api_failure_paths.py::test_degraded_codes_stay_in_closed_set` [`integration`] |
| E07-REQ-14, INV-18 | `tests/integration/test_api_failure_paths.py::test_fp1_teacher_timeout_returns_student_order` [`integration`] |
| E07-REQ-15, INV-19 | `tests/integration/test_api_failure_paths.py::test_fp2_no_rerank_returns_fused_order` [`integration`] |
| E07-REQ-16 | `tests/integration/test_api_failure_paths.py::test_fp3_unparsed_query` [`integration`] |
| E07-REQ-17, INV-16 | `tests/integration/test_api_failure_paths.py::test_fp5_index_mismatch_serves_lexical_only` [`integration`] |
| E07-REQ-18 | `tests/integration/test_api_failure_paths.py::test_fp6_bm25_down_serves_dense_only` [`integration`] |
| E07-REQ-19, INV-13 | `tests/integration/test_api_failure_paths.py::test_fp4_missing_attribute_is_unknown` [`integration`] |
| E07-REQ-20 | `tests/api/test_violation_policy.py::test_filter_lists_violated_in_excluded` [`api`] |
| E07-REQ-21 | `tests/api/test_violation_policy.py::test_demote_ranks_violated_last` [`api`] |
| E07-REQ-22 | `tests/api/test_search.py::test_debug_timings_returns_ct18_stage_keys` [`api`] |
| E07-REQ-23 | `tests/integration/test_api_determinism.py::test_identical_requests_return_identical_order` [`integration`] |
| E07-REQ-24 | `tests/api/test_search.py::test_explanations_are_templates` [`api`] |
| E07-REQ-25 | `tests/api/test_openapi.py::test_openapi_matches_ct15_snapshot` [`api`] |
| INV-12 | `tests/integration/test_api_failure_paths.py::test_state_comes_from_evaluator_not_head2` [`integration`] |
| INV-14 | `tests/api/test_search.py::test_unknown_ranks_below_all_satisfied` [`api`] |
| INV-15 | `tests/api/test_search.py::test_soft_preference_never_removes` [`api`] |
| INV-21 | `tests/unit/test_api_imports.py::test_online_path_has_no_generative_llm` [`unit`] |

#### 7.2 Reviewers trace every report number

Story: [story-reviewers-trace-every-report-number.md](../bmad/initiative-substituterank/tickets/epic-serving-demo-and-report/tickets/story-reviewers-trace-every-report-number.md). After: ['epic-evaluation-harness-and-baselines', 'epic-efficient-inference']. Owner step: yes.

| Case | Check method |
|---|---|
| E07-REQ-26, INV-3 | `tests/gates/test_report_build.py::test_test_numbers_come_from_single_opening` [`gate`] |
| E07-REQ-27, INV-3 | `tests/gates/test_report_build.py::test_second_test_opening_fails_build` [`gate`] |
| E07-REQ-28 | `tests/gates/test_report_build.py::test_config_hash_mismatch_fails_build` [`gate`] |
| E07-REQ-29 | `tests/gates/test_report_build.py::test_frozen_hashes_beside_test_tables` [`gate`] |
| E07-REQ-30 | `tests/gates/test_report_build.py::test_comparisons_carry_all_template_fields` [`gate`] |
| E07-REQ-31 | `tests/gates/test_report_build.py::test_missing_template_field_fails_build` [`gate`] |
| E07-REQ-32, INV-22 | `tests/gates/test_report_build.py::test_every_number_links_raw_outputs` [`gate`] |
| E07-REQ-33 | `tests/gates/test_report_build.py::test_missing_raw_output_fails_build` [`gate`] |
| E07-REQ-34 | `tests/gates/test_report_build.py::test_build_prints_linked_number_count` [`gate`] |
| E07-REQ-34 | `tests/gates/test_report_real.py::test_real_report_links_resolve` [`gate`, `needs_data`, `slow`] (manual) |
| E07-REQ-35 | `tests/gates/test_report_build.py::test_final_tables_present_with_protocols` [`gate`] |
| E07-REQ-36 | `tests/gates/test_report_build.py::test_cross_protocol_comparison_fails_build` [`gate`] |
| E07-REQ-37 | `tests/gates/test_report_build.py::test_pe_beside_official_test` [`gate`] |
| E07-REQ-38 | `tests/gates/test_report_build.py::test_every_comparison_shows_paired_ci` [`gate`] |
| E07-REQ-39 | `tests/gates/test_report_build.py::test_single_seed_limitation_stated` [`gate`] |
| E07-REQ-40 | `tests/gates/test_report_build.py::test_error_analysis_by_category_and_bucket` [`gate`] |
| E07-REQ-41 | `tests/gates/test_report_build.py::test_published_references_labelled` [`gate`] |
| E07-REQ-42 | `tests/gates/test_report_build.py::test_negative_results_kept` [`gate`] |
| E07-REQ-43 | `tests/gates/test_report_build.py::test_pareto_plot_with_chosen_config` [`gate`] |
| E07-REQ-44 | `tests/gates/test_report_build.py::test_latency_section_reads_okr8` [`gate`] |
| E07-REQ-45 | `tests/gates/test_report_build.py::test_latency_without_trace_or_on_pod_fails` [`gate`] |
| E07-REQ-46 | `tests/gates/test_report_build.py::test_hnsw_point_shows_approximate_recall` [`gate`] |
| E07-REQ-47 | `tests/gates/test_cards.py::test_model_card_matches_manifests` [`gate`] |
| E07-REQ-48 | `tests/gates/test_cards.py::test_data_card_matches_manifests` [`gate`] |
| E07-REQ-49 | `tests/gates/test_report_build.py::test_environment_snapshot_written` [`gate`] |
| E07-REQ-50 | `tests/gates/test_report_build.py::test_outputs_land_in_d012_locations` [`gate`] |
| E07-REQ-51 | `tests/gates/test_docs_layout.py::test_no_documentation_at_repo_root` [`gate`] |
| E07-REQ-52 | `tests/gates/test_training_instructions.py::test_every_trained_artifact_has_instructions` [`gate`] |
| E07-REQ-53 | `tests/gates/test_secrets.py::test_no_runpod_key_in_docs_or_records` [`gate`] |
| E07-REQ-54, INV-24 | `tests/gates/test_training_instructions.py::test_gated_steps_carry_owner_approval_note` [`gate`] |
| E07-REQ-55 | `tests/gates/test_evidence_rows.py::test_each_measured_number_has_a_draft_row` [`gate`] |
| E07-REQ-56 | `tests/gates/test_claims_check.py::test_claims_without_evidence_stay_target_only` [`gate`] |
| E07-REQ-57 | `tests/gates/test_claims_check.py::test_measured_claim_links_report_row` [`gate`] |
| E07-REQ-58 | `tests/gates/test_claims_check.py::test_verified_needs_owner_checklist` [`gate`]; Manual: owner ticks the checklist |
| E07-REQ-59 | `tests/gates/test_claims_check.py::test_listed_technologies_appear_in_run_records` [`gate`] |

#### 7.3 A clean environment runs the demo gate

Story: [story-a-clean-environment-runs-the-demo-gate.md](../bmad/initiative-substituterank/tickets/epic-serving-demo-and-report/tickets/story-a-clean-environment-runs-the-demo-gate.md). After: [1, 2]. Owner step: yes.

| Case | Check method |
|---|---|
| E07-REQ-60 | `tests/integration/test_demo_gate.py::test_demo_starts_from_frozen_artifacts` [`integration`] |
| E07-REQ-61 | `tests/integration/test_demo_gate.py::test_artifact_mismatch_stops_demo` [`integration`] |
| E07-REQ-62 | `tests/integration/test_demo_gate.py::test_step1_b0_b1_beside_final_with_states` [`integration`] |
| E07-REQ-63 | `tests/integration/test_demo_gate.py::test_step2_negation_violation_caught` [`integration`] |
| E07-REQ-64, INV-13 | `tests/integration/test_demo_gate.py::test_step3_missing_attribute_shows_unknown` [`integration`] |
| E07-REQ-65, INV-18 | `tests/integration/test_demo_gate.py::test_step4_forced_teacher_timeout` [`integration`] |
| E07-REQ-66 | `tests/integration/test_demo_gate.py::test_step5_reproduces_report_row` [`integration`] |
| E07-REQ-67 | `tests/integration/test_demo_gate.py::test_step5_mismatch_fails` [`integration`] |
| E07-REQ-68, INV-21 | `tests/unit/test_demo_static.py::test_demo_calls_only_local_api` [`unit`] |
| E07-REQ-69 | `tests/integration/test_demo_gate.py::test_error_envelope_displayed` [`integration`]; Manual (browser): the page shows the same code and message |
| E07-REQ-70 | `tests/unit/test_demo_static.py::test_no_external_images` [`unit`] |
| E07-REQ-71 | `tests/unit/test_demo_static.py::test_no_hardcoded_confidence` [`unit`]; `tests/integration/test_demo_gate.py::test_confidence_comes_from_api` [`integration`] |
| E07-REQ-72 | `tests/gates/test_readme_quickstart.py::test_quickstart_commands_resolve` [`gate`] |
| E07-REQ-72 | Manual (owner, clean environment) |
| E07-REQ-73 | `tests/gates/test_readme_quickstart.py::test_missing_artifact_named_with_build_command` [`gate`] |
| E07-REQ-74 | `tests/gates/test_completion_tracker.py::test_tracker_items_done_or_gap` [`gate`] |
| E07-REQ-75 | `tests/gates/test_docs_links.py::test_relative_links_resolve` [`gate`]; Manual: owner review against BUILD_PLAN.md §5 |
| E07-REQ-76 | Manual (local CI run before closure) |
| E07-REQ-77, INV-24 | `tests/gates/test_readme_quickstart.py::test_readme_states_deployment_gate` [`gate`] |
| INV-23 | `tests/gates/test_independence.py::test_no_tensorserve_dependency` [`gate`] |

### E08 Stretch extensions

Not refined (stretch tier, left thin).
