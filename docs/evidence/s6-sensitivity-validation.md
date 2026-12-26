# S6 sensitivity rows on validation (2026-12-26 UTC)

The final tables (`20261225-215303-eval-final-tables-s13`) show six sensitivity rows as `missing` (D-038). This
file fills the ones the stored validation runs already hold, and adds one new CPU run. Every number below is
**validation only, seed 13, one seed**. No test split was opened, no model was trained or loaded, and no GPU was used.

`configs/final.yaml` is covered by the freeze record (`20261225-062712-eval-final-freeze-s13/freeze.json`,
`config_sha256` `0fdc3718…`), so its `sensitivity:` map was **not** changed and `final_eval tables` was **not**
re-run. The rows live here instead. The runs marked "table-ready" below already have the record shape that
`final_tables.Tables.sensitivity` reads (one scalar per setting in `validation_metrics`, `selected_checkpoint`,
`selection_reason`). A later final config could map them without new code.

| Row (BENCHMARK_PLAN §6) | State | Source |
|---|---|---|
| RRF k | already mapped (D-038) | `20261222-212452-eval-rrf-b3-k-validation-s13` |
| rerank K | **filled**, stored run (table-ready) | `20261223-004014-eval-b4-pool-validation-s13` |
| cascade threshold | **filled**, stored runs | `20261224-081251-eval-cascade-sweep-validation-s13` + `20261224-130238-eval-cascade-select-validation-s13` |
| distillation α | **filled (pilot, 2 values)**, stored run | `20261223-163816-distill-student-ce-pilot-s13` |
| distillation T | **filled (pilot, 2 values)**, stored run | same run |
| calibration T (extra) | **new run** (table-ready) | `20261226-161706-calibrate-temperature-sweep-validation-s13` |
| λ₂ (rank loss weight) | **filled (pilot, 3 values)**, stored runs | `20261222-145617-eval-b4-validation-report-s13` |
| λ₁ (constraint loss weight) | **missing** | needs B5 (constraint head), deferred (D-038, D-048) |

## rerank K (frozen B4 teacher, B0 + B3 fused pool, P-B)

Source run `20261223-004014-eval-b4-pool-validation-s13`, copied back from RunPod job
`20261222-234319-compute-runpod-b4-pool-b3-s13` (`experiments/20261222-234319-compute-runpod-b4-pool-b3-s13/pod/experiments/…`).
Command: `python -m substituterank.evaluation.teacher_report pool --config configs/b4_pool_b3.yaml --device cuda
--platform runpod`. Config SHA-256 `6941e828…`, split manifest `5e7a0c4e…`. The pod run records no commit
(`git_commit` null, dirty). Hardware: RTX 3090, bf16. The teacher scored all 100 fused candidates of each of
7,464 validation queries (746,400 pairs), and the run reranked only the top K.

| K | P-B nDCG@10 |
|---|---|
| 10 | 0.4142 |
| 20 | 0.4347 |
| **50** (chosen, served by B4 and B7) | **0.4387** |
| 100 | 0.4371 |

Selection reason (from the run): max validation P-B nDCG@10, ties keep the smaller K. P-A has no row: P-A reranks
every judged product of a query, so it has no retrieval order to cut at K. The CPU latency cost of K is not
measured per K (P-F measured K = 50 only, D-036).

## Cascade threshold (B8 router, P-B)

Sweep `20261224-081251-eval-cascade-sweep-validation-s13`: `python -m substituterank.evaluation.cascade_report sweep
--config configs/cascade.yaml`, commit `6b3225c` (clean), config SHA-256 `98e064c1…`, student
`student_ce-b7-minilm-l12-esci`, calibration T 1.124971, rerank K 50, 7,464 queries. The threshold of each point is
the validation quantile that routes the target fraction to the B4 teacher. Latencies come from the P-F replay
`20261224-130222-bench-pf-report-cascade-s13` (Core Ultra 7 255H, trace `2229d0899854`), via select
`20261224-130238-eval-cascade-select-validation-s13` (commit `eaac69c`, clean).

