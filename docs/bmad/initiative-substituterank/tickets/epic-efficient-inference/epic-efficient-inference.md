---
type: epic
title: "Efficient inference — distillation, calibration and cascade"
parent: initiative-substituterank
covers: ["CAP-8", "CAP-9", "CAP-10", "E06"]
okrs: ["OKR-8", "OKR-9", "OKR-10"]
invariants: ["INV-2", "INV-3", "INV-10", "INV-16", "INV-17", "INV-18", "INV-19", "INV-21", "INV-22", "INV-23", "INV-24"]
sources: ["docs/bmad/initiative-substituterank/initiative-substituterank.md", "docs/bmad/initiative-substituterank/prd-substituterank/prd-substituterank.md", "docs/plans/TRAINING_PLAN.md", "docs/plans/BENCHMARK_PLAN.md", "docs/plans/BUILD_PLAN.md", "docs/ARCHITECTURE.md", "docs/RESEARCH_FOUNDATION.md", "docs/DECISIONS.md"]
companions: ["docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md", "docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md", "docs/bmad/initiative-substituterank/spine-prd-crosswalk.md"]
after: ["epic-multi-task-neural-reranking", "epic-constraint-intelligence-and-challenge-set"]
refined: true
risk: high
---

# Efficient inference — distillation, calibration and cascade

## Description

This epic delivers students and a calibrated student–teacher cascade that keep quality inside the p95 budget on the documented serving hardware. It is E06 of the [initiative](../../initiative-substituterank.md), adopted verbatim from the [PRD Epic Map](../../prd-substituterank/prd-substituterank.md); it advances in S5, S6 (final efficiency tables) (Full). Refined on 2026-12-21 from the PRD Epic Map detail, the architecture spine v1.1.0 and its contracts (CT-14, CT-17, CT-18), and the settled plans; the three stories are in [tickets/tickets.toml](tickets/tickets.toml).

## Outcome

Distilled students and a calibrated student–teacher cascade keep ranking quality inside the p95 budget L on the documented serving hardware, and the nDCG@10-vs-p95 Pareto plot marks one configuration that beats teacher-only inference on the project criteria.

## OKRs

| ID | Measure | Baseline | Passable | Good | Excellent | How Measured | Owning Stories |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **OKR-8 — End-to-end latency** | p50/p95/p99 latency (ms, client-observed, warm; cold start separate), per-stage breakdown, QPS at stated concurrency, peak RSS/VRAM | Not measured. Working budget L = 200 ms p95, TARGET_ONLY (OQ-3) | L fixed for the documented serving hardware in S0/S1 and recorded with the hardware | Chosen configuration meets p95 ≤ L on the documented hardware (the source target is "test the p95 < 200 ms target") | ONNX/INT8 or HNSW adds a point to the Pareto frontier with its quality delta | P-F, fixed query trace; L in S0/S1; traces in S5, S6 | S1 (harness, K sweep, HNSW, embedding size, teacher-only point), S3 (Pareto, chosen configuration, S6 final table) |
| **OKR-9 — Distillation retention** | Student nDCG@10 ÷ teacher nDCG@10; speed-up on the same hardware | Not measured | — (Full tier only) | MiniLM student keeps "most of the teacher's nDCG@10" and is "much faster than the teacher" on the same hardware; both thresholds TARGET_ONLY (OQ-2, SR-T5) | Bi-encoder MarginMSE student and FP16/INT8/reduced-dimension variants each placed on the frontier | P-A + P-F; S5, S6 | S2 |
| **OKR-10 — Adaptive cascade** | nDCG@10 vs p95 of B8; fraction routed to teacher; mean/p95/p99; wrong-route cost; ECE before/after | Not measured | — (Full tier only) | S5 exit: at least one configuration beats teacher-only inference on the project criteria; temperature scaling lowers ECE on validation (SR-T6) | A learned router, built only if thresholds fall short, beats the threshold router | P-A + P-F, risk–coverage curve; S5, S6 | S3 |

Counter-metrics that bind this epic (PRD, verbatim):

- **Approximate-index recall** (HNSW vs exact top-K) keeps **OKR-8** honest when ANN buys speed.
- **Fraction routed, p99 latency and wrong-route cost** keep **OKR-10** honest: a cascade that always calls the teacher matches teacher quality at teacher cost.

Bands are proposals the owner has not reviewed (PRD A-1, OQ-9); every value is TARGET_ONLY until a real run is recorded (D-002).

## Invariants

This epic inherits every INV-1 … INV-24 from the parent. These bind it most directly (PRD, verbatim):

