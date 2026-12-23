| backend | precision | status | ndcg@10 | delta_ndcg@10 | macro_f1 | scoring_seconds | reason |
| --- | --- | --- | --- | --- | --- | --- | --- |
| pytorch | fp32 | measured | 0.7633085945285633 | 0.0 | 0.40718589824023566 | 1006.053 |  |
| onnxruntime | fp32 | measured | 0.7633085945285633 | 0.0 | 0.40718589824023566 | 1299.223 |  |
| onnxruntime | int8 | measured | 0.7611517317207629 | -0.002157 | 0.4040755883403279 | 948.169 |  |
