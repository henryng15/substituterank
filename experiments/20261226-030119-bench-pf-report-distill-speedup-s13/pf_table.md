P-F `distill_speedup` on Intel(R) Core(TM) Ultra 7 255H · trace 2229d0899854 · seed 13 · split 5e7a0c4ed778

| label | system | rerank_k | embedding_dim | ndcg@10 | recall@100 | p50 | p95 | p99 | cold_start_ms | qps | peak_rss_mb | model_mb | index_size_mb | reference | p95_speedup_vs_reference |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| teacher_b4 | B4 | 50 | 384 | 0.4387072623635364 |  | 5151.5975 | 6356.1182 | 6913.3532 | 6924.3267 | 0.1967 | 14869.557 | 878.203 | 2960.691 | True | 1.0 |
| student_b7 | B7 | 50 | 384 |  |  | 1356.5698 | 1734.5071 | 1909.6712 | 2913.2441 | 0.742 | 15440.744 | 268.362 | 2960.691 | False | 3.665 |

Per-stage warm p50 / p95 / p99 (ms):

| label | retrieve_bm25 | retrieve_dense | fuse | rerank_student | rerank_teacher |
| --- | --- | --- | --- | --- | --- |
| teacher_b4 | 15.3263/25.8965/29.8257 | 50.7579/66.0634/89.6354 | 1.6622/4.0649/5.0874 |  | 5068.4733/6278.3062/6834.7858 |
| student_b7 | 15.2223/24.7374/29.1195 | 51.3122/59.4679/70.8017 | 0.2739/1.122/2.5378 | 1284.8365/1662.3899/1799.2211 |  |