- **INV-2 — Validation-only selection:** The training and evaluation pipeline shall make every hyperparameter, checkpoint, K, threshold, λ, temperature and filter-vs-demote choice on the validation split.
- **INV-3 — Test opened once:** The owner shall open the official test and the unseen-product test once, in S6, with the configuration frozen.
- **INV-10 — Challenge set never trains:** The training pipeline shall exclude every human-reviewed challenge-set test item from every training set.
- **INV-16 — Manifest match:** IF the model/index manifest does not match the loaded model, THEN the inference pipeline shall refuse the dense index and serve with `degraded=lexical_only`.
- **INV-17 — Reranker reorders only:** The reranker shall return a permutation of its input candidate pool.
- **INV-18 — Teacher timeout:** IF the teacher misses its deadline in the cascade, THEN the cascade shall return the student order with `degraded=teacher_timeout`.
- **INV-19 — Reranker unavailable:** IF the student or reranker is unavailable, THEN the inference pipeline shall return the fused retrieval order with constraint evaluation and `degraded=no_rerank`.
- **INV-21 — No online LLM:** The online pipeline shall contain no generative LLM (D-005).
- **INV-22 — Protocol-labelled numbers:** Each reported number shall name its protocol, split manifest hash, command, config, seed, hardware and raw per-query output path.
- **INV-23 — TensorServe independence:** SubstituteRank shall share no code, data, model or gate with TensorServe (D-006).
- **INV-24 — Owner-gated actions:** IF a download, training run, paid compute, commit, push or public deployment lacks the owner's explicit approval, THEN the agent shall not start the action.

## Requirements

Derived from the PRD E06 saved detail, BENCHMARK_PLAN.md §3–§5, TRAINING_PLAN.md §7–§9, BUILD_PLAN.md §2–§3.1 and the spine (AD-2, AD-7 … AD-10, AD-15, AD-21, AD-22; CT-09, CT-10, CT-14, CT-17, CT-18; FP-1, FP-2). Mechanics marked `Assumption:` in Notes stand until the E06 arch-epic confirms them.

P-F latency harness and retrieval-side variants (CAP-10, part of CAP-8):

- **E06-REQ-01 — Seeded validation trace:** WHEN the owner builds a seeded query trace, the trace builder shall write validation query IDs in seeded order with the file SHA-256.
- **E06-REQ-02 — Frozen query in trace:** IF a trace holds a frozen-split query ID, THEN the latency harness shall stop before the first request and name that query ID.
- **E06-REQ-03 — Replay in file order:** WHEN the owner replays a trace, the latency harness shall send every trace query through `SearchPipeline` (CT-14) in trace-file order.
- **E06-REQ-04 — Pipeline-only path:** The latency harness shall import only the `inference/` package from `src/substituterank/` (AD-2).
- **E06-REQ-05 — CT-18 row per request:** WHEN a replayed request finishes, the latency harness shall append one CT-18 row with every spine-fixed field to the run's `trace.jsonl`.
- **E06-REQ-06 — Absent stage:** IF a pipeline stage did not run for a request, THEN the latency harness shall omit that stage key from `stage_ms`.
- **E06-REQ-07 (OKR-8) — Warm percentiles:** WHEN a replay finishes, the P-F report shall give p50, p95 and p99 total latency over warm requests, excluding the configured warm-up requests.
- **E06-REQ-08 (OKR-8) — Cold start apart:** WHEN a pipeline is constructed for a replay, the latency harness shall tag its first request `phase=cold` and report it apart from warm figures.
- **E06-REQ-09 (OKR-8) — Per-stage breakdown:** WHEN a replay finishes, the P-F report shall give p50, p95 and p99 for each `stage_ms` key present in the trace.
- **E06-REQ-10 (OKR-8) — Throughput and resources:** WHEN a replay finishes, the P-F report shall record QPS at stated concurrency, peak RSS, model MB, index size and index build time.
- **E06-REQ-11 — Serving machine only:** IF the harness runs on a RunPod pod or on hardware unlike the S0 serving-machine record, THEN the harness shall write no P-F number.
- **E06-REQ-12 — Labelled P-F numbers:** The P-F report shall name protocol P-F, split manifest hash, command, config hash, seed, hardware, trace hash and raw trace path.
- **E06-REQ-13 (OKR-8) — Rerank budget sweep:** WHEN the owner runs the candidate-budget experiment, the latency harness shall measure rerank K 10, 20, 50 and 100 with all other factors held constant.
- **E06-REQ-14 — Rerank K outside the set:** IF a configured rerank K is outside {10, 20, 50, 100}, THEN the latency harness shall reject the config before the first request.
- **E06-REQ-15 (OKR-8) — HNSW recall measured:** WHEN the owner builds an HNSW index, the index builder shall record approximate-index recall against exact top-K on the same embeddings in CT-10.
- **E06-REQ-16 — HNSW without recall:** IF an HNSW index manifest lacks a measured approximate-index recall, THEN the pipeline shall refuse that index and serve `degraded=lexical_only`.
- **E06-REQ-17 (OKR-8) — Embedding-size table:** WHEN the owner runs the embedding-size experiment, the report shall give validation Recall@100, nDCG@10, index size and p95 per configured dimension.
- **E06-REQ-18 — Dimension mismatch:** IF a reduced-dimension index is loaded with an encoder of another `embedding_dim`, THEN the pipeline shall serve with `degraded=lexical_only`.
- **E06-REQ-19 (OKR-8) — Teacher-only reference:** WHEN the trace replays on the teacher-only configuration, the P-F report shall record its validation nDCG@10 and p95 as the reference point.
- **E06-REQ-20 — Serving-machine run:** WHEN the owner runs the `bench` selection on the serving machine, the latency harness shall write CT-18 and CT-11 records under one `run_id`.

