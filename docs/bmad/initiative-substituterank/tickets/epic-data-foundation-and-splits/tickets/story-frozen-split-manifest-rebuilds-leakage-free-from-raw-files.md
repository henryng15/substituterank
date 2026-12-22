---
id: 3
type: story
title: "Frozen split manifest rebuilds leakage-free from raw files"
parent: epic-data-foundation-and-splits
covers: [E01-REQ-58, E01-REQ-59, E01-REQ-60, E01-REQ-61, E01-REQ-62, E01-REQ-63, E01-REQ-64, E01-REQ-65, E01-REQ-66, E01-REQ-67, E01-REQ-68, E01-REQ-69, E01-REQ-70, E01-REQ-71, E01-REQ-72]
okrs: [OKR-1, OKR-11]
invariants: [INV-1, INV-2, INV-3, INV-4, INV-22]
context: [docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, docs/plans/TRAINING_PLAN.md, docs/plans/BENCHMARK_PLAN.md]
after: [2]
refined: false
hitl: false
risk: high
---

# Frozen split manifest rebuilds leakage-free from raw files

## Description

The split command reads story 2's processed tables and writes one frozen, hashed split manifest (CT-04): the official test unchanged, a query-grouped validation carved from official train with near-duplicate queries kept together, and the unseen-product test that protocol P-E reads. Leakage tests guard query IDs, near-duplicate clusters, row-level carving and unseen products, including ID lists from MAVE rows, an MLM corpus and TREC qrels that later epics bring. A clean rerun from raw files reproduces the manifest and catalog hashes, which closes the epic's check and completion-tracker item 1.

## Requirements

### Split construction

- **E01-REQ-58 — Official test:** The split builder shall place every US query whose official `split` equals `test` in `test_official`, unchanged.
- **E01-REQ-59 — Query-grouped validation:** The split builder shall carve validation from official-train queries by whole `query_id`, sized by `validation_fraction` (default 0.10).
- **E01-REQ-60 — Near-duplicate clusters:** The split builder shall place every member of a near-duplicate cluster from `near_duplicate.method` in the same split.
- **E01-REQ-61 — Cross-boundary cluster:** IF a near-duplicate cluster spans official train and official test, THEN the split builder shall remove its train-side queries from train and validation.
- **E01-REQ-62 — Unseen-product test:** The split builder shall write `test_unseen_product` and `unseen_product_ids`, each listed product absent from every train and validation candidate group.

### Manifest

- **E01-REQ-63 (OKR-1) — Split manifest:** WHEN the split build finishes, the split builder shall write CT-04 with query file, file hash, `n_queries`, `n_pairs` and label distribution per split.
- **E01-REQ-64 — Manifest hash:** The split builder shall compute `split_manifest_sha256` over the canonical JSON of CT-04 with that field removed.
- **E01-REQ-65 — Frozen splits:** The split builder shall write `frozen: true` for `test_official`, `test_unseen_product` and `challenge` in CT-04.
- **E01-REQ-66 — Unknown schema version:** IF a reader finds an unknown `schema_version` in CT-01 or CT-04, THEN the reader shall raise an error naming the version.

### Leakage and reproducibility

- **E01-REQ-67 — Query leakage:** IF a `query_id` or a near-duplicate cluster appears in two splits, THEN the leakage test shall fail, naming the query or cluster.
- **E01-REQ-68 — Row carving:** IF a validation query has a judged pair assigned outside validation, THEN the leakage test shall fail, naming the query.
- **E01-REQ-69 — Unseen-product leakage:** IF an unseen-product ID appears in training pairs, an MLM corpus or MAVE training rows, THEN the leakage check shall fail, naming the product.
- **E01-REQ-70 — TREC overlap guard:** IF TREC training qrels share a product or normalized query text with `test_official`, THEN the leakage check shall fail, naming the overlap.
- **E01-REQ-71 — Split reproducibility:** WHEN preprocess and split rerun from raw files with the same config and seed, the pipeline shall reproduce `split_manifest_sha256` and `catalog_sha256` exactly.
- **E01-REQ-72 (OKR-11) — Reproducibility evidence:** WHEN the reproducibility gate passes on real ESCI, the gate's run record shall carry evidence label MEASURED and both hashes.

## Invariants & Boundaries

