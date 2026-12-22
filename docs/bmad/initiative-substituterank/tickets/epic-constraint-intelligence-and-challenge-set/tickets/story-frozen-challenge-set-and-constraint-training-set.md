---
id: 3
type: story
title: "Frozen challenge set and constraint training set"
parent: epic-constraint-intelligence-and-challenge-set
covers: [E05-REQ-60, E05-REQ-61, E05-REQ-62, E05-REQ-63, E05-REQ-64, E05-REQ-65, E05-REQ-66, E05-REQ-67, E05-REQ-68, E05-REQ-69]
okrs: [OKR-5]
invariants: [INV-2, INV-4, INV-10, INV-11, INV-22]
context: [docs/plans/TRAINING_PLAN.md, docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md]
after: [2]
refined: false
hitl: true
risk: high
---

# Frozen challenge set and constraint training set

## Description

The final attribute schema becomes a new schema version, the challenge set grows to 500–1,000 reviewed items under it and the final guidelines, and the S4 version is frozen with its hash and κ (or null with its reason). A disjoint weak-label and counterfactual training set, drawn only from `train`, goes to E04's constraint head (E04 4.3). Person steps: the owner reviews every new item; if O-10 says so, a second annotator labels a sample of about 100 items.

## Requirements

- **E05-REQ-60 — Final schema version:** WHEN the final attribute schema is adopted in S4, the registry shall publish it as a new schema version.
- **E05-REQ-61 — S4 set size:** WHEN the S4 version is frozen, the freeze manifest shall record its reviewed item count against the 500–1,000 target.
- **E05-REQ-62 — Agreement:** IF a second annotator reviews a sample, THEN the freeze tool shall record Cohen's κ on that sample in the freeze manifest.
- **E05-REQ-63 — No second annotator:** IF no second annotator exists, THEN the freeze tool shall record κ as null with its reason.
- **E05-REQ-64 — Weak-label content:** WHEN the constraint training set is built, it shall hold parsed queries, extracted attributes, evaluator states and training-portion counterfactual pairs.
- **E05-REQ-65 — Train split only:** The constraint training-set builder shall draw queries only from the CT-04 `train` split.
- **E05-REQ-66 — Disjoint from challenge:** The constraint training-set builder shall exclude every (query, product) pair present in any challenge-set version.
- **E05-REQ-67 — Unseen-product leakage:** IF a constraint training row holds an unseen-product test product, THEN the leakage test shall fail the build.
- **E05-REQ-68 — Untracked training set:** The constraint training-set builder shall write its output outside `data/challenge_sets/` to a git-ignored path.
- **E05-REQ-69 — Hand-off contract:** The constraint training set shall follow the OQ-6 hand-off contract agreed with E04.

## Invariants & Boundaries

- Binding invariants: `INV-2` (only `train` queries feed the training set, E05-REQ-65), `INV-4` (unseen products stay unseen, E05-REQ-67), `INV-10` (challenge items never train, E05-REQ-66), `INV-11` (the S4 set is a new version; `v0` stays byte-identical), `INV-22` (the freeze and the build carry CT-11 records).
- Must not change: story 2's frozen `v0` files, freeze tool rules and guard; story 1's evaluator states.
- Must not do: train E04's constraint head (E04 4.3); the neural extractor (story 4).

## Verification