| Signal | Routed | Threshold | nDCG@10 | p95 ms |
|---|---|---|---|---|
| entropy | 0.02 | 1.1997 | 0.4176 | 1,553 |
| entropy | 0.04 | 1.1511 | 0.4180 | 6,498 |
| entropy | 0.10 | 1.0674 | 0.4187 | 7,779 |
| entropy | 0.20 | 0.9636 | 0.4221 | 8,559 |
| entropy | 0.30 | 0.8826 | 0.4245 | 8,648 |
| entropy | 0.50 | 0.7101 | 0.4304 | 8,654 |
| margin | 0.02 | 0.000072 | 0.4179 | 1,502 |
| margin | 0.04 | 0.000175 | 0.4181 | 6,058 |
| margin | 0.10 | 0.000569 | 0.4198 | 8,180 |
| margin | 0.20 | 0.001423 | 0.4207 | 8,635 |
| margin | 0.30 | 0.002561 | 0.4225 | 8,723 |
| margin | 0.50 | 0.006392 | 0.4261 | 8,774 |
| disagreement | 0.02 | 0.5494 | 0.4176 | 1,546 |
| disagreement | 0.04 | 0.5257 | 0.4182 | 6,576 |
| disagreement | 0.10 | 0.4898 | 0.4190 | 8,433 |
| disagreement | 0.20 | 0.4531 | 0.4209 | 8,754 |
| disagreement | 0.30 | 0.4237 | 0.4226 | 8,704 |
| disagreement | 0.50 | 0.3698 | 0.4282 | 8,654 |
| student only (no routing) | 0 | — | 0.4174 | 1,527 |
| teacher only | 1 | — | 0.4387 | 5,911 |

Reading: nDCG@10 rises slowly with the routed fraction (+0.013 at 50% routed for entropy), and every point above
2% routed is over L = 2,000 ms p95. The rule chose margin-r02. The owner froze student-only (D-037). Limits: one P-F
replay per point, latency on one machine, and the routing quantiles are fit on the same validation queries they
are scored on.

## Distillation α and T (B7 student, P-A)

Source `20261223-163816-distill-student-ce-pilot-s13` (RunPod job `20261223-162549-compute-runpod-student-ce-s13`).
Command: `python -m substituterank.training.distill --config configs/distill.yaml --device cuda --platform runpod`.
Config SHA-256 `01ed62d8…`, pod run, no commit recorded (dirty). Pilot rung: 1,562 steps, 50,008 train pairs from
2,533 train queries, teacher cache `4895c622…`, 7,464 validation queries. Values are validation P-A nDCG@10 at the
last checkpoint (step 1562). The run trains each candidate separately.

| KD objective | α = 0.3 | α = 0.7 |
|---|---|---|
| T = 1 | 0.7586 | **0.7631** (chosen, B7) |
| T = 2 | 0.7604 | 0.7602 |

Other objectives of the same run, for context: MSE 0.7597, margin-MSE 0.7521. Limits: pilot length only, two values
per parameter, one seed. The spread (0.0045) is not tested with a paired CI here. The run record holds
per-checkpoint lists, not one scalar per setting, so the frozen table code could not read it as is.

## Calibration T (B8 student score, P-A) — new run

The final-table key `T` sits with α in the E06 group. BENCHMARK_PLAN §6 means the distillation T (above). The served
B8, though, depends on the calibration T: its score is Σₖ wₖ·softmax(z / T)ₖ. That T was never swept, so this run
adds it.

- Run: `experiments/20261226-161706-calibrate-temperature-sweep-validation-s13` (outcome success, 5 s wall, peak RSS
  0.9 GB, CPU).
- Command: `uv run python -m substituterank.training.calibrate --config configs/cascade.yaml --sweep 0.5 0.75 1.0
  1.25 1.5 2.0` (the fitted T is always added from `models/calibrator-student_ce-b7-minilm-l12-esci`).
