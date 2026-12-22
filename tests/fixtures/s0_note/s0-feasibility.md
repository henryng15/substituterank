# S0 feasibility note (fixture)

Hand-made note in the real note's format, used by the gate tests. Not a measurement.

## Environment

| Item | Value | Run ID |
| --- | --- | --- |
| CPU | Example CPU, 16 logical | 20261221-120000-data-hardware-probe-s13 |
| RAM | 19 GB | 20261221-120000-data-hardware-probe-s13 |
| GPU | no GPU visible | 20261221-120000-data-hardware-probe-s13 |
| Python pin | >=3.12,<3.13 | 20261221-120000-data-hardware-probe-s13 |
| PyTorch wheel, local CPU | cp312 CPU wheel resolves | 20261221-120000-data-hardware-probe-s13 |
| PyTorch wheel, RunPod CUDA image | cp312 CUDA 12 wheel resolves | 20261221-120000-data-hardware-probe-s13 |
| FAISS wheel, local CPU | faiss-cpu cp312 wheel resolves | 20261221-120000-data-hardware-probe-s13 |
| FAISS wheel, RunPod CUDA image | faiss-cpu cp312 wheel resolves | 20261221-120000-data-hardware-probe-s13 |

## Licenses

| Asset | License | URL | Status | Download |
| --- | --- | --- | --- | --- |
| ESCI | Apache-2.0 | https://github.com/amazon-science/esci-data | confirmed | allowed |
| BAAI/bge-small-en-v1.5 | MIT | https://huggingface.co/BAAI/bge-small-en-v1.5 | confirmed | allowed |
| microsoft/deberta-v3-base / -small | MIT | https://huggingface.co/microsoft/deberta-v3-base | confirmed | allowed |
| cross-encoder/ms-marco-MiniLM-L-12-v2 | Apache-2.0 | https://huggingface.co/cross-encoder/ms-marco-MiniLM-L-12-v2 | confirmed | allowed |
| MAVE / Amazon Review Data 2018 | CC-BY-4.0 labels; review data on request | https://github.com/google-research-datasets/MAVE | unconfirmed | blocked |
| WDC-PAVE | see source | https://webdatacommons.org/ | unconfirmed | blocked |
| TREC Product Search | see source | https://trec-product-search.github.io/ | unconfirmed | blocked |

## US counts

| Version | Split | Measure | Measured | Published | Difference | Run ID |
| --- | --- | --- | --- | --- | --- | --- |
| reduced | all | queries | 5 | 29,844 | -29,839 | 20261221-120500-data-s0-profile-s13 |

## Labels

| Version | Split | E | S | C | I | Run ID |
| --- | --- | --- | --- | --- | --- | --- |
| large | train | 6 | 2 | 1 | 3 | 20261221-120500-data-s0-profile-s13 |

## Sources

| Source | US queries | Run ID |
| --- | --- | --- |
| behavioral | 2 | 20261221-120500-data-s0-profile-s13 |

## Storage

| Item | Value | Run ID |
| --- | --- | --- |
| Embedding storage (7 × 384 × 4 bytes) | 10,752 bytes | 20261221-120500-data-s0-profile-s13 |

## Budgets

| Item | Value | Status |
| --- | --- | --- |
| Pilot | 100,000 pairs ÷ batch 32 = 3,125 steps per epoch; hours = steps × s/step ÷ 3600 | TARGET_ONLY |

## Latency budget

| Item | Value | Hardware run ID | Status |
| --- | --- | --- | --- |
| L | 200 ms p95 | 20261221-120000-data-hardware-probe-s13 | TARGET_ONLY |

## Compute

GPU training runs on RunPod from S2 (D-011, D-013). Local CPU covers S0–S1.

| Question | Owner epic | Status |
| --- | --- | --- |
| O-13 | E03 | open |
| O-14 | E03 | open |

## S1 decisions

| Question | Owner answer |
| --- | --- |
| O-03 | Core + Full (D-018) |
| O-09 | Local MLflow (D-017) |
| OQ-1 | No cut (D-018) |
| OQ-9 | Bands approved |
