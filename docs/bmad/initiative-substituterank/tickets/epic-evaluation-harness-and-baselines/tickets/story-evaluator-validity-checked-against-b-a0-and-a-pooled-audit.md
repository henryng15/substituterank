---
id: 3
type: story
title: "Evaluator validity checked against B-A0 and a pooled audit"
parent: epic-evaluation-harness-and-baselines
covers: [E02-REQ-87, E02-REQ-88, E02-REQ-89, E02-REQ-90, E02-REQ-91, E02-REQ-92, E02-REQ-93, E02-REQ-94, E02-REQ-95, E02-REQ-96, E02-REQ-97, E02-REQ-98, E02-REQ-99, E02-REQ-100, E02-REQ-101, E02-REQ-102]
okrs: [OKR-2, OKR-4]
invariants: [INV-2, INV-3, INV-22, INV-24]
context: [docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, docs/plans/BENCHMARK_PLAN.md, docs/plans/BUILD_PLAN.md, docs/RESEARCH_FOUNDATION.md]
after: [2]
refined: false
hitl: true
risk: medium
---

# Evaluator validity checked against B-A0 and a pooled audit

## Description

Two outside checks tell the owner whether the evaluator can be trusted. B-A0 reproduces the Amazon Task 1 baseline approach (fine-tuned `cross-encoder/ms-marco-MiniLM-L-12-v2` on query + title) and is read on validation under P-A beside B0 and B1; its official-test row beside 0.83 comes from story 4's single opening (SC-E02-2). The pooled audit labels the top-10 unjudged products of B0 and B1 (and any later system listed) on about 50 validation queries, which sizes how far P-B recall under-counts. Person steps: the owner approves the MiniLM download and the B-A0 compute plan (INV-24, and BUILD_PLAN.md §3.1 if it runs on RunPod), and labels the blind audit sheet.

## Requirements

### B-A0 reproduction

- **E02-REQ-87 — B-A0 approval gate (INV-24):** IF the owner has not approved the MiniLM download and the B-A0 compute plan, THEN the B-A0 trainer shall not start.
- **E02-REQ-88 — B-A0 training data:** WHEN the B-A0 run starts, the trainer shall fine-tune `cross-encoder/ms-marco-MiniLM-L-12-v2` on reduced-version US train pairs.
- **E02-REQ-89 — B-A0 input:** The B-A0 trainer shall feed the query and the product title only, through the title-only serialization variant.
- **E02-REQ-90 — B-A0 selection (INV-2):** The B-A0 trainer shall select its checkpoint by validation P-A nDCG and name that metric in `selection_reason`.
- **E02-REQ-91 (OKR-4) — B-A0 on validation:** WHEN B-A0 is selected, the evaluator shall report its validation P-A nDCG beside B0 and B1, with `comparable_to` unset.
- **E02-REQ-92 — B-A0 deferred:** IF the owner rules out compute for B-A0, THEN the evaluation shall record B-A0 as DEFERRED with the owner's reason.
- **E02-REQ-93 — B-A0 manifest:** WHEN B-A0 training ends, the trainer shall write a CT-09 manifest naming the base checkpoint revision and the title-only `serialization_version`.
- **E02-REQ-94 — B-A0 run record:** WHEN B-A0 training ends with any outcome, the trainer shall write a CT-11 run record that passes the run-record gate.

### Pooled audit of unjudged results (P-B)

