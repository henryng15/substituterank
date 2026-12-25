# Challenge-set review guidelines (draft v0)

Status: draft written by the agent on 2026-12-22 (D-024). The owner approves or edits it before the
first freeze. The freeze tool copies this file into each frozen version and records its SHA-256 (CT-16),
so editing it after a freeze affects only later versions.

## What you review

The sheet `data/audit/challenge/review.csv` (git-ignored; it holds ESCI product text) has one row per
(item, candidate product, hard constraint):

| Column | Meaning |
|---|---|
| `item_id` | The challenge item. All rows with one `item_id` belong together. |
| `constraint_type` | numeric, categorical, negation, compatibility, compound, unit or missing. |
| `origin` | `esci_source_bucket` (a real validation query) or `template`. |
| `query` | The shopper's query. |
| `constraint_no`, `constraint` | One hard condition read from the query, in canonical units (W, m, GB, L, V). |
| `product_id`, `product_text` | The candidate and its full text (title, bullets, description, brand, color). |
| `state` | **You fill this.** |
| `notes` | Optional free text, for example the phrase that decided the state. |

The sheet is blind: it never shows what the rule extractor or any model decided. Candidate order is
shuffled within each item.

## How to fill `state`

Judge each row from `product_text` alone. Do not open the Amazon page and do not use outside knowledge.

- `satisfied`: the text states a value or fact that meets the condition. A stated 100W meets
  `power_w >= 100 W`; "for iPad Air" meets `compatible_with ipad air`.
- `violated`: the text states a value or fact that breaks the condition. "65W" breaks
  `power_w >= 100 W`; "with ring holder" breaks `has ring: no`.
- `unknown`: the text does not settle it. Nothing about wattage, two conflicting values, or a number
  whose meaning is unclear (for example a dimension that may not be the cable length).
- `reject`: write it in any row of the item to drop the whole item. Reject when the `constraint`
  column misreads the query (wrong attribute, operator, value or unit), when the condition makes no
  sense for the product type, or when the item cannot be judged fairly. Say why in `notes`.

A blank row means "not reviewed yet". An item must be all blank (pending) or fully filled; a partly
filled item stops the freeze.

## Rules per type

- **Numeric and unit:** convert before comparing. 1 TB = 1,000 GB (decimal); 1 ft = 0.3048 m, so
  6.6 ft is 2.01 m; 1 inch = 0.0254 m; 1 kW = 1,000 W. `>=` and `<=` include equality.
- **Length:** count only the length the query means (the cable or cord length). A screen size, box size
  or a bend radius is not evidence; mark `unknown` unless the true length is stated.
- **Categorical (material):** "braided" means the jacket is braided; "nylon braided" counts as braided
  and as nylon. "Not braided" is `violated`.
- **Negation:** `has ring: no` is `satisfied` only when the text says there is no ring (or "without
  ring"); silence is `unknown`; "ring holder" or "ring stand" is `violated`. The same holds for
  kickstand, MagSafe and touchscreen.
- **Compatibility:** `satisfied` when the text names the device or a family that clearly includes it;
  `violated` when it names only other devices or a connector that cannot fit; otherwise `unknown`.
- **Compound:** judge each row on its own; the product is eligible only when no row is `violated`.
- **Missing:** these items exist to test Unknown detection. Do not guess a value the text omits.

## Counterfactual pairs

Two one-candidate items with the same `constraint` may be linked (one is the counterfactual of the
other): their products should differ in the constrained attribute only. Label each item as usual. If
the two products clearly differ in something else that matters for the query, add a note; the link is
dropped automatically when you reject either item.

## Second annotator (O-10)

When O-10 says owner plus a second annotator, run
`uv run python -m substituterank.constraints.challenge sample --n 100`. The second annotator fills
`data/audit/challenge/second-annotator.csv` under these same guidelines without seeing the owner's
sheet. The freeze records Cohen's kappa on `gold_eligible`.

## Freezing

See the freeze commands in `src/substituterank/constraints/freeze.py`. Each version is written once to
`data/challenge_sets/<version>/` and never edited; a correction is a new version (INV-11).
