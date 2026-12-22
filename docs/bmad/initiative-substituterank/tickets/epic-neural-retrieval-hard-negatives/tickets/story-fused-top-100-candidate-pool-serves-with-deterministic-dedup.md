---
id: 5
type: story
title: "Fused top-100 candidate pool serves with deterministic dedupe and degraded paths"
parent: epic-neural-retrieval-hard-negatives
covers: [E03-REQ-65, E03-REQ-66, E03-REQ-67, E03-REQ-68, E03-REQ-69, E03-REQ-70, E03-REQ-71, E03-REQ-72, E03-REQ-73, E03-REQ-74, E03-REQ-75, E03-REQ-76, E03-REQ-77, E03-REQ-78, E03-REQ-79]
okrs: [OKR-2]
invariants: [INV-2, INV-16, INV-22]
context: [docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, docs/ARCHITECTURE.md]
after: [1, epic-evaluation-harness-and-baselines]
refined: false
hitl: false
risk: medium
---

<!-- Refined Story draft (headless Sofia run, 2026-12-21): Requirements and Verification written; `refined: true` waits for the owner's approval. Test cases are specifications for bmad-build to write test-first; no test code exists yet. -->

# Fused top-100 candidate pool serves with deterministic dedupe and degraded paths

## Description

`SearchPipeline` runs BM25 and the fine-tuned dense branch together and fuses them with RRF into a deterministic, deduplicated top 100 for E04's reranker, with RRF k chosen on validation; it falls back to `lexical_only`, `dense_only` or `retrieval_unavailable`. This closes the S3 fusion clause.

## Requirements

- **E03-REQ-65 — RRF score:** WHEN both branches return ranked lists, the fuse stage shall score each product as the sum of 1/(k + rank) over the branches that return it.
- **E03-REQ-66 — Branch depth:** The pipeline shall request 100 candidates from each retrieval branch and pass at most 100 fused products to the next stage.
- **E03-REQ-67 — Deterministic dedupe (AD-19):** The fuse stage shall output each (`product_locale`, `product_id`) key at most once.
- **E03-REQ-68 — Tie-break (AD-19):** WHEN two fused products have equal scores, the fuse stage shall order them by (`product_locale`, `product_id`) ascending.
- **E03-REQ-69 — Repeatable order:** WHEN the same artifacts and query run twice, the pipeline shall return an identical fused order.
- **E03-REQ-70 — RRF k on validation (INV-2):** The fusion run record shall name the RRF k value, the dense index_id it was tuned with and the validation metric that chose it.
- **E03-REQ-71 (OKR-2) — Fused recall:** WHEN RRF k is chosen, the evaluation run shall report validation P-B Recall@100 of the fused pool beside each single branch with paired 95% CIs.
- **E03-REQ-72 — Lexical only on mismatch (INV-16, FP-5):** IF any encoder–index manifest field differs at startup, THEN the pipeline shall refuse the dense index and serve BM25 results with `degraded` = [`lexical_only`].
- **E03-REQ-73 — Lexical only on missing index (FP-5):** IF the dense index or its manifest is missing, THEN the pipeline shall serve BM25 results with `degraded` = [`lexical_only`].
- **E03-REQ-74 — Dense only (FP-6):** IF the BM25 branch fails, THEN the pipeline shall serve dense results with `degraded` = [`dense_only`].
- **E03-REQ-75 — Both branches fail (FP-7):** IF both retrieval branches fail, THEN the pipeline shall raise the error `retrieval_unavailable`.
- **E03-REQ-76 — Failed query counted (FP-7):** IF the pipeline raises `retrieval_unavailable` during an evaluation run, THEN the evaluation run shall count that query as failed.
- **E03-REQ-77 — Unknown schema version (AD-9):** IF a CT-09 or CT-10 manifest carries an unknown `schema_version`, THEN the pipeline shall stop at startup with an error.
- **E03-REQ-78 — Fuse timing (AD-22):** The fuse stage shall record its elapsed time under the CT-18 key `fuse` for every request.
- **E03-REQ-79 — Startup health:** WHEN the pipeline starts, the pipeline shall record its startup degraded modes and loaded index IDs in its health state.

## Invariants & Boundaries

- Binding invariants: `INV-2` (RRF k chosen on validation), `INV-16` (manifest mismatch → `lexical_only`), `INV-22` (protocol-labelled numbers).
- Must not change: E02's skeleton stages, stage timer keys and single-branch B0/B1 runs; the rerank stages E04 adds after `fuse`; the API error envelope and status codes, which E07 owns.
- Must not change: no latency claim comes from this story; the `fuse` timing is recorded for E06's P-F harness.

## Verification

