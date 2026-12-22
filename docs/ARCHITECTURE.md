# SubstituteRank · End-to-end architecture

**TARGET DESIGN · Planning only.** This covers Part III (system architecture) and Part VIII (software architecture) of the brief. The offline path prepares data, trains models and builds indexes. The online path answers one query within a latency budget. One Python codebase serves both, in separate processes.

![SubstituteRank target architecture](diagrams/architecture.svg)

[Editable D2 source](diagrams/architecture.d2)

```mermaid
flowchart TB
  subgraph OFF["OFFLINE · data, training, indexes"]
    ESCI["ESCI parquet (US locale)"] --> PRE["Preprocess: join on locale+id, dedupe, clean HTML, keep numbers/units/negations"]
    PRE --> SPLIT["Splits: official train/test, query-grouped validation, unseen-product test, challenge set"]
    PRE --> ATTR_P["Model 1b: product attribute extraction"]
    SPLIT --> T_BI["Train bi-encoder (contrastive + hard negatives)"]
    SPLIT --> T_CE["Train multi-task cross-encoder teacher"]
    T_CE --> KD["Distill: MiniLM cross-encoder student, bi-encoder via MarginMSE"]
    T_BI --> ENC["Encode catalog"]
    ENC --> VEC["Vector index (exact, then HNSW)"]
    PRE --> BM["BM25 index"]
    ATTR_P --> ATTRS["Product attribute store"]
    SPLIT --> CAL["Calibrate on validation: temperature, cascade threshold"]
  end
  subgraph ON["ONLINE · one query"]
    Q["User query or reference product"] --> M1["Model 1a: query attribute extraction (intent, hard constraints, preferences, exclusions)"]
    Q --> L["BM25 lookup"]
    Q --> D["Model 2: bi-encoder query encoding → vector lookup"]
    L --> FUSE["Candidate fusion (RRF) and dedupe → top 100"]
    D --> FUSE
    FUSE --> STU["Student reranker + uncertainty"]
    STU -->|confident| CR
    STU -->|uncertain| TEA["Model 3: teacher cross-encoder (ESCI · constraint · rank heads)"]
    TEA --> CR["Constraint-aware ranking: deterministic evaluator (Satisfied / Violated / Unknown) + calibrated confidence"]
    M1 --> CR
    CR --> OUT["Top 10: verdict, constraint status, confidence, ESCI product IDs"]
    STU -. reranker deadline missed .-> OUT
  end
  BM --> L
  VEC --> D
  ATTRS --> CR
  KD --> STU
  T_CE --> TEA
  CAL --> STU
```

## 1. Components

| # | Component | Starting checkpoint | Training method | Inputs → outputs | Brief stage |
|---|---|---|---|---|---|
| 1a | **Query attribute extractor** | DeBERTa-v3-small/base | Token classification (BIO) + operator/polarity classification | Query text → `{category, constraints[], preferences[], exclusions[]}` | Stage 5 |
| 1b | **Product attribute extractor** | Same backbone (shared or separate, decided in S4) | Span extraction on product text (MAVE subset + our labels) | Title/bullets/description → `{attribute: (value, unit, evidence span)}` | Stage 5 |
| — | **BM25** | — | None (tune k1 and b on validation) | Query → top-N lexical candidates | Baseline B0 |
| 2 | **Bi-encoder** | BGE-small-en-v1.5 (384-dim) | Contrastive learning (InfoNCE / multiple-negatives) + hard-negative mining; later MarginMSE from the teacher | Query and product → normalized vectors; cosine similarity | Stages 2, 3, 6 |
| — | **Candidate fusion and filtering** | — | Reciprocal rank fusion (RRF), with k tuned on validation; drop duplicates | Two ranked lists → top 100 unique IDs | Part III |
| 3 | **Multi-task cross-encoder (teacher)** | DeBERTa-v3-base | Multi-task fine-tuning: ESCI CE + constraint CE (masked) + pairwise rank loss | (query, product text) → ESCI probabilities, constraint status, rank score | Stage 4 |
| 3s | **Cross-encoder student** | MiniLM (e.g. `cross-encoder/ms-marco-MiniLM-L-12-v2`) | Knowledge distillation (soft labels, MSE / MarginMSE) | Same interface as 3, faster | Stage 6 |
| — | **Deterministic constraint evaluator** | — | None (code + unit tests) | Query constraints + product attributes → Satisfied / Violated / Unknown for each constraint | Stage 5 |
| — | **Constraint-aware ranking and calibration** | — | Temperature scaling; filter vs demote policy chosen on validation | Rerank scores + constraint states → final order + calibrated confidence | Part III |
| — | **Cascade router** | — | Threshold on entropy / margin; learned router only if thresholds fail | Student uncertainty → "return" or "call teacher" | Part V §13 |

