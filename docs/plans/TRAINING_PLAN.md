# SubstituteRank · Training pipeline (Stages 0–6)

**Planning only · TARGET_ONLY.** This covers Part IV and §18 of the brief. Each stage lists what it does, why, the method with its formulas, the experiments that must be run, and the leakage and correctness checks. The milestone mapping is in [BUILD_PLAN.md](BUILD_PLAN.md).

| Stage | Name | Milestone | Tier |
|---|---|---|---|
| 0 | Data engineering and dataset design | S1 | Core |
| 1 | Domain-adaptive pretraining (MLM) | S7 | Stretch: only after the supervised baseline |
| 2 | Fine-tune the bi-encoder | S2 | Core |
| 3 | Hard-negative mining | S2 | Core |
| 4 | Multi-task cross-encoder | S3 (ESCI + rank), S4 (+ constraint) | Core → Full |
| 5 | Neural attribute extraction and constraint reasoning | S3 (rules), S4 (neural) | Core → Full |
| 6 | Knowledge distillation | S5 | Full |

---

## 1. Stage 0: data engineering and dataset design

No model gets fine-tuned before this pipeline is reproducible.

### 1.1 Preprocessing

1. Load `shopping_queries_dataset_examples.parquet`, `…_products.parquet` and `…_sources.csv`, and record a SHA-256 for each.
2. Filter `product_locale == "us"`. Keep both version flags (`small_version`, `large_version`).
3. **Merge** examples with products on **(product_locale, product_id)**.
4. Remove exact duplicate rows. Then **check for conflicting labels**: the same (query, product) pair with different `esci_label` values. Count the conflicts and keep a resolution rule (drop, or majority) in the config.
5. Report missing values for each text field (title, description, bullets, brand, color) and for each label.
6. **Normalize HTML** in descriptions: strip tags, unescape entities, collapse whitespace. Run unit tests on strings containing "100W", "2m", "not", "without", "no", model numbers such as "A2337", and units like "6.6 ft".
7. **Never** strip numbers, units, model numbers or negation and stopwords such as *not*, *without*, *no*. Removing them would erase the very signal this project is about.
8. Serialize product text in the `[TITLE] [BRAND] [COLOR] [FEATURES] [DESCRIPTION]` format ([ARCHITECTURE.md](../ARCHITECTURE.md), §2).
9. Build **query → candidate groups**: each query with its judged products and labels. This is the unit of splitting, of ranking evaluation and of listwise batching.
10. Report the **label distribution** (E/S/C/I) for each split and version. The imbalance plan (§1.3) depends on it. Never assume it.

### 1.2 Splits

| Evaluation split | How it is built | Purpose |
|---|---|---|
| **Official ESCI test** | `split == "test"`, US. Never used for any choice. | Compare with the published benchmark (protocol P-A) |
| **Validation** | Carved from official **train**, **grouped by query_id** (e.g. 10% of queries). Near-duplicate queries (normalized text, or embedding similarity above a threshold) are grouped first and stay together. | Every hyperparameter, checkpoint, K, threshold and λ choice |
| **Unseen-product test** | Products that appear only in test queries, never in a training query's candidate list. The query is held out together with those products. | Generalization to new products |
| **Constraint challenge set** | Self-built and human-reviewed (§6.5), frozen after annotation | Numeric reasoning, units, negation, compatibility |

Why group by query: if pairs from one query land in both train and validation, the model learns the query's candidate pool and the validation score is inflated. That is leakage.

Leakage checks, each written as a test that runs on every rebuild:

- no query_id appears in two splits;
- no near-duplicate query cluster spans two splits;
- unseen-product test products are absent from training pairs, from the MLM corpus (Stage 1) and from MAVE training rows (by ASIN);
- TREC training qrels, if used in S7, are checked against the ESCI test queries and products.

### 1.3 Class imbalance

The four classes are not balanced. The exact distribution gets measured in step 10 of §1.1. Every option below has to beat plain cross-entropy **on validation**. None is assumed to help:

| Option | Detail |
|---|---|
| Standard cross-entropy | Baseline |
| Class weighting | Weights ∝ inverse frequency (or its square root) |
| Balanced sampling | Per-batch stratification of E/S/C/I |
| Focal loss | Only if the hard classes (S, C) still score low after the options above. Not the default. |

The report states Macro-F1 (sensitive to S and C) next to Micro-F1.

---

## 2. Stage 1: domain-adaptive pretraining (advanced, S7)

Pretrained encoders read general language well but are not tuned to product vocabulary such as *USB 3.2 Gen 2*, *65W GaN adapter*, *16GB DDR5-5600* or *M.2 2280 NVMe SSD*. **Masked language modelling (MLM)** continued on product text can adapt the encoder before supervised fine-tuning.

Example: "USB-C cable supporting [MASK] power delivery with a length of 2 meters." → predict **100W**.

