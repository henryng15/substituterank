---
id: 2
type: story
title: "B0 and B1 baselines reproduce from stored data and config"
parent: epic-evaluation-harness-and-baselines
covers: [E02-REQ-63, E02-REQ-64, E02-REQ-65, E02-REQ-66, E02-REQ-67, E02-REQ-68, E02-REQ-69, E02-REQ-70, E02-REQ-71, E02-REQ-72, E02-REQ-73, E02-REQ-74, E02-REQ-75, E02-REQ-76, E02-REQ-77, E02-REQ-78, E02-REQ-79, E02-REQ-80, E02-REQ-81, E02-REQ-82, E02-REQ-83, E02-REQ-84, E02-REQ-85, E02-REQ-86]
okrs: [OKR-1, OKR-2, OKR-11]
invariants: [INV-2, INV-3, INV-16, INV-22, INV-24]
context: [docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, docs/plans/BENCHMARK_PLAN.md, docs/plans/BUILD_PLAN.md]
after: [1, '1.3']
refined: false
hitl: true
risk: high
---

# B0 and B1 baselines reproduce from stored data and config

## Description

The owner builds the B0 BM25 index over the CT-03 catalog with k1 and b tuned on validation, and the B1 exact flat index over pretrained `BAAI/bge-small-en-v1.5` embeddings, each with its CT-09 / CT-10 manifest. Both run through the retrieval-only `SearchPipeline` skeleton (CT-14, E02 row: `from_config`, AD-9 startup check, stage timer, one branch per system), and the first validation benchmark reports B0 and B1 under P-A and P-B with paired CIs. A clean rerun from raw files reproduces it, which closes the S1 exit "baseline results reproduce from stored data and config" and tracker item 2. Person steps: the owner approves the BGE download (INV-24) and approves the proposed evidence rows. E03 entries 1, 3 and 5 consume this story's B0 index, B1 baseline and skeleton.

## Requirements

### B0 BM25

- **E02-REQ-63 — B0 index:** WHEN the B0 build runs, the BM25 indexer shall index the CT-05 serialization of every CT-03 catalog product.
- **E02-REQ-64 — B0 tuning (INV-2):** WHEN B0 tuning runs, the tuner shall choose k1 and b from the config grid by the validation metric that `configs/retrieval.yaml` names.
- **E02-REQ-65 — B0 manifest:** The BM25 indexer shall write a CT-10 manifest holding library and version, k1, b, tokenizer settings, `catalog_sha256` and `serialization_version`.

### B1 pretrained BGE exact search

- **E02-REQ-66 — BGE download gate (INV-24):** IF the owner has not approved the `BAAI/bge-small-en-v1.5` download, THEN the B1 builder shall stop before any network call.
- **E02-REQ-67 — B1 model manifest:** WHEN B1 loads its encoder, the B1 builder shall write a CT-09 manifest with the exact Hugging Face revision and query-prefix setting.
- **E02-REQ-68 — B1 exact index (AD-10):** The B1 builder shall build a flat inner-product index over L2-normalized float32 embeddings of every catalog product.
- **E02-REQ-69 — B1 index manifest:** The B1 builder shall write a CT-10 manifest holding model revision, dimension, normalization, distance, ID-map hash, `catalog_sha256` and `serialization_version`.

### SearchPipeline skeleton (retrieval only)

- **E02-REQ-70 — Pipeline construction (CT-14):** WHEN `SearchPipeline.from_config` runs, the pipeline shall load the CT-09 and CT-10 manifests and record its startup health state.
- **E02-REQ-71 — Manifest check (AD-9, INV-16):** IF an encoder–index compatibility field differs, THEN the pipeline shall refuse the dense index and record the mismatched field.
- **E02-REQ-72 — Refused B1:** IF the dense index is refused during a B1 evaluation, THEN the evaluation command shall stop, naming the mismatched field.
- **E02-REQ-73 — Unknown manifest version:** IF a CT-09 or CT-10 manifest has an unknown `schema_version`, THEN the manifest reader shall stop with an error naming it.
- **E02-REQ-74 — Absent stages:** The pipeline shall list every unbuilt stage as absent in its health state and in the run record.
- **E02-REQ-75 — Stage timer:** The pipeline shall return elapsed milliseconds for each built stage and `total`, keyed by the CT-18 stage names.
- **E02-REQ-76 — One branch per system:** WHEN an evaluation names B0 or B1, the pipeline shall run only that system's retrieval branch.
- **E02-REQ-77 — Deterministic order (AD-19):** WHEN the same request runs twice on fixed artifacts, the pipeline shall return the identical ranked list.
- **E02-REQ-78 — P-B through the pipeline (AD-2):** The P-B evaluation command shall obtain every ranked list through `SearchPipeline.search`.

