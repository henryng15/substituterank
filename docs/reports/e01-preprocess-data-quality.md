# E01 story 1.2: processed US tables and data quality

**MEASURED on 2026-12-22.** Run `20261222-050934-data-preprocess-s13` ([run record](../../experiments/20261222-050934-data-preprocess-s13/run.json)), seed 13,
config `configs/data.yaml` (`conflict_rule: majority`, serialization `v1`), raw snapshot of
[the S0 note](../environment/s0-feasibility.md) (esci-data `7916cdf`). Hardware: the S0 machine (WSL2, 16 CPUs, no GPU).
Wall time 148 s, peak RSS 10.4 GiB.

```bash
uv run python -m substituterank.data_processing.preprocess --config configs/data.yaml
uv run pytest -m "data and needs_data"
```

## Outputs (`data/processed/`, git-ignored)

| File | Contract | Size |
| --- | --- | --- |
| `examples.parquet` | CT-02, 1,818,825 US rows with `source` | 27 MB |
| `products.parquet` | CT-03, 1,215,854 US products, HTML-normalized | 736 MB |
| `candidate_groups.parquet` | one group per query, 97,345 groups | 17 MB |
| `products_serialized_v1.parquet` | CT-05 text, `serialization_version` v1 | 703 MB |

`catalog_sha256` = `1431e3c88a35bc9965254117005036f866ade09d9716b169dc9e0b9270f5fd71` (sorted (locale, id) keys + `v1`).

## Data quality

| Check | Result |
| --- | --- |
| Non-US rows, labels outside E/S/C/I, examples without a product | 0, 0, 0 (contract passed) |
| Exact duplicate rows removed | 0 |
| Conflicting (query, product) pairs | 0 (the conflict rule changes nothing on real ESCI) |
| Digits or negation words lost by normalization, 5 text fields × 1,215,854 products | 0 |
| Missing (null or empty after normalization) of 1,215,854 products | title 0; description 569,902 (46.9 %); bullet points 178,776 (14.7 %); brand 72,335 (5.9 %); color 406,104 (33.4 %) |

| Labels after processing | E | S | C | I |
| --- | --- | --- | --- | --- |
| large (1,818,825) | 1,247,558 | 369,313 | 40,049 | 161,905 |
| reduced (601,354) | 261,527 | 211,191 | 27,189 | 101,447 |

The processed counts equal the raw S0 profile because nothing was dropped.

## Open

- Owner check (story 1.2 Notes): compare 20 random products' raw and serialized text in
  `data/processed/owner_check_20_products.md` (local, git-ignored) and record the result here.
- Nearly half the catalog has no description, so title, bullet points and brand carry most of the
  signal; the title-only ablation (CT-05) matters.

## Story 1.3: frozen split manifest (CT-04)

**MEASURED on 2026-12-22.** Split run `20261222-052054-data-split-s13` ([run record](../../experiments/20261222-052054-data-split-s13/run.json)),
reproducibility gate `20261222-052103-data-reproducibility-gate-s13` ([run record](../../experiments/20261222-052103-data-reproducibility-gate-s13/run.json)), seed 13,
`validation_fraction` 0.10, near-duplicates by token-sorted normalized text (D-021),
`test_unseen_product` per D-020.

```bash
uv run python -m substituterank.data_processing.split --config configs/data.yaml
uv run python -m substituterank.data_processing.reproduce --config configs/data.yaml --workdir /tmp/sr-rebuild
```

`split_manifest_sha256` = `5e7a0c4ed778580ea839479c100a4178da53774a996cc1affe62d904cfe3f8a0`. The gate rebuilt
everything from `data/raw/` in 143 s and reproduced both this hash and `catalog_sha256`.

| Split | Queries | Pairs | E | S | C | I | Frozen |
| --- | --- | --- | --- | --- | --- | --- | --- |
| train | 67,177 | 1,248,326 | 869,065 | 246,164 | 26,028 | 107,069 | no |
| validation | 7,464 | 139,674 | 97,032 | 27,502 | 2,995 | 12,145 | no |
| test_official | 22,458 | 425,762 | 277,348 | 95,054 | 10,922 | 42,438 | yes |
| test_unseen_product (view of test_official) | 1,778 | 28,752 | 20,318 | 5,497 | 525 | 2,412 | yes |

- `test_official` equals the official US test exactly (same queries, pairs and labels as the S0 profile).
- 246 official-train queries whose near-duplicate cluster also holds a test query were removed from
  train and validation (5,060 pairs).
- **Source anomaly:** ESCI query 79706 ("piano") has 31 official-test rows and 3 official-train rows,
  so the published train and test query counts sum to 97,346, one more than the total. It stays in
  `test_official` with its 31 test rows; its 3 train rows are dropped from every split. A first split run
  that counted those 3 rows into `test_official` (425,765 pairs) was deleted and rerun; a test now covers it.
- 28,650 product IDs are unseen (judged only in `test_unseen_product` queries); the leakage guard checks them
  against training pairs, and later against MLM corpora, MAVE rows and TREC qrels.
- Leakage tests on the real splits: no query or cluster in two partition splits, no row carving, no
  unseen product in train or validation pairs.