Supporting evidence: KDD Cup 2022 papers used multi-task pre-training (ZhichunRoad) and a domain-adapted PLM (CMB AI Lab) ([RESEARCH_FOUNDATION.md](../RESEARCH_FOUNDATION.md), §2.7).

Rules:

- It runs **only after** the supervised baseline exists (B4 or B5), so its gain can be measured.
- The MLM corpus **excludes every product in the unseen-product test split**. Otherwise the unseen-product test is no longer unseen.
- Consider whole-word or number-span masking so that "100W" is masked as one unit. That is an ablation.
- It is GPU-expensive and not required for the project to count as complete.

---

## 3. Stage 2: fine-tune the bi-encoder (core)

The bi-encoder retrieves candidates from the whole catalog by encoding queries and products **independently**. Product vectors are computed once and reused.

- Query → encoder → **z_q ∈ ℝ³⁸⁴**; product → encoder → **z_p ∈ ℝ³⁸⁴** (BGE-small-en-v1.5).
- Similarity: **s(q, p) = z_qᵀ z_p / (‖z_q‖ ‖z_p‖)** (cosine).
- Start with **one shared encoder** for both sides. Try asymmetric encoders, or BGE's query instruction prefix, only with experimental justification.

### 3.1 Objective: contrastive learning (InfoNCE)

With one positive p⁺ and N negatives p⁻ⱼ, and temperature τ:

```
L_retrieval = − log [ exp(s(q,p⁺)/τ) / ( exp(s(q,p⁺)/τ) + Σⱼ₌₁..N exp(s(q,p⁻ⱼ)/τ) ) ]
```

- p⁺: a relevant product. p⁻ⱼ: negatives. τ: temperature (tuned on validation, or the library default scale). s: cosine similarity.
- In-batch negatives: the other products in the batch serve as extra negatives (multiple-negatives ranking loss).

### 3.2 Example training batch

| Query | Product | Relation |
|---|---|---|
| USB-C 100W 2m cable | USB-C 100W 2m braided | Positive |
| USB-C 100W 2m cable | Other-brand 100W 2m | Positive |
| USB-C 100W 2m cable | USB-C 65W 2m | **Hard negative** for a "≥ 100W" requirement |
| USB-C 100W 2m cable | USB-C wall charger | Complement → contrastive negative |
| USB-C 100W 2m cable | Leather jacket | Easy negative |

### 3.3 Multiple positives and false negatives (critical)

An ESCI query usually has **several** suitable products. Used naively, in-batch negatives would push two suitable products for the same query apart, which is exactly the wrong lesson.

- **Mask known positives:** for each query in the batch, any in-batch product judged E (or S, under policy O-04) for *that* query is removed from its denominator.
- Use a **multi-positive** variant (sum over positives in the numerator), or emit one (q, p⁺) row per positive with masking. Pick one and record it.
- **What counts as positive is decision O-04.** Recommended: E as positive, S as positive with weight w_S, where w_S ∈ {0, 0.1, 0.5, 1} is chosen on validation by substitute-aware metrics. C and I are negatives.
- **Unjudged ≠ negative.** A random catalog product can still be relevant. Random negatives are acceptable for the baseline, but mined negatives must come from judged C/I or pass the filters in §4.

---

## 4. Stage 3: hard-negative mining (core contribution)

Telling a USB-C cable apart from a leather jacket proves little. The model has to separate products that are **nearly identical but differ in a decisive requirement**.

### 4.1 Pipeline

1. Train bi-encoder v1 (random/in-batch negatives).
2. Encode the catalog.
3. Retrieve the top candidates for every training query.
4. Keep candidates the model scores highly **but whose label is unsuitable**: judged I or C, or a **verified constraint violation** found by the evaluator against the query's parsed constraints.
5. **Remove false negatives.** Drop unjudged candidates that score above a margin relative to the positive, and drop candidates with insufficient evidence for a label (e.g. the constraint state is Unknown).
6. Retrain the bi-encoder with the mined negatives.
7. Repeat for at most 2–3 rounds, measuring after each one. Stop when validation stops improving.

Sentence Transformers documents a hard-negative mining workflow for this; its version gets pinned in S2.

### 4.2 Ablation

| Experiment | Negatives | Question it answers |
|---|---|---|
| **A** | Random negatives (+ in-batch) | Baseline fine-tuning effect (B2) |
| **B** | BM25 hard negatives | Do lexically close negatives help? |
| **C** | Dense-retrieval hard negatives + verified constraint violations | Does constraint-aware mining help beyond semantic closeness? (B3) |

Same base model, steps, batch size and seed set for all three. Reported on validation, then once on test, plus the constraint challenge set. This explains **why** the model improves instead of only reporting a final number.

---

## 5. Stage 4: multi-task cross-encoder (core)

