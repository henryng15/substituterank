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
