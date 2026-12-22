---
id: 2
type: story
title: "Reviewers trace every report number"
parent: epic-serving-demo-and-report
covers: [E07-REQ-26, E07-REQ-27, E07-REQ-28, E07-REQ-29, E07-REQ-30, E07-REQ-31, E07-REQ-32, E07-REQ-33, E07-REQ-34, E07-REQ-35, E07-REQ-36, E07-REQ-37, E07-REQ-38, E07-REQ-39, E07-REQ-40, E07-REQ-41, E07-REQ-42, E07-REQ-43, E07-REQ-44, E07-REQ-45, E07-REQ-46, E07-REQ-47, E07-REQ-48, E07-REQ-49, E07-REQ-50, E07-REQ-51, E07-REQ-52, E07-REQ-53, E07-REQ-54, E07-REQ-55, E07-REQ-56, E07-REQ-57, E07-REQ-58, E07-REQ-59]
okrs: [OKR-8, OKR-11]
invariants: [INV-3, INV-22, INV-24]
context: [docs/plans/BENCHMARK_PLAN.md, docs/plans/BUILD_PLAN.md, docs/CLAIMS.md, docs/DECISIONS.md, docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md]
after: [epic-evaluation-harness-and-baselines, epic-efficient-inference]
refined: false
hitl: true
risk: high
---

# Reviewers trace every report number

## Description

The report build turns E02's one S6 test opening and final tables and E06's P-F results and Pareto plot into the technical report in `docs/reports/`, the model and data cards in `docs/cards/`, an environment snapshot in `docs/environment/`, reproducible training instructions and drafted evidence updates, and it fails on any number without raw outputs. Story 3's demo step 5 reruns one of its rows and reuses its `report-mini` fixture. The owner does part of the work: the owner reviews the report and cards, copies the drafted rows into the workspace evidence register, and alone passes the CLAIMS.md checklist that allows VERIFIED.

## Requirements