Distillation, precision and backends (CAP-8):

- **E06-REQ-21 — Teacher score cache:** WHEN the owner builds the teacher score cache, the cache builder shall write CT-17 rows from the frozen E04 teacher checkpoint with the file SHA-256.
- **E06-REQ-22 — Training rows only:** IF a cache row is outside the training split or is a challenge-set item, THEN the cache builder shall stop naming the query ID.
- **E06-REQ-23 — Cache mismatch:** IF the cache SHA-256, teacher artifact ID or serialization version differs from the distillation config, THEN the distillation trainer shall refuse the cache.
- **E06-REQ-24 — Unknown cache schema:** IF a CT-17 cache has an unknown `schema_version`, THEN the cache reader shall stop with an error.
- **E06-REQ-25 — KD objective:** WHERE the KD objective is configured, the distillation trainer shall minimize (1 − α)·CE(y, p_S) + α·T²·KL(p_T ‖ p_S) on the ESCI head.
- **E06-REQ-26 — MSE objective:** WHERE the MSE objective is configured, the distillation trainer shall minimize the mean squared error between student logits and cached teacher logits.
- **E06-REQ-27 — MarginMSE objective:** WHERE the MarginMSE objective is configured, the distillation trainer shall minimize the mean of [(s_S⁺ − s_S⁻) − (s_T⁺ − s_T⁻)]² over training triplets.
- **E06-REQ-28 — MiniLM student (B7):** WHEN the owner runs cross-encoder distillation, the trainer shall start from the pinned MiniLM-L-12 checkpoint and write a `student_ce` CT-09 manifest.
- **E06-REQ-29 — Bi-encoder student:** WHEN the owner runs bi-encoder distillation, the trainer shall start from the B3 checkpoint with MarginMSE and write a `student_bi` CT-09 manifest.
- **E06-REQ-30 — Student index:** WHEN the owner encodes the catalog with the bi-encoder student, the index builder shall write a new index with its own CT-10 manifest.
- **E06-REQ-31 — Validation choices:** The distillation trainer shall choose α, T, objective and checkpoint on validation and name the validation metric in the run record.
- **E06-REQ-32 — Frozen split in distillation:** IF the cache builder or the distillation trainer requests a frozen split, THEN the split loader shall raise before reading labels.
- **E06-REQ-33 — CPU smoke:** The distillation trainer shall run each objective on CPU with a tiny random-init model and fixture rows without network access.
- **E06-REQ-34 — Resume:** IF a distillation run stops before its last step, THEN the trainer shall resume from the last saved checkpoint.
- **E06-REQ-35 — Pod launch gate:** IF a RunPod distillation run lacks owner approval or a cost pre-estimate within the O-14 caps, THEN the agent shall not launch the pod.
- **E06-REQ-36 — Pod cost record:** WHEN a RunPod distillation run ends, the run record shall hold GPU type, pod hours, price, cost, pre-estimate, `pod_terminated` and `volume_deleted`.
- **E06-REQ-37 (OKR-9) — Retention:** WHEN a student is evaluated, the P-A validation report shall record student nDCG@10 ÷ teacher nDCG@10 with a paired-bootstrap 95% CI.
- **E06-REQ-38 (OKR-9) — Speed-up:** WHEN a student and the teacher replay one trace on one machine, the P-F report shall record teacher p95 ÷ student p95.
- **E06-REQ-39 — Speed-up across hardware:** IF the student and teacher traces name different hardware records, THEN the P-F report shall refuse the speed-up.
- **E06-REQ-40 (OKR-9) — Unset thresholds:** IF the OQ-2 retention or speed-up threshold is absent from config, THEN the report shall mark that verdict `threshold_unset`.
- **E06-REQ-41 (OKR-9) — Precision and backend table:** WHEN the owner runs the precision experiment, the latency harness shall measure each configured precision and backend pair on fixed student weights.
- **E06-REQ-42 — Unsupported pair:** IF the serving hardware does not support a precision and backend pair, THEN the table shall record that pair `unsupported` with its reason.
- **E06-REQ-43 (OKR-9) — Variant quality delta:** WHEN a precision or backend variant is measured, the report shall record its validation nDCG@10 delta against the FP32 PyTorch student.
- **E06-REQ-44 — ONNX parity:** IF an exported ONNX student's logits differ from its PyTorch logits beyond the configured tolerance, THEN the exporter shall fail the export.
- **E06-REQ-45 — No TensorServe dependency:** The distillation, quantization and ONNX code shall declare no dependency on TensorServe code, data or models.