### First benchmark, reproducibility and evidence

- **E02-REQ-79 (OKR-1) — First ranking benchmark:** WHEN the S1 benchmark runs, the evaluator shall report B0 and B1 validation nDCG@10, nDCG@20 and MAP under P-A and P-B.
- **E02-REQ-80 (OKR-2) — First recall benchmark:** WHEN the S1 benchmark runs, the evaluator shall report B0 and B1 validation Recall@10, @50, @100 and MRR under P-B.
- **E02-REQ-81 — B1 against B0:** WHEN the S1 benchmark runs, the report builder shall report B1 − B0 with a paired 95% CI for each ranking and recall metric.
- **E02-REQ-82 — B0 reproducibility:** WHEN preprocess, split, B0 build and evaluation rerun from raw files with one config, the reproducibility gate shall reproduce B0 metrics exactly.
- **E02-REQ-83 — B1 reproducibility:** WHEN B1 reruns with one config, the reproducibility gate shall match its metrics within the tolerance in `configs/evaluation.yaml`.
- **E02-REQ-84 — Missing tolerance:** IF the B1 tolerance key is missing from `configs/evaluation.yaml`, THEN the reproducibility gate shall fail, naming the key.
- **E02-REQ-85 (OKR-11) — S1 evidence rows:** WHEN both reproducibility gates pass, the evaluation shall propose B0 and B1 evidence rows with every INV-22 field for owner approval.
- **E02-REQ-86 — Validation labels only (INV-3):** The S1 benchmark shall read labels only from the `train` and `validation` splits.

## Invariants & Boundaries