- **E07-REQ-26 — Single test opening:** The report build shall take every official-test and unseen-product-test number from the one S6 frozen-evaluation opening recorded under AD-7.
- **E07-REQ-27 — Repeated opening:** IF the run records show a frozen test split opened more than once, THEN the report build shall fail naming each opening run.
- **E07-REQ-28 — Frozen config mismatch:** IF a test-split number's run record has a `config_sha256` other than the frozen hash, THEN the report build shall fail naming the run.
- **E07-REQ-29 — Frozen hashes shown:** The report shall state the frozen `config_sha256` and the split manifest hash beside every test-split table.
- **E07-REQ-30 — Comparison template:** The report shall present each comparison with every BENCHMARK_PLAN.md §9 template field.
- **E07-REQ-31 — Missing template field:** IF a comparison lacks a §9 template field, THEN the report build shall fail naming the comparison and the field.
- **E07-REQ-32 (OKR-11) — Raw-output links:** The report shall link every reported number to its CT-11 run record and its CT-12 per-query output file.
- **E07-REQ-33 (OKR-11) — Broken link:** IF a linked run record or per-query file does not exist, THEN the report build shall fail naming the number and the path.
- **E07-REQ-34 (OKR-11) — Linked-number count:** WHEN the report builds, the report build shall print the count of reported numbers beside the count linked to existing raw outputs.
- **E07-REQ-35 — Final tables:** The report shall present E02's final B0–B8, ablation and sensitivity tables with their protocol labels.
- **E07-REQ-36 — Cross-protocol comparison:** IF a report comparison mixes two protocols, THEN the report build shall fail naming the comparison (AD-16).
- **E07-REQ-37 — P-E beside official:** The report shall present each P-E unseen-product result beside its official-test P-A result.
- **E07-REQ-38 — Paired CIs:** The report shall show the paired-bootstrap 95% CI over queries and its resample count for every comparison.
- **E07-REQ-39 — Seed limitation:** IF a main model has fewer than 3 seeds, THEN the report shall state the single-seed limitation beside its numbers.
- **E07-REQ-40 — Error analysis:** The report shall include error analysis by product category and by query source bucket.
- **E07-REQ-41 — Published references:** The report shall label 0.83, 0.23/0.62, 0.44/0.76 and 0.9043 as published references with their protocol differences.
- **E07-REQ-42 (OKR-11) — Negative results kept:** The report shall keep every negative, flat and inconclusive comparison with its keep or drop decision.
- **E07-REQ-43 (OKR-8) — Pareto plot:** The report shall present E06's nDCG@10 versus p95 Pareto plot with the chosen configuration marked.
- **E07-REQ-44 (OKR-8) — Latency read:** The report shall state warm p50, p95 and p99, cold start separately, and whether p95 meets L on the named serving hardware.
- **E07-REQ-45 (OKR-8) — Latency provenance:** IF a latency number lacks a CT-18 trace file or comes from a RunPod training pod, THEN the report build shall fail.
- **E07-REQ-46 (OKR-8) — HNSW recall:** IF the report shows an HNSW point, THEN the report shall show its approximate-index recall against exact top-K beside it.
- **E07-REQ-47 — Model card:** The model card shall state each served model's base checkpoint revision, run ID, split manifest hash, evaluated protocols and limitations.
- **E07-REQ-48 — Data card:** The data card shall state the ESCI source, license, file hashes, US counts, split definitions, challenge-set freeze hash and label limitations.
- **E07-REQ-49 — Environment snapshot:** WHEN the final report builds, the report build shall write the library versions and hardware of its runs to `docs/environment/`.
- **E07-REQ-50 — Document locations:** The report build shall write the technical and run reports to `docs/reports/` and both cards to `docs/cards/` (D-012).
- **E07-REQ-51 — No root documentation:** IF a documentation file other than `README.md` or `AGENTS.md` sits at the repository root, THEN the docs gate shall fail (AD-18).
- **E07-REQ-52 — Training instructions:** The reproducible training instructions shall list each trained artifact's command, config, seed, split manifest hash, hardware and run record path.
- **E07-REQ-53 — Credential reference:** The training instructions shall name the RunPod credential only as `RUNPOD_API_KEY` in the git-ignored `.env`.
- **E07-REQ-54 — Owner gates in instructions:** The training instructions shall mark each download, training run and pod rental as needing the owner's approval.
- **E07-REQ-55 — Evidence rows:** WHEN a report number is measured, the report build shall draft its evidence register row with every BUILD_PLAN.md §5 field.
- **E07-REQ-56 — Claims stay TARGET_ONLY:** IF an SR-T claim lacks its required evidence, THEN the evidence update shall keep that claim TARGET_ONLY with its `[X]` placeholders.
- **E07-REQ-57 — Claims become MEASURED:** WHEN an SR-T number is measured, the evidence update shall set that claim to MEASURED with the number linked to its report row.
- **E07-REQ-58 — Owner verifies claims:** IF the owner has not passed the CLAIMS.md checklist for a claim, THEN the evidence update shall not set VERIFIED.
- **E07-REQ-59 — Technology listing:** The evidence update shall list a technology in the SubstituteRank entry only after a run record shows its use.

## Invariants & Boundaries

- Binding invariants: `INV-3` (test opened once), `INV-22` (protocol-labelled numbers), `INV-24` (owner-gated actions)
- Must not change: E02's frozen-test guard, metrics, bootstrap and final tables, or E06's P-F traces; this story reads them and never reruns the test opening.
- Must not change: the workspace evidence register file; the build drafts rows, and the owner applies them.

## Verification

