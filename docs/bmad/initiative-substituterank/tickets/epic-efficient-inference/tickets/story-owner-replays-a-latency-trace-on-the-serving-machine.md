---
id: 1
type: story
title: "Owner replays a latency trace on the serving machine"
parent: epic-efficient-inference
covers: [E06-REQ-01, E06-REQ-02, E06-REQ-03, E06-REQ-04, E06-REQ-05, E06-REQ-06, E06-REQ-07, E06-REQ-08, E06-REQ-09, E06-REQ-10, E06-REQ-11, E06-REQ-12, E06-REQ-13, E06-REQ-14, E06-REQ-15, E06-REQ-16, E06-REQ-17, E06-REQ-18, E06-REQ-19, E06-REQ-20]
okrs: [OKR-8]
invariants: [INV-2, INV-3, INV-16, INV-22]
context: [docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, docs/plans/BENCHMARK_PLAN.md, docs/plans/BUILD_PLAN.md, docs/ARCHITECTURE.md]
after: ['1.1', '4.3']
refined: false
hitl: false
risk: high
---

# Owner replays a latency trace on the serving machine

## Description

The owner replays a seeded validation query trace through `SearchPipeline` on the documented CPU serving machine and reads the P-F figures for teacher-only inference, the rerank-K sweep, HNSW against exact search and reduced embedding sizes. It answers first whether CPU latency can meet the budget L (OQ-7).

## Requirements

- **E06-REQ-01 — Seeded validation trace:** WHEN the owner builds a seeded query trace, the trace builder shall write validation query IDs in seeded order with the file SHA-256.
- **E06-REQ-02 — Frozen query in trace:** IF a trace holds a frozen-split query ID, THEN the latency harness shall stop before the first request and name that query ID.
- **E06-REQ-03 — Replay in file order:** WHEN the owner replays a trace, the latency harness shall send every trace query through `SearchPipeline` (CT-14) in trace-file order.
- **E06-REQ-04 — Pipeline-only path:** The latency harness shall import only the `inference/` package from `src/substituterank/` (AD-2).
- **E06-REQ-05 — CT-18 row per request:** WHEN a replayed request finishes, the latency harness shall append one CT-18 row with every spine-fixed field to `trace.jsonl`.
- **E06-REQ-06 — Absent stage:** IF a pipeline stage did not run for a request, THEN the latency harness shall omit that stage key from `stage_ms`.
- **E06-REQ-07 (OKR-8) — Warm percentiles:** WHEN a replay finishes, the P-F report shall give p50, p95 and p99 total latency over warm requests after the configured warm-up.
- **E06-REQ-08 (OKR-8) — Cold start apart:** WHEN a pipeline is constructed for a replay, the latency harness shall tag the first request `phase=cold`.
- **E06-REQ-08 (OKR-8) — Cold start reported:** WHEN a replay finishes, the P-F report shall report the cold request apart from the warm figures.
- **E06-REQ-09 (OKR-8) — Per-stage breakdown:** WHEN a replay finishes, the P-F report shall give p50, p95 and p99 for each `stage_ms` key present in the trace.
- **E06-REQ-10 (OKR-8) — Throughput and resources:** WHEN a replay finishes, the P-F report shall record QPS at the stated concurrency, peak RSS, model MB, index size and index build time.
- **E06-REQ-11 — Serving machine only:** IF the harness runs on a RunPod pod or on hardware unlike the S0 serving-machine record, THEN the harness shall write no P-F number.
- **E06-REQ-12 — Labelled P-F numbers:** The P-F report shall name protocol P-F, split manifest hash, command, config hash, seed, hardware, trace hash and raw trace path.
- **E06-REQ-13 (OKR-8) — Rerank budget sweep:** WHEN the owner runs the candidate-budget experiment, the latency harness shall measure rerank K 10, 20, 50 and 100 with other factors constant.
- **E06-REQ-14 — Rerank K outside the set:** IF a configured rerank K is outside {10, 20, 50, 100}, THEN the latency harness shall reject the config before the first request.
- **E06-REQ-15 (OKR-8) — HNSW recall measured:** WHEN the owner builds an HNSW index, the index builder shall record recall against exact top-K on the same embeddings in CT-10.
- **E06-REQ-16 — HNSW without recall:** IF an HNSW index manifest lacks a measured approximate-index recall, THEN the pipeline shall serve with `degraded=lexical_only`.
- **E06-REQ-17 (OKR-8) — Embedding-size table:** WHEN the owner runs the embedding-size experiment, the report shall give validation Recall@100, nDCG@10, index size and p95 per dimension.
- **E06-REQ-18 — Dimension mismatch:** IF a reduced-dimension index is loaded with an encoder of another `embedding_dim`, THEN the pipeline shall serve with `degraded=lexical_only`.
- **E06-REQ-19 (OKR-8) — Teacher-only reference:** WHEN the trace replays on the teacher-only configuration, the P-F report shall record its validation nDCG@10 and p95 as the reference point.
- **E06-REQ-20 — Serving-machine run:** WHEN the owner runs the `bench` selection on the serving machine, the latency harness shall write CT-18 and CT-11 records under one `run_id`.

