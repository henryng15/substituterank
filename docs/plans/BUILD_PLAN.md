# SubstituteRank · Build plan (S0–S7)

**NEW · P1 · Every milestone is planned; none has started.** This covers Part VII of the brief, with a feasibility milestone (S0) added in front. When the owner says to start, read the README, this plan and [DECISIONS.md](../DECISIONS.md), agree on the next milestone's objective and acceptance tests, then build **that milestone alone**. Downloads and training runs each need the owner's go-ahead.

## 1. Timeline

The brief estimates **6–8 weeks** for a serious flagship build, depending on available time and GPU resources:

| Weeks (brief) | Work | Milestone here |
|---|---|---|
| — | Feasibility, licenses, compute | **S0** (new; about 2–4 days) |
| W1 | Dataset and baselines | **S1** |
| W2–3 | Bi-encoder + hard negatives | **S2** |
| W3–4 | Cross-encoder and ranking | **S3** |
| W4–5 | Attribute and constraint ML | **S4** |
| W5–6 | Distillation and adaptive inference | **S5** |
| W6–7 | Benchmark and ablation studies | **S6** (first half) |
| W7–8 | Deployment and research report | **S6** (second half) |
| after | Stretch | **S7** |

**Realism note.** Six to eight weeks assumes near full-time work and a GPU on hand. With coursework, and no GPU visible in WSL, plan the **Core tier (S0–S3) for the first 6–8 weeks** and the Full tier (S4–S6) after it. The weeks are an ordering, not a promise. They get re-estimated after the S1 step-time measurements.

## 2. Milestones

| Milestone and dependency | Work | Acceptance tests and exit gate |
|---|---|---|
| **S0 · Feasibility**, requires the owner's start | Inspect hardware (including any Windows-host GPU passthrough to WSL), disk and Python env. Decide compute (O-02). Check and record licenses: ESCI (Apache-2.0), BGE, DeBERTa-v3, MiniLM, MAVE / Amazon Review Data terms, WDC-PAVE, TREC data. Download ESCI only after approval. Record hashes, US counts, label distribution, `source` values. Confirm the discrepancies noted in [RESEARCH_FOUNDATION.md](../RESEARCH_FOUNDATION.md), §2.2. Fix the latency budget for the serving hardware. | A written S0 note with measured counts and hashes. Storage and time budget for embeddings (≈ catalog size × 384 × 4 bytes for FP32) and for a pilot run. Every open decision blocking S1 resolved. **Exit:** the owner approves the S1 scope. |
| **S1 · Dataset and baselines** (Phase 1), requires S0 | Reproducible preprocessing (TRAINING_PLAN §1). US locale for the MVP. Query-grouped validation, unseen-product split, leakage tests. BM25 (B0) and pretrained BGE exact search (B1). Evaluator for P-A/P-B/P-C metrics. Reproduce the Amazon Task 1 baseline approach (B-A0) under P-A, if compute allows. First benchmark. | Metrics match hand calculations on a 3-query fixture (perfect order, reversed, ties, empty, duplicates). Re-running from raw files reproduces the split hashes and baseline numbers. Leakage tests pass. **Exit:** baseline results reproduce from stored data and config. |
| **S2 · Neural retrieval** (Phase 2), requires S1 | Fine-tune the BGE bi-encoder with contrastive learning and positive masking (O-04 policy). Experiments A/B/C. Mine hard negatives for 1–3 rounds. Compare recall and ranking. Build the product embedding index and manifest. | A unit test shows known positives are masked out of the in-batch denominator. The sampler never reads validation/test labels. Smoke → pilot → full ladder followed. Seconds/step recorded. **Exit:** a measurable improvement over B1, **or** an error analysis that explains why there is none. |
| **S3 · Deep neural reranking** (Phase 3), requires S2 | Train the DeBERTa-v3-base cross-encoder: ESCI head, then ranking objective, with the Σ wₖ pₖ baseline. Imbalance experiments. Tune hyperparameters on validation. Rule-based query/product attribute extractor + deterministic evaluator (**B6-rules**). First human-reviewed challenge slice (about 200 items). | The reranker only reorders its input pool. Fusion deduplicates IDs deterministically. Reranker timeout → retrieval order + `degraded` flag (tested). Evaluator unit tests cover every operator, unit conversion and the Unknown path. **Exit:** the reranker improves top results vs retrieval-only, and B6-rules lowers the violation rate on the challenge slice. **Core tier complete.** |
| **S4 · Constraint intelligence** (Phase 4), requires S3 | Final attribute schema. Fine-tune the neural attribute extractor (query + product). Build the constraint training set (weak labels + counterfactuals). Train the constraint head (masked loss). Multi-task ablations (single vs multi). Expand the challenge set to 500–1,000 reviewed items and freeze it. | The neural extractor beats the rule extractor on held-out span F1, or the reason is documented. Challenge set frozen with a hash and guidelines. Agreement measured if a second annotator exists. **Exit:** a measured drop in violations / false eligibility vs the unconstrained system (B4). |
| **S5 · Efficient ML** (Phase 5), requires S4 | Distill the teacher into a MiniLM cross-encoder student (KL soft labels and/or MSE/MarginMSE). Distill into the bi-encoder (MarginMSE). Compare precisions and inference backends on the actual hardware. Calibrate confidence. Implement the adaptive cascade. | Teacher scores precomputed and hashed. Calibration measured on validation only. Cascade threshold chosen on validation. **Exit:** at least one quality–latency configuration beats teacher-only inference on the project criteria ([BENCHMARK_PLAN.md](BENCHMARK_PLAN.md), §8). |
| **S6 · Final research and deployment** (Phase 6), requires S5 | Open the official test and the unseen-product test **once**, with the configuration frozen. Full held-out evaluation. Ablation and sensitivity studies. Benchmark tables and Pareto plot. FastAPI inference API. Minimal product demo. Technical research report, model card, data card. Reproducible training instructions. | From a clean environment, the README turns a query into ranked substitutes with constraint states. A failure case and a degraded path are reproducible. Tests pass. Every reported number links to raw outputs. **Exit:** the 12-item completion tracker ([IDEAL_EXPECTATIONS.md](IDEAL_EXPECTATIONS.md), §8) is done, with any gaps recorded. Public deployment needs separate authorization. |
| **S7 · Stretch**, optional after S6 | Pick by demonstrated need: domain-adaptive MLM (Stage 1), product→product on TREC, MAVE at scale, WDC-PAVE normalization study, B-LLM comparison, learned router, HNSW at larger scale, ONNX INT8. | Each stretch item gets its own question, baseline and ablation, plus an overlap/leakage check for every new dataset. |