Fixture `report-mini` under `tests/fixtures/reports/` (hand-made run folders; every number in it is a synthetic test input, never a reported result): `fx-final-eval/run.json` (`frozen_evaluation: true`, openings `test_official` and `test_unseen_product` once, `config_sha256` = 64 × "a", `split_manifest_sha256` = 64 × "5", seeds [13, 42, 7]) with `per_query/P-A-test_official.jsonl`, `per_query/P-E-test_unseen_product.jsonl` and a CT-13 `metrics.json` for B0, B1, B8 with comparisons B8 vs B0 and B8 vs B1 (`n_resamples` 1000); `fx-val-ablation/` validation comparisons including "B3 vs B2" with `outcome: negative`, `decision: drop`; `fx-b7-single-seed/` (seeds [13]); `fx-latency/` CT-13 P-F with trace `benchmarks/traces/fx-latency/trace.jsonl`, hardware "local CPU, 16 logical CPUs, 19 GB RAM", synthetic warm p50 40 ms, p95 180 ms, p99 260 ms, cold start 2,100 ms, L = 200 ms, four Pareto points (teacher-only, student, cascade-0.6, cascade-0.8 marked chosen); CT-09 manifests for the served bi-encoder, student and teacher; a CT-01 raw manifest; a CT-04 split manifest; a CT-16 freeze manifest. Broken variants: `fx-second-opening/` (a second `test_official` opening), `fx-hash-mismatch/` (a test number from a run with `config_sha256` = 64 × "b"), a comparison without `seeds`, a deleted `per_query/P-A-test_official.jsonl`, a P-A vs P-B comparison, a latency number with no trace, a latency run with `compute.provider: runpod`, an HNSW point without approximate-index recall.

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E07-REQ-26, INV-3 | build from `report-mini` | every official-test and unseen-product-test number cites run `fx-final-eval`; that run's record shows exactly one opening per frozen split with `frozen_evaluation: true` | `tests/gates/test_report_build.py::test_test_numbers_come_from_single_opening` [`gate`] |
| E07-REQ-27, INV-3 | add `fx-second-opening/` | build exits non-zero; message names `fx-final-eval` and `fx-second-opening`; no report file written | `tests/gates/test_report_build.py::test_second_test_opening_fails_build` [`gate`] |
| E07-REQ-28 | add `fx-hash-mismatch/` | build exits non-zero naming `fx-hash-mismatch` and both hashes (64 × "a", 64 × "b") | `tests/gates/test_report_build.py::test_config_hash_mismatch_fails_build` [`gate`] |
| E07-REQ-29 | built report | every test-split table caption shows `config_sha256` 64 × "a" and `split_manifest_sha256` 64 × "5" | `tests/gates/test_report_build.py::test_frozen_hashes_beside_test_tables` [`gate`] |
| E07-REQ-30 | built report | each comparison block holds all 14 §9 fields: question, systems (B-IDs), protocol, split manifest hash, model and data revisions, command and config, seeds, hardware, values with units and n, paired 95% CI, per-query path, win and loss examples, keep or drop decision, limitations | `tests/gates/test_report_build.py::test_comparisons_carry_all_template_fields` [`gate`] |
| E07-REQ-31 | the comparison without `seeds` | build exits non-zero; message names the comparison ID and "seeds" | `tests/gates/test_report_build.py::test_missing_template_field_fails_build` [`gate`] |
| E07-REQ-32, INV-22 | built report | every numeric cell links to `experiments/<run_id>/run.json` and `experiments/<run_id>/per_query/<protocol>-<split>.jsonl`; every number names protocol, split hash, command, config, seed and hardware | `tests/gates/test_report_build.py::test_every_number_links_raw_outputs` [`gate`] |
| E07-REQ-33 | delete `per_query/P-A-test_official.jsonl` | build exits non-zero naming the first affected number and the missing path | `tests/gates/test_report_build.py::test_missing_raw_output_fails_build` [`gate`] |
| E07-REQ-34 | build from `report-mini` | stdout holds "Linked numbers: N of N" with N equal to the count of numeric cells the test counts in the built report | `tests/gates/test_report_build.py::test_build_prints_linked_number_count` [`gate`] |
| E07-REQ-34 | the real S6 report after the frozen runs | the printed counts are equal, and every link resolves on disk | `tests/gates/test_report_real.py::test_real_report_links_resolve` [`gate`, `needs_data`, `slow`] (manual) |
| E07-REQ-35 | `report-mini` metrics for B0 … B8, the A/B/C and single- vs multi-task ablations, and the λ₁, λ₂, α, T, cascade threshold, RRF k, rerank K sensitivity runs | the report holds one B0–B8 table, one ablation table and one sensitivity table; every row shows its protocol label | `tests/gates/test_report_build.py::test_final_tables_present_with_protocols` [`gate`] |
| E07-REQ-36 | the P-A vs P-B comparison | build exits non-zero naming the comparison and both protocols | `tests/gates/test_report_build.py::test_cross_protocol_comparison_fails_build` [`gate`] |
| E07-REQ-37 | built report | the official-test P-A table shows a P-E column for B0, B1 and B8 from `P-E-test_unseen_product.jsonl` | `tests/gates/test_report_build.py::test_pe_beside_official_test` [`gate`] |
| E07-REQ-38 | built report | each comparison row shows `delta`, `ci95_low`, `ci95_high`, "paired" and `n_resamples` 1000 | `tests/gates/test_report_build.py::test_every_comparison_shows_paired_ci` [`gate`] |
| E07-REQ-39 | `fx-b7-single-seed/` (1 seed) beside B8 (3 seeds) | B7's row carries the single-seed limitation note; B8's row has none | `tests/gates/test_report_build.py::test_single_seed_limitation_stated` [`gate`] |
| E07-REQ-40 | per-query files with fixture categories and source buckets | the report holds an error-analysis table by product category and one by query source bucket, each bucket in the fixture listed with counts recomputed from CT-12 | `tests/gates/test_report_build.py::test_error_analysis_by_category_and_bucket` [`gate`] |
| E07-REQ-41 | built report | 0.83, 0.23/0.62, 0.44/0.76 and 0.9043 appear only in rows labelled "published reference", each with its protocol-difference note; none sits in a system row | `tests/gates/test_report_build.py::test_published_references_labelled` [`gate`] |
| E07-REQ-42 | "B3 vs B2" with `outcome: negative`, `decision: drop` | the comparison appears in the report with "drop"; the report lists every CT-11 run with outcome flat or negative that a comparison cites | `tests/gates/test_report_build.py::test_negative_results_kept` [`gate`] |
| E07-REQ-43 | `fx-latency` Pareto points | the report embeds the E06 plot file (the path exists) and a table of the four points with nDCG@10 and p95; "cascade-0.8" is marked chosen | `tests/gates/test_report_build.py::test_pareto_plot_with_chosen_config` [`gate`] |
| E07-REQ-44 | `fx-latency` | the latency section states warm p50 40, p95 180, p99 260 ms, cold start 2,100 ms on its own line, "p95 180 ms ≤ L 200 ms: meets", and the hardware string | `tests/gates/test_report_build.py::test_latency_section_reads_okr8` [`gate`] |
| E07-REQ-45 | a latency number with no trace; a latency run with `compute.provider: runpod` | both builds exit non-zero naming the number and the reason | `tests/gates/test_report_build.py::test_latency_without_trace_or_on_pod_fails` [`gate`] |
| E07-REQ-46 | an HNSW Pareto point without recall; the same point with `approx_recall_at_100` | first build exits non-zero; second shows the recall beside the HNSW point | `tests/gates/test_report_build.py::test_hnsw_point_shows_approximate_recall` [`gate`] |
| E07-REQ-47 | fixture CT-09 manifests for the served models | the model card lists, per served model, `base_checkpoint` revision SHA, `run_id`, `split_manifest_sha256`, evaluated protocols and a limitations section, all equal to the manifests | `tests/gates/test_cards.py::test_model_card_matches_manifests` [`gate`] |
| E07-REQ-48 | fixture CT-01, CT-04, CT-16 manifests | the data card names `amazon-science/esci-data`, Apache-2.0, every CT-01 file SHA-256, the US counts, each split definition, the CT-16 freeze `sha256`, and the limitations "unjudged is not irrelevant" and "no price field" | `tests/gates/test_cards.py::test_data_card_matches_manifests` [`gate`] |
| E07-REQ-49 | build from `report-mini` | a snapshot file under `docs/environment/` lists `library_versions` and `hardware` equal to the cited CT-11 records | `tests/gates/test_report_build.py::test_environment_snapshot_written` [`gate`] |
| E07-REQ-50 | build into a temporary repo copy | the technical report and run reports land under `docs/reports/`, the model card and data card under `docs/cards/`; nothing lands elsewhere | `tests/gates/test_report_build.py::test_outputs_land_in_d012_locations` [`gate`] |
| E07-REQ-51 | the real repository root; a temporary copy with `NOTES.md` added at the root | real root → only `README.md` and `AGENTS.md` as documentation, gate passes; copy → gate fails naming `NOTES.md` | `tests/gates/test_docs_layout.py::test_no_documentation_at_repo_root` [`gate`] |
| E07-REQ-52 | fixture CT-09 manifests with roles teacher, student_ce, bi_encoder | the instructions hold one section per artifact with command (equal to its CT-11 argv), config path, seed, split manifest hash, hardware and run record path | `tests/gates/test_training_instructions.py::test_every_trained_artifact_has_instructions` [`gate`] |
| E07-REQ-53 | scan `docs/**` and `experiments/**/run.json` | the instructions name `RUNPOD_API_KEY` and `.env`; no line assigns a value to `RUNPOD_API_KEY`; `.gitignore` lists `.env` | `tests/gates/test_secrets.py::test_no_runpod_key_in_docs_or_records` [`gate`] |
| E07-REQ-54, INV-24 | the instructions' download, training and pod-rental command blocks | each such block is preceded by the line "Needs the owner's approval"; the report build itself runs with sockets blocked and launches no download, training or pod | `tests/gates/test_training_instructions.py::test_gated_steps_carry_owner_approval_note` [`gate`] |
| E07-REQ-55 | build from `report-mini` with `evidence_label: MEASURED` on `fx-final-eval` | the drafted rows file holds one row per measured number with non-empty command, config, seed, dataset revision, split hash, hardware, raw log path and date | `tests/gates/test_evidence_rows.py::test_each_measured_number_has_a_draft_row` [`gate`] |
| E07-REQ-56 | a fixture CLAIMS.md where SR-T2 has no evidence run | SR-T2 stays TARGET_ONLY and keeps its `[X]` placeholders | `tests/gates/test_claims_check.py::test_claims_without_evidence_stay_target_only` [`gate`] |
| E07-REQ-57 | a fixture where SR-T5's latency and retention numbers are measured | SR-T5 is labelled MEASURED, and each number links to its report row anchor | `tests/gates/test_claims_check.py::test_measured_claim_links_report_row` [`gate`] |
| E07-REQ-58 | fixture checklist with any box unticked for SR-T5 | the update leaves SR-T5 at MEASURED, never VERIFIED; the owner's ticked checklist is the only path to that label | `tests/gates/test_claims_check.py::test_verified_needs_owner_checklist` [`gate`]; Manual: owner ticks the checklist |
| E07-REQ-59 | fixture entry heading listing "ONNX Runtime" with no run record using `onnxruntime` | the gate fails naming "ONNX Runtime"; every technology the real heading lists appears in some CT-11 `library_versions` | `tests/gates/test_claims_check.py::test_listed_technologies_appear_in_run_records` [`gate`] |

