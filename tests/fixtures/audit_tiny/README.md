# audit_tiny

Hand-made pooled-audit fixture (E02 story 3, E02-REQ-95 … REQ-101). No real ESCI data.

- `validation_ids.txt`: 60 validation query IDs `v00` … `v59`; `queries.csv` adds their text and test query `5`.
- `judged.csv`: the US judgments of `v00` (P-B reads every US judgment): J01 E, J02 I, J03 S.
- `B0.jsonl`, `B1.jsonl`: CT-12 P-B lines for `v00`. B0's top 10 holds J01, J02 and the unjudged U01 … U08
  (U15 and U16 sit below rank 10); B1's top 10 holds J01 and the unjudged U01, U02, U03, U09 … U14.
  Three unjudged products are shared (U01, U02, U03), so the pool holds 8 + 9 − 3 = 14 products.
- `products.csv`: one CT-05 text per product.
