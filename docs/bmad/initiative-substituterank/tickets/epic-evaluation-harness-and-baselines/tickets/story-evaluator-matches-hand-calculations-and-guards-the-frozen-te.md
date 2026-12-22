---
id: 1
type: story
title: "Evaluator matches hand calculations and guards the frozen tests"
parent: epic-evaluation-harness-and-baselines
covers: [E02-REQ-01, E02-REQ-02, E02-REQ-03, E02-REQ-04, E02-REQ-05, E02-REQ-06, E02-REQ-07, E02-REQ-08, E02-REQ-09, E02-REQ-10, E02-REQ-11, E02-REQ-12, E02-REQ-13, E02-REQ-14, E02-REQ-15, E02-REQ-16, E02-REQ-17, E02-REQ-18, E02-REQ-19, E02-REQ-20, E02-REQ-21, E02-REQ-22, E02-REQ-23, E02-REQ-24, E02-REQ-25, E02-REQ-26, E02-REQ-27, E02-REQ-28, E02-REQ-29, E02-REQ-30, E02-REQ-31, E02-REQ-32, E02-REQ-33, E02-REQ-34, E02-REQ-35, E02-REQ-36, E02-REQ-37, E02-REQ-38, E02-REQ-39, E02-REQ-40, E02-REQ-41, E02-REQ-42, E02-REQ-43, E02-REQ-44, E02-REQ-45, E02-REQ-46, E02-REQ-47, E02-REQ-48, E02-REQ-49, E02-REQ-50, E02-REQ-51, E02-REQ-52, E02-REQ-53, E02-REQ-54, E02-REQ-55, E02-REQ-56, E02-REQ-57, E02-REQ-58, E02-REQ-59, E02-REQ-60, E02-REQ-61, E02-REQ-62]
okrs: [OKR-3, OKR-4, OKR-7]
invariants: [INV-1, INV-2, INV-3, INV-10, INV-22, INV-23]
context: [docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, docs/plans/BENCHMARK_PLAN.md, docs/plans/BUILD_PLAN.md]
after: ['1.1']
refined: false
hitl: false
risk: high
---

# Evaluator matches hand calculations and guards the frozen tests

## Description

The `evaluation/` package gets its metric library (ranking, substitution, classification, constraint and calibration metrics), the five protocols P-A … P-E, the CT-12 per-query writer, the CT-13 report builder, the paired bootstrap and multi-seed summary, the run-record gate and the frozen-test access guard (AD-7). Everything is proven on CPU against a hand-made 3-query fixture with hand-computed values, so this story needs only E01 story 1's scaffold, markers and run-record writer and runs beside E01's data stories. E03, E04, E05 and E06 run their own comparisons with this harness.

## Requirements

### Ranking and substitution metrics

- **E02-REQ-01 — Official gains:** The metric library shall compute nDCG@K with gains E 1.0, S 0.1, C 0.01, I 0 and discount log2(rank + 1).
- **E02-REQ-02 — Ideal ranking:** The metric library shall compute ideal DCG@K from every judged product of the query, sorted by gain.
- **E02-REQ-03 — Unjudged gain:** The metric library shall give zero gain to every unjudged product.
- **E02-REQ-04 — Ranking set:** Each ranking report shall include nDCG@10, nDCG@20 and MAP.
- **E02-REQ-05 (OKR-7) — Substitute-weighted nDCG:** WHERE `substitute_gains` is configured, the ranking report shall show substitute-weighted nDCG beside the official-gain nDCG.
- **E02-REQ-06 — Official gains stay primary:** IF a report holds substitute-weighted nDCG without official-gain nDCG, THEN the report builder shall reject the report.
- **E02-REQ-07 — Recall@K:** The metric library shall compute Recall@10, @50 and @100 as relevant judged products in the top K divided by all relevant judged products.
- **E02-REQ-08 — Relevant label set:** Each metrics report shall record the relevant label set that Recall@K, MRR and MAP used.
- **E02-REQ-09 — MRR:** The metric library shall compute MRR from the rank of the first relevant product within the cutoff, scoring zero when none appears.
- **E02-REQ-10 — MAP:** The metric library shall compute average precision over every relevant judged product of a query, then average it over queries.
- **E02-REQ-11 — Substitute P@K and R@K:** The metric library shall compute Substitute Precision@K and Recall@K over the S-labelled judged products.
- **E02-REQ-12 (OKR-7) — Suitable@K:** The metric library shall compute Suitable@K as the share of the top K that is E or S with no Violated hard constraint.
- **E02-REQ-13 — Missing constraint states:** IF a top-K product carries no constraint states, THEN the metric library shall return null Suitable@K for that query with reason `missing_constraint_states`.
- **E02-REQ-14 — Tie-break:** WHEN two ranked products have equal scores, the metric library shall order them by (`product_locale`, `product_id`) ascending.
- **E02-REQ-15 — Duplicate IDs:** IF a ranked list repeats a product, THEN the metric library shall keep the first occurrence and count the repeat in `duplicate_ids`.
- **E02-REQ-16 — Empty ranked list:** IF a ranked list is empty, THEN the metric library shall score that query zero and keep it in the mean.
- **E02-REQ-17 — No relevant judgment:** IF a query has no relevant judged product for a metric, THEN the metric library shall exclude it from that mean and report the count.