Verify: On the real S6 runs, build the report: it prints "Linked numbers: N of N", every test table shows the frozen config hash, the Pareto plot marks the chosen configuration, and renaming one per-query file makes the build fail naming it; the owner then reads the report and both cards and approves the drafted evidence rows.

## References

- parent — docs/bmad/initiative-substituterank/tickets/epic-serving-demo-and-report/epic-serving-demo-and-report.md, sections Requirements, Notes (SC-E07-1)
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, CT-11, CT-12, CT-13, CT-18
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md (AD-7, AD-16, AD-18, AD-22), Telemetry and provenance
- plan — docs/plans/BENCHMARK_PLAN.md, sections 5.5, 6, 7, 9
- plan — docs/plans/BUILD_PLAN.md, sections 3.1, 5
- evidence — docs/CLAIMS.md
- decisions — docs/DECISIONS.md, D-012

## Notes

- Assumption: The training instructions and the drafted evidence rows live under `docs/reports/`; the owner copies approved rows into the workspace register.
- Assumption: Card fields come only from CT-01, CT-04, CT-09, CT-11 and CT-16 plus the stated limitations; the owner may add sections on review.
- Risk: high — the report and evidence updates feed public claims SR-T1 … SR-T6, so a wrong or untraced number damages trust. Extra check beyond the criteria: the owner recomputes one comparison's delta and paired CI from its CT-12 files with the recorded bootstrap seed and gets the reported values.
- Decision (2026-12-22): One module, `src/substituterank/evaluation/final_report.py`, builds everything. It reuses E02's `report.py` (`run_record_path`, `check_template_fields`, `TEMPLATE_FIELDS`, `REQUIRED_METRICS`, `ReportError`) and `protocols.read_per_query`, and adds the AD-18 root-docs check (`root_docs`) to `evaluation/gates.py`. It changes no contract and no E02 or E06 module. Reason: extend, don't fork; the story only reads earlier outputs.
- Decision (2026-12-22): A report spec (`--spec`, YAML) lists the report runs for each table (`systems` = B0–B8, `ablation`, `sensitivity`). It also names the P-F run, its `chosen` label, the budget `budget_ms` (L) and the Pareto `plot` path, plus the CT-09, CT-01, CT-04 and CT-16 manifests and optional `claims`. Reason: E02 story 4 and E06 have not fixed where the final tables, the chosen configuration and the plot live, and the spec keeps the builder free of those names. The S6 spec (`configs/report.yaml`) is written after E02 story 4 and the E06 Pareto story. Until then `tests/gates/test_report_real.py` skips.
- Decision (2026-12-22): Openings are read from the run records' `frozen_openings`, for test splits only, since the challenge split opens once per P-D run. The frozen config hash is the one hash those opening lines record. The guard already checked it against the freeze record at opening time, so the builder takes no separate freeze-record input. Check order: repeated opening (REQ-27), then hash mismatch (REQ-28), then single source run (REQ-26).
- Decision (2026-12-22): Every reported number is written as `[value](run.json) ([raw](file), …)`. The raw file depends on the number. P-A … P-E values link their CT-12 per-query file. P-F latency links its CT-18 trace. Recorded values without a per-query file (P-F nDCG@10 via the row's `quality_source`, retained quality, HNSW `ann_recall`) link the run's `metrics.json`. The first missing link fails the build, naming the number (`<row anchor>/<column>`) and the path. A "Runs cited" table names each cited run's protocols, split hash, command, config, seed, hardware and label (INV-22).
- Decision (2026-12-22): HNSW recall is read from E06's existing `ann_recall` (`{k, recall, n_queries}` in the P-F row's `indexes`, from CT-10). There is no new `approx_recall_at_100` field. A P-E result is a column beside its official-test P-A row and never a row of its own; an unmatched P-E result fails the build.
- Decision (2026-12-22): Error analysis groups official-test P-A CT-12 lines by optional line fields `category` and `source_bucket`. It shows query counts and the mean of the per-query `metrics.ndcg@10`, all recomputed from CT-12.
- Decision (2026-12-22): The evidence update never sets VERIFIED; only the owner sets it by hand after the checklist (REQ-58, INV-24). A claim becomes `SR-Tn · MEASURED` only when every `[X]` gets a measured number linked to `technical-report.md#<row anchor>`. Otherwise it stays TARGET_ONLY with its placeholders. The draft is written to `docs/reports/claims-check.draft.md`, and the real CLAIMS.md and the workspace register are not touched.
- Decision (2026-12-22): Outputs. `docs/reports/` gets `technical-report.md`, `training-instructions.md`, `evidence-rows.draft.json` and, with claims, `claims-check.draft.md`. `docs/cards/` gets `model-card.md` and `data-card.md`, and `docs/environment/` gets `report-environment.json`. The per-run renderings stay in `experiments/<run>/comparisons.md`, and the technical report links their runs. `--out` writes `docs/` elsewhere, used for read-only rehearsals.
- Decision (2026-12-22): The secrets gate flags any `RUNPOD_API_KEY` assignment with a value in `docs/**/*.md` and `experiments/**/run.json`. It allows `$RUNPOD_API_KEY` references and the fake `rp_test_` / `rp_fixture_` keys that story tickets quote.
- Decision (2026-12-22): `report-mini` is static. A one-off scratch script wrote the files. Every number is a synthetic test input, and the paired CIs were computed with `bootstrap.paired_bootstrap` (1,000 resamples, seed 7). Story 3 can reuse the folder as it is.
- Build status (2026-12-22): implemented, not committed (needs the owner's approval). New CI tests: `tests/gates/test_report_build.py` (23), `test_cards.py` (2), `test_docs_layout.py` (1), `test_training_instructions.py` (2), `test_secrets.py` (1), `test_evidence_rows.py` (1) and `test_claims_check.py` (4 + 1 strict xfail, see Q1). The manual `test_report_real.py` row skips. Default selection `OMP_NUM_THREADS=4 uv run pytest -q -m "not needs_data and not slow and not gpu and not bench" -p no:cacheprovider`: 680 passed, 42 deselected, 1 xfailed.
- Build status (2026-12-22): read-only rehearsal on the committed validation reports (S1 benchmark, B2 vs B1, exp-B vs exp-A, the B4 teacher pilot report), with output to a scratch folder only. It printed `Linked numbers: 762 of 762` across 106 comparisons, all of whose §9 fields are present. No test split was opened and no pod was launched.
- Owner question (Q1, 2026-12-22): the real entry heading lists "Sentence Transformers", but no code imports `sentence_transformers` and no CT-11 `library_versions` shows it. A strict-xfail test (`test_real_heading_technologies_appear_in_run_records`) holds this open. Options: (a) drop it from the TARGET_ONLY heading, (b) add `sentence-transformers` to `run_record.LIBRARIES`, which would pass only because it is installed, not used, (c) keep it until it is used. Recommend (a).
- Owner question (Q2, 2026-12-22): CLIs that record `command=[sys.executable, "-m", __name__, …]` write `python -m __main__ …` when run with `-m`. This affects b2_report, b6_report, pooled_audit, teacher_runs, training_set and others. The training instructions copy CT-11 argv exactly (REQ-52), so those commands do not run as written. Options: (a) a separate fix that records the module name (`__spec__.name`) in each CLI, (b) map `__main__` to the module in the instructions. Recommend (a), as its own story or commit.
- Owner question (Q3, 2026-12-22): error analysis needs per-query fields that CT-12 lines do not carry today: `source_bucket` (from CT-02 `source`), `category`, and a per-query `metrics` value. ESCI has no product-category field (CT-03). Options for category: (a) E02 story 4 derives a coarse category (for example from the challenge-set categories or a title rule) and writes it to CT-12, (b) report source buckets only and record the gap as a limitation. Recommend (b) unless a category source is approved.
- Owner question (Q4, 2026-12-22): the latency budget L in `configs/report.yaml` is TARGET_ONLY until the owner sets it (OKR-8). The fixture uses a synthetic 200 ms.
