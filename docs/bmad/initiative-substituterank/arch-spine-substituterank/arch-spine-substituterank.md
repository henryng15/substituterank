---
title: "SubstituteRank · Architecture spine"
template: arch-spine
version: 1.1.0
status: final
created: 2026-12-21
updated: 2026-12-21
version_note: "1.1.0 — aligned to the PRD epic ids and D-011…D-013"
initiative: initiative-substituterank
sources:
  - ../initiative-substituterank.md
  - ../../../../README.md
  - ../../../../AGENTS.md
  - ../../../ARCHITECTURE.md
  - ../../../plans/TRAINING_PLAN.md
  - ../../../plans/BENCHMARK_PLAN.md
  - ../../../plans/BUILD_PLAN.md
  - ../../../plans/IDEAL_EXPECTATIONS.md
  - ../../../RESEARCH_FOUNDATION.md
  - ../../../DECISIONS.md
  - ../../../CLAIMS.md
  - ../prd-substituterank/prd-substituterank.md
  - ../spine-prd-crosswalk.md
companions:
  - arch-spine-substituterank-contracts.md
---

# SubstituteRank · Architecture spine

**TARGET DESIGN · Planning only (2026-12-21).** Nothing is implemented, downloaded, trained or measured (D-002). Every number in this spine is a source target (TARGET_ONLY) or a fact about a public source. This spine fixes the seams and contracts that the SubstituteRank capabilities share. Concrete schemas, payload examples and per-story design go to each epic's `arch-epic`. Capability and epic IDs (CAP-N, E01 … E08), OKR-N and INV-N come from the [PRD](../prd-substituterank/prd-substituterank.md), which is authoritative for them.

## Table of Contents