### Classification, constraint and calibration metrics

- **E02-REQ-18 (OKR-3) — ESCI classification:** The metric library shall compute Macro-F1, Micro-F1, per-class precision, per-class recall and the E/S/C/I confusion matrix.
- **E02-REQ-19 — Task 3:** The metric library shall compute S-vs-not-S Macro-F1 and Micro-F1, mapping E, C and I to not-S.
- **E02-REQ-20 — Zero division:** IF a class has no predicted or no gold items, THEN the metric library shall set its undefined precision or recall to zero.
- **E02-REQ-21 — Violation rate:** The metric library shall compute violation rate as the share of top-K results with at least one gold Violated hard constraint.
- **E02-REQ-22 — False eligibility:** The metric library shall compute false eligibility rate as the share of results shown eligible whose gold state is Violated.
- **E02-REQ-23 — Unknown detection:** The metric library shall compute Unknown detection rate as the share of gold-Unknown cases that the system reports as Unknown.
- **E02-REQ-24 — Per constraint type:** The metric library shall report each P-D metric per constraint type: numeric, categorical, negation, compatibility, compound, unit, missing.
- **E02-REQ-25 — Span F1:** The metric library shall compute span F1 per attribute for query-side and product-side extraction, counting exact (attribute, start, end) matches.
- **E02-REQ-26 — Calibration:** The metric library shall compute expected calibration error and reliability-diagram bins with the bin count from `configs/evaluation.yaml`.
- **E02-REQ-27 (OKR-4) — Fixture agreement:** WHEN the default CPU selection runs, the fixture tests shall match every hand-computed value of the 3-query fixture to six decimals.

### Protocols, per-query outputs and reports

- **E02-REQ-28 — Per-query output:** WHEN a system is evaluated, the evaluation command shall write one CT-12 line per query with every spine-fixed field.
- **E02-REQ-29 — Failed query (FP-7):** IF retrieval raises `retrieval_unavailable` for a query, THEN the evaluation command shall write an empty ranked list marked failed.
- **E02-REQ-30 — P-A candidates:** WHEN protocol P-A runs, the evaluator shall rank only the judged products of each query from the reduced US version.
- **E02-REQ-31 — P-B candidates:** WHEN protocol P-B runs, the evaluator shall score retrieval over every US product in the CT-03 catalog.
- **E02-REQ-32 — P-C pairs:** WHEN protocol P-C runs, the evaluator shall score ESCI class predictions on the judged pairs of the large US version.
- **E02-REQ-33 — P-D gold:** WHEN protocol P-D runs, the evaluator shall read gold constraint states only from a CT-16 freeze manifest and record its hash.
- **E02-REQ-34 — P-E scope:** WHEN protocol P-E runs, the evaluator shall score each `test_unseen_product` query over its judged products listed in `unseen_product_ids`.
- **E02-REQ-35 — Report header:** WHEN an evaluation finishes, the report builder shall write CT-13 `metrics.json` with every common-header field.
- **E02-REQ-36 — Required metrics:** IF a report lacks a required metric of its protocol, THEN the report builder shall fail, naming the metric.
- **E02-REQ-37 — Lower-bound flag:** The report builder shall write `recall_is_lower_bound: true` on every P-B and P-E report.
- **E02-REQ-38 — Comparable-to:** IF a report other than P-A sets `comparable_to`, THEN the report builder shall reject the report.
- **E02-REQ-39 — Cross-protocol (AD-16):** IF a comparison pairs two different protocols, THEN the report builder shall reject it, naming both protocols.
- **E02-REQ-40 — Provenance (INV-22):** IF a report row lacks a CT-11 run record or a CT-12 per-query file, THEN the report builder shall reject the row.
- **E02-REQ-41 — Template fields:** IF a comparison report leaves a BENCHMARK_PLAN §9 template field empty, THEN the report builder shall fail, naming the field.
- **E02-REQ-42 — Negative results kept:** The report builder shall keep every comparison whose outcome is flat, negative or inconclusive, or whose decision is drop.
- **E02-REQ-43 — Recompute:** WHEN the evaluator recomputes a report from its stored CT-12 file, the evaluator shall reproduce the stored `metrics.json` values exactly.