## Invariants & Boundaries

- Binding invariants: `INV-2` (validation-only selection), `INV-3` (test opened once), `INV-16` (manifest match), `INV-22` (protocol-labelled numbers)
- Must not change: the E02 `SearchPipeline` skeleton and stage timer, and the E03 fused pool; the harness only calls them.

## Verification

Fixture traces and tiny artifacts live in `tests/fixtures/`; every expected value below is hand-computed. Percentiles use linear interpolation (epic Assumption).

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E06-REQ-01 | Validation IDs `[q1, q2, q3, q4]`, seed 7, built twice | Both files list the IDs in the same order; both SHA-256 values are equal; seed 8 gives a recorded, possibly different order | `tests/unit/test_latency_trace.py::test_trace_is_seeded_and_hashed` · `unit` |
| E06-REQ-02 | Trace `[q1, qt9]`, `qt9` in the test split | Harness raises before request 1; message names `qt9`; zero CT-18 rows written | `tests/gates/test_pf_frozen_guard.py::test_trace_with_frozen_query_stops` · `gate` |
| E06-REQ-03 | Trace file `[q3, q1, q2]`, seed 7, replayed twice on the fixture pipeline | `query_id` order in both `trace.jsonl` files is `q3, q1, q2` | `tests/integration/test_pf_replay.py::test_replay_follows_trace_file_order` · `integration` |
| E06-REQ-04 | Import graph of `benchmarks/` | The only `substituterank` imports are under `substituterank.inference` | `tests/unit/test_pf_imports.py::test_harness_imports_only_inference` · `unit` |
| E06-REQ-05 | 3-request fixture replay | 3 rows; each has `request_id`, `query_id`, `phase`, `concurrency`, `stage_ms`, `routed_to_teacher`, `degraded`, `rerank_k`, `config_sha256`, `hardware` | `tests/integration/test_pf_replay.py::test_one_ct18_row_per_request` · `integration` |
| E06-REQ-06 | BM25-only fixture config (dense stage off) | `stage_ms` has no `retrieve_dense` key (not `0`) | `tests/integration/test_pf_replay.py::test_absent_stage_key_omitted` · `integration` |
| E06-REQ-07 | 12 rows: 1 cold, `warmup_requests=1`, then warm totals 10, 20, …, 100 ms | Warm p50 = 55.0, p95 = 95.5, p99 = 99.1 ms; the warm-up row is excluded | `tests/unit/test_pf_metrics.py::test_warm_percentiles_hand_values` · `unit` |
| E06-REQ-08 | Fresh pipeline; first request total 900 ms, warm totals ≤ 100 ms | First row `phase=cold`; report `cold_start_ms=900`; warm p99 ≤ 100 | `tests/integration/test_pf_replay.py::test_first_request_tagged_cold` · `integration` |
| E06-REQ-09 | Warm `rerank_teacher` values 1, 2, …, 10 ms; no `rerank_student` key | `rerank_teacher` p50 = 5.5, p95 = 9.55, p99 = 9.91; no `rerank_student` row | `tests/unit/test_pf_metrics.py::test_per_stage_percentiles` · `unit` |
| E06-REQ-10 | 10 requests in 2.0 s at concurrency 1; model file 12,500,000 bytes | QPS = 5.0 at concurrency 1; model 12.5 MB; peak RSS, index size and build time fields present | `tests/unit/test_pf_metrics.py::test_throughput_and_sizes` · `unit` |
| E06-REQ-11 | `RUNPOD_POD_ID` set, or CPU model differs from the S0 hardware record | Exit with `training_pod` or `hardware_mismatch`; no P-F report file exists | `tests/gates/test_pf_hardware_gate.py::test_no_pf_numbers_off_serving_machine` · `gate` |
| E06-REQ-12 | Report built from a fixture run with `seed` removed | Report validation fails naming `seed`; the complete report names all 8 labels | `tests/gates/test_pf_report_labels.py::test_pf_report_requires_labels` · `gate` |
| E06-REQ-13 | Sweep config on the fixture pipeline | 4 runs at K 10, 20, 50, 100; their configs differ only in `rerank_k` | `tests/integration/test_pf_sweep.py::test_rerank_k_sweep_holds_factors` · `integration` |
| E06-REQ-14 | `rerank_k: 30` | Config error naming `rerank_k`; zero requests sent | `tests/unit/test_pf_config.py::test_rerank_k_outside_set_rejected` · `unit` |
| E06-REQ-15 | Fixture embeddings; stub ANN returns 9 of the exact top-10 | CT-10 manifest records approximate recall@10 = 0.9 | `tests/unit/test_index_recall.py::test_hnsw_recall_recorded` · `unit` |
| E06-REQ-16 | HNSW manifest with no recall field | Pipeline starts with `degraded=["lexical_only"]` | `tests/integration/test_degraded_paths.py::test_hnsw_without_recall_lexical_only` · `integration` |
| E06-REQ-17 | Fixture dims `[384, 128]` | Table has 2 rows, each with Recall@100, nDCG@10, index size and p95 | `tests/integration/test_pf_sweep.py::test_embedding_size_table_columns` · `integration`; real rows `bench` + `needs_data` |
| E06-REQ-18 | 128-dim index with a 384-dim encoder | Pipeline starts with `degraded=["lexical_only"]` | `tests/integration/test_degraded_paths.py::test_dimension_mismatch_lexical_only` · `integration` |
| E06-REQ-19 | Teacher-only fixture config replayed | Report row `teacher_only` carries nDCG@10, p95 and `reference=true` | `tests/integration/test_pf_replay.py::test_teacher_only_reference_row` · `integration` |
| E06-REQ-20 | `pytest -m bench` on the serving machine | `benchmarks/traces/<run_id>/trace.jsonl` and `experiments/<run_id>/run.json` exist with one `run_id` | `tests/bench/test_pf_replay.py::test_bench_run_writes_trace_and_run_record` · `bench` + `needs_data` |