Calibration, adaptive cascade and the Pareto frontier (CAP-9, CAP-10):

- **E06-REQ-46 — Temperature fit:** WHEN the owner calibrates a model, the calibrator shall fit one temperature on validation ESCI logits by minimizing negative log-likelihood.
- **E06-REQ-47 — Frozen split in calibration:** IF the calibrator or the threshold selector requests a frozen split, THEN the split loader shall raise before reading labels.
- **E06-REQ-48 (OKR-10) — ECE before and after:** WHEN calibration finishes, the calibration report shall record validation ECE before and after scaling for the student and the teacher.
- **E06-REQ-49 — Reliability data:** WHEN calibration finishes, the calibration report shall write reliability-diagram data with per-bin mean confidence, accuracy and count.
- **E06-REQ-50 (OKR-10) — Calibration negative kept:** IF temperature scaling does not lower validation ECE, THEN the calibration report shall record the outcome as `negative`.
- **E06-REQ-51 — Calibrator manifest:** WHEN a temperature is chosen, the calibrator shall write a `calibrator` CT-09 manifest that holds the temperature.
- **E06-REQ-52 — Uncertainty signals:** WHEN the student reranks a query, the router shall compute ESCI-head entropy, top-1/top-2 margin and student-versus-retrieval-order disagreement.
- **E06-REQ-53 — Route to teacher:** WHEN the configured uncertainty signal is past its threshold, the router shall send the query to the teacher.
- **E06-REQ-54 — Confident path:** WHEN the configured uncertainty signal is not past its threshold, the cascade shall return the calibrated student order.
- **E06-REQ-55 — Budget L required:** IF the latency budget L is absent from the config, THEN the threshold selector shall stop and name OQ-3.
- **E06-REQ-56 — Threshold on validation:** The threshold selector shall choose the signal and threshold with the highest validation nDCG@10 among those with p95 ≤ L.
- **E06-REQ-57 — No threshold meets L:** IF no signal and threshold give p95 ≤ L, THEN the threshold selector shall record `no_config_meets_L` and choose no threshold.
- **E06-REQ-58 — Teacher timeout (FP-1):** IF the teacher misses its deadline, THEN the cascade shall return the student order with `degraded=teacher_timeout`.
- **E06-REQ-59 — Student unavailable (FP-2):** IF the student is unavailable or its serialization version differs, THEN the pipeline shall return the fused order with constraint evaluation and `degraded=no_rerank`.
- **E06-REQ-60 — Teacher manifest mismatch:** IF only the teacher manifest differs, THEN the pipeline shall disable teacher escalation and record that in the startup health state.
- **E06-REQ-61 — Permutation only:** The student reranker and the cascade shall return a permutation of their input candidate pool.
- **E06-REQ-62 (OKR-10) — Cascade report:** WHEN the cascade is evaluated, the cascade report shall record nDCG@10, teacher-routed fraction, mean, p95 and p99 latency and wrong-route cost per threshold.
- **E06-REQ-63 (OKR-10) — Risk–coverage curve:** WHEN thresholds are swept, the cascade report shall plot validation nDCG@10 against the fraction of queries the student answers.
- **E06-REQ-64 (OKR-10) — Threshold shortfall:** IF the threshold router misses the OKR-10 Good target on validation, THEN the cascade report shall record the shortfall for the learned-router decision.
- **E06-REQ-65 — Learned router gate:** The cascade shall use a learned router only after a recorded threshold-router shortfall.
- **E06-REQ-66 (OKR-8) — Pareto frontier:** WHEN all configurations are measured, the Pareto report shall plot validation nDCG@10 against p95 and mark the non-dominated points.
- **E06-REQ-67 (OKR-8) — Chosen configuration:** The Pareto report shall mark as chosen the configuration with the highest validation nDCG@10 among those with p95 ≤ L.
- **E06-REQ-68 (OKR-10) — S5 exit verdict:** WHEN the Pareto report is built, the report shall state whether the chosen configuration beats teacher-only inference, with each criterion's value.
- **E06-REQ-69 — Frozen configuration:** WHEN the owner freezes the chosen configuration, the selector shall write a cascade config with artifact IDs, threshold, temperature, rerank K and its SHA-256.
- **E06-REQ-70 (OKR-8) — Final efficiency table:** WHEN the frozen configuration reaches S6, the latency harness shall replay the trace on it and write the final P-F efficiency table.
- **E06-REQ-71 — No generative LLM:** The cascade path shall load no generative LLM.
- **E06-REQ-72 — Milestone evidence:** WHEN S5 exits, the owner shall add measured rows with command, config, seed, split hash, hardware and raw path to the evidence register.

