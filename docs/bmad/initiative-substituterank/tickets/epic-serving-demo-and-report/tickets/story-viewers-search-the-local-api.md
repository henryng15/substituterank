---
id: 1
type: story
title: "Viewers search the local API"
parent: epic-serving-demo-and-report
covers: [E07-REQ-01, E07-REQ-02, E07-REQ-03, E07-REQ-04, E07-REQ-05, E07-REQ-06, E07-REQ-07, E07-REQ-08, E07-REQ-09, E07-REQ-10, E07-REQ-11, E07-REQ-12, E07-REQ-13, E07-REQ-14, E07-REQ-15, E07-REQ-16, E07-REQ-17, E07-REQ-18, E07-REQ-19, E07-REQ-20, E07-REQ-21, E07-REQ-22, E07-REQ-23, E07-REQ-24, E07-REQ-25]
okrs: [OKR-8]
invariants: [INV-12, INV-13, INV-14, INV-15, INV-16, INV-18, INV-19, INV-20, INV-21]
context: [docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, docs/bmad/initiative-substituterank/spine-prd-crosswalk.md, docs/ARCHITECTURE.md]
after: [epic-efficient-inference]
refined: false
hitl: false
risk: medium
---

# Viewers search the local API

## Description

A client posts a constrained query to the local FastAPI app (`api/`) and gets ranked results with verdicts, constraint states, calibrated confidence and provenance, and every failure path FP-1 … FP-8 answers through the API with its degraded code or error. It wraps the complete `SearchPipeline` that E06 finishes with request bounds and serialization (no new stages), opens the `api` test layer, and hands story 3 the API and the `serving-mini` fixture.

## Requirements

- **E07-REQ-01 — Ranked results:** WHEN a client posts a valid query to `/search`, the API shall return at most `top_k` results in the order `SearchPipeline` returns.
- **E07-REQ-02 — Result fields:** The API shall return each result with `rank`, `product_id`, `product_locale`, `title`, `verdict`, `constraints`, `eligible`, `confidence` and `explanation`.
- **E07-REQ-03 — Calibrated confidence:** The API shall return each result's `confidence` as the pipeline's calibrated value within 0 to 1.
- **E07-REQ-04 — One pipeline object:** The API shall obtain every `/search` and `/health` answer through `SearchPipeline` only (CT-14, AD-2).
- **E07-REQ-05 — Health:** WHEN a client calls `/health`, the API shall return each loaded artifact and index ID with its manifest `schema_version` and the startup degraded modes.
- **E07-REQ-06 — Response provenance:** The API shall return in each `/search` response its `request_id` and the model and index artifact IDs that served it.
- **E07-REQ-07 — Empty query:** IF the query is empty, THEN the API shall return status 422 with the error envelope without calling the pipeline.
- **E07-REQ-08 — Oversized query:** IF the query exceeds N characters, THEN the API shall return status 422 with the error envelope without calling the pipeline.
- **E07-REQ-09 — top_k bound:** IF `top_k` is outside 1 to 10, THEN the API shall return status 422 with the error envelope.
- **E07-REQ-10 — rerank_k bound:** IF `rerank_k` is not 10, 20, 50 or 100, THEN the API shall return status 422 with the error envelope.
- **E07-REQ-11 — Error envelope:** The API shall return every error body as the CT-15 envelope holding `code`, `message` and `request_id`.
- **E07-REQ-12 — Retrieval unavailable:** IF both retrieval branches fail, THEN the API shall return status 503 with error code `retrieval_unavailable` (FP-7).
- **E07-REQ-13 — Closed degraded set:** The API shall return `degraded` as a list of CT-15 reason codes that is empty when every stage is healthy.
- **E07-REQ-14 — Teacher timeout:** IF the teacher misses its deadline, THEN the API shall return the student order with `degraded` containing `teacher_timeout` (FP-1).
- **E07-REQ-15 — No rerank:** IF the student or reranker is unavailable, THEN the API shall return the fused retrieval order with `degraded` containing `no_rerank` (FP-2).
- **E07-REQ-16 — Unparsed query:** IF query extraction fails or finds nothing, THEN the API shall return unconstrained results with `degraded` containing `query_unparsed` (FP-3).
- **E07-REQ-17 — Lexical only:** IF the index manifest does not match the loaded encoder, THEN the API shall serve BM25 results with `degraded` containing `lexical_only` (FP-5).
- **E07-REQ-18 — Dense only:** IF the BM25 branch fails while the dense branch works, THEN the API shall return dense results with `degraded` containing `dense_only` (FP-6).
- **E07-REQ-19 — Unknown state:** IF a candidate lacks evidence for a hard constraint, THEN the API shall return that constraint's state as `unknown` (FP-4).
- **E07-REQ-20 — Excluded list:** WHEN `violation_policy` is `filter` and `include_excluded` is true, the API shall list each Violated candidate in `excluded`.
- **E07-REQ-21 — Demote:** WHEN `violation_policy` is `demote`, the API shall rank each Violated candidate below every eligible candidate.
- **E07-REQ-22 (OKR-8) — Stage timings:** WHEN `debug_timings` is true, the API shall return `timings_ms` with every CT-18 stage key and `total`.
- **E07-REQ-23 — Deterministic order:** WHEN a client repeats an identical request against unchanged artifacts, the API shall return the identical result order.
- **E07-REQ-24 — Template explanations:** The API shall return each `explanation` as template text filled from that result's constraint checks (AD-11).
- **E07-REQ-25 — OpenAPI contract:** The API shall publish an OpenAPI schema whose `/search` and `/health` shapes equal the committed CT-15 snapshot.

