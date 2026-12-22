---
id: 1
type: story
title: "Rule checks grade a product against a query"
parent: epic-constraint-intelligence-and-challenge-set
covers: [E05-REQ-01, E05-REQ-02, E05-REQ-03, E05-REQ-04, E05-REQ-05, E05-REQ-06, E05-REQ-07, E05-REQ-08, E05-REQ-09, E05-REQ-10, E05-REQ-11, E05-REQ-12, E05-REQ-13, E05-REQ-14, E05-REQ-15, E05-REQ-16, E05-REQ-17, E05-REQ-18, E05-REQ-19, E05-REQ-20, E05-REQ-21, E05-REQ-22, E05-REQ-23, E05-REQ-24, E05-REQ-25, E05-REQ-26, E05-REQ-27, E05-REQ-28, E05-REQ-29]
okrs: []
invariants: [INV-6, INV-12, INV-13, INV-22]
context: [docs/ARCHITECTURE.md, docs/plans/TRAINING_PLAN.md, docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md]
after: ['1.2']
refined: false
hitl: false
risk: high
---

# Rule checks grade a product against a query

## Description

Schema v0, the unit grammar, the rule query extractor (CT-06), the rule product extractor and attribute store (CT-07) and the deterministic evaluator (CT-08) turn a query and product text into Satisfied / Violated / Unknown states, all on CPU. It reads only E01's catalog and fixture (entry 1.2), so it can be built right after E01 and E02 and keeps OQ-10 option (a) open without choosing it. Story 2 wires these pieces into `SearchPipeline`; this story adds no pipeline stage.

## Requirements

### Attribute schema and unit normalization

- **E05-REQ-01 — Schema registry:** The attribute schema registry shall load every schema v0 attribute with its type and canonical unit from `configs/attributes.yaml`.
- **E05-REQ-02 — Schema version cited:** Each CT-06 and CT-07 record shall carry the attribute schema version it was produced under.
- **E05-REQ-03 — Unregistered attribute:** IF an extractor emits an attribute absent from the schema registry, THEN the constraints library shall reject the record with a schema error.
- **E05-REQ-04 — Power units:** WHEN power text reads "100W", "100 watts" or "100-watt", the unit normalizer shall return 100 in canonical W.
- **E05-REQ-05 — Length units:** WHEN length text is in feet or centimetres, the unit normalizer shall return metres ("6.6 ft" → 2.01 m, "200 cm" → 2.0 m).
- **E05-REQ-06 — Decimal storage:** WHEN storage text reads "1TB", the unit normalizer shall return 1,000 GB under the decimal convention.
- **E05-REQ-07 — Binary storage:** WHEN storage text carries an explicit binary unit (GiB, TiB), the unit normalizer shall apply the 1,024 factor before converting to decimal GB.
- **E05-REQ-08 — Unrecognised unit:** IF a quantity carries an unrecognised unit, THEN the unit normalizer shall return no value.

### Rule-based query extractor (CT-06)

- **E05-REQ-09 — Query structure:** WHEN the rule query extractor parses a query, it shall return a CT-06 object with category, constraints, preferences, exclusions and `parse_status`.
- **E05-REQ-10 — Operator phrases:** The rule query extractor shall map "at least", "under", "more than", "up to" and "exactly" to `>=`, `<`, `>`, `<=` and `=`.
- **E05-REQ-11 — Soft preference:** WHEN a requirement carries a soft marker such as "preferably", the rule query extractor shall emit it in `preferences[]` with `hard` false.
- **E05-REQ-12 — Negation exclusion:** WHEN a query negates a feature with "not", "without" or "no", the rule query extractor shall list that feature in `exclusions[]`.
- **E05-REQ-13 — Negation constraint:** WHEN a query negates a feature, the rule query extractor shall emit a hard constraint that requires the feature's absence.
- **E05-REQ-14 — Price parses:** WHEN a query states a price bound, the rule query extractor shall emit a `price_usd` constraint with its value in USD.
- **E05-REQ-15 — Nothing found:** IF the rule query extractor finds no constraint, THEN it shall return `parse_status` `empty`.
- **E05-REQ-16 — Extractor error:** IF the query extractor raises an error, THEN the constraints library shall return `parse_status` `failed` with empty constraint lists.

### Rule-based product extractor (CT-07)

