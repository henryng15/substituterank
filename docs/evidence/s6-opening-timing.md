# S6 opening: timing and where it runs (D-043)

Measured 2026-12-25 UTC. No test split was read: each system ran on 50 validation queries (seed 13, `random.Random(13)`
sample of 51 validation query IDs, the first one a warm-up), the way the opening calls it:

- P-A ranks the small-version judged list.
- P-B retrieves top 100 from the full catalog.
- P-C computes ESCI probabilities on the large-version judged list.

Script: [`s6-opening-timing/time_system.py`](s6-opening-timing/time_system.py). Raw results:
[`s6-opening-timing/local-cpu/`](s6-opening-timing/local-cpu/) and
[`s6-opening-timing/kaggle-t4/`](s6-opening-timing/kaggle-t4/). Freeze record:
`experiments/20261225-062712-eval-final-freeze-s13/freeze.json`. The validation queries averaged 6.9 small-version and
18.2 large-version candidates.

## Hardware

- **Local:** Intel Core Ultra 7 255H, 16 logical CPUs, 19.5 GB RAM, WSL2, CPU only. The frozen configs use 6 threads.
- **Kaggle:** a batch session with 2× Tesla T4 (one is used), 4 CPUs and 31 GB RAM. The environment is the pinned
  lock: Python 3.12, torch 2.16.0 (CUDA build), transformers 5.27.1, faiss-cpu 1.16.1, numpy 2.5.5. Only the
  rerankers run on the GPU (`--device cuda`). The dense query encoder, FAISS and BM25 stay on the CPU.

## Seconds per query (mean of 50)

| System | P-A local | P-B local | P-C local | P-A Kaggle | P-B Kaggle | P-C Kaggle | Peak RSS (Kaggle) |
|---|---|---|---|---|---|---|---|
| B0 | 0.0007 | 0.0145 | — | 0.0005 | 0.0259 | — | 7.5 GB |
| B1 | 0.1621 | 0.6796 | — | 0.0249 | 0.2661 | — | 7.7 GB |
| B2 | 0.1749 | 0.5552 | — | 0.0252 | 0.2649 | — | 7.6 GB |
| ExpB | 0.1411 | 0.5692 | — | 0.0240 | 0.2637 | — | 7.7 GB |
| B3 | 0.1494 | 0.6759 | — | 0.0250 | 0.2654 | — | 7.7 GB |
| B4 | 1.7056 | 9.8671 | 4.3889 | 0.1391 | 1.2198 | 0.3677 | 16.9 GB |
| B7 | 0.9171 | 4.2562 | 1.7946 | 0.0349 | 0.4412 | 0.0752 | 16.5 GB |
| B8 | 0.9210 | 4.3410 | 1.8470 | 0.0360 | 0.4481 | 0.0764 | 16.4 GB |

On Kaggle every reranker loaded on `cuda`, and no stage was refused (`refused: {}` in each JSON).

## Opening estimate

The opening covers these queries:

- 22,458 `test_official` queries for P-A, P-B and P-C.
- 1,778 `test_unseen_product` queries for P-E.
- 650 challenge items for P-D.

P-E and P-D are costed at the P-A rate, so the estimate is an upper bound. Each system loads twice. The estimate is
**209.9 h on the local CPU** and **25.5 h on Kaggle** (B4 10.9 h, B7 3.6 h, B8 3.5 h, B0–B3 7.5 h together).

## Sessions

A Kaggle session ends after 12 h, and at most two GPU batch sessions run at once ("Maximum batch GPU session count
of 2 reached"). B4 at 10.9 h is too close to the 12 h limit, so its protocols are split across two sessions. Each
session is one `final_eval open` run under the same frozen hash:

| Session | Kaggle | Systems | Protocols | Device | Estimate |
|---|---|---|---|---|---|
| g1 | GPU | B4 | P-B | cuda | ~7.6 h |
| g2 | GPU | B7, B8 | all | cuda | ~7.1 h |
| g3 | GPU (after a slot frees) | B4 | P-A, P-C, P-D, P-E | cuda | ~3.3 h |
| c1 | CPU | B0, B1, B2 | all | cpu | ~3.9 h |
| c2 | CPU | ExpB, B3 | all | cpu | ~3.7 h |

Each session ends `partial`. A last local run then builds the reports without evaluating anything:
`final_eval open … --resume <the five run folders>`. Session script:
[`s6-opening-timing/kaggle_session.py`](s6-opening-timing/kaggle_session.py).
