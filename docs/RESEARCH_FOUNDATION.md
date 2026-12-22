# SubstituteRank · Research foundation

**Sources verified December 21, 2026** against the dataset repositories, task pages and paper abstracts linked below. Dataset sizes are as published. The counts we actually load, the label distributions and the license terms get re-measured in S0 and recorded with their file hashes. This document covers Part II and §16 of the brief and its reference list. It also records every claim in the brief that needed correcting (§8).

## 1. Datasets at a glance

| Dataset | Published size | Role in SubstituteRank | When | Access and license (check again in S0) |
|---|---|---|---|---|
| **Amazon ESCI** (Shopping Queries Dataset) | 130,652 queries and 2,621,738 judgments (large version, 3 locales) | Retrieval, ESCI classification, ranking, substitute identification. The primary dataset. | S0 onward | Public on GitHub, Apache-2.0 |
| **Google MAVE** | 3M attribute-value annotations, 2.2M products, 1,257 categories | Training data for product-side attribute extraction | S4 (subset) / S7 (scale) | Labels only. Product text requires Amazon Review Data (2018) access plus a cleaning pipeline. |
| **WDC-PAVE** | 24,582 annotated attribute-value pairs | Evaluating attribute **extraction and normalization** | S4 eval / S7 | Public download from Web Data Commons |
| **TREC Product Search: recommendation track** | Corpus built from Amazon M2 + ESCI (US; Electronics, Home & Garden, Sports & Outdoors) | Product-to-product substitution (advanced scope) | S7 | Hugging Face `trec-product-search/product-recommendation-2025` |
| **SubstituteRank Constraints** (self-built) | Target: a few thousand training pairs and 500–1,000 human-reviewed challenge items | Numeric, unit, negation, compatibility, compound and missing-information constraints | S3–S4 | Our own work; derived from ESCI text, which is Apache-2.0 |

ESCI comes first. MAVE, WDC-PAVE and TREC are added only after the core models work.

## 2. Amazon ESCI in detail

### 2.1 What it is