## 3. Compute plan

Measured on December 21, 2026: **WSL2 with 16 logical CPUs, 19 GB RAM, about 827 GB free disk, and no GPU visible (`nvidia-smi` not found).** The Windows host may still have a GPU that is not passed through. S0 checks this.

| Option | Fits | Cost | Needs |
|---|---|---|---|
| **A. Local CPU only** | BM25, B1, the evaluator, the rule extractor, small bi-encoder pilots, MiniLM inference and latency benchmarks | Free | Nothing |
| **B. Local GPU via WSL passthrough**, if the host has an NVIDIA GPU | Everything up to DeBERTa-v3-base with gradient accumulation (VRAM-dependent) | Free | Driver/CUDA setup in WSL |
| **C. Free cloud notebooks** (e.g. Colab / Kaggle T4-class, about 16 GB VRAM) | Pilots and the main training runs, within session and weekly limits | Free | Data upload; per-session checkpointing |
| **D. Paid GPU** | Full-scale runs, multiple seeds | Paid: **requires explicit approval** | Budget decision |

**Owner decision (D-011 + D-013, 2026-12-21): RunPod (option D) is the default for GPU training from S2 on.** Local CPU (A) covers S0–S1, CPU-sized pilots, evaluation and all latency benchmarks. Options B and C are no longer planned. Each pod run needs O-13 and O-14 answered and a cost estimate (§3.1). **Latency is always benchmarked on the stated serving hardware**, which will probably be this CPU machine. That is why the student and the cascade matter.

### 3.1 RunPod guardrails (D-011)

1. **Credential:** read only from the env var `RUNPOD_API_KEY` in this repo's git-ignored `.env`. Never commit it, log it or paste it into docs. The account is confirmed first (O-13).
2. **Estimate before renting:** measure seconds/step on the pilot. Expected cost = steps × s/step ÷ 3600 × hourly price + setup overhead. Stay under the per-run and project caps (O-14). A run without an estimate is not launched.
3. **Right-size the GPU:** BGE-small and MiniLM fit a 16–24 GB card. DeBERTa-v3-base at 256–512 tokens fits 24 GB with mixed precision and gradient accumulation. An A100/H100 only if a measured run shows a 24 GB card cannot do the job.
4. **Data on the pod:** ESCI parquet (US subset) and configs are uploaded per run; checkpoints and run records are written to `/workspace` (persistent) and pulled back to `experiments/<run-id>/` before shutdown.
5. **Checkpoint often** (every N steps and at each epoch end) so a pod that dies resumes instead of restarting.
6. **Shut down fully:** **Terminate** the pod (Stop still bills), then **delete** any network volume (volumes are not deleted with the pod). Write the run's cost (GPU type, hours, price) into the run record.
7. **Latency is never measured on the training pod.** It is measured on the documented serving machine (P-F).

## 4. Demo gate (S6)

Start the demo from the frozen artifacts:

1. A constrained query, e.g. "USB-C cable at least 100W 2m braided": show B0/B1 results next to the final system, with constraint states per result.
2. A negation query, e.g. "phone case without ring": show the violation being caught.
3. A query whose key attribute is missing from the product text: show **Unknown**, not "satisfied".
4. Force a teacher timeout: show the degraded result.
5. Reproduce one row of the report from its command.

## 5. Checklist after each milestone

1. Update the README status, diagrams, limitations and [CLAIMS.md](../CLAIMS.md).
2. Add rows to the [workspace evidence register](../../../EVIDENCE_LOG.md), recording only measurements from real runs: command, config, seed, dataset revision and split hash, hardware, raw log path, date.
3. Keep negative results.
4. Record every scope change and its reason in [DECISIONS.md](../DECISIONS.md).
5. Commit only with the owner's approval ([AGENTS.md](../../AGENTS.md)).
