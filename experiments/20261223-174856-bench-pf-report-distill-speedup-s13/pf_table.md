P-F `distill_speedup` on Intel(R) Core(TM) Ultra 7 255H · trace 2229d0899854 · seed 13 · split 5e7a0c4ed778

| label | system | rerank_k | embedding_dim | ndcg@10 | recall@100 | p50 | p95 | p99 | cold_start_ms | qps | peak_rss_mb | model_mb | index_size_mb | reference | p95_speedup_vs_reference |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| teacher_b4 | B4 | 50 | 384 | 0.4387072623635364 |  | 5069.7069 | 6349.1029 | 6795.3765 | 10163.8778 | 0.1962 | 14731.53 | 878.203 | 2960.691 | True | 1.0 |
| student_b7 | B7 | 50 | 384 |  |  | 1375.733 | 1764.3316 | 1841.8659 | 3531.5608 | 0.7393 | 14644.191 | 268.362 | 2960.691 | False | 3.599 |

Per-stage warm p50 / p95 / p99 (ms):

| label | retrieve_bm25 | retrieve_dense | fuse | rerank_student | rerank_teacher |
| --- | --- | --- | --- | --- | --- |
| teacher_b4 | 14.9936/25.5829/28.8874 | 50.3485/62.4636/78.3739 | 5.578/11.552/15.6343 |  | 4996.7192/6270.9737/6715.0258 |
| student_b7 | 14.8629/24.7041/28.841 | 53.0091/62.883/79.1751 | 0.4497/0.8088/1.0412 | 1313.2222/1689.7439/1774.3403 |  |