- **E05-REQ-17 — Product attribute rows:** WHEN the rule product extractor reads a CT-03 product, it shall emit CT-07 rows with canonical value, unit, raw text, evidence field and span.
- **E05-REQ-18 — No ESCI price:** The rule product extractor shall emit no `price_usd` row for an ESCI product.
- **E05-REQ-19 — Attribute store:** WHEN the owner runs product extraction on the US catalog, the command shall write the CT-07 store with a CT-11 run record.

### Deterministic evaluator (CT-08)

- **E05-REQ-20 — Satisfied:** WHEN a normalized product value meets the constraint's operator and target, the deterministic evaluator shall return Satisfied.
- **E05-REQ-21 — Violated:** WHEN a normalized product value fails the constraint's operator and target, the deterministic evaluator shall return Violated.
- **E05-REQ-22 — Missing evidence:** IF a product has no value for a hard constraint's attribute, THEN the deterministic evaluator shall return Unknown.
- **E05-REQ-23 — Every operator:** The deterministic evaluator shall implement every operator in the CT-06 operator set.
- **E05-REQ-24 — Three states only:** The deterministic evaluator shall emit only Satisfied, Violated or Unknown, serialized as lowercase strings.
- **E05-REQ-25 — Eligibility:** The deterministic evaluator shall mark a candidate eligible only when none of its hard constraints is Violated.
- **E05-REQ-26 — State counts:** The deterministic evaluator shall report `n_satisfied`, `n_unknown` and `n_violated` for every candidate.
- **E05-REQ-27 — Neural field separate:** The evaluation result shall keep any neural constraint output in `neural_constraint_probs`, separate from the evaluator's `state`.
- **E05-REQ-28 — Repeatable result:** WHEN the evaluator runs twice on identical inputs, it shall return identical results.
- **E05-REQ-29 — Unknown rate:** WHEN an evaluation run finishes, the evaluator shall record the Unknown rate per attribute in the run's metrics.

## Invariants & Boundaries

- Binding invariants: `INV-6` (signal-preserving text: the query normalizer keeps numbers, units and negation words), `INV-12` (deterministic hard checks, E05-REQ-20 … E05-REQ-23, E05-REQ-27), `INV-13` (Unknown is not Satisfied, E05-REQ-22), `INV-22` (the attribute store and evaluation runs carry CT-11 provenance, E05-REQ-19, E05-REQ-29).
- Must not change: E01's CT-03 catalog, CT-05 serializer and `esci_tiny` fixture rows; E02's metric library.
- Must not do: any `SearchPipeline` stage, ranking or violation policy (story 2); challenge-set items (story 2); a neural extractor (story 4); a non-ESCI price source (O-05).

## Verification

Fixture inputs, hand-made and tracked under `tests/fixtures/constraints/` (no real ESCI rows), plus E01's `esci_tiny` products P001 (title `100W Braided USB-C Cable`, bullet `2 meters, USB-C to USB-C`, description `Supports charging up to 100W.`) and P002 (title `65W USB-C Cable 2m`, description `Charges at 65W. Not braided.`):

