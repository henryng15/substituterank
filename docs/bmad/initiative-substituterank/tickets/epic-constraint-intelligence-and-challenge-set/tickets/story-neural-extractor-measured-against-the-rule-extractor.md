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
