# S6 completion audit

Date: 2026-12-25 UTC. **SubstituteRank is not complete.** The retrieval, ranking and distillation work is measured
on the frozen test splits. The constraint layer, which the project is named for, is not evaluated: no served system
computes constraint states. This audit changes no scope; deferrals are those of D-038.

Status words: **Done** (evidence exists and meets the planned gate), **Partial** (some of the gate is met),
**Not met** (the gate was not reached), **Deferred** (owner decision, not attempted).

## 12 deliverables (expectations §8)

| # | Deliverable | Status | Evidence | Gap or limit |
|---|---|---|---|---|
| 1 | Reproducible preprocessing | Done | S1 reproducibility gate and split hashes (`5e7a0c4e…`); the B0 half re-ran clean at `77c62d2` on 2026-12-26 (`20261226-070713-eval-s1-reproducibility-gate-b0-s13`, pass, no diffs, 25 min) | The full B1 re-run gate (~6.7 h) was not repeated after its 2026-12-25 fix |
| 2 | BM25 and pretrained baselines | Done | B0, B1 in [final results](s6-final-results.md); B-A0 validation P-A nDCG@10 0.754 ([result](s6-b-a0-result.md)) | B-A0 has no test row (another opening) |
| 3 | Fine-tuned bi-encoder | Done | B2: Recall@100 0.538 vs B1 0.504 (test P-B) | One seed |
| 4 | Hard-negative experiments | Done | A/B/C validation runs; B3 Recall@100 0.553 | The constraint filter touched ~0.65% of mined negatives (D-026), so no gain is attributed to it |
| 5 | Multi-task cross-encoder | Done | B4 (ESCI + ranking): P-A nDCG@10 0.814 vs B3 0.745; B5 (+ constraint head, λ₁ 0.3) equals B4 on validation, Head 2 accuracy 0.788 vs rules 0.717 on gold pairs ([B5 result](s6-b5-result.md)) | One seed; B5 validation only; Head 2 never predicts Unknown |
| 6 | Trained attribute extractor | Not met | Rule extractor and trainer code exist | No held-out annotations, no span F1, no neural extractor checkpoint |
| 7 | Human-reviewed challenge set | Done | v1: 650 items, sha `9c443eac…` (D-040, D-041) | Labels drafted by two LLM annotators (κ 0.863 between them) with one owner review; no second human; `FREEZE.json` records `kappa: null` |
| 8 | Distilled student | Done | B7 keeps 94.3% (P-A) and 94.9% (P-B) of B4's test nDCG@10 | Below the 95% OKR-9 threshold on test |
| 9 | Latency and throughput | Done, with limits | P-F replay: p95 1.53 s student-only, 5.91 s teacher-only, 300 queries, laptop CPU; B8 at 1/2/4 clients: 0.64/0.67/0.87 qps ([concurrency](s6-pf-concurrency.md)) | Concurrency runs on a loaded laptop (load 10–25); no quiet re-run |
| 10 | Ablations and statistics | Partial | Paired-bootstrap CIs on the comparisons in the final tables; B4→B5 on validation; λ₁, λ₂, α, T, threshold and rerank-K rows on validation ([sensitivity](s6-sensitivity-validation.md)) | B5→B6 (needs a GPU pool pass) and B6→B7 missing; one seed |
| 11 | API and demo | Done, with limits | Real B8 API; clean-clone quick-start passes; rule constraint states served with `configs/serving_constraints.yaml` ([B5 result](s6-b5-result.md#demo-gate-re-check-and-clean-clone-2026-12-27)) | Step 2 partial (no product ring feature); step 1 not run (memory); CLI only, no page |
| 12 | Report, model card, data card | Done (draft) | [technical report](../reports/technical-report.md), [model card](../cards/model-card.md), [data card](../cards/data-card.md), [training instructions](../reports/training-instructions.md) | Built from `configs/report.yaml`; the owner has not reviewed them; training commands were not re-executed |

## Stages S0–S6 (build plan §2)

| Stage | Status | Reason |
|---|---|---|
| S0 feasibility | Done | Decisions and S0 evidence recorded |
| S1 data and baselines | Done | B-A0 trained on Kaggle, validation only (D-049) |
| S2 neural retrieval | Done | B3 beats B1 on Recall@100 with a CI above zero |
| S3 reranking (Core tier) | **Not met** | The reranker improves ranking, but the second half of the exit, B6-rules lowering the violation rate on the challenge slice, was never measured. The Core tier is therefore not complete |
| S4 constraint intelligence | **Partial** | Challenge set and constraint head (B5) exist; the P-D violation comparison was measured and is not met (over-exclusion); no neural extractor |
| S5 efficiency | Done, with limits | Student-only beats teacher-only on p95 latency. It gives up about 5% nDCG@10. The routing cascade was not adopted (D-037) |
| S6 evaluation and deployment | **Partial** | Test opened once, tables, report and cards exist. A clean clone runs the quick-start (D-053). Demo gate steps 3–5 met, step 2 partial, step 1 did not fit in memory; the 12-item tracker is not complete. Local demo only, no hosted deployment |

## OKRs

| OKR | Verdict | Evidence or gap |
|---|---|---|
| 1 ranking | Met for ranking against B0 and B1 | B4 and B7 beat both with CIs above zero on test |
| 2 candidate recall | Partial | B3 beats B2 and B1 on Recall@100. No pooled audit of the lower bound, no HNSW comparison |
| 3 ESCI classification | Partial | B4 Macro-F1 0.588, Micro-F1 0.726 (P-C). B5 equals B4 on validation P-C (Δ −0.0004, CI −0.0035 to +0.0027) |
| 4 evaluator validity | Partial | Metric fixtures pass. B-A0 trained (validation 0.754); the agreement check against Amazon's 0.83 needs a test opening, not proposed |
| 5 false eligibility | **Not met** | B5 Head 2 on P-D v1: 6/184 false-eligible vs 461/1,288 unconstrained (Δ CI −0.363 to −0.290), but 649 of 827 gold-eligible candidates excluded; not usable as a filter |
| 6 attribute extraction | **Not met** | No span F1 |
| 7 suitable substitutes | **Not met** | On test, Suitable@10 is null for every system. On validation B6-rules is below B4 (see below) |
| 8 latency | Met only against the relaxed budget | p95 1.53 s ≤ 2,000 ms (D-036, raised after measurement); the original 200 ms target is missed |
| 9 distillation retention | Partial | Speed-up 3.9× passes the 3× bar (lowered from 5× after results, D-035). Retention 0.9515 on the latency trace (CI 0.944–0.960, not clearly ≥ 0.95) and 94.3–94.9% on test |
| 10 adaptive cascade | Partial | Temperature scaling lowers validation ECE (student 0.050 → 0.023). No routing configuration was adopted |
| 11 completion | **Not met** | 10 of 12 done (three with limits), 1 partial (ablations), 1 not met (attribute extractor) |

## B6-rules on validation (2026-12-26 UTC, negative)

Replay of the stored B4 P-B top 100 over 7,464 queries; no model loaded, no test split read. Runs
`20261226-013933` (filter), `20261226-014010` (demote), report `20261226-014020-eval-b6-report-s13`.

| | B4 | B6-rules (either policy) |
|---|---|---|
| nDCG@10 | 0.4387 | 0.4359 |
| Suitable@10 | 0.3773 | 0.3751 (delta −0.0022, 95% CI −0.0030 to −0.0015) |

- The rule parser finds a constraint in only 380 queries (5.1%); the other 7,084 are unchanged.
- `filter` excluded 1,488 candidates on 124 queries. 1,402 are unjudged. Of the 86 judged ones, 27 are Exact, 56
  Substitute and 3 Irrelevant, which points to wrong exclusions, although ESCI labels are not constraint labels.
- Suitable@10 is judged by the rules themselves, so this favours B6-rules and it still loses.
- Filter and demote give the same metrics, so validation does not settle O-07.
- A blind check of the swapped products finds B6-rules **adds** violations, and names three causes
  ([check](s6-b6-rules-validation-check.md)).
- A conservative fix (D-047) was then run on 150 reserved queries: violations per top 10 −0.027 (95% CI −0.080 to
  0.000), 3 queries changed. The success criterion was **not met** ([result](s6-b6-rules-heldout-result.md)).
- After the unit-reading fix (D-048), a second check on a larger reserved pool: 14 violating products removed, 11
  added over 18 changed queries; violations per top 10 −0.0004 (95% CI −0.0025 to +0.0010). **Not met**, preliminary
  ([result](s6-b6-rules-v2-result.md)).
- B5 was not trained: its weak labels are not reliable enough ([readiness](s6-b5-readiness.md)).

## Demo gate (S6)

Run on the development machine (19.5 GB RAM) with `configs/serving.yaml` (frozen B8) and `configs/report.yaml`.

| Step | Result |
|---|---|
| 1 baseline vs final side by side | Not run: the baseline and final APIs together do not fit in memory |
| 2 constraint states | Partial (2026-12-27): with `configs/serving_constraints.yaml` the query parses to `feature:ring = False`, but the ring-holder case shows Unknown (no product ring feature); Head 2 offline marks it Violated |
| 3 failure case | Met (2026-12-27): Q1 shows Unknown for products whose attributes the rules miss, never Satisfied |
| 4 degraded path | Pass: `degraded: no_rerank` with `configs/serving_timeout.yaml` |
| 5 reproduce a report row | Pass: B0 · P-A · nDCG@10 recomputed 0.696815, equal to the reported value (`20261226-013333-eval-s1-benchmark-validation-s13`) |

Re-check after the constraint code changes (2026-12-26 UTC): every artifact of `configs/serving.yaml` is present; the
API was healthy after about 84 s, peaked at 13.9 GB, answered in 7.8 s cold and 1.5 s warm, and returned 422 for an
empty query. Steps 2 and 3 stay not met. Adding the rule constraint stages to this server was not tried: loading the
attribute store alone takes 3.6 GB (`rules-v0`) or 5.7 GB (`rules-v1`), which with the server does not fit safely in
19.5 GB. Loading attribute rows only for the candidates removes that limit (built 2026-12-27, D-053: `constraints.load: per_request`).

## Stage status after this work

No S0–S6 status, OKR verdict or deliverable status changed: done S0, S1 (without B-A0), S2, S5 (with limits); not met
S3 and S4; partial S6. Deferred: B5, B6, B6-rules, B-A0.

Update 2026-12-27 (D-049, D-050, D-053): S1 done with B-A0; S4 partial (B5 trained, P-D measured, not met); S6 partial
(clean clone passes, demo steps 3–5 met, step 2 partial, step 1 not run). Deliverables 2, 5, 9 and 11 moved to done.
Still not met: S3's second half (no constrained system lowers violations without over-excluding), OKR-5, OKR-6, OKR-7.

## Search speed fix (2026-12-26 UTC)

The serving pipeline did not pass `dense.num_threads` to the query encoder, and faiss kept one thread per core. A B1
full-catalog query took about 1,054 ms; it takes 60 ms after the fix (8 queries, development machine). The B8 API
answered warm queries in 1.3–1.7 s after it (1.4–1.9 s before): the CPU reranker dominates. The P-F harness already set the thread count, so its numbers were **not** affected. The `distill_speedup` experiment
was re-run on the same 300-query validation trace (`20261226-030119-bench-pf-report-distill-speedup-s13`, against
`20261223-182558`):

| Latency, ms | Teacher (B4) before → after | Student (B7) before → after |
|---|---|---|
| p50 | 5308 → 5152 | 1351 → 1357 |
| p95 | 6326 → 6356 | 1745 → 1735 |
| p99 | 6580 → 6913 | 1825 → 1910 |

The p95 speed-up is 3.67× (was 3.63×): above the 3× bar, below the original 5×. Dense retrieval p50 fell by about
9 ms; reranking dominates. The cascade experiment behind the 5.9 s and 1.5 s figures was not re-run. Ranking metrics do
not depend on the thread count.

## What remains, and what it needs

Recorded as limitations on 2026-12-27 (owner: finish the plan, no more long GPU runs, D-053), not scheduled:

- B6 (B5 + constraint stages) on validation P-B and Suitable@10: a GPU pass of B5 over 746,400 pool pairs.
- An independent challenge set v2 (E1–E4 in the [constraint evaluation plan](../plans/CONSTRAINT_EVALUATION_PLAN.md)):
  10–15 h of annotation and a second annotator.
- A neural attribute extractor (deliverable 6, OKR-6): hand span annotations first.
- More seeds; B5 and B-A0 on test (another opening); the full B1 reproducibility gate (~6.7 h CPU); a quiet P-F
  concurrency re-run; demo step 1 (three APIs do not fit in 19.5 GB); owner review of the report and cards.

See also [decisions](../DECISIONS.md) and the [build plan](../plans/BUILD_PLAN.md).
