# metrics_3q: hand-computed expected values

Hand-made fixture for story 2.1 (E02). It holds no ESCI rows. Gains E 1.0, S 0.1, C 0.01, I 0;
discount log2(rank + 1); relevant labels [E, S] unless the key says otherwise. Files:
`judgments.csv` (q1 {A: E, B: S, C: C, D: I}; q2 {E: E, F: I, G: I}; q3 {H: S, J: S, K: I}),
`runs.json` (the five ranked lists), `config.yaml`, and `pd_tiny/` (P-D items, system output,
CT-16 freeze manifest).

Working: q1 ideal DCG = 1 + 0.1/1.584963 + 0.01/2 = 1.068093; q1 `reversed` DCG =
0.01/1.584963 + 0.1/2 + 1/2.321928 = 0.486986; q3 ideal DCG = 0.1 + 0.1/1.584963 = 0.163093.
`ties` q1 orders [B, C, A, D] by (locale, product_id): DCG = 0.1 + 0.01/1.584963 + 1/2 = 0.606309.

`tests/integration/test_metrics_3q_fixture.py` checks every row to six decimals. Key format:
`<run>.<metric>.<q1|q2|q3|mean>`; variants: `reversed_E` uses relevant labels [E],
`reversed_sub` uses substitute gains S 0.5, `reversed_cut2` uses MRR cutoff 2.

| Key | Expected | Hand calculation |
| --- | --- | --- |
| perfect.ndcg@10.q1 | 1.000000 | judged order is ideal |
| perfect.ndcg@10.mean | 1.000000 | |
| reversed.ndcg@10.q1 | 0.455940 | 0.486986 / 1.068093 |
| reversed.ndcg@10.q2 | 0.500000 | (1/log2 4) / 1 |
| reversed.ndcg@10.q3 | 0.693426 | (0.1/1.584963 + 0.1/2) / 0.163093 |
| reversed.ndcg@10.mean | 0.549789 | (0.455940 + 0.5 + 0.693426) / 3 |
| reversed.ndcg@2.q1 | 0.005935 | (0.01/1.584963) / 1.063093 |
| ties.ndcg@10.q1 | 0.567656 | 0.606309 / 1.068093 |
| ties.ndcg@10.mean | 0.855885 | (0.567656 + 1 + 1) / 3 |
| dups.ndcg@10.q1 | 1.000000 | repeat of A dropped |
| empty.ndcg@10.mean | 0.000000 | empty lists score zero |
| perfect.recall@1.mean | 0.666667 | (1/2 + 1 + 1/2) / 3 |
| reversed.recall@1.mean | 0.000000 | |
| reversed.recall@2.mean | 0.166667 | (0 + 0 + 1/2) / 3 |
| ties.recall@2.mean | 0.833333 | (1/2 + 1 + 1) / 3 |
| reversed.recall@10.mean | 1.000000 | |
| perfect.mrr.mean | 1.000000 | |
| reversed.mrr.mean | 0.388889 | (1/3 + 1/3 + 1/2) / 3 |
| ties.mrr.mean | 1.000000 | |
| reversed_cut2.mrr.mean | 0.166667 | (0 + 0 + 1/2) / 3 |
| reversed_E.mrr.mean | 0.291667 | (1/4 + 1/3) / 2, q3 has no E |
| reversed.map.q1 | 0.416667 | (1/3 + 2/4) / 2 |
| reversed.map.q2 | 0.333333 | 1/3 |
| reversed.map.q3 | 0.583333 | (1/2 + 2/3) / 2 |
| reversed.map.mean | 0.444444 | |
| perfect.map.mean | 1.000000 | |
| ties.map.mean | 0.944444 | ((1 + 2/3) / 2 + 1 + 1) / 3 |
| perfect.substitute_precision@2.mean | 0.500000 | (1/2 + 0 + 2/2) / 3 |
| reversed.substitute_precision@2.mean | 0.166667 | (0 + 0 + 1/2) / 3 |
| perfect.substitute_recall@2.mean | 1.000000 | q1 and q3 only |
| reversed.substitute_recall@2.mean | 0.250000 | (0 + 1/2) / 2 |
| reversed_sub.ndcg_substitute_weighted@10.q1 | 0.520261 | 0.686986 / 1.320465 |
| reversed_sub.ndcg_substitute_weighted@10.mean | 0.571229 | (0.520261 + 0.5 + 0.693426) / 3 |
| classification.f1.E | 0.800000 | P 1, R 2/3 |
| classification.f1.S | 0.666667 | P 1/2, R 1 |
| classification.f1.C | 0.000000 | nothing predicted C |
| classification.f1.I | 0.666667 | P 1/2, R 1 |
| classification.macro_f1 | 0.533333 | 2.133333 / 4 |
| classification.micro_f1 | 0.666667 | 4 of 6 correct |
| task3.f1.S | 0.666667 | |
| task3.f1.not_S | 0.888889 | P 1, R 4/5 |
| task3.macro_f1 | 0.777778 | |
| task3.micro_f1 | 0.833333 | 5 of 6 correct |
| pd.violation_rate | 0.333333 | 2 / 6 |
| pd.false_eligibility_rate | 0.200000 | 1 / 5 |
| pd.unknown_detection_rate | 0.500000 | 1 / 2 |
| calibration.ece | 0.350000 | 0.5 x 0.35 + 0.5 x 0.35 |
| bootstrap.delta_perfect_reversed | 0.450211 | (0.544060 + 0.5 + 0.306574) / 3 |
</content>
</invoke>