No generative LLM runs in the online pipeline. There are three neural models to fine-tune (1, 2, 3), plus the distilled students. The checkpoints are **starting suggestions**. After benchmarking, any of them can be swapped for one with a better quality–latency trade-off, provided the swap is recorded in [DECISIONS.md](DECISIONS.md) and the affected baselines are re-run.

## 2. Product text format for transformers

Product text is serialized with field markers. Numbers, units, model numbers and negation words are **kept**:

```
[TITLE] 100W Braided USB-C Cable
[BRAND] Example Brand
[COLOR] Black
[FEATURES] 2 meters, USB-C to USB-C
[DESCRIPTION] Supports charging up to 100W.
```

`[FEATURES]` comes from `product_bullet_point`. Field order, truncation (title and features first) and maximum length (128–256 tokens for the bi-encoder, 256–512 for the cross-encoder) are config values, and S1–S3 ablate them. The Amazon Task 1 baseline used the title only, so "title only vs full text" is an ablation worth running.

A cross-encoder input pair looks like this:

```
[CLS] USB-C 100W cable, 2m, black, no right-angle connector [SEP] [TITLE] 100W USB-C cable … right-angle connector … [SEP]
```

Self-attention over the whole sequence lets one small detail, here "right-angle" against "no right-angle", flip the verdict.

## 3. Structured constraint representation

The query extractor produces a typed object. Example query: *"Find a laptop with at least 16GB RAM, 512GB SSD, under $800, not touchscreen."*

```json
{
  "category": "laptop",
  "constraints": [
    {"attribute": "ram_gb",      "operator": ">=", "value": 16,    "hard": true},
    {"attribute": "storage_gb",  "operator": ">=", "value": 512,   "hard": true},
    {"attribute": "price_usd",   "operator": "<",  "value": 800,   "hard": true},
    {"attribute": "touchscreen", "operator": "=",  "value": false, "hard": true}
  ],
  "preferences": [],
  "exclusions": ["touchscreen"]
}
```

`price_usd` parses fine, but **ESCI cannot verify it**, so it always evaluates to Unknown on ESCI (O-05).

### 3.1 Attribute schema v0 (to be confirmed in S3/S4)

Three starting categories: **consumer electronics, computer accessories, household appliances**.

| Attribute | Type | Canonical unit | Normalization examples |
|---|---|---|---|
| `power_w` | number | W | "100W", "100 watts", "100-watt" |
| `length_m` | number | m | "2m", "6.6 ft" → 2.01, "200 cm" → 2.0 |
| `ram_gb`, `storage_gb` | number | GB (decimal) | "1TB" → 1,000 GB (decimal; the binary 1,024 convention is noted and unit-tested) |
| `connector` | enum set | — | USB-C, Lightning, USB-A, … |
| `material` / `jacket` | enum | — | braided, nylon, PVC |
| `color` | enum | — | uses `product_color` when present |
| `compatible_with` | entity list | — | "iPhone 15", "MacBook Pro 14" |
| `touchscreen`, `right_angle` | boolean | — | from negation and feature phrases |
| `capacity_l`, `voltage_v` | number | L, V | appliance attributes |

### 3.2 Deterministic evaluator

```
for each hard constraint c:
    v = product_attributes.get(c.attribute)
    if v is None:                      → Unknown
    elif compare(normalize(v), c.op, normalize(c.value)): → Satisfied
    else:                              → Violated
eligible = no Violated  (Unknown allowed but ranked below all-Satisfied)
```

Worked example: RAM 16 GB, SSD 512 GB, price $699 → RAM ≥ 16 GB **Satisfied**, SSD ≥ 512 GB **Satisfied**, price < $800 **Satisfied**. The product is eligible for neural reranking. This is the brief's demo case. On ESCI the price row would read Unknown.

## 4. Online request path and budgets

| Step | Default budget (TARGET_ONLY) | Tuned in |
|---|---|---|
| Query extraction | 1 short forward pass | S4 |
| BM25 + dense retrieval | 100 candidates per branch, top 100 after fusion | S2 |
| Rerank | Top 20–50 (K swept over 10, 20, 50, 100) | S3, S5 |
| Constraint evaluation | All reranked candidates | S3 |
| Return | Top 10 | — |
| End-to-end | p95 < 200 ms on the documented serving machine | S5–S6 |

## 5. Data contracts and failures to detect

