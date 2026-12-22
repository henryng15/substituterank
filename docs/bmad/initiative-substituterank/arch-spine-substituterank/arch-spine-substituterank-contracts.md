---
title: "SubstituteRank · Architecture spine · Cross-component contracts"
template: arch-spine
companion_of: arch-spine-substituterank.md
status: final
created: 2026-12-21
updated: 2026-12-21
version: 1.1.0
---

# SubstituteRank · Cross-component contracts (CT-01 … CT-18)

Companion to the [architecture spine](arch-spine-substituterank.md). Each contract lists only the **spine-fixed fields**: the fields that two capabilities built separately could get incompatibly wrong. Everything else (dtypes beyond those shown, optional columns, exact payload examples) belongs to the owning capability's `arch-epic` ([Explicitly deferred decisions](arch-spine-substituterank.md#explicitly-deferred-decisions)). Fields taken from the settled sources carry no tag. Fields this spine adds carry `[ASSUMPTION: ...]` until an `arch-epic` or the owner confirms them.

Every contract with a persisted form has a `schema_version` field (integer, starts at 1). A reader that finds an unknown `schema_version` stops with an error. It does not guess (AD-9).

Producer and consumer epics (E01 … E08) are the PRD's; the spine's [Capability map](arch-spine-substituterank.md#capability-map) and the [crosswalk §2](../spine-prd-crosswalk.md#2-contract-ownership-by-epic) list them. This version resolves SC-1 (B0/B1 and their manifests in E02), SC-2 (CT-14 staged by epic), SC-4 (protocol ownership) and SC-5 (CT-17 in E06).

## Table of Contents

- [CT-01 — Raw data manifest](#ct-01--raw-data-manifest) · hashes of downloaded ESCI files
- [CT-02 — Processed examples table](#ct-02--processed-examples-table) · joined parquet
- [CT-03 — Product catalog table](#ct-03--product-catalog-table) · unique US products, catalog hash
- [CT-04 — Split manifest](#ct-04--split-manifest) · query-grouped splits, hashes
- [CT-05 — Product text serialization](#ct-05--product-text-serialization) · field markers, version
- [CT-06 — Structured query constraints](#ct-06--structured-query-constraints) · query parse JSON
- [CT-07 — Product attribute record](#ct-07--product-attribute-record) · attribute store
- [CT-08 — Constraint state and evaluation result](#ct-08--constraint-state-and-evaluation-result) · Satisfied / Violated / Unknown
- [CT-09 — Model artifact manifest](#ct-09--model-artifact-manifest) · checkpoint provenance
- [CT-10 — Index manifest](#ct-10--index-manifest) · BM25 and vector index compatibility
- [CT-11 — Run record](#ct-11--run-record) · training and evaluation provenance
- [CT-12 — Per-query outputs](#ct-12--per-query-outputs) · raw ranked lists for recomputation
- [CT-13 — Metrics report](#ct-13--metrics-report) · per protocol P-A … P-F
- [CT-14 — Inference pipeline interface](#ct-14--inference-pipeline-interface) · one object for API, benchmark, evaluation
- [CT-15 — Search API](#ct-15--search-api) · `/search` and `/health`, `degraded`
- [CT-16 — Challenge set item and freeze manifest](#ct-16--challenge-set-item-and-freeze-manifest) · P-D ground truth
- [CT-17 — Teacher score cache](#ct-17--teacher-score-cache) · distillation input
- [CT-18 — Latency trace](#ct-18--latency-trace) · per-stage timings for P-F

## CT-01 — Raw data manifest

- **Producer → consumers:** E01 data ingest → E01 preprocessing, every run record (CT-11).
- **Path:** `data/raw/MANIFEST.json` (git-ignored with the data) and a copy in the S0 note under `docs/environment/` `[ASSUMPTION: S0 note location; E01 Notes hold the open path]`.
- **Spine-fixed fields:** `schema_version`; `dataset` (`esci`); `source_url`; `source_revision` (git commit or release tag of `amazon-science/esci-data`) `[ASSUMPTION: commit SHA]`; `files[]` with `name`, `sha256`, `bytes`, `rows`; `license` (`Apache-2.0`, confirmed in S0); `downloaded_at` (ISO 8601 UTC); `approved_by` (owner approval reference).
- **Failure to detect:** a file whose SHA-256 differs from the manifest. Preprocessing stops.

## CT-02 — Processed examples table

- **Producer → consumers:** E01 preprocessing → splits (CT-04), E02 … E06 training and evaluation.
- **Path:** `data/processed/examples.parquet` (git-ignored).
- **Spine-fixed fields** (from [ARCHITECTURE.md §5](../../../ARCHITECTURE.md#5-data-contracts-and-failures-to-detect)): `example_id`, `query_id`, `query`, `product_id`, `product_locale`, `esci_label` (raw value, one of `E`, `S`, `C`, `I`) `[ASSUMPTION: the raw parquet stores single letters; confirmed in S0]`, `small_version`, `large_version`, `split` (the official `train` / `test` column, kept unchanged), `source` (from `sources.csv`, joined on `query_id`).
- **Rules:** rows are US locale only (D-004). The join key is (`product_locale`, `product_id`) (AD-5). Product text fields stay in CT-03 and join by key. They are not copied into this table `[ASSUMPTION: avoids two copies of product text drifting]`. The conflicting-label resolution rule (drop or majority) is a config value and is recorded in the run record.
- **Failure to detect** (from ARCHITECTURE.md §5): missing product rows after the join; one (query, product) pair with conflicting labels; non-US rows; HTML stripping that removed digits or `not` / `without`.

## CT-03 — Product catalog table

- **Producer → consumers:** E01 → serialization (CT-05), BM25 and vector indexes (CT-10, E02 and E03), attribute extraction (CT-07, E05), API result display (E07).
- **Path:** `data/processed/products.parquet` (git-ignored).
- **Spine-fixed fields:** `product_id`, `product_locale`, `product_title`, `product_description` (HTML-normalized), `product_bullet_point`, `product_brand`, `product_color`.
- **Catalog hash:** SHA-256 over the sorted (`product_locale`, `product_id`) list plus the serialization version (CT-05) `[ASSUMPTION: exact hash recipe fixed in the E01 arch-epic]`. CT-10 records this hash.
- **Rule:** the catalog is every unique US product in the products file. Protocol P-B retrieves over this whole table.

## CT-04 — Split manifest

- **Producer → consumers:** E01 splits → every trainer, the negative miner, calibration, evaluation, the frozen-test guard (AD-7).
- **Path:** `data/processed/splits/MANIFEST.json` plus one ID list file per split (git-ignored). The manifest hash is cited in every run record.
- **Spine-fixed fields:** `schema_version`; `split_manifest_sha256` (over the canonical JSON of the manifest without this field); `inputs` (CT-01 file hashes, CT-02 table hash); `config_sha256`; `seed`; `splits` with these keys:
  - `train` — query IDs carved from official `train`, minus validation.
  - `validation` — about 10% of official-train queries, grouped by `query_id`, near-duplicate clusters kept together.
  - `test_official` — `split == "test"`, US. Frozen.
  - `test_unseen_product` — held-out test queries with product IDs that never appear in a training query's candidate list. Frozen.
  - `challenge` — pointer to the CT-16 freeze manifest. Frozen.
  - each split entry carries `query_ids_file`, `query_ids_sha256`, `n_queries`, `n_pairs`, `label_distribution` (E/S/C/I counts, measured).
- **Also:** `unseen_product_ids_file` and its hash; `near_duplicate_method` and threshold; `frozen: true` for the three frozen splits.
- **Failure to detect** (from ARCHITECTURE.md §5): one query or near-duplicate cluster in two splits; an unseen-product test product in training pairs, in the MLM corpus or in MAVE training rows; validation carved by row instead of by query.

## CT-05 — Product text serialization

- **Owner:** E01 (`src/substituterank/data_processing/serialize.py` `[ASSUMPTION: module name]`). Every trainer, the indexer and the online pipeline call this one function (AD-14).
- **Format** (from [ARCHITECTURE.md §2](../../../ARCHITECTURE.md#2-product-text-format-for-transformers)): fields in the order `[TITLE] [BRAND] [COLOR] [FEATURES] [DESCRIPTION]`, one marker per field. `[FEATURES]` comes from `product_bullet_point`. Empty fields are omitted with their marker `[ASSUMPTION]`.
- **Must keep:** numbers, units, model numbers (e.g. `A2337`), negation and stopwords (`not`, `without`, `no`).
- **Config values:** field order, field subset (title-only ablation), truncation priority (title and features first), maximum tokens per model family.
- **Spine-fixed fields:** `serialization_version` (string, e.g. `v1`), recorded in CT-09, CT-10 and CT-17. A model and an index with different `serialization_version` values are incompatible.

## CT-06 — Structured query constraints

- **Producer → consumers:** E05 query extractor (rules in S3, neural in S4) → constraint evaluator (CT-08), ranking (E04, E06), API response (E07), P-D evaluation (E02).
- **Shape** (from [ARCHITECTURE.md §3](../../../ARCHITECTURE.md#3-structured-constraint-representation)): `{category, constraints[], preferences[], exclusions[]}`. Each constraint is `{attribute, operator, value, hard}`.
- **Spine-fixed fields:** `schema_version`; `attribute` drawn from the attribute schema registry (attribute schema v0, ARCHITECTURE.md §3.1, confirmed in S3/S4); `operator` in the closed set `>=`, `>`, `<=`, `<`, `=`, `!=`, `in`, `compatible_with` `[ASSUMPTION: set beyond >=, <, = fixed in the E05 arch-epic]`; `value` in the attribute's canonical unit after normalization, plus `raw_text` and `unit_raw`; `hard` (bool); `span` (character offsets in the query) `[ASSUMPTION]`; `extractor` (`rules` or `neural`) and `extractor_version`; `parse_status` at the object level: `parsed`, `empty` (nothing found) or `failed`.
- **Rule:** `price_usd` parses but always evaluates to Unknown on ESCI (O-05 recommendation).

## CT-07 — Product attribute record

- **Producer → consumers:** E05 product extractor (offline) → attribute store → evaluator (online; E06, E07).
- **Path:** `data/processed/attributes/<extractor_version>.parquet` (git-ignored) `[ASSUMPTION]`.
- **Spine-fixed fields:** `product_locale`, `product_id`, `attribute`, `value` (canonical unit), `unit` (canonical), `raw_text`, `evidence_field` (title / bullet / description / brand / color), `evidence_span` (character offsets in that field), `extractor`, `extractor_version`, `confidence` (neural only; null for rules).
- **Rules:** a missing row means "no evidence". The evaluator maps a missing row to Unknown, never to Satisfied (AD-4). There is no `price_usd` row on ESCI. Canonical units: W, m, GB (decimal, 1 TB = 1,000 GB), L, V, USD.

## CT-08 — Constraint state and evaluation result

- **Owner:** E05 deterministic evaluator (`src/substituterank/constraints/`).
- **Enum `ConstraintState`:** exactly `Satisfied`, `Violated`, `Unknown`. No other value. Serialized as the lowercase strings `satisfied`, `violated`, `unknown` `[ASSUMPTION: wire casing]`.
- **Per (candidate, hard constraint):** `{attribute, operator, target_value, product_value|null, state, evidence_field|null, evidence_span|null}`.
- **Per candidate:** `eligible` = no constraint in state `Violated`; `n_satisfied`, `n_unknown`, `n_violated`; `soft_score_adjustment` from preferences (preferences never remove a candidate).
- **Ordering rule** (from ARCHITECTURE.md §3.2): eligible candidates with Unknown rank below eligible all-Satisfied candidates. Violated candidates are filtered or demoted by the `violation_policy` config (`filter` or `demote`, decision O-07; default `filter` with an excluded list).
- **Neural Head 2 output** (teacher constraint head) uses the same three labels but is a **separate field** (`neural_constraint_probs`). It never overwrites `state` (AD-3).

## CT-09 — Model artifact manifest

- **Producer → consumers:** E02 writes the first one (pretrained B1 encoder); every trainer epic (E03, E04, E05, E06) writes its own → index builder, online pipeline, evaluation, run records.
- **Path:** `<artifact_dir>/MANIFEST.json` next to the checkpoint, tokenizer and config. Artifact directories are git-ignored (`/models/`, `/checkpoints/`).
- **Spine-fixed fields:** `schema_version`; `artifact_id` `[ASSUMPTION: <cap>-<model>-<run_id>]`; `role` (`bi_encoder`, `teacher`, `student_ce`, `student_bi`, `query_extractor`, `product_extractor`, `calibrator`, `router`); `base_checkpoint` and its exact Hugging Face revision (commit SHA); `run_id` (CT-11); `split_manifest_sha256`; `serialization_version`; `max_seq_len`; for encoders: `embedding_dim`, `normalization` (`l2` or `none`), `similarity` (`cosine` or `dot`); for classifiers: `label_order` (e.g. `["E","S","C","I"]`), head names, `temperature` if calibrated; `files[]` with `sha256`; `precision` (`fp32`, `fp16`, `int8`); `backend` (`pytorch`, `onnx`).
- **Failure to detect:** a checkpoint chosen on test (the run record must name a validation metric as the reason); a seed missing from the record.

## CT-10 — Index manifest

- **Producer → consumers:** E02 builds the BM25 index (B0) and the exact flat index for pretrained BGE (B1) (SC-1); E03 builds the fine-tuned vector index → online pipeline startup check (AD-9), evaluation P-B / P-E.
- **Path:** `indexes/<index_id>/MANIFEST.json` (git-ignored).
- **Spine-fixed fields** (from ARCHITECTURE.md §5): `schema_version`; `index_id`; `index_kind` (`bm25` or `vector`); `index_type` (`flat_ip`, `hnsw`, or the BM25 library name and version); `model_artifact_id` and `model_revision` (vector only); `embedding_dim`; `normalization`; `distance` (`inner_product` on L2-normalized vectors = cosine); `id_map_file` and `id_map_sha256` (row position → (`product_locale`, `product_id`)); `catalog_sha256` (CT-03); `serialization_version`; `n_items`; `build_seconds`, `size_bytes` (measured); BM25 `k1`, `b` and tokenizer settings; HNSW parameters when used.
- **Compatibility rule:** the online pipeline refuses a vector index whose `model_revision`, `embedding_dim`, `normalization`, `distance`, `serialization_version` or `catalog_sha256` differs from the loaded encoder and catalog.

## CT-11 — Run record

- **Producer → consumers:** every training, mining, distillation, calibration and evaluation command → evidence docs, the workspace evidence register, reports, MLflow mirror. E01 opens the writer with its first S0/S1 runs; E02's gate tests validate it.
- **Path:** `experiments/<run_id>/run.json`, plus `config.resolved.yaml`, `log.txt`, `metrics.json` and `per_query/` in the same folder. Only small text files are tracked `[ASSUMPTION: tracking policy for experiments/ is decided with O-12]`; checkpoints under `experiments/**/checkpoints/` stay git-ignored.
- **Spine-fixed fields** (from [TRAINING_PLAN.md §9](../../../plans/TRAINING_PLAN.md#9-required-record-for-every-training-run)): `schema_version`; `run_id`; `capability`; `command` (exact argv); `git_commit` and `git_dirty`; `config_file`, `config_sha256` (SHA-256 of the resolved config as canonical JSON with sorted keys); `seed`; `split_manifest_sha256`; `raw_manifest_sha256`; `base_checkpoint_revision`; `hardware` (CPU model, logical CPUs, RAM, GPU name, VRAM, OS / WSL kernel); `library_versions` (from the lockfile: torch, transformers, sentence-transformers, faiss, polars and others); `started_at`, `ended_at`, `wall_seconds`, `seconds_per_step`; `curves_file`; `selected_checkpoint` and `selection_reason` (a validation metric); `validation_metrics`; `per_query_outputs` path (CT-12); `evidence_label` (TARGET_ONLY, IMPLEMENTED_UNVERIFIED, MEASURED, VERIFIED, DEFERRED); `outcome` (`improved`, `flat`, `negative`, `failed`); for RunPod runs, `compute` with `provider` (`runpod`), `gpu_type`, `pod_hours`, `hourly_price_usd`, `cost_usd`, `pre_estimate_usd` and `pod_terminated` / `volume_deleted` (D-011, BUILD_PLAN.md §3.1). The record never holds the API key. Negative and flat runs are kept.

## CT-12 — Per-query outputs

- **Producer → consumers:** every evaluated system → metrics (CT-13), paired bootstrap, error analysis.
- **Path:** `experiments/<run_id>/per_query/<protocol>-<split>.jsonl` `[ASSUMPTION: JSONL; parquet allowed for large P-B runs]`.
- **Spine-fixed fields per line:** `query_id`; `system_id` (B0 … B8, B-A0, B6-rules, B-LLM); `protocol`; `ranked[]` with `product_id`, `score`, `rank`, and optional `esci_probs`, `constraint_states` (CT-08), `eligible`, `routed_to_teacher`; `degraded[]`; `timings_ms` (P-F only).
- **Rule:** every reported row in a report links to its per-query file, so any comparison can be recomputed (BENCHMARK_PLAN.md §6).

## CT-13 — Metrics report

- **Owner:** E02 for P-A … P-E (`src/substituterank/evaluation/`); E06 for P-F (latency harness, `benchmarks/`); E07 for the technical report and cards built from these files (SC-4).
- **Path:** `experiments/<run_id>/metrics.json`; run reports and the technical report in `docs/reports/`, model and data cards in `docs/cards/` (AD-18, D-012).
- **Common header (all protocols):** `schema_version`; `protocol` (`P-A` … `P-F`); `question`; `systems[]` (B-IDs); `split` and `split_manifest_sha256`; `model_artifact_ids[]`, `index_ids[]`; `run_ids[]`; `seeds[]`; `hardware`; `n_queries` (and `n_pairs` where relevant); `created_at`; `evidence_label`; `comparable_to` (e.g. `amazon-task1-baseline-0.83` for P-A only); `limitations[]`.
- **Per-protocol metric sets** (from [BENCHMARK_PLAN.md §5](../../../plans/BENCHMARK_PLAN.md#5-metrics)):

| Protocol | Required metrics | Notes fixed at spine |
|---|---|---|
| P-A | nDCG over the judged list with official gains 1.0 / 0.1 / 0.01 / 0 | Reduced version, US, `test_official`. Reproduce B-A0 before other claims. |
| P-B | Recall@10/50/100, MRR, nDCG@10/20, MAP, Substitute P@K / R@K, Suitable@K | `recall_is_lower_bound: true`; optional pooled-audit estimate; positive policy (O-04) recorded |
| P-C | Macro-F1, Micro-F1, per-class P/R, confusion matrix (E/S/C/I); Task 3 S-vs-not-S Macro/Micro F1 | Large version, US, `test_official` |
| P-D | Span F1 per attribute (query and product side), constraint violation rate, false eligibility rate, Unknown detection rate, each per constraint type | Challenge set freeze hash (CT-16) required |
| P-E | The P-A / P-B metrics on `test_unseen_product` | Reported next to the official test |
| P-F | p50/p95/p99 ms (client-observed, warm), cold start separate, per-stage breakdown, QPS at stated concurrency, peak RSS / VRAM, model size MB, index size and build time, retained quality (student ÷ teacher nDCG@10), teacher-routed fraction | Trace file (CT-18) and serving hardware required |

- **Comparisons:** a `comparisons[]` entry holds `system_a`, `system_b`, `metric`, `delta`, `ci95_low`, `ci95_high`, `n_resamples`, `paired: true`, `decision` (keep or drop). The report builder rejects a comparison between two different protocols (AD-16).

## CT-14 — Inference pipeline interface

- **Owner:** introduced by E02; extended by each epic below; consumed by the E07 API (`src/substituterank/inference/`). The API, the latency harness and the P-B / P-F evaluation all call this one object (AD-2). The skeleton exists as soon as its first caller needs it (SC-2).
- **Construction:** `SearchPipeline.from_config(config_path)` loads CT-09 and CT-10 manifests, runs the compatibility check (AD-9), and records the startup health state (`healthy` or the degraded modes that apply).
- **Call:** `pipeline.search(request: SearchRequest) -> SearchResponse`. `SearchRequest` and `SearchResponse` are the same typed models the API serializes (CT-15) `[ASSUMPTION: Pydantic v2 models shared by api/ and inference/]`.
- **Stages** (fixed order): `extract` → `retrieve_bm25` ∥ `retrieve_dense` → `fuse` → `rerank_student` → (`rerank_teacher` when routed) → `verify` → `rank_and_explain`. Each stage receives the request deadline and returns its output plus its elapsed time (CT-18).
- **Stage growth by epic** (each epic adds its stages to the same object; stages not yet built are absent and reported in `/health` and the run record, not faked):

| Epic (milestone) | Adds | Failure paths it builds and tests | First caller |
|---|---|---|---|
| E02 (S1) | skeleton: `from_config`, startup manifest check (AD-9), stage timer (CT-18 keys), `retrieve_bm25` (B0), `retrieve_dense` on the exact B1 index; one branch per system run | — | P-B / P-E evaluation of B0 and B1 |
| E03 (S2) | fine-tuned dense index, `fuse` (RRF, deterministic dedupe), both branches together | FP-5 `lexical_only`, FP-6 `dense_only`, FP-7 `retrieval_unavailable` | P-B evaluation of B2 / B3 |
| E04 (S3, S4) | one reranker with a deadline: the teacher cross-encoder in the `rerank_teacher` slot, no router (`rerank_student` absent) | FP-2 `no_rerank` (S3 gate test) | P-A / P-B evaluation of B4 / B5 |
| E05 (S3, S4) | `extract` (rule extractor, then neural), `verify` (evaluator), `rank_and_explain` (violation policy, templates) | FP-3 `query_unparsed`, FP-4 Unknown | P-D evaluation of B6-rules / B6 |
| E06 (S5) | student in `rerank_student`, calibration, router, teacher escalation in `rerank_teacher` | FP-1 `teacher_timeout` | P-F latency harness, B7 / B8 |
| E07 (S6) | no new stage; the API wraps the object, adds request bounds and response serialization | FP-8 validation errors; all FP paths through the API | `/search`, demo gate |

- **Determinism:** for fixed artifacts and input, the output order is identical across calls. Ties break by score descending, then (`product_locale`, `product_id`) ascending `[ASSUMPTION: tie-break key]`.

## CT-15 — Search API

- **Owner:** E07 (`api/`). Consumers: `frontend/`, API contract tests, the demo gate.
- **Endpoints:** `POST /search`; `GET /health` (returns loaded artifact IDs and the startup degraded modes).
- **Request (spine-fixed):** `query` (string, 1 to N characters, N in config) `[ASSUMPTION: N = 256]`; `top_k` (1–10, default 10); `rerank_k` (one of 10, 20, 50, 100; default from config); `violation_policy` (optional override, `filter` or `demote`); `include_excluded` (bool); `debug_timings` (bool).
- **Response (spine-fixed):** `request_id`; `parsed` (CT-06, including `parse_status`); `results[]` with `rank`, `product_id`, `product_locale`, `title`, `verdict` (ESCI class E/S/C/I from the reranker), `constraints[]` (CT-08 per constraint), `eligible`, `confidence` (calibrated, 0–1), `explanation` (template text filled from constraint checks, AD-11); `excluded[]` when the policy is `filter` and `include_excluded` is true; `degraded` (list, empty when healthy); `artifacts` (model and index IDs); `timings_ms` when `debug_timings` is true.
- **`degraded` reason codes** (closed set): `teacher_timeout`, `no_rerank`, `lexical_only` (from ARCHITECTURE.md §6); `dense_only` and `query_unparsed` `[ASSUMPTION: added so that every §6 path has a code]`.
- **Errors:** envelope `{"error": {"code", "message", "request_id"}}`. `422` for an empty or oversized query or an out-of-range K. `503` with code `retrieval_unavailable` when both retrieval branches fail `[ASSUMPTION: status codes]`.

## CT-16 — Challenge set item and freeze manifest

- **Owner:** E05. Tracked in git under `data/challenge_sets/` (the only tracked data, per AGENTS.md).
- **Item fields:** `item_id`; `version`; `query`; `constraint_type` (`numeric`, `categorical`, `negation`, `compatibility`, `compound`, `unit`, `missing`); `category` (consumer electronics, computer accessories, household appliances); `gold_constraints` (CT-06 shape); `candidates[]` with `product_id`, `gold_states` (CT-08 per constraint), `gold_eligible`; `counterfactual_of` (the item that differs in exactly one attribute, or null); `origin` (`esci_source_bucket`, `template`, `paraphrase`); `reviewers[]`; `review_status`.
- **Freeze manifest:** `version`, `n_items`, `sha256` of the item file, `guidelines_file` and its hash, `frozen_at`, agreement statistic (Cohen's κ) when a second annotator exists (O-10).
- **Rules:** a frozen version is never edited; corrections create a new version. Challenge items never feed training (RESEARCH_FOUNDATION.md §8). The training-portion counterfactuals live in a separate, untracked file.

## CT-17 — Teacher score cache

- **Producer → consumers:** E06 computes the cache from the frozen E04 teacher checkpoint (CT-09) → E06 distillation (soft labels, MSE, MarginMSE). It is an S5 gate output (SC-5).
- **Spine-fixed fields:** `teacher_artifact_id`; `split_manifest_sha256`; `serialization_version`; rows of (`query_id`, `product_id`, `logits[]` in CT-09 `label_order`, `rank_score`); file `sha256`. Computed once on training triplets and hashed (BUILD_PLAN.md S5). Computing it runs on a RunPod pod under the AD-21 rules when it needs a GPU.
- **Rule:** the cache holds training-split rows only. The distillation trainer refuses a cache whose hash or teacher ID differs from its config.

## CT-18 — Latency trace

- **Producer → consumers:** E06 latency harness (`benchmarks/`) → P-F metrics (E06) → E07 report.
- **Path:** `benchmarks/traces/<run_id>/trace.jsonl` (raw), with the replayed query trace file and its hash.
- **Spine-fixed fields per request:** `request_id`; `query_id`; `phase` (`warm` or `cold`); `concurrency`; `stage_ms` map with keys `extract`, `retrieve_bm25`, `retrieve_dense`, `fuse`, `rerank_student`, `rerank_teacher`, `verify`, `rank_and_explain`, `total`; `routed_to_teacher`; `degraded[]`; `rerank_k`; `config_sha256`; `hardware` reference.
- **Rule:** every P-F number names the serving hardware (the local CPU machine, D-013) and comes from a trace file. No trace is recorded on a RunPod training pod. Timing uses a monotonic clock (`time.perf_counter_ns`) `[ASSUMPTION]`.
- **Run linkage:** a benchmark run writes its CT-11 run record to `experiments/<run_id>/` like any other command. The trace folder uses the same `run_id`, so the two homes never disagree.