- **E02-REQ-95 — Audit sample:** WHEN the owner starts the pooled audit, the audit command shall sample `audit.n_queries` validation queries, default 50, with the config seed.
- **E02-REQ-96 — Audit split guard (INV-3):** IF an audit sample holds a query outside validation, THEN the audit command shall raise, naming the query.
- **E02-REQ-97 — Audit pool:** The audit command shall pool the top-10 unjudged products of every listed system per sampled query, deduplicated by product key.
- **E02-REQ-98 — Label sheet:** The audit command shall write a label sheet with query text, product serialization and an empty E/S/C/I label column.
- **E02-REQ-99 — Blind sheet:** The audit command shall omit from the label sheet which system retrieved each product.
- **E02-REQ-100 — Label check:** IF a label sheet row is empty or holds a label outside E/S/C/I, THEN the audit scorer shall fail, naming the row.
- **E02-REQ-101 (OKR-2) — Bias estimate:** WHEN the sheet is complete, the audit scorer shall report each system's share of pooled unjudged top-10 products labelled E or S, with 95% CI.
- **E02-REQ-102 — Audit in P-B reports:** WHEN an audit estimate exists, the report builder shall attach it as `pooled_audit` to the P-B reports of the audited systems.

## Invariants & Boundaries

- Binding invariants: `INV-2` (B-A0 checkpoint chosen on validation, E02-REQ-90), `INV-3` (no test label read here: B-A0 is read on validation and the audit samples validation only, E02-REQ-91, E02-REQ-96), `INV-22` (B-A0 and audit numbers carry run records and per-query files, E02-REQ-94), `INV-24` (no download or compute without approval, E02-REQ-87).
- Must not change: B0 and B1 runs and the story 1 metric definitions; the ESCI labels (audit labels sit beside them and never overwrite a judgment).
- Must not do: compare B-A0 with 0.83 before story 4's opening; use audit labels as training data or as judgments inside P-B metrics.

## Verification

Fixtures: E01's processed `esci_tiny` split and a tiny random-init cross-encoder `tests/fixtures/tiny_cross_encoder/` (no download); audit fixture `tests/fixtures/audit_tiny/` with 60 validation query IDs v00 … v59, test query 5, and for v00 two system top-10 lists: B0 holds 2 judged and 8 unjudged products, B1 holds 1 judged and 9 unjudged, 3 of the unjudged shared. Real-data rows run after the owner's approvals.

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E02-REQ-87 | B-A0 command without the MiniLM approval key; then without the compute-plan approval | Each stops before any network call or training step, naming the missing approval | `tests/unit/test_download_gate.py::test_ba0_needs_download_and_compute_approval [unit]` |
| E02-REQ-88 | Smoke run on `esci_tiny` with `tiny_cross_encoder` | Training rows are reduced-version, US, `train` split only; no validation, test or `es` row is read | `tests/training/test_ba0_smoke.py::test_ba0_reads_reduced_us_train_only [smoke]` |
| E02-REQ-89 | Smoke run; inspect the encoded pair for (query 1, P001) | Product side is exactly `[TITLE] 100W Braided USB-C Cable`; no brand, color, features or description | `tests/training/test_ba0_smoke.py::test_ba0_title_only_input [smoke]` |
| E02-REQ-90 | Smoke run with two checkpoints | `selected_checkpoint` has the higher validation P-A nDCG; `selection_reason` names validation; the run-record gate passes | `tests/training/test_ba0_smoke.py::test_ba0_selection_on_validation [smoke]` |
| E02-REQ-91 (OKR-4) | Fixture P-A report with B0, B1, B-A0; real validation run | One P-A validation table with three systems; B-A0 report has no `comparable_to`; real values come only from the run | `tests/integration/test_ba0_report.py::test_ba0_beside_b0_b1 [integration, fixture]`; `tests/gates/test_ba0_runs.py::test_ba0_validation_report [gate, needs_data]` |
| E02-REQ-92 | Fixture decision record "no compute for B-A0" | Evidence entry B-A0 `evidence_label` DEFERRED with a non-empty reason; no B-A0 run folder required | `tests/gates/test_ba0_runs.py::test_ba0_deferred_record [gate]` |
| E02-REQ-93 | Smoke run manifest | CT-09 with `artifact_id`, `base_checkpoint` with revision, `label_order` and `max_seq_len`, `serialization_version` of the title-only variant, `files[]` with `sha256` | `tests/training/test_ba0_smoke.py::test_ba0_manifest_fields [smoke]` |
| E02-REQ-94 | Smoke run ending normally; smoke run killed after one step | Both leave `run.json` passing the run-record gate, `outcome` `improved`/`flat` and `failed`; a RunPod run also holds the `compute` cost fields | `tests/training/test_ba0_smoke.py::test_ba0_run_record_on_any_outcome [smoke]` |
| E02-REQ-95 | `audit.n_queries` 50, seed 3, twice; then seed 4; then the key unset | 50 distinct IDs from v00 … v59, identical for seed 3, different for seed 4; unset key gives 50 | `tests/integration/test_pooled_audit.py::test_sample_validation_queries_seeded [integration, fixture]` |
| E02-REQ-96 | Sample list with test query 5 injected | Raises naming query 5; no sheet written | `tests/integration/test_pooled_audit.py::test_non_validation_query_raises [integration, fixture]` |
| E02-REQ-97 | v00 lists for B0 and B1 | Pool holds 8 + 9 − 3 = 14 unjudged products; no judged product; each key once | `tests/integration/test_pooled_audit.py::test_pool_unjudged_top10_dedup [integration, fixture]` |
| E02-REQ-98 | Write the sheet for v00 | 14 rows with `query_id`, query text, product key, CT-05 serialization and an empty `label` column | `tests/integration/test_pooled_audit.py::test_label_sheet_columns [integration, fixture]` |
| E02-REQ-99 | Same sheet | No column or value names B0, B1, a rank or a score; row order is by product key | `tests/integration/test_pooled_audit.py::test_label_sheet_blind [integration, fixture]` |
| E02-REQ-100 | Sheet with one empty label and one label `X` | Scorer fails naming both rows; no estimate written | `tests/integration/test_pooled_audit.py::test_bad_label_fails [integration, fixture]` |
| E02-REQ-101 (OKR-2) | v00 labels: 2 of B0's 8 unjudged and 3 of B1's 9 unjudged labelled E or S | B0 0.250000, B1 0.333333; with one audited query each CI equals its point; real run reports n queries and CI per system | `tests/integration/test_pooled_audit.py::test_bias_estimate [integration, fixture]` |
| E02-REQ-102 | B0 P-B report plus the audit estimate | Report gains `pooled_audit` {share, ci95, n_queries, sheet hash}; B1's report gets its own value; a P-A report is unchanged | `tests/gates/test_report_builder.py::test_pooled_audit_attached [gate]` |