- [Context and inherited invariants](#context-and-inherited-invariants) · sources, targets, invariants, PRD link
- [Design paradigm and boundaries](#design-paradigm-and-boundaries) · modular monolith, offline vs online, dependency direction
- [AI and probabilistic boundaries](#ai-and-probabilistic-boundaries) · deterministic evaluator, fallbacks, eval gates
- [Invariants and decisions](#invariants-and-decisions) · AD-1 … AD-22
- [Consistency conventions](#consistency-conventions) · naming, IDs, hashes, units, formats
- [Stack](#stack) · versions-to-pin policy
- [Structural seed and operations](#structural-seed-and-operations) · layout, environments, compute, cost, ERD
- [Failure and degradation paths](#failure-and-degradation-paths) · ARCHITECTURE.md §6 as contract behaviour
- [Telemetry and provenance](#telemetry-and-provenance) · per-stage timings, counters, run provenance
- [Test architecture](#test-architecture) · pyramid, directories, markers, CI vs manual
- [Contract index](#contract-index) · CT-01 … CT-18
- [Capability map](#capability-map) · PRD epics E01 … E08 and capabilities CAP-1 … CAP-13
- [Explicitly deferred decisions](#explicitly-deferred-decisions) · what waits for `arch-epic`
- [Open questions](#open-questions) · owner decisions still open
- [Assumptions](#assumptions) · inferences made on this headless run

## Context and inherited invariants

**Driving container:** [initiative-substituterank](../initiative-substituterank.md), whose Notes record Source conflicts SC-1 … SC-13. **PRD:** [prd-substituterank](../prd-substituterank/prd-substituterank.md). **Crosswalk:** [spine-prd-crosswalk.md](../spine-prd-crosswalk.md) maps each target below to its `OKR-N` (§5), each AD to the `INV-N` it enforces (§3), each FP to its invariant and epic (§4) and each contract to its producer epic (§2). Where this spine and the PRD disagreed, this version follows the PRD and DECISIONS.md. No parent `arch-enterprise` exists. The codebase is greenfield: no `src/`, `pyproject.toml` or tests exist yet.

**Settled sources** (read in full): [README](../../../../README.md), [AGENTS.md](../../../../AGENTS.md), [ARCHITECTURE.md](../../../ARCHITECTURE.md) (primary), [TRAINING_PLAN.md](../../../plans/TRAINING_PLAN.md), [BENCHMARK_PLAN.md](../../../plans/BENCHMARK_PLAN.md), [BUILD_PLAN.md](../../../plans/BUILD_PLAN.md), [IDEAL_EXPECTATIONS.md](../../../plans/IDEAL_EXPECTATIONS.md), [RESEARCH_FOUNDATION.md](../../../RESEARCH_FOUNDATION.md), [DECISIONS.md](../../../DECISIONS.md), [CLAIMS.md](../../../CLAIMS.md).

**Numeric targets the architecture must clear** (all TARGET_ONLY):

| Handle | Bound | Source |
|---|---|---|
| End-to-end latency | p95 < 200 ms on the documented serving machine; L fixed in S0/S1 | ARCHITECTURE.md §4, BENCHMARK_PLAN.md §3 |
| Candidate budget | retrieve 100 per branch → top 100 after fusion → rerank 20–50 (K swept 10/20/50/100) → return 10 | ARCHITECTURE.md §4 |
| Ranking quality | beat B0 and B1 with a paired-bootstrap 95% CI of the delta excluding 0 (D-019) | BENCHMARK_PLAN.md §8 |
| Constraint safety | clear drop in violation rate and false eligibility rate on P-D vs B4 | BENCHMARK_PLAN.md §8 |
| Distillation | student keeps most of teacher nDCG@10 and runs much faster on the same hardware | BENCHMARK_PLAN.md §8 |
| Effort split | about 75% ML research, 15% inference and optimization, 10% backend and frontend | IDEAL_EXPECTATIONS.md §7 |

**Binary invariants inherited from recorded decisions:** US locale only (D-004); no generative LLM online (D-005); no shared code, data, models or gates with TensorServe (D-006); deterministic hard-constraint checks, Unknown never Satisfied (D-007); Core / Full / Stretch tiers with S0 feasibility first (D-008); all documentation under `docs/`, code, config and run folders allowed at the root (D-009, clarified by D-012); BMAD output under `docs/bmad/` (D-010); GPU training on RunPod from S2, CPU for S0–S1, evaluation and latency (D-011, D-013).

**Settled vocabulary used verbatim:** milestones S0–S7; baselines B0–B8 plus B-A0, B6-rules and B-LLM; protocols P-A … P-F; decisions D-001 … D-013; open questions O-01 … O-14; public claims SR-T1 … SR-T6; training stages 0–6; hard-negative experiments A / B / C; constraint states Satisfied / Violated / Unknown; ESCI labels E / S / C / I.

## Design paradigm and boundaries

**Paradigm: a modular monolith in one Python package, run as separate processes for offline and online work** (AD-1). Offline commands (ingest, split, train, mine, distill, calibrate, index, evaluate) write versioned artifacts with manifests. The online process (FastAPI) only reads those artifacts. The two halves meet only through files described by contracts CT-01 … CT-18.

| Layer | Module boundary | Owns | Process |
|---|---|---|---|
| Data processing | `src/substituterank/data_processing/` | raw manifest, processed tables, catalog hash, serialization, split manifest (CT-01 … CT-05) | offline |
| Constraints | `src/substituterank/constraints/` | attribute schema registry, unit normalization, deterministic evaluator, rule extractor (CT-06 … CT-08, CT-16) | both (pure library) |
| Models | `src/substituterank/models/` | bi-encoder, cross-encoder, multi-task ranker heads, attribute extractor definitions | both |
| Training | `src/substituterank/training/` | trainers, negative mining, distillation, calibration; writes CT-09, CT-11, CT-17 | offline only |
| Retrieval | `src/substituterank/retrieval/` | BM25, vector index, RRF fusion; writes CT-10 | both |
| Ranking | `src/substituterank/ranking/` | score combination, violation policy, cascade router | online (also offline eval) |
| Evaluation | `src/substituterank/evaluation/` | metrics, paired bootstrap, protocols P-A … P-F, frozen-test guard (CT-12, CT-13) | offline only |
| Inference | `src/substituterank/inference/` | `SearchPipeline` (CT-14): startup checks, stage orchestration, deadlines, degraded modes | online, plus `benchmarks/` and evaluation |
| API | `api/` | FastAPI app, `/search`, `/health` (CT-15) | online |
| Demo | `frontend/` | minimal results page (O-08) | browser |

**Dependency direction** (AD-2): lower layers never import higher ones; `inference/` never imports `training/`; `api/` and `benchmarks/` call only `inference/`.

```mermaid
flowchart BT
  CON["constraints/ (pure, deterministic)"]
  DP["data_processing/"]
  MOD["models/"]
  RET["retrieval/"]
  RANK["ranking/"]
  TR["training/ (offline only)"]
  EV["evaluation/ (offline only)"]
  INF["inference/ SearchPipeline"]
  API["api/ FastAPI"]
  BEN["benchmarks/ latency harness"]
  FE["frontend/ React demo"]
  DP --> CON
  MOD --> DP
  RET --> MOD
  RET --> DP
  RANK --> CON
  RANK --> MOD
  TR --> MOD
  TR --> RET
  TR --> DP
  TR --> CON
  INF --> RET
  INF --> RANK
  INF --> CON
  EV --> INF
  EV --> CON
  EV --> DP
  API --> INF
  BEN --> INF
  FE -. HTTP CT-15 .-> API
```

*Arrows point from a module to what it imports. The frontend talks to the API over HTTP only.*

**Offline-to-online seam.** The only things that cross from offline to online are artifact directories with a CT-09 manifest, index directories with a CT-10 manifest, the attribute store (CT-07) and the resolved serving config. The online process never reads training data or split files.

```mermaid
flowchart LR
  RAW["ESCI raw files + CT-01"] --> PROC["CT-02 examples · CT-03 catalog"]
  PROC --> SPL["CT-04 split manifest"]
  PROC --> SER["CT-05 serialization"]
  SPL --> TRN["Trainers → CT-09 artifacts + CT-11 run records"]
  SER --> TRN
  TRN --> IDX["Index builder → CT-10"]
  PROC --> ATT["Product extractor → CT-07"]
  TRN --> CACHE["CT-17 teacher scores → distillation"]
  IDX --> PIPE["SearchPipeline CT-14"]
  TRN --> PIPE
  ATT --> PIPE
  PIPE --> APIX["/search CT-15"]
  PIPE --> LAT["Latency traces CT-18"]
  PIPE --> PQ["Per-query outputs CT-12 → metrics CT-13"]
```

**Entity ownership.** E01 owns queries, products, judgments and splits. E05 owns constraints, attributes, evaluations and the challenge set. Each trainer's epic owns its model artifacts. E02 owns metrics for P-A … P-E, E06 owns P-F, and E07 owns the report and cards. No module writes another module's files.

**Tenancy, auth and audit.** Single-user local system on public data. No authentication, no tenants and no personal data. The audit backbone is provenance: run records (CT-11) and manifests, not user audit logs.

## AI and probabilistic boundaries

| Concern | Deterministic code owns | Probabilistic component | Fallback |
|---|---|---|---|
| Constraint arithmetic and units | evaluator: compare, normalize, 1 TB = 1,000 GB, 6.6 ft ≈ 2.01 m (AD-3) | none | — |
| Final constraint state | evaluator output `state` (CT-08) | Head 2 probabilities, reported in a separate field | Head 2 failure changes nothing |
| Eligibility and filtering | `eligible` = no Violated; Unknown below Satisfied (AD-4) | none | — |
| Query understanding | operator and unit grammar (rule extractor, Core) | neural BIO tagger (Full) | rule extractor, then unconstrained ranking with `query_unparsed` |
| Candidate generation | BM25, RRF fusion, deterministic dedupe | bi-encoder | `lexical_only` or `dense_only` |
| Reranking | ordering of the returned pool only | student, teacher | retrieval order with `no_rerank` |
| Routing | threshold comparison | student uncertainty (entropy, margin) | student order with `teacher_timeout` |
| Explanation text | templates filled from CT-08 states (AD-11) | none | — |

- **No generative LLM online** (D-005, AD-11). B-LLM is an offline baseline only. Its cost needs owner approval, so there is no online spend cap to design.
- **Model IDs live in config and CT-09 manifests**, with exact Hugging Face revisions. Code never hardcodes a checkpoint name.
- **Retrieval isolation and prompt injection.** Not applicable: public data, one user, no tools, no generated text. Query text is still untrusted input, so the API bounds its length and K values (CT-15).
- **Eval regression gates.** Each capability exits only through its BUILD_PLAN.md gate. Every probabilistic choice (K, RRF k, λ₁, λ₂, w_S, α, T, temperature, cascade threshold) is made on validation (AD-8). The frozen splits open once in S6 (AD-7). Calibration reports ECE before and after on validation.
- **Weak-label circularity.** Head 2 is trained on evaluator weak labels but evaluated only on the human-reviewed challenge set (CT-16), next to the "evaluator alone" ablation.

## Invariants and decisions

`Protects` names the source target or decision each AD keeps. `[ADOPTED]` marks a decision already settled in the sources; the spine only makes it enforceable.

### AD-1 — Modular monolith, separate offline and online processes [ADOPTED]
- **Binds:** all
- **Prevents:** microservices, message queues or a second codebase appearing for one stage.
- **Rule:** All code lives in one package `src/substituterank/` plus `api/`, `frontend/` and `benchmarks/`. Offline commands and the API server run as separate processes. No Kubernetes, Kafka or microservices.
- **Why:** ARCHITECTURE.md §8 and IDEAL_EXPECTATIONS.md §6 out-of-scope list; keeps the 10% engineering budget.
- **Protects:** effort split; D-006.

### AD-2 — One inference pipeline object, one dependency direction
- **Binds:** E02, E03, E04, E05, E06, E07
- **Prevents:** the API, the latency harness and the P-B evaluation each wiring stages differently and measuring different systems.
- **Rule:** `api/`, `benchmarks/` and end-to-end evaluation call `SearchPipeline` (CT-14) only. `SearchPipeline` exists as a minimal skeleton from its first caller on (E02, P-B), and each later epic adds stages to the same object (CT-14 stage table). `inference/` imports no module from `training/`. Imports follow the dependency diagram.
- **Why:** a latency number is only valid for the code path that the API serves.
- **Protects:** p95 latency target; reproducibility of P-B and P-F rows.

### AD-3 — The deterministic evaluator owns arithmetic and the final constraint state [ADOPTED]
- **Binds:** E04, E05, E07
- **Prevents:** a neural head deciding a numeric comparison, or overwriting the evaluator's state.
- **Rule:** `constraints/` code computes every comparison and unit conversion. Neural models extract values and score pairs. The teacher constraint head writes `neural_constraint_probs` only; it never writes `state`.
- **Why:** exact arithmetic and traceability (D-007, TRAINING_PLAN.md §6.6).
- **Protects:** false eligibility rate on P-D; SR-T4.

### AD-4 — Three states; Unknown is never Satisfied [ADOPTED]
- **Binds:** all
- **Prevents:** a missing attribute, a missing extractor row or an unparsed price counting as a pass.
- **Rule:** `ConstraintState` has exactly `Satisfied`, `Violated`, `Unknown`. A missing product attribute maps to Unknown. `eligible` means no Violated constraint. The ranker places eligible candidates with Unknown below all-Satisfied candidates. `price_usd` evaluates to Unknown on ESCI (O-05).
- **Why:** D-007; IDEAL_EXPECTATIONS.md §5.
- **Protects:** false eligibility and Unknown detection rates (P-D).

### AD-5 — Join on (product_locale, product_id), US only [ADOPTED]
- **Binds:** E01, and every consumer of CT-02, CT-03, CT-07
- **Prevents:** wrong product text from joining on `product_id` alone; ES or JP rows leaking in.
- **Rule:** every table that keys products carries both `product_locale` and `product_id`. Preprocessing keeps `product_locale == "us"` only.
- **Why:** RESEARCH_FOUNDATION.md §2.3; D-004.
- **Protects:** P-A comparability with the 0.83 baseline.

### AD-6 — Query-grouped splits from one frozen manifest [ADOPTED]
- **Binds:** all
- **Prevents:** query-level leakage, row-level validation carving, two capabilities computing splits differently.
- **Rule:** E01 computes splits once, groups by `query_id` and near-duplicate cluster, and writes CT-04. Every other component reads split membership from CT-04 only. Every run record cites `split_manifest_sha256`.
- **Why:** TRAINING_PLAN.md §1.2.
- **Protects:** validity of every validation and test number; SR-T1.

### AD-7 — Frozen-test access guard
- **Binds:** E02, E03, E04, E05, E06
- **Prevents:** a checkpoint, threshold or K chosen on test; the challenge set leaking into training.
- **Rule:** only `evaluation/` may load labels for `test_official`, `test_unseen_product` or the frozen challenge set. The loader requires an explicit frozen-evaluation flag and a frozen config hash, and it logs each opening to the run record. Trainers, the negative miner, the calibrator and the router call a split loader that raises on any frozen split.
- **Why:** BUILD_PLAN.md S2 ("the sampler never reads validation/test labels") and S6 ("open the official test once").
- **Protects:** every reported test number; SR-T2 … SR-T6.

### AD-8 — Every tuned value is chosen on validation [ADOPTED]
- **Binds:** E02, E03, E04, E05, E06
- **Prevents:** test-tuned thresholds inflating results.
- **Rule:** BM25 k1 and b, RRF k, rerank K, λ₁, λ₂, w_S (O-04), imbalance option, distillation α and T, calibration temperature, cascade threshold and violation policy (O-07) come from validation runs. The run record names the validation metric behind each choice.
- **Why:** TRAINING_PLAN.md, BENCHMARK_PLAN.md §4, BUILD_PLAN.md S5.
- **Protects:** SR-T6; P-B, P-D, P-F validity.

### AD-9 — Manifest compatibility check at startup [ADOPTED]
- **Binds:** E02, E03, E06, E07
- **Prevents:** a model and an index built by different encoders or catalogs returning other products' text.
- **Rule:** `SearchPipeline` compares CT-09 and CT-10 fields (model revision, dim, normalization, distance, serialization version, catalog hash, ID map hash) at startup. IF any encoder–index field differs, THEN the pipeline refuses the dense index and starts in `lexical_only`. IF the student's `serialization_version` differs from the serving serializer, THEN the pipeline refuses the student and serves `no_rerank`. IF only the teacher differs, THEN the pipeline disables cascade escalation and serves the student order. IF a manifest has an unknown `schema_version`, THEN the reader stops with an error.
- **Why:** ARCHITECTURE.md §5–§6.
- **Protects:** correctness of every served result; demo gate.

### AD-10 — Exact vector search before HNSW [ADOPTED]
- **Binds:** E02, E03, E06
- **Prevents:** approximate-search error being mistaken for model error.
- **Rule:** the default vector index is FAISS flat inner product on L2-normalized float32 vectors (cosine). An HNSW index ships only with a measured approximate-index recall against exact top-K on the same embeddings.
- **Why:** BENCHMARK_PLAN.md §3.1 and §5.1.
- **Protects:** Recall@K validity; latency comparisons.

### AD-11 — No generative LLM online; template explanations [ADOPTED]
- **Binds:** E07
- **Prevents:** RAG or chatbot behaviour, unbounded latency, ungrounded explanations.
- **Rule:** the online path runs only the extractor, retrievers, rerankers, router and evaluator. Explanation text is a template filled from CT-08 states. B-LLM runs offline on a fixed subset, after owner approval of its cost.
- **Why:** D-005; IDEAL_EXPECTATIONS.md §4.
- **Protects:** positioning; p95 latency target.

### AD-12 — No shared code or artifacts with TensorServe [ADOPTED]
- **Binds:** all
- **Prevents:** a dependency on another project project's code, data, models or gates.
- **Rule:** `pyproject.toml` declares no path or git dependency on TensorServe. Quantization and ONNX stay model-selection experiments inside this repo.
- **Why:** D-006.
- **Protects:** project independence.

### AD-13 — Run record file is canonical; MLflow is a local mirror
- **Binds:** all offline capabilities
- **Prevents:** provenance living only in a tracker database; tracker choice leaking into trainer code.
- **Rule:** every command writes CT-11 to `experiments/<run_id>/`. A thin tracking adapter mirrors params and metrics to local MLflow (`mlruns/`, git-ignored). Trainers call the adapter, never the MLflow API directly.
- **Why:** O-09 recommends local MLflow but is still open; the adapter keeps a later switch cheap.
- **Protects:** reproducibility rule (TRAINING_PLAN.md §9).

### AD-14 — One serialization function, versioned
- **Binds:** E01, E02, E03, E04, E05, E06, E07
- **Prevents:** training–serving skew, where the indexer or API formats product text differently from training.
- **Rule:** CT-05 is the only product-text formatter. It keeps numbers, units, model numbers and negations. Its `serialization_version` is written to CT-09, CT-10 and CT-17 and checked under AD-9.
- **Why:** ARCHITECTURE.md §2; title-only vs full-text ablation needs a recorded variant.
- **Protects:** constraint signal; P-A comparability.

### AD-15 — Bounded requests and per-stage deadlines
- **Binds:** E04, E06, E07
- **Prevents:** unbounded tail latency; oversized queries; undefined behaviour when a stage is slow.
- **Rule:** CT-15 bounds query length, `top_k` and `rerank_k`. `SearchPipeline` gives the reranker and the teacher a deadline from config. IF the teacher misses its deadline, THEN the pipeline returns the student order with `teacher_timeout`.
- **Why:** ARCHITECTURE.md §4–§6; IDEAL_EXPECTATIONS.md §6 nonfunctional.
- **Protects:** p95 < 200 ms target.

### AD-16 — Every reported number has provenance and a protocol
- **Binds:** all
- **Prevents:** numbers without a run, cross-protocol comparisons, invented results.
- **Rule:** a report row exists only with a CT-11 run record, CT-12 per-query outputs and a CT-13 protocol label. The report builder rejects a comparison across two protocols. Comparisons use paired bootstrap CIs over queries.
- **Why:** BENCHMARK_PLAN.md §1, §6, §9; workspace evidence rules.
- **Protects:** SR-T1 … SR-T6 evidence; MEASURED labels.

### AD-17 — Config files are the only home for tunable values
- **Binds:** all
- **Prevents:** hidden defaults in code that make two runs differ silently.
- **Rule:** tunable values live in `configs/*.yaml` (`data`, `retrieval`, `reranker`, `attributes`, `distillation`, `evaluation`, plus `serving` and `cascade` `[ASSUMPTION]`). Each command snapshots the resolved config and stores its SHA-256 (canonical JSON, sorted keys) in CT-11.
- **Why:** ARCHITECTURE.md §7 configs; reproducibility.
- **Protects:** reproduction from stored data and config (S1 exit gate).

### AD-18 — Documentation under `docs/`, code and run folders at the root [ADOPTED]
- **Binds:** all
- **Prevents:** documents spreading across the repository root as the project scales and deploys.
- **Rule:** all written documentation lives under `docs/`: run and technical reports in `docs/reports/`, model and data cards in `docs/cards/`, environment snapshots in `docs/environment/`. The repository root holds no documentation beyond `README.md` and `AGENTS.md`. Code, config and run folders may sit at the root: `src/`, `configs/`, `tests/`, `api/`, `frontend/`, `data/`, `experiments/`, `benchmarks/`, `pyproject.toml`, `uv.lock`, and the git-ignored `models/`, `checkpoints/`, `indexes/`. Machine outputs stay in `experiments/` and `benchmarks/`.
- **Why:** D-009 as clarified by D-012 (resolves SC-3, SC-11).
- **Protects:** D-009, D-012.

### AD-19 — Deterministic seeds and tie-breaking
- **Binds:** all
- **Prevents:** irreproducible splits, fusion order or rankings.
- **Rule:** one seeding utility sets Python, NumPy and PyTorch seeds from the config seed. Fusion deduplicates by (`product_locale`, `product_id`). Every sort breaks ties by product key ascending.
- **Why:** BUILD_PLAN.md S1 ("re-running reproduces split hashes") and S3 ("fusion deduplicates IDs deterministically").
- **Protects:** S1 exit gate; reproducibility tolerance gate.

### AD-20 — Violation policy is a config enum with an excluded list
- **Binds:** E02, E05, E07
- **Prevents:** the API, the demo and the P-D evaluation applying different filter or demote rules.
- **Rule:** `violation_policy` ∈ {`filter`, `demote`} lives in config. The default is `filter`, and the response carries the excluded candidates when asked (O-07 recommendation). The evaluation records which policy it used.
- **Why:** O-07 is chosen on validation; the seam must support both outcomes.
- **Protects:** Suitable@K and false eligibility comparability.

### AD-21 — GPU-optional code, CPU-first verification, checkpoint and resume on RunPod
- **Binds:** E01, E02, E03, E04, E05, E06
- **Prevents:** code that only runs on one GPU type; tests that cannot run on the owner's CPU machine; a lost pod run; a pod or volume left billing; a leaked key.
- **Rule:** device, precision and batch size come from config. Every trainer runs its smoke test on CPU with a tiny randomly initialized model and no network. GPU training from S2 runs on a RunPod pod (D-011, D-013). Trainers checkpoint every N steps and at each epoch end to `/workspace`, and resume from the last checkpoint after a pod failure. After each run, the operator pulls checkpoints and the run record back to `experiments/<run_id>/`, terminates the pod and deletes any network volume. The RunPod key comes only from the env var `RUNPOD_API_KEY` in the git-ignored `.env`; no code, log, config or document holds it. S0–S1, CPU-sized pilots, evaluation and every latency benchmark run on local CPU.
- **Why:** no GPU is visible in WSL; D-011 and D-013 make RunPod the default for training; BUILD_PLAN.md §3.1 guardrails.
- **Protects:** compute plan and spend caps (O-13, O-14); smoke → pilot → full ladder (TRAINING_PLAN.md §8.1); AD-22 (no latency on a training pod).

### AD-22 — Latency is measured on the documented serving machine with per-stage timers
- **Binds:** E06, E07
- **Prevents:** latency claims from unstated hardware, or numbers that mix cold and warm runs.
- **Rule:** `SearchPipeline` times each stage with one timer utility (CT-18), present from the E02 skeleton on. P-F numbers come from the E06 `benchmarks/` harness replaying a fixed query trace on the stated serving hardware, warm and cold reported separately. No latency figure comes from a RunPod training pod.
- **Why:** BENCHMARK_PLAN.md §5.5; the CPU-only serving story relies on students and the cascade.
- **Protects:** p95 latency target; SR-T5, SR-T6.

## Consistency conventions

| Concern | Convention |
|---|---|
| Python package and modules | `src/substituterank/<layer>/`, snake_case modules, one CLI entry per offline command `[ASSUMPTION: `python -m substituterank.<layer>.<command> --config ...`]` |
| Product key | (`product_locale`, `product_id`); `product_id` is the ESCI string (an ASIN) |
| Query key | ESCI `query_id`; `example_id` for a judged pair |
| ESCI labels | single letters E / S / C / I in that order wherever a label order is needed |
| Constraint states | `Satisfied` / `Violated` / `Unknown` in code; lowercase strings on the wire |
| Baseline and protocol IDs | B0 … B8, B-A0, B6-rules, B-LLM; P-A … P-F, verbatim in configs, run records and reports |
| Hashes | SHA-256, lowercase hex; config hash over canonical JSON with sorted keys |
| Dates and times | ISO 8601 in UTC |
| Run IDs | `YYYYMMDD-HHMMSS-<capability>-<name>-s<seed>` `[ASSUMPTION]` |
| Units | canonical W, m, GB (decimal), L, V, USD; conversions only in `constraints/` |
| Embeddings | float32, L2-normalized, cosine via inner product |
| File formats | Parquet for tables, JSON for manifests and records, JSONL for per-query outputs and traces, YAML for configs |
| Schema versions | integer `schema_version` in every persisted contract; unknown version → stop with an error |
| API errors | `{"error": {"code", "message", "request_id"}}` (CT-15) |
| Logging | structured JSON lines with `run_id` (offline) or `request_id` (online); no product text in error logs beyond IDs |
| Evidence labels | TARGET_ONLY, IMPLEMENTED_UNVERIFIED, MEASURED, VERIFIED, DEFERRED |
| Commits | per [AGENTS.md](../../../../AGENTS.md): one line, `<type>(<scope>): <summary>`, owner approval required |
| Documentation | English; D2 sources plus Mermaid previews in Markdown; SVG linked after a successful render |

## Stack

**Versions-to-pin policy.** No versions were verified on the web for this spine (no network on this run). S0 pins every package in `uv.lock` after checking current releases, and wheel availability for local CPU and for the CUDA build on the RunPod image (D-013). Each run record copies the resolved versions (CT-11). A version change is a recorded decision that re-runs the affected baselines. Locally confirmed on 2026-12-21: Python 3.13.13, uv 0.9.11, Node.js 24.13.0; PyTorch is not installed.

| Name | Version |
|---|---|
| Python | pin in S0; 3.12 is the lean (from memory: widest ML wheel support) `[ASSUMPTION]`; 3.13.13 is installed locally |
| uv + `pyproject.toml` (src layout) | uv 0.9.11 confirmed locally; lockfile `uv.lock` |
| PyTorch | pin in S0 (CPU build locally; CUDA build on RunPod pods) |
| Hugging Face Transformers | pin in S0 |
| Sentence Transformers | pin in S2 (hard-negative mining and distillation APIs, RESEARCH_FOUNDATION.md §7) |
| FAISS (`faiss-cpu`) | pin in S1 |
| BM25: `bm25s` or Pyserini | pick and pin in S1; lean `bm25s` (from memory: Pyserini needs a Java runtime) |
| Polars, PyArrow, Pandas | pin in S1 |
| MLflow (local) | pin in S1 (O-09) |
| Optuna | pin when first used (S3) |
| ONNX Runtime | pin in S5 |
| FastAPI + Pydantic v2 + Uvicorn | pin in S6 |
| React (+ Vite, TypeScript) | pin in S6 (O-08); Node.js 24.13.0 confirmed locally `[ASSUMPTION: Vite and TypeScript]` |
| Pytest (+ pytest-socket, Hypothesis, httpx) | pin in S1 `[ASSUMPTION: plugins]` |
| Ruff | pin in S1 `[ASSUMPTION]` |
| RunPod (GPU rental, not a package) | pod image and GPU type recorded per run in CT-11; key from `RUNPOD_API_KEY` in `.env` only (D-011, O-13) |
| Model checkpoints | `BAAI/bge-small-en-v1.5`, `microsoft/deberta-v3-base` / `-small`, `cross-encoder/ms-marco-MiniLM-L-12-v2`: exact revision SHA pinned in config at first download, licenses checked in S0 |

## Structural seed and operations

**Repository layout** (ARCHITECTURE.md §7; D-009 as clarified by D-012, AD-18):

```
devseek/                      # SubstituteRank; rename pending (O-01)
├── README.md  AGENTS.md  .gitignore  .env (git-ignored: RUNPOD_API_KEY)  pyproject.toml  uv.lock
├── _bmad/                    # BMAD config (D-010)
├── configs/                  # data, retrieval, reranker, attributes, distillation, evaluation, serving, cascade
├── data/
│   ├── raw/                  # git-ignored ESCI / MAVE downloads + CT-01
│   ├── processed/            # git-ignored CT-02, CT-03, CT-04, CT-07
│   └── challenge_sets/       # tracked CT-16 + guidelines
├── src/substituterank/       # data_processing, constraints, models, training, retrieval, ranking, evaluation, inference
├── experiments/<run_id>/     # CT-11 run records, CT-12 per-query outputs, CT-13 metrics
├── benchmarks/               # latency harness, query traces, CT-18 raw traces
├── tests/                    # see Test architecture
├── api/                      # FastAPI app (CT-15)
├── frontend/                 # minimal React demo (O-08)
├── models/  checkpoints/  indexes/   # git-ignored artifacts with CT-09 / CT-10 manifests
└── docs/                     # plans/, diagrams/, bmad/, archive/, reports/ (run + technical reports), cards/ (model + data cards), environment/ (environment snapshots)
```

**Environments.**

| Environment | Where | Runs |
|---|---|---|
| dev | owner's WSL2 machine (16 logical CPUs, 19 GB RAM, no visible GPU) | unit, fixture, smoke tests; S0–S1 (B0, B1, B-A0 if it fits); evaluator; rule extractor; CPU-sized pilots; all evaluation |
| train | RunPod pod from S2 (D-011, D-013), right-sized per BUILD_PLAN.md §3.1 (16–24 GB for BGE-small and MiniLM; 24 GB for DeBERTa-v3-base) | GPU pilots and full runs; ESCI US subset and configs uploaded per run; checkpoints and run records pulled back to `experiments/<run_id>/`; pod terminated and volume deleted after each run |
| serve | the documented serving machine, the local CPU machine (D-013: every latency benchmark runs on local CPU) | API, demo, P-F benchmarks |

**Deployment.** Local only. Public deployment needs separate owner authorization (BUILD_PLAN.md S6). The S6 reproducibility gate runs from a clean environment created with `uv sync` and the README.

**Operational envelope.**
- **Backups.** Raw data is re-downloadable and verified by CT-01 hashes. Processed data, artifacts and indexes rebuild from raw data plus configs. The challenge set (CT-16) is the only hand-made data; git is its backup once the owner commits it. Pod runs copy checkpoints and run records back before the pod is terminated.
- **Cost envelope.** RunPod GPU training is authorized (D-011) within a per-run and a project cap set by the owner (O-14). Each pod run needs a pre-estimate: steps × seconds/step ÷ 3600 × hourly price + setup overhead; a run without one is not launched. CT-11 records GPU type, hours and price. Nothing is rented during planning. B-LLM scoring and any other paid service still need explicit owner approval.
- **Storage budget.** S0 computes it: embeddings ≈ catalog size × 384 × 4 bytes (FP32), plus a pilot run.
- **Pre-ship gates.** Each milestone exits through its BUILD_PLAN.md gate; S6 adds the frozen-test opening, the 12-item completion tracker and the demo gate.

**Core entities (names and relationships only):**

```mermaid
erDiagram
  QUERY ||--o{ JUDGMENT : "has judged"
  PRODUCT ||--o{ JUDGMENT : "is judged in"
  SPLIT ||--o{ QUERY : "contains"
  QUERY ||--o| QUERY_CONSTRAINT_SET : "parses to"
  QUERY_CONSTRAINT_SET ||--o{ CONSTRAINT : "holds"
  PRODUCT ||--o{ PRODUCT_ATTRIBUTE : "has"
  CONSTRAINT ||--o{ CONSTRAINT_EVALUATION : "is checked in"
  PRODUCT ||--o{ CONSTRAINT_EVALUATION : "is checked in"
  CHALLENGE_ITEM ||--o{ CONSTRAINT_EVALUATION : "holds gold"
  RUN ||--o{ MODEL_ARTIFACT : "produces"
  MODEL_ARTIFACT ||--o{ INDEX : "encodes"
  RUN ||--o{ METRICS_REPORT : "produces"
  SPLIT ||--o{ RUN : "is cited by"
```

## Failure and degradation paths

ARCHITECTURE.md §6 rows as contract behaviour of `SearchPipeline` (CT-14) and the API (CT-15). Each row is tested (see [Test architecture](#test-architecture)). The epic that builds and tests each row is in the CT-14 stage table of the [contracts companion](arch-spine-substituterank-contracts.md#ct-14--inference-pipeline-interface) and in [crosswalk §4](../spine-prd-crosswalk.md#4-failure-paths--invariants-and-epics).

| ID | Condition | Required behaviour | `degraded` code | Recorded as |
|---|---|---|---|---|
| FP-1 | The teacher misses its deadline in the cascade | IF the teacher deadline passes, THEN the pipeline returns the student order. | `teacher_timeout` | fallback count, tail latency |
| FP-2 | Student or reranker unavailable | IF no reranker loads or the rerank deadline passes, THEN the pipeline returns the fused retrieval order with constraint evaluation. | `no_rerank` | fallback count |
| FP-3 | Query extractor fails or finds nothing | IF extraction fails or returns nothing, THEN the pipeline ranks without constraints and reports `parse_status` `failed` or `empty`. | `query_unparsed` `[ASSUMPTION: code name]` | extractor failure rate |
| FP-4 | Product attribute missing | IF a product lacks the attribute, THEN the evaluator sets that constraint to Unknown. | none (not a degradation) | Unknown rate per attribute |
| FP-5 | Dense index incompatible or missing | IF the AD-9 check fails, THEN the pipeline refuses the dense branch and serves BM25 only. | `lexical_only` | startup error log |
| FP-6 | BM25 branch fails, dense works | IF the BM25 branch fails, THEN the pipeline serves the dense branch only. | `dense_only` `[ASSUMPTION: not in ARCHITECTURE.md §6]` | startup or request error log |
| FP-7 | Both retrieval branches fail | IF both branches fail, THEN the API returns error `retrieval_unavailable`; evaluation counts the query as failed. | n/a (error) | error rate |
| FP-8 | Oversized or empty query, out-of-range K | IF the request breaks CT-15 bounds, THEN the API returns a validation error without running the pipeline. | n/a (error) | request error count |

## Telemetry and provenance

No external telemetry service is used. Everything is local files.

- **Per-stage timings.** `SearchPipeline` records `extract`, `retrieve_bm25`, `retrieve_dense`, `fuse`, `rerank_student`, `rerank_teacher`, `verify`, `rank_and_explain` and `total` for every request (CT-18). The API returns them when `debug_timings` is true. The benchmark harness writes them to trace files.
- **Counters per run and per trace.** Degraded count by code, teacher-routed fraction, extractor failure rate, Unknown rate per attribute, violation and excluded counts.
- **Resource figures for P-F.** Peak RSS (and VRAM where present), model size on disk, index size and build time, cold-start time.
- **Run provenance.** CT-11 for every offline command. The API's `/health` and each response carry the loaded artifact and index IDs, so a served result traces back to its runs.
- **Evidence flow.** After each milestone, measured rows go to the workspace evidence register with command, config, seed, dataset revision, split hash, hardware, raw log path and date (BUILD_PLAN.md §5).

## Test architecture

**Pyramid.** Most tests are fast, deterministic and CPU-only. Few tests need real data, a GPU or the serving machine.

| Layer | Directory | Marker | What it proves (examples from the sources) | Runs |
|---|---|---|---|---|
| Unit | `tests/unit/` | `unit` | metrics vs hand calculations (nDCG with official gains, Recall@K, MRR, MAP, Suitable@K, Macro-F1); evaluator operators, unit conversions (1 TB = 1,000 GB, 6.6 ft → 2.01 m) and the Unknown path; serialization keeps "100W", "2m", "not", "without", "no", "A2337", "6.6 ft"; HTML normalization; RRF fusion dedupe and tie-break; manifest compatibility check; paired bootstrap on known inputs | CI (CPU) |
| Data invariants (fixture) | `tests/data/` | `data` | join on (locale, product_id) catches missing products; conflicting labels counted; non-US rows dropped; no query or near-duplicate cluster in two splits; unseen-product IDs absent from training pairs; split hash reproducible on rerun | CI (CPU) |
| Data invariants (real ESCI) | `tests/data/` | `data` + `needs_data` | the same invariants on the real US tables; CT-01 hashes match; counts recorded in the S0 note | manual, local, after download approval |
| Fixture end-to-end metrics | `tests/fixtures/` (data) + `tests/unit/`, `tests/integration/` | `fixture` | a tiny ESCI-shaped fixture: three queries covering perfect order, reversed, ties, empty and duplicates (BUILD_PLAN.md S1), with hand-computed expected nDCG and recall stored beside it; a few products with numbers, units and negations | CI (CPU) |
| Training smoke | `tests/training/` | `smoke` | on a tiny random-init model and a fixture tokenizer: loss decreases on a tiny batch; known positives are masked out of the in-batch denominator; the sampler never reads validation or test labels; masked constraint loss ignores unlabelled rows; checkpoint save → reload gives identical outputs; resume from checkpoint works | CI (CPU) |
| Integration | `tests/integration/` | `integration` | `SearchPipeline` end to end on the fixture with tiny artifacts; every failure path FP-1 … FP-8 produces its `degraded` code or error; the reranker only reorders its input pool; a mismatched index manifest starts `lexical_only` | CI (CPU) |
| API contract | `tests/api/` | `api` | `/search` and `/health` request and response shapes match CT-15; bounds return 422; both-branches-down returns the error envelope; OpenAPI schema snapshot | CI (CPU) |
| Evaluation gates | `tests/gates/` | `gate` | the frozen-test guard raises when a trainer, miner, calibrator or router asks for a frozen split (AD-7); the report builder rejects cross-protocol comparisons (AD-16); a run record without seed or split hash fails validation | CI (CPU) |
| Reproducibility gate | `tests/gates/` | `gate` + `needs_data` + `slow` | rerunning B0 and the split builder from raw files reproduces split hashes exactly and baseline metrics within the tolerance in `configs/evaluation.yaml` (exact for deterministic BM25) | manual, before each milestone exit |
| Real training and evaluation | `experiments/` commands, not pytest | — | pilots, full runs, P-A … P-E | manual, owner-approved |
| GPU checks | `tests/training/` | `gpu` | mixed precision and CUDA paths of the trainers; checkpoint resume after an interrupted run | manual, on a RunPod pod (D-011) |
| Latency benchmark harness | `benchmarks/` (+ `tests/bench/` for the harness's own checks) | `bench` | harness replays a fixed trace and writes CT-18; P-F numbers on the documented serving machine | manual, on the serving machine |

**Markers.** `unit`, `data`, `fixture`, `smoke`, `integration`, `api`, `gate` describe the layer. `needs_data`, `slow`, `gpu`, `bench` describe a cost and are excluded by default. Pytest runs with `--strict-markers`, so an unregistered marker fails the run.

**CI on CPU.** The default selection is `-m "not needs_data and not slow and not gpu and not bench"`. It runs in a few minutes on the owner's CPU machine `[ASSUMPTION: budget set in the E01 arch-epic]`, makes no network calls (enforced by a socket-blocking plugin `[ASSUMPTION]`), downloads no models and reads only `tests/fixtures/`. Hosted CI does not exist yet; until a remote exists, "CI" means this selection run locally before each commit (see [Open questions](#open-questions)).

**Manual only.** `needs_data` (after the ESCI download approval), `slow`, `gpu` (a RunPod pod, inside the run's cost estimate) and `bench` (serving machine). Their results enter run records, never assumptions.

**Fixture rules.** Fixtures are hand-made and tiny, so they can be tracked. They contain no real ESCI rows `[ASSUMPTION: avoids committing dataset rows; AGENTS.md bans committing processed datasets]`. Expected metric values are computed by hand and documented next to the fixture.

## Contract index

Canonical text for each contract lives in the [contracts companion](arch-spine-substituterank-contracts.md). Its code home becomes the listed path when the producer epic builds it. Producer epics follow the [crosswalk §2](../spine-prd-crosswalk.md#2-contract-ownership-by-epic) with SC-1, SC-2 and SC-5 resolved as stated here. Status: **Proposed** means spine-fixed fields agreed here, full schema pending its `arch-epic`.

| ID | Contract | Status | Producer epic | Canonical path |
|---|---|---|---|---|
| CT-01 | Raw data manifest | Proposed | E01 | [companion §CT-01](arch-spine-substituterank-contracts.md#ct-01--raw-data-manifest) → `data/raw/MANIFEST.json` |
| CT-02 | Processed examples table | Proposed | E01 | [companion §CT-02](arch-spine-substituterank-contracts.md#ct-02--processed-examples-table) → `data/processed/examples.parquet` |
| CT-03 | Product catalog table and catalog hash | Proposed | E01 | [companion §CT-03](arch-spine-substituterank-contracts.md#ct-03--product-catalog-table) → `data/processed/products.parquet` |
| CT-04 | Split manifest | Proposed | E01 | [companion §CT-04](arch-spine-substituterank-contracts.md#ct-04--split-manifest) → `data/processed/splits/MANIFEST.json` |
| CT-05 | Product text serialization | Proposed | E01 | [companion §CT-05](arch-spine-substituterank-contracts.md#ct-05--product-text-serialization) → `src/substituterank/data_processing/` |
| CT-06 | Structured query constraints | Proposed | E05 | [companion §CT-06](arch-spine-substituterank-contracts.md#ct-06--structured-query-constraints) → `src/substituterank/constraints/` |
| CT-07 | Product attribute record | Proposed | E05 | [companion §CT-07](arch-spine-substituterank-contracts.md#ct-07--product-attribute-record) → `data/processed/attributes/` |
| CT-08 | Constraint state enum and evaluation result | Proposed | E05 | [companion §CT-08](arch-spine-substituterank-contracts.md#ct-08--constraint-state-and-evaluation-result) → `src/substituterank/constraints/` |
| CT-09 | Model artifact manifest | Proposed | E02 first (B1 encoder); written by every trainer epic | [companion §CT-09](arch-spine-substituterank-contracts.md#ct-09--model-artifact-manifest) |
| CT-10 | Index manifest | Proposed | E02 (BM25 for B0, exact flat index for B1); E03 (fine-tuned index) | [companion §CT-10](arch-spine-substituterank-contracts.md#ct-10--index-manifest) → `indexes/<index_id>/MANIFEST.json` |
| CT-11 | Run record | Proposed | E01 opens the writer; every offline command writes one; E02 gate validates it | [companion §CT-11](arch-spine-substituterank-contracts.md#ct-11--run-record) → `experiments/<run_id>/run.json` |
| CT-12 | Per-query outputs | Proposed | E02 | [companion §CT-12](arch-spine-substituterank-contracts.md#ct-12--per-query-outputs) |
| CT-13 | Metrics report per protocol P-A … P-F | Proposed | E02 (P-A … P-E); E06 (P-F); E07 (report tables) | [companion §CT-13](arch-spine-substituterank-contracts.md#ct-13--metrics-report) |
| CT-14 | Inference pipeline interface | Proposed | E02 skeleton → E03 → E04 → E05 → E06 → E07 (stages per companion) | [companion §CT-14](arch-spine-substituterank-contracts.md#ct-14--inference-pipeline-interface) → `src/substituterank/inference/` |
| CT-15 | `/search` and `/health` API with `degraded` | Proposed | E07 | [companion §CT-15](arch-spine-substituterank-contracts.md#ct-15--search-api) → `api/` |
| CT-16 | Challenge set item and freeze manifest | Proposed | E05 | [companion §CT-16](arch-spine-substituterank-contracts.md#ct-16--challenge-set-item-and-freeze-manifest) → `data/challenge_sets/` |
| CT-17 | Teacher score cache | Proposed | E06 (from the E04 teacher checkpoint) | [companion §CT-17](arch-spine-substituterank-contracts.md#ct-17--teacher-score-cache) |
| CT-18 | Latency trace | Proposed | E06 | [companion §CT-18](arch-spine-substituterank-contracts.md#ct-18--latency-trace) → `benchmarks/traces/` |

## Capability map

Epic and capability IDs are the PRD's ([Epic map](../prd-substituterank/prd-substituterank.md#epic-map), [Capabilities Matrix](../prd-substituterank/prd-substituterank.md#capabilities-matrix)). The spine's earlier provisional CAP-1 … CAP-8 numbering is retired; [crosswalk §1](../spine-prd-crosswalk.md#1-capability-crosswalk) records how it mapped.

| Epic | PRD capabilities | Milestones | Module location | Governing ADs and contracts |
|---|---|---|---|---|
| **E01** Data foundation and splits | CAP-1 | S0, S1 | `data_processing/`, `configs/data.yaml` | AD-5, AD-6, AD-14, AD-17, AD-19; produces CT-01 … CT-05, opens the CT-11 writer |
| **E02** Evaluation harness and baselines | CAP-2, CAP-3 (B0 BM25, B1 exact dense search), CAP-12 (evidence rows) | S1 → S6 (test opened once in S6) | `evaluation/`, `retrieval/` (BM25, exact flat index), `inference/` skeleton, `experiments/` | AD-7, AD-8, AD-9, AD-10, AD-13, AD-16, AD-20; produces CT-09 (B1), CT-10 (B0, B1), CT-12, CT-13 (P-A … P-E), CT-14 skeleton |
| **E03** Neural retrieval with constraint-aware hard negatives | CAP-3 (fine-tuned index, fusion), CAP-4 | S2 | `models/bi_encoder.py`, `training/train_retriever.py`, `training/mine_negatives.py`, `retrieval/` (RRF) | AD-7, AD-8, AD-9, AD-10, AD-21; CT-09, CT-10 (fine-tuned), CT-14 `fuse` stage |
| **E04** Multi-task neural reranking | CAP-5 | S3 (ESCI + rank), S4 (+ constraint head) | `models/cross_encoder.py`, `models/multitask_ranker.py`, `training/train_reranker.py` | AD-3, AD-7, AD-8, AD-15, AD-21; CT-09 (teacher checkpoint), CT-14 rerank stage + FP-2 |
| **E05** Constraint intelligence and challenge set | CAP-6, CAP-7 | S3, S4 | `constraints/`, `models/attribute_extractor.py`, `training/train_attributes.py`, `data/challenge_sets/` | AD-3, AD-4, AD-7, AD-20; produces CT-06, CT-07, CT-08, CT-16; CT-14 `extract`, `verify`, `rank_and_explain` |
| **E06** Efficient inference — distillation, calibration and cascade | CAP-8, CAP-9, CAP-10 | S5 | `training/distill_model.py`, `ranking/` (router), `benchmarks/` | AD-8, AD-10, AD-15, AD-21, AD-22; produces CT-17, CT-18, CT-13 (P-F); CT-14 student + cascade + FP-1 |
| **E07** Serving, demo and research report | CAP-11, CAP-12 | S6 | `api/`, `frontend/`, `docs/reports/`, `docs/cards/` | AD-2, AD-9, AD-11, AD-15, AD-18, AD-20, AD-22; produces CT-15; consumes CT-14 |
| **E08** Stretch extensions | CAP-13 | S7 | decided per item | AD-6 leakage rules apply to every new dataset; no schemas designed here |

## Explicitly deferred decisions

| Deferred decision | Owner | Revisit trigger |
|---|---|---|
| Full column dtypes, conflicting-label rule, near-duplicate method and threshold, catalog-hash recipe | E01 `arch-epic` | S1 start |
| BM25 library (`bm25s` vs Pyserini) and tokenizer | E02 `arch-epic` (B0, SC-1) | S1 start |
| Multi-positive loss vs one row per positive; w_S value; asymmetric encoders or BGE query prefix | E03 `arch-epic` | S2 start; O-04 answered |
| Shared vs separate extractor backbone; final attribute schema; operator set beyond `>=`, `<`, `=` | E05 `arch-epic` | S4 start |
| Price handling (drop, synthetic, external metadata) | owner, O-05 | S3 |
| Use of MAVE | owner, O-06 | S4, after rule-extractor F1 |
| Filter vs demote default | E05 on validation, measured by E02, O-07 | S3 |
| Calibration method details, uncertainty signal, learned router | E06 `arch-epic` (learned router placement is SC-9, John) | S5 start |
| Precision and backend (FP16, INT8, ONNX), HNSW parameters, embedding compression | E06 `arch-epic` | S5, after exact-search baselines |
| Request deadlines, query length N, error status codes, frontend framework detail | E07 `arch-epic`; owner for O-08 | S6 start |
| Reproducibility tolerance values for neural metrics | E02 `arch-epic` | first S2 rerun |
| RunPod pod image, GPU type per run, checkpoint interval N | E03 `arch-epic` (first GPU run), within O-13 and O-14 | before S2 |
| Everything in E08 | owner, per stretch item | after S6 |

## Open questions

- **SC-10 — Experiment C sequencing:** experiment C (B3, E03, S2) mines verified constraint violations with the evaluator and drops Unknown-state candidates, but the rule extractor and evaluator (E05) arrive at S3, after E03. The owner decides, with John and Winston. No option is chosen here. Needed before S2.
- **Hosted CI:** no remote exists (O-01, O-12). Decide whether a hosted CPU CI runs the default selection after the first push. Owner: owner. Needed before the first commit.
- **Tracking of `experiments/`:** which small run files (run.json, metrics.json, per-query JSONL) get committed, given AGENTS.md bans processed datasets. Owner: owner. Needed by S1.
- **Python version:** 3.12 vs the locally installed 3.13.13, decided by wheel availability for PyTorch and FAISS on local CPU and on the RunPod CUDA image. Owner: S0 check.
- **Open owner decisions that block epics:** O-01 (rename, first commit), O-03 (tier and calendar, S1), O-04 (positive policy, S2), O-08 (frontend, S6), O-09 (tracker, S1), O-10 (second annotator, S4), O-13 (RunPod account and key, first GPU run), O-14 (per-run and project GPU spend caps, first GPU run).

## Assumptions

Inferences made on this headless run, not confirmed by the owner. Each also appears inline as `[ASSUMPTION: ...]`.

- `degraded` is a list, and the codes `dense_only` and `query_unparsed` are added to the three codes in ARCHITECTURE.md §6.
- Product text stays only in CT-03 and is joined by key, not copied into CT-02.
- Run ID format, CLI entry form, extra config files `serving.yaml` and `cascade.yaml`, and wire casing of constraint states.
- API bounds (query length 256, error status codes) and Pydantic v2 models shared by `api/` and `inference/`.
- Test tooling (pytest-socket, Hypothesis, httpx), Ruff, Vite and TypeScript, Python 3.12.
- Test fixtures contain no real ESCI rows.
