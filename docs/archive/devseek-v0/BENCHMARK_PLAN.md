# DevSeek · Measuring relevance and the cost of a query

**Planned benchmark · No measurements yet.** The decision is whether fine-tuning, hybrid retrieval and reranking earn a place in the default configuration. Measure finding a relevant document in the candidate pool separately from moving it toward the top.

## Workload and protocol

1. Choose a licensed technical corpus and query–document relevance judgments. The brief suggests BEIR’s CQADupStack as an evaluation candidate. In D0, verify permitted use, revision, label coverage and available splits. Choose a separate training source and check for overlap. If sampling the corpus, record the selection rule, keep the ID mapping and ensure relevant documents remain for queries included in the metrics. [Proposed dataset](https://huggingface.co/datasets/BeIR/cqadupstack)
2. Freeze the corpus snapshot, duplicate and near-duplicate groups, query IDs and relevant document IDs across train, development and test splits. Keep duplicate-question clusters together even if URLs or formatting differ. Specify which documents the system may index for evaluation and which labels training can see. Break results down by technical domain, rare error code or symbol, and paraphrase. Count the samples in each group.
3. Use development data to choose tokenizer, model revision, checkpoint, candidate pool size, fusion parameters, timeout, normalization and distance metric. Freeze these choices before opening the final test. If a change follows inspection of the test, label the analysis exploratory and reserve a new holdout for the next conclusion.
4. Record actual CPU/GPU, RAM, OS, thread count, batch size, precision, tokenizer, embedding dimension, index settings, model and corpus hashes, seed and command. **Experimental recommendation.** Run at least three independent performance trials per configuration, with the same warmup query count. Vary execution order and report cold starts separately from warm latency. Try multiple training seeds if compute allows. State the limitation if only one seed runs. Save per-query results for paired checks.
5. Use the same corpus, queries, hardware, parallelism and output limits for comparable alternatives. When introducing ANN, keep embeddings fixed and use exact search as the reference. For online performance, reuse the same arrival trace and query lengths. Record duration, concurrency, requests sent, responses, errors, timeouts and fallbacks. Specify whether clients are open-loop (send on a schedule) or closed-loop (wait for a response). Report indexing and serving throughput separately.

## Experiments

| Comparison | Hold constant | Question and report |
|---|---|---|
| BM25 vs. pretrained dense exact | Corpus, labels, queries and K | Which exact matches or paraphrases are missed? Report Recall@100, MRR and NDCG@10 by group, with examples of wins and losses. |
| Pretrained vs. fine-tuned exact | Same base model, inputs, tokenizer/distance metric where applicable, and K selection rule | What does training add over the pretrained model? Record training time, loss, development/test quality and paired changes. |
| BM25, dense, hybrid fusion | Same two indexes, output budget and dense checkpoint | How many additional positives does fusion bring into the top 100? Report overlap between lists and the effect on tail latency. |
| Fusion vs. fusion + reranker | Same candidates and queries. Vary rerank K on development data. | At each K, how much NDCG or MRR does reranking gain and how many milliseconds does it cost? If training the cross-encoder, compare against its pretrained version. |
| Exact vs. ANN, if size warrants | Same embeddings, distance metric, machine and queries | Measure overlap with exact top K, relevance against labels, latency, RAM and build time. Label-based recall and agreement with exact neighbors answer different questions. |

## Metric definitions

- **Recall@100** counts the labeled relevant documents in the top 100, divided by all labeled relevant documents for that query, then averages across queries. **MRR** averages the reciprocal rank of the first relevant document. A query with no hit within the evaluation window contributes zero to MRR. Record the cutoff.
- **NDCG@10** sums gains by relevance grade, discounts lower ranks and divides by the score of the ideal top ten. Specify the gain and discount functions, how queries without positives are handled and how unjudged documents are treated. Check the evaluator against a perfect ordering, reversed ordering, an empty list and duplicate IDs.
- **Latency** is the client-observed time in milliseconds from request to receipt of all top links. Report p50/p95/p99, the time by which 50/95/99% of observations finish. Record queue wait if present, encoding, lookup, fusion, reranking and the fraction degraded. **QPS** counts completed queries per second. Specify successful or total completions. Use all submitted requests as the denominator for error and timeout rates. Concurrent clients measure the number of clients active during the run.
- **Preparation cost** includes training and build time in seconds or minutes, ingestion throughput in documents/s, unique document IDs, index size and peak RAM. For incremental indexing, time from receipt of the same set of changes until the updated results are searchable. Check inserts, updates and deletions against the same starting snapshot.
- Estimate uncertainty from paired per-query differences. Optionally bootstrap by query or related group. Report sample sizes and variation between runs. Attributing a gain to a single stage requires an ablation changing only that stage. Incomplete labels, limited languages or domains, and small tail-latency samples constrain conclusions.

## Illustrative figures from the brief

| ID | Example or hypothesis | Interpretation |
|---|---|---|
| DS-T1 | 500K+ technical documents | TARGET_ONLY. Count unique IDs after cleaning. The MVP can use a smaller corpus. |
| DS-T2 | Recall@100 increases from 74% to 91% against lexical retrieval | TARGET_ONLY. Include a pretrained comparison to isolate the effect of fine-tuning. |
| DS-T3, DS-T5 | NDCG@10 of 0.61 for BM25 → 0.67 for pretrained dense → 0.74 for fine-tuned dense → 0.79 for hybrid + rerank | TARGET_ONLY. These fictional values may increase, stay flat or fall in a real benchmark. A full-pipeline change cannot isolate the reranker’s contribution. |
| DS-T4 | Feedback, evaluation and a pre-release regression gate | TARGET_ONLY. Test the gate with a deliberate regression. Establish feedback provenance before claiming actual feedback. |
| DS-T6 | Incremental indexing from 12 min to 48 sec | TARGET_ONLY, optional. Record changed document count, publication method, baseline and equivalence requirement. |
| DS-T7 | 100 concurrent clients | TARGET_ONLY, synthetic load. Record actual QPS, p95/p99, duration, errors and resource use. |
| DS-T8 | About 500K docs → about 100 candidates → rerank 20 → return top 10 | TARGET_ONLY, example configuration. The reranker’s input pool bounds final recall. |

The eventual report should include the question, dataset/model revisions, reproduction command, environment, metrics with units and sample counts, locations of raw per-query results and latency traces, correctness tests, error examples, costs and the decision to keep or drop the change. Preserve negative and inconclusive results. Evidence of adoption requires a source beyond a load test. [claims requirements](CLAIMS.md)