Fixture inputs: story 2's seven-item `tests/fixtures/challenge/` set frozen as `v0`; E01's `esci_tiny` split manifest (train queries 1–4, test queries 5–6, its validation queries and its unseen-product list); story 1's constraint rows. Agreement fixture: ten `gold_eligible` labels, annotator A `1 1 1 1 1 1 0 0 0 0`, annotator B `1 1 1 1 1 0 0 0 0 1`.

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E05-REQ-60 | Register a final schema file as `v1` beside `v0` | The registry lists `v0` and `v1`; new CT-06 and CT-07 records cite `v1`; `v0` items still load under `v0` | `tests/unit/constraints/test_schema.py::test_final_schema_is_new_version [unit]` |
| E05-REQ-61 | Freeze the seven-item fixture as the S4 version; then the real S4 set | Fixture manifest: `n_items` 7 with the 500–1,000 target recorded and marked not met; real: the reviewed count as measured | `tests/gates/test_challenge_freeze.py::test_s4_manifest_records_count_vs_target [gate]`; owner freeze (hitl) |
| E05-REQ-62 | Freeze with the agreement fixture | Manifest κ 0.583333 (p_o 0.8, p_e 0.52), sample size 10 | `tests/gates/test_challenge_freeze.py::test_kappa_recorded [gate]` |
| E05-REQ-63 | Freeze with no second-annotator file | Manifest κ null with a non-empty reason naming O-10 | `tests/gates/test_challenge_freeze.py::test_kappa_null_with_reason [gate]` |
| E05-REQ-64 | Build the training set on the fixture | Each row holds a CT-06 parse, CT-07 attributes, CT-08 states; counterfactual rows carry both item ids; counterfactual ids never match a challenge `item_id` | `tests/data/test_constraint_training_set.py::test_rows_hold_weak_label_fields [data, fixture]` |
| E05-REQ-65 | Build on the fixture manifest | Only train queries appear; no validation query and no test query 5 or 6 | `tests/data/test_constraint_training_set.py::test_train_split_only [data, fixture]` |
| E05-REQ-66 | The `v0` fixture holds (`usb-c cable at least 100W`, K-100); build on candidates that include that pair | The pair is absent; the build record counts 1 excluded pair | `tests/gates/test_challenge_never_trains.py::test_training_set_disjoint_from_challenge [gate]` |
| E05-REQ-67 | Inject a row whose product is on the unseen-product list | The leakage test fails, naming the product id | `tests/data/test_leakage.py::test_constraint_training_set_has_no_unseen_product [data, fixture]` |
| E05-REQ-68 | Build on the fixture; then a config pointing the output inside `data/challenge_sets/` | Output path is outside `data/challenge_sets/` and `git check-ignore` matches it; the second config is refused before writing | `tests/gates/test_challenge_never_trains.py::test_training_set_untracked_path [gate]` |
| E05-REQ-69 | Validate the fixture build against the OQ-6 contract file | Blocked until OQ-6 is settled; then every row passes the contract's schema and confidence cut-off | `tests/data/test_constraint_training_set.py::test_rows_match_handoff_contract [data, fixture]` |
| INV-11 | After the S4 freeze | `v0` item file and manifest bytes equal their story 2 hashes | `tests/gates/test_challenge_freeze.py::test_one_byte_edit_fails [gate]` |
| INV-4 (real data) | Build on the real `train` split after the ESCI approval | Leakage test passes on the real build; row counts recorded in the CT-11 record | `tests/data/test_leakage.py::test_real_constraint_training_set [data, needs_data, slow]` |

Verify: after the owner reviews and freezes the S4 version, its manifest lists item count, item and guidelines hashes and κ (or null with its reason), and `uv run pytest -m gate tests/gates/test_challenge_never_trains.py` shows zero (query, product) pairs shared between the training set and any challenge version.

## References

- parent — docs/bmad/initiative-substituterank/tickets/epic-constraint-intelligence-and-challenge-set/epic-constraint-intelligence-and-challenge-set.md, section Requirements
- plan — docs/plans/TRAINING_PLAN.md, sections 5.3, 6
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md (CT-04, CT-11, CT-16)

## Notes