### Statistics

- **E02-REQ-44 — Paired bootstrap (INV-1):** WHEN two systems are compared on one protocol and split, the statistics module shall resample whole queries for a paired 95% delta CI.
- **E02-REQ-45 — Resample record:** The statistics module shall record `n_resamples` and the bootstrap seed from `configs/evaluation.yaml` in each `comparisons[]` entry.
- **E02-REQ-46 — Unpaired queries:** IF two compared systems have different query ID sets, THEN the statistics module shall raise, naming the unmatched queries.
- **E02-REQ-47 — Per-system intervals:** Each `comparisons[]` entry shall record each system's own bootstrap 95% CI beside the delta CI.
- **E02-REQ-48 — Seeds:** WHEN a system has runs with several seeds, the report builder shall list the per-seed values, their mean and sample standard deviation.
- **E02-REQ-49 — Few seeds:** IF a reported main model has fewer than 3 seeds, THEN the report builder shall add a limitation naming the seed count.
- **E02-REQ-50 — Source buckets:** WHEN a ranking report is built, the evaluator shall break each ranking metric down by query `source` bucket.
- **E02-REQ-51 — Category breakdown:** WHERE per-query records carry a category field, the evaluator shall break each ranking metric down by category.
- **E02-REQ-52 — Wins and losses:** WHEN a comparison is reported, the report builder shall list the queries with the largest positive and negative per-query deltas.

### Frozen-test guard and gates

- **E02-REQ-53 — Training loader (AD-7, INV-10):** IF a trainer, the negative miner, the calibrator or the router requests a frozen split, THEN the split loader shall raise `FrozenSplitError`.
- **E02-REQ-54 — Evaluation flag:** IF a frozen-split request lacks the frozen-evaluation flag or a resolved config hash, THEN the evaluation loader shall raise `FrozenSplitError`.
- **E02-REQ-55 — Before freeze (INV-3):** IF `test_official` or `test_unseen_product` is requested before a freeze record exists, THEN the guard shall raise `FrozenSplitError`.
- **E02-REQ-56 — Hash mismatch:** IF the request's resolved config hash differs from the freeze record, THEN the guard shall raise, naming both hashes.
- **E02-REQ-57 — Opening log:** WHEN the guard opens a frozen split, the guard shall append split, config hash, run ID and time to the run record and opening ledger.
- **E02-REQ-58 — Opened once (INV-3):** IF the opening ledger holds an opening of that test split under another config hash, THEN the guard shall raise `FrozenSplitError`.
- **E02-REQ-59 — Challenge-set reads:** WHEN a flagged P-D evaluation requests the frozen challenge set, the guard shall allow the read and log the opening.
- **E02-REQ-60 — Run-record gate:** IF a CT-11 run record lacks `seed` or `split_manifest_sha256`, THEN the run-record gate shall fail, naming the field.
- **E02-REQ-61 — Validation selection (INV-2):** IF a run record's `selection_reason` names a metric from a split other than validation, THEN the run-record gate shall fail.
- **E02-REQ-62 — TensorServe boundary (INV-23):** IF an `evaluation/`, `retrieval/` or `inference/` module imports a TensorServe package, THEN the import-boundary test shall fail.

## Invariants & Boundaries

- Binding invariants: `INV-1` (the bootstrap resamples whole queries, E02-REQ-44), `INV-2` (validation-only selection checked by the run-record gate, E02-REQ-61), `INV-3` (no test read before freeze, a second opening under another hash refused, E02-REQ-55, E02-REQ-58), `INV-10` (trainers cannot load the challenge set, E02-REQ-53), `INV-22` (no report row without run record and per-query file, E02-REQ-40), `INV-23` (no TensorServe import, E02-REQ-62).
- Must not change: E01's CT-11 writer and its spine-fixed fields (this story validates records, it does not rewrite them); E01's `frozen: true` flags in CT-04.
- Must not do: read real ESCI rows, download a model or open a network socket in the default selection; build retrieval indexes (story 2) or the P-F harness (E06).

## Verification

