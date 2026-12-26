# B6-rules fix: held-out check on validation (2026-12-26 UTC, inconclusive)

The owner approved a conservative rule change (D-047). The rules were developed on the sample of the
[first check](s6-b6-rules-validation-check.md) and then run once on 150 queries reserved before any rule changed
([sample and guideline](s6-b6-rules-heldout-guideline.md), [IDs](s6-b6-rules-heldout-ids.txt)). No test split was read
and no model was loaded.

**Verdict: the success criterion was not met.** The interval for the change in violations reaches 0. The new rules
added no violation in this sample, but they changed only 3 of 150 queries, too few to conclude anything.

## Runs

| Rules | Run | Commit | Violation policy |
|---|---|---|---|
| Old | `20261226-013933-eval-b6-rules-validation-filter-s13` | before D-047 | filter; Unknown below Satisfied |
| New | `20261226-031727-eval-b6-rules-validation-filter-s13` | `eb9e284`, clean tree | filter; Unknown keeps its place |

Command: `python -m substituterank.evaluation.b6_report run --config configs/b6_rules.yaml --split validation --policy filter`
(seed 13, laptop CPU, replay of the stored B4 P-B top 100). The `extractor_version` in the run record is that of the
product attribute store (`rules-v0`, unchanged). The query rules (`rules-v1`) are identified by the commit.

## Labels

Every product that differs between the B4 top 10 and a B6-rules top 10 on the 150 queries (135 pairs), shuffled, with
the system hidden: [labels](s6-b6-rules-heldout-labels.jsonl), SHA-256
`130cf514c248b9597cef6ae3e3b4d9528086a7e568b066d82790e2e9d728f7c2`.

- Labeller A: Claude, which had read the rule code. Labeller B: a separate Claude session that had not.
- Agreement 130/135 (0.963), Cohen's κ 0.927. All 5 disagreements are A = violated, B = unknown.
- **These are LLM labels. The owner has not decided the disagreements or audited the agreed labels**, which the plan
  asked for.

## Results on the 150 held-out queries

| | B4 | B6-rules old | B6-rules new |
|---|---|---|---|
| nDCG@10 | 0.4518 | 0.4436 | 0.4503 |
| Suitable@10 (judged by the rules, not independent) | 0.4033 | 0.3953 | 0.4033 |

| Against B4 | Old | New |
|---|---|---|
| Queries with a parsed constraint | 27 | 16 |
| Queries with a changed top 10 | 10 | 3 |
| Products removed from / added to the top 10 | 63 / 63 | 7 / 7 |
| Removed products that ESCI labels Exact | 21 | 3 |
| Violating products removed / added, labeller A | 14 / 17 | 4 / 0 |
| Violating products removed / added, labeller B | 11 / 15 | 4 / 0 |
| Change in violations per top 10, A (95% CI) | +0.020 (−0.033 to +0.080) | −0.027 (−0.080 to 0.000) |
| Change in violations per top 10, B (95% CI) | +0.027 (−0.027 to +0.087) | −0.027 (−0.080 to 0.000) |
| Change in nDCG@10 (95% CI) | −0.0081 (−0.0165 to −0.0006) | −0.0015 (−0.0043 to 0.000) |

Paired bootstrap over queries, 10,000 resamples, seed 13. Counting a violation when both or either labeller says so
gives the same intervals as B or A.

- Success needed the whole violation interval below 0: **not met**. The nDCG@10 guard (a fall of at most 0.005) is met.
- Much of the difference from the old rules comes from the new rules acting on fewer queries.
- The two changes (parsing and keeping Unknown in place) were not separated.

## Full validation (7,464 queries, no blind labels)

| | B4 | Old | New |
|---|---|---|---|
| nDCG@10 | 0.4387 | 0.4359 | 0.4386 |
| Queries with a parsed constraint | | 380 | 149 |
| Queries with a changed top 10 | | 121 | 34 |

The new run reports Suitable@10 +0.00015 over B4 (95% CI 0.00005 to 0.00024). The same rules judge Suitable@10 and
reorder the list, and the set includes the development queries, so this is not evidence of fewer violations.

## Limits and open points

- The held-out set is now spent. It cannot judge a further fix.
- Validation only, US English, product text only (title, brand, color, first bullet). Two LLM labellers share biases.
- The product-side extractor still misreads some values (for example `1.5"` is not recognised). Fixing it needs the
  attribute store rebuilt.
- Keeping Unknown in place departs from INV-14. It is a trial setting in `configs/b6_rules.yaml` only.
- B6-rules stays DEFERRED. No claim of fewer constraint violations is supported.
