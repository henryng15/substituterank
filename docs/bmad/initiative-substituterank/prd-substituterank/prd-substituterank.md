---
title: "SubstituteRank — Initiative PRD"
template: prd
label: "Initiative PRD"
version: 1.5.0
status: final
created: "2026-12-21"
updated: "2026-12-21"
initiative: initiative-substituterank
parent: ../initiative-substituterank.md
sources:
  - README.md
  - AGENTS.md
  - docs/plans/IDEAL_EXPECTATIONS.md
  - docs/RESEARCH_FOUNDATION.md
  - docs/ARCHITECTURE.md
  - docs/plans/TRAINING_PLAN.md
  - docs/plans/BENCHMARK_PLAN.md
  - docs/plans/BUILD_PLAN.md
  - docs/DECISIONS.md
  - docs/CLAIMS.md
  - docs/bmad/initiative-substituterank/initiative-substituterank.md
  - docs/bmad/initiative-substituterank/spine-prd-crosswalk.md
---

# SubstituteRank — Initiative PRD

**Planning only (D-002).** Nothing is downloaded, implemented, trained or measured. Every figure in this document is a published fact about a public source, with its source named, or TARGET_ONLY. This document carries the settled plans below into the BMAD ticket tree. It does not replace them.

## Table of Contents

