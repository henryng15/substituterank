# S6 P-F throughput at concurrency 1, 2 and 4 (D-050)

Measured 2026-12-26 UTC. This closes the deliverable 9 gap "concurrency 1 only, so no throughput under load" with a
measurement, under the limits below. System: **B8 frozen** (`configs/cascade.frozen.yaml`, `config_sha256`
`28836c10…`; student-only cascade, rerank K 50, no teacher loaded), replayed unchanged. Trace: the 300-query
validation trace `benchmarks/query_traces/validation-s13-n300.jsonl` (sha256 `2229d089…`, seed 13, split manifest
`5e7a0c4e…`). No test split was read, no model was trained, no GPU or paid service was used.

## What was built

`src/substituterank/inference/latency.py` (P-F harness) gained a concurrency path (it refused anything but 1 before):

- One `SearchPipeline` per concurrency level, loaded fresh. The cold request and the 20 warm-up requests run one by one
  as before. Then **N client threads** (`ThreadPoolExecutor`) share that one pipeline and take the 279 counted requests
  in trace order. It is a closed loop: each thread sends its next request when the previous one returns.
- Per-request latency is client-observed around `SearchPipeline.search`. p50 / p95 / p99 cover the 279 counted
  requests. qps = 279 ÷ wall time, from the first counted request's start to the last one's end.
- Concurrency 1 runs the old sequential code path; its rows are unchanged (unit test
  `test_concurrency_one_rows_unchanged`).
- `configs/pf.yaml` experiment `final_concurrency`: `frozen: configs/cascade.frozen.yaml`, `concurrency: [1, 2, 4]`,
  one run per level (`c1`, `c2`, `c4`) and one P-F report run.

**Thread safety.** No lock was added: a lock would serialise the requests and measure nothing. Request state in
`SearchPipeline` is local to the call. The shared parts are the read-only indexes and models, the HF fast tokenizers,
and `fallback_counts`, which is only bumped on a failure. A fast tokenizer changes its own state only when the padding
or truncation settings change, and the sequential cold and warm-up requests set them before any thread shares the
pipeline. A failed rerank or branch would show up as a degraded request. **Every run had 0 degraded requests**
(`degraded_counts: {}`) and the pipeline health was clean. The fixture test `test_concurrent_replay_overlaps_requests`
uses a barrier teacher that passes only when 2 requests are in flight at once. It checks that the concurrent path
really overlaps requests and that every one is served.

**Threads (recorded, not tuned).** `replay.num_threads: 6` (torch) and `dense.num_threads: 6` (torch and faiss
OpenMP) as in every earlier P-F run. Each client thread reported `torch.get_num_threads() == 6`
(`torch_threads_per_client: [6]` in every run). PyTorch keeps one process-wide intra-op count, and each calling thread
gets its own OpenMP team. So concurrency N asks for up to **N × 6 compute threads**: 6, 12 and 24 on 16 logical CPUs.
The Core Ultra 7 255H has 16 cores and no SMT: 6 performance, 8 efficient and 2 low-power efficient cores, per Intel's
specification; the core split was not probed on this machine. Inter-op threads: 16 (default).

## Command and records

```
uv run python -m benchmarks.pf run --config configs/pf.yaml --experiment final_concurrency
```

