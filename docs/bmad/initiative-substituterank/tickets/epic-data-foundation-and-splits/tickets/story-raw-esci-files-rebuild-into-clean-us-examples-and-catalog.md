---
id: 2
type: story
title: "Raw ESCI files rebuild into clean US examples and catalog"
parent: epic-data-foundation-and-splits
covers: [E01-REQ-36, E01-REQ-37, E01-REQ-38, E01-REQ-39, E01-REQ-40, E01-REQ-41, E01-REQ-42, E01-REQ-43, E01-REQ-44, E01-REQ-45, E01-REQ-46, E01-REQ-47, E01-REQ-48, E01-REQ-49, E01-REQ-50, E01-REQ-51, E01-REQ-52, E01-REQ-53, E01-REQ-54, E01-REQ-55, E01-REQ-56, E01-REQ-57]
okrs: [OKR-2]
invariants: [INV-5, INV-6, INV-7, INV-22]
context: [docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, docs/plans/TRAINING_PLAN.md, docs/ARCHITECTURE.md, docs/RESEARCH_FOUNDATION.md]
after: [1]
refined: false
hitl: false
risk: high
---

# Raw ESCI files rebuild into clean US examples and catalog

## Description

The preprocessing command reads the CT-01-verified raw files and writes the US-only processed examples (CT-02), the hashed product catalog (CT-03), the query → candidate groups and the versioned product serialization (CT-05), keeping every number, unit, model number and negation. The data contract check stops the build on each failure the sources list, and a data-quality report records duplicates, conflicts, missing values and label counts. Story 3 and every later epic read these tables; this story uses the scaffold, fixture, run-record writer and raw loader from story 1.

## Requirements

### Locale, join and label hygiene

- **E01-REQ-36 — US only:** The preprocessing pipeline shall write only rows whose `product_locale` equals `us` into `examples.parquet` and `products.parquet`.
- **E01-REQ-37 — Non-US guard:** IF a processed table holds a row whose `product_locale` is not `us`, THEN the data contract check shall fail the build.
- **E01-REQ-38 — Locale-safe join:** The preprocessing pipeline shall join each example to its product on the pair (`product_locale`, `product_id`).
- **E01-REQ-39 — Missing product:** IF an example has no product row with its (`product_locale`, `product_id`), THEN the data contract check shall fail the build, listing each missing key.
- **E01-REQ-40 — Exact duplicates:** The preprocessing pipeline shall keep one row of each set of example rows identical in every column.
- **E01-REQ-41 — Conflicting labels:** WHEN one (`query_id`, product key) pair carries different labels, the preprocessing pipeline shall apply `conflict_rule` from `configs/data.yaml`.
- **E01-REQ-42 — Invalid conflict rule:** IF `conflict_rule` is missing or names neither `drop` nor `majority`, THEN the config loader shall raise a config error naming the key.
- **E01-REQ-43 — Label values:** IF an `esci_label` value is outside E, S, C and I, THEN the data contract check shall fail the build, naming the example.
- **E01-REQ-44 — Data-quality report:** WHEN preprocessing finishes, the pipeline shall report duplicate rows removed, conflicting pairs, and missing values per text field and label.

### Signal-preserving text and serialization

- **E01-REQ-45 — HTML normalization:** The text normalizer shall replace each HTML tag with a space, unescape HTML entities, collapse whitespace and trim the result.
- **E01-REQ-46 — Signal-preserving text:** The text normalizer shall keep "100W", "2m", "6.6 ft", "A2337" and the words *not*, *without* and *no* intact.
- **E01-REQ-47 — Signal loss:** IF a normalized field holds fewer digits or negation words than its tag-free source, THEN the data contract check shall fail the build.
- **E01-REQ-48 — Serialization order:** The serializer shall emit `[TITLE] [BRAND] [COLOR] [FEATURES] [DESCRIPTION]` in that order, one field per line, FEATURES from `product_bullet_point`.
- **E01-REQ-49 — Empty field:** IF a product field is empty after normalization, THEN the serializer shall omit that field's line and marker.
- **E01-REQ-50 — Title-only variant:** WHEN `serialization.fields` is `[title]`, the serializer shall emit only the `[TITLE]` line.
- **E01-REQ-51 — Truncation priority:** IF serialized text exceeds the token budget, THEN the serializer shall cut DESCRIPTION, COLOR and BRAND text before FEATURES and TITLE text.
- **E01-REQ-52 — Serialization version:** The serializer shall stamp every output and the preprocess run record with `serialization_version` `v1`.
- **E01-REQ-53 — Unknown serialization version:** IF the config names a `serialization_version` the serializer does not define, THEN the serializer shall raise an error naming it.

