# B5 result: constraint head on clean labels (2026-12-27 UTC)

Evidence label: **MEASURED** (validation, gold pairs, challenge v1). One seed (13). No test split was opened.
Plan: [B5 clean-label plan](../plans/B5_CLEAN_LABEL_PLAN.md). Decision rows: D-052 (labels), D-053 (this result).

## Short answer

- Adding Head 2 to B4 leaves ranking and ESCI classification unchanged on validation: both paired CIs include 0.
- λ₁ = 0.3 is selected (validation P-A nDCG@10 0.8064 against 0.8052 for λ₁ = 1.0).
- On the 1,200 validation gold pairs, Head 2 beats the rules (which parse none of the 120 gold queries and so let
  every product through): accuracy 0.788 vs 0.717, Macro-F1 0.500 vs 0.278, false eligibility 4.8% vs 15.0%.
  Head 2 never predicts Unknown.
- On the frozen challenge set v1 (P-D), Head 2 lowers false eligibility from 35.8% to 3.3% (Δ −0.325, CI −0.363 to
  −0.290), but only by marking 86% of candidates Violated: it excludes 649 of the 827 gold-eligible candidates.
  **OKR-5 is not met as a usable filter.** Threshold-free AUC for Violated is 0.739.

## Runs

| Run | What | Hardware | Commit |
|---|---|---|---|
| `20261226-225634-reranker-teacher-esci-rank-constraint-full-b5-full-l1-0-3-s13` | B5 λ₁ 0.3 full, 11,748 steps, bf16, 2.35 s/step | Kaggle T4, session 10.3 h | `2477cae`, clean |
| `20261226-225626-reranker-teacher-esci-rank-constraint-full-b5-full-l1-1-0-s13` | B5 λ₁ 1.0 full, same settings | Kaggle T4, session 11.0 h | `2477cae`, clean |
| `20261227-094923-eval-head2-gold-s13` | Head 2 (λ₁ 0.3) on the gold pairs | laptop CPU, 5.5 min | `a32feec` |
| `20261227-100419-eval-head2-gold-s13` | Head 2 (λ₁ 1.0) on the gold pairs | laptop CPU | `a32feec` |
| `20261227-100607-eval-pd-head2-challenge-v1-s13` | P-D, Head 2 (λ₁ 0.3) on challenge v1 | laptop CPU | `a32feec`, dirty (the new scripts below) |

Paired CIs: [`s6-b5/paired_ci.py`](s6-b5/paired_ci.py) → [`s6-b5/paired_ci.json`](s6-b5/paired_ci.json)
(1,000 whole-query resamples, seed 7 from `configs/evaluation.yaml`). B4 is the frozen full run
`20261222-151619-reranker-teacher-esci-rank-full-full-s13`, read from its RunPod pull folder; its numbers match the B4
validation report exactly (nDCG@10 0.806327, Macro-F1 0.588545). P-D: [`s6-b5/pd_head2.py`](s6-b5/pd_head2.py).
GPU: about 21.3 Kaggle T4 hours, USD 0.

## Validation: B5 against B4

| System | P-A nDCG@10 (2,086 queries) | Δ vs B4 (95% CI) | P-C Macro-F1 (7,464 queries) | Δ vs B4 (95% CI) |
|---|---|---|---|---|
| B4 | 0.8063 | | 0.5885 | |
| B5 λ₁ 0.3 | 0.8064 | +0.0000 (−0.0028 to +0.0027) | 0.5882 | −0.0004 (−0.0035 to +0.0027) |
| B5 λ₁ 1.0 | 0.8052 | −0.0011 (−0.0037 to +0.0017) | 0.5874 | −0.0011 (−0.0038 to +0.0016) |

Both runs kept improving to the last checkpoint (λ₁ 0.3: nDCG@10 0.7935 at step 2,000 → 0.8064 at 11,748), so the
selected checkpoint is the last one.

## Head 2 on the validation gold pairs

1,200 pairs, 120 validation queries, top 10 of B4's P-B list; labels from two LLM labellers plus owner decisions on
every disagreement (D-052). No gold query is in challenge v1. Rule baseline: the rules parse 0 of the 120 queries,
so their output equals "satisfied" for every pair.