## Invariants & Boundaries

- Binding invariants: `INV-12` (deterministic hard checks), `INV-13` (Unknown is not Satisfied), `INV-14` (Unknown ranks below Satisfied), `INV-15` (soft preferences never remove), `INV-16` (manifest match), `INV-18` (teacher timeout), `INV-19` (reranker unavailable), `INV-20` (bounded request), `INV-21` (no online LLM)
- Must not change: the CT-14 stage order, the degraded logic and the explanation templates that E02 … E06 built; this story adds no pipeline stage.
- Must not change: P-F latency numbers; `timings_ms` is a debug view of the served path, and E06's `benchmarks/` harness stays the only P-F source (AD-22).

## Verification

Fixture `serving-mini` under `tests/fixtures/serving/` (hand-made, no real ESCI rows; all products `product_locale = "us"`; tiny artifacts with CT-09 / CT-10 manifests `schema_version: 1`; deterministic stub student and teacher with one fixed score per product; `serving.yaml` sets `max_query_chars: 256`, `rerank_k: 20`, `violation_policy: filter`, `teacher_deadline_ms: 50`):

| product_id | Title | Attributes | Stub student score | Stub verdict |
| --- | --- | --- | --- | --- |
| FX-001 | 100W 2m braided USB-C to USB-C cable | power_w 100, length_m 2, jacket braided | 0.95 | E |
| FX-002 | 65W 2m braided USB-C cable | power_w 65, length_m 2, jacket braided | 0.97 | S |
| FX-003 | 100W USB-C GaN wall charger | power_w 100 | 0.60 | C |
| FX-004 | 2m braided USB-C cable | length_m 2, jacket braided (no power_w) | 0.92 | E |
| FX-005 | Phone case with ring holder | ring true | 0.05 | I |
| FX-006 | Slim phone case | ring false | 0.04 | I |
| FX-007 | 240W 2m braided USB-C cable | power_w 240, length_m 2, jacket braided | 0.90 | E |
| FX-008 | 140W 2m braided USB-C cable | power_w 140, length_m 2, jacket braided | 0.88 | E |
| FX-009 | 100W 2m braided USB-C cable, black | power_w 100, length_m 2, jacket braided | 0.86 | E |
| FX-010 | 100W 1m USB-C cable | power_w 100, length_m 1 | 0.70 | S |