Markers follow the spine Test architecture. Cost markers (`needs_data`, `slow`, `gpu`, `bench`) are excluded from the default CPU selection `-m "not needs_data and not slow and not gpu and not bench"`; they run manually after the owner's approval (INV-24). Fixture values are hand-made inputs, not measurements.

Fixture F-FUSE (hand-made): RRF k = 60; BM25 list [A, B, C], dense list [B, D, A] with keys (`us`, `PA`), (`us`, `PB`), (`us`, `PC`), (`us`, `PD`); ranks are 1-based.

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E03-REQ-65 | F-FUSE | Scores A = 1/61 + 1/63 = 0.032266, B = 1/62 + 1/61 = 0.032522, C = 1/63 = 0.015873, D = 1/62 = 0.016129 (± 1e-6); order B, A, D, C | `tests/unit/test_rrf_fusion.py::test_rrf_scores_and_order` [`unit`] |
| E03-REQ-66 | Branch stubs that can return 120 items each, 30 shared | Each branch is called with a depth of 100; the fused output has 100 items | `tests/unit/test_rrf_fusion.py::test_branch_depth_and_top_100` [`unit`] |
| E03-REQ-67 | BM25 list holds (`us`, `P1`) at ranks 2 and 5; dense list holds it at rank 1 | (`us`, `P1`) appears once in the output; its score uses BM25 rank 2 and dense rank 1 | `tests/unit/test_rrf_fusion.py::test_dedupe_by_locale_and_product_id` [`unit`] |
| E03-REQ-68 | X = (`us`, `B000000002`) only at BM25 rank 1; Y = (`us`, `B000000001`) only at dense rank 1 (both 1/61) | Y comes before X | `tests/unit/test_rrf_fusion.py::test_equal_scores_break_by_product_key` [`unit`] |
| E03-REQ-69 | Fixture artifacts; query "usb c cable 100w" run twice in one process and once in a fresh process | The three fused lists are identical | `tests/integration/test_pipeline_retrieval_fusion.py::test_fused_order_repeatable` [`integration`] |
| E03-REQ-70 | Stub validation Recall@100 for k ∈ {10, 60, 100} | Fusion `run.json` names the chosen k, the dense `index_id` and a `selection_reason` naming the validation metric | `tests/unit/test_rrf_fusion.py::test_rrf_k_choice_recorded` [`unit`] |
| E03-REQ-71 | Fixture per-query outputs for the fused pool, BM25 only and dense only | Comparison rows fused vs each branch for Recall@100 with paired 95% CIs | `tests/integration/test_retriever_eval_report.py::test_fused_vs_branch_recall` [`integration`] |
| E03-REQ-71 (real) | Owner-approved validation run with the chosen dense index and k | Real rows as above | Manual evaluation command [`needs_data`, `slow`] |
| E03-REQ-72 | Index manifest differs from the encoder in one field each: `model_revision`, `embedding_dim`, `normalization`, `distance`, `serialization_version`, `catalog_sha256`, `id_map_sha256` (parametrized) | Each start gives `degraded` = [`lexical_only`]; the dense index is not loaded; results equal the BM25 order | `tests/integration/test_pipeline_degraded_retrieval.py::test_mismatched_index_manifest_starts_lexical_only` [`integration`] |
| E03-REQ-73 | (a) Index folder removed; (b) only `MANIFEST.json` removed | Both start with `degraded` = [`lexical_only`] and serve BM25 results | `tests/integration/test_pipeline_degraded_retrieval.py::test_missing_dense_index_starts_lexical_only` [`integration`] |
| E03-REQ-74 | BM25 branch stub raises during a request | Results equal the dense order; `degraded` = [`dense_only`] | `tests/integration/test_pipeline_degraded_retrieval.py::test_bm25_failure_serves_dense_only` [`integration`] |
| E03-REQ-75 | Both branch stubs raise | Pipeline raises an error with code `retrieval_unavailable` | `tests/integration/test_pipeline_degraded_retrieval.py::test_both_branches_fail_raise_retrieval_unavailable` [`integration`] |
| E03-REQ-76 | Evaluation over 3 fixture queries; query 2 makes both branches fail | Per-query output marks query 2 failed; the report counts `n_failed: 1` and keeps query 2 in the denominator | `tests/integration/test_pipeline_degraded_retrieval.py::test_evaluation_counts_retrieval_unavailable_as_failed` [`integration`] |
| E03-REQ-77 | CT-10 manifest with `schema_version: 99`; second case CT-09 with `schema_version: 99` | `from_config` stops with an error naming `schema_version`; no fallback starts | `tests/integration/test_pipeline_degraded_retrieval.py::test_unknown_manifest_schema_version_stops` [`integration`] |
| E03-REQ-78 | Three fixture requests | Each request's timings hold key `fuse` with a value ≥ 0; key names match CT-18 | `tests/integration/test_pipeline_retrieval_fusion.py::test_fuse_stage_timing_recorded` [`integration`] |
| E03-REQ-79 | (a) Healthy start; (b) start with a mismatched index | Health state lists (a) `degraded` = [] and both index IDs; (b) [`lexical_only`] and the BM25 index ID | `tests/integration/test_pipeline_retrieval_fusion.py::test_startup_health_lists_modes_and_index_ids` [`integration`] |

