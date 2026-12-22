---
id: 4
type: story
title: "Neural extractor measured against the rule extractor"
parent: epic-constraint-intelligence-and-challenge-set
covers: [E05-REQ-70, E05-REQ-71, E05-REQ-72, E05-REQ-73, E05-REQ-74, E05-REQ-75, E05-REQ-76, E05-REQ-77, E05-REQ-78, E05-REQ-79, E05-REQ-80, E05-REQ-81, E05-REQ-82, E05-REQ-83]
okrs: [OKR-6]
invariants: [INV-2, INV-4, INV-6, INV-22, INV-24]
context: [docs/plans/TRAINING_PLAN.md, docs/RESEARCH_FOUNDATION.md, docs/plans/BUILD_PLAN.md, docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md]
after: [2, '3.2']
refined: false
hitl: true
risk: medium
plan_checkpoint: true
---

# Neural extractor measured against the rule extractor

## Description

A DeBERTa-v3 BIO tagger for queries and product text, with operator and polarity per span, is smoke-tested on CPU, trained on RunPod and compared with story 1's rule extractor on the held-out set from story 2; the one with the higher validation span F1 serves the `extract` stage, with the rule extractor as fallback. It waits on E03 3.2, which opens the first RunPod run. Person steps: the owner decides O-06, approves each download (checkpoint, MAVE, WDC-PAVE) and the pod cost estimate.

## Requirements

- **E05-REQ-70 — BIO tags:** The neural attribute extractor shall label query and product tokens with BIO attribute tags.
- **E05-REQ-71 — Operator and polarity:** The neural attribute extractor shall assign an operator and a polarity to each extracted span.
- **E05-REQ-72 — Same contracts:** The neural extractors shall emit CT-06 and CT-07 records with `extractor` set to `neural` and a confidence.
- **E05-REQ-73 — Pinned backbone:** The extractor trainer shall start from a DeBERTa-v3-small or -base checkpoint pinned by revision in its CT-09 manifest.
- **E05-REQ-74 — LLM drafts train only:** IF an LLM-drafted pre-annotation appears in evaluation or challenge data, THEN the data check shall fail the build.
- **E05-REQ-75 — MAVE leakage:** WHERE O-06 approves the MAVE subset, the training-set builder shall drop every MAVE row whose ASIN is in the unseen-product test.
- **E05-REQ-76 — WDC-PAVE evaluation:** WHERE the owner approves the WDC-PAVE download, the extraction evaluation shall report extraction and normalization scores on WDC-PAVE.
- **E05-REQ-77 (OKR-6) — Neural vs rule:** WHEN neural training finishes, the evaluation shall report span F1 per attribute for both extractors on the same held-out set.
- **E05-REQ-78 — Reason documented:** IF the neural extractor does not beat the rule extractor on held-out span F1, THEN the run report shall document the reason.
- **E05-REQ-79 — Extractor selection:** The `extract` stage shall use the extractor with the higher validation span F1, named in the run record.
- **E05-REQ-80 — Rule fallback:** IF the neural extractor fails to load or raises an error, THEN the `extract` stage shall use the rule extractor.
- **E05-REQ-81 — CPU smoke:** The extractor trainer shall pass a CPU smoke run on a tiny randomly initialized model without network access.
- **E05-REQ-82 — Resume:** WHEN a training run stops before its last step, the extractor trainer shall resume from its last checkpoint.
- **E05-REQ-83 — Pod record:** WHEN the extractor trains on a RunPod pod, the CT-11 run record shall hold GPU type, hours, price, pre-estimate and shutdown flags.

## Invariants & Boundaries

- Binding invariants: `INV-2` (checkpoint and extractor chosen on validation span F1, E05-REQ-79), `INV-4` (MAVE rows with unseen-test ASINs dropped, E05-REQ-75), `INV-6` (the tokenizer input keeps numbers, units and negation words), `INV-22` (the run record, E05-REQ-83), `INV-24` (no download, pod start or paid compute without approval).
- Must not change: story 1's rule extractor output and story 2's held-out annotation files; the evaluator owns every state (AD-3).
- Must not do: MAVE at scale or the WDC-PAVE normalization study (epic-stretch-extensions).