### Catalog, groups and reports

- **E01-REQ-54 (OKR-2) — Catalog:** The preprocessing pipeline shall write every unique US product to `products.parquet`, recording `n_products` and `catalog_sha256` in the run record.
- **E01-REQ-55 — Candidate groups:** The preprocessing pipeline shall write one candidate group per US `query_id`, listing each judged product key with its label.
- **E01-REQ-56 — Source join:** The preprocessing pipeline shall attach the `source` value from `sources.csv` to every CT-02 row by `query_id`.
- **E01-REQ-57 — Processed label distribution:** WHEN preprocessing finishes, the pipeline shall report E, S, C and I counts for the processed reduced and large versions.

## Invariants & Boundaries

- Binding invariants: `INV-5` (locale-safe join, via E01-REQ-38), `INV-6` (signal-preserving text, via E01-REQ-46 and E01-REQ-47), `INV-7` (US locale only, via E01-REQ-36 and E01-REQ-37), `INV-22` (provenance of every reported count, via the preprocess run record).
- Must not change: the CT-01 manifest and raw loader from story 1; product text stays only in CT-03 and joins by key (spine assumption on CT-02).
- Must not do: build any index or model input beyond CT-05 text; BM25 and embeddings belong to E02.

## Verification

Input is the `esci_tiny` fixture defined in story 1 (17 example rows, 8 product rows, 7 source rows). Hand-computed results with `conflict_rule: majority`: 1 exact duplicate removed (row 7), 1 conflicting pair (query 4, P002: E, I, E → E), 13 processed example rows, 7 catalog products. With `conflict_rule: drop`: 12 processed rows (query 4, P002 removed). Broken variants live beside it: `esci_tiny_missing_product` adds example 18 (query 1, P999, us, I, small 1, large 1, train); `esci_tiny_bad_label` sets example 13's label to `X`.

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E01-REQ-36 | Preprocess the fixture | `examples.parquet` holds 13 rows, all `product_locale` = `us`; example 16 (query 7, es) is absent; `products.parquet` holds no `es` row | `tests/data/test_preprocess.py::test_only_us_rows_written [data]` |
| E01-REQ-37 | Processed `examples.parquet` with one appended row `product_locale` = `es` | `DataContractError` with message "non-US rows: 1"; the command exits non-zero | `tests/data/test_data_contract.py::test_non_us_row_fails_build [data]` |
| E01-REQ-38 | Preprocess the fixture; example 1 (query 1, P001, us) | Joined title is `100W Braided USB-C Cable`; no CT-02 row joins `Cable USB-C 100W trenzado` | `tests/data/test_preprocess.py::test_join_uses_locale_and_product_id [data]` |
| E01-REQ-39 | Variant `esci_tiny_missing_product` | `DataContractError` listing `("us", "P999")`; no file written under `data/processed/` | `tests/data/test_data_contract.py::test_missing_product_fails_build [data]` |
| E01-REQ-40 | Fixture rows 6 and 7 (identical, `example_id` 6) | Exactly one CT-02 row with `example_id` 6 | `tests/data/test_preprocess.py::test_exact_duplicate_removed [data]` |
| E01-REQ-41 | Query 4, P002 labels E (ex 9), I (ex 10), E (ex 17); `majority`, then `drop`; tie input: two rows E and I for one pair with `majority` | `majority`: one row, label E, 13 rows total; `drop`: no (4, P002) row, 12 rows total; tie: the pair is dropped | `tests/data/test_preprocess.py::test_conflict_rule_majority [data]`; `::test_conflict_rule_drop [data]`; `::test_majority_tie_drops_pair [data]` |
| E01-REQ-42 | `conflict_rule: vote`; then the key removed | `ConfigError` naming `conflict_rule` and the allowed values `drop`, `majority`, in both cases | `tests/unit/test_config.py::test_conflict_rule_must_be_drop_or_majority [unit]` |
| E01-REQ-43 | Variant `esci_tiny_bad_label` | `DataContractError` naming `example_id` 13 and value `X` | `tests/data/test_data_contract.py::test_label_outside_esci_fails_build [data]` |
| E01-REQ-44 | Preprocess the fixture with `majority` | Report: duplicates removed 1; conflicting pairs 1; missing over 7 US products: title 0, description 2 (P005, P007), bullet_point 1 (P007), brand 1 (P002), color 1 (P005); missing labels 0 | `tests/data/test_preprocess.py::test_data_quality_report_on_fixture [data]` |
| E01-REQ-45 | `<p>Supports charging up to 100W.</p>`; `<p>Charges at 65W.</p><p>Not braided.</p>`; `Tom &amp; Jerry`; `"  2m \n\t cable  "`; `<div>No&nbsp;ring holder</div>` | `Supports charging up to 100W.`; `Charges at 65W. Not braided.`; `Tom & Jerry`; `2m cable`; `No ring holder` | `tests/unit/test_text_normalize.py::test_html_normalization [unit]` |
| E01-REQ-46 | `<b>100W</b> USB-C`; `Length <i>2m</i>`; `USB-C 100W cable, not braided`; `Phone case <i>without</i> ring`; `<span>no</span> cable included`; `Fits model A2337`; `Cord length 6.6&nbsp;ft` | Outputs contain, in order, `100W`; `2m`; `100W` and `not`; `without`; `no`; `A2337`; `6.6 ft` | `tests/unit/test_text_normalize.py::test_signal_tokens_survive [unit]` |
| E01-REQ-47 | Stub normalizer that deletes digits, on P002's description; stub that deletes the word `Not` | Digits stub: `DataContractError` "digits lost" naming (`us`, `P002`, `product_description`); negation stub: "negation lost" with the same key (negation words count case-insensitively) | `tests/data/test_data_contract.py::test_signal_loss_fails_build [data]` |
| E01-REQ-48 | Serialize fixture P001 (us) | Exactly `[TITLE] 100W Braided USB-C Cable\n[BRAND] Example Brand\n[COLOR] Black\n[FEATURES] 2 meters, USB-C to USB-C\n[DESCRIPTION] Supports charging up to 100W.` | `tests/unit/test_serialize.py::test_field_order_v1 [unit]` |
| E01-REQ-49 | Serialize fixture P002 (empty brand) | Exactly `[TITLE] 65W USB-C Cable 2m\n[COLOR] White\n[FEATURES] 2m cable\n[DESCRIPTION] Charges at 65W. Not braided.` | `tests/unit/test_serialize.py::test_empty_field_omitted [unit]` |
| E01-REQ-50 | Serialize P001 with `serialization.fields: [title]` | Exactly `[TITLE] 100W Braided USB-C Cable` | `tests/unit/test_serialize.py::test_title_only_variant [unit]` |
| E01-REQ-51 | Serialize P001 with a whitespace token counter and budget 11; then budget 100 | Budget 11: exactly `[TITLE] 100W Braided USB-C Cable\n[FEATURES] 2 meters, USB-C to USB-C`; budget 100: the full E01-REQ-48 string | `tests/unit/test_serialize.py::test_truncation_priority [unit]` |
| E01-REQ-52 | Serialize any product; preprocess the fixture | Output carries `serialization_version` = `v1`; the preprocess `run.json` records `v1` | `tests/unit/test_serialize.py::test_serialization_version_stamped [unit]` |
| E01-REQ-53 | Config `serialization_version: v9` | Error naming `v9`; no output | `tests/unit/test_serialize.py::test_unknown_serialization_version_raises [unit]` |
| E01-REQ-54 (OKR-2) | Preprocess the fixture twice; then a raw copy without P007 | 7 catalog rows P001–P007 (`us`); `n_products` 7; `catalog_sha256` is 64 lowercase hex and equal across both runs; the copy without P007 gives `n_products` 6 and a different hash | `tests/data/test_preprocess.py::test_catalog_holds_every_us_product [data]` |
| E01-REQ-55 | Preprocess the fixture with `majority` | 6 groups: 1 → {P001 E, P002 S, P003 C}; 2 → {P001 E, P002 I}; 3 → {P004 E, P005 I}; 4 → {P002 E, P001 S}; 5 → {P006 E, P007 I}; 6 → {P003 E, P001 C} | `tests/data/test_preprocess.py::test_candidate_groups [data]` |
| E01-REQ-56 | Preprocess the fixture | Query 3 rows carry `negations`; query 4 rows carry `parse_pattern`; no CT-02 row has a null `source` | `tests/data/test_preprocess.py::test_source_attached [data]` |
| E01-REQ-57 | Preprocess the fixture with `majority` | Large: E 6, S 2, C 2, I 3 (13 rows); reduced: E 5, S 1, C 2, I 3 (11 rows) | `tests/data/test_preprocess.py::test_processed_label_distribution [data]` |
| INV-22 | Preprocess the fixture | `run.json` carries `raw_manifest_sha256` equal to the CT-01 file hash, `config_sha256`, `seed`, `hardware`, `n_products` and `catalog_sha256`; `evidence_label` is not `MEASURED` for a fixture run | `tests/data/test_preprocess.py::test_preprocess_run_record_provenance [data]` |
| E01-REQ-36 … E01-REQ-57 (real) | Preprocess real ESCI after the download approval | Zero non-US rows; zero labels outside E/S/C/I; zero missing products (else the failure lists each key); every normalized field passes the signal-loss check; report counts written to the run record | `tests/data/test_real_contracts.py::test_real_processed_tables_pass_contracts [data, needs_data]` |