Commit `41aa7a3` with a dirty tree (`git_dirty: true`: this change plus other agents' uncommitted files). Seed 13.
Hardware: Intel Core Ultra 7 255H, 16 logical CPUs, 19.5 GB RAM, WSL2, CPU only; torch 2.16.0+cpu, faiss-cpu 1.16.1.
Hardware gate: matches the S0 record `20261222-035248-data-hardware-probe-s13`.

### Run 1 (2026-12-26 16:23–16:55 UTC): machine NOT quiet

| Run | Folder | `config_sha256` (run) |
|---|---|---|
| c1 | `experiments/20261226-162329-bench-pf-final-concurrency-c1-s13` | `d7f96f12…` |
| c2 | `experiments/20261226-163402-bench-pf-final-concurrency-c2-s13` | `d7857772…` |
| c4 | `experiments/20261226-164411-bench-pf-final-concurrency-c4-s13` | `c0a53d78…` |
| report | `experiments/20261226-165533-bench-pf-report-final-concurrency-s13` (`pf_table.md`) | `6d1292e2…` |

Raw CT-18 rows: `benchmarks/traces/<run_id>/trace.jsonl` (git-ignored). Every row carries the frozen `28836c10…`.

The harness gate passed at start (1-minute load below 1.0). After that, another project's `go test -race` suites ran
on the same machine throughout. Load samples every 15 s:
[`s6-pf-concurrency/run1-load-samples.log`](s6-pf-concurrency/run1-load-samples.log). The 1-minute load was 10 at
the end of c1, 15 at the end of c2 and 25 at the end of c4, against 6, 12 and 24 threads of our own.

| Concurrency | Torch threads (total) | qps | p50 ms | p95 ms | p99 ms | Student rerank p50 ms | Peak RSS MB | Degraded |
|---|---|---|---|---|---|---|---|---|
| 1 | 6 | 0.638 | 1494 | 2303 | 3155 | 1395 | 13,964 | 0 |
| 2 | 6 per client (12) | 0.673 | 2747 | 4546 | 7593 | 2486 | 14,044 | 0 |
| 4 | 6 per client (24) | 0.867 | 4496 | 5927 | 7195 | 4057 | 14,876 | 0 |

Startup (pipeline load): 137, 133 and 184 s.

### Re-run on a quiet machine: not done

A waiter polled for a 1-minute load below 0.9 from 16:59 to 17:53 UTC. Other sessions' Go test jobs kept it between
3 and 10 the whole time, so no second run was started. To repeat run 1 in a quiet window:

```
uv run python -m benchmarks.pf run --config configs/pf.yaml --experiment final_concurrency
```

## Comparison with the concurrency 1 numbers already recorded

| Run | System | qps | p50 ms | p95 ms | p99 ms |
|---|---|---|---|---|---|
| `20261224-084049-bench-pf-cascade-student-only-s13` (frozen `pf_run_id`) | B8 | 0.807 | 1280 | 1527 | 1734 |
| `20261224-005025-bench-pf-cascade-student-only-s13` | B8 | 0.760 | 1325 | 1690 | 1868 |
| `20261226-025319-bench-pf-distill-speedup-student-b7-s13` (after the thread fix) | B7 | 0.742 | 1357 | 1735 | 1910 |
| Run 1 c1 above (noisy machine) | B8 | 0.638 | 1494 | 2303 | 3155 |

Run 1's c1 is slower than every earlier concurrency 1 run: p50 by 10–17%, p95 by 33–51%. The tail grew more
than the median, which fits CPU contention from the foreign jobs. Earlier runs did not sample load during the replay,
so how quiet they were is not recorded either.

## Reading

- **B8 throughput on this laptop barely grows with clients.** Going from 1 to 2 clients adds 6% qps (0.638 to
  0.673); 4 clients add 36% (0.867). Per-request latency grows much faster: p50 ×1.8 at 2 clients and ×3.0 at
  4. The student reranker is most of each request (p50 1.4 s of 1.5 s at concurrency 1), and one request already
  runs 6 torch threads. Extra clients share the same CPU, with more threads than cores at 4 clients. They do not add
  compute.
- These numbers come from a noisy machine (run 1). The trend (small qps gain, large latency cost) is likely robust;
  the exact ratios are not. In particular the c4 gain may be partly a change in background load between levels.
- For serving at this hardware, concurrency mostly queues requests. More throughput needs more compute (a GPU: in the [opening timing](s6-opening-timing.md) B8 P-B
  took 0.45 s per query on a Kaggle T4 against 4.34 s on this CPU; a different protocol from P-F, not a P-F number) or a smaller
  reranker or K. Thread counts per client were not tuned.
- Memory: peak RSS 14.0 / 14.0 / 14.9 GB; concurrency adds well under 1 GB over the about 14 GB the pipeline holds.

## Limits

- One laptop CPU (WSL2), one seed, one 300-query validation trace; p99 rests on about 3 requests.
- In-process client threads call `SearchPipeline.search` directly: no HTTP, FastAPI, serialisation or network. A
  served API adds its own costs and its own concurrency model (uvicorn workers).
- Closed loop with N clients, not an open-loop arrival rate: it gives throughput at a fixed number of requests in
  flight, not latency at a target qps.
- Threads were not tuned per concurrency level (6 torch threads per client throughout). A smaller per-client count
  might give higher throughput at N > 1; that was not measured.
- Each level loads a fresh pipeline in the same process, one level after another, so the levels ran at different
  times under different background load.
- Run 1 ran on a machine that was not quiet (see above).