Fixture `tests/fixtures/metrics_3q/` is hand-made, holds no ESCI rows and documents every expected value in `EXPECTED.md`. Judged labels (all `product_locale` = `us`): q1 {A: E, B: S, C: C, D: I}; q2 {E: E, F: I, G: I}; q3 {H: S, J: S, K: I}. Fixture config: `relevant_labels: [E, S]`, `n_resamples: 1000`, bootstrap seed 7, `calibration_bins: 10`. Five ranked-list files over the same three queries:

- `perfect`: q1 [A, B, C, D], q2 [E, F, G], q3 [H, J, K].
- `reversed`: q1 [D, C, B, A], q2 [G, F, E], q3 [K, J, H].
- `ties`: q1 scores C 0.8, B 0.8, A 0.2, D 0.1; q2 and q3 as `perfect`.
- `dups`: q1 [A, A, B, C, D]; q2 and q3 as `perfect`.
- `empty`: every ranked list empty.

Hand-computed values (gain ÷ log2(rank + 1)): q1 ideal DCG = 1 + 0.1/1.584963 + 0.01/2 = 1.068093; q1 `reversed` DCG = 0.01/1.584963 + 0.1/2 + 1/2.321928 = 0.486986; q3 ideal DCG = 0.1 + 0.1/1.584963 = 0.163093.

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E02-REQ-01 | `perfect` and `reversed` | nDCG@10 per query: perfect 1.000000 / 1.000000 / 1.000000; reversed 0.455940 / 0.500000 / 0.693426; mean 0.549789 | `tests/unit/test_ranking_metrics.py::test_ndcg_official_gains_3q [unit, fixture]` |
| E02-REQ-02 | q1 `reversed` at K = 2 | Ideal DCG@2 = 1.063093 (A, B); nDCG@2 = 0.005935 | `tests/unit/test_ranking_metrics.py::test_ideal_dcg_uses_all_judged_sorted_by_gain [unit, fixture]` |
| E02-REQ-03 | q2 list [X, E, F] where X is unjudged | X adds 0 gain; nDCG@10 = (1/1.584963) ÷ 1 = 0.630930; X is not counted in any label count | `tests/unit/test_ranking_metrics.py::test_unjudged_product_zero_gain [unit]` |
| E02-REQ-04 | Build the `perfect` P-A report | `metrics.json` holds `ndcg@10`, `ndcg@20` and `map` keys; nDCG@20 = nDCG@10 here (lists of 3–4) | `tests/integration/test_protocols.py::test_ranking_report_metric_set [integration, fixture]` |
| E02-REQ-05 | `substitute_gains` E 1.0, S 0.5, C 0.01, I 0 on `reversed`; then the key unset | q1 0.520261, mean 0.571229, shown in a separate `ndcg_substitute_weighted@10` key next to `ndcg@10` 0.549789; with the key unset, no substitute-weighted key | `tests/unit/test_ranking_metrics.py::test_substitute_weighted_ndcg_beside_official [unit, fixture]` |
| E02-REQ-06 | A report dict with `ndcg_substitute_weighted@10` and no `ndcg@10` | Builder raises `ReportError` naming `ndcg@10`; no file written | `tests/gates/test_report_builder.py::test_reject_substitute_only_ndcg [gate]` |
| E02-REQ-07 | `perfect`, `reversed`, `ties` | Recall@1: perfect 0.666667, reversed 0.000000; Recall@2: reversed 0.166667, ties 0.833333; Recall@10 = 1.000000 for all three | `tests/unit/test_ranking_metrics.py::test_recall_at_k_3q [unit, fixture]` |
| E02-REQ-08 | Fixture config `[E, S]`; then `[E]` | Report header `relevant_labels: ["E","S"]`; with `[E]`, header `["E"]` and `reversed` MRR 0.291667 | `tests/integration/test_protocols.py::test_relevant_label_set_recorded [integration, fixture]` |
| E02-REQ-09 | `perfect`, `reversed`, `ties`; and `reversed` with cutoff 2 | MRR 1.000000 / 0.388889 / 1.000000; with cutoff 2: q1 0, q2 0, q3 0.5 → 0.166667 | `tests/unit/test_ranking_metrics.py::test_mrr_3q [unit, fixture]` |
| E02-REQ-10 | `perfect`, `reversed`, `ties` | AP reversed q1 0.416667, q2 0.333333, q3 0.583333; MAP 1.000000 / 0.444444 / 0.944444 | `tests/unit/test_ranking_metrics.py::test_map_3q [unit, fixture]` |
| E02-REQ-11 | K = 2 on `perfect` and `reversed` | Substitute P@2: 0.500000 / 0.166667; Substitute R@2: 1.000000 / 0.250000 over q1 and q3 | `tests/unit/test_ranking_metrics.py::test_substitute_precision_recall_3q [unit, fixture]` |
| E02-REQ-12 | q1 `perfect` top 3 with states A satisfied, B violated, C unknown; K = 3 | Suitable@3 = 1/3 = 0.333333 (A counts; B is Violated; C is a Complement) | `tests/unit/test_ranking_metrics.py::test_suitable_at_k [unit]` |
| E02-REQ-13 | Same list with no `constraint_states` on C | Suitable@3 for q1 is null with reason `missing_constraint_states`; the query is excluded from the mean and counted | `tests/unit/test_ranking_metrics.py::test_suitable_null_without_states [unit]` |
| E02-REQ-14 | `ties` (C and B both 0.8, C listed first) | Order [B, C, A, D]; q1 nDCG@10 0.567656, not 0.536557 (input order); mean 0.855885 | `tests/unit/test_ranking_metrics.py::test_tie_break_by_product_key [unit, fixture]` |
| E02-REQ-15 | `dups` | q1 deduplicated to [A, B, C, D]; nDCG@10 1.000000 (counting A twice would give 1.577799); report `duplicate_ids: 1` | `tests/unit/test_ranking_metrics.py::test_duplicate_ids_kept_once [unit, fixture]` |
| E02-REQ-16 | `empty` | nDCG@10, Recall@10, MRR and MAP all 0.000000; `n_queries` 3 | `tests/unit/test_ranking_metrics.py::test_empty_lists_score_zero [unit, fixture]` |
| E02-REQ-17 | `relevant_labels: [E]` on `reversed` | q3 has no E: MRR and MAP use q1 and q2 only (MRR 0.291667); report `excluded_no_relevant: 1`; Substitute R@2 excludes q2 with count 1 | `tests/unit/test_ranking_metrics.py::test_no_relevant_query_excluded_and_counted [unit, fixture]` |
| E02-REQ-18 | Pairs gold [E, E, E, S, C, I], predicted [E, E, S, S, I, I] | Per-class F1 E 0.800000, S 0.666667, C 0.000000, I 0.666667; Macro-F1 0.533333; Micro-F1 0.666667; confusion row E = [2, 1, 0, 0] | `tests/unit/test_classification_metrics.py::test_esci_macro_micro_f1 [unit, fixture]` |
| E02-REQ-19 | Same pairs | S-vs-not-S F1: S 0.666667, not-S 0.888889; Macro-F1 0.777778; Micro-F1 0.833333 | `tests/unit/test_classification_metrics.py::test_task3_s_vs_not_s [unit, fixture]` |
| E02-REQ-20 | Same pairs (no C predicted) | C precision 0.000000, no division error or warning raised | `tests/unit/test_classification_metrics.py::test_zero_division_is_zero [unit]` |
| E02-REQ-21 | P-D fixture `pd_tiny`, K = 3: q1 gold [satisfied, violated, unknown], q2 gold [satisfied, unknown, violated] | Violation rate 2/6 = 0.333333 | `tests/unit/test_constraint_metrics.py::test_violation_rate [unit, fixture]` |
| E02-REQ-22 | `pd_tiny` eligible flags q1 [T, T, T], q2 [T, T, F] | 5 shown eligible, 1 gold Violated among them → 0.200000 | `tests/unit/test_constraint_metrics.py::test_false_eligibility_rate [unit, fixture]` |
| E02-REQ-23 | `pd_tiny` system states: q1 item 3 unknown, q2 item 2 satisfied | Gold-Unknown cases 2, reported Unknown 1 → 0.500000 | `tests/unit/test_constraint_metrics.py::test_unknown_detection_rate [unit, fixture]` |
| E02-REQ-24 | `pd_tiny` types: q1 item 2 negation, q2 item 3 numeric, others categorical | Seven type rows present; negation and numeric each show 1 violated result; per-type counts sum to the totals | `tests/unit/test_constraint_metrics.py::test_per_type_breakdown [unit, fixture]` |
| E02-REQ-25 | Gold spans {(power_w, 10, 14), (length_m, 15, 17)}, predicted {(power_w, 10, 14), (length_m, 14, 17)}, query side and product side | power_w F1 1.000000; length_m F1 0.000000; both sides reported separately | `tests/unit/test_constraint_metrics.py::test_span_f1_exact_match [unit]` |
| E02-REQ-26 | Confidences [0.85, 0.85, 0.65, 0.65], correct [1, 0, 1, 1], 10 bins | ECE 0.350000; bins (0.8, 0.9]: n 2, accuracy 0.5, confidence 0.85; (0.6, 0.7]: n 2, accuracy 1.0, confidence 0.65 | `tests/unit/test_calibration.py::test_ece_and_reliability_bins [unit]` |
| E02-REQ-27 (OKR-4) | Run `pytest -m "not needs_data and not slow and not gpu and not bench"` | Every value in `tests/fixtures/metrics_3q/EXPECTED.md` matches to 6 decimals; changing one gain to 0.2 fails the run | `tests/integration/test_metrics_3q_fixture.py::test_all_expected_values [fixture]` |
| E02-REQ-28 | Evaluate `perfect` as system B0 under P-A | `per_query/P-A-validation.jsonl` has 3 lines, each with `query_id`, `system_id`, `protocol`, `ranked[]` (`product_id`, `score`, `rank`) and `degraded[]` | `tests/integration/test_protocols.py::test_ct12_lines_have_spine_fields [integration, fixture]` |
| E02-REQ-29 | Stub retriever raises `retrieval_unavailable` on q2 | q2 line has `ranked: []` and `failed: true`; q2 scores 0 and stays in `n_queries` 3 | `tests/integration/test_protocols.py::test_failed_query_counted [integration, fixture]` |
| E02-REQ-30 | P-A over the fixture plus product Z (unjudged for every query) | Z never appears in any P-A ranked list; a row with `small_version` 0 is not scored | `tests/integration/test_protocols.py::test_pa_judged_list_only [integration, fixture]` |
| E02-REQ-31 | P-B with a stub retriever over a 12-product fixture catalog | The retriever receives all 12 catalog keys; `index_ids[]` and catalog hash are in the header | `tests/integration/test_protocols.py::test_pb_full_catalog [integration, fixture]` |
| E02-REQ-32 | P-C on the 6 classification pairs plus one `large_version` 0 pair | 6 pairs scored; the seventh is absent from the confusion matrix | `tests/integration/test_protocols.py::test_pc_large_version_pairs [integration, fixture]` |
| E02-REQ-33 | P-D with `pd_tiny` and its freeze manifest; then without the manifest | Header records the freeze hash; without the manifest the evaluator raises naming CT-16 | `tests/integration/test_protocols.py::test_pd_reads_frozen_gold_only [integration, fixture]` |
| E02-REQ-34 | P-E: `test_unseen_product` = [q1], `unseen_product_ids` = [A, D] | q1 scored over A and D only: `perfect` [A, D] gives nDCG@10 1.000000; B and C ignored | `tests/integration/test_protocols.py::test_pe_unseen_products_only [integration, fixture]` |
| E02-REQ-35 | Build any report | `metrics.json` has every CT-13 common-header key, including `split_manifest_sha256`, `run_ids[]`, `seeds[]`, `hardware`, `evidence_label`, `limitations[]` | `tests/gates/test_report_builder.py::test_common_header_complete [gate]` |
| E02-REQ-36 | P-B report missing `mrr` | `ReportError` naming `mrr` | `tests/gates/test_report_builder.py::test_missing_required_metric_fails [gate]` |
| E02-REQ-37 | Build a P-B and a P-E report | Both carry `recall_is_lower_bound: true`; a P-A report does not | `tests/gates/test_report_builder.py::test_lower_bound_flag [gate]` |
| E02-REQ-38 | P-B report with `comparable_to: amazon-task1-baseline-0.83` | `ReportError` naming `comparable_to`; the same field on P-A is accepted | `tests/gates/test_report_builder.py::test_comparable_to_pa_only [gate]` |
| E02-REQ-39 | Comparison of a P-A row with a P-B row | `ReportError` naming `P-A` and `P-B`; no comparison written | `tests/gates/test_report_builder.py::test_cross_protocol_rejected [gate]` |
| E02-REQ-40 | Row whose `run_ids[0]` has no `run.json`; row whose per-query path is missing | Each rejected, naming the missing path | `tests/gates/test_report_builder.py::test_row_needs_run_record_and_per_query [gate]` |
| E02-REQ-41 | Comparison report with empty `limitations` | `ReportError` naming `limitations`; each of the 14 §9 fields tested the same way | `tests/gates/test_report_builder.py::test_template_fields_required [gate]` |
| E02-REQ-42 | Comparison `perfect` vs `reversed` with decision drop, outcome negative | The comparison stays in `comparisons[]` and in the rendered table | `tests/gates/test_report_builder.py::test_negative_results_kept [gate]` |
| E02-REQ-43 | Recompute from the stored `reversed` CT-12 file | Recomputed `metrics.json` equals the stored file key by key | `tests/integration/test_protocols.py::test_recompute_from_per_query [integration, fixture]` |
| E02-REQ-44 | `perfect` vs `reversed` (per-query deltas 0.544060, 0.500000, 0.306574; mean 0.450211); then identical systems; then A [0.9, 0.8, 0.7] vs B [0.7, 0.6, 0.5] | First: 0.306574 ≤ low ≤ 0.450211 ≤ high ≤ 0.544060; identical: [0, 0]; constant delta: [0.2, 0.2]; resamples draw query IDs, never single pairs | `tests/unit/test_bootstrap.py::test_paired_bootstrap_known_inputs [unit, fixture]` |
| E02-REQ-45 | Run twice with seed 7 and `n_resamples` 1000; then seed 8 | Identical bounds for seed 7; entry records `n_resamples: 1000`, `seed: 7`, `paired: true` | `tests/unit/test_bootstrap.py::test_resample_settings_recorded_and_deterministic [unit]` |
| E02-REQ-46 | System A has q1–q3, system B has q1–q2 | `ValueError` naming q3 | `tests/unit/test_bootstrap.py::test_unpaired_queries_raise [unit]` |
| E02-REQ-47 | `perfect` vs `reversed` | Entry holds `ci95_a`, `ci95_b` and `ci95_low`/`ci95_high`; `ci95_a` = [1, 1] | `tests/unit/test_bootstrap.py::test_per_system_intervals_recorded [unit, fixture]` |
| E02-REQ-48 | Three run records of one system, nDCG@10 0.50, 0.52, 0.54 | Report lists the three values, mean 0.520000, sample sd 0.020000 | `tests/gates/test_report_builder.py::test_multi_seed_summary [gate]` |
| E02-REQ-49 | Main model with one seed | `limitations[]` holds "1 seed (fewer than 3)" | `tests/gates/test_report_builder.py::test_few_seeds_limitation [gate]` |
| E02-REQ-50 | Fixture sources q1 Negations, q2 Behavioral, q3 Behavioral on `reversed` | Breakdown nDCG@10: Negations 0.455940 (n 1), Behavioral 0.596713 (n 2) | `tests/integration/test_protocols.py::test_source_bucket_breakdown [integration, fixture]` |
| E02-REQ-51 | Records with `category` cable / cable / laptop; then records without it | Breakdown has `cable` (n 2) and `laptop` (n 1); without the field no category block and no error | `tests/integration/test_protocols.py::test_category_breakdown_when_present [integration, fixture]` |
| E02-REQ-52 | `ties` vs `reversed`, `n_examples: 1` (deltas q1 +0.111716, q2 +0.500000, q3 +0.306574); then `reversed` vs `ties` | First: win list [q2], loss list empty (no negative delta); second: loss list [q2] (−0.500000), win list empty | `tests/gates/test_report_builder.py::test_win_loss_examples [gate]` |
| E02-REQ-53 | Split loader called with `caller` trainer, miner, calibrator, router for each of `test_official`, `test_unseen_product`, `challenge` | 12 calls, each raises `FrozenSplitError`; `train` and `validation` load | `tests/gates/test_frozen_guard.py::test_training_loader_refuses_frozen [gate]` |
| E02-REQ-54 | Evaluation loader request for `test_official` without the flag; with the flag but no config hash | Both raise `FrozenSplitError`; no label file opened | `tests/gates/test_frozen_guard.py::test_evaluation_needs_flag_and_hash [gate]` |
| E02-REQ-55 | Fixture CT-04 with `frozen: true`, no freeze record, flagged request for `test_official` | `FrozenSplitError` "no freeze record"; ledger unchanged | `tests/gates/test_frozen_guard.py::test_test_split_before_freeze_raises [gate]` |
| E02-REQ-56 | Freeze record hash `aaa…`, request hash `bbb…` | `FrozenSplitError` naming both hashes | `tests/gates/test_frozen_guard.py::test_config_hash_mismatch_raises [gate]` |
| E02-REQ-57 | Flagged request with matching hash | Ledger gains one line {split, config hash, run_id, time}; the run record lists the opening | `tests/gates/test_frozen_guard.py::test_opening_logged [gate]` |
| E02-REQ-58 | Ledger holds `test_official` under hash `aaa…`; new freeze record and request under `ccc…`; then a repeat under `aaa…` | `ccc…` raises `FrozenSplitError` "already opened"; the `aaa…` repeat is allowed and logged as a repeat | `tests/gates/test_frozen_guard.py::test_second_opening_other_hash_raises [gate]` |
| E02-REQ-59 | Flagged P-D request for `challenge` with a config hash, no freeze record | Read allowed; ledger line written; a trainer request for `challenge` still raises | `tests/gates/test_frozen_guard.py::test_challenge_reads_logged [gate]` |
| E02-REQ-60 | Fixture `run.json` without `seed`; another without `split_manifest_sha256` | Gate fails naming `seed`, then `split_manifest_sha256` | `tests/gates/test_run_record_gate.py::test_missing_seed_or_split_hash_fails [gate]` |
| E02-REQ-61 | `selection_reason` "test_official ndcg@10"; then "validation ndcg@10" | First fails naming the split; second passes | `tests/gates/test_run_record_gate.py::test_selection_on_validation_only [gate]` |
| E02-REQ-62 | Scan `src/substituterank/{evaluation,retrieval,inference}/` imports | No module name starts with `tensorserve`; a planted fixture import fails the test | `tests/unit/test_import_boundary.py::test_no_tensorserve_imports [unit]` |

