# Does B6-rules reduce constraint violations on validation? No.

2026-12-26 UTC. Validation only; no test split or challenge set read; no paid compute. Label: **MEASURED** for the
replay counts, **exploratory** for the violation rates, which rest on one LLM labeller.

## Why the rules cannot judge themselves

With the rule evaluator as judge, B4 shows 45 violated results in 3,800 top-10 slots (380 parsed queries) and
B6-rules `filter` shows 0. That zero follows from how `filter` works and is not evidence.

## Blind check

1. B6-rules changes the top 10 of 121 of the 380 parsed queries: 695 products removed, 695 added.
2. 30 of those queries were sampled (seed 13), with up to 3 removed and 3 added products each: 84 and 84.
3. Claude, the assistant working on this project, labelled each product from its title, brand, color and first
   bullet text against the size, capacity, power, voltage, material, color and compatibility stated in the query.
   Brand and product type were ignored. A number without "at least" or "under" was read as the size asked for.
   Removed and added products were mixed and the group was hidden. The labeller had seen the aggregate counts.

| Group | Satisfied | Violated | Unknown |
|---|---|---|---|
| Removed from the top 10 (84) | 62 | 14 (17%) | 8 |
| Added to the top 10 (84) | 37 | 35 (42%) | 12 |

Violation share, added minus removed: **+0.25, 95% CI 0.08 to 0.42** (bootstrap over queries). Scaled to all 695
swaps this is about +0.046 of the top-10 slots of parsed queries. **B6-rules adds violations.**

Labels: [labels.jsonl](s6-b6-rules-validation-check/labels.jsonl). Replay runs: `20261226-013933` (filter),
`20261226-014010` (demote).

## Causes found

1. **A bare number is parsed as a minimum** (`>=`). "38mm band", "5 inch numbers" or "4inch speakers" accept any
   larger product. 32 of the 35 violating additions were marked `satisfied` by the rules.
2. **Junk `feature:` constraints**, such as `feature:a`, `feature:the` or `feature:frontiers`, are read from ordinary
   query words.
3. **Unknown is demoted below every satisfied result**, including ones from deep in the list. Product extraction
   often finds no value, so good products drop out: 71 of the 84 removed products were `unknown` to the rules, and
   61 of those satisfy the query.

## Limits

- One LLM labeller, no human, 168 products from 30 queries. The reading of a bare number as exact is a judgement.
- It compares only the products that changed, so it gives no absolute violation rate.
- Fixing these rules and re-checking on the same queries would be tuning on the check. A fix needs a new sample
  ([plan](../plans/CONSTRAINT_EVALUATION_PLAN.md), E1–E3).
