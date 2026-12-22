# DevSeek · Offline indexing and online search share a model and indexes

**TARGET DESIGN · NEW.** During indexing, DevSeek can read the entire corpus once and store its document embeddings. While a developer waits for results, it only needs to encode the query, retrieve candidates and rerank a shortlist. One Python program can support both paths in separate runs.

![DevSeek target architecture showing model and index preparation separately from the online query path](diagrams/architecture.svg)

[Editable D2 source](diagrams/architecture.d2)

```mermaid
flowchart TB
  subgraph OFF["OFFLINE · Prepare data, model and indexes"]
    SRC["Licensed documents"] --> CLEAN["Clean and deduplicate"]
    CLEAN --> SPL["Split query and label groups"]
    SPL -->|Training and validation| TRAIN["Fine-tune and select checkpoint"]
    TRAIN --> MOD["Versioned model and tokenizer"]
    CLEAN --> LEX["BM25 index"]
    MOD --> EMB["Encode documents"]
    CLEAN --> EMB
    EMB --> VEC["Vector index"]
  end
  subgraph ON["ONLINE · Answer one query"]
    USER["Developer"] --> API["Search API / CLI"]
    API --> BM["Keyword lookup"]
    API --> QE["Encode query"]
    QE --> NN["Vector lookup"]
    BM --> F["Fuse lists and deduplicate IDs"]
    NN --> F
    F --> R["Rerank top K"]
    R --> OUT["Ranked source links"]
    F -. reranker timeout .-> OUT
  end
  LEX --> BM
  MOD --> QE
  VEC --> NN
  SPL -->|Independent labels per split| EVAL["Offline evaluation"]
  OUT -->|Rankings| EVAL
  OUT -. optional .-> FB["Reviewed opt-in feedback"]
  FB -. future training round .-> TRAIN
```

## Data and state

| Boundary | Proposed interface | Failure to detect |
|---|---|---|
| Source → corpus | Each document has an ID, text, URL, revision, license and duplicate group. Relevance labels map a query ID to a document ID and relevance grade. | Duplicate IDs or broken links compromise evaluation. Exclude data without usage rights before indexing. |
| Dataset → training | Training uses labels to update weights. Validation selects the checkpoint and K. Freeze the test split before tuning. | A duplicate-question cluster spanning train and test leaks answers. Reserve the test set for the final evaluation. |
| Builder → search | **Design recommendation.** Store the corpus revision, tokenizer, model, vector dimensions, normalization, distance metric, ID mapping and paths to both indexes in a manifest. | Check compatibility at startup. Switch the model and matching vectors together. If a new bundle fails to load, retain the most recent valid bundle when available. |
| Search → user | Accept a query and bound the input length and result count. Return ranked IDs, titles, URLs and fallback status. | Reject empty or oversized input, record skipped invalid IDs and return an explicit error if no search path is usable. |

The model, indexes and ID mapping persist across runs. The query embedding, candidate list, deadline and reranking scores live for one request. Control decisions include startup bundle selection, the limit on K and fallback. D5 could build a release in staging, validate it, switch the release pointer and keep the old bundle available to in-flight requests.

## A successful request

A question about a race condition goes through both branches. BM25 looks up database-related tokens. The model revision that built the document index locates vectors close to the idea of preventing two transactions from updating data at the same time. Fusion merges the lists by ID and retains strong candidates. The cross-encoder scores each query–document pair and can promote an atomic-update guide above a connection tutorial. Developers receive source links they can inspect. The illustrative **DS-T8 · TARGET_ONLY** configuration starts with about 500K documents, retrieves about 100 candidates, reranks 20 and returns 10. Smaller values may be appropriate on a CPU.

## Slow or failed stages

If the reranker misses its deadline, return the fused order and mark the result degraded. If dense search cannot load a compatible bundle but the lexical index is valid, return BM25 results. Record the fallback type, error rate and time spent waiting. If both branches fail, return an API error and count the request as failed in evaluation. **Design recommendation.** Reserve part of the latency budget for sending the response and test these paths by deliberately delaying the reranker.

Bound the size of externally supplied documents and queries. Keep source URLs separate from free-form content when constructing links. Retain raw queries or feedback only with a defined purpose, appropriate usage rights and a retention period. A top-ranked result may earn a click simply because it appears first. If feedback enters a later training round, review the labels, check for duplicates and keep the test set independent. Offline evaluation can compare results with labels before the product has users.
