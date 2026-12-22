# DevSeek · Finding technical documents by intent

**NEW · P1 · Applied AI/ML · D0 has yet to start.** DevSeek is a planned search tool for software developers. It returns links to sources, ranked by relevance.

A developer asks “How to prevent a database race condition?” and wants to read about atomic updates or concurrent transactions. A PostgreSQL connection guide might share several keywords yet offer little help. The builder’s first task is to capture that distinction in relevance labels, then test whether the model retrieves the right documents for questions it has never seen.

| Reading order | Purpose |
|---|---|
| 1. [Product expectations](IDEAL_EXPECTATIONS.md) | Understand embeddings, retrieval and ranking, then choose a manageable scope. |
| 2. [Architecture](ARCHITECTURE.md) | Follow a document from ingestion to search results, including what happens when a model fails. |
| 3. [Build plan](BUILD_PLAN.md) | Start D0 when requested. DevSeek is independent of TensorServe. |
| 4. [Benchmark plan](BENCHMARK_PLAN.md) | Fix the data splits, baselines and measurement protocol before tuning. |

DevSeek owns **search result quality**. A conventional inference runtime is sufficient for its demo. TensorServe is a separate project with no shared code, models or data. Using EpochFlow for offline indexing can wait until the DevSeek demo runs independently. [overview](../OVERVIEW.md) · [Build roadmap](../ROADMAP.md)