The bi-encoder is fast but never lets query tokens attend to product tokens. The cross-encoder reads them together:

```
[CLS] USB-C 100W cable, 2m, black, no right-angle connector [SEP] 100W USB-C cable, 2m, black, right-angle connector [SEP]
```

### 5.1 Architecture

```
Query + product text
        │
DeBERTa-v3-base backbone (shared contextual representation, [CLS] pooled)
        ├── Head 1: ESCI classifier (4 classes: E/S/C/I)
        ├── Head 2: Constraint classifier (Satisfied / Violated / Unknown)
        └── Head 3: Ranking score (scalar, relative preference)
```

### 5.2 Losses

```
L_total = L_ESCI + λ₁ · L_constraint + λ₂ · L_rank
L_rank  = log(1 + exp(−(s⁺ − s⁻)))          # pairwise logistic; s⁺ from a better-labelled product of the same query
```

- L_ESCI: multi-class cross-entropy (with the imbalance option chosen in §1.3).
- L_constraint: cross-entropy over the three states, **masked** on rows without constraint annotation (most ESCI rows).
- L_rank: pairwise loss over products of the **same query**, pairs ordered E > S > C > I. The model is penalized when a less suitable product scores above a more suitable one.
- λ₁, λ₂ are chosen on validation (grid search, or Optuna with a small budget). Sensitivity is reported ([BENCHMARK_PLAN.md](BENCHMARK_PLAN.md), §5).
- Ranking-score baseline taken from the KDD Cup Task 1 winner: **score = Σₖ wₖ · p(k)** over the ESCI class probabilities, e.g. w = gains (1, 0.1, 0.01, 0).

### 5.3 Where Head 2 labels come from

ESCI has **no** constraint-level labels. The auxiliary data comes from:

1. queries whose constraints the extractor parses with high confidence;
2. product attributes extracted from text;
3. the deterministic evaluator's state, used as a **weak label**;
4. counterfactual pairs from the challenge-set generator (§6.5), training portion only.

The circularity risk: if Head 2 only imitates the evaluator, it adds nothing at inference. So it is evaluated **only** on the human-reviewed challenge set, and the ablation compares "evaluator alone" with "evaluator + Head 2".

### 5.4 Training order (do not train three heads at once)

1. Cross-encoder + ESCI classifier only.
2. Add the ranking objective; measure the change.
3. Add the constraint head; measure the change.
4. Compare the multi-task model against **single-task** baselines (each head trained alone).

---

## 6. Stage 5: neural attribute extraction and constraint reasoning

This is what most separates SubstituteRank from the archived DevSeek: understanding **structured constraints in unstructured language**.

### 6.1 Query → structure

"Find a laptop with at least 16GB RAM, 512GB SSD, under $800, not touchscreen." → the JSON in [ARCHITECTURE.md](../ARCHITECTURE.md), §3. The query model has to recognize:

- comparison operators (at least, under, more than, up to, exactly);
- numeric quantities and their units;
- attribute values (black, braided, USB-C);
- explicit exclusions (not, without, no);
- **hard requirements vs soft preferences** ("must be" vs "preferably").

### 6.2 Product text → attributes

The same kind of extraction runs on titles, bullets and descriptions, so the evaluator can compare like with like.

### 6.3 Model: token classification with BIO tags

| Token | Label |
|---|---|
| Laptop | O |
| with | O |
| 16 | B-RAM |
| GB | I-RAM |
| and | O |
| 512 | B-STORAGE |
| GB | I-STORAGE |
| SSD | O |

Backbone: DeBERTa-v3-small/base. Extra classification for operator and polarity on each span (or extra tags such as B-OP_GE). Metric: span-level F1 per attribute.

### 6.4 Training data for extraction

- **MAVE** (product side): subset restricted to our categories and attributes, if O-06 approves access. Remove ASINs that are in the unseen-product test.
- **WDC-PAVE**: evaluation of extraction and normalization (24,582 pairs).
- **Our own query annotations**: MAVE does not cover query operators or exclusions. A seed set is labelled by hand (with LLM-drafted pre-annotations allowed in **training data only**, then corrected), then expanded with templates.
- **Rule-based extractor first** (regex + unit grammar). It is the Core-tier baseline and the weak labeller. The neural extractor must beat it on held-out span F1.

### 6.5 The self-built constraint benchmark (research contribution)

| Constraint type | Example |
|---|---|
| Numeric | RAM at least 16 GB |
| Categorical | Black colour |
| Negation | Not a touchscreen; cover without ring |
| Compatibility | Works with iPhone 15 |
| Compound | 16 GB RAM **and** 512 GB SSD |
| Unit normalization | 1 TB = 1,000 GB (decimal); 6.6 ft ≈ 2 m |
| Missing information | Description does not state the wattage → Unknown |