Verify: With the fixture artifacts, `pytest -m integration tests/integration/test_pipeline_retrieval_fusion.py tests/integration/test_pipeline_degraded_retrieval.py` shows the fused order and tie-break, `lexical_only` on a swapped or missing index, `dense_only` on a failed BM25 branch and `retrieval_unavailable` when both fail; on validation the fused pool's Recall@100 sits beside each branch with paired CIs.

## References

- parent — docs/bmad/initiative-substituterank/tickets/epic-neural-retrieval-hard-negatives/epic-neural-retrieval-hard-negatives.md, sections Requirements (E03-REQ-65 … E03-REQ-79), Boundaries, Notes
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, AD-2, AD-9, AD-19, AD-22; section Failure and degradation paths (FP-5, FP-6, FP-7)
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, CT-09, CT-10, CT-12, CT-14 (E03 row), CT-18
- architecture — docs/ARCHITECTURE.md, sections 1 Components (candidate fusion), 4 Online request path, 6 Failure and degradation paths

## Notes

- Waits on epic-evaluation-harness-and-baselines because: the `SearchPipeline` skeleton, its startup check, the stage timer and the B0 BM25 branch come from E02. Repoint to E02's skeleton entry once it exists.
- Open question: The CT-12 `system_id` for the fused retrieval-only pool (S3 exit compares the reranker with retrieval-only). Winston, with E02.
- Assumption: RRF ranks are 1-based, and a product listed twice by one branch keeps its best rank in that branch.
- Assumption: The k grid is a config value; {10, 60, 100} in the fixture is a test input, not a recommendation.
- Assumption: `dense_only` is the spine's assumed code (FP-6); `retrieval_unavailable` maps to an API status in E07.
- Assumption: The dense index that feeds E04's pool is the one the A/B/C keep/drop decision keeps (B3 in the initiative's needs line); the fusion code works with any compatible CT-10 index.
- Risk: medium — a wrong dedupe or tie-break changes every downstream ranking, but the unit fixtures pin the order exactly.
- Decision (2026-12-22): Design check before code. Plain RRF (no score normalisation, no weights, no score threshold) is the simplest design that meets E03-REQ-65 … 79, so it stays. `retrieval/fusion.py` holds one pure `rrf_fuse` (1-based ranks, best rank per branch, sort by score desc then (`product_locale`, `product_id`) asc) and `RetrievalUnavailable` (moved from `evaluation/protocols.py`, which re-imports it, so `inference/` never imports `evaluation/`). `SearchPipeline` gains one `fused` path: both loaded branches at `fusion.branch_depth` (100), RRF, top `min(top_k, 100)`; a branch that raises drops out (`dense_only` / `lexical_only`), none left raises `retrieval_unavailable`. P-A candidate lists fuse at their own length.
- Decision (2026-12-22): The fused pool's CT-12 / CT-13 `system_id` is `RRF` (open question above); its report header and run record name the dense `index_id`, so the same code serves B1 now and B2 / B3 later through `dense.index_id` in config. The dense branch keeps request system `B1` in the benchmark rows whatever index it holds; relabelling it B2 / B3 waits on the owner.
- Decision (2026-12-22): RRF k is chosen by `run_baselines rrf`: validation P-B Recall@100 (E+S) over `fusion.grid` [10, 30, 60, 100], ties to the earlier value (INV-2), written to an `eval-rrf-k-validation` run record (`rrf_k`, `dense_index_id`, `selection_reason`); the same command then runs the existing `benchmark` for B0, B1 and RRF with paired CIs for B1−B0, RRF−B0 and RRF−B1 (AD-2: every list comes from `SearchPipeline.search`). Serving reads `fusion.k` from config (60 until the chosen k is copied in); no fusion artifact file.
- Decision (2026-12-22): Startup health gains `degraded` (from the loaded branches) and `index_ids`; an id-map hash mismatch refuses the dense index as `id_map_sha256` (FP-5) instead of raising; `evaluate_ranking` reports `n_failed` (FP-7 queries stay in `n_queries`). `available("RRF")` still stops an evaluation whose branches are not both loaded, so no degraded run is reported as RRF.
