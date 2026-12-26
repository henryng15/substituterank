# Held-out check of the B6-rules fix: sample and labelling guideline

Fixed on 2026-12-25 EST, before any rule was changed.

## Sample

[150 query IDs](s6-b6-rules-heldout-ids.txt), SHA-256
`bc6e51430e9ef64ca6f1f2f191dc26df21a30da48ac37e4550de40656e96782e`.

- Pool: validation queries without the 30 queries of the first check and without any query text of challenge v1,
  shuffled with seed 13 (7,427 queries).
- Claude read the query text only, in that order, and took those that state a hard requirement: a size, quantity or
  measurement, a color, a material, a negation, or a named device to fit. Brand, gender, age group and style did not
  count. The rule parser was not used. The screener had read the rule code.
- Known overlap: aggregate output over all parsed validation queries (operators and feature names) had been seen.

## Labels

For one query and one product, from the title, brand, color and first bullet text only:

- **violated**: the text states a value or property that contradicts a requirement of the query.
- **satisfied**: the text supports every requirement.
- **unknown**: otherwise.

A number without "at least", "under" or similar is the value asked for. A product offered in several values satisfies
if one of them is the value asked for. Brand and product type are not requirements. A query whose words only look like a
requirement (a title, a name) gets **satisfied** for every product.
