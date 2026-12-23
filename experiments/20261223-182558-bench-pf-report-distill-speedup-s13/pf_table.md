P-F `distill_speedup` on Intel(R) Core(TM) Ultra 7 255H · trace 2229d0899854 · seed 13 · split 5e7a0c4ed778

| label | system | rerank_k | embedding_dim | ndcg@10 | recall@100 | p50 | p95 | p99 | cold_start_ms | qps | peak_rss_mb | model_mb | index_size_mb | reference | p95_speedup_vs_reference |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| teacher_b4 | B4 | 50 | 384 | 0.4387072623635364 |  | 5308.355 | 6325.8812 | 6579.8282 | 5773.583 | 0.1905 | 14787.584 | 878.203 | 2960.691 | True | 1.0 |
| student_b7 | B7 | 50 | 384 |  |  | 1350.5944 | 1745.2016 | 1825.0379 | 1486.2868 | 0.7428 | 15362.109 | 268.362 | 2960.691 | False | 3.625 |

Per-stage warm p50 / p95 / p99 (ms):

| label | retrieve_bm25 | retrieve_dense | fuse | rerank_student | rerank_teacher |
| --- | --- | --- | --- | --- | --- |
| teacher_b4 | 15.6695/24.7645/28.6864 | 59.5402/75.7922/89.8814 | 0.9345/1.8218/3.6115 |  | 5221.569/6257.8892/6498.7623 |
| student_b7 | 14.2077/23.7781/27.2731 | 52.6985/65.1254/87.3491 | 0.2452/0.3576/0.4944 | 1282.2228/1670.736/1744.4361 |  |
