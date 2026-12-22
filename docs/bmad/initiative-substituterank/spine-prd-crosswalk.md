---
title: "SubstituteRank · Spine ↔ PRD crosswalk"
companion_of: initiative-substituterank.md
created: 2026-12-21
updated: 2026-12-21
---

# SubstituteRank · Spine ↔ PRD crosswalk

Spec-authored companion of the [initiative](initiative-substituterank.md). The [architecture spine](arch-spine-substituterank/arch-spine-substituterank.md) and the [PRD](prd-substituterank/prd-substituterank.md) were written in parallel. The spine uses **provisional** capability ids CAP-1 … CAP-8 that collide with the PRD's CAP-1 … CAP-13. Here they are written "spine CAP-n". The PRD is authoritative for CAP-N, E01…E08, OKR-N and INV-N. Each mismatch is a numbered Source conflict (SC-n) in the initiative Notes. Nothing below is measured (D-002).

## Table of Contents

- [1. Capability crosswalk](#1-capability-crosswalk): spine CAP-1 … CAP-8 → PRD CAP-N and epics
- [2. Contract ownership by epic](#2-contract-ownership-by-epic): CT-01 … CT-18 producer, first need, consumers
- [3. Architecture decisions → invariants and epics](#3-architecture-decisions--invariants-and-epics): AD-1 … AD-22
- [4. Failure paths → invariants and epics](#4-failure-paths--invariants-and-epics): FP-1 … FP-8
- [5. Spine targets → OKRs](#5-spine-targets--okrs)
- [6. Test layers → epics](#6-test-layers--epics)
- [7. OKR band, baseline and instrumentation ownership](#7-okr-band-baseline-and-instrumentation-ownership)
- [8. Completion tracker → epics](#8-completion-tracker--epics)
- [9. Spine deferred decisions → epic arch-epics](#9-spine-deferred-decisions--epic-arch-epics)

## 1. Capability crosswalk

| Spine capability | PRD capability | PRD epic(s) | Mismatch |
|---|---|---|---|
| spine CAP-1 Data foundation (feasibility, ingest, preprocessing, serialization, splits, **BM25 (B0)**) | CAP-1; B0 is part of CAP-3 | E01; B0 → E02 | SC-1 |
| spine CAP-2 Neural retrieval (**B1**, bi-encoder fine-tuning, experiments A/B/C, mining, vector index) | CAP-3 (fine-tuned index, fusion), CAP-4; B1 is part of CAP-3 | E03; B1 → E02 | SC-1, SC-10 |
| spine CAP-3 Reranking teacher (ESCI + rank heads S3, constraint head S4) | CAP-5 | E04 | SC-5 |
| spine CAP-4 Constraint intelligence (schema, rule extractor, evaluator, B6-rules, neural extractor, challenge set) | CAP-6, CAP-7 | E05 | SC-10 |
| spine CAP-5 Efficient inference (students, precision/backends, calibration, cascade router, latency harness) | CAP-8, CAP-9, CAP-10 | E06 | SC-9 |
| spine CAP-6 Evaluation and reporting (metrics, P-A … **P-F**, bootstrap, frozen-test guard, **reports and cards**) | CAP-2, CAP-12 | E02; reports and cards → E07; P-F → E06 | SC-3, SC-4 |
| spine CAP-7 Serving and demo (`SearchPipeline` skeleton in S3, FastAPI, React page, demo gate) | CAP-11 | E07 | SC-2 |
| spine CAP-8 Stretch (stubbed) | CAP-13 | E08 | SC-9 |

## 2. Contract ownership by epic

Producer = the epic that first writes the contract under the PRD Epic Map. "First need" = the earliest milestone that reads it.

| Contract | Producer epic | First need | Consumer epics | Note |
|---|---|---|---|---|
| CT-01 Raw data manifest | E01 | S0 | E01, every run record | Copy in the S0 note (path open, E01 Notes) |
| CT-02 Processed examples table | E01 | S1 | E02 … E06 | Product text stays in CT-03 (spine assumption) |
| CT-03 Product catalog and catalog hash | E01 | S1 | E02, E03, E05, E07 | P-B retrieves over the whole table |
| CT-04 Split manifest | E01 | S1 | every trainer, miner, calibrator, evaluator, frozen-test guard | INV-1, INV-3, INV-4 |
| CT-05 Product text serialization | E01 | S1 | E02 (B1), E03, E04, E06, E07 | AD-14; `serialization_version` checked under AD-9 |
| CT-06 Structured query constraints | E05 | S3 (S2 under SC-10) | E03 (experiment C), E04, E06, E07 | `parse_status` values are a spine assumption |
| CT-07 Product attribute record | E05 | S3 | E03 (SC-10), E06, E07 | Missing row → Unknown (INV-13) |
| CT-08 Constraint state and evaluation result | E05 | S3 (S2 under SC-10) | E03, E04 (Head 2 field), E06, E07 | Head 2 writes `neural_constraint_probs` only (AD-3) |
| CT-09 Model artifact manifest | E02 (B1 encoder) under the PRD; spine CAP-2 | S1 | E03, E04, E05, E06, E07 | SC-1 |
| CT-10 Index manifest | E02 (B0 BM25, B1 exact) under the PRD; spine CAP-1 / CAP-2 | S1 | E03, E06, E07 | SC-1; HNSW only with measured recall (AD-10) |
| CT-11 Run record | E01 opens the writer (Assumption); spine CAP-6 → E02 | S0/S1 | every offline command | AD-13; RunPod runs add GPU type, hours and price (D-011) |
| CT-12 Per-query outputs | E02 | S1 | E03 … E08 | Every report row links to one |
| CT-13 Metrics report | E02 for P-A … P-E; E06 for P-F | S1; S5 | E07 report | SC-4 |
| CT-14 Inference pipeline interface | unresolved; spine CAP-7 → E07 | S1 (P-B) or S3 (fallback test) | E02, E04, E06, E07 | SC-2 |
| CT-15 Search API | E07 | S6 | frontend, API tests, demo gate | N open (OQ-5) |
| CT-16 Challenge set item and freeze manifest | E05 | S3 (slice), S4 (frozen) | E02 (P-D), E04 (Head 2 eval), E06 | Only tracked data; INV-10, INV-11 |
| CT-17 Teacher score cache | E04 (spine) or E06 (PRD outputs) | S5 | E06 | SC-5; training-split rows only |
| CT-18 Latency trace | E06 | S5 | E07 | Serving machine only, never a training pod (BUILD_PLAN.md §3.1 item 7) |

## 3. Architecture decisions → invariants and epics

| AD | PRD invariant or rule it enforces | Epics most bound |
|---|---|---|
| AD-1 Modular monolith | PRD "Never" (microservices, Kafka, Kubernetes) | all |
| AD-2 One pipeline object | supports INV-16 … INV-20 | E02, E06, E07 (SC-2) |
| AD-3 Evaluator owns arithmetic and state | INV-12 | E04, E05 |
| AD-4 Three states, Unknown never Satisfied | INV-13, INV-14 | E05, E07 |
| AD-5 Join on (locale, id), US only | INV-5, INV-7 | E01 |
| AD-6 Query-grouped splits, one manifest | INV-1, INV-4 | E01, all readers, E08 |
| AD-7 Frozen-test access guard | INV-3, INV-10 | E02, E03, E04, E05, E06 |
| AD-8 Tuned values on validation | INV-2 | E02 … E06 |
| AD-9 Manifest compatibility at startup | INV-16 (plus student → `no_rerank`, teacher → cascade off) | E03, E06, E07 |
| AD-10 Exact search before HNSW | counter-metric: approximate-index recall | E02, E03, E06, E08 |
| AD-11 No online LLM, template explanations | INV-21 | E07, E08 |
| AD-12 No shared code with TensorServe | INV-23 | all |
| AD-13 Run record canonical, MLflow mirror | INV-22; O-09 | E01, E02 |
| AD-14 One versioned serialization | INV-6 | E01, E03, E04, E06 |
| AD-15 Bounded requests, stage deadlines | INV-18, INV-20 | E04, E06, E07 |
| AD-16 Provenance and protocol per number | INV-22 | all |
| AD-17 Config holds tunables | INV-22 (config hash) | all |
| AD-18 Docs under `docs/` | D-009 repository rule | all (SC-3, SC-11) |
| AD-19 Seeds and tie-breaking | S1 and S3 exit gates (split hashes, deterministic dedupe) | E01, E03 |
| AD-20 Violation policy enum | O-07 | E05, E07 |
| AD-21 GPU-optional, CPU-first verification, checkpoint | INV-24; D-011 guardrails (checkpoint every N steps) | E03, E04, E05, E06 |
| AD-22 Latency on serving machine, per-stage timers | OKR-8 measurement rule | E06, E07 |

## 4. Failure paths → invariants and epics

| FP | Behaviour | `degraded` code | PRD invariant | Epic that builds and tests it |
|---|---|---|---|---|
| FP-1 | Teacher misses its deadline → student order | `teacher_timeout` | INV-18 | E06; shown in the E07 demo gate step 4 |
| FP-2 | Student or reranker unavailable → fused retrieval order with constraint evaluation | `no_rerank` | INV-19 | E04 (S3 gate test), E06 |
| FP-3 | Extractor fails or finds nothing → unconstrained ranking, constraints "not parsed" | `query_unparsed` (spine assumption) | E05 saved detail | E05 |
| FP-4 | Product attribute missing → Unknown | none | INV-13 | E05 |
| FP-5 | Dense index incompatible → BM25 only | `lexical_only` | INV-16 | E03 |
| FP-6 | BM25 fails, dense works → dense only | `dense_only` (spine assumption) | — | E03 |
| FP-7 | Both branches fail → error `retrieval_unavailable` | error | INV-20 | E03 (pipeline), E07 (API) |
| FP-8 | Oversized or empty query, out-of-range K → validation error | error | INV-20 (N open, OQ-5) | E07 |

## 5. Spine targets → OKRs

| Spine target (TARGET_ONLY) | PRD OKR or rule |
|---|---|
| End-to-end latency p95 < 200 ms, L fixed in S0/S1 | OKR-8 (OQ-3) |
| Candidate budget 100 per branch → top 100 fused → rerank 20–50 (K swept 10/20/50/100) → return 10 | OKR-2, OKR-8; rerank K chosen on validation (INV-2) |
| Ranking quality beats B0 and B1 with a paired-bootstrap 95% CI of the delta excluding 0 (D-019) | OKR-1 |
| Constraint safety: drop in violation rate and false eligibility vs B4 | OKR-5 |
| Distillation keeps most of teacher nDCG@10, much faster | OKR-9 (OQ-2) |
| Effort split about 75% ML research, 15% inference and optimization, 10% backend and frontend | no OKR; E07 boundary |

## 6. Test layers → epics

| Layer (spine marker) | Runs | Epic that first needs it |
|---|---|---|
| Unit (`unit`) | CI on CPU | E01 (normalization, serialization), E02 (metrics, bootstrap), E03 (RRF), E05 (evaluator) |
| Data invariants, fixture (`data`) | CI on CPU | E01 |
| Data invariants, real ESCI (`data` + `needs_data`) | manual, after download approval | E01 |
| Fixture end-to-end metrics (`fixture`) | CI on CPU | E02 (3-query fixture) |
| Training smoke (`smoke`) | CI on CPU, tiny random-init model | E03 (positive masking, sampler), E04 (masked constraint loss) |
| Integration (`integration`) | CI on CPU | E03 (manifest mismatch), E04 (permutation, `no_rerank`), E06 (`teacher_timeout`), E07 (FP-1 … FP-8) |
| API contract (`api`) | CI on CPU | E07 |
| Evaluation gates (`gate`) | CI on CPU | E02 (frozen-test guard, cross-protocol rejection, run-record validation) |
| Reproducibility gate (`gate` + `needs_data` + `slow`) | manual, before each milestone exit | E01 (split hashes), E02 (B0 metrics) |
| GPU checks (`gpu`) | manual, on a RunPod pod (D-011) | E03, E04, E05, E06 |
| Latency harness (`bench`) | manual, on the serving machine | E06 |

## 7. OKR band, baseline and instrumentation ownership

Instrumentation: E02's harness reads OKR-1 … OKR-7 (P-A … P-E); E06's P-F harness reads OKR-8 … OKR-10; the owner's tracker review after each milestone (BUILD_PLAN.md §5) reads OKR-11.

| OKR | Passable (Core) moved by | Good (Full) moved by | Excellent (Stretch) moved by |
|---|---|---|---|
| OKR-1 | E04 (B4 vs B0, B1), measured by E02 | E06 (B8), test opened once by E02 | E08 (e.g. domain-adaptive MLM) |
| OKR-2 | E03 (B2/B3 vs B1) | E03 (experiment C vs A) | E02 (pooled audit), E08 (HNSW) |
| OKR-3 | E04 (ESCI head, imbalance option) | E04 (B5 vs single-task) | E04 (λ₁, λ₂ sensitivity) |
| OKR-4 | E02 (3-query fixture) | E02 (B-A0 vs 0.83, OQ-4) | — |
| OKR-5 | E05 (B6-rules vs B4, ~200-item slice) | E05 (frozen set, paired CIs) | E04 + E05 (Head 2 earns its place) |
| OKR-6 | E05 (rule extractor span F1) | E05 (neural vs rule extractor) | E08 (MAVE scale, WDC-PAVE study) |
| OKR-7 | E05 (Suitable@10, O-07 choice), measured by E02 | E05 / E04 (B6 vs B4) | E02 (substitute-weighted nDCG beside official) |
| OKR-8 | E01 (L fixed for the serving hardware) | E06 (p95 ≤ L) | E06 / E08 (ONNX/INT8, HNSW point) — SC-9 pattern |
| OKR-9 | — (Full only) | E06 (MiniLM student) | E06 (MarginMSE bi-encoder, FP16/INT8/reduced dims) |
| OKR-10 | — (Full only) | E06 (cascade beats teacher-only; ECE drops) | E06 or E08 (learned router) — SC-9 |
| OKR-11 | E01, E02, E03, E04, E05 (Core tracker items) | E07 (12/12 with gaps recorded) | E08 (each item's question, baseline, ablation, leakage check) |

Baselines: B0 BM25, B1 pretrained BGE-small, B-A0 Amazon reproduction → E02 · B2 experiment A, B3 experiment C → E03 · B4 cross-encoder, B5 multi-task → E04 · B6-rules, B6 deterministic verification → E05 · B7 students, B8 cascade → E06 · B-LLM optional, offline, cost approval → E08.

## 8. Completion tracker → epics

From [IDEAL_EXPECTATIONS.md §8](../../plans/IDEAL_EXPECTATIONS.md).

| # | Deliverable | Milestone | Tier | Epic |
|---|---|---|---|---|
| 1 | Reproducible dataset preprocessing pipeline | S1 | Core | E01 |
| 2 | BM25 and pretrained neural baselines | S1 | Core | E02 |
| 3 | Fine-tuned bi-encoder checkpoint | S2 | Core | E03 |
| 4 | Hard-negative mining experiments | S2 | Core | E03 |
| 5 | Trained multi-task cross-encoder | S3, S4 | Core → Full | E04 |
| 6 | Trained attribute extraction model | S4 | Full (rule extractor is Core) | E05 |
| 7 | Human-reviewed constraint challenge set | S3 (200), S4 (500–1,000) | Core → Full | E05 |
| 8 | Distilled student model | S5 | Full | E06 |
| 9 | Latency and throughput benchmark | S5–S6 | Full | E06 |
| 10 | Ablation studies and statistical evaluation | S2–S6 | Core → Full | E02 |
| 11 | Working inference API and product demo | S6 | Full | E07 |
| 12 | Technical report, model card and documentation | S6 | Full | E07 |

## 9. Spine deferred decisions → epic arch-epics

| Spine deferred decision | Spine owner | PRD epic that decides it | Trigger |
|---|---|---|---|
| Column dtypes, conflicting-label rule, near-duplicate method and threshold, catalog-hash recipe | spine CAP-1 | E01 | S1 start |
| BM25 library (`bm25s` vs Pyserini) and tokenizer | spine CAP-1 | E02 (B0 per the PRD, SC-1) | S1 start |
| Multi-positive loss vs one row per positive; w_S; asymmetric encoders or BGE query prefix | spine CAP-2 | E03 | S2 start, after O-04 |
| Shared vs separate extractor backbone; final schema; operator set | spine CAP-4 | E05 | S4 start |
| Price handling (O-05) | owner | E05 | S3 |
| MAVE use (O-06) | owner | E05 | S4 |
| Filter vs demote default (O-07) | spine CAP-4 / CAP-6 | E05, measured by E02 | S3 |
| Calibration details, uncertainty signal, learned router | spine CAP-5 | E06 (SC-9) | S5 start |
| Precision and backend, HNSW parameters, embedding compression | spine CAP-5 | E06 | S5 |
| Request deadlines, query length N, error codes, frontend detail (O-08) | spine CAP-7 | E07 | S6 start |
| Reproducibility tolerance for neural metrics | spine CAP-6 | E02 | first S2 rerun |
| Everything in spine CAP-8 | owner | E08 | after S6 |
| RunPod account and spend caps (O-13, O-14; D-011) | owner | E03 (first GPU run) | before S2 |
