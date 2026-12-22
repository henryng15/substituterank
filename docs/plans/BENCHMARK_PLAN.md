# SubstituteRank · Evaluation, latency and research methodology

**Planned benchmark · No measurements yet.** This covers Parts V and VI of the brief. Training one model and reporting one accuracy number would not make SubstituteRank convincing. Every improvement is measured in isolation, on fixed splits, with uncertainty estimates.

## 1. Evaluation protocols

Each reported number names its protocol. Numbers from different protocols are never compared directly.

| ID | Protocol | Candidate set | Labels | Comparable to |
|---|---|---|---|---|
| **P-A** | Task 1 reranking (official) | The judged products of each query (US, reduced version, `split=test`) | ESCI gains 1.0 / 0.1 / 0.01 / 0 | Amazon baseline nDCG 0.83. The 0.9043 leaderboard score is reference only (multilingual, private test). |
| **P-B** | Full-catalog retrieval | Every US product in the catalog | ESCI judgments; **unjudged = unknown** | Internal comparisons only. Recall is a **lower bound**. A pooled audit of about 50 queries (top-10 unjudged results labelled by the owner) estimates the size of the bias. |
| **P-C** | Classification (Tasks 2 and 3) | Judged pairs, US, large version, `split=test` | E/S/C/I and S-vs-not-S | Amazon baselines Macro/Micro F1 0.23/0.62 and 0.44/0.76 |
| **P-D** | Constraint challenge set | Challenge items and their candidate products | Human-reviewed constraint states | Internal: our own contribution |
| **P-E** | Unseen-product generalization | Test queries whose products never appear in training | ESCI judgments | Internal |
| **P-F** | Latency and efficiency | A fixed query trace replayed on documented hardware | — | Internal; hardware stated for every number |

## 2. Mandatory baselines

| ID | System | What it isolates |
|---|---|---|
| **B0** | BM25 | Traditional search baseline |
| **B1** | Pretrained BGE-small (zero-shot) | The embedding model with no domain training |
| **B2** | Fine-tuned bi-encoder (random/in-batch negatives, experiment A) | Effect of domain fine-tuning |
| **B3** | B2 + hard-negative mining (experiment C; B is the intermediate ablation) | Effect of hard negatives |
| **B4** | B3 + cross-encoder (ESCI head + ranking score) | Effect of reranking |
| **B5** | B4 + multi-task learning (rank + constraint heads) | Effect of joint training |
| **B6** | B5 + deterministic constraint verification | Effect on constraint satisfaction. The Core tier also runs B4 + rule-based verification as "B6-rules". |
| **B7** | Distilled student model(s) | Quality–latency trade-off |
| **B8** | Adaptive student–teacher cascade | Final system |
| B-LLM *(optional)* | A general-purpose LLM scoring a small fixed subset (e.g. 200 queries × their candidates) with the same inputs | Specialist vs generalist under the same data conditions. Cost needs approval. |

Under P-A the published Amazon baseline (fine-tuned MS MARCO MiniLM-L-12, query + title) can be **reproduced** as B-A0. That shows our evaluator agrees with the official 0.83 before we claim anything else.

## 3. Quality–latency optimization (Part V)

Latency is treated as a constraint on **model selection**, not as an infrastructure project. TensorServe stays separate.

Default cascade budget: the bi-encoder retrieves 100 → the cross-encoder reranks 20–50 → the system returns 10. There is a trade-off between candidate recall, reranking quality and execution cost.

**Research objective:**

```
maximize over θ, k:   nDCG@10(θ, k)
subject to:           P95Latency(θ, k) ≤ L
```

θ is the model configuration and k the number of candidates sent to the reranker. L is fixed once the serving hardware is (S0/S1). The working value is 200 ms, TARGET_ONLY.

### 3.1 Optimization experiments

| Optimization | Experiment | Held constant |
|---|---|---|
| Candidate budget | Rerank top 10, 20, 50, 100 | Retriever, reranker, queries, hardware |
| Model distillation | Teacher vs student(s) | Candidates, queries, hardware |
| Model precision | FP32 vs FP16 vs INT8 (only where the hardware supports it) | Model weights, inputs |
| Embedding compression | Full 384-dim vs reduced dims (e.g. Matryoshka-style truncation or PCA) | Retriever checkpoint |
| ANN retrieval | Exact (flat) vs HNSW (FAISS) | Embeddings, distance |
| Selective reranking | Rerank everything vs confidence-based cascade | Student, teacher, threshold chosen on validation |

The output is a **Pareto frontier plot** of nDCG@10 against p95 latency, with one point per configuration and the chosen configuration marked. Backend speed (PyTorch / ONNX / OpenVINO) depends on model, batch size and hardware, so it is measured, not assumed.

## 4. Adaptive reranking (Part V §13)

Not every query needs the large cross-encoder.

```
Query + top candidates → student model + uncertainty estimate
        ├── high confidence → return results
        └── low confidence  → teacher reranking → return results
```