| | Rules | Head 2 λ₁ 0.3 | Head 2 λ₁ 1.0 |
|---|---|---|---|
| Accuracy | 0.717 | **0.788** | 0.783 |
| Macro-F1 | 0.278 | **0.500** | 0.490 |
| Violated recall / precision | 0 / – | 0.756 / 0.482 | 0.694 / 0.470 |
| Unknown recall | 0 | 0 | 0 |
| False eligibility (gold Violated among products let through) | 180/1,200 = 15.0% | 44/918 = 4.8% | 55/920 = 6.0% |

## P-D on challenge v1 (second read, owner-approved 2026-12-27)

Filter policy: a candidate is eligible unless Head 2's arg-max is Violated. The unconstrained systems keep all 1,288.

| | Unconstrained (every S6 system) | B5 Head 2 |
|---|---|---|
| Eligible | 1,288 | 184 |
| False eligible | 461 (35.8%) | 6 (3.3%) |
| Excluded but gold-eligible | 0 | 649 of 827 |
| Unknown detected | 0 / 225 | 0 / 225 |
| Pair-state accuracy | – | 0.485 |

Δ false eligibility −0.325 (95% CI −0.363 to −0.290, whole-item bootstrap over 650 items). AUC of P(violated) is
0.739 overall, 0.734 on the 1,237 template candidates and 0.861 on the 51 candidates from real queries. The likely
cause of the over-exclusion is distribution shift: 96% of v1 candidates come from synthetic template queries, and 57%
of the labelled training pairs are Violated. The threshold was not tuned on v1, because that would tune on a frozen
test slice. v1 also keeps only rule-parsable queries, so this reading covers rule-parsable constraints only.

## Demo gate re-check and clean clone (2026-12-27)

- **Clean clone** of `a32feec` into an empty folder, `uv sync`, frozen `data/processed/`, `indexes/` and `models/`
  linked in: `demo_gate check` passes; the frozen B8 API was healthy after about 30 s at 12.9 GB RSS, returned 10
  results for Q1 in 1.69 s cold and 1.51–1.53 s warm, and returned HTTP 422 for an empty query. The default CPU test selection in the clone: 875 passed, 6 failed, all six from the test setup (symlinked artifact folders stop `git check-ignore`; the transcript file sat at the clone root). The docs link gate failed first on links to git-ignored run outputs and now skips git-ignored targets. Transcript:
  [`docs/environment/s6-clean-clone-transcript.txt`](../environment/s6-clean-clone-transcript.txt).
- **Constraint states in the API**: `configs/serving_constraints.yaml` serves the frozen B8 pipeline plus the rule
  stages over `rules-v2` (`configs/cascade.constraints.yaml`, demote). The attribute rows are now read per request
  for the candidates (`constraints.load: per_request`), so the server fits: 12.4 GB RSS, warm 1.8–2.3 s.
  - Step 3 (Unknown): met. Q1 shows Unknown states (for example AGVEE "100W … 10ft Braided", which the rule
    extractor does not read), never Satisfied.
  - Step 2 (negation): partial. "phone case without ring" parses to `feature:ring = False`, but the ring-holder case
    (B088PD55HR) shows Unknown because the product rules extract no ring feature. Head 2 offline marks it Violated
    (and the ring stand B07CQZ2QMF; one false positive, B097V9DG43). Head 2 is not served: D-027 keeps it from
    changing states, and it would add a DeBERTa-base pass to every query.

## Limitations

- One seed. The CIs cover query or item sampling only.
- Only 1,890 of the 3,954 labelled pairs fall in the small_version train split, so Head 2 learns from few labels;
  only 356 labels are Unknown, which matches Head 2 never predicting Unknown.
- Gold labels come from two LLM labellers and one owner review of disagreements; no second human.
- The resolved B5 configs carry `compute.platform: local` and the B4 `approved_by` text, inherited from the B4
  config; the runs ran on Kaggle (the record's hardware block says Tesla T4). The model manifest says
  `precision: fp32` while training ran bf16 autocast (`compute.precision: bf16` in the resolved config).
- Not done, recorded as limits: B6 (B5 + constraint stages) on validation P-B and Suitable@10 (needs a GPU pass over
  746,400 pool pairs); an independent v2 challenge set (E1–E4, 10–15 h of annotation and a second annotator); a
  neural attribute extractor; B5 on test (a second opening).
