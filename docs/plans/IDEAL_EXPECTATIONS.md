# SubstituteRank · Product and engineering expectations

**NEW · TARGET_ONLY · Planning only.** This document defines the product, its scope, the ML skills it is meant to demonstrate, and the conditions for calling it finished. It covers Parts I, IX and X and the closing position of the source brief, with corrections where the verified sources required them.

## 1. The problem

A shopper needs a product but cannot buy it: it is **out of stock**, **too expensive** or **no longer sold**. SubstituteRank returns ranked alternatives that serve the same function and keep the shopper's important requirements. The project has two scopes:

| Scope | Input | Labels available | Status |
|---|---|---|---|
| **Core · query → product substitution** | A shopping query with constraints, e.g. "USB-C cable, at least 100W, 2 m, braided" | Amazon ESCI query–product judgments (E/S/C/I) | MVP |
| **Advanced · product → product substitution** | A reference product, e.g. an ASIN | TREC Product Search recommendation track: full, conceptual and non-substitutes, with graded complements | Stretch (S7) |

ESCI labels relate a *query* to a product. They do not relate two products directly, and they carry no price or live inventory. That is why the core scope is query-based. Price constraints are handled as an open decision ([DECISIONS.md](../DECISIONS.md), O-05).

## 2. What a finished result looks like (illustration)

The brief showed a mock results page for *"USB-C cable, at least 100W, 2 meters, braided, under $20"*. **All values below are hypothetical and come from no model.** The product photos in the brief belong to third-party retailers and will not be reused. The demo will use ESCI text only, or placeholder graphics.

| Candidate | System verdict | Explanation shown to the user | Illustrative confidence |
|---|---|---|---|
| 100W · 2 m · braided USB-C to USB-C cable | **Suitable substitute** | Meets every identified requirement | 96% (illustration only) |
| 65W · 2 m · USB-C cable | **Constraint violation** | Fails the minimum-power requirement (65W < 100W) | — |
| 100W USB-C GaN wall charger | **Complementary product** | Related function, but cannot replace a cable | — |

