# B6-rules second check after the unit-reading fix (2026-12-26 UTC, preliminary, negative)

Run under the [protocol](s6-b6-rules-v2-protocol.md) fixed before the fix. No test split was read, no model loaded.

**Verdict: the success criterion was not met.** No reduction in violations is shown. On the queries whose top 10
changed, the rules removed 14 violating products and added 11; 5 queries got worse and 3 better.
**Preliminary:** LLM labels only, not reviewed by the owner.

## What was run

| Item | Value |
|---|---|
| Code | `98c4e1d` (reads inch marks, fractions, thousands separators, numbers sharing a unit) |
| Attribute store | `rules-v1.parquet`, SHA-256 `c17f6f30013fd881fc35f9f18d167dfc80bbd0f7b323723e73e171f12aa843de`, run `20261226-063126-constraints-attribute-store-s13` (9 min, 9.7 GB peak, 4,432,796 rows; `rules-v0` kept) |
| Replay | `20261226-064122-eval-b6-rules-validation-filter-s13` (filter, Unknown keeps its place) |
| Labels | [60 pairs](s6-b6-rules-v2-labels.jsonl), SHA-256 `5457c0cdf58174cdc58fee8e8bb95b7977cadd87e7cb94e134e41e7e35e75f3e` |

## Results on the 7,277 pool queries

| | B4 | B6-rules |
|---|---|---|
| nDCG@10 | 0.43838 | 0.43829 |
| Suitable@10 (judged by the rules, not independent) | 0.37667 | 0.37675 |

| Against B4 | |
|---|---|
| Queries with a parsed constraint / changed top 10 | 108 / 18 |
| Products removed from / added to the top 10 | 30 / 30 |
| Removed / added products that ESCI labels Exact | 8 / 6 |
| Violating products removed / added (both labellers) | 14 / 11 |
| Change in violations per top 10, all pool queries (95% CI) | −0.00041 (−0.00247 to +0.00096) |
| Change in violations per changed query | −0.17 |
| Change in nDCG@10 (95% CI) | −0.00010 (−0.00028 to +0.00003), guard met |

## Labels

Two separate sonnet-model sessions read only the guideline and the sheet. They agreed on 60 of 60. Both are the same
model, so this is **not** evidence that the labels are correct; treat them as one opinion.

## Why it failed (looked at after scoring, so these are hypotheses, not results)

- A rule can drop a violating product, but the product that moves up is often one the rules cannot judge (Unknown), and
  several of those violate the query.
- One extracted length often measures something else (pile height, tire width). The 0.5–2× guard applies only to exact
  lengths, not to minimums.
- `5'X5'` rugs were removed as violating because feet marks were not read (fixed afterwards, not re-measured).

## Limits

- The changed queries of this pool have now been read. A further fix needs a new sample; validation has few unused
  queries whose list would change, so a future check may need queries from another source.
- Coverage is small: the rules change 0.25% of queries. Even a perfect version cannot move the system-level metrics much.
- Not comparable with the first held-out check: a different sample and attribute store.
