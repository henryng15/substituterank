# B0 + B3 vs B0 + B1 candidate pool (validation)

This page answers the owner's 2026-12-22 request (D-029): build the candidate pool from B0 + B3, re-evaluate RRF and B4, and compare them with B0 + B1 on the same validation queries for quality, cost and run time. Every number is a **validation** number with seed 13. No test split was opened (INV-3), and nothing here claims a test effect.

Report run: `experiments/20261223-010858-eval-pool-b3-vs-b1-validation-s13` (`configs/pool_b3.yaml`, `git_dirty` false). Each comparison is a paired bootstrap over the same 7,464 validation queries (1000 resamples, bootstrap seed 7). P-B is a lower bound, because unjudged products count as not relevant.

## Quality: P-B, E+S relevant

| System | Recall@100 | nDCG@10 | MRR |
| --- | --- | --- | --- |
| B1 (pretrained BGE) | 0.5187 | 0.3453 | 0.5311 |
| B3 (experiment C, round 3) | 0.5707 | 0.3871 | 0.5819 |
| RRF, B0 + B1 (k = 30) | 0.5439 | 0.3740 | 0.5603 |
| RRF-B3, B0 + B3 (k = 10) | 0.5774 | 0.3983 | 0.5888 |
| B4 on the B0 + B1 pool (rerank_k = 100) | 0.5439 | 0.4335 | 0.6166 |
| B4 on the B0 + B3 pool (rerank_k = 50) | 0.5774 | 0.4387 | 0.6244 |

| Comparison | Recall@100 | nDCG@10 | MRR |
| --- | --- | --- | --- |
| B3 − B1 | +0.0520 [0.0488, 0.0554] | +0.0418 [0.0380, 0.0457] | +0.0508 [0.0435, 0.0586] |
| RRF-B3 − RRF | +0.0335 [0.0313, 0.0357] | +0.0243 [0.0217, 0.0269] | +0.0285 [0.0226, 0.0338] |
| B4 (B0 + B3 pool) − B4 (B0 + B1 pool) | +0.0335 [0.0313, 0.0357] | +0.0052 [0.0035, 0.0071] | +0.0077 [0.0044, 0.0115] |

The E-only label set gives the same direction, and every CI is above zero (see `comparisons.md` in the run). B4's Recall@100 equals its pool's, because B4 only reorders the top rerank_k candidates. Most of the retrieval gain does not carry through to B4's top 10. The teacher already finds most of the relevant products that the better pool adds, so the gain shrinks from +0.024 nDCG@10 for RRF to +0.005 for B4.

## Cost and run time

| Step | B0 + B1 | B0 + B3 | Hardware |
| --- | --- | --- | --- |
| Dense branch validation run | 357 s | 396 s | local CPU (Ultra 7 255H) |
| RRF k choice (4-value grid) | 1,781 s | 1,915 s | local CPU |
| RRF validation run | 455 s | 492 s | local CPU |
| B4 pool scoring (746,400 pairs, rerank_k sweep) | 1,573 s | 1,639 s | RTX 3090 pod |
| Pod spend for the B4 pool | inside the teacher-full job | USD 0.1265 (0.575 pod-hours), plus USD 0.0136 for a first pod whose host CUDA failed | RunPod |

B3 has the same size as B1 (BGE-small, 384-d, 1.88 GB flat index), so serving cost does not change. The only extra cost is the one-time experiment C training pod (USD 0.87, already spent). The local run times differ by about 10%, which is within the noise of a shared laptop CPU.

## Limitations

- There is one seed (13). Retrieval is deterministic for fixed artifacts.
- RRF k and B4 rerank_k were each chosen on validation for each pool, with the same grid and the same tie rule. For B0 + B3, Recall@100 is identical for every k, so the tie rule picked k = 10.
- B3's round was chosen on this validation split, so the B0 + B3 numbers are slightly optimistic.
- The B3 index was encoded on a pod GPU and the B1 index on the local CPU. Query encoding ran on the local CPU for both. The local B3 Recall@100 (0.570714) differs from the pod-side value (0.570752) by 4e-5.
- Both B4 pools were scored on an RTX 3090 with bf16, but on different pods.
- As D-026 notes, verified constraint violations are only 0.65% of C's negatives, so this result does not show that constraint-aware mining causes the gain (D-029).

## Decision

D-032 records the next configuration chosen from these results.