Q1 = "USB-C cable at least 100W 2m braided". Q2 = "phone case without ring". Q4 = "USB-C cable at least 100W, braided preferred". Fixture configs beside `serving.yaml`: `teacher-timeout.yaml` (route every query to the teacher, stub teacher sleeps 200 ms against the 50 ms deadline, teacher order = reverse of student order), `no-rerank.yaml` (student and teacher artifact paths missing), `index-mismatch.yaml` (vector index manifest `embedding_dim: 8`, encoder dim 16), `bm25-down.yaml` (stub BM25 raises per request), `retrieval-down.yaml` (stub BM25 and dense both raise), `extractor-fails.yaml` (stub extractor raises).

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E07-REQ-01 | POST `/search` `{"query": Q1, "top_k": 10, "violation_policy": "demote"}` | 200; exactly 10 results; ranks 1–10 in order FX-001, FX-007, FX-008, FX-009, FX-004, FX-003, FX-005, FX-006, FX-002, FX-010, equal to `SearchPipeline.search` on the same request | `tests/api/test_search.py::test_valid_query_returns_ranked_results` [`api`] |
| E07-REQ-01 | POST `/search` `{"query": Q1, "top_k": 3}` | 200; exactly 3 results: FX-001, FX-007, FX-008 | `tests/api/test_search.py::test_top_k_limits_result_count` [`api`] |
| E07-REQ-02 | Q1 response from the first row | every result has non-null `rank`, `product_id`, `product_locale` ("us"), `title`, `verdict` ∈ {E, S, C, I}, `constraints[]` (CT-08 fields `attribute`, `operator`, `target_value`, `product_value`, `state`), `eligible`, `confidence`, `explanation`; FX-003 verdict is "C" | `tests/api/test_search.py::test_result_fields_match_ct15` [`api`] |
| E07-REQ-03 | Q1, `top_k` 10 | every `confidence` is a float with 0 ≤ value ≤ 1 and equals the pipeline's calibrated value for that product to 1e-9 | `tests/api/test_search.py::test_confidence_is_calibrated_pipeline_value` [`api`] |
| E07-REQ-04 | static import graph of `api/` | `api/` imports `substituterank.inference` and no module under `retrieval`, `ranking`, `models`, `training`, `constraints` or `evaluation`; a spy shows each `/search` call invokes `SearchPipeline.search` exactly once | `tests/unit/test_api_imports.py::test_api_imports_only_inference` [`unit`]; `tests/api/test_search.py::test_search_calls_pipeline_once` [`api`] |
| E07-REQ-05 | GET `/health` on `serving.yaml` | 200; `artifacts` lists `fx-bi-encoder`, `fx-student`, `fx-teacher`, `fx-bm25`, `fx-flat-ip`, each equal to its fixture manifest ID and with `schema_version: 1`; `degraded` = [] | `tests/api/test_health.py::test_health_reports_artifacts_and_schema_versions` [`api`] |
| E07-REQ-06 | POST Q1 twice | each body has a non-empty `request_id`, the two IDs differ; `artifacts` equals the `/health` artifact IDs | `tests/api/test_search.py::test_response_carries_request_id_and_artifacts` [`api`] |
| E07-REQ-07, INV-20 | POST `{"query": ""}`; POST `{}` (field missing) | 422; body is the error envelope; the pipeline spy records 0 calls | `tests/api/test_bounds.py::test_empty_query_returns_422_without_pipeline_call` [`api`] |
| E07-REQ-08, INV-20 | POST `{"query": "a" * 257}` with configured N = 256; boundary POST `{"query": "a" * 256}` | 257 chars → 422 envelope and 0 pipeline calls; 256 chars → 200; the test reads N from `serving.yaml`, never a literal | `tests/api/test_bounds.py::test_query_over_n_chars_returns_422` [`api`] |
| E07-REQ-09 | Q1 with `top_k` ∈ {0, 11, -1, "ten"}; in-range `top_k` ∈ {1, 10} | out of range → 422 envelope, not clamped; 1 → one result; 10 → 200 | `tests/api/test_bounds.py::test_top_k_out_of_range_returns_422` [`api`] |
| E07-REQ-10 | Q1 with `rerank_k` ∈ {5, 30, 101}; in-set `rerank_k` ∈ {10, 20, 50, 100} | outside the set → 422 envelope, not clamped; each in-set value → 200 | `tests/api/test_bounds.py::test_rerank_k_outside_set_returns_422` [`api`] |
| E07-REQ-11 | every 422 case above plus the 503 case below | each body has exactly one top-level key `error` holding non-empty strings `code`, `message`, `request_id`; no stack trace and no product text in the body | `tests/api/test_errors.py::test_every_error_uses_ct15_envelope` [`api`] |
| E07-REQ-12, INV-20 | `retrieval-down.yaml`, POST Q1 | 503; `error.code` = "retrieval_unavailable"; no `results` key | `tests/api/test_errors.py::test_both_branches_down_returns_503` [`api`]; `tests/integration/test_api_failure_paths.py::test_fp7_retrieval_unavailable` [`integration`] |
| E07-REQ-13 | Q1 on `serving.yaml`; then Q1 on each failure config | healthy → `degraded` = []; every code returned under any config ∈ {teacher_timeout, no_rerank, lexical_only, dense_only, query_unparsed}; `degraded` is always a JSON list | `tests/integration/test_api_failure_paths.py::test_degraded_codes_stay_in_closed_set` [`integration`] |
| E07-REQ-14, INV-18 | `teacher-timeout.yaml`, POST Q1 `violation_policy: demote` | 200; `degraded` = ["teacher_timeout"]; result order equals the stub student order (FX-001 first), not the reversed teacher order | `tests/integration/test_api_failure_paths.py::test_fp1_teacher_timeout_returns_student_order` [`integration`] |
| E07-REQ-15, INV-19 | `no-rerank.yaml`, POST Q1 | 200; `degraded` contains "no_rerank"; order equals the pipeline's `fuse` stage output for Q1; every result still carries `constraints[]`; `/health` `degraded` contains "no_rerank" | `tests/integration/test_api_failure_paths.py::test_fp2_no_rerank_returns_fused_order` [`integration`] |
| E07-REQ-16 | POST `{"query": "zzqx"}` (extractor finds nothing); `extractor-fails.yaml` with Q1 | "zzqx" → `parsed.parse_status` = "empty" and `degraded` contains "query_unparsed"; raising extractor → `parse_status` = "failed", `degraded` contains "query_unparsed", results returned without constraint filtering | `tests/integration/test_api_failure_paths.py::test_fp3_unparsed_query` [`integration`] |
| E07-REQ-17, INV-16 | `index-mismatch.yaml`; GET `/health`, POST Q1 | `/health` `degraded` = ["lexical_only"]; `/search` `degraded` contains "lexical_only"; every result ID is in the BM25 candidate list for Q1 | `tests/integration/test_api_failure_paths.py::test_fp5_index_mismatch_serves_lexical_only` [`integration`] |
| E07-REQ-18 | `bm25-down.yaml`, POST Q1 | 200; `degraded` contains "dense_only"; every result ID is in the dense candidate list for Q1 | `tests/integration/test_api_failure_paths.py::test_fp6_bm25_down_serves_dense_only` [`integration`] |
| E07-REQ-19, INV-13 | POST Q1 | FX-004's `power_w` constraint `state` = "unknown" with `product_value` null; FX-004 `eligible` = true; never "satisfied" | `tests/integration/test_api_failure_paths.py::test_fp4_missing_attribute_is_unknown` [`integration`] |
| E07-REQ-20 | POST Q1 `{"violation_policy": "filter", "include_excluded": true}`; POST Q2 the same way | Q1 → 8 results with no FX-002 or FX-010; `excluded` = [FX-002 (`power_w` violated), FX-010 (`length_m` violated)]; Q2 → `excluded` = [FX-005 with the ring constraint "violated"]; with `include_excluded` false there is no `excluded` key | `tests/api/test_violation_policy.py::test_filter_lists_violated_in_excluded` [`api`] |
| E07-REQ-21 | POST Q1 `{"violation_policy": "demote", "top_k": 10}` | FX-002 at rank 9 and FX-010 at rank 10, below all 8 eligible products, although FX-002 has the highest stub score (0.97) | `tests/api/test_violation_policy.py::test_demote_ranks_violated_last` [`api`] |
| E07-REQ-22 | POST Q1 `{"debug_timings": true}`; POST Q1 `{"debug_timings": false}` | true → `timings_ms` keys are exactly extract, retrieve_bm25, retrieve_dense, fuse, rerank_student, rerank_teacher, verify, rank_and_explain, total; each value ≥ 0; `total` ≥ every stage value; false → no `timings_ms` key | `tests/api/test_search.py::test_debug_timings_returns_ct18_stage_keys` [`api`] |
| E07-REQ-23 | POST the same Q1 body 5 times against unchanged fixture artifacts | identical `product_id` order and identical bodies apart from `request_id` and `timings_ms` | `tests/integration/test_api_determinism.py::test_identical_requests_return_identical_order` [`integration`] |
| E07-REQ-24 | Q1 demote; inspect FX-002 and FX-001 | FX-002 `explanation` = "Fails the minimum-power requirement (65W < 100W)" rendered by the E05 template from its CT-08 states; FX-001 explanation names every satisfied requirement; each explanation equals the template output for that result's states | `tests/api/test_search.py::test_explanations_are_templates` [`api`] |
| E07-REQ-25 | GET `/openapi.json` | the `/search` and `/health` request and response schemas equal `tests/api/snapshots/openapi-ct15.json`; any field change fails until the snapshot and CT-15 are updated together | `tests/api/test_openapi.py::test_openapi_matches_ct15_snapshot` [`api`] |
| INV-12 | stub teacher Head 2 gives FX-002 `power_w` `neural_constraint_probs` satisfied 0.99; POST Q1 demote | FX-002 `power_w` `state` = "violated" (evaluator); the Head 2 value appears only in its separate field | `tests/integration/test_api_failure_paths.py::test_state_comes_from_evaluator_not_head2` [`integration`] |
| INV-14 | POST Q1 filter | FX-004 (stub score 0.92, Unknown) ranks after FX-009 (score 0.86, all Satisfied); every Unknown result ranks below every all-Satisfied result | `tests/api/test_search.py::test_unknown_ranks_below_all_satisfied` [`api`] |
| INV-15 | POST Q4 filter | FX-010 (not braided, 100W) is in `results`, not in `excluded`; its score differs from Q1-without-preference only by the soft adjustment | `tests/api/test_search.py::test_soft_preference_never_removes` [`api`] |
| INV-21 | import graph of `api/` and `substituterank.inference`; installed serving deps | no import of openai, anthropic, langchain, llama_index, vllm, llama_cpp or a causal-LM `generate` call; the default selection runs with sockets blocked | `tests/unit/test_api_imports.py::test_online_path_has_no_generative_llm` [`unit`] |

