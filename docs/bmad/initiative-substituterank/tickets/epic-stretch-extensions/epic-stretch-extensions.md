---
type: epic
title: "Stretch extensions"
parent: initiative-substituterank
covers: ["CAP-13", "E08"]
okrs: ["OKR-1", "OKR-2", "OKR-6", "OKR-8", "OKR-10"]
invariants: ["INV-2", "INV-3", "INV-4", "INV-10", "INV-21", "INV-22", "INV-23", "INV-24"]
sources: ["docs/bmad/initiative-substituterank/initiative-substituterank.md", "docs/bmad/initiative-substituterank/prd-substituterank/prd-substituterank.md"]
companions: ["docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md", "docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md", "docs/bmad/initiative-substituterank/spine-prd-crosswalk.md"]
after: ["epic-serving-demo-and-report"]
refined: false
risk: low
---

# Stretch extensions

## Description

This epic delivers extensions picked by demonstrated need, each a separate measured question. It is E08 of the [initiative](../../initiative-substituterank.md), adopted verbatim from the [PRD Epic Map](../../prd-substituterank/prd-substituterank.md); it advances in S7 (Stretch). It is thin (`refined: false`): its Requirements are written when it is refined, from the parent capabilities it covers, the Epic Map detail below, the PRD and the architecture spine.

## Outcome

Each stretch item the owner picks by demonstrated need answers its own question with a baseline, an ablation and an overlap/leakage check, and ends with a keep/drop decision.

## OKRs

| ID | Measure | Baseline | Passable | Good | Excellent | How Measured | Owning Stories |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **OKR-1 — Ranking quality** | nDCG@10 (and @20, MAP) with official ESCI gains | Not measured. Reference: Amazon 0.83 (P-A) | B4 beats B0 and B1 with a paired-bootstrap 95% CI of the delta excluding 0 (D-019) on validation (P-A, P-B) | Frozen final system (B8) beats B0 and B1 with a paired 95% CI of the delta excluding 0 (D-019) on the official test, opened once (P-A); P-E reported beside it | A stretch item (e.g. domain-adaptive MLM) adds a measured gain over its supervised baseline (B4 or B5) with CIs; threshold TARGET_ONLY | P-A, P-B, P-E; validation at S1–S5; test once at S6 | Set at refinement |
| **OKR-2 — Candidate recall** | Recall@10/50/100 and MRR, judged-recall lower bound | Not measured | S2 exit: B2/B3 beats B1 on validation Recall@100, or an error analysis explains why not | Experiment C (B3) beats experiment A (B2) with a paired 95% CI of the delta excluding 0 (D-019); Recall@100 "finds most known suitable products", exact threshold TARGET_ONLY (set after S1, OQ-2) | Pooled audit (about 50 queries) sizes the lower-bound bias; HNSW approximate-index recall reported against exact top-K | P-B, P-E; after each mining round (S2); S6 | Set at refinement |
| **OKR-6 — Attribute extraction** | Span F1 per attribute, query side and product side | Not measured | Rule-based extractor (regex + unit grammar) span F1 measured on a held-out set | Neural extractor beats the rule extractor on held-out span F1, or the reason is documented (S4) | MAVE-scale training and the WDC-PAVE normalization study report measured gains | Held-out span F1; S3, S4; S7 | Set at refinement |
| **OKR-8 — End-to-end latency** | p50/p95/p99 latency (ms, client-observed, warm; cold start separate), per-stage breakdown, QPS at stated concurrency, peak RSS/VRAM | Not measured. Working budget L = 200 ms p95, TARGET_ONLY (OQ-3) | L fixed for the documented serving hardware in S0/S1 and recorded with the hardware | Chosen configuration meets p95 ≤ L on the documented hardware (the source target is "test the p95 < 200 ms target") | ONNX/INT8 or HNSW adds a point to the Pareto frontier with its quality delta | P-F, fixed query trace; L in S0/S1; traces in S5, S6 | Set at refinement |
| **OKR-10 — Adaptive cascade** | nDCG@10 vs p95 of B8; fraction routed to teacher; mean/p95/p99; wrong-route cost; ECE before/after | Not measured | — (Full tier only) | S5 exit: at least one configuration beats teacher-only inference on the project criteria; temperature scaling lowers ECE on validation (SR-T6) | A learned router, built only if thresholds fall short, beats the threshold router | P-A + P-F, risk–coverage curve; S5, S6 | Set at refinement |

Counter-metrics that bind this epic (PRD, verbatim):

- **P-E unseen-product results beside the official test** keep **OKR-1** honest against memorized products.
- **Approximate-index recall** (HNSW vs exact top-K) keeps **OKR-8** honest when ANN buys speed.
- **Fraction routed, p99 latency and wrong-route cost** keep **OKR-10** honest: a cascade that always calls the teacher matches teacher quality at teacher cost.
- **Pooled audit of unjudged results** keeps **OKR-2** honest about the lower bound.

Bands are proposals the owner has not reviewed (PRD A-1, OQ-9); every value is TARGET_ONLY until a real run is recorded (D-002).

## Invariants

This epic inherits every INV-1 … INV-24 from the parent. These bind it most directly (PRD, verbatim):