## Verification

Fixture inputs: a tiny randomly initialized DeBERTa-shaped tagger and hand-written tokenizer in `tests/fixtures/tiny_tagger/` (no download); story 1's queries; the story 2 fixture held-out set; a fixture MAVE file with ASINs B0UNSEEN01 (on the `esci_tiny` unseen-product list) and B0SEEN0001. Seed 13. Real rows run after the owner's approvals.

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E05-REQ-70 | Decode tokens `at least 16 GB RAM` with tags `O O B-RAM I-RAM I-RAM`; run the tiny tagger on the same tokens | One `ram_gb` span covering `16 GB RAM`; the tagger returns one tag per token from the schema's B-/I-/O vocabulary | `tests/unit/models/test_attribute_extractor.py::test_bio_decode_and_tag_vocabulary [unit]` |
| E05-REQ-71 | Decode spans for `at least 16GB RAM` and `not touchscreen` with stub head outputs | `>=` with polarity positive; `=` with polarity negative | `tests/unit/models/test_attribute_extractor.py::test_span_operator_and_polarity [unit]` |
| E05-REQ-71 (failure) | A stub head output with an operator outside the CT-06 set | The decoder rejects the span with an error naming the operator | `tests/unit/models/test_attribute_extractor.py::test_unknown_operator_rejected [unit]` |
| E05-REQ-72 | Tiny tagger output for Q-LAPTOP and P001; a record with confidence null | CT-06 and CT-07 records with `extractor` `neural` and confidence in [0, 1]; the null-confidence record fails schema validation | `tests/unit/models/test_attribute_extractor.py::test_neural_records_follow_contracts [unit]` |
| E05-REQ-73 | Trainer config with `microsoft/deberta-v3-small` and a 40-hex revision; a config without a revision | The CT-09 manifest records the checkpoint and revision; the second config stops before any download, naming the revision key | `tests/training/test_train_attributes.py::test_backbone_pinned_by_revision [smoke]` |
| E05-REQ-74 | An evaluation file and a challenge item with `origin` `llm_draft`; a training file with the same row | Both evaluation and challenge cases fail the data check, naming file and row; the training file passes | `tests/gates/test_llm_drafts_train_only.py::test_llm_draft_outside_training_fails [gate]` |
| E05-REQ-75 | Fixture MAVE file with MAVE enabled; then disabled | Enabled: B0UNSEEN01 rows dropped, B0SEEN0001 kept, drop count recorded; disabled: no MAVE row read | `tests/data/test_leakage.py::test_mave_unseen_asins_dropped [data, fixture]` |
| E05-REQ-76 | Extraction evaluation with WDC-PAVE enabled on a fixture sample; then disabled | Enabled: report holds WDC-PAVE extraction and normalization scores; disabled: report states the WDC-PAVE section was not run, with its reason | `tests/unit/challenge/test_extraction_eval.py::test_wdc_pave_section [unit, fixture]` |
| E05-REQ-77 (OKR-6) | Fixture predictions from both extractors on one held-out set; then a pair with different held-out hashes; then the real run | Fixture: per-attribute span F1 for `rules` and `neural` citing one held-out hash; different hashes fail the report build; real: values as measured | `tests/unit/challenge/test_extraction_eval.py::test_both_extractors_same_held_out_set [unit, fixture]`; real reading: manual run (owner-approved) |
| E05-REQ-78 | Stub F1 with neural not above rules; with and without a `reason` entry | With reason: the report shows it; without: the report build fails | `tests/unit/challenge/test_extraction_eval.py::test_reason_required_when_neural_not_better [unit]` |
| E05-REQ-79 | Stub validation F1 `rules` 0.60, `neural` 0.70; then swapped | `extract` uses `neural`, then `rules`; `run.json` names the selected extractor and both validation F1 values | `tests/integration/test_pipeline_constraints.py::test_extractor_selected_by_validation_f1 [integration, fixture]` |
| E05-REQ-80 | Neural checkpoint path missing; neural stub raises at call time | Both searches return a parse with `extractor` `rules` | `tests/integration/test_pipeline_constraints.py::test_rule_fallback_on_neural_failure [integration, fixture]` |
| E05-REQ-81 | Smoke run: tiny tagger, 4 steps on 2 fixture sentences, sockets blocked | Run completes, loss is finite, a checkpoint is written, no network call | `tests/training/test_train_attributes.py::test_cpu_smoke_run [smoke]` |
| E05-REQ-82 | Stop the smoke run after step 2 of 4, resume; compare with an uninterrupted run | Resume starts at step 3; final weights equal the uninterrupted run's; on a pod the same check passes with CUDA | `tests/training/test_train_attributes.py::test_resume_from_checkpoint [smoke]`; `tests/training/test_train_attributes.py::test_resume_on_gpu [gpu]` |
| E05-REQ-83 | A fixture pod `run.json`; a copy without `pod_terminated` | The first holds `gpu_type`, `pod_hours`, `hourly_price_usd`, `cost_usd`, `pre_estimate_usd`, `pod_terminated`, `volume_deleted`; the copy fails run-record validation | `tests/gates/test_run_record.py::test_pod_fields_required [gate]` |
| INV-6 | Tokenize `Phone case without ring, 100W, 6.6 ft` with the fixture tokenizer | Tokens keep `without`, `100W` (or `100` and `W`) and `6.6` and `ft` | `tests/unit/models/test_attribute_extractor.py::test_tokenizer_keeps_signal [unit]` |