- Binding invariants: `INV-2` (k1 and b from validation, E02-REQ-64), `INV-3` (no frozen split read in S1, E02-REQ-86), `INV-16` (the AD-9 check refuses a mismatched dense index, E02-REQ-71), `INV-22` (every number carries its run record and per-query file through story 1's builder, E02-REQ-85), `INV-24` (no download without approval, E02-REQ-66).
- Must not change: E01's CT-03 catalog, CT-04 manifest and CT-05 serializer; story 1's metric values and report rules.
- Must not do: RRF fusion, the fine-tuned index or the FP-5 / FP-6 / FP-7 serving fallbacks (E03 entry 5); any reranker stage (E04); HNSW (AD-10: exact first).

## Verification

Fixture inputs: E01's processed `esci_tiny` fixture split (7 US catalog products P001 … P007, official train queries 1–4, official test queries 5–6, seed 13) and a tiny random-init encoder `tests/fixtures/tiny_encoder/` (dimension 8, hand-written tokenizer, no download). Real-data rows run after the owner's ESCI and BGE download approvals and read `data/processed/` and `indexes/`.

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E02-REQ-63 | Build B0 on the fixture catalog | Index `n_items` 7; the ID map lists P001 … P007 with `product_locale` us; query "usb-c cable 100w 2m braided" returns only catalog keys | `tests/integration/test_b0_bm25.py::test_index_covers_catalog [integration, fixture]` |
| E02-REQ-64 | Grid {k1: [0.9, 1.2], b: [0.4, 0.75]}, `selection_metric: ndcg@10` on fixture validation | Run record lists 4 validation values; chosen (k1, b) is their argmax; `selection_reason` names validation ndcg@10; no test query scored | `tests/integration/test_b0_bm25.py::test_k1_b_chosen_on_validation [integration, fixture]` |
| E02-REQ-65 | Read the B0 `indexes/<index_id>/MANIFEST.json` | `index_kind` bm25; `index_type` library name and version; `k1`, `b`, tokenizer settings; `catalog_sha256` equals CT-03's; `serialization_version` v1; `build_seconds`, `size_bytes` present | `tests/unit/test_index_manifest.py::test_bm25_manifest_fields [unit]` |
| E02-REQ-66 | B1 build with no approval flag, sockets blocked | Stops with an error naming `BAAI/bge-small-en-v1.5` and the approval key; no socket opened | `tests/unit/test_download_gate.py::test_bge_download_needs_approval [unit]` |
| E02-REQ-67 | B1 build with `tiny_encoder`; real run with the approved BGE | CT-09 has `role` bi_encoder, `base_checkpoint` revision (commit SHA on the real run), `embedding_dim`, `normalization` l2, `similarity` cosine and the query-prefix setting | `tests/integration/test_b1_exact.py::test_model_manifest_revision_and_prefix [integration, fixture]` |
| E02-REQ-68 | `tiny_encoder` over the 7 products; 3 fixture queries | Every stored vector has norm 1 ± 1e-6, dtype float32; top-7 order equals brute-force cosine with key tie-break | `tests/integration/test_b1_exact.py::test_flat_ip_matches_brute_force [integration, fixture]` |
| E02-REQ-69 | Read the B1 index manifest | `index_kind` vector, `index_type` flat_ip, `model_revision`, `embedding_dim` 8, `normalization` l2, `distance` inner_product, `id_map_sha256`, `catalog_sha256`, `serialization_version`, `n_items` 7 | `tests/unit/test_index_manifest.py::test_vector_manifest_fields [unit]` |
| E02-REQ-70 | `from_config` on fixture B0 + B1 manifests | Health `healthy`; health lists both manifest IDs and their `schema_version` | `tests/integration/test_pipeline_skeleton.py::test_from_config_health [integration, fixture]` |
| E02-REQ-71 | Index manifest edited one field at a time: `model_revision`, `embedding_dim` 16, `normalization` none, `distance`, `serialization_version` v2, `catalog_sha256` | Each start refuses the dense index; health names the mismatched field; BM25 still loads | `tests/unit/test_manifest_check.py::test_mismatch_refuses_dense [unit]` |
| E02-REQ-72 | B1 evaluation with `embedding_dim` 16 in the index manifest | Command exits non-zero naming `embedding_dim`; no CT-12 file written | `tests/integration/test_pipeline_skeleton.py::test_b1_eval_stops_on_refused_index [integration, fixture]` |
| E02-REQ-73 | CT-10 manifest with `schema_version` 99 | Reader raises naming version 99; the pipeline does not start | `tests/unit/test_manifest_check.py::test_unknown_schema_version_stops [unit]` |
| E02-REQ-74 | Health and run record after `from_config` | `extract`, `fuse`, `rerank_student`, `rerank_teacher`, `verify`, `rank_and_explain` listed as absent | `tests/integration/test_pipeline_skeleton.py::test_absent_stages_listed [integration, fixture]` |
| E02-REQ-75 | One B0 search | `timings_ms` keys exactly `retrieve_bm25` and `total`; each ≥ 0; `total` ≥ `retrieve_bm25` | `tests/integration/test_pipeline_skeleton.py::test_stage_timer_keys [integration, fixture]` |
| E02-REQ-76 | Evaluate system B0, then B1 | B0 run calls only `retrieve_bm25`; B1 run calls only `retrieve_dense`; CT-12 `system_id` matches | `tests/integration/test_pipeline_skeleton.py::test_one_branch_per_system [integration, fixture]` |
| E02-REQ-77 | Same request twice for B0 and for B1 | Identical `product_id` order and scores | `tests/integration/test_pipeline_skeleton.py::test_deterministic_order [integration, fixture]` |
| E02-REQ-78 | P-B evaluation with a counting stub pipeline over 3 queries | `search` called 3 times; no direct index call from `evaluation/` | `tests/integration/test_protocols.py::test_pb_calls_pipeline_search [integration, fixture]` |
| E02-REQ-79 (OKR-1) | S1 benchmark on the fixture; real run on validation | P-A and P-B reports for B0 and B1, each with `ndcg@10`, `ndcg@20`, `map`, split `validation` and the split manifest hash; real values come only from the run | `tests/integration/test_s1_benchmark.py::test_ranking_reports_shape [integration, fixture]`; `tests/gates/test_baseline_runs.py::test_s1_ranking_reports [gate, needs_data]` |
| E02-REQ-80 (OKR-2) | Same runs | P-B reports hold `recall@10`, `recall@50`, `recall@100`, `mrr` and `recall_is_lower_bound: true`, under E-only and E + S label sets until O-04 is answered | `tests/integration/test_s1_benchmark.py::test_recall_reports_shape [integration, fixture]`; `tests/gates/test_baseline_runs.py::test_s1_recall_reports [gate, needs_data]` |
| E02-REQ-81 | Same runs | `comparisons[]` has one B1 − B0 entry per metric with `ci95_low`, `ci95_high`, `n_resamples`, `paired: true` | `tests/integration/test_s1_benchmark.py::test_b1_minus_b0_comparisons [integration, fixture]` |
| E02-REQ-82 | Delete `data/processed/` and `indexes/`; rerun preprocess, split, B0 build and evaluation from `data/raw/` | Same `split_manifest_sha256`, `catalog_sha256`, k1, b and B0 metrics byte for byte | `tests/gates/test_reproducibility.py::test_b0_rerun_exact [gate, needs_data, slow]` |
| E02-REQ-83 | Rerun B1 encoding and evaluation | Every B1 metric differs from the stored run by at most `reproducibility.b1_tolerance` | `tests/gates/test_reproducibility.py::test_b1_rerun_within_tolerance [gate, needs_data, slow]` |
| E02-REQ-84 | Fixture `configs/evaluation.yaml` without `reproducibility.b1_tolerance` | Gate fails naming `reproducibility.b1_tolerance` | `tests/gates/test_reproducibility.py::test_missing_tolerance_key_fails [gate]` |
| E02-REQ-85 (OKR-11) | Both gates passed on real data | Proposal file lists B0 and B1 rows with protocol, split hash, command, config hash, seed, hardware, per-query path and date; run records keep their label until the owner approves | `tests/gates/test_baseline_runs.py::test_evidence_rows_proposed [gate, needs_data]` |
| E02-REQ-86 | S1 benchmark on the fixture | Opening ledger empty; the split loader logged only `train` and `validation` reads | `tests/gates/test_frozen_guard.py::test_s1_benchmark_reads_no_frozen_split [gate]` |

Verify: after the owner approves the ESCI and BGE downloads, delete `data/processed/` and `indexes/`, rerun preprocess, split, B0 build and the S1 benchmark from `data/raw/`, and run `uv run pytest -m "gate and needs_data" tests/gates/test_reproducibility.py tests/gates/test_baseline_runs.py`: B0 metrics match exactly, B1 within the configured tolerance, and the validation P-A and P-B reports show B1 − B0 with paired 95% CIs.

## References

- parent — docs/bmad/initiative-substituterank/tickets/epic-evaluation-harness-and-baselines/epic-evaluation-harness-and-baselines.md, section Requirements
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md (AD-2, AD-8, AD-9, AD-10, AD-13, AD-17, AD-19), Test architecture
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md (CT-03, CT-05, CT-09, CT-10, CT-11, CT-14, CT-18)
- plan — docs/plans/BUILD_PLAN.md, sections 2 (S1), 5

## Notes

- Assumption: the BM25 library (`bm25s` or Pyserini) and tokenizer are fixed in the E02 arch-epic at S1 start (spine deferred decision); the criteria hold for either.
- Assumption: the B1 query-prefix setting (BGE instruction prefix or none) comes from `configs/retrieval.yaml` and is recorded; the E03 arch-epic owns the same choice for B2.
- Open question: The B1 reproducibility tolerance value (spine deferred decision: E02 arch-epic, first S2 rerun); E02-REQ-84 fails the gate until it is set.
- Open question: Default relevant label set for Recall@K and MRR (O-04); until answered, the S1 benchmark reports E-only and E + S side by side.
- Assumption: "the evaluation proposes evidence rows" means a proposal file the owner reviews; label moves and the workspace register stay with the owner (BUILD_PLAN.md §5).
- Decision (2026-12-22): B0 uses `bm25s` (method lucene) with a fixed tokenizer (lowercase, `[^\W_]+`, no stopwords, no stemming, so negations survive, INV-6); k1 x b come from `configs/retrieval.yaml` and are chosen by validation P-B nDCG@10, grid order breaking ties. B1 is `BAAI/bge-small-en-v1.5` at revision `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`, CLS pooling, max 256 tokens, the BGE query prefix (products get none), embeddings saved as `indexes/<index_id>/embeddings.npy` under a faiss `IndexFlatIP`; the download needs `--approved-by` or `downloads.approved_by`. Rows of both indexes follow (`product_locale`, `product_id`) order, so ties break by score, then key (AD-19). `SearchRequest.candidate_ids` (evaluation only) lets P-A score just the judged list through the same `SearchPipeline.search` as P-B (AD-2). P-A judges with the reduced version, P-B with every US judgment (`large_version`). Labels load only from official-train rows. `reproducibility.b1_tolerance` stays unset until the owner picks a value; 1e-6 is proposed. Code: `src/substituterank/retrieval/`, `src/substituterank/inference/pipeline.py`, `src/substituterank/evaluation/run_baselines.py`.
