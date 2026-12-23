# Owner review, 2026-12-22 (overnight autonomous run)

The agent ran the plan under D-024 while the owner was away. This page lists what was built and measured, what was spent, and the steps that wait on the owner. Every number below is a **validation** number with seed 13. No test split has been opened (INV-3). Each number traces to a committed run record under `experiments/`.

## Measured on validation

| Step | Result | Run record |
| --- | --- | --- |
| B0 BM25, B1 BGE-small, RRF (k = 30) | P-B nDCG@10 0.3272 / 0.3453 / 0.3740. B1 vs B0 Recall@100 +0.045 [0.040, 0.050] | `20261222-142341-eval-b0-…`, `…142513-eval-b1-…`, `…143110-eval-rrf-…` |
| B2 pilot vs B1 (experiment A) | nDCG@10 +0.024 [0.020, 0.028], Recall@100 +0.037 [0.034, 0.040] | story 3.3 records |
| Experiment B (BM25 hard negatives) vs A | **Negative:** Recall@100 −0.0030 [−0.0047, −0.0012]; MRR +0.0063 | story 3.3 records |
| Experiment C (B3, 3 rounds) | Recall@100 per round 0.5690 / 0.5697 / 0.5708. C−A +0.0151 [0.0134, 0.0168], C−B +0.0181 [0.0164, 0.0198]. S2 gate passed (C−B1 +0.0520 [0.0488, 0.0554]). Verified violations are only 0.65% of the negatives (D-026) | `20261222-173816-eval-abc-validation-s13` |
| Teacher pilots | Ranking head kept (λ₂ 1.0: +0.0076 [0.0036, 0.0121]); plain CE kept (all three imbalance options lower Macro-F1); full text kept | `20261222-145617-eval-b4-validation-report-s13` |
| Full B4 (1 epoch, D-028) | P-A nDCG@10 0.8063; rerank_k = 100 gives P-B nDCG@10 0.4335. B4 vs RRF: P-A +0.0816 [0.0742, 0.0899], P-B +0.0595 [0.0550, 0.0640] | `20261222-165321-eval-b4-validation-report-s13` |
| Distillation smokes (CPU) | Teacher cache 321 pairs, 8.77 s/step. Student 20 steps, loss 1.116 → 1.058, 8.46 s/step. These are plumbing checks only. | `20261222-165736-…`, `20261222-170233-…` |

Limitations to keep in every write-up: there is one seed. B4 trained for one epoch and was still improving. K = 100 is the edge of the rerank_k grid. Each pilot changed one setting at a time.

## Spend

The ledger (`experiments/runpod-spend.jsonl`) records USD 3.61 of the USD 10 cap over 12 pod runs. The largest were the teacher pilots at USD 1.33 and the experiment C rounds at USD 0.87. The RunPod balance read at 12:00 EST was USD 6.55. Please compare this with the RunPod console and billing page (D-024 point 5).

## Waiting on the owner

These are in the order that unblocks the most work.

1. **Review and freeze the challenge set (S4).** The sheet is `data/audit/challenge/review.csv` (git-ignored), and the rules are in `docs/CHALLENGE_GUIDELINES.md`. After review, run:
   `uv run python -m substituterank.constraints.freeze freeze --config configs/challenge.yaml --version v0 --reviewer owner --target 150-250 --drop-pending`
   This unblocks the constraint training set, B5 (E04 story 4.3), and the B6 and B5 runs of E05 story 5.
2. **Choose the teacher for distillation.** The plan (E06 story 2 Notes, 2026-12-21) has the cache read the frozen E04 teacher, chosen between B4 and B5 after story 4.3. You can wait for B5, which depends on step 1. Or you can freeze B4 now:
   `uv run python -m substituterank.evaluation.teacher_report freeze --config configs/b4_eval.yaml --approved-by owner`
   Then set `teacher.*` in `configs/distill.yaml` and the upload list of `configs/jobs/teacher-cache.yaml` to `teacher-b4-deberta-v3-base-full`.
3. **Approve the remaining pod jobs** by setting `approved_by` after reading `runpod launch --job … --dry-run`:
   - `teacher-cache`: about USD 0.56 on an A5000.
   - `student-ce`: USD 3.79 as estimated. The estimate uses CPU seconds/step, so it is far too high for a GPU. It is still under the USD 4 per-run cap.
   - `teacher-b5`: estimated after step 1.
4. **Choose the dense branch of the fused pool.** RRF and the B4 pool use B0 + B1. B3 now beats B1 on validation Recall@100 by +0.052. The B3 index is already local (pulled back from the pod), so moving the pool to B0 + B3 means a B3 and RRF validation run on CPU and rescoring the B4 pool, which is a small pod run. The agent recommends B3, and the A/B/C `decision` fields need your keep or drop as well.
5. **Review the agent decisions D-024 to D-028** in `docs/DECISIONS.md`. Each one is marked "owner review pending".
6. **Kaggle phone verification** (D-023, D-024). Without it, every GPU run goes to RunPod.
7. **Open questions** recorded in the story Notes:
   - O-04, O-06, O-07, O-08 (the agent recommends a CLI-only demo), O-10.
   - OQ-6 and the REQ-63 combination rule (D-027 is provisional).
   - The latency budget L, the retention threshold, and the teacher deadline.
   - The limit of the RRF k grid, and `unjudged_below_margin`.
   - The category source.
   - The frozen pipeline configs for B4–B7.
   - Bootstrap seed 7 vs 13.
   - Whether "preferred" counts as a soft marker.
   - The teacher verdict for routed queries.
   - The B5 validation pool pod.
   - The B-A0 audit, the 20-product serialization check (`data/processed/owner_check_20_products.md`), and the `length_m` count.

## Still running

- Nothing. The S1 reproducibility gate passed (see the update below).

## Not started, by design

- P-F latency. It needs a quiet machine and the student, and it is never measured on a pod.
- Calibration and the cascade sweep. They need the student.
- The final test opening (E02 story 4). It runs once, last, and only with the owner's approval.

## Update, 2026-12-23

The B0 + B3 pool experiment the owner asked for (D-029) is done: see [pool-b3-vs-b1-validation.md](pool-b3-vs-b1-validation.md). The next configuration is the B0 + B3 pool (D-032). The launcher fixes for the problems found along the way are in D-031. The ledger stands at USD 3.75 of 10.

The S1 reproducibility gate passed on 2026-12-23: run `20261222-234347-eval-s1-reproducibility-gate-s13` (B0 byte for byte, B1 within 1e-6, clean tree, 6 h 43 min). Its `evidence_proposal.json` holds 8 rows marked "proposed: awaiting owner approval". None is in the evidence register until the owner approves.

The data-backed tests also pass: `OMP_NUM_THREADS=6 uv run pytest -q -m "(needs_data or slow) and not gpu and not bench" -p no:cacheprovider` gave 26 passed and 11 skipped in 7 h 13 min. Every skip waits on an owner step (B-A0, the B4 or B5 freeze, the S6 report, the final opening). The two tests that rerun the gate also wrote records to `experiments/`. Both passed: B0 in 1490 s, B1 in 23828 s. They had used the full gate's name, so a later lookup would have taken them for the full gate. They are now named `…-gate-b0-s13` and `…-gate-b1-s13`, with `run_id` set to match, and `gate` names partial reruns that way from now on.