- **Calibrate on validation:** temperature scaling; check the expected calibration error (ECE) before and after.
- **Uncertainty signals:** predictive entropy over the ESCI head, the top-1/top-2 ranking margin, disagreement between student and retrieval order.
- **Selective prediction:** risk–coverage curve, i.e. how quality varies with the fraction of queries sent to the teacher.
- **Learned routing model:** only if simple thresholds fall short of the target.
- Reported: the fraction routed to the teacher, nDCG@10, mean and p95/p99 latency, and the cost of a wrong route.

This is where statistics, deep learning and latency optimization meet.

## 5. Metrics

### 5.1 Retrieval (P-B, P-E)
- Recall@10, @50, @100: labelled relevant (E, plus S per policy) found ÷ labelled relevant, averaged over queries. A lower bound under P-B.
- MRR: reciprocal rank of the first relevant product. Zero if none falls within the cutoff.
- **Approximate-index recall:** overlap of HNSW top-K with exact top-K. This is separate from label-based recall.

### 5.2 Ranking (P-A, P-B)
- nDCG@10, nDCG@20 with the **official ESCI gains** (1.0 / 0.1 / 0.01 / 0) for benchmark comparisons.
- MAP.
- **Substitution-specific metrics:** Substitute Precision@K and Recall@K (S-labelled products), and **Suitable@K**, the share of the top K that is E or S **and** has no Violated hard constraint. Optionally a substitute-weighted nDCG with a higher S gain (e.g. 1.0 / 0.5 / 0.01 / 0), reported **next to**, never instead of, the official gains.

### 5.3 Classification (P-C)
- Macro-F1, Micro-F1, per-class precision and recall, confusion matrix (E/S/C/I).
- Task 3: S-vs-not-S Macro/Micro F1.

### 5.4 Constraint reasoning (P-D)
- Attribute extraction span F1 (query side and product side, per attribute).
- **Constraint violation rate:** the share of top-K results with at least one Violated hard constraint.
- **False eligibility rate:** results shown as eligible that the gold set marks as Violated (the most important safety metric).
- **Unknown detection rate:** the share of gold-Unknown cases the system correctly reports as Unknown rather than guessing.
- Per type: numeric, categorical, negation, compatibility, compound, unit, missing.

### 5.5 Latency and efficiency (P-F)
- p50 / p95 / p99 latency (ms, client-observed, warm; cold start reported separately), with a per-stage breakdown (extract, retrieve, fuse, rerank, verify).
- Queries per second at stated concurrency.
- Peak memory (RSS / VRAM), model size on disk (MB), index size and build time.
- **Quality retained after distillation:** student nDCG@10 ÷ teacher nDCG@10.

## 6. Statistical evaluation

- **Paired bootstrap confidence intervals** (e.g. 1,000–10,000 resamples of queries) for every nDCG/F1 difference between two systems on the same queries.
- **Multiple random seeds** (at least 3 for the main models where compute allows). Otherwise the single-seed limitation is stated.
- **Error analysis by product category** and by query source bucket (negation, parse pattern, …).
- Performance on **unseen products** (P-E) next to the official test.
- **Calibration plots** (reliability diagrams) for the student and the teacher.
- **Ablation studies:** one change at a time (B0→B8; experiments A/B/C; single- vs multi-task; title-only vs full text).
- **Sensitivity analysis:** λ₁, λ₂ (loss weights), distillation α and T, cascade threshold, RRF k, rerank K.
- Raw per-query outputs are saved for every reported row, so any comparison can be recomputed.

## 7. Published reference points

| Task | Metric | Published | Source |
|---|---|---|---|
| Query–product ranking | nDCG | 0.83 | Amazon ESCI repository baseline |
| ESCI classification | Macro F1 / Micro F1 | 0.23 / 0.62 | Same |
| Substitute identification | Macro F1 / Micro F1 | 0.44 / 0.76 | Same |
| Task 1 winner (KDD Cup 2022) | nDCG | 0.9043 | Zhang et al., arXiv:2208.02958 |

Dataset version, locale, test split or protocol differences make direct comparisons invalid, and every table must say which apply. **Beating the KDD Cup winners is not a goal.** Many of those systems ensemble several large models, while this project's objective includes inference efficiency.

## 8. Experimental success criteria (TARGET_ONLY, revised after S1)

| Metric | Engineering target |
|---|---|
| Ranking quality | Beat the pretrained (B1) and traditional (B0) baselines with non-overlapping paired-bootstrap intervals |
| Recall@100 | Find most known suitable products (lower-bound recall under P-B; the exact threshold is set after S1) |
| Constraint violations | A clear drop in violation rate and false eligibility rate on P-D, vs the unconstrained B4 |
| Student latency | Much faster than the teacher on the same hardware |
| Distillation | The student keeps most of the teacher's nDCG@10 |
| End-to-end latency | Test the p95 < 200 ms target on the documented hardware |

These are research targets, not results. The latency target may change after the real benchmark.

## 9. Report template for each comparison

The question asked · systems compared (B-IDs) · protocol · split manifest hash · model and data revisions · command and config · seeds · hardware · metric values with units and n · paired 95% CI · per-query result path · error examples (wins and losses) · decision (keep or drop) · limitations. Negative and inconclusive results stay in the report.