- **INV-2 — Validation-only selection:** The training and evaluation pipeline shall make every hyperparameter, checkpoint, K, threshold, λ, temperature and filter-vs-demote choice on the validation split.
- **INV-3 — Test opened once:** The owner shall open the official test and the unseen-product test once, in S6, with the configuration frozen.
- **INV-4 — Unseen products stay unseen:** IF an unseen-product test product is in training pairs, the MLM corpus or MAVE training rows, THEN the leakage test shall fail the rebuild.
- **INV-10 — Challenge set never trains:** The training pipeline shall exclude every human-reviewed challenge-set test item from every training set.
- **INV-21 — No online LLM:** The online pipeline shall contain no generative LLM (D-005).
- **INV-22 — Protocol-labelled numbers:** Each reported number shall name its protocol, split manifest hash, command, config, seed, hardware and raw per-query output path.
- **INV-23 — TensorServe independence:** SubstituteRank shall share no code, data, model or gate with TensorServe (D-006).
- **INV-24 — Owner-gated actions:** IF a download, training run, paid compute, commit, push or public deployment lacks the owner's explicit approval, THEN the agent shall not start the action.

## Done when

- Exit gate (PRD Epic Map, verbatim): S7 — "Each stretch item gets its own question, baseline and ablation, plus an overlap/leakage check for every new dataset."
- Check when done (PRD Epic Map): each chosen item has a keep/drop decision backed by its ablation.
- The OKR-1, OKR-2, OKR-6, OKR-8, OKR-10 bands named in the OKRs table for this epic's tier are read on validation (INV-2), with paired-bootstrap 95% CIs over queries, and any shortfall is recorded with its error analysis.
- The default CPU test selection (`-m "not needs_data and not slow and not gpu and not bench"`) passes, including this epic's tests: each item adds its own overlap/leakage check for every new dataset.
- Every number this epic reports names its protocol, split manifest hash, command, config, seed, hardware and raw per-query output path (INV-22), and the after-milestone checklist (BUILD_PLAN.md §5) has run: README, diagrams, limitations, evidence rows, negative results kept.

## Boundaries

- Non-goal: any item without demonstrated need; items enter one at a time.
- Non-goal: Spanish and Japanese locales; they stay out until the English system is complete (D-004).
- Non-goal: running B-LLM online; it is an offline baseline whose cost needs owner approval (INV-21, INV-24).
- Touch point: TREC Product Search recommendation track (`trec-product-search/product-recommendation-2025`) — owner: epic-stretch-extensions.
- Touch point: MAVE at scale (3M annotations; ASIN overlap check mandatory) and WDC-PAVE normalization — owner: epic-stretch-extensions.

## Epic Map detail

Copied verbatim from the PRD Epic Map so this epic stands alone for refinement.

- **Milestones / tier / after:** S7 · Stretch · after: E07 (each item also after the epic whose baseline it extends).
- **Owns / moves:** CAP-13 · OKR-1, OKR-2, OKR-6, OKR-8, OKR-10.
- **Outputs:** per chosen item, a question, baseline, ablation and overlap/leakage check.

Saved for this epic:

- Domain-adaptive MLM (Stage 1): only after B4 or B5 exists; corpus excludes every unseen-product test product; whole-word or number-span masking ("100W" as one unit) is an ablation; GPU-expensive, not required for completion. Support: ZhichunRoad (Cui et al.), CMB AI Lab domain-adapted PLM (Yang et al.).
- Product → product on TREC: grades Full / Conceptual / Related-but-not substitute; complements Full / Unknown compatibility / Incompatible (Incompatible below Unknown); nDCG with grades 1–3; corpus Amazon M2 + ESCI (Electronics, Home & Garden, Sports & Outdoors); training qrels synthesized from ESCI, so overlap with the ESCI test is checked before training.
- MAVE at scale (3M annotations, 1,257 categories, 2.2M products; labels only; ASIN overlap check mandatory); WDC-PAVE normalization study.
- ONNX INT8, HNSW at larger scale, learned router.
- B-LLM: a general-purpose LLM scores a fixed subset (e.g. 200 queries × candidates) with the same inputs; cost needs approval; offline only.

Architecture anchors (spine and contracts; the crosswalk translates the spine's provisional capability ids):

- Spine capability: spine CAP-8 (stretch, stubbed).
- Architecture decisions: AD-6 (leakage rules for every new dataset), AD-7, AD-10, AD-11, AD-12.
- Contracts: none designed; each item's contracts are decided per item.
- Failure paths: none designed.

## References

- parent — docs/bmad/initiative-substituterank/initiative-substituterank.md, sections Capabilities, Invariants, Notes
- prd — docs/bmad/initiative-substituterank/prd-substituterank/prd-substituterank.md, section Epic map › E08: Stretch extensions
- prd — docs/bmad/initiative-substituterank/prd-substituterank/prd-substituterank.md, sections OKRs, Invariants, Shared nouns and seams, Journeys, Deferred decisions and risks
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, sections Invariants and decisions, Failure and degradation paths, Test architecture, Contract index, Explicitly deferred decisions
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md
- crosswalk — docs/bmad/initiative-substituterank/spine-prd-crosswalk.md, rows for E08
- plan — docs/plans/BUILD_PLAN.md, section 2 Milestones
- plan — docs/plans/TRAINING_PLAN.md; docs/plans/BENCHMARK_PLAN.md; docs/ARCHITECTURE.md; docs/RESEARCH_FOUNDATION.md
- decisions — docs/DECISIONS.md

## Notes

- Waits on epic-serving-demo-and-report because: S7 is "optional after S6"; each item also waits on the epic whose baseline it extends.
- Open question: Which stretch items the owner picks, and the B-LLM cost approval; owner, after S6.
- Source conflict: SC-9 (learned router in E06 and E08) — see the initiative Notes.
- Decision: 2026-12-21 — Scope, name, covers, okrs and after adopted verbatim from the PRD Epic Map; epic left `refined: false` with no Requirements (slice.md, Initiative into epics).
