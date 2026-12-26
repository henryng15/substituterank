# Data card: Amazon ESCI (US)

- Source: https://github.com/amazon-science/esci-data at revision `7916cdf6ab75a462e77f20ab40428a10923998d5`
- License: Apache-2.0
- Split manifest: `5e7a0c4ed778580ea839479c100a4178da53774a996cc1affe62d904cfe3f8a0`

## Files (CT-01)

| File | SHA-256 | Rows |
| --- | --- | --- |
| shopping_queries_dataset_examples.parquet | `4a735b693b4a424a6fc67f5be6e4c811495c488bbf66d02a602d308b2744263a` | 2621288 |
| shopping_queries_dataset_products.parquet | `25124442d064d64b26f74082d6fa09438d679efc0c183cf28d19064a2b65a265` | 1814924 |
| shopping_queries_dataset_sources.csv | `a5fed8ecc016443de40bf3c63098f0e3f23bbe4daa4236f1c38b8c3184778c50` | 130652 |

## US counts and splits (CT-04)

| Split | Definition | Queries | Pairs | E/S/C/I | Frozen |
| --- | --- | --- | --- | --- | --- |
| train | official-train queries minus validation | 67177 | 1248326 | 869065/246164/26028/107069 | false |
| validation | about 10% of official-train queries, grouped by query, near-duplicates kept together | 7464 | 139674 | 97032/27502/2995/12145 | false |
| test_official | official `split == test`, US; frozen | 22458 | 425762 | 277348/95054/10922/42438 | true |
| test_unseen_product | test queries whose products never appear in a training query's candidates; frozen | 1778 | 28752 | 20318/5497/525/2412 | true |
| challenge | pointer to the CT-16 freeze manifest; frozen |  |  |  | true |

## Challenge set (CT-16)

- Version v1, 650 items, freeze sha256 `9c443eac8bef1be7f6bddf926c02880e8c96629c8b8fc16288014259ddae934f`, guidelines sha256 `1266b6e1a9771bb1587d877c2542668fd4160ea31e2e2facaf8664e2f3e7de2b`

## Label limitations

- unjudged is not irrelevant: ESCI judges a candidate list per query, so retrieval recall is a lower bound
- no price field: the product table has no price, so price constraints cannot be verified
