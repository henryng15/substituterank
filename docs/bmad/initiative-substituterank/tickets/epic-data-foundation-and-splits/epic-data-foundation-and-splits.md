---
type: epic
title: "Data foundation and splits"
parent: initiative-substituterank
covers: ["CAP-1", "E01"]
okrs: ["OKR-1", "OKR-2", "OKR-8", "OKR-11"]
invariants: ["INV-1", "INV-2", "INV-3", "INV-4", "INV-5", "INV-6", "INV-7", "INV-22", "INV-23", "INV-24"]
sources: ["docs/bmad/initiative-substituterank/initiative-substituterank.md", "docs/bmad/initiative-substituterank/prd-substituterank/prd-substituterank.md", "docs/DECISIONS.md", "docs/plans/BUILD_PLAN.md", "docs/plans/TRAINING_PLAN.md", "docs/plans/BENCHMARK_PLAN.md", "docs/ARCHITECTURE.md", "docs/RESEARCH_FOUNDATION.md"]
companions: ["docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md", "docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md", "docs/bmad/initiative-substituterank/spine-prd-crosswalk.md"]
after: []
refined: false
risk: high
---

# Data foundation and splits

## Description

This epic delivers a reproducible ESCI US data pipeline and frozen splits that every other epic reads. It is E01 of the [initiative](../../initiative-substituterank.md), adopted verbatim from the [PRD Epic Map](../../prd-substituterank/prd-substituterank.md); it advances in S0, S1 (Core). Its Requirements below were derived on 2026-12-21 from the PRD Epic Map detail, the architecture spine and contracts (v1.1.0), and the settled plans. It stays `refined: false` only because the unseen-product test definition is unsettled (see Notes); every other line is settled.

## Outcome

Every other epic reads one reproducible ESCI US data pipeline and one frozen, hashed split manifest, so a clean rerun from raw files reproduces the split hashes and the S0 note fixes compute, licenses, counts and the latency budget L.

## OKRs

