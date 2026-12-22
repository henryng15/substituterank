# DevSeek · Product and engineering expectations

**NEW · TARGET_ONLY.** The intended product is a small search engine whose builder can answer two questions. Which documents help developers solve their problem? What evidence shows that a model change helps them find those documents sooner?

## Follow one query

Suppose a developer asks “How to prevent a database race condition?” A document about “How to synchronize concurrent PostgreSQL transactions?” is a **positive** because it addresses the same problem. “How to configure a PostgreSQL database connection?” is a **hard negative** if inspection confirms that it only covers connecting. The latter shares words and context with the query but serves a different intent. An unlabeled document can still be relevant. Review close negatives before using them to teach the model.

1. **Prepare the corpus.** The corpus is the collection of documents the system may search. Possible sources include technical guides, duplicate-question datasets, GitHub issues and technical Q&A where the terms permit use. Retain IDs, source URLs, licenses, revisions and content fingerprints. Group exact and near duplicates before splitting queries and labels into training, validation and test sets.
2. **Retrieve candidates.** BM25 scores keyword matches using term rarity, frequency and document length. It is useful for error codes and function names. A bi-encoder separately maps each query and each document to a sequence of numbers called an embedding. Precompute document vectors, then retrieve those closest to the query vector when users search by meaning.
3. **Train the model.** Start with a pretrained model that has learned general language patterns. Contrastive learning uses a loss function to adjust weights so a query moves closer to its positive and farther from negatives. A batch containing multiple pairs supplies extra comparisons, although one query’s positive can also be relevant to another query in that batch. Watch validation metrics for overfitting when training loss falls but generalization gets worse.
4. **Merge candidates.** BM25 and dense retrieval can each miss relevant documents. Reciprocal rank fusion adds contributions based on the rank of the same document ID in each list. This handles the difference between their raw score scales. Compare each branch on its own to establish what fusion adds.
5. **Rerank the shortlist.** A cross-encoder reads the query and one document together, allowing it to distinguish details such as preventing a race and recovering from one. Each pair costs an additional scoring pass. Start with a pretrained reranker on the first part of the list. Try supervised fine-tuning only when labels and compute permit.
6. **Return results and learn from errors.** A command-line interface (CLI) or small API returns titles and source URLs. Independent relevance labels reveal whether the right document reached the candidate set and where it ranked. After the MVP, consider collecting explicit, anonymized feedback and checking for bias from display position before treating it as a label. Evaluate each retraining run offline.

## Requirements and scope

| Category | Design requirement |
|---|---|
| Core functionality | Ingest a small licensed corpus. Run BM25, pretrained dense and fine-tuned dense retrieval separately. Try hybrid search and reranking. Return unique IDs and URLs that can be traced to their sources. |
| Nonfunctional requirements | Reproduce a run with pinned versions and configuration on a documented machine. Bound input length, candidate count and rerank time. Reject incompatible model/index pairs. Record errors, fallback frequency and tail latency by workload. |
| MVP | One domain, one small bi-encoder, exact search, an offline index and a CLI or API. Demonstrate relevance, state assumptions, show failures and exercise fallback. |
| Stretch | A larger corpus, approximate nearest-neighbor search (ANN), incremental indexing, versioned publication, an automated regression gate, opt-in feedback, ONNX Runtime, or a Go API if profiling warrants it. |
| Out of scope | An answer-generating chatbot, a custom HNSW graph for approximate vector lookup, a custom inference scheduler, online learning and a collection of MVP microservices. |

## Choose tools by the question they answer

| Candidate tool | Value and simpler alternatives | Evidence to collect later |
|---|---|---|
| Python and a BM25 library | Keep the data interface and experiments in one language. An independent keyword baseline exposes exact matches lost by the model. Consider OpenSearch if a standalone search service becomes necessary. | An error-code fixture with the expected document ID, tokenizer configuration and parameters. |
| PyTorch with Transformers or Sentence Transformers | Update weights and save training configuration. A wrapper reduces repeated setup. A custom training loop is useful when the loss or negative sampler requires direct control. | Run configuration, seed, model revision, checkpoint choice on validation and error analysis. |
| Exact vector search, then FAISS if warranted | Matrix multiplication is an easily checked reference on a small collection. An exact or approximate FAISS index may reduce lookup time as the corpus grows. | Expected rankings on known vectors, distance and normalization settings, overlap with exact results. |
| Python CLI/API and a conventional runtime | Direct model calls keep the search-quality experiment simple. A small UI is optional. A switch to Go or ONNX needs a specific bottleneck. | A query demo linking to sources, stage timings and a fallback test. |

## Trade-offs to explain in a review

- A model can improve paraphrase retrieval while losing rare function names. Analyze query groups and compare with **both** pretrained dense retrieval and BM25. Better candidate recall gives the reranker more relevant documents to work with. It can only promote documents that reached its input.
- Increasing K makes the cross-encoder score more pairs. A curve of NDCG@10 against p95 latency shows which choices are worthwhile on the benchmark machine. Exact search requires more comparisons as the corpus grows. ANN trades some recall for speed and typically uses additional memory for its index.
- A new model can produce embeddings in a different space even when dimensions match. Serving old document vectors with that model is a release failure worth testing. A test set full of near copies of training queries can also flatter a model that performs poorly on new topics.
- The builder should be able to defend the labeling criteria, leakage-resistant split, negative sampler, ablation that isolates each stage and scope reductions for limited CPU or RAM. A failing query and a reproducible artifact make each decision concrete.

## Learning sequence and deliverables

Rank a few documents for one query by hand. Calculate recall and reciprocal rank before using an evaluator. Compare keyword and vector results on that example, change a negative, and inspect training loss and validation metrics. Finally, trace a request, limit K and disable the reranker. Use the [benchmark plan](BENCHMARK_PLAN.md) to freeze the protocol before the final test.

D4 should deliver a reproducible demo, dataset provenance and splits, at least one actual fine-tuning run, a relevance and serving-cost comparison, model and data cards, and tests. The targets of 500K+ documents, a Recall@100 increase from 74% to 91% and an NDCG@10 increase from 0.61 to 0.79 are **TARGET_ONLY**. Missing labels and a public corpus limit conclusions about real developers. The four bullets, alternatives and conditions for using them appear in the [claims record](CLAIMS.md).

## Candidate claims to compare with the deliverables

**CONCEPTUAL TARGET — NOT FOR SUBMISSION.** Each sentence describes an untested hypothesis.

- **DS-T1 · TARGET_ONLY** — Built and deployed a neural search platform indexing **500K+ technical documents**, integrating hybrid lexical and semantic retrieval with multi-stage neural ranking.
- **DS-T2 · TARGET_ONLY** — Fine-tuned a domain-specific bi-encoder using contrastive learning and hard-negative mining, improving **Recall@100 from 74% to 91%** over a lexical baseline.
- **DS-T3 · TARGET_ONLY** — Developed a cross-encoder ranking pipeline, improving **NDCG@10 from 0.61 to 0.79** on held-out technical queries through supervised relevance learning.
- **DS-T4 · TARGET_ONLY** — Built automated model evaluation and feedback pipelines, validating retrieval quality and detecting ranking regressions before model deployment.

Verify deployment, supervised learning and feedback against the artifact for each claim before using the wording. [Evidence requirements](CLAIMS.md)