## Story Coverage Matrix

| Story | Chunky Vertical Slice | Requirements Covered | Binding Invariants | OKRs Moved |
| --- | --- | --- | --- | --- |
| **S1** (id 1) | The owner builds a seeded validation trace, replays it through `SearchPipeline` on the serving machine and reads warm/cold, per-stage and resource figures for teacher-only, the rerank-K sweep, HNSW vs exact and reduced embedding sizes | E06-REQ-01 … E06-REQ-20 | INV-2, INV-3, INV-16, INV-22 | OKR-8 |
| **S2** (id 2) | The owner caches hashed teacher scores, distills the MiniLM and bi-encoder students (RunPod under §3.1), and reads retention, speed-up and the precision/backend table | E06-REQ-21 … E06-REQ-45 | INV-2, INV-3, INV-10, INV-22, INV-23, INV-24 | OKR-9 |
| **S3** (id 3) | The owner calibrates on validation, runs the threshold cascade with its failure paths, and picks the chosen configuration on the Pareto frontier for S6 | E06-REQ-46 … E06-REQ-72 | INV-2, INV-3, INV-17, INV-18, INV-19, INV-21, INV-22 | OKR-8, OKR-10 |

## Done when

- Exit gate (PRD Epic Map, verbatim): S5 — "Teacher scores precomputed and hashed. Calibration measured on validation only. Cascade threshold chosen on validation. **Exit:** at least one quality–latency configuration beats teacher-only inference on the project criteria ([BENCHMARK_PLAN.md](../../../../plans/BENCHMARK_PLAN.md), §8)."
- Check when done (PRD Epic Map): the Pareto plot shows one configuration that beats teacher-only inference on the project criteria (E06-REQ-66 … E06-REQ-68), and the owner confirms the verdict.
- The OKR-8, OKR-9, OKR-10 bands named in the OKRs table for this epic's tier are read on validation (INV-2), with paired-bootstrap 95% CIs over queries, and any shortfall is recorded with its error analysis.
- The default CPU test selection (`-m "not needs_data and not slow and not gpu and not bench"`) passes, including this epic's `unit`, `smoke`, `integration` (forced teacher timeout returns the student order with `teacher_timeout`) and `gate` tests; the manual `bench` replay on the serving machine and the `gpu` distillation checks on a RunPod pod each have a run record.
- Every number this epic reports names its protocol, split manifest hash, command, config, seed, hardware and raw per-query output path (INV-22), and the after-milestone checklist (BUILD_PLAN.md §5) has run: README, diagrams, limitations, evidence rows, negative results kept.

## Boundaries