| ID | Measure | Baseline | Passable | Good | Excellent | How Measured | Owning Stories |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **OKR-1 — Ranking quality** | nDCG@10 (and @20, MAP) with official ESCI gains | Not measured. Reference: Amazon 0.83 (P-A) | B4 beats B0 and B1 with a paired-bootstrap 95% CI of the delta excluding 0 (D-019) on validation (P-A, P-B) | Frozen final system (B8) beats B0 and B1 with a paired 95% CI of the delta excluding 0 (D-019) on the official test, opened once (P-A); P-E reported beside it | A stretch item (e.g. domain-adaptive MLM) adds a measured gain over its supervised baseline (B4 or B5) with CIs; threshold TARGET_ONLY | P-A, P-B, P-E; validation at S1–S5; test once at S6 | 3 (validation, `test_official`, `test_unseen_product` with hashes and label distributions; E02 reads the bands) |
| **OKR-2 — Candidate recall** | Recall@10/50/100 and MRR, judged-recall lower bound | Not measured | S2 exit: B2/B3 beats B1 on validation Recall@100, or an error analysis explains why not | Experiment C (B3) beats experiment A (B2) with a paired 95% CI of the delta excluding 0 (D-019); Recall@100 "finds most known suitable products", exact threshold TARGET_ONLY (set after S1, OQ-2) | Pooled audit (about 50 queries) sizes the lower-bound bias; HNSW approximate-index recall reported against exact top-K | P-B, P-E; after each mining round (S2); S6 | 2 (full US catalog with `catalog_sha256`, judged candidate groups; E02 and E03 read the bands) |
| **OKR-8 — End-to-end latency** | p50/p95/p99 latency (ms, client-observed, warm; cold start separate), per-stage breakdown, QPS at stated concurrency, peak RSS/VRAM | Not measured. Working budget L = 200 ms p95, TARGET_ONLY (OQ-3) | L fixed for the documented serving hardware in S0/S1 and recorded with the hardware | Chosen configuration meets p95 ≤ L on the documented hardware (the source target is "test the p95 < 200 ms target") | ONNX/INT8 or HNSW adds a point to the Pareto frontier with its quality delta | P-F, fixed query trace; L in S0/S1; traces in S5, S6 | 1 (L and the serving hardware in the S0 note, Passable band) |
| **OKR-11 — Completion and traceability** | 12-item completion tracker ([expectations §8](../../../../plans/IDEAL_EXPECTATIONS.md#8-completion-tracker-012)); share of reported numbers linked to raw outputs | 0/12 | Core items done: 1, 2, 3, 4, plus the Core parts of 5, 7 and 10 | 12/12 done with gaps recorded (S6 exit) | Each chosen S7 item has its own question, baseline, ablation and leakage check | Tracker review after each milestone (build plan §5) | 1 (S0 numbers cite run IDs), 3 (tracker item 1: reproducibility gate MEASURED) |

Counter-metrics that bind this epic (PRD, verbatim):

- **P-E unseen-product results beside the official test** keep **OKR-1** honest against memorized products.
- **Approximate-index recall** (HNSW vs exact top-K) keeps **OKR-8** honest when ANN buys speed.
- **Pooled audit of unjudged results** keeps **OKR-2** honest about the lower bound.
- **Negative and flat results kept in every report** keep **OKR-11** honest.

Bands are proposals the owner has not reviewed (PRD A-1, OQ-9); every value is TARGET_ONLY until a real run is recorded (D-002). E01 reads no band itself: it produces the inputs and hashes every band cites (INV-22).

## Invariants

This epic inherits every INV-1 … INV-24 from the parent. These bind it most directly (PRD, verbatim):

- **INV-1 — Query-grouped splits:** The split builder shall place each query_id and each near-duplicate query cluster in exactly one split.
- **INV-2 — Validation-only selection:** The training and evaluation pipeline shall make every hyperparameter, checkpoint, K, threshold, λ, temperature and filter-vs-demote choice on the validation split.
- **INV-3 — Test opened once:** The owner shall open the official test and the unseen-product test once, in S6, with the configuration frozen.
- **INV-4 — Unseen products stay unseen:** IF an unseen-product test product is in training pairs, the MLM corpus or MAVE training rows, THEN the leakage test shall fail the rebuild.
- **INV-5 — Locale-safe join:** The preprocessing pipeline shall join examples to products on (`product_locale`, `product_id`).
- **INV-6 — Signal-preserving text:** The preprocessing pipeline shall keep numbers, units, model numbers and the words *not*, *without* and *no*.
- **INV-7 — US locale only:** IF a non-US row reaches the processed data, THEN the data contract check shall fail the build.
- **INV-22 — Protocol-labelled numbers:** Each reported number shall name its protocol, split manifest hash, command, config, seed, hardware and raw per-query output path.
- **INV-23 — TensorServe independence:** SubstituteRank shall share no code, data, model or gate with TensorServe (D-006).
- **INV-24 — Owner-gated actions:** IF a download, training run, paid compute, commit, push or public deployment lacks the owner's explicit approval, THEN the agent shall not start the action.

## Requirements

Derived from the PRD Epic Map E01 detail, BUILD_PLAN.md §2 (S0, S1), TRAINING_PLAN.md §1 and §9, ARCHITECTURE.md §2 and §5, RESEARCH_FOUNDATION.md §2, the spine (AD-5, AD-6, AD-12, AD-13, AD-14, AD-17, AD-18, AD-19, AD-21, Test architecture) and contracts CT-01 … CT-05 and CT-11. Implementation detail stays in the [contracts companion](../../arch-spine-substituterank/arch-spine-substituterank-contracts.md).

### Project scaffold and shared setup

- **E01-REQ-01 — Package and lockfile:** The repository shall define the `substituterank` package in a src-layout `pyproject.toml` with a `uv.lock` lockfile.
- **E01-REQ-02 — Registered markers:** The pytest configuration shall register exactly the markers `unit`, `data`, `fixture`, `smoke`, `integration`, `api`, `gate`, `needs_data`, `slow`, `gpu` and `bench`.
- **E01-REQ-03 — Strict markers:** IF a test carries an unregistered marker, THEN pytest shall fail the run.
- **E01-REQ-04 — Offline default selection:** WHEN the default selection `-m "not needs_data and not slow and not gpu and not bench"` runs, the test suite shall block every network connection.
- **E01-REQ-05 — Fixture-only default:** WHEN the default selection runs, the test suite shall read data only from `tests/fixtures/`.
- **E01-REQ-06 — Ignored artifacts:** The `.gitignore` shall ignore `data/raw/`, `data/processed/`, `.env`, `mlruns/`, `/models/`, `/checkpoints/` and `/indexes/`.
- **E01-REQ-07 — Tracked hand-made data:** The `.gitignore` shall leave `data/challenge_sets/` and `tests/fixtures/` tracked.
- **E01-REQ-08 — TensorServe independence:** The `pyproject.toml` shall declare no path or git dependency on TensorServe.
- **E01-REQ-09 — Config hash:** WHEN a command resolves its config, the config loader shall record the SHA-256 of the config's canonical sorted-key JSON.
- **E01-REQ-10 — Seeding:** WHEN a command starts, the seeding utility shall seed Python, NumPy and, when installed, PyTorch from the config `seed`.
- **E01-REQ-11 — Run record:** WHEN an E01 command finishes, the run-record writer shall write `experiments/<run_id>/run.json` holding every CT-11 spine-fixed field.
- **E01-REQ-12 — Incomplete run record:** IF a required CT-11 field is missing, THEN the run-record writer shall raise an error without writing `run.json`.
- **E01-REQ-13 — No commit yet:** IF the repository has no commit, THEN the run-record writer shall record `git_commit` as null and `git_dirty` as true.
- **E01-REQ-14 — Secret never recorded:** The run-record writer shall keep the value of `RUNPOD_API_KEY` out of every run record and log file.
- **E01-REQ-15 — Tracker mirror:** WHEN a tracker backend is configured, the tracking adapter shall mirror the run record's params and metrics to that backend.
- **E01-REQ-16 — Tracker failure:** IF the tracker backend raises or none is configured, THEN the tracking adapter shall still leave the CT-11 file complete.

### S0 feasibility

- **E01-REQ-17 — Hardware record:** WHEN the S0 hardware probe runs, the probe shall record CPU model, logical CPUs, RAM, free disk, OS and WSL kernel, and Python version.
- **E01-REQ-18 — GPU passthrough check:** WHEN the S0 hardware probe runs, the probe shall record the WSL GPU passthrough result with GPU name and VRAM when a GPU is visible.
- **E01-REQ-19 — No GPU visible:** IF `nvidia-smi` is absent, THEN the hardware probe shall record "no GPU visible" and exit with status 0.
- **E01-REQ-20 — Python pin:** The S0 note shall record the pinned Python version and the PyTorch and FAISS wheel check behind it.
- **E01-REQ-21 — License records:** The S0 note shall record a license and source URL for ESCI, BGE, DeBERTa-v3, MiniLM, MAVE / Amazon Review Data, WDC-PAVE and TREC data.
- **E01-REQ-22 — Unconfirmed license:** IF an asset's license is unconfirmed, THEN the S0 note shall mark that asset blocked for download.
- **E01-REQ-23 — Approval-gated download:** IF the owner's approval reference is absent, THEN the ESCI download command shall exit with an error before opening any network connection.
- **E01-REQ-24 — Raw manifest:** WHEN an approved ESCI download finishes, the download command shall write CT-01 with name, SHA-256, bytes and rows for each of the three files.
- **E01-REQ-25 — Raw hash mismatch:** IF a raw file's SHA-256 differs from CT-01, THEN the raw-data loader shall stop with an error naming that file.
- **E01-REQ-26 — US counts:** WHEN the S0 profile runs, the profile shall report US query and judgment counts per version and official split beside the published values.
- **E01-REQ-27 — Published discrepancies:** WHEN the S0 profile runs, the profile shall report the all-locale large-version judgment total and every distinct `split` value.
- **E01-REQ-28 — Raw label distribution:** WHEN the S0 profile runs, the profile shall report US E, S, C and I counts per version and official split.
- **E01-REQ-29 — Source values:** WHEN the S0 profile runs, the profile shall report each distinct `source` value with its US query count.
- **E01-REQ-30 — Embedding storage budget:** WHEN the S0 profile runs, the profile shall compute embedding storage as unique US products × 384 × 4 bytes.
- **E01-REQ-31 — Pilot budget:** The S0 note shall state the pilot-run time budget as steps × seconds per step, marking seconds per step TARGET_ONLY until measured.
- **E01-REQ-32 (OKR-8) — Latency budget L:** The S0 note shall record the latency budget L with the serving hardware and the owner's confirmation status (OQ-3).
- **E01-REQ-33 — Compute record:** The S0 note shall record the compute decision (D-011, D-013) and list O-13 and O-14 as owned by E03.
- **E01-REQ-34 — S1 blockers:** IF a decision that blocks S1 start has no owner answer in the S0 note, THEN the S0 gate check shall fail.
- **E01-REQ-35 (OKR-11) — Traceable S0 numbers:** The S0 note shall cite, for each measured number, the run ID of the run record that produced it.

### Preprocessing, serialization and catalog

- **E01-REQ-36 — US only:** The preprocessing pipeline shall write only rows with `product_locale` equal to `us` into CT-02 and CT-03.
- **E01-REQ-37 — Non-US guard:** IF a non-US row reaches the processed data, THEN the data contract check shall fail the build.
- **E01-REQ-38 — Locale-safe join:** The preprocessing pipeline shall join examples to products on (`product_locale`, `product_id`).
- **E01-REQ-39 — Missing product:** IF an example has no matching product row, THEN the data contract check shall fail the build, listing each missing product key.
- **E01-REQ-40 — Exact duplicates:** The preprocessing pipeline shall remove exact duplicate example rows.
- **E01-REQ-41 — Conflicting labels:** WHEN one (`query_id`, product key) pair carries different labels, the preprocessing pipeline shall resolve it by the `conflict_rule` in `configs/data.yaml`.
- **E01-REQ-42 — Invalid conflict rule:** IF `conflict_rule` is missing or names neither `drop` nor `majority`, THEN the preprocessing pipeline shall stop with a config error.
- **E01-REQ-43 — Label values:** IF an `esci_label` value is outside E, S, C and I, THEN the data contract check shall fail the build.
- **E01-REQ-44 — Data-quality report:** WHEN preprocessing finishes, the pipeline shall report duplicate rows removed, conflicting pairs, and missing values per text field and label.
- **E01-REQ-45 — HTML normalization:** The text normalizer shall strip HTML tags, unescape HTML entities and collapse whitespace in product text fields.
- **E01-REQ-46 — Signal-preserving text:** The text normalizer shall keep numbers, units, model numbers and the words *not*, *without* and *no*.
- **E01-REQ-47 — Signal loss:** IF a normalized field holds fewer digits or negation words than its tag-free source, THEN the data contract check shall fail the build.
- **E01-REQ-48 — Serialization order:** The serializer shall emit the fields `[TITLE] [BRAND] [COLOR] [FEATURES] [DESCRIPTION]` in that order, taking FEATURES from `product_bullet_point`.
- **E01-REQ-49 — Empty field:** IF a product field is empty, THEN the serializer shall omit that field and its marker.
- **E01-REQ-50 — Title-only variant:** WHEN the config selects the title-only variant, the serializer shall emit only the `[TITLE]` field.
- **E01-REQ-51 — Truncation priority:** IF serialized text exceeds the configured token budget, THEN the serializer shall cut DESCRIPTION, COLOR and BRAND text before FEATURES and TITLE text.
- **E01-REQ-52 — Serialization version:** The serializer shall stamp every output with its `serialization_version`.
- **E01-REQ-53 — Unknown serialization version:** IF the config names an unknown `serialization_version`, THEN the serializer shall raise an error.
- **E01-REQ-54 (OKR-2) — Catalog:** The preprocessing pipeline shall write CT-03 holding every unique US product, recording `n_products` and `catalog_sha256` in the run record.
- **E01-REQ-55 — Candidate groups:** The preprocessing pipeline shall write one query → candidate group per US query, holding each judged product key and label.
- **E01-REQ-56 — Source join:** The preprocessing pipeline shall attach each query's `source` value from the sources file to CT-02.
- **E01-REQ-57 — Processed label distribution:** WHEN preprocessing finishes, the pipeline shall report E, S, C and I counts per version for the processed examples.

### Splits, leakage and reproducibility

- **E01-REQ-58 — Official test:** The split builder shall place every US query whose official `split` equals `test` in `test_official`.
- **E01-REQ-59 — Query-grouped validation:** The split builder shall carve validation from official-train queries by whole `query_id`, sized by the configured fraction (default 0.10).
- **E01-REQ-60 — Near-duplicate clusters:** The split builder shall place each near-duplicate query cluster, found by the configured method, in exactly one split.
- **E01-REQ-61 — Cross-boundary cluster:** IF a near-duplicate cluster spans official train and official test, THEN the split builder shall remove its train-side queries from train and validation.
- **E01-REQ-62 — Unseen-product test:** The split builder shall write `test_unseen_product` and `unseen_product_ids`, each listed product absent from every train and validation candidate group.
- **E01-REQ-63 (OKR-1) — Split manifest:** WHEN the split build finishes, the split builder shall write CT-04 with query file, hash, `n_queries`, `n_pairs` and label distribution per split.
- **E01-REQ-64 — Manifest hash:** The split builder shall compute `split_manifest_sha256` over the canonical JSON of CT-04 without that field.
- **E01-REQ-65 — Frozen splits:** The split builder shall mark `test_official`, `test_unseen_product` and `challenge` as frozen in CT-04.
- **E01-REQ-66 — Unknown schema version:** IF a reader finds an unknown `schema_version` in CT-01 or CT-04, THEN the reader shall stop with an error.
- **E01-REQ-67 — Query leakage:** IF a `query_id` or near-duplicate cluster appears in two splits, THEN the leakage test shall fail the rebuild.
- **E01-REQ-68 — Row carving:** IF a validation query has a judged pair outside validation, THEN the leakage test shall fail the rebuild.
- **E01-REQ-69 — Unseen-product leakage:** IF an unseen-product test product is in training pairs, the MLM corpus or MAVE training rows, THEN the leakage test shall fail the rebuild.
- **E01-REQ-70 — TREC overlap guard:** IF TREC training qrels share a query or product with the ESCI official test, THEN the leakage check shall fail.
- **E01-REQ-71 — Split reproducibility:** WHEN the pipeline reruns from raw files with the same config and seed, the pipeline shall reproduce `split_manifest_sha256` and `catalog_sha256` exactly.
- **E01-REQ-72 (OKR-11) — Reproducibility evidence:** WHEN the reproducibility gate passes on real ESCI, the run record shall carry evidence label MEASURED and both hashes.

## Story Coverage Matrix

| Story | Chunky Vertical Slice | Requirements Covered | Binding Invariants | OKRs Moved |
| --- | --- | --- | --- | --- |
| **1** [S0 note from an approved, hashed ESCI snapshot](tickets/story-s0-note-from-an-approved-hashed-esci-snapshot.md) | Scaffold, shared run-record and config setup, hardware and GPU-passthrough probe, licenses, approval-gated download with CT-01 hashes, raw profile (counts, labels, `source`, discrepancies, budgets, L), S0 note and gate | E01-REQ-01 … E01-REQ-35 | INV-22, INV-23, INV-24 | OKR-8, OKR-11 |
| **2** [Raw ESCI files rebuild into clean US examples and catalog](tickets/story-raw-esci-files-rebuild-into-clean-us-examples-and-catalog.md) | US filter, locale-safe join, dedupe, conflicting labels, HTML normalization, serialization CT-05, catalog CT-03 with hash, candidate groups, data contract checks, data-quality report | E01-REQ-36 … E01-REQ-57 | INV-5, INV-6, INV-7, INV-22 | OKR-2 |
| **3** [Frozen split manifest rebuilds leakage-free from raw files](tickets/story-frozen-split-manifest-rebuilds-leakage-free-from-raw-files.md) | Official test, query-grouped validation with near-duplicate clusters, unseen-product test, CT-04 with hashes, leakage tests incl. MAVE / MLM / TREC guards, reproducibility gate | E01-REQ-58 … E01-REQ-72 | INV-1, INV-2, INV-3, INV-4, INV-22 | OKR-1, OKR-11 |

## Done when

- Exit gate (PRD Epic Map, verbatim): S0 — "A written S0 note with measured counts and hashes. Storage and time budget for embeddings (≈ catalog size × 384 × 4 bytes for FP32) and for a pilot run. Every open decision blocking S1 resolved. **Exit:** the owner approves the S1 scope." S1 (shared with E02) — "Re-running from raw files reproduces the split hashes and baseline numbers. Leakage tests pass. **Exit:** baseline results reproduce from stored data and config." E01 owns the split-hash half; E02 owns the baseline-number half.
- Check when done (PRD Epic Map): a clean rerun from raw files reproduces the split hashes (`tests/gates/test_reproducibility.py` under `gate` + `needs_data` + `slow`, run record labelled MEASURED; OKR-11 tracker item 1).
- OKR-8 Passable holds: the S0 note records L with the documented serving hardware and the owner's confirmation (OQ-3). OKR-1 and OKR-2 inputs exist: validation, `test_official`, `test_unseen_product` and the full US catalog, each with hash, counts and label distribution; E02 and later epics read the bands on validation (INV-2).
- The default CPU test selection (`-m "not needs_data and not slow and not gpu and not bench"`) passes, including this epic's tests: `unit` (HTML normalization, serialization keeps "100W", "2m", "not", "without", "no", "A2337", "6.6 ft"), `data` on the tiny fixture, `gate` on the S0 note and the fixture rebuild; `data` + `needs_data` pass on real ESCI after download approval.
- Every number this epic reports names its split manifest hash or raw manifest hash, command, config, seed, hardware and run record path (INV-22), and the after-milestone checklist (BUILD_PLAN.md §5) has run: README, diagrams, limitations, evidence rows, negative results kept.

## Boundaries

- Non-goal: BM25 (B0), pretrained BGE (B1), B-A0 and the evaluator; E02 builds them (PRD A-3).
- Non-goal: Spanish and Japanese locales (D-004, INV-7).
- Non-goal: committing raw or processed datasets, model weights, indexes or tracker stores (AGENTS.md).
- Non-goal: training any model; S0 and S1 run on option A, local CPU (BUILD_PLAN.md §3, D-013).
- Non-goal: the frozen-test access guard that raises when a trainer asks for a frozen split (AD-7); E02 builds it on the `frozen: true` flags this epic writes.
- Non-goal: the challenge set (CT-16); E05 builds it. CT-04 holds only a null `challenge` pointer until E05 freezes a version.
- Touch point: Amazon ESCI (`amazon-science/esci-data`, Apache-2.0) — downloaded only after owner approval, SHA-256 recorded in CT-01; owner: epic-data-foundation-and-splits.
- Touch point: model and dataset licenses (BGE, DeBERTa-v3, MiniLM, MAVE / Amazon Review Data, WDC-PAVE, TREC) — checked and recorded in the S0 note; consumed by E02–E08.
- Touch point: experiment tracker (O-09: local MLflow or Weights & Biases) — opened here as a thin adapter that mirrors CT-11 run records (AD-13); consumed by every later epic; owner: epic-data-foundation-and-splits.
- Touch point: latency budget L and the S0 hardware record — written in the S0 note; consumed by epic-efficient-inference (L) and by the training epics, which train on RunPod from S2 (D-011, D-013).
- Touch point: RunPod account (O-13) and spend caps (O-14) — referenced in the S0 note only; owner: epic-neural-retrieval-hard-negatives.
- Touch point: the leakage checks for MAVE rows, an MLM corpus and TREC qrels — built here as guards on product and query ID lists; run on real data by epic-constraint-intelligence-and-challenge-set (MAVE) and epic-stretch-extensions (MLM, TREC).

## Epic Map detail

Copied verbatim from the PRD Epic Map so this epic stands alone for refinement.

- **Milestones / tier / after:** S0, S1 · Core · after: owner's start (no epic).
- **Owns / moves:** CAP-1 · OKR-1, OKR-2, OKR-8 (fixes L), OKR-11 · tracker item 1 · supports SR-T1.
- **Outputs:** S0 note; `configs/data.yaml`; processed parquet (git-ignored); query → candidate groups; split manifest with hashes (official train/test, query-grouped validation, unseen-product test); leakage tests; data contract checks; label distribution per split and version; missing-value report.

Saved for this epic:

- Compute is fixed: local CPU for S0–S1, RunPod for GPU training from S2 (D-011, D-013; O-02 resolved). S0 still records the hardware.
- S0 inspects hardware, including Windows-host GPU passthrough to WSL, disk and Python env; measured 2026-12-21: WSL2, 16 logical CPUs, 19 GB RAM, about 827 GB free, no GPU (`nvidia-smi` not found).
- S0 checks and records licenses: ESCI (Apache-2.0), BGE, DeBERTa-v3, MiniLM, MAVE / Amazon Review Data terms, WDC-PAVE, TREC data. ESCI download only after approval.
- S0 confirms two discrepancies: the ESCI README text total (2,621,738) differs from its table sum (2,621,288); the paper shows a separate public test split (e.g. US Task 1 public test 4,477 queries).
- Published sizes to re-measure: reduced US 29,844 queries (train 20,888 / test 8,956), 601,354 judgments; large US 97,345 queries (train 74,888 / test 22,458), 1,818,825 judgments; unique US product count measured in S0.
- Files: `shopping_queries_dataset_examples.parquet`, `…_products.parquet`, `…_sources.csv`; SHA-256 for each; keep both `small_version` and `large_version` flags.
- Remove exact duplicates; count conflicting labels for one (query, product) pair; keep the resolution rule (drop or majority) in config.
- Normalize HTML (strip tags, unescape, collapse whitespace) with unit tests on "100W", "2m", "not", "without", "no", "A2337", "6.6 ft".
- Validation is about 10% of train queries, grouped by query_id; near-duplicate queries (normalized text or embedding similarity above a threshold) are grouped first.
- Unseen-product test: products that appear only in test queries; the query is held out with those products.
- Contract failures to detect: missing product rows after the join; conflicting labels; non-US rows; HTML stripping that removes digits or "not"/"without"; a near-duplicate query in two splits; validation carved by row.
- Embedding storage estimate ≈ catalog size × 384 × 4 bytes (FP32).
- S0 fixes the latency budget L for the serving hardware (consumed by E06).

Architecture anchors (spine v1.1.0 and contracts; the spine now uses the PRD's ids):

- Spine capability map row E01: `data_processing/`, `configs/data.yaml`; AD-5, AD-6, AD-14, AD-17, AD-19; produces CT-01 … CT-05, opens the CT-11 writer.
- Architecture decisions also binding here: AD-1, AD-12, AD-13, AD-18, AD-21 (CPU-first verification, `RUNPOD_API_KEY` only in `.env`).
- Contracts: CT-01 raw data manifest, CT-02 processed examples, CT-03 product catalog and catalog hash, CT-04 split manifest, CT-05 product text serialization; first writer of CT-11 run records.
- Failure paths: none of FP-1 … FP-8 (offline epic); the contract failures to detect are E01-REQ-25, -37, -39, -43, -47, -66 … -70.
- Test layers first needed here: `unit`, `data`, `data` + `needs_data`, `gate`, `gate` + `needs_data` + `slow` (crosswalk §6).

## References

- parent — docs/bmad/initiative-substituterank/initiative-substituterank.md, sections Capabilities, Invariants, Notes
- prd — docs/bmad/initiative-substituterank/prd-substituterank/prd-substituterank.md, section Epic map › E01: Data foundation and splits
- prd — docs/bmad/initiative-substituterank/prd-substituterank/prd-substituterank.md, sections OKRs, Invariants, Shared nouns and seams, Journeys, Deferred decisions and risks
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, sections Invariants and decisions, Consistency conventions, Structural seed and operations, Test architecture, Contract index, Explicitly deferred decisions
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, CT-01 … CT-05, CT-11
- crosswalk — docs/bmad/initiative-substituterank/spine-prd-crosswalk.md, rows for E01
- plan — docs/plans/BUILD_PLAN.md, sections 2 Milestones, 3 Compute plan, 5 Checklist after each milestone
- plan — docs/plans/TRAINING_PLAN.md, sections 1.1 Preprocessing, 1.2 Splits, 8.1 Scale-up ladder, 9 Required record
- plan — docs/plans/BENCHMARK_PLAN.md, sections 1 Evaluation protocols, 3 Quality–latency optimization
- architecture — docs/ARCHITECTURE.md, sections 2 Product text format, 5 Data contracts, 7 Codebase structure
- research — docs/RESEARCH_FOUNDATION.md, sections 2.2 Two versions, 2.3 Files and columns, 7 Tools and checkpoints, 8 Corrections
- decisions — docs/DECISIONS.md, D-002, D-004, D-006, D-009, D-011, D-012, D-013; O-01, O-03, O-09, O-13, O-14

## Notes

- Waits on the owner's start because: S0 "requires the owner's start" (BUILD_PLAN.md §2), and INV-24 bars any download without approval.
- Decision: 2026-12-21 — O-02 (compute) is resolved → D-011: paid GPU training on RunPod is authorized under the BUILD_PLAN.md §3.1 guardrails; local CPU (option A) still covers S0–S1, evaluation and latency benchmarks. The S0 note still records hardware, including any Windows-host GPU passthrough.
- Decision: 2026-12-21 — D-013 makes RunPod the default for GPU training from S2; nothing in E01 rents a GPU. SC-12 and SC-13 no longer touch this epic.
- Decision: 2026-12-21 — SC-1 is settled for this epic by spine v1.1.0, which follows the PRD (B0 BM25, its CT-10 manifest and B1 belong to E02). SC-11 is settled by D-012 (code, config and run folders may sit at the root; documentation stays under `docs/`).
- Decision: 2026-12-21 — PRD judgment gate: no `prd-epic` is needed. The PRD Epic Map detail, the spine contracts and the settled plans already fix behaviour, failure paths and measurement for every line except the unseen-product definition, which is one bounded owner question, not open product discovery. Requirements were derived directly (headless run).
- Decision: 2026-12-21 — Sliced into three journey stories in one shared code lane (`data_processing/`), each after the previous: (1) S0 note from an approved, hashed ESCI snapshot, carrying the shared setup; (2) raw files → clean US examples and catalog; (3) frozen split manifest with leakage and reproducibility gates. Split by failure domain and review size; no standalone setup story. Sofia's cut, no `prd-epic` slice map exists.
- Decision: 2026-12-21 — No cross-epic `after`: E01 is the first epic and needs nothing from E02 … E08. The S1 exit clause "baseline numbers reproduce" belongs to E02, which waits on E01. OQ-10 / SC-10 (experiment C needs E05's evaluator during S2) and the E04 ↔ E05 ordering stay open in the initiative Notes and do not touch E01.
- Decision: 2026-12-21 — Epic risk raised from medium to high (Sofia's proposal; owner decides): an error in preprocessing or splits silently corrupts every downstream number (INV-1, INV-4, INV-6). Stories 2 and 3 carry `plan_checkpoint`.
- Decision: 2026-12-21 — The commit step was skipped: the owner has not approved commits (AGENTS.md, O-12, INV-24).
- Source conflict: SC-1 (B0 BM25 and the BM25 CT-10 manifest: spine CAP-1 vs PRD E02) — see the initiative Notes.
- Source conflict: SC-11 (repository root folders vs D-009) — see the initiative Notes.
- Source conflict: SC-E01-1 Unseen-product test as a split — INV-1 places each query in exactly one split, while CT-04 lists `test_unseen_product` as a frozen split built from official-test queries, and P-A needs `test_official` intact for the 0.83 comparison. Readings: (a) `test_unseen_product` is a frozen subset view of `test_official`, and INV-1 applies to the partition train / validation / `test_official`; (b) carve it out of `test_official`, which changes P-A. Sofia's reading (not a decision): (a). Owner, with Winston. Blocks story 3 (E01-REQ-62, E01-REQ-63, E01-REQ-67).
- Open question: Unseen-product selection rule — (a) official-test queries whose every judged product is absent from train and validation candidate groups; (b) every official-test query, restricted to its unseen products. (a) satisfies INV-4 by construction but may hold few queries; (b) keeps more queries but changes P-E's candidate lists. Owner decides (research protocol, P-E counter-metric of OKR-1); needed before story 3 starts.
- Open question: O-03 — Scope tier and calendar; blocks S1 start. Owner.
- Open question: O-09 — Experiment tracking (local MLflow / Weights & Biases); blocks S1. Owner. The tracking adapter (E01-REQ-15, E01-REQ-16) is built backend-neutral, so story 1 does not wait on it.
- Open question: OQ-3 — Confirm or replace the 200 ms p95 working value of L for the actual serving hardware; needed by end of S1. Owner, during story 1.
- Open question: O-01 — Rename `devseek/` → `substituterank/`; blocks the first commit and changes every path. Owner.
- Open question: Python version, 3.12 (spine lean) vs the installed 3.13.13, decided by wheel availability for PyTorch, FAISS and the RunPod CUDA image (spine Open questions). S0 check in story 1 (E01-REQ-20).
- Open question: Which small files under `experiments/` (run.json, metrics.json, per-query JSONL) are tracked in git (spine Open questions). Owner; needed by S1.
- Open question: E01 `arch-epic` — the spine defers column dtypes, the default conflicting-label rule, the near-duplicate method and threshold, and the catalog-hash recipe to an E01 `arch-epic` at S1 start. Sofia recommends a fresh chat with Winston (`bmad-agent-architect`, `arch-epic`) before story 2 starts; the stories' tests hold for any choice within the spine's options.
- Assumption: The S0 note lives at `docs/environment/s0-feasibility.md` (spine CT-01 `[ASSUMPTION]` places it under `docs/environment/`; D-012 puts environment snapshots there). This replaces the earlier open question on its location.
- Assumption: This epic opens the shared setup its own commands need first: `pyproject.toml` and `uv.lock`, registered pytest markers, the tiny ESCI-shaped data fixture, the CT-11 run-record writer, resolved-config hashing (AD-17) and the seeding utility (AD-19); later epics extend them (validate.md Dependencies: the earliest item needing shared setup owns it). Story 1 owns all of it.
- Assumption: The tiny fixture `tests/fixtures/esci_tiny/` is hand-made (no real ESCI rows) and stored as CSV, converted to parquet in a temporary folder at test time, because `.gitignore` ignores `*.parquet`.
- Assumption: "Exact duplicate rows" are rows identical in every column including `example_id`; conflict votes are counted over the remaining rows per (`query_id`, `product_locale`, `product_id`), and a `majority` tie drops the pair.
- Assumption: A near-duplicate cluster that spans official train and official test keeps its test side, because `test_official` is `split == "test"` unchanged (P-A comparability); the removed train-side count is recorded in CT-04.
- Assumption: The text normalizer replaces each HTML tag with one space before collapsing whitespace; a field that is null or empty after normalization counts as missing; serialized fields are joined by one newline, as shown in ARCHITECTURE.md §2.
- Assumption: Socket blocking in the default selection uses pytest-socket (spine `[ASSUMPTION]`); a hosted CI does not exist, so "CI" means the default selection run locally before each commit.