Categories: consumer electronics, computer accessories, household appliances.

Construction:

1. Take products whose specifications are established (attributes extracted and verified).
2. Generate query variants with different meanings (templates + paraphrase).
3. Find products that meet or violate each condition.
4. Build **counterfactual pairs that differ in exactly one attribute** (100W vs 65W, otherwise the same query).
5. **Human-review an independent test set**: written guidelines, the owner as reviewer, and ideally a second annotator on a sample for agreement (Cohen's κ). Decision O-10.
6. **Freeze the test set** after annotation: hash it and never edit it. Later corrections go into a new version.

Targets (TARGET_ONLY): a few thousand training pairs; 500–1,000 human-reviewed challenge items. A first slice of about 200 items in S3 makes the Core tier testable. Real ESCI queries from the *Negations* and *Parse Pattern* source buckets get priority over synthetic ones.

### 6.6 Neural reasoning plus deterministic verification

The transformer does **not** do the arithmetic. It extracts and understands the conditions, and the deterministic evaluator does the exact comparison ([ARCHITECTURE.md](../ARCHITECTURE.md), §3.2). The output has three states: **Satisfied** (evidence that it meets the condition), **Violated** (evidence that it does not), **Unknown** (not enough information). For hard constraints, **Unknown is never treated as Satisfied**.

---

## 7. Stage 6: knowledge distillation

```
Cross-encoder teacher (large, accurate, expensive)
        │ soft labels · logits · ranking margins
        ├──► Bi-encoder student (fast catalog retrieval)
        └──► MiniLM cross-encoder student (fast reranking)
```

### 7.1 Why soft labels

A ground-truth label only says which class a pair belongs to. The teacher's distribution shows how similar the classes are for that pair. Illustration (hypothetical): E 20%, **S 75%**, C 4%, I 1%.

```
L_KD = (1 − α) · L_CE(y, p_S) + α · T² · KL(p_T ‖ p_S)
```

p_T and p_S are the teacher and student distributions at temperature T. α balances teacher supervision against ground truth. T and α are tuned on validation.

### 7.2 Margin distillation for the bi-encoder

```
L_margin = [ (s_S⁺ − s_S⁻) − (s_T⁺ − s_T⁻) ]²
```

The student learns the teacher's **relevance difference** between two products of the same query (MarginMSE). Sentence Transformers supports both MSE-based and margin-based cross-encoder distillation ([RESEARCH_FOUNDATION.md](../RESEARCH_FOUNDATION.md), §7). Teacher scores are **precomputed once** on the training triplets.

### 7.3 Question being answered

How much of the teacher's ranking quality does a smaller model retain, and at what inference cost? It is reported as "retained nDCG % vs speed-up", measured, never assumed.

---

## 8. Hyperparameter starting points (§18)

These are pilot settings, **not** optimal values.

| Hyperparameter | Bi-encoder | Teacher cross-encoder |
|---|---|---|
| Starting checkpoint | BGE-small | DeBERTa-v3-base |
| Max sequence length | 128–256 | 256–512 |
| Learning rate | 2e-5 | 1e-5 to 2e-5 |
| Effective batch size | 64–128 | 16–64 |
| Trial epochs | 2–3 | 2–3 |
| Optimizer | AdamW | AdamW |
| Precision | Mixed precision | Mixed precision |
| Early stopping | Validation Recall / nDCG | Macro-F1 / nDCG |

### 8.1 Scale-up ladder: never start with full training

1. **Smoke test:** a few thousand samples. Checks that the loss decreases, shapes are right, masking works, and a checkpoint saves and reloads.
2. **Pilot:** 50,000–100,000 pairs. Checks that the learning signal exists and gives the first step-time measurement.
3. **Full English subset:** only after the pilot shows a validation gain or an explained failure.

Step arithmetic: 100,000 examples at an effective batch size of 32 → 100,000 / 32 ≈ **3,125 optimizer steps per epoch**. Measure **seconds per step on the real hardware**, then compute total time. GPU cost is never estimated by feel.

Memory: a GPU with **16–24 GB VRAM** is a reasonable starting point for these encoders at these batch sizes and lengths. Whether full fine-tuning fits depends on the model, the optimizer state and memory optimizations (gradient accumulation, checkpointing, mixed precision). **The owner's WSL environment shows no GPU**, so the compute plan in [BUILD_PLAN.md](BUILD_PLAN.md), §3 applies.

## 9. Required record for every training run

Command · config file and hash · seed · data split manifest hash · base checkpoint revision · hardware (CPU/GPU, RAM, VRAM) · library versions · wall time and seconds/step · train/validation curves · selected checkpoint and the reason · validation metrics · per-query outputs · date. Negative and flat results are kept ([../EVIDENCE_LOG.md](../../../EVIDENCE_LOG.md) rules).
