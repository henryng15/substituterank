# challenge fixture

Hand-made CT-16 items for E05 stories 5.2 and 5.3; no real ESCI rows.

- `items.jsonl`: seven reviewed items, one per constraint type. `ch-07` (K-65) is the
  counterfactual of `ch-01` (K-100): same constraint `power_w >= 100`, products that differ
  only in wattage. Candidate `gold_eligible` in file order is `1 1 1 1 1 1 0 0 0 0`
  (the agreement fixture's annotator A).
- `products.json`: K-100 and K-65. Other ids come from `tests/fixtures/constraints/cases.json`
  (K-NOWATT, C-PLAIN) and esci_tiny (P001 … P007).
- `guidelines.md`: a stand-in guidelines file; the real draft is `docs/CHALLENGE_GUIDELINES.md`.