- Binding invariants: `INV-1` (query-grouped splits, via E01-REQ-60 and E01-REQ-67), `INV-2` (validation exists and is disjoint from both frozen tests, via E01-REQ-59), `INV-3` (frozen flags that E02's guard enforces, via E01-REQ-65), `INV-4` (unseen products stay unseen, via E01-REQ-69), `INV-22` (every split count and hash traceable, via E01-REQ-63 and E01-REQ-72).
- Must not change: `test_official` membership (P-A comparability with the 0.83 baseline); the CT-02 and CT-03 tables from story 2.
- Must not do: build the frozen-test access guard (AD-7, E02) or the challenge set (CT-16, E05); `challenge` stays a null pointer marked frozen.

## Verification

Input is story 2's processed fixture (`conflict_rule: majority`, seed 13): official train queries 1–4, official test queries 5–6, near-duplicate cluster {1, 2} ("usb-c cable 100w 2m braided" and "USB-C Cable 100W 2m Braided " normalize to one string), train and validation products {P001 … P005}. A generated fixture `train40` holds 40 official-train queries "query 00" … "query 39", each with two judged products, and no near-duplicates. Variant `esci_tiny_cross_boundary` adds train query 8 "100W USB-C Charger" with (P004, S), a near-duplicate of test query 6.

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E01-REQ-58 | Split the fixture | `test_official` = [5, 6]; `n_queries` 2; `n_pairs` 4; no official-train query in it | `tests/data/test_splits.py::test_official_test_unchanged [data]` |
| E01-REQ-59 | `train40`, `validation_fraction` 0.10, seed 13; then the key unset | 4 validation and 36 train queries, disjoint, union of 40; both pairs of each validation query sit in validation; the unset key gives the same 4 / 36 sizes | `tests/data/test_splits.py::test_validation_is_query_grouped_ten_percent [data]` |
| E01-REQ-60 | Fixture, `validation_fraction` 0.25, seeds 0 … 19 | Queries 1 and 2 share a split for all 20 seeds; CT-04 records `near_duplicate_method` and its threshold | `tests/data/test_splits.py::test_near_duplicates_share_split [data]` |
| E01-REQ-61 | Variant `esci_tiny_cross_boundary` | Query 8 is in neither train nor validation; query 6 stays in `test_official`; CT-04 records 1 removed train-side query | `tests/data/test_splits.py::test_cross_boundary_cluster_keeps_test_side [data]` |
| E01-REQ-62 | Split the fixture | `test_unseen_product` = [5]; `unseen_product_ids` = [P006, P007]; neither ID is in any train or validation candidate group. A query mixing seen and unseen products waits on the Unknown below | `tests/data/test_splits.py::test_unseen_product_split [data]` |
| E01-REQ-63 (OKR-1) | Split the fixture | `test_official`: 2 queries, 4 pairs, E 2 / S 0 / C 1 / I 1; `test_unseen_product`: 1 query, 2 pairs, E 1 / S 0 / C 0 / I 1; train ∪ validation: 4 queries, 9 pairs, E 4 / S 2 / C 1 / I 2; each split's `query_ids_sha256` equals SHA-256 of its `query_ids_file`; `inputs` holds the CT-01 file hashes and the CT-02 hash; `seed` 13; `config_sha256` present | `tests/data/test_splits.py::test_manifest_fields_per_split [data]` |
| E01-REQ-64 | CT-04 from the fixture; then `test_official.n_pairs` edited from 4 to 5 | Recomputed hash equals the stored `split_manifest_sha256`; after the edit the recomputed hash differs from the stored one | `tests/data/test_splits.py::test_manifest_hash_recomputes [data]` |
| E01-REQ-65 | CT-04 from the fixture | `frozen: true` on `test_official`, `test_unseen_product`, `challenge`; `train` and `validation` carry `frozen: false`; `challenge` pointer is null | `tests/data/test_splits.py::test_frozen_flags [data]` |
| E01-REQ-66 | CT-04 and CT-01 copies with `schema_version` 99 | Each reader raises an error holding "unknown schema_version 99" | `tests/unit/test_manifest_readers.py::test_unknown_schema_version_stops [unit]` |
| E01-REQ-67 | Tampered manifest: query 3 in train and validation; second tamper: query 1 in train, query 2 in validation | First fails naming query 3; second fails naming cluster {1, 2} | `tests/data/test_leakage.py::test_query_in_two_splits_fails [data]`; `::test_cluster_across_splits_fails [data]` |
| E01-REQ-67 (real) | Splits built from real ESCI | No `query_id` and no near-duplicate cluster in two splits | `tests/data/test_leakage.py::test_real_splits_leakage_free [data, needs_data]` |
| E01-REQ-68 | Row-carved assignment: (3, P004) in validation, (3, P005) in train | Fails naming query 3 | `tests/data/test_leakage.py::test_row_carved_validation_fails [data]` |
| E01-REQ-69 | Training pairs plus (1, P006); MLM corpus IDs [P001, P007]; MAVE ASINs [P006]; MAVE ASINs [P004] | Fails naming P006; fails naming P007; fails naming P006; the last passes | `tests/data/test_leakage.py::test_unseen_product_leakage_guards [data]` |
| E01-REQ-70 | TREC qrels with product P006; qrels with query "100W USB-C charger"; qrels with products [P004, P005] and query "slim phone case" | Fails naming P006; fails naming query 6; the last passes | `tests/data/test_leakage.py::test_trec_overlap_guard [data]` |
| E01-REQ-71 | Two clean rebuilds of the fixture from raw CSV, seed 13 | Identical `split_manifest_sha256`, `catalog_sha256` and every `query_ids_sha256` | `tests/gates/test_reproducibility.py::test_fixture_rebuild_reproduces_hashes [gate]` |
| E01-REQ-71 (real) | Delete `data/processed/`; rerun preprocess and split from `data/raw/` with the stored config | Both hashes equal the stored CT-04 and CT-03 values | `tests/gates/test_reproducibility.py::test_real_rebuild_reproduces_hashes [gate, needs_data, slow]` |
| E01-REQ-72 (OKR-11) | The real rebuild above; the fixture rebuild | Real gate `run.json`: `evidence_label` MEASURED, both hashes equal the rebuild, `hardware` filled; the fixture run is never labelled MEASURED | `tests/gates/test_reproducibility.py::test_real_rebuild_records_measured_evidence [gate, needs_data, slow]` |

Verify: Delete `data/processed/`, run `uv run python -m substituterank.data_processing.preprocess --config configs/data.yaml` and `uv run python -m substituterank.data_processing.split --config configs/data.yaml`, then `uv run pytest -m "gate and needs_data and slow" tests/gates/test_reproducibility.py`; the printed `split_manifest_sha256` and `catalog_sha256` match the stored manifest and every leakage test passes.

## References

- parent — docs/bmad/initiative-substituterank/tickets/epic-data-foundation-and-splits/epic-data-foundation-and-splits.md, sections Requirements (Splits, leakage and reproducibility), Notes (SC-E01-1, unseen-product selection rule)
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md#ct-04--split-manifest
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md#invariants-and-decisions (AD-6, AD-7, AD-19)
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md#test-architecture (reproducibility gate)
- plan — docs/plans/TRAINING_PLAN.md#12-splits (leakage checks on every rebuild)
- plan — docs/plans/BENCHMARK_PLAN.md#1-evaluation-protocols (P-A, P-E)

## Notes

- Resolved 2026-12-22 → D-020 (all-unseen official-test queries, a frozen view of test_official) and D-021 (token-sorted normalized text). Was: Is `test_unseen_product` a frozen subset of `test_official` (INV-1 vs CT-04, epic Source conflict SC-E01-1), and which official-test queries does it hold: those whose every judged product is unseen, or every test query restricted to its unseen products? The owner answers before this story starts; the fixture above gives the same result under every reading.
- Decision: 2026-12-21 — Risk high (Sofia's proposal): a leaky split inflates every validation and test number in E02 … E07. Check beyond the criteria: the owner reads the real CT-04 counts and label distributions beside the S0 note before S1 exit. `plan_checkpoint` is set.
- Decision: 2026-12-21 — `refined: false` until the owner answers the Unknown above and approves these Requirements and the Verification table.
- Open question: Near-duplicate method and threshold (normalized text or embedding similarity) belong to the E01 `arch-epic` (epic Notes). The fixture cluster {1, 2} groups under either method, since identical normalized strings have cosine similarity 1.0.
- Assumption: A cross-boundary cluster keeps its test side (epic Notes); the removed count is written to CT-04 under a field the E01 `arch-epic` names.
- Assumption: The split CLI form is `python -m substituterank.data_processing.split --config ...` (spine CLI convention `[ASSUMPTION]`); validation size is round(`validation_fraction` × official-train query count), with whole clusters added, so one cluster can push it past the target.
