# S6 final results: the frozen opening (D-044)

The frozen test splits were opened once, on 2026-12-25 UTC. This was done under the freeze record
`experiments/20261225-062712-eval-final-freeze-s13/freeze.json`, whose `config_sha256` is
`0fdc3718f670de8624eaa5a38075db3c99dfc0a4c93052d70317caa947838655`. The split manifest is `5e7a0c4e…`, the seed is
13, and the challenge set is v1 (sha `9c443eac…`, 650 items).

Test numbers choose nothing (INV-2). Every number below comes from a run record. The full tables, with a link to the
run record and raw file for each of their 130 numbers, are in
[`experiments/20261225-215303-eval-final-tables-s13/final-tables.md`](../../experiments/20261225-215303-eval-final-tables-s13/final-tables.md)
(D-045; [provenance](../../experiments/20261225-215303-eval-final-tables-s13/PROVENANCE.md)).
Label: **MEASURED** (synthetic benchmark on a public dataset; personal lab; not production).

The generated evidence proposal remains pending owner approval. Its `hardware` and `command` fields describe the
report run; `evaluated_in` identifies the source session, device, and hardware for each available opening input.
Comparisons retain all of their raw input paths. Four validation RRF-k entries have no hardware in their source run
record, so their hardware remains unknown. This does not establish `VERIFIED` for any claim.

## How it ran

The opening ran as five free Kaggle batch sessions, planned in D-043 and timed in
[s6-opening-timing.md](s6-opening-timing.md). All five ran code from git commit `2761767`. Each session ended
`partial`. A local run then merged the five sessions with `--resume` and wrote the reports. It evaluated nothing and
loaded no model.

| Session | Run record | Systems · protocols | Hardware | Wall time (UTC) |
|---|---|---|---|---|
| g2 | `20261225-075857-eval-final-opening-s13` | B7, B8 · all | Tesla T4, `--device cuda` | 07:58–15:25 (7 h 27 m) |
| c1 | `20261225-075930-eval-final-opening-s13` | B0, B1, B2 · all | Kaggle CPU (4 vCPU) | 07:59–11:10 (3 h 11 m) |
| g1 | `20261225-075931-eval-final-opening-s13` | B4 · P-B | Tesla T4, `--device cuda` | 07:59–16:25 (8 h 26 m) |
| c2 | `20261225-075944-eval-final-opening-s13` | ExpB, B3 · all | Kaggle CPU (4 vCPU) | 07:59–12:03 (4 h 03 m) |
| g3 | `20261225-153401-eval-final-opening-s13` | B4 · P-A, P-C, P-D, P-E | Tesla T4, `--device cuda` | 15:34–19:04 (3 h 30 m) |
| merge | `20261225-191229-eval-final-opening-s13` | all 8 resumed, 0 evaluated | local Core Ultra 7 255H | 19:12–19:19 (6 m 51 s, peak RSS 3.6 GB) |
| tables | `20261225-191947-eval-final-tables-s13` | `final_eval tables`, kept, superseded by D-045 | local | 19:19 |
| tables | `20261225-215303-eval-final-tables-s13` | `final_eval tables`, same values, fuller evidence rows | local | 21:53 |

Totals:

- **Time:** about 19.4 GPU hours and 7.2 CPU hours, 11.4 h end to end.
- **Cost:** USD 0, so the ledger stays at USD 3.93.
- **Where each result was produced:** each system's `per_query/<system>/DONE.json` names the run, device and hardware
  that produced each protocol (`evaluated_in`). The `hardware` block in the merged reports describes the local machine
  that built the reports, not the sessions.

**Guard ledger.** `experiments/frozen-openings.jsonl` holds 18 lines, all under the one frozen hash:

- **Sessions:** each session started from an empty ledger, so all five wrote first-opening lines (`repeat: false`).
- **Merge, test splits:** the merge run marked both test splits `repeat: true`.
- **Merge, challenge split:** the guard never marks the challenge split as a repeat.

## Ranking: nDCG@10

The scored query counts differ by protocol:

- **P-A:** 8,956 test_official queries. The US small-version test queries, the official Task 1 size. The other test
  queries have no small-version list, so they get no score.
- **P-B:** 22,458 queries.
- **P-E:** 1,778 test_unseen_product queries.

The confidence intervals are paired bootstrap 95% intervals against the row named.