Verify: On the serving machine, the owner runs `pytest -m bench tests/bench/test_pf_replay.py` and reads teacher-only warm p50/p95/p99, the cold start, per-stage times and the K 10/20/50/100 rows, each naming hardware, trace hash and seed.

## References

- parent — docs/bmad/initiative-substituterank/tickets/epic-efficient-inference/epic-efficient-inference.md, sections Requirements, Notes
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, sections Test architecture, Failure and degradation paths
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, sections CT-10, CT-14, CT-18
- plan — docs/plans/BENCHMARK_PLAN.md, sections 3 Quality–latency optimization, 5.5 Latency and efficiency

## Notes

- Open question: OQ-3 — the latency budget L stays open; this story measures, it does not compare against L.
- Open question: OQ-7 — CPU-only serving is the least certain path; the first `bench` run informs the owner.
- Unknown: 2.2 (`SearchPipeline` skeleton, stage timer) and 3.5 (fused pool) are unpinned E02/E03 edges, reached through 4.3 (epic Notes).
- Assumption: Pipeline fixtures with stubbed stage durations make the percentile and cold-start checks deterministic.
- Risk: high — wrong P-F numbers would pick the wrong configuration. Extra check: rerun the `bench` replay and compare p95 within the run-to-run spread recorded in the run record.
- Decision: 2026-12-22 — Harness library in `src/substituterank/inference/latency.py`; `benchmarks/pf.py` is the CLI and imports only `substituterank.inference` (E06-REQ-04). The library needs run records, the hardware probe and the split manifest (`common/`, `data_processing/`, both lower layers), but it reaches no retrieval, model, training, constraint or evaluation module. `tests/unit/test_pf_imports.py` checks both rules, so every timed path is `SearchPipeline.search` (AD-2). Reason: no forked run-record or probe code in `benchmarks/`, and no cycle (`evaluation/` imports `inference/`).
- Decision: 2026-12-22 — Quality is read, never recomputed. Each variant names `quality: {file, ndcg@10, recall@100}`, which are dotted keys into the `metrics.json` of the evaluation run that measured validation quality (the `teacher_report pool` grid for B4 and the K sweep, `run_baselines benchmark --systems B1` for the ANN and dimension rows). Reason: `inference/` may not import `evaluation/`, and duplicating nDCG code would fork the metric. `benchmarks.pf report --runs …` re-joins finished latency runs after the quality runs exist, without replaying. A missing source appears in `limitations`.
- Decision: 2026-12-22 — The frozen-query guard (E06-REQ-02) requires every trace ID to be in the validation ID file and refuses anything else with `frozen_query`, naming the ID. It never opens a frozen split's ID list (INV-3), and it is stricter than "not in test" (INV-2).
- Decision: 2026-12-22 — `stage_ms.total` is client-observed: the harness clock (`time.perf_counter`, injectable) around `pipeline.search`, as CT-13 P-F asks. The other `stage_ms` keys are the pipeline's own `timings_ms`, copied as-is, so a stage that did not run has no key (E06-REQ-06).
- Decision: 2026-12-22 — One replay = one fresh pipeline = one `run_id` (CT-11 `experiments/<run_id>/`, CT-18 `benchmarks/traces/<run_id>/trace.jsonl` + `queries.jsonl`). The first request is `cold`, and the next `warmup_requests` warm rows are left out of the percentiles. An experiment (`teacher_only`, `rerank_k`, `ann`, `embedding_dim`) adds a report run whose `metrics.json` holds the 8 labels and one row per variant, plus `pf_table.md`. The K sweep varies only `replay.rerank_k`, passed per request (CT-15 path). Raw traces open with mode `x` and are never overwritten.
- Decision: 2026-12-22 — Only concurrency 1 is built (others: `unsupported`). Peak RSS is per variant (VmHWM reset via `/proc/self/clear_refs`). MB = bytes ÷ 1e6. The hardware gate compares `cpu_model` and `logical_cpus` with the S0 probe run `experiments/20261222-035248-data-hardware-probe-s13`. The CT-18 `hardware` reference is that run's ID.
- Decision: 2026-12-22 — Added a `machine_busy` refusal (`replay.max_load_1m`, 1.0 by default; null turns it off), because a concurrent CPU job contaminates every percentile. This is outside the Verification table. Today it refused at a 1-minute load of 6.10. The WSL load average does not see Windows-host load, so the owner still closes other heavy apps.
- Decision: 2026-12-22 — HNSW (E06-REQ-15/16): `DenseIndex` gains an optional faiss index. `build_hnsw` uses IndexHNSWFlat with inner product over the same embeddings, and the graph is saved as `hnsw.faiss`. `ann_recall` writes `ann_recall: {k, recall, n_queries, exact_index_id}` into CT-10. `run_baselines build-hnsw` measures it on a seeded sample of encoded validation queries (default 1,000, recall@100). `SearchPipeline.from_config` refuses an HNSW manifest without `ann_recall` (refused field `ann_recall` → `lexical_only`).
- Decision: 2026-12-22 — Reduced dimensions (E06-REQ-17/18) use truncation to the first d coordinates plus L2 re-normalization (`dense.truncate`), applied by the index builder `run_baselines build-reduced` (no product re-encoded) and by the encoder when `dense.embedding_dim` is set. The AD-9 check compares the index dimension with the serving dimension, so a reduced index with a full-size encoder (or the reverse) starts `lexical_only`. PCA is not built.
- Decision: 2026-12-22 — `.gitignore` gains `/benchmarks/query_traces/` and `/benchmarks/traces/*/queries.jsonl`, because both hold ESCI query text. CT-18 `trace.jsonl` rows hold IDs only and stay trackable.
- Build status: 2026-12-22 — IMPLEMENTED_UNVERIFIED. Every CI row of the Verification table is implemented and passes: REQ-01 … REQ-19 (plus the busy-machine gate and the HNSW and reduced-dimension serve paths). The default selection passes: `OMP_NUM_THREADS=4 uv run pytest -q -m "not needs_data and not slow and not gpu and not bench" -p no:cacheprovider` → 643 passed. REQ-20 `tests/bench/test_pf_replay.py` (`bench`, `needs_data`, `slow`) skips cleanly; today it skipped with `machine_busy` (1-minute load 6.10, B1 build and pods running). No P-F number has been measured. The seeded trace was built on 2026-12-22: `benchmarks/query_traces/validation-s13-n300.jsonl`, seed 13, 300 validation queries, sha256 `2229d0899854be099fb0cc75a10151700272d0aa1f4f3626197a722c3b69ff27`, split manifest `5e7a0c4e…f8a0`.
- Build status: 2026-12-22 — Later real run, on the quiet serving machine (no index build, no training, no pod job pulling data, other heavy apps closed, `uptime` 1-minute load < 1.0). Run in this order: (1) `uv run pytest -m bench tests/bench/test_pf_replay.py -p no:cacheprovider -s` (teacher_only + rerank_k with the pilot teacher); (2) `uv run python -m substituterank.evaluation.run_baselines build-reduced --config configs/pf.yaml`, then `… build-hnsw --config configs/pf.yaml`; (3) `uv run python -m benchmarks.pf run --config configs/pf.yaml --experiment ann`, then `--experiment embedding_dim`; (4) for quality, `run_baselines benchmark --config experiments/<variant run>/pipeline.resolved.yaml --systems B1` per ANN/dimension variant, and the B4 `teacher_report pool` run; set each `quality`, then `benchmarks.pf report --config configs/pf.yaml --experiment <name> --runs <variant run_ids>`; (5) repeat step 1 once and compare p95 between the two runs (the Risk's extra check).
- Open question: Owner, before the frozen run — which teacher and K are the reference? `configs/pf.yaml` points at the pilot `models/teacher-b4-deberta-v3-base-esci` with `rerank_k: 20`. Swap in the frozen B4/B5 and its chosen K after 4.3, and B3 for B2 once it is frozen.
- Open question: Owner — is truncation enough for the embedding-size experiment, or is PCA (fitted on training product embeddings) also wanted? Which dims: 256 and 128 are configured.
- Open question: Owner — are the HNSW parameters (M 32, efConstruction 200, efSearch 128) and the trace size (300 queries; p99 rests on about 3 requests) acceptable? An efSearch sweep is not built.
- Open question: Owner — is concurrency 1 enough for OKR-8, or should a concurrency > 1 row be added (in-process threads share torch's thread pool)?