The *Shopping Queries Dataset: A Large-Scale ESCI Benchmark for Improving Product Search* (Reddy et al., 2022, [arXiv:2206.06588](https://arxiv.org/abs/2206.06588); [GitHub](https://github.com/amazon-science/esci-data)) is a manually annotated set of **difficult** customer queries. Each query comes with **up to 40** potentially relevant products, each labelled E, S, C or I. Amazon released it to support research on semantic matching and on identifying substitutes. It powered the [KDD Cup 2022 ESCI Challenge](https://amazonkddcup.github.io/).

### 2.2 Two versions

| Version | Used for | Queries | Judgments | Avg. depth |
|---|---|---|---|---|
| Reduced (`small_version == 1`) | Task 1 ranking. "Easy" queries were filtered out. | 48,300 | 1,118,011 | 23.15 |
| ↳ English (US) | | 29,844 (train 20,888 / test 8,956) | 601,354 | 20.15 |
| Large (`large_version == 1`) | Tasks 2 and 3 classification | 130,652 | 2,621,738 in the text; the table sums to 2,621,288 | 20.06 |
| ↳ English (US) | | **97,345** (train 74,888 / test 22,458) | **1,818,825** | 18.68 |

Spanish (ES) and Japanese (JP) make up the rest. **The MVP uses the US locale only.** Two discrepancies get checked against the loaded files in S0 and recorded: the README's text total differs from its own table, and the paper's tables show a separate *public test* split (e.g. US Task 1 public test: 4,477 queries) taken from the competition period.

### 2.3 Files and columns

| File | Columns |
|---|---|
| `shopping_queries_dataset_examples.parquet` | `example_id`, `query`, `query_id`, `product_id`, `product_locale`, `esci_label`, `small_version`, `large_version`, `split` |
| `shopping_queries_dataset_products.parquet` | `product_id`, `product_title`, `product_description`, `product_bullet_point`, `product_brand`, `product_color`, `product_locale` |
| `shopping_queries_dataset_sources.csv` | `query_id`, `source`: the sampling strategy that selected the query. The paper lists *Behavioral*, *Negations* (regex, e.g. "energy bar without nuts"), *Parse Pattern* (quantities, adjective + product type, e.g. "gluten free english biscuits"), *Price Pattern*, *Other* and *NLQEC* (natural-language queries of 30 tokens or fewer). Exact values get confirmed in S0. |

Examples join to products on **(`product_locale`, `product_id`)**, never on `product_id` alone. The `split` column holds `train` / `test`. There is **no** price, stock, image, category tree or structured attribute column.

### 2.4 The four labels (definitions from the paper)

| Label | Definition | Example |
|---|---|---|
| **E · Exact** | Relevant to the query and **satisfies all query specifications** | A water bottle matching material and size for "plastic water bottle 24oz" |
| **S · Substitute** | Somewhat relevant: **fails some aspects** of the query but can serve as a **functional substitute** | Fleece for "sweater" |
| **C · Complement** | Does not fulfil the query but **could be used together** with an exact item | Track pants for "running shoes" |
| **I · Irrelevant** | Irrelevant, or **fails a central aspect** of the query | Socks for "telescope"; wheat-flour bread for "gluten-free bread" |

**What this means for the plan:** E vs S already encodes "meets all specifications" vs "misses some". The constraint layer has to show value **beyond** what the ESCI head learns from that distinction.

### 2.5 Official evaluation gains (paper §3.1)

| Label | Gain |
|---|---|
| Exact | 1.00 |
| Substitute | 0.10 |
| Complement | 0.01 |
| Irrelevant | 0.00 |

Every query has at least one non-irrelevant result, so nDCG is always defined. The official benchmark is reported with these gains. SubstituteRank adds substitution-specific metrics on top ([BENCHMARK_PLAN.md](plans/BENCHMARK_PLAN.md), §4.2), because rewarding S at 0.1 effectively optimizes for exact matches.

### 2.6 Published baselines (official repository)

| Task | Metric | Score | Model behind it |
|---|---|---|---|
| 1 · Query–product ranking | nDCG | **0.83** | US: fine-tuned [`cross-encoder/ms-marco-MiniLM-L-12-v2`](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L-12-v2) on **query + product title only**; ES/JP: multilingual MPNet. nDCG computed with Terrier 5.5. |
| 2 · ESCI classification | Macro F1 / Micro F1 | **0.23 / 0.62** | MLP over concatenated multilingual BERT representations of query and title |
| 3 · Substitute identification | Macro F1 / Micro F1 | **0.44 / 0.76** | Same approach as Task 2, binary S vs not-S |

These are **reranking within the judged list** (Task 1) and **classification of the judged pairs** (Tasks 2–3). They are not full-catalog retrieval numbers. Comparing against them is fair only under the same protocol: same version, locale, split and gains ([BENCHMARK_PLAN.md](plans/BENCHMARK_PLAN.md), protocol P-A).

### 2.7 KDD Cup 2022 solutions

**Task 1 winner:** Zhang et al., *A Semantic Alignment System for Multilingual Query-Product Retrieval* ([arXiv:2208.02958](https://arxiv.org/abs/2208.02958)), team "www", **nDCG 0.9043**, first place on Task 1 (multilingual, competition leaderboard). Method: pretrained multilingual LMs trained with cross-entropy on the **4 ESCI classes**, with the ranking score taken as a **weighted sum of the 4 class probabilities**. Boosted by detailed preprocessing, translation augmentation, English-specific LMs for English text, adversarial training (AWP, FGM), self-distillation, pseudo-labelling, label smoothing and an **ensemble**.

What we borrow: "classify ESCI, then score = Σ wₖ·pₖ" is our first cross-encoder ranking baseline (S3). We do **not** try to beat 0.9043. It is a multilingual ensemble with no latency limit, and our objective includes inference cost.

The other accepted workshop papers ([amazonkddcup.github.io](https://amazonkddcup.github.io/)), for related-work reading:

| Paper | Tasks | Relevance to us |
|---|---|---|
| A Winning Solution of KDD CUP 2022 ESCI Challenge (Lin et al.) | 1, 2, 3 | Strong all-task reference |
| Second place solution of Amazon KDD Cup 2022 (Qin et al.) | 1, 2, 3 | Ranking-head design |
| ZhichunRoad: **MultiTask Pre-Training** for E-Commerce Product Search (Cui et al.) | 1, 2, 3 | Supports multi-task learning and domain pretraining (Stage 1) |
| CMB AI Lab: **A Domain Adapted PLM** with Context Enhancement (Yang et al.) | 2, 3 | Supports domain-adaptive pretraining |
| TFKD Solution (Hsu) | 1 | Knowledge distillation for this task |
| A Boring-yet-effective Approach for the Product Ranking Task (Jeronymo et al.) | 1 | Simple strong baseline to compare against |
| Predicting Query-Item Relationship using Adversarial Training (Kim) | 3 | Substitute identification |
| Solution of Team GraphMIRAcles; A simple but effective solution for Task 1; Some Practice for Improving the Search Results of E-commerce; Multiclass Product Classification Based On Multilingual Model and LightGBM; A Multi-model Fusion Approach; Team MetaSoul Solution | various | Ensembling, feature engineering, LightGBM stacking (out of scope, kept for reference) |

## 3. Google MAVE

[MAVE](https://github.com/google-research-datasets/MAVE) (Yang et al., WSDM 2022, [arXiv:2112.08663](https://arxiv.org/abs/2112.08663)) has **3M attribute-value annotations across 1,257 categories over 2.2M cleaned Amazon product profiles**, plus 1.78M negative (product, attribute) pairs that have no evidence. Each value has character-level `begin`/`end` spans in a paragraph (title, description, …).

- **The repository holds the labels only.** The text (`paragraphs`) has to be rebuilt: request the **Amazon Review Data (2018)** `All_Amazon_Meta.json`, then run the provided Apache Beam cleaning pipeline (a few hours on one CPU core).
- Most products have only 1–2 attributes (2.10M of 2.23M), 705 unique attributes in total. Coverage of *our* attributes (wattage, length, RAM, storage…) has to be measured before we rely on it.
- **Leakage risk:** MAVE product IDs are ASINs, and ESCI product IDs are ASINs too. Any MAVE product that appears in our unseen-product test split must be removed from extractor training.
- MAVE covers **product-side** extraction only. Query intent, comparison operators and exclusions need our own data (§6).
- The license of the labels and the terms of the Amazon Review Data access are both checked in S0. O-06 decides whether to use MAVE at all.

## 4. WDC-PAVE

The [Web Data Commons Product Attribute-Value Extraction benchmark](https://webdatacommons.org/structureddata/wdc-pave/) (Brinkmann et al., *Using LLMs for the Extraction and Normalization of Product Attribute Values*, 2024, [arXiv:2403.02130](https://arxiv.org/abs/2403.02130); [GitHub](https://github.com/wbsg-uni-mannheim/wdc-pave)) contains **24,582 annotated attribute-value pairs** built on product offers from the WDC large-scale product-matching data. It ships two targets: an **extraction** benchmark and an **extraction + normalization** benchmark. That makes it a fit for testing unit normalization ("2m" → 2.0 m, "6.6 ft" → 2.01 m). It is too small to be the main training set. Role: evaluation in S4, optional training in S7.

## 5. TREC Product Search: recommendation track

The [TREC recommendation task](https://trec-product-search.github.io/recommendations.html) takes a **reference item** (ASIN + title) and asks for a pooled 100-item list, a top-10 **substitute** list and a top-10 **complementary** list. Its definitions are based on product function:

- **Substitute grades:** *Full Substitute* (works in place of the reference, same broad compatibility) · *Conceptual Substitute* (same core function, possibly incompatible, e.g. cameras on different lens mounts) · *Related but Not Substitute*.
- **Complement grades:** *Full Complement* · *Complementary but Unknown Compatibility* · *Complementary but Incompatible* (ranked **below** Unknown: recommending a known-incompatible item is worse than an uncertain one).
- Plus *Not Related* and *Unable to Assess*.
- **Metric:** nDCG on the substitute and complement lists, using grades 1–3 as gains. Average nDCG is the headline. The supplementary metrics are pool nDCG (half gain for a misclassified relation type), annotation agreement and diversity.
- **Corpus:** Amazon M2 + ESCI training products, filtered to the US locale, items that also appear in the UCSD reviews data, descriptions of 50+ characters, and the Electronics, Home & Garden and Sports & Outdoors categories. **Training qrels were synthesized from ESCI.** That creates an overlap risk with our ESCI test split: S7 has to check it before training on them.

What we take from it: the graded scheme (full vs conceptual substitute; unknown vs incompatible) matches our Satisfied / Unknown / Violated design. The three categories line up with our challenge-set categories (§6).

## 6. Amazon Science: product search with negations

Merra, Zaidan & Nascimento (2023), *[Improving the relevance of product search for queries with negations](https://www.amazon.science/publications/improving-the-relevance-of-product-search-for-queries-with-negations)*. Popular product search engines return the same results for "iPhone 13 cover **with** ring" and "iPhone 13 cover **without** ring". The authors define negation intent in queries, build a transformer-based **Negation Detector for Queries (ND4Q)** (above 95% on accuracy metrics) and a negation-aware filter, **Filtering Irrelevant Products (FIP)**. FIP gains **+9.41% nDCG@16** on queries whose negation starts with "without".

Effect on the plan: negation is a first-class constraint type in the challenge set and in the query extractor. A detect-then-filter design is our rule-based baseline for negation queries. The ESCI paper says queries were sampled by a *Negations* strategy, and *Parse Pattern* picks queries with quantities. If the `source` values in `sources.csv` mark them (checked in S0), they give ready-made slices of real negation and quantity queries for the challenge set.

## 7. Tools and checkpoints

| Item | Fact used in the plan | Source |
|---|---|---|
| `BAAI/bge-small-en-v1.5` | English embedding model with **384-dim** output; bi-encoder starting point | [Hugging Face model card](https://huggingface.co/BAAI/bge-small-en-v1.5) |
| `microsoft/deberta-v3-base` / `-small` | Encoder backbones for the cross-encoder teacher and the attribute tagger | [Hugging Face](https://huggingface.co/microsoft/deberta-v3-base) |
| `cross-encoder/ms-marco-MiniLM-L-12-v2` | MiniLM student starting point, and the exact model behind Amazon's US Task 1 baseline | [Hugging Face](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L-12-v2) |
| Sentence Transformers: **cross-encoder distillation** | `MSELoss` (match the teacher's logits on pairs) and `MarginMSELoss` (match the teacher's margin on (query, positive, negative) triplets, after Hofstätter et al. [arXiv:2010.02666](https://arxiv.org/abs/2010.02666)). The doc's MS MARCO example reports a small student comparable to large models and 18× faster, **in their setup**. | [sbert.net distillation](https://sbert.net/examples/cross_encoder/training/distillation/README.html) |
| Sentence Transformers: hard-negative mining | The library provides a hard-negative mining utility for retrieval training. The exact API is pinned at S2. | [sbert.net](https://www.sbert.net/) |
| Sentence Transformers: inference backends | PyTorch, ONNX and OpenVINO backends. Speed depends on model, batch size and hardware, so **benchmark, do not assume**. | [sbert.net efficiency docs](https://www.sbert.net/docs/sentence_transformer/usage/efficiency.html) |
| FAISS | Exact (`IndexFlatIP`) and approximate (e.g. HNSW) vector indexes | [FAISS wiki](https://github.com/facebookresearch/faiss/wiki) |

Model licenses are checked and recorded in S0, before any download.

## 8. Corrections to the source brief

| The brief said | Verified fact | Effect on the plan |
|---|---|---|
| "2.62M judgments, about 130,000 queries" | Correct for the **large, 3-locale** version. The English share is 97,345 queries / 1.82M judgments. Task 1 uses the reduced version (US 29,844 queries). | Every count is stated with its version and locale. |
| Dataset fields listed as `query_id`, `query`, `product_id`, title, description, bullets, brand, color, `esci_label`, `split` | Also `example_id`, `product_locale`, `small_version`, `large_version`, and a separate `sources.csv`. Product text lives in a separate products file. | Join on (locale, product_id). Use the version flags to pick the task subsets. |
| "Official ESCI test split" for comparison with the published benchmark | The released `split=test` differs from the paper's competition public/private test split. Leaderboard figures (0.9043) came from the private competition test. | Comparisons are labelled "same released split, protocol P-A". 0.9043 is a reference point, not a target. |
| Recall@10/50/100 over the catalog | ESCI judges only 20–40 products per query. Other catalog products are **unjudged, not irrelevant**. | Full-catalog recall is reported as judged recall, a **lower bound**. A small manually pooled audit estimates how many relevant products went unlabelled ([BENCHMARK_PLAN.md](plans/BENCHMARK_PLAN.md), P-B). |
| "under $20", "Price < $800" examples | ESCI has **no price field** (and no stock). | Price constraints are excluded from the ESCI benchmark. Options are in O-05: drop, clearly synthetic, or external metadata after a license check. |
| Constraint-level labels for Head 2 | ESCI has none. | Weak labels come from the extractor + evaluator, with masking for unlabelled rows. The human-reviewed challenge set is the only ground truth, and it never feeds training. |
| MAVE "3 million annotations" usable directly | Labels only. Text needs Amazon Review Data 2018 access plus a pipeline, and the ASINs can overlap with ESCI. | Use is optional (S4 subset, S7 scale). The ASIN overlap check is mandatory. |
| WDC-PAVE described only as "a product attribute benchmark" | 24,582 attribute-value pairs, with extraction and normalization targets | Evaluation set for normalization, not the main training source. |
| TREC "already benchmarks full / conceptual substitutes and compatibility-graded complements" | Correct. Its training qrels were also **synthesized from ESCI**, and the corpus overlaps ESCI. | S7 checks for overlap before any training. |
| Model IDs in illustrations "100W USB-C charger" etc. with images | The photos were third-party retailer images and the numbers were illustrative. | No reuse. The demo uses ESCI text. |
| A p95 latency under 200 ms as "an experimental target" | No GPU is visible in WSL (`nvidia-smi` is missing). The machine has 16 logical CPUs and 19 GB RAM. | The latency target is set for the actual serving hardware in S0/S1. The CPU-only serving story leans on the student and the cascade. |

## 9. Core references

1. Reddy et al., 2022. *Shopping Queries Dataset: A Large-Scale ESCI Benchmark for Improving Product Search.* [arXiv:2206.06588](https://arxiv.org/abs/2206.06588) · [Data](https://github.com/amazon-science/esci-data)
2. Zhang et al., 2022. *A Semantic Alignment System for Multilingual Query-Product Retrieval* (KDD Cup 2022 Task 1 winner, nDCG 0.9043). [arXiv:2208.02958](https://arxiv.org/abs/2208.02958)
3. Yang et al., 2022. *MAVE: A Product Dataset for Multi-source Attribute Value Extraction.* WSDM. [arXiv:2112.08663](https://arxiv.org/abs/2112.08663) · [Data](https://github.com/google-research-datasets/MAVE)
4. Merra, Zaidan, Nascimento, 2023. *Improving the relevance of product search for queries with negations.* [Amazon Science](https://www.amazon.science/publications/improving-the-relevance-of-product-search-for-queries-with-negations)
5. Sentence Transformers. *Cross-encoder model distillation.* [sbert.net](https://sbert.net/examples/cross_encoder/training/distillation/README.html). Hofstätter et al., 2020, *Improving Efficient Neural Ranking Models with Cross-Architecture Knowledge Distillation.* [arXiv:2010.02666](https://arxiv.org/abs/2010.02666)
6. TREC Product Search and Recommendations. *Recommendation task instructions.* [trec-product-search.github.io](https://trec-product-search.github.io/recommendations.html)
7. Brinkmann et al., 2024. *Using LLMs for the Extraction and Normalization of Product Attribute Values* (WDC-PAVE). [arXiv:2403.02130](https://arxiv.org/abs/2403.02130)
8. KDD Cup 2022 workshop: accepted papers and slides. [amazonkddcup.github.io](https://amazonkddcup.github.io/)