- Commit `41aa7a3` plus `code.patch` in the run folder (the new `temperature_sweep` / `sweep` in
  `src/substituterank/training/calibrate.py` and its tests, uncommitted at run time). Config SHA-256 `98e064c1…`
  (the same resolved `configs/cascade.yaml` as the cascade sweep), split manifest `5e7a0c4e…`, seed 13.
- Input: the B7 student's stored validation P-A file (`esci_probs`, 42,452 judged pairs, 7,464 queries) from
  `20261223-163816-distill-student-ce-pilot-s13`. The logits are log p, so softmax(log p / T) equals softmax(z / T).
  No model was loaded. nDCG uses `substituterank.evaluation.ranking.evaluate_ranking`. ECE uses 10 equal-width bins
  over the top label.

| T | P-A nDCG@10 | NLL | ECE |
|---|---|---|---|
| 0.5 | 0.7576 | 1.2073 | 0.2052 |
| 0.75 | 0.7603 | 1.0363 | 0.1179 |
| 1.0 (uncalibrated) | 0.7631 | 0.9932 | 0.0497 |
| **1.124971** (fitted by NLL, `20261223-215351`) | **0.7640** | **0.9898** | 0.0234 |
| 1.25 | 0.7639 | 0.9923 | 0.0103 |
| 1.5 | 0.7634 | 1.0066 | 0.0444 |
| 2.0 | 0.7630 | 1.0468 | 0.1028 |

Checks: the T = 1.0 nDCG@10 (0.763084) equals the B7 selection value, and the T = 1.0 and fitted-T NLL and ECE equal
`20261223-215351-calibrate-temperature-validation-s13` (0.9932 / 0.0497 before, 0.9898 / 0.0234 after). Reading:
nDCG@10 moves by at most 0.006 over a 4× range of T and is flat (±0.001) from 1.0 to 2.0. ECE is lowest near
1.1–1.25. The router signals (entropy, margin) also depend on T. They were not re-swept, because B8 is frozen as
student-only (D-037). Limits: P-A only (the P-B sweep stored no per-item probabilities), and the fit and the sweep
use the same validation pairs.

## λ₂ (rank loss weight, B4 teacher pilots, P-A)

Source `20261222-145617-eval-b4-validation-report-s13` (the report D-038 cites for single vs multi-task): `python -m
substituterank.evaluation.teacher_report report --config configs/b4_eval.yaml`, commit `ec22a4e` (clean), config
SHA-256 `c6eb5476…`. Pilot runs: `20261222-105607-reranker-teacher-esci-pilot-esci-ce-s13` (ESCI head only, i.e.
λ₂ = 0), `20261222-122736-reranker-teacher-esci-rank-pilot-rank-l0-3-s13`,
`20261222-124907-reranker-teacher-esci-rank-pilot-rank-l1-0-s13`. Validation P-A (E, S relevant) nDCG@10, deltas
against λ₂ = 0 with a paired bootstrap (1,000 resamples, seed 7):

| λ₂ | P-A nDCG@10 | Δ vs λ₂ = 0 [95% CI] |
|---|---|---|
| 0 (ESCI head only) | 0.7872 | — |
| 0.3 | 0.7926 | +0.0053 [0.0017, 0.0093] |
| **1.0** (kept for B4) | **0.7949** | +0.0076 [0.0036, 0.0121] |

Limits: pilot rung (the frozen full B4 is a separate, longer run with 0.8063), three values, one seed, λ₁ = 0
throughout (no constraint head).

## Still missing

- **λ₁** (constraint loss weight): it only exists in B5 (ESCI + constraint + rank heads). B5 is not trained: it needs
  a paid pod (D-038), and its weak constraint labels failed an LLM check (D-048). Each λ₁ value is a separate
  training run, so no stored output can stand in for it.
- **λ₂ at the full rung and with a constraint head**, and **α / distillation T beyond the 2 × 2 pilot grid**: each
  extra value needs another training run.