- Non-goal: a learned router unless the threshold router falls short (Source conflict SC-9 with epic-stretch-extensions).
- Non-goal: serving infrastructure; quantization and ONNX here are model-selection experiments (INV-23).
- Non-goal: HNSW at larger scale and ONNX INT8 beyond the S5 precision table (epic-stretch-extensions).
- Non-goal: assuming any backend speed; it is measured ("18× faster" in the sbert docs is their setup only).
- Touch point: `SearchPipeline` (CT-14) that the latency harness must call (AD-2) — owner unresolved (Source conflict SC-2).
- Touch point: the B3 bi-encoder that the MarginMSE student starts from, and the BM25, dense and RRF fusion stages that the P-F trace times — owner: epic-neural-retrieval-hard-negatives.
- Touch point: RunPod paid GPU for distillation runs under the BUILD_PLAN.md §3.1 guardrails (D-011); latency is never measured on the training pod, only on the documented serving machine (P-F); owner: epic-neural-retrieval-hard-negatives opens the first GPU run.

## Epic Map detail

Copied verbatim from the PRD Epic Map so this epic stands alone for refinement.

- **Milestones / tier / after:** S5 (final efficiency tables in S6) · Full · after: E04, E05; uses the latency budget L that E01 fixes in S0.
- **Owns / moves:** CAP-8, CAP-9, CAP-10 · OKR-8, OKR-9, OKR-10 · tracker items 8, 9 · SR-T5, SR-T6.
- **Outputs:** precomputed, hashed teacher scores; MiniLM cross-encoder student (B7); bi-encoder student via MarginMSE; precision and backend table (FP32/FP16/INT8, PyTorch/ONNX/OpenVINO where hardware allows); embedding-size table; temperature-scaled calibration with ECE before/after and reliability diagrams; threshold router (B8); risk–coverage curve; P-F latency harness and raw traces in `benchmarks/`; nDCG@10 vs p95 Pareto plot with the chosen configuration marked.

Saved for this epic:

- L_KD = (1 − α)·L_CE(y, p_S) + α·T²·KL(p_T ‖ p_S); T and α tuned on validation. L_margin = [(s_S⁺ − s_S⁻) − (s_T⁺ − s_T⁻)]² (MarginMSE, Hofstätter et al., arXiv:2010.02666); Sentence Transformers MSELoss and MarginMSELoss. The sbert doc's "18× faster" is their setup only.
- Research objective: maximize nDCG@10(θ, k) subject to P95Latency(θ, k) ≤ L; L fixed once serving hardware is (S0/S1); working value 200 ms TARGET_ONLY.
- Experiments: rerank top 10/20/50/100; teacher vs students; FP32 vs FP16 vs INT8 where hardware supports it; 384-dim vs reduced (Matryoshka-style truncation or PCA); exact vs HNSW; rerank-all vs cascade. Hold the listed factors constant per experiment.
- Uncertainty signals: entropy over the ESCI head, top-1/top-2 margin, student vs retrieval-order disagreement; learned router only if thresholds fall short.
- Latency: p50/p95/p99, warm, cold start separate, per-stage (extract, retrieve, fuse, rerank, verify), QPS at stated concurrency, peak RSS/VRAM, model size MB, index size and build time. Backend speed is measured, never assumed.
- Serving hardware is probably this CPU machine; that is why the student and cascade matter.
- Related work: TFKD solution (Hsu) for distillation on this task.
- Distillation vs cascade trade-off: a student lowers latency on every query; a cascade keeps teacher quality on hard queries with a variable tail latency.