Verify: run `uv run pytest -m "not needs_data and not slow and not gpu and not bench"`; the 3-query fixture gives mean nDCG@10 1.000000 / 0.549789 / 0.855885 for `perfect` / `reversed` / `ties`, a P-A vs P-B comparison is rejected, and a flagged `test_official` request before any freeze record raises `FrozenSplitError`.

## References

- parent — docs/bmad/initiative-substituterank/tickets/epic-evaluation-harness-and-baselines/epic-evaluation-harness-and-baselines.md, section Requirements
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md (AD-7, AD-8, AD-16, AD-17, AD-19), Test architecture
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md (CT-04, CT-11, CT-12, CT-13, CT-16)
- plan — docs/plans/BENCHMARK_PLAN.md, sections 1, 5, 6, 9
- plan — docs/plans/BUILD_PLAN.md, section 2 (S1 exit gate)

## Notes

- Assumption: nDCG uses linear gains with a log2(rank + 1) discount, as in the ESCI baseline code; B-A0 (story 3, story 4) is the external check.
- Assumption: duplicate IDs are deduplicated with a count rather than rejected; queries with no relevant judgment are excluded with a count; undefined precision or recall is zero; span F1 uses exact (attribute, start, end) matches. Each is a metric mechanic the owner can reverse.
- Assumption: Suitable@K follows BENCHMARK_PLAN §5.2 verbatim, so an E or S product with an Unknown (not Violated) state counts as suitable; a product with no states at all gives null.
- Assumption: a repeat opening under the same frozen config hash counts as the same opening (it reproduces, as E07's demo step 5 needs) and is logged as a repeat; a different hash is refused. The opening ledger path (`experiments/frozen-openings.jsonl`) is decided in the build plan.
- Assumption: the percentile method gives the 95% bootstrap bounds; the build plan may pick BCa if the owner asks.
- Open question: Recall@K, MRR and MAP default relevant label set until O-04 is answered; story 2 reports E-only and E + S side by side until then (epic Notes).
- Open question: How "a paired-bootstrap 95% CI of the delta excluding 0 (D-019)" in the OKR bands is read: delta CI excluding zero or the two systems' own CIs not overlapping; E02-REQ-47 records both (epic Notes).
- Decision (2026-12-22, design check before build): `src/substituterank/evaluation/` holds pure-Python/numpy metric functions (`ranking`, `classification`, `constraint_metrics`, `calibration`), a `bootstrap` module that resamples whole query IDs (percentile CI, plus `ci_excludes_zero` for the D-019 reading), thin protocol runners that take a stub-able `rank_fn` and write CT-12 JSONL (`protocols`), one validating CT-13 builder (`report`), a single `check_access`/`load_split_ids` guard (`guard`) and the run-record and import-boundary gates (`gates`). No new dependency, no class hierarchy, no CLI yet: E03 adds the command when a real system runs. Reason: the simplest design that meets CT-12/CT-13, AD-7 and all 62 Verification rows.
- Decision (2026-12-22, build): metric mechanics fixed by the hand values: Substitute P@K averages over every query (denominator K), while recall-type metrics, MRR and MAP skip queries without a relevant label and count them (`excluded_no_relevant`, `excluded_no_substitute`); nDCG skips a query only when its ideal DCG is 0. Tie-break and dedup run at scoring time, so CT-12 keeps the system's raw output. P-A and P-E drop any ranked product outside the judged candidates. A freeze record is a JSON file with `config_sha256`; the guard needs one for the test splits but not for `challenge`, whose CT-16 freeze hash goes in the P-D report header (`challenge_freeze_sha256`). No Verification value needed a fix; every row was re-checked by hand before coding.