- Unknown: OQ-6 — the hand-off format and confidence cut-off E04's constraint head accepts (Winston with E04/E05, by S4 start). It gates E05-REQ-64 and E05-REQ-69 and is the entry's `unknown`.
- Open question: O-10 — owner alone or owner plus a second annotator on about 100 items; E05-REQ-62 and E05-REQ-63 cover both answers.
- Open question: final attribute schema and operator set (epic Notes, this epic's arch-epic at S4 start).
- Assumption: the training set path is under `data/processed/` (git-ignored); the exact path comes from the arch-epic.
- High-risk check beyond the criteria: the owner reads 20 random training rows against their source products before the hand-off to E04.
- Decision (2026-12-22): Simplest design that meets CT-04/CT-16 and INV-10, built ahead of story 2's measurement rows because this story's freeze and exclusion need its challenge tooling (E05-REQ-39 … REQ-47, REQ-49). Three modules in `src/substituterank/constraints/`: `challenge.py` (CT-16 item check, generator, blind review sheet and its reader, second-annotator sample), `freeze.py` (freeze, hash check, CT-04 pointer, Cohen's κ) and `training_set.py` (weak-label and counterfactual rows). Config: `configs/challenge.yaml`. No model output is needed: candidate pools are a real query's ESCI judged products or, for templates, catalog products whose title holds the template keyword, so no optional B4/teacher-score input exists. Draft guidelines: `docs/CHALLENGE_GUIDELINES.md`.
- Decision (2026-12-22): Real challenge queries come from `validation` only. Train queries would trip the trainers' INV-10 query check (`check_challenge` stops the bi-encoder on any match), and the test splits stay closed until S6 (INV-3); no ESCI label is read. Templates whose normalized text equals a train query are dropped. Owner check: confirm validation as the real-query source (open decision; alternative: templates only).
- Decision (2026-12-22): One pooled, blind sheet for both versions (`data/audit/challenge/review.csv`, git-ignored, ordered round-robin by type so the first ~200 items cover all seven types). One row per (item, candidate, hard constraint); the owner writes satisfied / violated / unknown, or reject to drop the item; an all-blank item is pending and `--drop-pending` leaves it out. `v0` (story 2's ~200-item slice) and the S4 version are frozen from the same sheet; S4 uses `--base v0`, so it carries `v0` and the trainers' single CT-04 pointer still covers every reviewed item. The constraint training-set builder excludes pairs from every version under `data/challenge_sets/`.
- Decision (2026-12-22): The freeze file stays `FREEZE.json` (the name the trainers' and P-D readers already use), with `version`, `n_items`, `sha256`, `guidelines_file`/`guidelines_sha256`, `frozen_at`, `agreement` (κ on `gold_eligible` per (item, candidate), or null with an O-10 reason), `n_items_target` and `base_version`. The CT-04 `challenge` entry gets `freeze_manifest`, `freeze_manifest_sha256` and `version`. `split_manifest_sha256` now hashes that entry at its unpublished value (`split.py`), so publishing the pointer leaves every earlier run record's split hash valid; the real manifest's hash is unchanged (checked).
- Decision (2026-12-22): Counterfactual pairs are two one-candidate items with the same gold constraints whose products' CT-07 rows differ in exactly one attribute and share at least one other (so two cables with nothing else extracted do not count). Item rule relaxed from "meet or violate each condition" to: at least one all-satisfied candidate and at least one violator (one per constraint first); with Unknowns and no violator the item is `missing`. Price constraints never enter (O-05 recommendation). Compatibility has no rule extractor yet, so its templates give the constraint and the title only picks candidates; the drafts stay Unknown and the owner labels them.
- Decision (2026-12-22): Final schema versions (E05-REQ-60) are separate `configs/attributes*.yaml` files; `schema.load_registry_version` reads one, and an item is checked under the schema its `gold_constraints.schema_version` names. No `v1` file is written: the final schema is an open owner decision.
- Decision (2026-12-22): The constraint training set is JSONL at `data/processed/constraint_training/rules-v0.jsonl` (git-ignored; the builder refuses `data/challenge_sets/` and any tracked repository path). E05-REQ-69's test stays skipped until OQ-6 is settled; no confidence cut-off is applied (rule rows have none). Real build, as a check only, into a temporary folder on 2026-12-22: 3,766 parsed train queries, 93,157 pair rows (states 9,100 satisfied / 2,187 violated / 86,676 unknown), 310 counterfactual rows, 0 challenge pairs excluded (nothing frozen), 7 s, 0.8 GB RSS. It must be rebuilt after the S4 freeze; the high Unknown share is input for OQ-6.
- Owner checks (D-024): (1) approve or edit `docs/CHALLENGE_GUIDELINES.md`; (2) review `data/audit/challenge/review.csv`; (3) freeze `v0` and then the S4 version with the commands in `freeze.py`; (4) decide O-10 (second annotator) and OQ-6; (5) read 20 training rows before the hand-off to E04.
- Decision (2026-12-22): OQ-6 v1 is provisional (D-027). Pair rows carry `constraint_label` (pair-level state from the hard CT-08 checks, or null), and the run record carries `handoff_schema_version: 1`. `test_rows_match_handoff_contract` now checks the label against E04's `pair_state`. Placing Head 2 output in the SearchPipeline waits on the per-check vs pair question and REQ-63.
