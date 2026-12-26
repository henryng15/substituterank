# B6-rules second check: protocol, fixed before the product-side fix

Fixed on 2026-12-26 UTC, before any product-extractor change.

## Pool

[7,277 query IDs](s6-b6-rules-v2-pool-ids.txt), SHA-256
`205f7285bd2c90ca1838b802a14645afbca41572a8a1e9492031ce24a3920224`: all validation queries without the 30 queries of
the first check, the 150 of the [held-out check](s6-b6-rules-heldout-result.md) and the query texts of challenge v1.
No rule change is developed or debugged on these queries.

Already seen on the pool: aggregate metrics and parse counts of full-validation replays. No label and no
product list of a pool query was read for development.

## Measurement

1. Freeze the rules and the attribute store (commit, store hash).
2. Replay B4 and B6-rules (policy `filter`, `unknown_policy: keep`, as configured in D-047; no setting is chosen from
   these results).
3. Label every product that differs between the two top 10 lists of a pool query. A query with equal lists
   contributes a difference of exactly 0, so this covers the whole pool.
4. Primary: violations per top 10, B6-rules minus B4, paired bootstrap 95% CI over all pool queries. Guard: mean
   nDCG@10 falls by no more than 0.005. Success needs the whole interval below 0 and the guard met.

## Labels

Two separate LLM sessions that have not read the rule code, blind to the system, using the
[held-out guideline](s6-b6-rules-heldout-guideline.md) (title, brand, color, first bullet). Results are reported
for each labeller. Without owner review the result is **preliminary**.