Verify: `uv run python -m substituterank.data_processing.preprocess --config configs/data.yaml` on the fixture writes 13 example rows and 7 catalog products with a `catalog_sha256`, and on real ESCI `uv run pytest -m "data and needs_data" tests/data/test_real_contracts.py` passes.

## References

- parent — docs/bmad/initiative-substituterank/tickets/epic-data-foundation-and-splits/epic-data-foundation-and-splits.md, section Requirements (Preprocessing, serialization and catalog)
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md#ct-02--processed-examples-table
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md#ct-03--product-catalog-table
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md#ct-05--product-text-serialization
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md#invariants-and-decisions (AD-5, AD-14, AD-17)
- plan — docs/plans/TRAINING_PLAN.md#11-preprocessing
- architecture — docs/ARCHITECTURE.md#2-product-text-format-for-transformers, #5-data-contracts-and-failures-to-detect
- research — docs/RESEARCH_FOUNDATION.md#23-files-and-columns

## Notes

- Decision: 2026-12-21 — Risk high (Sofia's proposal): a preprocessing error that drops a digit or a negation silently erases the signal every later epic measures. Check beyond the criteria: the owner hand-compares 20 random real products' raw and serialized text and records the result in the run folder. `plan_checkpoint` is set.
- Decision: 2026-12-21 — `refined: false` until the owner approves these Requirements and the Verification table (headless inception; no owner review yet).
- Open question: E01 `arch-epic` (column dtypes, default `conflict_rule`, catalog-hash recipe) — see the epic Notes; the tests above hold for either rule and any recipe that hashes the sorted product keys plus `serialization_version`.
- Assumption: Exact duplicates are rows identical in every column including `example_id`; a `majority` tie drops the pair (epic Notes).
- Assumption: Each HTML tag becomes one space; a field null or empty after normalization counts as missing; fields join with one newline (epic Notes).
- Assumption: The truncation test uses a whitespace token counter; real token budgets per model family come from the tokenizer each later epic loads.
- Assumption: The preprocess CLI form is `python -m substituterank.data_processing.preprocess --config ...` (spine CLI convention `[ASSUMPTION]`).