Verify: With the `serving-mini` fixture config, start the app locally and POST `{"query": "USB-C cable at least 100W 2m braided", "violation_policy": "demote"}` to `/search`: 10 results show verdicts, constraint states and confidence, FX-004 shows `power_w` unknown, and POST `{"query": ""}` returns 422 with the error envelope; then `uv run pytest -m "api or integration"` passes.

## References

- parent — docs/bmad/initiative-substituterank/tickets/epic-serving-demo-and-report/epic-serving-demo-and-report.md, sections Requirements, Notes
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, CT-14, CT-15, CT-18
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md (AD-2, AD-9, AD-11, AD-15, AD-20), Failure and degradation paths, Test architecture
- crosswalk — docs/bmad/initiative-substituterank/spine-prd-crosswalk.md, section 4
- plan — docs/ARCHITECTURE.md, sections 4, 5, 6

## Notes

- Assumption: The `serving-mini` fixture above is the test contract; the build plan may add fields the pipeline needs but keeps these products, scores and expected orders.
- Assumption: A whitespace-only query (`"   "`) is treated as empty and returns 422; the E07 `arch-epic` confirms this at S6 start.
- Assumption: N = 256, `top_k` 1–10, `rerank_k` ∈ {10, 20, 50, 100}, 422 and 503 follow the CT-15 spine assumptions until OQ-5 and the E07 `arch-epic` settle them; tests read N and the K sets from config.
- Risk: medium — a wrong contract misleads the demo and the API tests, but nothing public runs.
- Decision (2026-12-22): Design check before code. The simplest design that meets CT-14 / CT-15 / AD-2 is a thin top-level `api/app.py` (`create_app(serving_config)`) over one `SearchPipeline.from_config(...)` object, plus `configs/serving.yaml` (pipeline config, served system, `max_query_chars`, `top_k_max`, `rerank_k_choices`). The API defines no result fields of its own: `/search` serializes the pipeline's shared `SearchResponse` (CT-14 "same typed models"), dropping only `timings_ms` unless `debug_timings` is true; `/health` maps `SearchPipeline.health` (manifests → `artifacts`). The request model is built from `serving.yaml` so FastAPI rejects FP-8 bounds before the handler runs (no pipeline call), unknown fields are rejected, and a whitespace-only query counts as empty. Every error (422, 503 `retrieval_unavailable`, 404/405, 500) uses the CT-15 envelope with a fresh `request_id`; messages are built from field paths and pydantic messages, never from the input.
- Decision (2026-12-22): Scope cut, recorded because the story's `after: [epic-efficient-inference]` is not met. The pipeline today has `retrieve_bm25`, `retrieve_dense`, `fuse` and `rerank_teacher` only; `extract`, `verify`, `rank_and_explain` (E05) and `rerank_student`, calibration, router (E06) do not exist, and this story adds no stage (CT-14). So this slice builds and tests what the current pipeline can serve: REQ-01 (count and order equal to `SearchPipeline.search`), 04, 05, 06, 07, 08, 09, 10, 11, 12, 13 (over the codes the pipeline can emit), 15, 17, 18, 22 (keys of the stages that ran, plus `total`), 23, 25 and INV-16, 19, 20, 21. Tests run on the `s1_fixture` workspace (B0 + B1 on esci_tiny, 8 products) and its config variants, not on `serving-mini`, whose stub student, verdicts and attribute rows need the missing stages. Still open, written when E05 / E06 extend the pipeline models: the `serving-mini` fixture; REQ-02 field values (`title`, `verdict`, `eligible`, `confidence`, `explanation`, `parsed`), 03, 14, 16, 19, 20, 21, 24, INV-12, 13, 14, 15, 18; the request fields `violation_policy` and `include_excluded`; the full CT-18 key set in REQ-22; and the OpenAPI snapshot update that those fields trigger.
- Decision (2026-12-22): No frontend in this story. Its acceptance is API-only, so O-08 (React page / server-rendered page / CLI) stays OPEN for the owner and is decided at E07 story 3.
- Finding (2026-12-22): a manual run (`uv run python -m api.app --config <fixture serving.yaml> --port 8765` on the s1 workspace) served `/health`, `/search` with `debug_timings` and the empty-query 422. The story's Verify body with `"violation_policy": "demote"` answers 422 (unknown field) until E05 adds the field to the pipeline request. `SearchPipeline.health` lists `fuse` under `absent_stages` even when RRF runs it (pipeline-side, left unchanged here).