Architecture anchors (spine and contracts; the crosswalk translates the spine's provisional capability ids):

- Spine capability: spine CAP-5 (efficient inference).
- Architecture decisions: AD-2, AD-8, AD-9, AD-10, AD-15, AD-22.
- Contracts: CT-09 (roles `student_ce`, `student_bi`, `calibrator`, `router`; `precision`, `backend`), CT-17 teacher score cache (hashed; training-split rows only), CT-18 latency trace.
- Failure paths: FP-1 `teacher_timeout` (teacher misses its deadline → student order).

## References

- parent — docs/bmad/initiative-substituterank/initiative-substituterank.md, sections Capabilities, Invariants, Notes
- prd — docs/bmad/initiative-substituterank/prd-substituterank/prd-substituterank.md, section Epic map › E06: Efficient inference — distillation, calibration and cascade
- prd — docs/bmad/initiative-substituterank/prd-substituterank/prd-substituterank.md, sections OKRs, Invariants, Shared nouns and seams, Journeys, Deferred decisions and risks
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, sections Invariants and decisions, Failure and degradation paths, Telemetry and provenance, Test architecture, Contract index, Explicitly deferred decisions
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, sections CT-09, CT-10, CT-13, CT-14, CT-17, CT-18
- crosswalk — docs/bmad/initiative-substituterank/spine-prd-crosswalk.md, rows for E06
- plan — docs/plans/TRAINING_PLAN.md, sections 7 Stage 6: knowledge distillation, 8.1 Scale-up ladder, 9 Required record
- plan — docs/plans/BENCHMARK_PLAN.md, sections 3 Quality–latency optimization, 4 Adaptive reranking, 5.5 Latency and efficiency, 6 Statistical evaluation, 8 Experimental success criteria
- plan — docs/plans/BUILD_PLAN.md, sections 2 Milestones (S5), 3 Compute plan, 3.1 RunPod guardrails, 5 Checklist after each milestone
- architecture — docs/ARCHITECTURE.md, sections 1 Components, 4 Online request path and budgets, 6 Failure and degradation paths
- research — docs/RESEARCH_FOUNDATION.md, sections 2.7 KDD Cup 2022 solutions (TFKD), 7 Tools and checkpoints
- decisions — docs/DECISIONS.md, D-002, D-005, D-006, D-011, D-013, O-13, O-14

## Notes

- Waits on epic-multi-task-neural-reranking because: S5 "requires S4"; students distill the finished teacher.
- Waits on epic-constraint-intelligence-and-challenge-set because: S5 "requires S4"; the frozen challenge set and the evaluator verify every configuration.
- Waits on epic-data-foundation-and-splits because: the optimization constraint P95Latency ≤ L uses the L fixed in S0, and the P-F harness checks the S0 serving-machine record; story 1 pins 1.1 (the S0 note holds the measured hardware and L).
- Waits on epic-neural-retrieval-hard-negatives because: the bi-encoder student starts from B3, and the first RunPod run procedure (O-13, O-14) opens there; satisfied through epic-multi-task-neural-reranking, which waits on it.
- Waits on epic-evaluation-harness-and-baselines because: the P-A evaluator, paired bootstrap, CT-12/CT-13 writers, the frozen-split guard (AD-7) and the `SearchPipeline` skeleton with its stage timer come from there; E02 runs until S6, so no whole-epic gate is possible.
- Open question: OQ-2 — Thresholds for "most of the teacher's nDCG@10" and "much faster"; owner, after S1. Non-blocking: E06-REQ-40 reports `threshold_unset` until they are set.
- Open question: OQ-3 — Latency budget L for the actual serving hardware; owner, S0/S1. Non-blocking: E06-REQ-55 stops the threshold selector while L is unset.
- Open question: OQ-7 — The sources point at this epic as the least certain (CPU-only serving, unproven compute); owner, before S2.
- Open question: OQ-1 — Scope cut candidate: cascade after the student (keep B7, defer B8); owner, with O-03. Story 3 is the unit this cut would defer.
- Open question: Calibration method details, uncertainty signal, learned router, precision and backend, HNSW parameters and embedding compression (spine deferred decisions); this epic's arch-epic at S5 start (Winston, fresh chat).
- Open question: Does "beats teacher-only inference on the project criteria" mean the Assumption below? Owner, before the S5 verdict (E06-REQ-68).
- Open question: Does the student carry Head 2 constraint probabilities? The PRD glossary says "same interface as the teacher"; CT-17 caches only ESCI `logits[]` and `rank_score`. Winston, E06 arch-epic. Non-blocking: the evaluator owns `state` (AD-3).
- Open question: Which event the per-result calibrated `confidence` (CT-15) measures: top ESCI class, p(E) + p(S), or eligibility. Winston with E07, before S6. Non-blocking: E06 calibrates the ESCI head and reports top-label ECE.
- Open question: Which `degraded` code, if any, a response carries when teacher escalation is disabled at startup (AD-9); CT-15 has a closed set. Winston, E06 arch-epic.
- Open question: Cross-epic edges — the initiative `tickets.toml` declares E06 after E04, E05 and E01 only, so pins on E02 and E03 entries are refused as undeclared. Story 1 needs 2.2 (`SearchPipeline` skeleton, stage timer) and 3.5 (fused pool); both are reached through 4.3. Story 2 needs 3.4 (B3 checkpoint for the bi-encoder student), which no declared edge reaches. Coordinator: add E02 and E03 edges to E06 at initiative level, then pin 6.1 on 2.2 and 3.5 and 6.2 on 3.4.
- Source conflict: E03 3.5 waits on the whole of epic-evaluation-harness-and-baselines, and E02 2.4 needs E06's frozen systems (E02 Notes). If 2.4 ever pins E06, the chain E06 → 4.3 → 4.1 → 3.5 → E02 → 2.4 → E06 is a cycle. Coordinator: repoint 3.5 to 2.2 in E03.
- Source conflict: SC-2, SC-5, SC-8 (the PRD OKR-1 table lists E06, the Epic Map entry does not), SC-9 — see the initiative Notes.
- Source conflict: The crosswalk §2 rows for CT-14 ("unresolved") and CT-17 ("E04 (spine) or E06 (PRD outputs)") predate spine and contracts v1.1.0, which stage CT-14 by epic and give CT-17 to E06. Owner: Sofia, at the next initiative update.
- Assumption: "Beats teacher-only inference on the project criteria" (BENCHMARK_PLAN.md §8) means: the chosen configuration has p95 ≤ L, its p95 is below the teacher-only p95 on the same trace and hardware, and its retention is at least the OQ-2 threshold, all on validation.
- Assumption: The query trace is drawn from validation queries, because the configuration choice reads it (INV-2, AD-7).
- Assumption: Percentiles use linear interpolation (NumPy default); MB = bytes ÷ 1,000,000 (decimal, as GB); a RunPod pod is detected by the `RUNPOD_POD_ID` environment variable plus the S0 hardware-record comparison.
- Assumption: ECE is top-label ECE with equal-width bins (count in config); disagreement is the normalized Kendall distance between student and retrieval orders; query entropy is the mean pair entropy over the student's top 10.
- Assumption: Wrong-route cost = mean missed gain max(0, teacher − student nDCG@10) over student-answered queries, plus the fraction of routed queries where the teacher is not better.
- Assumption: Error codes `training_pod`, `hardware_mismatch`, `no_config_meets_L`, `threshold_unset` and `unsupported` are working names until the E06 arch-epic fixes them.
- Decision: 2026-12-21 — Scope, name, covers, okrs and after adopted verbatim from the PRD Epic Map; epic left `refined: false` with no Requirements (slice.md, Initiative into epics).
- Decision: 2026-12-21 — PRD judgment gate: no prd-epic. The PRD E06 saved detail, BENCHMARK_PLAN.md §3–§5, TRAINING_PLAN.md §7 and spine CT-14/CT-17/CT-18 settle behaviour and failure paths; the open items are owner thresholds (OQ-2, OQ-3) that the requirements read from config. Stakes are internal (PRD A-5).
- Decision: 2026-12-21 — SC-5 settled by the sources: contracts v1.1.0 CT-17 names E06 as producer from the frozen E04 teacher checkpoint, matching the PRD output list; E06-REQ-21 adopts it.
- Decision: 2026-12-21 — SC-2 settled for this epic by the sources: spine v1.1.0 AD-2 and the CT-14 stage table give E02 the skeleton and E06 the student, calibration, router and teacher-escalation stages plus FP-1; the touch-point line above is stale.
- Decision: 2026-12-21 — SC-9 settled by PRD v1.5.0: E06 builds a learned router only after the threshold router falls short (E06-REQ-64, E06-REQ-65); otherwise E08 may try one.
- Decision: 2026-12-21 — Sliced into three journeys in one ordered lane (my cut; no prd-epic slice map exists): 1 latency harness and teacher-only map first, because CPU latency against L is the riskiest path (OQ-7); 2 students; 3 calibrated cascade and Pareto choice. Declined: a separate compression story (folded into stories 1 and 2 where its inputs live) and a standalone harness-setup story (folded into story 1).
- Decision: 2026-12-21 (revised on resume) — Stories are written as Refined Story files left `refined: false` with `plan_checkpoint = true`: the owner has not approved them (ticket.md), and O-13, O-14 and OQ-3 are open. No run, download or pod starts without the owner (INV-24).
- Decision: 2026-12-21 — Exact pins: 6.1 after 1.1 (S0 hardware record, L) and 4.3; 6.2 after 6.1, 4.3 and 5.3 (frozen challenge set for INV-10); 6.3 after 6.2 and 5.1 (constraint evaluation on the `no_rerank` path). No entry waits on 2.4, 7.1 or 7.2, which wait on E06.
- Decision: 2026-12-21 — The teacher score cache (CT-17) waits on 4.3, not 4.2. CT-17 reads the *frozen* E04 teacher checkpoint, and the initiative edge names "the teacher checkpoint (B4/B5)"; E04 picks between B4 and B5 on validation only after 4.3 (INV-2). The teacher-only reference point in story 1 uses the same teacher, so it also waits on 4.3.
- Decision: 2026-12-21 — Commit step skipped: the owner has not approved commits (AGENTS.md, O-12, INV-24).
- Parked: A learned router build — enters as a new story only after E06-REQ-64 records a shortfall (BENCHMARK_PLAN.md §4).