Verify: after the owner's approvals, the validation P-A report lists B-A0 beside B0 and B1 (or the evidence entry shows B-A0 DEFERRED with its reason), and after the owner labels the sheet, `tests/gates/test_report_builder.py::test_pooled_audit_attached` passes and the real P-B reports of B0 and B1 show `pooled_audit` with a share and a 95% CI over the audited queries.

## References

- parent — docs/bmad/initiative-substituterank/tickets/epic-evaluation-harness-and-baselines/epic-evaluation-harness-and-baselines.md, section Requirements
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md (CT-05, CT-09, CT-11, CT-12, CT-13)
- plan — docs/plans/BENCHMARK_PLAN.md, sections 1 (P-A, P-B), 2, 7
- plan — docs/plans/BUILD_PLAN.md, section 3.1 RunPod guardrails
- research — docs/RESEARCH_FOUNDATION.md, section 7

## Notes

- Unknown: where B-A0 runs (local CPU "if compute allows", or RunPod after E03's first pod run under O-13 / O-14); owner, by S1 (initiative Notes).
- Source conflict: SC-E02-2 — see the epic Notes; this story reads B-A0 on validation only.
- Assumption: the training target and loss for B-A0 follow the published ESCI baseline code; the build plan cites the exact script and revision.
- Assumption: the audit sheet is blind to the retrieving system and stored where the owner decides (tracked like `data/challenge_sets/` or git-ignored); its hash goes in `pooled_audit`.
- Open question: Which CT-09 `role` B-A0 carries; the closed role set has no cross-encoder baseline entry (Winston, with E02's arch-epic).
- Open question: Which systems the audit pools beyond B0 and B1, and whether it reruns in S6 with the final systems (E02-REQ-97 takes the list from config); owner.
- Decision (2026-12-22): Design checked before code; the simplest design that meets E02-REQ-87 … REQ-102 and CT-05/09/11/12/13. B-A0 is a plain PyTorch loop over `AutoModelForSequenceClassification` (`src/substituterank/evaluation/b_a0.py`, `configs/b_a0.yaml`), not sentence-transformers `CrossEncoder.fit`. It is smaller, does not depend on the sentence-transformers version (the local 6.x or a Kaggle image), and lets the trainer pick the checkpoint on validation P-A nDCG@10 and write a `failed` record when killed. The recipe follows amazon-science/esci-data `ranking/train.py` (US): reduced-version train pairs, one logit with identity output, MSE on the official gains, AdamW at lr 7e-6 with weight decay 0.01, batch 32 with drop_last, 1 epoch, WarmupLinear with 5000 warmup steps, gradient norm 1, max length 512, and an evaluation every 5000 steps plus the last step. Device is `cpu`/`cuda`/`auto` from `compute.device` or `--device`; output folders come from `--experiments` and `--models-dir`.
- Decision (2026-12-22): B-A0 ranks the P-A judged lists itself through `protocols.run_pa`, not through `SearchPipeline`. It is a reference reranker that is never served, so AD-2 (the served code path) does not bind it, and CT-14 stays retrieval-only. Outcome is `improved` when the selected checkpoint beats the first checkpoint, otherwise `flat`. No zero-shot evaluation is run.
- Decision (2026-12-22): The title-only product side is CT-05 `serialize_product(fields=[title])`, e.g. `[TITLE] 100W Braided USB-C Cable`, recorded as `serialization_version: v1-title`. CT-09 `role: baseline_ce` is provisional until the open role question is answered. The base revision is pinned to `7b0235231ca2674cb8ca8f022859a6eba2b1c968` (main on 2025-08-29, read from the Hub API on 2026-12-22; the Hub repo is now named `cross-encoder/ms-marco-MiniLM-L12-v2` and the old name redirects).
- Decision (2026-12-22): The approval gate checks `compute.approved_by` (or `--compute-approved-by`) first and then the INV-24 download gate `downloads.approved_by` (or `--approved-by`, reusing `dense.ensure_model`), both before any data load, network call or step. `defer --reason` writes the E02-REQ-92 DEFERRED evidence entry.
- Decision (2026-12-22): The pooled audit (`src/substituterank/evaluation/pooled_audit.py`, `configs/audit.yaml`) reads the stored CT-12 P-B files of the S1 benchmark and does not retrieve again. "Top-10 unjudged" means the products inside a system's top 10 that have no US judgment, deduplicated by (`product_locale`, `product_id`). The blind CSV has `query_id, query, product_locale, product_id, product_text, label`. Which systems retrieved each product goes to `pool.json` in the sheet's run folder, not into the sheet. A system's share is its pooled E/S count divided by its unjudged count over the audited queries (ratio of sums). The 95% percentile CI comes from whole-query resamples (`bootstrap.resample_query_ids`, with `n_resamples` and `bootstrap_seed` from the evaluation config). `report.attach_pooled_audit` adds `pooled_audit` keyed by system to P-B reports only. The `score` run writes them to its own `metrics.json`, and the benchmark run is never rewritten.
- Decision (2026-12-22): `load_eval_data` and `EvalData` moved from `run_baselines.py` to `evaluation/eval_data.py`, and `run_baselines` re-exports them with no change in behaviour. The B-A0 trainer therefore imports no `bm25s` or `faiss` and can run in a Kaggle kernel with `PYTHONPATH=src`.
- Deviation: the official script holds out a 200-query dev cut of train and saves the last state. Here the checkpoint is chosen on our validation split (INV-2). Resume-from-checkpoint (BUILD_PLAN §3.1 item 5) is not built: one epoch is 11,748 steps (375,938 pairs), an estimated 15–20 minutes on a T4. The best checkpoint is saved at each evaluation.