- Queries: Q-LAPTOP `Find a laptop with at least 16GB RAM, 512GB SSD, under $800, not touchscreen.`; Q-CABLE `usb-c cable at least 100W`; Q-CASE `phone case without ring`; Q-COMPOUND `usb-c cable at least 100W and at least 2m, preferably braided`; Q-NONE `gift ideas for dad`.
- CT-07 rows: L-699 (`ram_gb` 16, `storage_gb` 512, `price_usd` 699, `touchscreen` false; a non-ESCI fixture source); L-ESCI (the same rows without `price_usd`); K-NOWATT (title `Braided USB-C Cable 2m`, no wattage anywhere); C-RING (title `Phone Case with Ring Holder`); C-PLAIN (title `Slim Phone Case`).

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E05-REQ-01 | Load `configs/attributes.yaml` | `schema_version` `v0`; `power_w` number W; `length_m` number m; `ram_gb` and `storage_gb` number GB; `connector` enum set; `compatible_with` entity list; `touchscreen` boolean; `capacity_l` L; `voltage_v` V; `price_usd` USD | `tests/unit/constraints/test_schema.py::test_registry_loads_schema_v0 [unit]` |
| E05-REQ-01 (failure) | A config copy where `power_w` has no `type` | Load stops with a schema error naming `power_w` | `tests/unit/constraints/test_schema.py::test_registry_rejects_incomplete_attribute [unit]` |
| E05-REQ-02 | Parse Q-LAPTOP; extract P001 | The CT-06 object and every CT-07 row carry `schema_version` `v0` | `tests/unit/constraints/test_schema.py::test_records_cite_schema_version [unit]` |
| E05-REQ-03 | A stub extractor emits attribute `wattage_kw` for P001 | Schema error naming `wattage_kw`; no CT-07 row is returned | `tests/unit/constraints/test_schema.py::test_unregistered_attribute_rejected [unit]` |
| E05-REQ-04 | Normalize `100W`, `100 watts`, `100-watt` | Each returns value 100.0, unit `W` | `tests/unit/constraints/test_units.py::test_power_variants_to_watts [unit]` |
| E05-REQ-05 | Normalize `6.6 ft`, `200 cm`, `2m` | 2.01168 m (rounded to two decimals: 2.01), 2.0 m, 2.0 m | `tests/unit/constraints/test_units.py::test_length_to_metres [unit]` |
| E05-REQ-06 | Normalize `1TB`, `512GB` | 1000.0 GB (decimal, not 1,024), 512.0 GB | `tests/unit/constraints/test_units.py::test_storage_decimal_convention [unit]` |
| E05-REQ-07 | Normalize `1 TiB`, `512 GiB`; then `1TB` again | 1099.511627776 GB, 549.755813888 GB; `1TB` still 1000.0 GB | `tests/unit/constraints/test_units.py::test_storage_binary_units [unit]` |
| E05-REQ-08 | Normalize `5 zorbs` as power and `100 parsecs` as length | Both return no value (None); no exception | `tests/unit/constraints/test_units.py::test_unrecognised_unit_returns_none [unit]` |
| E05-REQ-09 | Parse Q-LAPTOP | `category` `laptop`; constraints exactly `ram_gb >= 16 hard`, `storage_gb >= 512 hard`, `price_usd < 800 hard`, `touchscreen = false hard` (the ARCHITECTURE §3 JSON); `preferences` []; `exclusions` [`touchscreen`]; `parse_status` `parsed`; `extractor` `rules`; each constraint has non-null `raw_text` and `span` | `tests/unit/constraints/test_query_rules.py::test_laptop_query_matches_architecture_json [unit]` |
| E05-REQ-10 | Parse `cable at least 100W`, `cable under 2m`, `laptop more than 16GB RAM`, `charger up to 65W`, `cable exactly 2m` | Operators `>=`, `<`, `>`, `<=`, `=` with values 100 W, 2.0 m, 16 GB, 65 W, 2.0 m | `tests/unit/constraints/test_query_rules.py::test_operator_phrases [unit]` |
| E05-REQ-11 | Parse `laptop with 16GB RAM, preferably 1TB SSD` | `constraints` holds `ram_gb >= 16` with `hard` true; `preferences` holds `storage_gb >= 1000` with `hard` false; no storage row in `constraints` | `tests/unit/constraints/test_query_rules.py::test_soft_marker_goes_to_preferences [unit]` |
| E05-REQ-12 | Parse Q-LAPTOP, Q-CASE and `usb-c cable no right angle` | `exclusions` [`touchscreen`], [`feature:ring`], [`right_angle`] | `tests/unit/constraints/test_query_rules.py::test_negation_words_fill_exclusions [unit]` |
| E05-REQ-13 | Same three queries | Hard constraints `touchscreen = false`, `feature:ring = false`, `right_angle = false` | `tests/unit/constraints/test_query_rules.py::test_negation_emits_absence_constraint [unit]` |
| E05-REQ-14 | Parse `under $800` and `up to $49.99` queries | `price_usd < 800` and `price_usd <= 49.99`, unit USD | `tests/unit/constraints/test_query_rules.py::test_price_bound_parses [unit]` |
| E05-REQ-15 | Parse Q-NONE | `parse_status` `empty`; `constraints`, `preferences`, `exclusions` all [] | `tests/unit/constraints/test_query_rules.py::test_no_constraint_is_empty [unit]` |
| E05-REQ-16 | A stub query extractor raises `RuntimeError` on Q-CABLE | `parse_status` `failed`; all three lists []; no exception reaches the caller | `tests/unit/constraints/test_query_rules.py::test_extractor_error_is_failed_status [unit]` |
| E05-REQ-17 | Extract P001 | Rows include `power_w` 100 W raw `100W` field `title` span [0, 4]; `material` braided raw `Braided` field `title` span [5, 12]; `connector` USB-C raw `USB-C` field `title` span [13, 18]; `length_m` 2.0 m raw `2 meters` field `bullet` span [0, 8]; `extractor` `rules`; `confidence` null | `tests/unit/constraints/test_product_rules.py::test_p001_attribute_rows [unit, fixture]` |
| E05-REQ-18 | Extract every `esci_tiny` product, and a fixture ESCI product titled `USB-C Cable $19.99` | No `price_usd` row in any output | `tests/unit/constraints/test_product_rules.py::test_no_price_row_on_esci [unit, fixture]` |
| E05-REQ-19 | Run the product-extraction command on the `esci_tiny` catalog; then on the real US catalog after the ESCI download approval | Fixture: `data/processed/attributes/<extractor_version>.parquet` holds rows for P001 and P002, and `run.json` holds `run_id`, `command`, `config_sha256`, `seed`, `catalog_sha256`, `hardware`; real catalog: the same files plus row and product counts in `run.json` | `tests/data/test_attribute_store.py::test_store_written_with_run_record [data, fixture]`; `tests/data/test_attribute_store.py::test_store_on_real_catalog [data, needs_data, slow]` |
| E05-REQ-20 | Evaluate Q-LAPTOP against L-699 | All four constraints `satisfied` (RAM 16 ≥ 16, SSD 512 ≥ 512, $699 < $800, touchscreen false) | `tests/unit/constraints/test_evaluator.py::test_worked_example_all_satisfied [unit]` |
| E05-REQ-21 | Evaluate Q-CABLE against P002 (65W); Q-CASE against C-RING | `power_w >= 100` is `violated` (65 < 100); `feature:ring = false` is `violated` | `tests/unit/constraints/test_evaluator.py::test_failing_value_is_violated [unit]` |
| E05-REQ-22 | Evaluate Q-CABLE against K-NOWATT; Q-LAPTOP price against L-ESCI; Q-CASE against C-PLAIN | Each is `unknown` with `product_value` null and `evidence_field` null; none is `satisfied` | `tests/unit/constraints/test_evaluator.py::test_missing_evidence_is_unknown [unit]` |
| E05-REQ-22 (ESCI price, O-05) | Extract all `esci_tiny` products, then evaluate `price_usd < 800` on each | Every one of the 7 products reads `unknown` for price | `tests/unit/constraints/test_evaluator.py::test_price_always_unknown_on_esci [unit, fixture]` |
| E05-REQ-23 | Target `power_w` 100 against product 100 and 65; `connector in {USB-C, Lightning}` against USB-C and USB-A; `compatible_with iPhone 15` against [`iPhone 15`, `iPhone 15 Pro`], [`iPhone 14`] and no list | 100: `>=` S, `>` V, `<=` S, `<` V, `=` S, `!=` V; 65: `>=` V, `>` V, `<=` S, `<` S, `=` V, `!=` S; `in`: S, V; `compatible_with`: S, Unknown, Unknown | `tests/unit/constraints/test_evaluator.py::test_every_operator [unit]` |
| E05-REQ-24 | Serialize every state from the rows above; construct a state from `maybe` | Only `satisfied`, `violated`, `unknown` appear; `maybe` raises `ValueError` | `tests/unit/constraints/test_evaluator.py::test_three_lowercase_states_only [unit]` |
| E05-REQ-25 | Q-LAPTOP against L-ESCI (S, S, Unknown, S); Q-COMPOUND against P001 (S, S) and P002 (V, S) | L-ESCI `eligible` true; P001 `eligible` true; P002 `eligible` false | `tests/unit/constraints/test_evaluator.py::test_eligible_means_no_violated [unit]` |
| E05-REQ-26 | Same three candidates | L-ESCI 3 / 1 / 0; P001 2 / 0 / 0; P002 1 / 0 / 1 (`n_satisfied` / `n_unknown` / `n_violated`) | `tests/unit/constraints/test_evaluator.py::test_state_counts [unit]` |
| E05-REQ-27 | L-699 RAM check with neural probs {satisfied 0.1, violated 0.8, unknown 0.1} passed in | `state` stays `satisfied`; the probs appear only under `neural_constraint_probs` | `tests/unit/constraints/test_evaluator.py::test_neural_probs_never_overwrite_state [unit]` |
| E05-REQ-28 | Evaluate Q-COMPOUND against P001, P002, K-NOWATT twice | The two serialized results are byte-identical | `tests/unit/constraints/test_evaluator.py::test_repeatable_result [unit]` |
| E05-REQ-29 | Evaluation run of Q-CABLE over P001, P002, K-NOWATT | `metrics.json` holds Unknown rate 0.333333 (1 of 3) for `power_w` | `tests/unit/constraints/test_evaluator.py::test_unknown_rate_per_attribute [unit, fixture]` |
| INV-6 | Query normalizer on `Phone case without ring, not 100W, no 6.6 ft cable` | Output keeps `without`, `not`, `no`, `100W` and `6.6 ft` | `tests/unit/constraints/test_query_rules.py::test_query_normalizer_keeps_signal [unit]` |