| System | P-A | P-B (full catalog) | P-E (unseen products) | Recall@100 (P-B) |
|---|---|---|---|---|
| B0 BM25 | 0.7021 | 0.3159 | 0.7404 | 0.4650 |
| B1 BGE-small pretrained | 0.7329 | 0.3302 | 0.7562 | 0.5035 |
| B2 BGE-small fine-tuned | 0.7358 | 0.3499 | 0.7675 | 0.5380 |
| ExpB (hard negatives, round 1) | 0.7445 | 0.3520 | 0.7720 | 0.5356 |
| B3 (experiment C round 3 hard negatives, dense only; D-026: the constraint filter touches ~0.65% of mined negatives) | 0.7445 | 0.3677 | 0.7738 | 0.5531 |
| B4 multi-task DeBERTa teacher (reranks the B0 + B3 RRF pool, rerank_k 50) | **0.8137** | **0.4267** | **0.8310** | 0.5650 |
| B7 MiniLM student | 0.7675 | 0.4048 | 0.7820 | 0.5650 |
| B8 cascade, `student_only` (D-037) | 0.7681 | 0.4049 | 0.7832 | 0.5650 |

**Key paired differences:**

- **B4 over B3:** P-A +0.0691 [0.0656, 0.0726], P-B +0.0590 [0.0562, 0.0615], P-E +0.0572 [0.0433, 0.0702].
- **B3 over B2:** P-A +0.0087 [0.0075, 0.0101], P-B +0.0177 [0.0166, 0.0188], P-E +0.0064 [0.0004, 0.0124].
- **B2 over B1:** P-A +0.0029 [0.0002, 0.0054], P-B +0.0197 [0.0175, 0.0221].
- **B7 over B1:** P-A +0.0346 [0.0307, 0.0379], P-B +0.0746 [0.0720, 0.0771].
- **Student against teacher:** B7 keeps 94.3% of B4's P-A nDCG@10 and 94.9% of its P-B nDCG@10.

## Classification (P-C, 425,762 large-version pairs)

| System | Macro-F1 (4 class) | Micro-F1 | Task 3 Macro-F1 | Task 3 Micro-F1 |
|---|---|---|---|---|
| B4 | 0.5877 | 0.7255 | 0.7175 | 0.7900 |
| B7 / B8 | 0.4367 | 0.6758 | 0.6724 | 0.7490 |

Amazon's published baselines on its own split are 0.23 / 0.62 for Task 2 and 0.44 / 0.76 for Task 3. They are a
reference only, not a comparison on the same split.

Calibration on test_official, 10 bins:

- **B4 teacher:** ECE 0.0141.
- **B8 student:** ECE 0.0544, at the temperature T = 1.125 chosen on validation.

## Negative and null results (kept)

- **P-D challenge set (v1): every system scores the same.** Each of the 8 systems has 461 false-eligible results out
  of 1,288, a false-eligibility rate of 0.3579, and an unknown-detection rate of 0.0. No served system has a
  constraint layer, because B6 and B6-rules are deferred (D-038). So P-D measures the challenge set, not the rankers.
  SR-T4's "reduced the false-eligibility rate" has no evidence.
- **Suitable@10 is null for every system** (`missing_constraint_states`), for the same reason. The OKR-7 table has no
  constrained row.
- **The reranker lowers substitute precision.** substitute_precision@10 on P-B is 0.0408 for B3, 0.0374 for B4 and
  0.0379 for B7. B4 raises nDCG@10 but ranks fewer Substitute-labelled items in the top 10 than its own retrieval
  stage does. Substitute recall@10 follows the same pattern (B3 0.0894, B4 0.0817).
- **B8 ≈ B7.** The `student_only` cascade adds +0.0006 on P-A [0.0001, 0.0011]. On P-B (+0.0001 [−0.0002, 0.0004])
  and P-E (+0.0012 [−0.0011, 0.0038]) the interval includes zero. Its P-C numbers are identical to B7's.
- **Some gains are not clear on unseen products.** B1 over B0 on P-E is +0.0158 [−0.0007, 0.0319]. ExpB and B3 tie on
  P-A at 0.7445.
- **Some rows have no run.** B5, B6, B6-rules and B-A0 are DEFERRED (D-038). The ablation steps B4→B5, B5→B6 and
  B6→B7 stay `missing`, and so do the sensitivity rows λ₁, λ₂, α, T, cascade threshold and rerank K.
- **RRF k does not matter on validation.** k = 10, 30, 60 and 100 all give 0.5774 (validation record
  `20261222-212452`).

## Limitations

- **One opening.** There is one run per system and no seed variance on test (INV-3).
- **Mixed devices.** The rerankers ran on a GPU and B0–B3 ran on CPU. GPU and CPU scores can differ in the last float
  digits. The latency claims (P-F) come from the earlier local benchmarks, not from these sessions.
- **Lower bound.** P-B recall is a lower bound, because unjudged catalog items count as non-relevant.
- **Not comparable.** The Amazon baselines are on a different split.
- **US only.** The project covers the English (US) locale only (D-004).