| Boundary | Interface | Failure to detect |
|---|---|---|
| Raw → processed | Parquet with `example_id, query_id, product_id, locale, label, split, product_text_fields`. Joined on (locale, product_id). SHA-256 of every input file. | Missing product rows after the join; one (query, product) pair with conflicting labels; non-US rows leaking in; HTML stripping that removes digits or "not"/"without". |
| Processed → splits | Query-ID lists per split; product-ID list for the unseen-product test; frozen manifest with hashes | One query (or near-duplicate query) in two splits; an unseen-product test product appearing in training, in the MLM corpus or in MAVE training; validation carved by row instead of by query. |
| Training → artifacts | Checkpoint + tokenizer + config + seed + data hash + metrics JSON | A checkpoint chosen on test; a seed missing from the record. |
| Artifacts → indexes | Manifest: model revision, embedding dim, normalization, distance, ID map, index type, catalog hash | Model/index mismatch: refuse to start. A wrong ID map that returns other products' text. |
| Online request | Query ≤ N chars. K values bounded. Response = IDs, verdicts, constraint states, confidence, `degraded` flag | Empty or oversized query; extractor failure; teacher timeout. |

## 6. Failure and degradation paths

| Failure | Behaviour | Recorded as |
|---|---|---|
| Teacher misses its deadline in the cascade | Return the student order, `degraded=teacher_timeout` | Fallback count, tail latency |
| Student/reranker unavailable | Return fused retrieval order + constraint evaluation, `degraded=no_rerank` | Fallback count |
| Query extractor fails or finds nothing | Unconstrained ranking, every constraint reported "not parsed" | Extractor failure rate |
| Product attribute missing | That constraint → Unknown. Never silently Satisfied. | Unknown rate per attribute |
| Dense index incompatible | Refuse dense; BM25 path only, `degraded=lexical_only` | Startup error |
| Both retrieval branches fail | Explicit API error; counted as failed in evaluation | Error rate |

## 7. Codebase structure (target)

```
SubstituteRank/                 # currently ./devseek, rename pending (O-01)
├── configs/
│   ├── data.yaml               # paths, locale, versions, hashes
│   ├── retrieval.yaml
│   ├── reranker.yaml
│   ├── attributes.yaml
│   ├── distillation.yaml
│   └── evaluation.yaml
├── data/
│   ├── raw/                    # git-ignored ESCI/MAVE downloads
│   ├── processed/              # git-ignored parquet
│   └── challenge_sets/         # tracked: our human-reviewed constraint set + guidelines
├── src/substituterank/
│   ├── data_processing/        # load, join, clean, serialize, split
│   ├── models/
│   │   ├── bi_encoder.py
│   │   ├── cross_encoder.py
│   │   ├── attribute_extractor.py
│   │   └── multitask_ranker.py
│   ├── training/
│   │   ├── train_retriever.py
│   │   ├── train_reranker.py
│   │   ├── mine_negatives.py
│   │   ├── train_attributes.py
│   │   └── distill_model.py
│   ├── retrieval/              # BM25, vector index, fusion
│   ├── ranking/                # score combination, cascade
│   ├── constraints/            # schema, normalization, evaluator
│   ├── evaluation/             # metrics, bootstrap, protocols P-A…P-F
│   └── inference/              # pipeline object used by api/ and benchmarks/
├── experiments/                # one folder per run: config, log, metrics, seed
├── benchmarks/                 # latency/throughput harness and raw traces
├── tests/                      # unit + fixture tests (metrics, evaluator, splits)
├── api/                        # FastAPI app
├── frontend/                   # minimal React demo (or a server-rendered page, O-08)
├── docs/                       # all documentation: plans/, diagrams/, bmad/ (PRD, tickets),
│                               #   reports/ (technical report), cards/ (model + data cards), archive/
└── README.md
```

## 8. Technology stack

| Layer | Technology | Why, and the simpler alternative |
|---|---|---|
| Deep learning | PyTorch | Standard; needed for custom heads and losses |
| Transformer models | Hugging Face Transformers | DeBERTa-v3 / MiniLM backbones, token classification |
| Embedding training | Sentence Transformers | Contrastive losses, hard-negative mining, cross-encoder distillation |
| Data processing | Polars, Pandas, PyArrow | Parquet I/O; Polars for the joins over 1.8M rows |
| Lexical search | BM25 (e.g. `bm25s` or Pyserini; picked in S1) | Independent keyword baseline |
| Vector search | FAISS | Exact flat index first, HNSW only if the catalog size warrants it |
| Experiment tracking | MLflow (local) or Weights & Biases | O-09; local MLflow needs no account |
| Hyperparameter search | Optuna | Small budgets only, on validation |
| Quantization and inference | ONNX Runtime, PyTorch | FP32 / FP16 / INT8 comparison (hardware-dependent) |
| Backend | FastAPI | One `/search` endpoint plus health |
| Frontend | React | Minimal results page; the 10% effort share |
| Testing | Pytest | Metrics, evaluator, split invariants, API contract |

**Not needed:** Kubernetes, Kafka, microservices. AI/ML infrastructure (TensorServe) and distributed systems (EpochFlow) are separate parts of the project. SubstituteRank keeps engineering infrastructure to the minimum it needs and shares no code with TensorServe.