Verify: run `uv run pytest -m "not needs_data and not slow and not gpu and not bench" tests/unit/constraints tests/data/test_attribute_store.py`: Q-LAPTOP parses to the ARCHITECTURE §3 JSON, `1TB` reads 1,000 GB, `6.6 ft` reads 2.01 m, L-699 is all Satisfied, a missing wattage reads Unknown, price on ESCI reads Unknown, C-RING is Violated, and the 65W cable fails `power_w >= 100`.

## References

- parent — docs/bmad/initiative-substituterank/tickets/epic-constraint-intelligence-and-challenge-set/epic-constraint-intelligence-and-challenge-set.md, section Requirements
- design — docs/ARCHITECTURE.md, sections 3, 3.1, 3.2
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md (AD-3, AD-4), Test architecture
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md (CT-03, CT-06, CT-07, CT-08, CT-11)
- plan — docs/plans/TRAINING_PLAN.md, section 6

## Notes

- Assumption: the epic Assumptions on bare quantities (`>=`), default `hard` true, GiB/TiB, 2.01168 m and `compatible_with` without the target (Unknown) apply here unchanged.
- Assumption: `price_usd` and `feature:<term>` booleans are registry entries in `configs/attributes.yaml` v0; ARCHITECTURE §3.1 lists neither, but CT-06 draws every attribute from the registry (see SC-E05-2 in the epic Notes). The C-RING and C-PLAIN rows depend on this.
- Assumption: C-PLAIN reads Unknown, not Satisfied, for `feature:ring = false`, because a title that does not mention a ring is no evidence of absence (INV-13).
- Assumption: Q-NONE has `category` null; the category vocabulary is fixed in this epic's arch-epic.
- Open question: The operator set beyond `>=`, `<`, `=`, the `span` field and lowercase wire states are spine assumptions (epic Notes); E05-REQ-23 and E05-REQ-24 test the spine set until the arch-epic confirms it.
- Open question: OQ-10 / SC-10 — whether E03's experiment C pulls this story into S2 stays with the owner and Winston (epic Notes).
- High-risk check beyond the criteria: before closing, the owner reads ten real ESCI products' extracted rows from the real attribute store against their text and records the result in the evidence docs.
- Decision (2026-12-22): Build the simplest design that meets CT-06/07/08. The schema registry is the plain dict from `configs/attributes.yaml`; `feature:<term>` names resolve to one `feature:*` boolean entry whose `terms` list says which features products get rows for. A small unit table in `constraints/units.py` replaces `pint` (no new dependency). Query and product extractors are clause-scoped regexes over `normalize_text` output. The evaluator is a pure function over CT-07 rows. A missing row is Unknown, and so is a scalar attribute whose rows disagree. List types take the union of their rows, and `compatible_with` without the target is Unknown, never Violated. Neural probabilities ride in `neural_constraint_probs`. The store keeps `value` as JSON text in parquet so mixed types share one column.
- Decision (2026-12-22): The rule query extractor does not turn a connector word in the product noun ("usb-c cable") into a constraint. Doing so would add a third hard check to Q-COMPOUND, which contradicts the 2 / 0 / 0 and 1 / 0 / 1 counts in E05-REQ-26. Connector and `compatible_with` query rules, plus `soft_score_adjustment`, are left to stories 2 and 4 (ranking is out of scope here). Comma thousands parse only in prices.