Verify: after the owner-approved RunPod run, the run report lists span F1 per attribute for both extractors on the same held-out set, names the selected extractor and its validation reason, and the run record holds GPU type, hours, price, pre-estimate and shutdown flags.

## References

- parent — docs/bmad/initiative-substituterank/tickets/epic-constraint-intelligence-and-challenge-set/epic-constraint-intelligence-and-challenge-set.md, section Requirements
- plan — docs/plans/TRAINING_PLAN.md, sections 6, 8.1, 9
- research — docs/RESEARCH_FOUNDATION.md, sections 3, 4
- plan — docs/plans/BUILD_PLAN.md, section 3.1
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md (AD-3, AD-21), Test architecture
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md (CT-06, CT-07, CT-09, CT-11)

## Notes

- Open question: O-06 — MAVE subset with access request, or own labels plus WDC-PAVE evaluation; decided in S4 after the rule-extractor F1 (epic Notes).
- Open question: shared or separate backbone for query and product extractors (spine deferred decision, this epic's arch-epic at S4 start).
- Assumption: E05-REQ-79's selection runs on a validation portion of the held-out annotations, and E05-REQ-77 reports on its held-out portion; the split of the owner-annotated set comes from the arch-epic.
- Assumption: the stub F1 values 0.60 and 0.70 are fixture inputs, not measurements.
- Decision (2026-12-22): Code lives in `constraints/` (`neural_extractor.py`: word split, tag vocabulary, BIO decode, tagger, CT-06/CT-07 records; `train_extractor.py`: trainer), not in the spine's `models/attribute_extractor.py` and `training/train_attributes.py`, because another agent owned `training/` while this story was built. Test files follow the Verification table paths. Moving the two modules later is a rename only.
- Decision (2026-12-22): One shared backbone for queries and product text (spine deferred decision). It means one run and one artifact. Split it only if per-side F1 shows interference. CT-09's `role` enum has no shared role, so the manifest writes `role: query_extractor` and `roles: [query_extractor, product_extractor]`.
- Decision (2026-12-22): The model works on words, not subwords. A signal-preserving word split (`6.6`, `1,000` and `without` stay whole; `100W` becomes `100` + `W`, INV-6) feeds the tokenizer with `is_split_into_words`. Three linear heads sit on each word's first subtoken: BIO tag, operator (the closed CT-06 set) and polarity. A span takes its operator and polarity from its first word. Tag names are the schema attribute names (`B-ram_gb`, and `feature` for `feature:*`), so the Verification row's `B-RAM` is written as `B-ram_gb` and no alias table is needed.
- Decision (2026-12-22): AD-3 holds. The model only finds spans. `constraints/` code reads each span's value and unit with the rule unit grammar (`span_value`) and drops a span whose value it cannot read. Hard vs soft reuses the rule clause split and soft markers. Negative polarity gives `value: false` on a boolean or `!=` on another type, and the attribute goes into `exclusions`. Confidence is the mean top-tag probability over the span's words.
- Decision (2026-12-22): `parse_query` takes `extractor` and `extractor_version` from the extractor object's `name` and `version` (default rules, so rule output is unchanged). `extract_product` gains `name` and `version` keywords. `ConstraintStage` gains `fallback` (rules: a failed neural parse is re-parsed by rules and marked `fallback_from: neural`) and `selection`. `stage.select_extractor(validation_f1, load_neural)` serves neural only when its validation F1 is strictly higher, and serves rules on a load error, which it records.
- Decision (2026-12-22): Training data is the rule extractor's spans on `train` queries and on one judged US title per train query (weak labels, TRAINING_PLAN §6.4), capped at `max_lines_per_side` lines with spans plus 30% span-less lines. Owner training sheets (`training_files`) are optional; LLM drafts are allowed only there. MAVE (O-06) is off and its file is never opened. Challenge queries and candidates are dropped (INV-10), and the unseen-product check runs on every title and MAVE id (INV-4). Expected consequence: trained only on rule labels, the tagger can at best copy the rules on held-out span F1, so REQ-78's reason is the likely outcome unless the owner adds annotated training lines.
- Decision (2026-12-22): Owner-annotated lines are split by a SHA-256 of the line id into `validation` (checkpoint and extractor choice, INV-2) and `heldout` (the reported F1), with `selection.validation_fraction: 0.5`. The split needs no seed and stays stable when lines are added. Checkpoints are chosen on pooled micro span F1 (both sides). The comparison picks the extractor per side on validation micro F1: the query side feeds `extract`, the product side feeds a later attribute store. A reason is required for any side where neural does not beat the rules on held-out micro F1. Story 2's `extraction_eval run` (rules, all lines) is unchanged apart from the new `llm_draft` refusal.
- Decision (2026-12-22): WDC-PAVE (REQ-76) reads a JSONL of pairs mapped to this schema (`{id, text, attribute, value, normalized}`). Extraction counts exact value-text matches per attribute; normalization runs the unit grammar on the gold value text. Until a download is approved, the section reads `not_run` with its reason. MAVE uses the same mapped shape (`{id: ASIN, text, spans}`). Mapping either raw dataset is post-approval work.
- Decision (2026-12-22): Planned platform: local CPU, not RunPod. This changes the story text ("trained on RunPod"). Reason: a DeBERTa-v3 tagger over ~20k short lines is CPU-sized (estimate below), costs USD 0, and the per-run cap is better kept for E04 and E06. No pod job is written. If the owner wants one, it can be written after the CPU smoke, because the pod guard needs a measured `seconds_per_step`. REQ-83 is satisfied by reuse: the trainer writes `compute_record`, whose RunPod fields the gate checks.
- Decision (2026-12-22): Proposed backbone: `microsoft/deberta-v3-base` at revision `8ccc9b6f36199bec6961081d44eb72fb3f7353f3`, which is already local in `models/deberta-v3-base-pretrained` (downloaded under D-024 for E04). No new download is needed, and `downloads.approved_by` stays null. Alternative: `microsoft/deberta-v3-small` at revision `a36c739020e01763fe789b4b85e2df55d6180012` (main, 2022-09-26, read from the Hub API metadata on 2026-12-22, nothing downloaded). It is about 2× faster on CPU but needs a download and the owner's approval.
- Build status (2026-12-22): Built and fixture-tested: every CI row of the Verification table, plus an end-to-end fixture test of `train` (rule-labelled esci_tiny lines, validation-portion selection, CT-09 artifact) and of `extraction_eval compare`. The default selection passes (644 passed, 2026-12-22). Not run: the GPU resume row (`test_resume_on_gpu`, skips without CUDA), the real training run and the real comparison. Both wait on the owner's held-out annotations (`data/audit/extraction/heldout.jsonl`). Two Verification fixtures deviate: esci_tiny ids are `P00x`, so the MAVE test adds `B0UNSEEN01` to the esci_tiny unseen list (`tests/fixtures/mave_tiny/`), and the tag name is `B-ram_gb` (see above).
- Estimate (2026-12-22, arithmetic, not measured): ~67k train queries; ~6% parse with a constraint (D-026), giving ~4.5k query lines with spans plus ~2k empty. Title lines with spans are capped at 10k, plus ~4.3k empty. That is ~21k lines, ~650 steps per epoch at batch 32, ~1,300 steps for 2 epochs. At an assumed 1.5–3 s/step for deberta-v3-base on 6 threads, the run takes 0.5–1.1 h and ~4–5 GB RAM; the small model takes about half. No timing probe was run because a long CPU job held ~5 cores. The smoke rung (`max_steps: 20`) gives the measured s/step before the pilot. A pod alternative, for reference only: ~USD 0.3 on an RTX A5000 including setup.
- Run order once inputs exist (all local CPU, USD 0): (1) `uv run python -m substituterank.constraints.extraction_eval sample --config configs/extractor.yaml --n 100`; the owner annotates and marks `annotated: true`. (2) Smoke: set `train.max_steps: 20` and `selection.enabled: false`, then run `OMP_NUM_THREADS=6 USE_HUB_KERNELS=0 HF_HUB_OFFLINE=1 uv run python -m substituterank.constraints.train_extractor --config configs/extractor.yaml 2>&1 | tee experiments/extractor-smoke.log`, and record s/step. (3) Pilot: restore `max_steps: null` and `selection.enabled: true`, then run the same command, teeing to `extractor-pilot.log`. (4) `uv run python -m substituterank.constraints.extraction_eval compare --config configs/extractor.yaml [--reason "..."]`. (5) Wire the selection into B6 (S5, below).
- Hand-off (2026-12-22): Outside this story's files: `evaluation/b6_report.py` should build its `ConstraintStage` through `select_extractor`, reading the validation F1 from the compare run's `validation_micro_f1.query`, with `fallback=extract_query_rules`, and pass `extractor_selection` into `write_run` (today the integration test passes it through `extra`). A neural attribute store (CT-07 via `NeuralExtractor.product_rows`, color field not tagged) is S5 work.
- Owner question (2026-12-22): O-06. Recommend no MAVE for S4. Read the rule-label tagger against the rules first, then decide MAVE versus a few hundred owner-annotated training lines (`training_files`).
- Owner question (2026-12-22): Which backbone: deberta-v3-base (local, recommended) or deberta-v3-small (needs a download and approval)?
- Owner question (2026-12-22): Span convention in the held-out sheet. The rules put the operator phrase in a numeric span and leave out the attribute noun (`at least 100w`; story 2's fixture follows this). The Verification row's example (`16 GB RAM`) does the opposite. Exact-match F1 depends on this. Recommend writing the rule convention into the annotation guide.
- Owner question (2026-12-22): Held-out size. 100 queries plus 100 titles split 50/50 leaves ~50 lines per side per portion, so the F1 values will be noisy. Recommend `sample --n 200`, or accept a 0.5 split with wide error bars.
- Owner question (2026-12-22): WDC-PAVE download (REQ-76): approve now or defer? The section reports `not_run` until then.