- [Problem and users](#problem-and-users): shopper problem, research question, positioning, readers, inputs
- [OKRs](#okrs): Passable / Good / Excellent bands, OKR-1…OKR-11, protocols P-A…P-F, counter-metrics
- [Scope and non-goals](#scope-and-non-goals): Core / Full / Stretch tiers, out of scope, scope-size candidates
- [Invariants](#invariants): INV-1…INV-24, binary rules for every epic
- [Shared nouns and seams](#shared-nouns-and-seams): glossary (E/S/C/I, judged list, constraint states, teacher, student, cascade), external systems
- [Journeys](#journeys): UJ-1…UJ-4, demo, research comparison, clean rebuild, degraded path
- [Capabilities Matrix](#capabilities-matrix): CAP-1…CAP-13 → epics → OKRs
- [Epic map](#epic-map): E01…E08, phase table S0–S7, dependencies, deliverables, exit gates, saved details
- [Deferred decisions and risks](#deferred-decisions-and-risks): O-01…O-14, OQ-1…OQ-10, risks, approval gates
- [Assumptions](#assumptions): A-1…A-6, inferences the owner has not confirmed

## Problem and users

**Reader and inputs.** The owner, BMAD agents (Winston for the architecture spine, Sofia for epics and stories, Amelia for builds) and coding agents read this document. It distils ten settled sources: [README](../../../../README.md), [AGENTS](../../../../AGENTS.md), [product expectations](../../../plans/IDEAL_EXPECTATIONS.md), [research foundation](../../../RESEARCH_FOUNDATION.md), [architecture](../../../ARCHITECTURE.md), [training plan](../../../plans/TRAINING_PLAN.md), [benchmark plan](../../../plans/BENCHMARK_PLAN.md), [build plan](../../../plans/BUILD_PLAN.md), [decisions](../../../DECISIONS.md) and [claims](../../../CLAIMS.md). Where this document and a source disagree, the source wins and the conflict becomes an open question. BMAD 7.2.1 runs in this repository with output under `docs/bmad/` (D-009, D-010).

**Problem.** A shopper needs a product but cannot buy it: it is out of stock, too expensive or no longer sold. Keyword and embedding search return products that *read* the same but do not *work* the same. For the query *"USB-C cable, at least 100W, 2 meters, braided"*: a 100W, 2 m braided cable from another brand is a suitable substitute; a 65W, 2 m cable reads almost the same but violates the power requirement; a 100W USB-C wall charger is a complement and cannot replace a cable. The cost of a wrong result is a product that fails the shopper's stated requirement.

**Research question.** Can a specialized neural ranking model identify functionally substitutable products while respecting complex user constraints, and outperform general-purpose retrieval models under a strict inference latency budget? Official scope: *Constraint-Aware Neural Product Substitution with Knowledge Distillation and Adaptive Reranking*.

**What it is.** A product-discovery and substitution utility on Amazon ESCI, English / US locale (D-004). It returns a top-10 list. Each result carries an ESCI-class verdict, one state per stated constraint (Satisfied / Violated / Unknown), a calibrated confidence and ESCI product IDs. Three research contributions form one story:

1. **Constraint-aware hard-negative learning:** teach the retriever the difference between semantically similar and functionally suitable.
2. **Multi-task neural ranking:** one cross-encoder learns ESCI relevance, constraint status and ranking together; each head must earn its place in an ablation.
3. **Latency-aware distillation and adaptive reranking:** small students keep most of the teacher's quality; an uncertainty-based cascade calls the teacher only when needed.

**Positioning.** Not a chatbot (ranked list with verdicts, no dialogue). Not a price-comparison site (no price feeds or merchant data). Not a RAG application (explanations are templates filled from constraint checks). No generative LLM runs online (D-005).

**Who it serves.** This project has **no production users and no real users**. It is a solo personal project (P1) that replaces DevSeek (D-001). Its "users" are:

| Who | Job |
|---|---|
| The owner, as researcher and builder | Answer the research question with reproducible, statistically sound evidence. |
| A demo viewer (reviewer) | See a constrained query turned into ranked substitutes with constraint states, a caught violation, an Unknown and a degraded path. |

Non-users: real shoppers, merchants and any production traffic. The shopper in the examples is a persona for the task, not a user of this system.

**Why now.** D-001 (2026-12-21) made SubstituteRank the P1 flagship. ESCI gives 2.62M human graded judgments (Apache-2.0) and public reference points that DevSeek lacked. Known weak spots are planned for: heavy compute with no GPU visible in WSL, no price or stock fields in ESCI, labels only for the 20–40 judged products per query, and a scope too large for a fixed 6–8 week window.

## OKRs

**How this project measures.** There is no production. Every key result is read **offline** from a named evaluation protocol (P-A…P-F, [benchmark plan §1](../../../plans/BENCHMARK_PLAN.md#1-evaluation-protocols)) on fixed splits, with paired-bootstrap 95% confidence intervals (1,000–10,000 query resamples), at least 3 seeds for the main models where compute allows (else the single-seed limitation is stated), and the hardware stated for every latency number. Numbers from different protocols are never compared.

**Bands map to the source tiers.** Passable = the Core-tier gate (S0–S3). Good = the Full-tier target (S4–S6). Excellent = the Stretch horizon (S7). The sources leave exact thresholds open until after S1 ([benchmark plan §8](../../../plans/BENCHMARK_PLAN.md#8-experimental-success-criteria-target_only-revised-after-s1)). So every band below is relative to a baseline, or is marked TARGET_ONLY. Every band is John's proposal from the sources; the owner has not reacted to it (A-1). The Epics column lists exactly the epics whose Epic Map "Owns / moves" line names the key result; the Epic Map is authoritative (SC-8). "Today" is "not measured" for every row (D-002).

| Protocol | Candidate set | Labels | Comparable to |
|---|---|---|---|
| **P-A** Task 1 reranking (official) | Judged products of each query (US, reduced version, `split=test`) | ESCI gains 1.0 / 0.1 / 0.01 / 0 | Amazon baseline nDCG 0.83; 0.9043 is reference only |
| **P-B** Full-catalog retrieval | Every US catalog product | ESCI judgments; unjudged = unknown | Internal only; recall is a lower bound; pooled audit of about 50 queries |
| **P-C** Classification (Tasks 2, 3) | Judged pairs, US, large version, `split=test` | E/S/C/I; S vs not-S | Amazon Macro/Micro F1 0.23/0.62 and 0.44/0.76 |
| **P-D** Constraint challenge set | Challenge items and their candidates | Human-reviewed constraint states | Internal contribution |
| **P-E** Unseen-product generalization | Test queries whose products never appear in training | ESCI judgments | Internal |
| **P-F** Latency and efficiency | Fixed query trace on documented hardware | — | Internal; hardware stated |

### Objective 1 — A specialist neural ranker beats general-purpose retrieval on ESCI substitution quality

| ID | Measure | Today | Passable (Core) | Good (Full) | Excellent (Stretch) | Read how and when | Epics |
|---|---|---|---|---|---|---|---|
| **OKR-1 — Ranking quality** | nDCG@10 (and @20, MAP) with official ESCI gains | Not measured. Reference: Amazon 0.83 (P-A) | B4 beats B0 and B1 with a paired-bootstrap 95% CI of the delta excluding 0 (D-019) on validation (P-A, P-B) | Frozen final system (B8) beats B0 and B1 with a paired 95% CI of the delta excluding 0 (D-019) on the official test, opened once (P-A); P-E reported beside it | A stretch item (e.g. domain-adaptive MLM) adds a measured gain over its supervised baseline (B4 or B5) with CIs; threshold TARGET_ONLY | P-A, P-B, P-E; validation at S1–S5; test once at S6 | E01, E02, E03, E04, E08 |
| **OKR-2 — Candidate recall** | Recall@10/50/100 and MRR, judged-recall lower bound | Not measured | S2 exit: B2/B3 beats B1 on validation Recall@100, or an error analysis explains why not | Experiment C (B3) beats experiment A (B2) with a paired 95% CI of the delta excluding 0 (D-019); Recall@100 "finds most known suitable products", exact threshold TARGET_ONLY (set after S1, OQ-2) | Pooled audit (about 50 queries) sizes the lower-bound bias; HNSW approximate-index recall reported against exact top-K | P-B, P-E; after each mining round (S2); S6 | E01, E02, E03, E08 |
| **OKR-3 — ESCI classification** | Macro-F1, Micro-F1, per-class P/R, confusion matrix; Task 3 S-vs-not-S F1 | Not measured. Reference: 0.23/0.62 and 0.44/0.76 (P-C) | Cross-encoder ESCI head (S3) reported under P-C beside the Amazon references; chosen imbalance option beats plain cross-entropy on validation, or plain CE is kept | Multi-task B5 vs single-task heads, same candidates and seeds, with CIs (SR-T3) | Each extra head or loss keeps a measured gain in the sensitivity study (λ₁, λ₂); threshold TARGET_ONLY | P-C; S3, S4 on validation; S6 on test | E02, E04 |
| **OKR-4 — Evaluator validity** | Agreement of our metrics with hand calculation and with the official baseline | Not measured | Metrics match hand calculations on the 3-query fixture (perfect order, reversed, ties, empty, duplicates) | B-A0 (fine-tuned MS MARCO MiniLM-L-12, query + title) reproduced under P-A beside the official 0.83; agreement tolerance TARGET_ONLY (OQ-4) | — | Fixture test on every rebuild; B-A0 in S1 if compute allows | E02 |

### Objective 2 — Ranked results respect the shopper's stated constraints

| ID | Measure | Today | Passable (Core) | Good (Full) | Excellent (Stretch) | Read how and when | Epics |
|---|---|---|---|---|---|---|---|
| **OKR-5 — False eligibility** | False eligibility rate (shown eligible, gold says Violated) and constraint violation rate in top K | Not measured | B6-rules lowers the violation rate vs B4 on the first ~200-item challenge slice (S3 exit) | Measured drop in violation rate and false eligibility vs B4 on the frozen 500–1,000-item set, paired CIs (S4 exit, SR-T4) | Evaluator + Head 2 beats evaluator alone on P-D (Head 2 earns its place) | P-D, per constraint type (numeric, categorical, negation, compatibility, compound, unit, missing); S3, S4, S6 | E04, E05 |
| **OKR-6 — Attribute extraction** | Span F1 per attribute, query side and product side | Not measured | Rule-based extractor (regex + unit grammar) span F1 measured on a held-out set | Neural extractor beats the rule extractor on held-out span F1, or the reason is documented (S4) | MAVE-scale training and the WDC-PAVE normalization study report measured gains | Held-out span F1; S3, S4; S7 | E05, E08 |
| **OKR-7 — Suitable substitutes** | Suitable@10 (top 10 that is E or S with no Violated hard constraint); Substitute P@K / R@K | Not measured | Suitable@10 reported for B4 and B6-rules on validation; O-07 filter vs demote picked by Suitable@10 and false eligibility | B6 beats B4 on Suitable@10 with a paired 95% CI of the delta excluding 0 (D-019); threshold TARGET_ONLY | Substitute-weighted nDCG (e.g. gains 1.0 / 0.5 / 0.01 / 0) reported next to, never instead of, official gains | P-A, P-B, P-D; S3–S6 | E02, E04, E05 |

### Objective 3 — The system answers within an interactive latency budget on documented hardware, and every figure reproduces

| ID | Measure | Today | Passable (Core) | Good (Full) | Excellent (Stretch) | Read how and when | Epics |
|---|---|---|---|---|---|---|---|
| **OKR-8 — End-to-end latency** | p50/p95/p99 latency (ms, client-observed, warm; cold start separate), per-stage breakdown, QPS at stated concurrency, peak RSS/VRAM | Not measured. Working budget L = 200 ms p95, TARGET_ONLY (OQ-3); raised to L = 2,000 ms p95 by D-036 after the B4/B7 P-F measurement | L fixed for the documented serving hardware in S0/S1 and recorded with the hardware (working value 200 ms p95, D-019) | Chosen configuration meets p95 ≤ L on the documented hardware (the source target is "test the p95 < 200 ms target") | ONNX/INT8 or HNSW adds a point to the Pareto frontier with its quality delta | P-F, fixed query trace; L in S0/S1; traces in S5, S6 | E01, E06, E07, E08 |
| **OKR-9 — Distillation retention** | Student nDCG@10 ÷ teacher nDCG@10; speed-up on the same hardware | Not measured | — (Full tier only) | MiniLM student keeps ≥ 95% of the teacher's nDCG@10 and is ≥ 3× faster on the same hardware (D-019; the speed-up target was lowered from 5× to 3× by D-035 after the B7 measurement; TARGET_ONLY until measured, SR-T5) | Bi-encoder MarginMSE student and FP16/INT8/reduced-dimension variants each placed on the frontier | P-A + P-F; S5, S6 | E06 |
| **OKR-10 — Adaptive cascade** | nDCG@10 vs p95 of B8; fraction routed to teacher; mean/p95/p99; wrong-route cost; ECE before/after | Not measured | — (Full tier only) | S5 exit: at least one configuration beats teacher-only inference on the project criteria; temperature scaling lowers ECE on validation (SR-T6) | A learned router beats the threshold router. E06 builds it only if thresholds fall short of the target; otherwise E08 may try it as a stretch alternative | P-A + P-F, risk–coverage curve; S5, S6 | E06, E08 |
| **OKR-11 — Completion and traceability** | 12-item completion tracker ([expectations §8](../../../plans/IDEAL_EXPECTATIONS.md#8-completion-tracker-012)); share of reported numbers linked to raw outputs | 0/12 | Core items done: 1, 2, 3, 4, plus the Core parts of 5, 7 and 10 | 12/12 done with gaps recorded (S6 exit) | Each chosen S7 item has its own question, baseline, ablation and leakage check (E08) | Tracker review after each milestone (build plan §5) | E01, E02, E07, E08 |

**Counter-metrics.**

- **Official-gain nDCG@10 and Suitable@10** keep **OKR-5** honest: a system that filters everything has zero false eligibility and no useful results.
- **Unknown detection rate** (gold-Unknown cases reported as Unknown) keeps **OKR-5** honest: guessing Satisfied lowers apparent violations.
- **Macro-F1 beside Micro-F1** keeps **OKR-3** honest against majority-class E.
- **P-E unseen-product results beside the official test** keep **OKR-1** honest against memorized products.
- **Approximate-index recall** (HNSW vs exact top-K) keeps **OKR-8** honest when ANN buys speed.
- **Fraction routed, p99 latency and wrong-route cost** keep **OKR-10** honest: a cascade that always calls the teacher matches teacher quality at teacher cost.
- **Pooled audit of unjudged results** keeps **OKR-2** honest about the lower bound.
- **Negative and flat results kept in every report** keep **OKR-11** honest.

## Scope and non-goals

**In now — Core tier (must pass, S0–S3).** Feasibility note; reproducible data pipeline; query-grouped splits and leakage tests; BM25 (B0) and pretrained BGE (B1); evaluator for P-A/P-B/P-C; B-A0 if compute allows; fine-tuned bi-encoder with the hard-negative ablation (B2, B3, experiments A/B/C); ESCI cross-encoder with a ranking objective (B4); rule-based attribute extractor and deterministic constraint evaluator (B6-rules) on a first ~200-item human-reviewed challenge slice.

**Later — Full tier (planned, S4–S6).** Brought in when the Core gate passes and the owner commits the calendar (O-03). Neural attribute extractor; constraint head and multi-task ablation (B5, B6); challenge set grown to 500–1,000 items and frozen; distilled students (B7); calibration and the adaptive cascade (B8); full benchmark B0–B8; FastAPI API; minimal demo; technical report, model card and data card.

**Later — Stretch (optional, S7).** Brought in only by demonstrated need, one item at a time, each with its own question, baseline, ablation and overlap check: domain-adaptive MLM pretraining (Stage 1); product-to-product substitution on TREC; MAVE-scale attribute training; WDC-PAVE normalization evaluation; ONNX/INT8 backends; FAISS HNSW at larger scale; the B-LLM comparison (cost needs approval); a learned router as a stretch alternative only (E06 builds one in S5 only if thresholds fall short).

**Later — other locales.** Spanish and Japanese stay out until the English system is complete (D-004).

**Never.** Graph neural networks; reinforcement learning; techniques added only as buzzwords; an online generative LLM; Kubernetes, Kafka, microservices; a custom ANN index; live prices or stock; real users; any code, data, model or gate shared with TensorServe (D-006); serving infrastructure (quantization and ONNX here are model-selection experiments); a chatbot, price-comparison site or RAG app; reuse of third-party retailer product photos; beating the KDD Cup 2022 winner (0.9043) as a goal.

**Not a change to an existing product.** SubstituteRank is new. DevSeek is archived unchanged in `docs/archive/devseek-v0/` (D-003) and DevSeek claims DS-T1…DS-T8 are superseded. No DevSeek behaviour must be preserved.

**Scope size.** The sources already judge the full plan too large for 6–8 weeks with coursework and no local GPU (D-008, [build plan §1](../../../plans/BUILD_PLAN.md#1-timeline)). The recommendation in the sources is to commit to Core with a date and treat Full as the plan. This run cuts nothing; the candidates to wait are listed in OQ-1.

## Invariants

Every epic inherits these. A quality that can be better or worse lives in the OKRs.

**Data and splits**

- **INV-1 — Query-grouped splits:** The split builder shall place each query_id and each near-duplicate query cluster in exactly one split.
- **INV-2 — Validation-only selection:** The training and evaluation pipeline shall make every hyperparameter, checkpoint, K, threshold, λ, temperature and filter-vs-demote choice on the validation split.
- **INV-3 — Test opened once:** The owner shall open the official test and the unseen-product test once, in S6, with the configuration frozen.
- **INV-4 — Unseen products stay unseen:** IF an unseen-product test product is in training pairs, the MLM corpus or MAVE training rows, THEN the leakage test shall fail the rebuild.
- **INV-5 — Locale-safe join:** The preprocessing pipeline shall join examples to products on (`product_locale`, `product_id`).
- **INV-6 — Signal-preserving text:** The preprocessing pipeline shall keep numbers, units, model numbers and the words *not*, *without* and *no*.
- **INV-7 — US locale only:** IF a non-US row reaches the processed data, THEN the data contract check shall fail the build.

**Training**

- **INV-8 — Positives masked:** The contrastive trainer shall remove each query's known positives from that query's in-batch denominator.
- **INV-9 — Unjudged is not negative:** IF a mined candidate is unjudged above the false-negative margin, or its constraint state is Unknown, THEN the negative miner shall drop the candidate.
- **INV-10 — Challenge set never trains:** The training pipeline shall exclude every human-reviewed challenge-set test item from every training set.
- **INV-11 — Frozen challenge set:** IF a frozen challenge-set version needs a correction, THEN the owner shall release a new version with a new hash.

**Constraints**

- **INV-12 — Deterministic hard checks:** The deterministic evaluator shall decide the state of every hard constraint (D-007).
- **INV-13 — Unknown is not Satisfied:** IF the evidence for a hard constraint is missing, THEN the deterministic evaluator shall return Unknown (D-007).
- **INV-14 — Unknown ranks below Satisfied:** The constraint-aware ranker shall rank a candidate with an Unknown hard constraint below every all-Satisfied candidate.
- **INV-15 — Soft preferences never remove:** The constraint-aware ranker shall use soft preferences only to adjust the score.

**Inference**

- **INV-16 — Manifest match:** IF the model/index manifest does not match the loaded model, THEN the inference pipeline shall refuse the dense index and serve with `degraded=lexical_only`.
- **INV-17 — Reranker reorders only:** The reranker shall return a permutation of its input candidate pool.
- **INV-18 — Teacher timeout:** IF the teacher misses its deadline in the cascade, THEN the cascade shall return the student order with `degraded=teacher_timeout`.
- **INV-19 — Reranker unavailable:** IF the student or reranker is unavailable, THEN the inference pipeline shall return the fused retrieval order with constraint evaluation and `degraded=no_rerank`.
- **INV-20 — Bounded request:** IF a query is empty, exceeds N characters, or both retrieval branches fail, THEN the API shall return an explicit error. (N is open, OQ-5.)
- **INV-21 — No online LLM:** The online pipeline shall contain no generative LLM (D-005).

**Evidence and boundaries**

- **INV-22 — Protocol-labelled numbers:** Each reported number shall name its protocol, split manifest hash, command, config, seed, hardware and raw per-query output path.
- **INV-23 — TensorServe independence:** SubstituteRank shall share no code, data, model or gate with TensorServe (D-006).
- **INV-24 — Owner-gated actions:** IF a download, training run, paid compute, commit, push or public deployment lacks the owner's explicit approval, THEN the agent shall not start the action.

Repository rules that also hold for every epic, from [AGENTS](../../../../AGENTS.md), D-009 and D-012: all documentation lives under `docs/` (BMAD output under `docs/bmad/`; reports in `docs/reports/`, cards in `docs/cards/`, environment snapshots in `docs/environment/`); only documentation is banned from the root, so code, config and run folders (`src/`, `configs/`, `tests/`, `api/`, `frontend/`, `data/`, `experiments/`, `benchmarks/`, `pyproject.toml`, `uv.lock`, git-ignored `models/`, `checkpoints/`, `indexes/`) may sit there; the repository never holds model weights, vector indexes, raw or processed datasets (ESCI, MAVE, TREC), secrets, `.env` or experiment-tracker stores; `data/challenge_sets/` is tracked; evidence labels move TARGET_ONLY → IMPLEMENTED_UNVERIFIED → MEASURED → VERIFIED (or DEFERRED), and only real runs fill numbers.

## Shared nouns and seams

**Glossary of nouns more than one epic touches.**

| Noun | What it is | Major states / values | Record held by |
|---|---|---|---|
| **ESCI label** | Human judgment of a (query, product) pair. **E** Exact: relevant and satisfies all query specifications. **S** Substitute: fails some aspects but works as a functional substitute. **C** Complement: does not fulfil the query but is used with an exact item. **I** Irrelevant, or fails a central aspect. | E, S, C, I; official gains 1.0 / 0.1 / 0.01 / 0 | ESCI examples parquet (E01) |
| **Query** | A US shopping query with `query_id` and a `source` bucket (Behavioral, Negations, Parse Pattern, Price Pattern, Other, NLQEC; exact values confirmed in S0) | In one split only (INV-1) | Processed data + split manifest (E01) |
| **Product** | An ESCI product (ASIN) keyed by (`product_locale`, `product_id`), serialized as `[TITLE] [BRAND] [COLOR] [FEATURES] [DESCRIPTION]` | Seen in training / unseen-product test | Processed products parquet (E01) |
| **Judged list** | A query with its 20–40 judged products and labels: the unit of splitting, ranking evaluation and listwise batching | — | Query → candidate groups (E01) |
| **Unjudged product** | A catalog product with no label for a query. **Unjudged ≠ irrelevant**: it is unknown, so full-catalog recall is a lower bound and unjudged items are not trusted negatives | Unknown relevance | — (E02, E03 rules) |
| **Split** | Official train, validation (query-grouped, about 10% of train queries), official test, unseen-product test, challenge set | Built, frozen, opened once (test) | Split manifest with hashes (E01) |
| **Constraint** | A typed requirement from the query: `{attribute, operator, value, unit, hard}`; hard constraint vs soft preference vs exclusion | Parsed / not parsed | Query extractor output (E05) |
| **Constraint state** | Evaluator result per hard constraint per candidate | **Satisfied** (evidence it meets), **Violated** (evidence it fails), **Unknown** (not enough evidence; never Satisfied), plus "not parsed" when extraction fails | Evaluator output (E05) |
| **Attribute schema** | Schema v0: `power_w`, `length_m`, `ram_gb`, `storage_gb`, `connector`, `material`/`jacket`, `color`, `compatible_with`, `touchscreen`, `right_angle`, `capacity_l`, `voltage_v`; categories consumer electronics, computer accessories, household appliances | v0 → final (S4) | `configs/attributes.yaml`, product attribute store (E05) |
| **Challenge set** | Self-built, human-reviewed constraint benchmark (numeric, categorical, negation, compatibility, compound, unit, missing) | Slice (~200, S3) → expanded (500–1,000) → frozen with hash → new version | `data/challenge_sets/` (tracked, E05) |
| **Candidate pool** | BM25 and dense top 100 per branch, fused by RRF and deduplicated to top 100; reranker sees top 20–50 (K swept 10/20/50/100); top 10 returned | Retrieved → fused → reranked → verified | Inference pipeline (E03, E04) |
| **Teacher** | Multi-task DeBERTa-v3-base cross-encoder with Head 1 ESCI, Head 2 constraint state, Head 3 ranking score | ESCI only → + rank → + constraint | Checkpoint + manifest (E04) |
| **Student** | Distilled models: MiniLM cross-encoder (`cross-encoder/ms-marco-MiniLM-L-12-v2` start) and the bi-encoder via MarginMSE | Same interface as the teacher | Checkpoint + manifest (E06) |
| **Cascade** | Student reranks with an uncertainty estimate; a router sends low-confidence queries to the teacher | Confident → return; uncertain → teacher; teacher timeout → degraded | Router config + threshold chosen on validation (E06) |
| **Manifest** | Model revision, embedding dim, normalization, distance, ID map, index type, catalog hash; split hashes; data hashes | Match / mismatch (INV-16) | `experiments/`, index folder (E01, E03) |
| **Baseline (B-ID)** | B0 BM25 · B1 pretrained BGE-small · B2 fine-tuned bi-encoder (exp. A) · B3 + hard negatives (exp. C) · B4 + cross-encoder · B5 + multi-task · B6 + deterministic verification (B6-rules = B4 + rules) · B7 students · B8 cascade · B-A0 Amazon reproduction · B-LLM optional | Planned / run / reported | Report tables (E02) |
| **Run record and evidence label** | Command, config + hash, seed, split hash, checkpoint revision, hardware, versions, wall time, s/step, curves, chosen checkpoint and reason, per-query outputs, date | TARGET_ONLY → IMPLEMENTED_UNVERIFIED → MEASURED → VERIFIED; DEFERRED | `experiments/`, workspace evidence register |
| **Degraded flag** | Response field naming a fallback | `teacher_timeout`, `no_rerank`, `lexical_only` | API response (E06, E07) |

```mermaid
erDiagram
  QUERY ||--o{ JUDGMENT : "judged in"
  PRODUCT ||--o{ JUDGMENT : "judged in"
  QUERY ||--o{ CONSTRAINT : "extracted into"
  PRODUCT ||--o{ ATTRIBUTE : "extracted into"
  CONSTRAINT ||--o{ CONSTRAINT_STATE : "evaluated as"
  ATTRIBUTE ||--o{ CONSTRAINT_STATE : "evidence for"
  SPLIT ||--o{ QUERY : "holds exactly once"
  CHALLENGE_ITEM }o--|| QUERY : "built from"
```

```mermaid
stateDiagram-v2
  [*] --> TARGET_ONLY
  TARGET_ONLY --> IMPLEMENTED_UNVERIFIED: code exists
  IMPLEMENTED_UNVERIFIED --> MEASURED: real run recorded
  MEASURED --> VERIFIED: checklist in claims passes
  TARGET_ONLY --> DEFERRED
  IMPLEMENTED_UNVERIFIED --> DEFERRED
```

**Seams.**

| External system or contract | What crosses | Owner of the other side |
|---|---|---|
| Amazon ESCI (GitHub `amazon-science/esci-data`, Apache-2.0) | Examples, products, sources files; SHA-256 recorded | Amazon Science |
| Hugging Face checkpoints: `BAAI/bge-small-en-v1.5`, `microsoft/deberta-v3-base`/`-small`, `cross-encoder/ms-marco-MiniLM-L-12-v2` | Model weights, licenses checked in S0 | Model publishers |
| Google MAVE + Amazon Review Data 2018 | Labels; product text after an access request and Beam pipeline (O-06) | Google Research / data owners |
| WDC-PAVE | 24,582 attribute-value pairs for extraction and normalization evaluation | Web Data Commons |
| TREC Product Search recommendation track (`trec-product-search/product-recommendation-2025`) | Reference items, graded substitute/complement qrels (S7) | TREC organizers |
| Compute: RunPod paid GPU, the default for GPU training from S2 (D-011, D-013); local CPU for S0–S1, CPU-sized pilots, evaluation and every latency benchmark; free notebooks no longer planned | Per-run data upload, checkpoints and run records pulled back to `experiments/<run-id>/`, GPU type, hours and price; guardrails in [build plan §3.1](../../../plans/BUILD_PLAN.md#31-runpod-guardrails-d-011) | Owner / RunPod (account O-13, caps O-14) |
| Experiment tracker: local MLflow or Weights & Biases (O-09) | Run records | Owner |
| Workspace evidence register (`../EVIDENCE_LOG.md`) | Evidence rows | Owner (workspace) |
| Architecture spine (`arch-spine-substituterank/`) | Technical decisions for these epics | Winston |
| TensorServe | **Nothing** (INV-23) | — |

```mermaid
flowchart LR
  ESCI[ESCI data] --> SR[SubstituteRank offline pipeline]
  HF[Hugging Face checkpoints] --> SR
  MAVE[MAVE + Review Data 2018, O-06] -.optional.-> SR
  PAVE[WDC-PAVE] -.eval.-> SR
  TREC[TREC recommendation track] -.S7.-> SR
  CMP[RunPod GPU training, D-011/D-013] <--> SR
  CPU[Local CPU: S0–S1, eval, latency] <--> SR
  SR --> TRK[Experiment tracker, O-09]
  SR --> REG[Workspace evidence register]
  SR --> API[FastAPI + demo]
  TS[TensorServe] x--x SR
```

## Journeys

The people below are roles, not named users: this project has no real users.

- **UJ-1 — Constrained query demo.** The owner runs the demo for a demo viewer. Start: the query "USB-C cable at least 100W 2m braided". Steps: query attribute extraction (E05) → BM25 and dense retrieval, RRF fusion to top 100 (E03) → student rerank with uncertainty, teacher when uncertain (E04, E06) → deterministic constraint evaluation and calibrated confidence (E05, E06) → top 10 with verdict, constraint states and ESCI IDs, shown next to B0/B1 (E07). Gets: suitable substitutes, the 65W cable caught as a violation, the charger shown as a complement.
- **UJ-2 — Negation and missing evidence.** Same demo. The query "phone case without ring" shows the violation caught (E05). A query whose key attribute is missing from product text shows **Unknown**, not Satisfied (E05, E07). The "under $20" part of a query shows Unknown on ESCI (O-05).
- **UJ-3 — Degraded path.** The owner forces a teacher timeout. The cascade returns the student order with `degraded=teacher_timeout` (E06, E07).
- **UJ-4 — Research comparison and reproduction.** The owner asks one question (e.g. "does constraint-aware mining help beyond semantic closeness?"). Steps: frozen split manifest (E01) → runs of the compared B-IDs on the same queries and seeds (E03…E06) → paired-bootstrap CIs and per-query outputs (E02) → report row with the section 9 template fields, decision keep/drop, limitations (E02, E07). Then, from a clean environment, the README reproduces one report row from its command (E07).

```mermaid
flowchart TB
  Q[Query] --> X[Query attribute extraction · E05]
  Q --> R[BM25 + dense retrieval, RRF top 100 · E03]
  R --> S[Student rerank + uncertainty · E06]
  S -->|confident| V[Deterministic evaluator + calibration · E05/E06]
  S -->|uncertain| T[Teacher cross-encoder · E04]
  T --> V
  T -. timeout .-> D[Student order, degraded=teacher_timeout]
  X --> V
  V --> O[Top 10: verdict, states, confidence, IDs · E07]
  D --> O
```

## Capabilities Matrix

| ID | Capability | Owning Epics | OKRs Moved |
|---|---|---|---|
| **CAP-1** | **Reproducible data foundation:** feasibility note, preprocessing, query groups, splits, leakage tests, manifests | E01 | OKR-1, OKR-2, OKR-8, OKR-11 |
| **CAP-2** | **Offline evaluation harness:** metrics and protocols P-A…P-E, paired bootstrap, seeds, error analysis, report template, one-time test opening | E02 | OKR-1, OKR-2, OKR-3, OKR-4, OKR-7, OKR-11 |
| **CAP-3** | **Candidate retrieval:** BM25 index (B0), exact dense search (B1), RRF fusion, dedupe, vector index + manifest | E02 (B0/B1 build), E03 (fine-tuned index, fusion) | OKR-1, OKR-2 |
| **CAP-4** | **Contrastive bi-encoder with constraint-aware hard negatives:** experiments A/B/C, positive masking, 1–3 mining rounds | E03 | OKR-1, OKR-2 |
| **CAP-5** | **Multi-task cross-encoder reranking:** ESCI head, ranking head, constraint head, imbalance options, single- vs multi-task ablation | E04 | OKR-1, OKR-3, OKR-5, OKR-7 |
| **CAP-6** | **Constraint extraction and deterministic verification:** schema, normalization, rule and neural extractors, evaluator, filter-vs-demote, weak labels | E05 | OKR-5, OKR-6, OKR-7 |
| **CAP-7** | **Human-reviewed constraint challenge set:** guidelines, counterfactual pairs, review, agreement, freeze | E05 | OKR-5, OKR-7 |
| **CAP-8** | **Knowledge distillation and compression:** MiniLM student, bi-encoder MarginMSE, FP32/FP16/INT8, embedding size | E06 | OKR-8, OKR-9 |
| **CAP-9** | **Calibration and adaptive cascade:** temperature scaling, uncertainty signals, threshold router, risk–coverage; learned router only if thresholds fall short | E06 | OKR-8, OKR-10 |
| **CAP-10** | **Latency and efficiency benchmark (P-F):** query trace, per-stage timing, memory, Pareto frontier | E06 | OKR-8, OKR-9, OKR-10 |
| **CAP-11** | **Inference API, demo and degraded paths:** FastAPI `/search` + health, minimal frontend, demo gate | E07 | OKR-8, OKR-11 |
| **CAP-12** | **Research report and evidence:** technical report, model card, data card, reproducible instructions, evidence register rows | E07, E02 | OKR-11 |
| **CAP-13** | **Stretch extensions:** MLM, TREC product→product, MAVE scale, WDC-PAVE, ONNX INT8, HNSW, B-LLM, learned router (stretch alternative only) | E08 | OKR-1, OKR-2, OKR-6, OKR-8, OKR-10, OKR-11 |

## Epic map

Epics are cohesive capabilities, not rollout phases. One epic can deliver across several milestones; the phase table shows which epics advance in each milestone. Exit-gate text is copied verbatim from [build plan §2](../../../plans/BUILD_PLAN.md#2-milestones).

### Phase table

| Phase (brief week) | Milestone | Epics advancing (parallel lanes) | Outputs | Exit gate (verbatim) |
|---|---|---|---|---|
| Feasibility (—, about 2–4 days) | **S0**, requires the owner's start | E01 | S0 note: hardware record (compute fixed by D-011, D-013), licenses, ESCI hashes, US counts, label distribution, `source` values, confirmed §2.2 discrepancies, latency budget, storage/time budget | A written S0 note with measured counts and hashes. Storage and time budget for embeddings (≈ catalog size × 384 × 4 bytes for FP32) and for a pilot run. Every open decision blocking S1 resolved. **Exit:** the owner approves the S1 scope. |
| Phase 1 · Dataset and baselines (W1) | **S1**, requires S0 | E01 ‖ E02 | Processed parquet, split manifest, leakage tests, B0, B1, B-A0 (if compute allows), evaluator, first benchmark | Metrics match hand calculations on a 3-query fixture (perfect order, reversed, ties, empty, duplicates). Re-running from raw files reproduces the split hashes and baseline numbers. Leakage tests pass. **Exit:** baseline results reproduce from stored data and config. |
| Phase 2 · Neural retrieval (W2–3) | **S2**, requires S1 | E03 (E02 evaluates) | B2, B3, experiments A/B/C table, mined negatives, embedding index + manifest | A unit test shows known positives are masked out of the in-batch denominator. The sampler never reads validation/test labels. Smoke → pilot → full ladder followed. Seconds/step recorded. **Exit:** a measurable improvement over B1, **or** an error analysis that explains why there is none. |
| Phase 3 · Deep neural reranking (W3–4) | **S3**, requires S2 | E04 ‖ E05 (E03 fusion; E02 evaluates) | B4, imbalance results, rule extractor, deterministic evaluator, B6-rules, ~200-item challenge slice | The reranker only reorders its input pool. Fusion deduplicates IDs deterministically. Reranker timeout → retrieval order + `degraded` flag (tested). Evaluator unit tests cover every operator, unit conversion and the Unknown path. **Exit:** the reranker improves top results vs retrieval-only, and B6-rules lowers the violation rate on the challenge slice. **Core tier complete.** |
| Phase 4 · Constraint intelligence (W4–5) | **S4**, requires S3 | E05 → E04 | Final schema, neural extractor, constraint training set, constraint head, B5, B6, multi-task ablation, frozen 500–1,000-item challenge set | The neural extractor beats the rule extractor on held-out span F1, or the reason is documented. Challenge set frozen with a hash and guidelines. Agreement measured if a second annotator exists. **Exit:** a measured drop in violations / false eligibility vs the unconstrained system (B4). |
| Phase 5 · Efficient ML (W5–6) | **S5**, requires S4 | E06 | B7 students, precision/backend table, calibration, B8 cascade, P-F traces, Pareto plot | Teacher scores precomputed and hashed. Calibration measured on validation only. Cascade threshold chosen on validation. **Exit:** at least one quality–latency configuration beats teacher-only inference on the project criteria ([BENCHMARK_PLAN.md](../../../plans/BENCHMARK_PLAN.md), §8). |
| Phase 6 · Final research and deployment (W6–8) | **S6**, requires S5 | E02 ‖ E07 | One-time test opening, full B0–B8 tables, ablation and sensitivity studies, API, demo, report, model card, data card, reproducible instructions | From a clean environment, the README turns a query into ranked substitutes with constraint states. A failure case and a degraded path are reproducible. Tests pass. Every reported number links to raw outputs. **Exit:** the 12-item completion tracker ([IDEAL_EXPECTATIONS.md](../../../plans/IDEAL_EXPECTATIONS.md), §8) is done, with any gaps recorded. Public deployment needs separate authorization. |
| Stretch (after) | **S7**, optional after S6 | E08 | One question, baseline and ablation per chosen item | Each stretch item gets its own question, baseline and ablation, plus an overlap/leakage check for every new dataset. |

The weeks are an ordering, not a promise. With coursework and no GPU in WSL, the sources plan the Core tier (S0–S3) for the first 6–8 weeks and the Full tier (S4–S6) after it, re-estimated after the S1 step-time measurements.

```mermaid
flowchart LR
  E01[E01 Data foundation] --> E02[E02 Evaluation harness]
  E01 --> E03[E03 Neural retrieval]
  E02 --> E03
  E05 -.->|evaluator for experiment C, SC-10 / OQ-10| E03
  E03 --> E04[E04 Neural reranking]
  E01 --> E05[E05 Constraint intelligence]
  E02 --> E05
  E04 -->|B4 for B6-rules| E05
  E05 -->|weak labels, S4| E04
  E04 --> E06[E06 Efficient inference]
  E05 --> E06
  E06 --> E07[E07 Serving, demo, report]
  E07 --> E08[E08 Stretch]
```

### E01: Data foundation and splits

- **Milestones / tier / after:** S0, S1 · Core · after: owner's start (no epic).
- **Owns / moves:** CAP-1 · OKR-1, OKR-2, OKR-8 (fixes L), OKR-11 · tracker item 1 · supports SR-T1.
- **Delivers:** a reproducible ESCI US data pipeline and frozen splits that every other epic reads.
- **Outputs:** S0 note; `configs/data.yaml`; processed parquet (git-ignored); query → candidate groups; split manifest with hashes (official train/test, query-grouped validation, unseen-product test); leakage tests; data contract checks; label distribution per split and version; missing-value report.
- **Exit gate:** S0 — "A written S0 note with measured counts and hashes. Storage and time budget for embeddings (≈ catalog size × 384 × 4 bytes for FP32) and for a pilot run. Every open decision blocking S1 resolved. **Exit:** the owner approves the S1 scope." S1 (shared with E02) — "Re-running from raw files reproduces the split hashes and baseline numbers. Leakage tests pass. **Exit:** baseline results reproduce from stored data and config."
- **Check when done:** a clean rerun from raw files reproduces the split hashes.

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

### E02: Evaluation harness and baselines

- **Milestones / tier / after:** S1 (harness, B0, B1, B-A0), S2–S5 (evaluates every comparison), S6 (one-time test opening, final tables) · Core → Full · after: E01.
- **Owns / moves:** CAP-2, CAP-3 (B0/B1 build), CAP-12 (statistics) · OKR-1, OKR-2, OKR-3, OKR-4, OKR-7, OKR-11 · tracker items 2 and 10 · supports SR-T1…SR-T6 protocol labels.
- **Delivers:** trusted offline metrics and the baselines every model is judged against.
- **Outputs:** `src/substituterank/evaluation/` metrics and protocols P-A…P-E; 3-query fixture tests; paired-bootstrap module; BM25 index tuned on validation (B0); pretrained BGE-small exact search (B1); B-A0 reproduction (if compute allows); first benchmark; pooled audit of about 50 queries for P-B; per-category and source-bucket error analysis; final B0–B8 tables; ablation and sensitivity tables; per-query output files.
- **Exit gate:** S1 — "Metrics match hand calculations on a 3-query fixture (perfect order, reversed, ties, empty, duplicates). Re-running from raw files reproduces the split hashes and baseline numbers. Leakage tests pass. **Exit:** baseline results reproduce from stored data and config." S6 (shared with E07) — "Every reported number links to raw outputs."
- **Check when done:** B0 and B1 numbers reproduce from stored data and config.

Saved for this epic:
- Metrics: Recall@10/50/100, MRR, approximate-index recall; nDCG@10/@20 with official gains, MAP; Substitute P@K, R@K, Suitable@K, optional substitute-weighted nDCG (1.0 / 0.5 / 0.01 / 0) next to official; Macro/Micro F1, per-class P/R, confusion matrix, Task 3 S-vs-not-S; P-D metrics (span F1, violation rate, false eligibility, Unknown detection, per type).
- Statistics: paired bootstrap 1,000–10,000 query resamples; at least 3 seeds where compute allows; error analysis by product category and query source bucket; P-E beside the official test; reliability diagrams; one change at a time (B0→B8, A/B/C, single vs multi-task, title-only vs full text); sensitivity of λ₁, λ₂, α, T, cascade threshold, RRF k, rerank K.
- Report template per comparison: question · B-IDs · protocol · split manifest hash · model and data revisions · command and config · seeds · hardware · values with units and n · paired 95% CI · per-query path · win/loss examples · keep/drop decision · limitations; negative and inconclusive results stay.
- B-A0 = fine-tuned `cross-encoder/ms-marco-MiniLM-L-12-v2` on query + title (Amazon US Task 1 baseline, nDCG 0.83 with Terrier 5.5). Published references: Task 2 0.23/0.62, Task 3 0.44/0.76 (MLP over multilingual BERT); Task 1 winner 0.9043 (Zhang et al., arXiv:2208.02958) is reference only.
- Comparisons carry "same released split, protocol P-A"; the released `split=test` differs from the competition private test.
- Related-work baseline to read: Jeronymo et al., "A Boring-yet-effective Approach for the Product Ranking Task".
- BM25 library (`bm25s` or Pyserini) picked in S1; k1 and b tuned on validation.

### E03: Neural retrieval with constraint-aware hard negatives

- **Milestones / tier / after:** S2 (fusion acceptance in S3) · Core · after: E01, E02; experiment C also needs E05's rule extractor and evaluator (SC-10, OQ-10). The first GPU run waits for O-13 and O-14.
- **Owns / moves:** CAP-3 (fine-tuned index, fusion), CAP-4 · OKR-1, OKR-2 · tracker items 3, 4 · SR-T2.
- **Delivers:** a fine-tuned BGE bi-encoder and fused candidate pool that separate "semantically similar" from "functionally suitable".
- **Outputs:** B2 (experiment A) and B3 (experiment C) checkpoints with run records; experiment B (BM25 negatives) as the intermediate ablation; mined-negative sets per round; catalog embeddings; FAISS exact index + manifest; RRF fusion with deterministic dedupe; A/B/C ablation table with paired CIs.
- **Exit gate:** S2 — "A unit test shows known positives are masked out of the in-batch denominator. The sampler never reads validation/test labels. Smoke → pilot → full ladder followed. Seconds/step recorded. **Exit:** a measurable improvement over B1, **or** an error analysis that explains why there is none." S3 clause — "Fusion deduplicates IDs deterministically."
- **Check when done:** the A/B/C table answers whether constraint-aware mining helps beyond semantic closeness.

Saved for this epic:
- Compute: GPU training runs on RunPod from S2 (D-011, D-013) under the [build plan §3.1](../../../plans/BUILD_PLAN.md#31-runpod-guardrails-d-011) guardrails: key only from `RUNPOD_API_KEY` in the git-ignored `.env`; estimate cost from pilot seconds/step before renting; 16–24 GB card for BGE-small; checkpoint every N steps; terminate the pod and delete volumes; write GPU type, hours and price into the run record.
- BGE-small-en-v1.5, 384-dim, cosine similarity, one shared encoder first; asymmetric encoders or the query instruction prefix only with experimental justification.
- InfoNCE / multiple-negatives loss with temperature τ tuned on validation; in-batch negatives; multi-positive variant or one row per positive with masking (pick one and record it).
- Positive policy is O-04 (recommendation in source: E positive, S with weight w_S ∈ {0, 0.1, 0.5, 1} chosen on validation); C and I are negatives.
- Mining pipeline: train v1 → encode catalog → retrieve top candidates per training query → keep high-scoring judged I/C or verified constraint violations → drop unjudged above a margin and Unknown-state candidates → retrain → at most 2–3 rounds, stop when validation stops improving.
- Experiments A/B/C share base model, steps, batch size and seed set; reported on validation, then once on test, plus the challenge set.
- Hyperparameter starts: max length 128–256, LR 2e-5, effective batch 64–128, 2–3 trial epochs, AdamW, mixed precision, early stop on validation Recall / nDCG.
- Scale ladder: smoke (a few thousand samples) → pilot (50,000–100,000 pairs) → full English subset only after a pilot gain or explained failure; 100,000 examples at batch 32 ≈ 3,125 steps per epoch; seconds/step measured on real hardware.
- Sentence Transformers hard-negative mining utility; exact API pinned in S2.
- RRF k tuned on validation; 100 candidates per branch, top 100 after fusion.

### E04: Multi-task neural reranking

- **Milestones / tier / after:** S3 (ESCI head + ranking), S4 (+ constraint head, multi-task ablation) · Core → Full · after: E03; the S4 constraint head after E05's weak labels (hand-off contract OQ-6).
- **Owns / moves:** CAP-5 · OKR-1, OKR-3, OKR-5, OKR-7 · tracker item 5 · SR-T3.
- **Delivers:** the DeBERTa-v3-base teacher that reorders the candidate pool and outputs ESCI probabilities, constraint state and a rank score.
- **Outputs:** B4 checkpoint (ESCI head, then ranking objective, with the Σ wₖ pₖ baseline); imbalance experiment table; B5 checkpoint (+ constraint head); single- vs multi-task ablation table; λ₁/λ₂ sensitivity; reranker timeout fallback test; `src/models/multitask_ranker.py` with unit tests.
- **Exit gate:** S3 clauses — "The reranker only reorders its input pool. … Reranker timeout → retrieval order + `degraded` flag (tested). **Exit:** the reranker improves top results vs retrieval-only, and B6-rules lowers the violation rate on the challenge slice. **Core tier complete.**" S4 — "**Exit:** a measured drop in violations / false eligibility vs the unconstrained system (B4)." (shared with E05).
- **Check when done:** B4 beats retrieval-only on top results, and the multi-task table shows what each head adds.

Saved for this epic:
- L_total = L_ESCI + λ₁·L_constraint + λ₂·L_rank; L_rank = log(1 + exp(−(s⁺ − s⁻))) over products of the same query, ordered E > S > C > I; L_constraint masked on rows without constraint annotation.
- Training order: ESCI head alone → add ranking, measure → add constraint head, measure → compare against single-task heads. Never train three heads at once.
- Ranking baseline from the KDD Cup Task 1 winner: score = Σₖ wₖ·p(k), e.g. w = gains (1, 0.1, 0.01, 0).
- Imbalance options must beat plain cross-entropy on validation: class weighting (inverse frequency or its square root), balanced sampling, focal loss only if S and C stay low.
- Head 2 circularity risk: if it only imitates the evaluator it adds nothing; evaluate it only on the human-reviewed challenge set; ablate "evaluator alone" vs "evaluator + Head 2".
- Hyperparameter starts: max length 256–512, LR 1e-5 to 2e-5, effective batch 16–64, 2–3 trial epochs, AdamW, mixed precision, early stop on Macro-F1 / nDCG; λ via grid or small Optuna budget.
- E vs S already encodes part of the constraint signal; the ablation must show what the explicit head adds.
- Related work: Lin et al. (winning all-task solution), Qin et al. (ranking-head design), ZhichunRoad multi-task pre-training (Cui et al.).
- Title-only vs full-text input is an ablation (the Amazon baseline used title only).

### E05: Constraint intelligence and challenge set

- **Milestones / tier / after:** S3 (rule extractor, evaluator, B6-rules, ~200-item slice), S4 (neural extractor, constraint training set, frozen 500–1,000 items) · Core → Full · after: E01, E02; B6-rules needs E04's B4.
- **Owns / moves:** CAP-6, CAP-7 · OKR-5, OKR-6, OKR-7 · tracker items 6, 7 · SR-T4.
- **Delivers:** typed constraints from queries, attributes from product text, a deterministic three-state evaluator, and the human-reviewed benchmark that grades them.
- **Outputs:** attribute schema v0 → final; unit normalization grammar; rule-based extractor (Core baseline and weak labeller); `constraints/` evaluator with unit tests; B6-rules and B6 results; filter-vs-demote result for O-07; neural BIO extractor (query + product) with span F1 per attribute; constraint training set (weak labels + counterfactuals, training portion only) handed to E04; challenge set with guidelines, hash, agreement statistic if a second annotator exists.
- **Exit gate:** S3 clauses — "Evaluator unit tests cover every operator, unit conversion and the Unknown path. **Exit:** … B6-rules lowers the violation rate on the challenge slice." S4 — "The neural extractor beats the rule extractor on held-out span F1, or the reason is documented. Challenge set frozen with a hash and guidelines. Agreement measured if a second annotator exists. **Exit:** a measured drop in violations / false eligibility vs the unconstrained system (B4)."
- **Check when done:** the frozen challenge set exists with a hash, and B6 vs B4 on P-D is reported with CIs.

Saved for this epic:
- Query structure: `{category, constraints[{attribute, operator, value, hard}], preferences[], exclusions[]}`; operators "at least, under, more than, up to, exactly"; hard ("must be") vs soft ("preferably").
- Evaluator: missing value → Unknown; compare(normalize(v), op, normalize(value)) → Satisfied, else Violated; eligible = no Violated; Unknown allowed but ranked below all-Satisfied. Worked example: RAM 16 GB, SSD 512 GB, $699 → all Satisfied; on ESCI the price row reads Unknown.
- Normalization: "100W"/"100 watts"/"100-watt"; "6.6 ft" → 2.01 m, "200 cm" → 2.0 m; "1TB" → 1,000 GB decimal, with the binary 1,024 convention noted and unit-tested.
- BIO tags (e.g. B-RAM, I-RAM, B-STORAGE) on DeBERTa-v3-small/base, plus operator and polarity classification per span (or tags such as B-OP_GE); query and product extractors share or split the backbone, decided in S4.
- Extraction data: MAVE subset if O-06 approves (remove unseen-test ASINs); WDC-PAVE for evaluation (24,582 pairs); own query annotations, LLM-drafted pre-annotations allowed in training data only, then corrected, expanded with templates.
- Head 2 weak labels: high-confidence parsed queries, extracted product attributes, evaluator state, counterfactual pairs (training portion only).
- Challenge set construction: products with verified specifications → query variants (templates + paraphrase) → products that meet or violate each condition → counterfactual pairs differing in exactly one attribute (100W vs 65W) → human review with written guidelines, owner as reviewer, ideally a second annotator on a sample for Cohen's κ (O-10) → freeze and hash.
- Constraint types: numeric, categorical, negation, compatibility, compound, unit normalization, missing information; categories consumer electronics, computer accessories, household appliances. Real ESCI queries from the Negations and Parse Pattern buckets come before synthetic ones.
- Targets (TARGET_ONLY): a few thousand training pairs; 500–1,000 reviewed items; first slice about 200 in S3.
- Negation basis: Merra, Zaidan & Nascimento (2023) — ND4Q detector (above 95% accuracy) and FIP filter (+9.41% nDCG@16 on "without" queries); detect-then-filter is the rule baseline for negation.
- Price: `price_usd` parses but always evaluates Unknown on ESCI (O-05).
- Extractor failure → unconstrained ranking with every constraint reported "not parsed".

### E06: Efficient inference — distillation, calibration and cascade

- **Milestones / tier / after:** S5 (final efficiency tables in S6) · Full · after: E04, E05; uses the latency budget L that E01 fixes in S0.
- **Owns / moves:** CAP-8, CAP-9, CAP-10 · OKR-8, OKR-9, OKR-10 · tracker items 8, 9 · SR-T5, SR-T6.
- **Delivers:** students and a calibrated student–teacher cascade that keep quality inside the p95 budget on the documented serving hardware.
- **Outputs:** precomputed, hashed teacher scores; MiniLM cross-encoder student (B7); bi-encoder student via MarginMSE; precision and backend table (FP32/FP16/INT8, PyTorch/ONNX/OpenVINO where hardware allows); embedding-size table; temperature-scaled calibration with ECE before/after and reliability diagrams; threshold router (B8); risk–coverage curve; P-F latency harness and raw traces in `benchmarks/`; nDCG@10 vs p95 Pareto plot with the chosen configuration marked.
- **Exit gate:** S5 — "Teacher scores precomputed and hashed. Calibration measured on validation only. Cascade threshold chosen on validation. **Exit:** at least one quality–latency configuration beats teacher-only inference on the project criteria ([BENCHMARK_PLAN.md](../../../plans/BENCHMARK_PLAN.md), §8)."
- **Check when done:** the Pareto plot shows one configuration that beats teacher-only inference on the project criteria.

Saved for this epic:
- L_KD = (1 − α)·L_CE(y, p_S) + α·T²·KL(p_T ‖ p_S); T and α tuned on validation. L_margin = [(s_S⁺ − s_S⁻) − (s_T⁺ − s_T⁻)]² (MarginMSE, Hofstätter et al., arXiv:2010.02666); Sentence Transformers MSELoss and MarginMSELoss. The sbert doc's "18× faster" is their setup only.
- Research objective: maximize nDCG@10(θ, k) subject to P95Latency(θ, k) ≤ L; L fixed once serving hardware is (S0/S1); working value 200 ms TARGET_ONLY.
- Experiments: rerank top 10/20/50/100; teacher vs students; FP32 vs FP16 vs INT8 where hardware supports it; 384-dim vs reduced (Matryoshka-style truncation or PCA); exact vs HNSW; rerank-all vs cascade. Hold the listed factors constant per experiment.
- Uncertainty signals: entropy over the ESCI head, top-1/top-2 margin, student vs retrieval-order disagreement.
- Learned router: E06 builds it only if simple thresholds fall short of the target ([benchmark plan §4](../../../plans/BENCHMARK_PLAN.md#4-adaptive-reranking-part-v-13)). It is not a default E06 output. When thresholds meet the target, E06 builds no learned router, and E08 may try one later as a stretch alternative.
- Latency: p50/p95/p99, warm, cold start separate, per-stage (extract, retrieve, fuse, rerank, verify), QPS at stated concurrency, peak RSS/VRAM, model size MB, index size and build time. Backend speed is measured, never assumed.
- Serving hardware is probably this CPU machine; that is why the student and cascade matter. Latency is never measured on a RunPod training pod ([build plan §3.1](../../../plans/BUILD_PLAN.md#31-runpod-guardrails-d-011) item 7).
- Related work: TFKD solution (Hsu) for distillation on this task.
- Distillation vs cascade trade-off: a student lowers latency on every query; a cascade keeps teacher quality on hard queries with a variable tail latency.

### E07: Serving, demo and research report

- **Milestones / tier / after:** S6 · Full · after: E06 (and through it E01–E05).
- **Owns / moves:** CAP-11, CAP-12 · OKR-8, OKR-11 · tracker items 11, 12 · SR-T1 packaging.
- **Delivers:** a local inference API and demo built from frozen artifacts, and the report a reviewer reads.
- **Outputs:** FastAPI app (`/search` + health) using the `inference/` pipeline object; minimal frontend (O-08); response with IDs, verdicts, constraint states, confidence, `degraded` flag; demo script for the five demo-gate steps; technical research report and run reports in `docs/reports/`; model card and data card in `docs/cards/`; environment snapshots in `docs/environment/` (D-012); reproducible training instructions; README update; evidence register rows; API contract tests.
- **Exit gate:** S6 — "From a clean environment, the README turns a query into ranked substitutes with constraint states. A failure case and a degraded path are reproducible. Tests pass. Every reported number links to raw outputs. **Exit:** the 12-item completion tracker ([IDEAL_EXPECTATIONS.md](../../../plans/IDEAL_EXPECTATIONS.md), §8) is done, with any gaps recorded. Public deployment needs separate authorization."
- **Check when done:** a clean environment runs the five demo-gate steps.

Saved for this epic:
- Demo gate: (1) constrained query "USB-C cable at least 100W 2m braided" with B0/B1 beside the final system and constraint states; (2) "phone case without ring" violation caught; (3) missing attribute shows Unknown; (4) forced teacher timeout shows the degraded result; (5) one report row reproduced from its command.
- Demo uses ESCI text only or placeholder graphics; no third-party retailer photos; the brief's illustrative values (e.g. "96%" confidence) are never shown as model output.
- Explanations are templates filled from constraint checks (e.g. "Fails the minimum-power requirement (65W < 100W)").
- Frontend keeps to the 10% effort budget (target split about 75% ML research, 15% inference and optimization, 10% backend and frontend).
- Document locations (D-012): run reports and the technical report in `docs/reports/`, model and data cards in `docs/cards/`, environment snapshots in `docs/environment/`; raw outputs stay in `experiments/` and `benchmarks/`.

### E08: Stretch extensions

- **Milestones / tier / after:** S7 · Stretch · after: E07 (each item also after the epic whose baseline it extends).
- **Owns / moves:** CAP-13 · OKR-1, OKR-2, OKR-6, OKR-8, OKR-10, OKR-11 (Excellent band).
- **Delivers:** extensions picked by demonstrated need, each a separate measured question.
- **Outputs:** per chosen item, a question, baseline, ablation and overlap/leakage check.
- **Exit gate:** S7 — "Each stretch item gets its own question, baseline and ablation, plus an overlap/leakage check for every new dataset."
- **Check when done:** each chosen item has a keep/drop decision backed by its ablation.

Saved for this epic:
- Domain-adaptive MLM (Stage 1): only after B4 or B5 exists; corpus excludes every unseen-product test product; whole-word or number-span masking ("100W" as one unit) is an ablation; GPU-expensive, not required for completion. Support: ZhichunRoad (Cui et al.), CMB AI Lab domain-adapted PLM (Yang et al.).
- Product → product on TREC: grades Full / Conceptual / Related-but-not substitute; complements Full / Unknown compatibility / Incompatible (Incompatible below Unknown); nDCG with grades 1–3; corpus Amazon M2 + ESCI (Electronics, Home & Garden, Sports & Outdoors); training qrels synthesized from ESCI, so overlap with the ESCI test is checked before training.
- MAVE at scale (3M annotations, 1,257 categories, 2.2M products; labels only; ASIN overlap check mandatory); WDC-PAVE normalization study.
- ONNX INT8; HNSW at larger scale.
- Learned router: a stretch alternative only. E08 takes it up only when E06 built none because thresholds met the target. When E06 already built one under [benchmark plan §4](../../../plans/BENCHMARK_PLAN.md#4-adaptive-reranking-part-v-13), E08 does not repeat it.
- B-LLM: a general-purpose LLM scores a fixed subset (e.g. 200 queries × candidates) with the same inputs; cost needs approval; offline only.

**First epic: E01.** Nothing else can start without the S0 note and the split manifest, and S0 needs the owner's start. Least certain epic: recorded as OQ-7.

## Deferred decisions and risks

The owner decides every item below. The recommendation is the one recorded in the sources, not a choice made here.

**Owner questions carried from [decisions](../../../DECISIONS.md#open-owner-decisions-needed).**

- Open question: **O-01 — Project name.** Rename `devseek/` → `substituterank/` now, keep the folder until code starts, or keep DevSeek as the umbrella brand. Source recommendation: keep now, rename before the first commit. Blocks: first commit. Affects: all epics' paths.
- **O-02 — Compute: resolved 2026-12-21** by D-011 (RunPod paid GPU training authorized) and D-013 (RunPod is the default for GPU training from S2; local CPU covers S0–S1, CPU-sized pilots, evaluation and every latency benchmark; free notebooks are no longer planned).
- Open question: **O-03 — Scope tier and calendar.** Core only / Core + Full / everything. Source recommendation: commit to Core with a date; Full is the plan; S7 optional. Blocks: S1 start. Affects: every band in the OKRs.
- Open question: **O-04 — Retrieval positive policy.** E only / E + S equally / E + S with w_S chosen on validation. Source recommendation: E + weighted S. Blocks: S2 (E03).
- Open question: **O-05 — Price constraints.** Drop / synthetic prices clearly labelled / external metadata after a license check. Source recommendation: drop from the benchmark; parse price, report Unknown. Blocks: S3 (E05).
- Open question: **O-06 — MAVE use.** Subset (access request + pipeline) / own labels plus WDC-PAVE eval. Source recommendation: decide in S4 after measuring rule-extractor F1; request access early if leaning yes. Blocks: S4 (E05).
- Open question: **O-07 — Violated hard constraint.** Filter / demote / user toggle. Source recommendation: pick on validation by Suitable@10 and false eligibility; default filter with a "show excluded" list. Blocks: S3 (E05).
- Open question: **O-08 — Frontend.** React app / single server-rendered page / CLI only. Source recommendation: minimal React page. Blocks: S6 (E07).
- Open question: **O-09 — Experiment tracking.** Local MLflow / Weights & Biases. Source recommendation: local MLflow. Blocks: S1 (E01, E02).
- Open question: **O-10 — Challenge-set review.** Owner alone / owner + second annotator on a sample. Source recommendation: owner + second annotator on about 100 items for κ. Blocks: S4 (E05).
- **O-11 — BMAD setup values: resolved 2026-12-21** → D-010 (defaults accepted by the owner). OQ-8 is closed.
- Open question: **O-12 — Commit the planning docs.** Commit now / wait for review. Source recommendation: owner reviews first, then one `docs:` commit. Blocks: none.
- Open question: **O-13 — RunPod account and key.** (a) the `RUNPOD_API` key found in another local project, which that project's notes suggest is a work or client account; (b) a personal RunPod key in this repo's git-ignored `.env`. Source recommendation: (b), unless the owner confirms (a) is a personal account allowed here. Blocks: E03's first GPU run (S2).
- Open question: **O-14 — GPU spend cap.** A per-run cap and a total project cap in USD. Source recommendation: the owner sets both; every run is pre-estimated from measured seconds/step. Blocks: E03's first GPU run (S2).
- Open question: **OQ-10 — Experiment C sequencing (SC-10).** Experiment C (B3, E03, S2) mines verified constraint violations found by the evaluator and drops Unknown-state candidates (INV-9), but the rule extractor and deterministic evaluator arrive in E05 at S3. Options: (a) pull E05's rule-based extractor and evaluator story ahead of E03's experiment C; (b) run experiment C at S3 after E05; (c) run experiment C with BM25/dense negatives only and add the constraint-violation negatives later. John's recommendation: **(a)**. The rule extractor and evaluator are CPU-only code with unit tests, so moving them earlier keeps experiment C as the sources define it and keeps the S2 exit gate intact. Option (c) changes what experiment C measures, and (b) moves an S2 deliverable into S3. Owner decides, with Winston. Blocks: experiment C (S2). **Resolved 2026-12-21 → D-014: option (a).**

**New questions raised by this PRD.**

| ID | Question | Who decides | Needed by |
|---|---|---|---|
| **OQ-1 — Scope cut** | Which Full-tier epics wait if the calendar is short? Candidates: E06 cascade after the student (keep B7, defer B8); E07 frontend reduced to CLI (O-08); E05 neural extractor deferred if the rule extractor is enough (O-06). | Owner, with O-03 | S1 start |
| **OQ-2 — Numeric thresholds** | Exact thresholds for Recall@100 "most known suitable", distillation "most of the teacher's nDCG@10", and student "much faster" | Owner, after S1 measurements (E02, E06) | End of S1 |
| **OQ-3 — Latency budget L** | Confirm or replace the 200 ms p95 working value for the actual serving hardware | Owner in S0/S1 (E01, E06) | End of S1 |
| **OQ-4 — B-A0 agreement tolerance** | How close B-A0 must be to the official 0.83 to call the evaluator trusted | Owner (E02) | S1 |
| **OQ-5 — Query length bound N** | Value of N characters and bounds on K values in the API contract | Winston / owner (E07) | S6 (contract earlier if E06 benchmarks the API path) |
| **OQ-6 — Head 2 label hand-off** | The contract E05 hands E04 for constraint weak labels and counterfactuals (format, confidence cut-off) | Winston, with E04/E05 | S4 start |
| **OQ-7 — Least certain epic** | Headless run could not ask; the sources point at E06 (CPU-only serving latency against L) as the riskiest | Owner | Before S2 |
| **OQ-8 — Missing O-11** | Closed 2026-12-21: O-11 is resolved → D-010 in the decisions file | — | — |
| **OQ-9 — OKR bands** — **Resolved → D-019** | Owner review of every proposed Passable / Good / Excellent band (A-1) | Owner | Before S1 |
| **OQ-10 — Experiment C sequencing** | **Resolved → D-014, option (a).** See the `Open question:` line above (SC-10); options (a), (b), (c), recommendation (a) | Owner, with Winston | Before experiment C (S2) |

**Risks to the whole initiative.**

| Risk | What is being done |
|---|---|
| No GPU visible in WSL; RunPod spend can grow | RunPod is the GPU training default from S2 (D-011, D-013); smoke → pilot → full ladder; seconds/step measured on the pilot; a cost estimate under the O-14 caps before every pod run; terminate pods and delete volumes; latency never measured on a training pod ([build plan §3.1](../../../plans/BUILD_PLAN.md#31-runpod-guardrails-d-011)) |
| Scope exceeds the 6–8 week window | Core / Full / Stretch tiers (D-008); Core first; weeks re-estimated after S1 (OQ-1) |
| Incomplete labels make recall and negatives misleading | Unjudged ≠ irrelevant; recall reported as a lower bound; pooled audit; INV-9 |
| Leakage inflates results | INV-1, INV-2, INV-3, INV-4, INV-10; leakage tests on every rebuild; ASIN overlap checks for MAVE and TREC |
| Constraint head only imitates the evaluator | Head 2 evaluated only on the human-reviewed set; "evaluator alone" vs "evaluator + Head 2" ablation |
| ESCI E vs S already carries the constraint signal | The ablation must show what the explicit head adds |
| CPU latency misses L | Student, cascade, candidate budget K, precision and ANN experiments; L fixed on real hardware |
| Results reported without evidence | INV-22; evidence labels; negative results kept; no invented figures |

**Approval gates (owner).** Start of S0 · ESCI and model downloads · each training run · RunPod account (O-13) and spend caps (O-14) before the first pod · a cost estimate for each pod run · MAVE access request · B-LLM cost · each commit (O-12) and each push · public deployment. No dates are set by the owner, so no gantt is drawn.

## Assumptions

- **A-1 — OKR bands are proposals.** John derived every Passable / Good / Excellent band from the tiers and the success criteria in the benchmark plan. The owner has not reacted to them (OQ-9).
- **A-2 — Epic boundaries.** The split into E01…E08 follows the coordinator's suggested capabilities; the owner has not confirmed it.
- **A-3 — B0/B1 ownership.** E02 builds the BM25 index and exact BGE search as baselines; E03 extends them into the online retrieval branch.
- **A-4 — Final evaluation ownership.** E02 owns the one-time S6 test opening and final tables; E07 owns the report that presents them.
- **A-5 — Stakes.** Personal project work with no real users; review weight set for internal stakes.
- **A-6 — Journey roles.** The demo viewer and the owner in UJ-1…UJ-4 are roles, not named people.