The "under $20" part of the query cannot be verified on ESCI, which has no price field. In the MVP demo it would show as **Unknown**, never as satisfied ([§5](#5-three-state-constraint-semantics)).

## 3. Capabilities a general LLM alone does not provide

A general LLM can explain whether a single product fits. SubstituteRank has to:

1. **Search hundreds of thousands of products.** The ESCI US product table is the catalog. Its exact unique-product count gets measured in S0.
2. **Separate near-identical descriptions** that differ in one decisive attribute.
3. **Understand power, size, units, negation and compatibility**, such as 100W, 2 m vs 6 ft, "without ring", or "for iPhone 15".
4. **Tell substitutes from complements**, e.g. cable vs charger.
5. **Rank by the user's specific requirements**, not by generic popularity.
6. **Answer within an interactive latency budget.** The target is a p95 under 200 ms on documented hardware. It is TARGET_ONLY and gets revisited after S1.

A general-purpose LLM is used only offline, as a **comparison baseline** on a small, fixed test subset scored under the same conditions ([BENCHMARK_PLAN.md](BENCHMARK_PLAN.md), B-LLM). It might also draft synthetic query variants, but only if every test item is human-reviewed ([TRAINING_PLAN.md](TRAINING_PLAN.md), §6.5).

## 4. Positioning

SubstituteRank is a **utility for product discovery and substitution**:

- **not a chatbot:** it returns a ranked list with a verdict and an explanation for each candidate, not free-form dialogue;
- **not a price-comparison site:** it has no price feeds or merchant data;
- **not a RAG application:** nothing is generated from retrieved passages, and the explanations are templates filled from the constraint checks.

## 5. Three-state constraint semantics

Every hard constraint on every candidate ends up in exactly one state:

| State | Meaning | Ranking consequence |
|---|---|---|
| **Satisfied** | The product text has evidence that it meets the requirement | Eligible |
| **Violated** | The product text has evidence that it does not | Removed or demoted. Filter vs demote is decided on validation, O-07. |
| **Unknown** | The text is not enough to decide, e.g. no wattage stated | **Never treated as Satisfied** for a hard constraint. It is shown to the user and ranked below Satisfied candidates. |

Soft preferences such as "braided preferred" adjust the score and never remove a candidate.

## 6. Requirements and scope tiers

| Category | Requirement |
|---|---|
| Functional | Take a free-text query in English (US locale). Extract the required attributes, preferences and exclusions. Retrieve candidates with BM25 and a fine-tuned bi-encoder. Fuse and filter. Rerank with a multi-task cross-encoder. Verify hard constraints deterministically. Return the top 10 with an ESCI-class verdict, a status for each constraint, a calibrated confidence and product IDs that trace back to ESCI. |
| Nonfunctional | Reproduce runs from pinned versions, configs, seeds and data hashes. Bound query length, candidate counts (retrieve 100, rerank 20–50, return 10) and reranker time. Refuse a model/index pair that does not match. Record p50/p95/p99 latency, peak memory and model size on documented hardware. |
| **Core tier** (must pass) | S0–S3 plus the deterministic constraint evaluator: data pipeline, BM25 and pretrained baselines, fine-tuned bi-encoder with a hard-negative ablation, an ESCI cross-encoder with a ranking objective, and a rule-based constraint check on a first human-reviewed challenge set. Baselines B0–B4 and B6 (rule-based). |
| **Full tier** (planned) | S4–S6: neural attribute extractor, constraint head and multi-task ablation, distilled students, calibration and the adaptive cascade, the full benchmark B0–B8, the API, a minimal demo, the technical report and model and data cards. |
| **Stretch** (S7) | Domain-adaptive MLM pretraining, product-to-product substitution on TREC, MAVE-scale attribute training, WDC-PAVE normalization evaluation, ONNX/INT8 backends, FAISS HNSW, the LLM comparison, a learned router. |
| Out of scope | Graph neural networks, reinforcement learning, extra techniques added only as buzzwords, an online generative LLM, Kubernetes, Kafka, microservices, a custom ANN index, live prices or stock, real users. Japanese and Spanish locales stay out of scope until the English system is complete. |

## 7. ML skills the project should demonstrate

A skill counts as demonstrated only when the listed artifact exists ([CLAIMS.md](../CLAIMS.md)).

| ML skill | Where it is exercised | Evidence artifact |
|---|---|---|
| Transformer architectures | DeBERTa-v3 cross-encoder with three custom heads | `src/models/multitask_ranker.py` and its unit tests |
| Supervised fine-tuning | Cross-encoder on ESCI classes; attribute tagger | Training logs, configs, chosen checkpoint |
| Contrastive learning | Bi-encoder trained with InfoNCE / multiple-negatives loss | Loss curves; known positives masked inside batches |
| Representation learning | Shared query/product embedding space | Embedding probes, retrieval metrics |
| Domain adaptation | Bi-encoder fine-tuning; optional MLM pretraining (S7) | Ablation against pretrained B1 |
| Neural information retrieval | Dense retrieval plus fusion with BM25 | Recall@K report, full-catalog protocol |
| Hard-negative mining | Experiments A/B/C: random, BM25, dense + verified violations | Ablation table with paired confidence intervals |
| Learning to rank | Pairwise ranking head; nDCG optimization | B4 vs B5 ablation |
| Multi-task learning | ESCI + constraint + ranking heads | Single-task vs multi-task table |
| NER / attribute extraction | BIO tagger for query and product attributes | Span F1 per attribute |
| Knowledge distillation | Teacher → MiniLM cross-encoder; teacher → bi-encoder via MarginMSE | Retained-quality vs speed table |
| Model compression | FP32 / FP16 / INT8, reduced embedding size | Precision and size table with quality deltas |
| Uncertainty calibration | Temperature scaling, entropy, margins | Reliability diagrams, ECE before and after |
| Statistical evaluation | Paired bootstrap, multiple seeds, per-category errors | Confidence intervals in every comparison table |
| Efficient ML inference | Candidate budgets, ANN, cascade | nDCG@10 vs p95 latency frontier |

**Effort split (target):** about 75% ML research, training and evaluation; 15% inference and optimization; 10% backend and frontend.

## 8. Completion tracker (0/12)

| # | Deliverable | Milestone | Tier |
|---|---|---|---|
| 1 | Reproducible dataset preprocessing pipeline | S1 | Core |
| 2 | BM25 and pretrained neural baselines | S1 | Core |
| 3 | Fine-tuned bi-encoder checkpoint | S2 | Core |
| 4 | Hard-negative mining experiments | S2 | Core |
| 5 | Trained multi-task cross-encoder | S3 (ESCI + rank), S4 (+ constraint head) | Core → Full |
| 6 | Trained attribute extraction model | S4 | Full (the rule-based extractor is Core) |
| 7 | Human-reviewed constraint challenge set | S3 (first 200 items), S4 (500–1,000 items) | Core → Full |
| 8 | Distilled student model | S5 | Full |
| 9 | Latency and throughput benchmark | S5–S6 | Full |
| 10 | Ablation studies and statistical evaluation | S2–S6 | Core → Full |
| 11 | Working inference API and product demo | S6 | Full |
| 12 | Technical report, model card and documentation | S6 | Full |

## 9. Trade-offs

- **Semantic similarity vs suitability.** The bi-encoder places "USB-C 65W 2 m" close to "USB-C 100W 2 m". Hard negatives and the constraint layer exist to separate them, and the challenge set measures whether they do.
- **E vs S in ESCI is partly a constraint signal.** The ESCI paper defines *Exact* as satisfying **all** query specifications and *Substitute* as failing some aspects while still working as a functional substitute. A model that learns E vs S learns part of the constraint task for free. The ablation has to show what the explicit constraint head adds on top.
- **Neural extraction plus deterministic checks.** The transformer reads the requirement and finds the value. Exact arithmetic (≥, <, unit conversion such as 1 TB = 1,000 GB in decimal units) is done by code. A neural model asked to compare numbers fails in ways that are hard to trace.
- **Recall vs reranking cost.** The reranker can only promote what retrieval returned. A larger K costs more cross-encoder passes. The NDCG@10–p95 curve picks K.
- **Distillation vs cascade.** A student is fast everywhere. A cascade keeps teacher quality on hard queries but has a variable tail latency.
- **Incomplete labels.** About 20 judged products per query, out of a large catalog, means an unjudged product is unknown, not irrelevant. Full-catalog recall is therefore a lower bound ([BENCHMARK_PLAN.md](BENCHMARK_PLAN.md), §1).

## 10. Final position (from the brief, kept)

SubstituteRank replaces DevSeek within the scope *Constraint-Aware Neural Product Substitution with Knowledge Distillation and Adaptive Reranking*. Its three contributions (constraint-aware hard negatives, multi-task ranking, latency-aware distillation) form one research story. No GNNs, RL or other techniques get added just to lengthen the list of buzzwords. The design is feasible with public datasets and checkpoints whose existence was verified on December 21, 2026. Feasibility on the owner's hardware is not proven yet, because no GPU is visible in the WSL environment ([BUILD_PLAN.md](BUILD_PLAN.md), §3). Every result still has to come from real training and benchmark runs.
