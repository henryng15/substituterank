# S0 feasibility note

**Status: S0 done on 2026-12-22; the owner approved the S1 scope (D-015 … D-019).** Story 1.1 of
[E01](../bmad/initiative-substituterank/tickets/epic-data-foundation-and-splits/epic-data-foundation-and-splits.md).
Every measured number cites the run ID of its record in `experiments/<run_id>/run.json`.
Evidence label for the measured rows: MEASURED. Gate: `uv run pytest -m "gate and needs_data" tests/gates/test_s0_note.py`.

Reproduce:

```bash
uv sync --extra tracking
uv run python -m substituterank.common.hardware --experiments experiments
uv run python -m substituterank.data_processing.download --config configs/data.yaml --approved-by "owner 2026-12-21 (D-015)"
uv run python -m substituterank.data_processing.s0_profile --config configs/data.yaml
```

## Environment

| Item | Value | Run ID |
| --- | --- | --- |
| CPU | Intel(R) Core(TM) Ultra 7 255H, 16 logical CPUs | 20261222-035248-data-hardware-probe-s13 |
| RAM | 19.5 GB | 20261222-035248-data-hardware-probe-s13 |
| Free disk | 828.0 GB | 20261222-035248-data-hardware-probe-s13 |
| OS and kernel | Linux 6.18.58.1-microsoft-standard-WSL2 (WSL2) | 20261222-035248-data-hardware-probe-s13 |
| GPU | no GPU visible (`nvidia-smi` not found in WSL; any Windows-host GPU is not passed through) | 20261222-035248-data-hardware-probe-s13 |
| Python pin | >=3.12,<3.13 | 20261222-035248-data-hardware-probe-s13 |
| PyTorch wheel, local CPU | torch 2.16.0+cpu resolves for cp312 x86_64-manylinux_2_28 | 20261222-035307-data-wheel-check-s13 |
| PyTorch wheel, RunPod CUDA image | torch 2.11.0+cu128 resolves for cp312 x86_64-manylinux_2_28 | 20261222-035307-data-wheel-check-s13 |
| FAISS wheel, local CPU | faiss-cpu 1.16.1 resolves for cp312 | 20261222-035307-data-wheel-check-s13 |
| FAISS wheel, RunPod CUDA image | faiss-cpu 1.16.1 (same wheel; exact and HNSW search run on CPU, GPU FAISS not needed) | 20261222-035307-data-wheel-check-s13 |

The probe ran with Python 3.12.3 inside the project environment.

## Licenses

Checked 2026-12-22 from the public repository and model-card metadata. Nothing but ESCI was downloaded.

| Asset | License | URL | Status | Download |
| --- | --- | --- | --- | --- |
| ESCI (Shopping Queries Dataset) | Apache-2.0 (GitHub license API) | https://github.com/amazon-science/esci-data | confirmed | allowed (D-015, done) |
| BAAI/bge-small-en-v1.5 | MIT (model card) | https://huggingface.co/BAAI/bge-small-en-v1.5 | confirmed | allowed when E02 needs it |
| microsoft/deberta-v3-base / -small | MIT (model cards) | https://huggingface.co/microsoft/deberta-v3-base | confirmed | allowed when E04 needs it |
| cross-encoder/ms-marco-MiniLM-L-12-v2 | Apache-2.0 (model card; the canonical id is now `cross-encoder/ms-marco-MiniLM-L12-v2`) | https://huggingface.co/cross-encoder/ms-marco-MiniLM-L12-v2 | confirmed | allowed when E06 needs it |
| MAVE / Amazon Review Data 2018 | not asserted by the GitHub license API; product text needs Amazon Review Data access | https://github.com/google-research-datasets/MAVE | unconfirmed | blocked (O-06) |
| WDC-PAVE | not checked yet | https://webdatacommons.org/ | unconfirmed | blocked |
| TREC Product Search | not checked yet | https://trec-product-search.github.io/ | unconfirmed | blocked |

## Raw snapshot (CT-01)

Source `https://github.com/amazon-science/esci-data` at revision `7916cdf6ab75a462e77f20ab40428a10923998d5`, downloaded 2026-12-22T03:53:15Z,
approved by "owner 2026-12-21 (D-015)". The manifest is `data/raw/MANIFEST.json` (git-ignored with the data).

| File | SHA-256 | Bytes | Rows |
| --- | --- | --- | --- |
| `shopping_queries_dataset_examples.parquet` | `4a735b693b4a424a6fc67f5be6e4c811495c488bbf66d02a602d308b2744263a` | 51,286,808 | 2,621,288 |
| `shopping_queries_dataset_products.parquet` | `25124442d064d64b26f74082d6fa09438d679efc0c183cf28d19064a2b65a265` | 1,108,857,465 | 1,814,924 |
| `shopping_queries_dataset_sources.csv` | `a5fed8ecc016443de40bf3c63098f0e3f23bbe4daa4236f1c38b8c3184778c50` | 1,682,802 | 130,652 |

## US counts

| Version | Split | Measure | Measured | Published | Difference | Run ID |
| --- | --- | --- | --- | --- | --- | --- |
| reduced | all | queries | 29,844 | 29,844 | 0 | 20261222-035349-data-s0-profile-s13 |
| reduced | all | judgments | 601,354 | 601,354 | 0 | 20261222-035349-data-s0-profile-s13 |
| reduced | train | queries | 20,888 | 20,888 | 0 | 20261222-035349-data-s0-profile-s13 |
| reduced | train | judgments | 419,653 | n/a | n/a | 20261222-035349-data-s0-profile-s13 |
| reduced | test | queries | 8,956 | 8,956 | 0 | 20261222-035349-data-s0-profile-s13 |
| reduced | test | judgments | 181,701 | n/a | n/a | 20261222-035349-data-s0-profile-s13 |
| large | all | queries | 97,345 | 97,345 | 0 | 20261222-035349-data-s0-profile-s13 |
| large | all | judgments | 1,818,825 | 1,818,825 | 0 | 20261222-035349-data-s0-profile-s13 |
| large | train | queries | 74,888 | 74,888 | 0 | 20261222-035349-data-s0-profile-s13 |
| large | train | judgments | 1,393,063 | n/a | n/a | 20261222-035349-data-s0-profile-s13 |
| large | test | queries | 22,458 | 22,458 | 0 | 20261222-035349-data-s0-profile-s13 |
| large | test | judgments | 425,762 | n/a | n/a | 20261222-035349-data-s0-profile-s13 |
| large | all locales | judgments | 2,621,288 | 2,621,738 (README text) / 2,621,288 (README table sum) | -450 | 20261222-035349-data-s0-profile-s13 |

Distinct `split` values: test, train; public test split present: False.

## Labels

| Version | Split | E | S | C | I | Run ID |
| --- | --- | --- | --- | --- | --- | --- |
| reduced | train | 181,819 | 147,628 | 19,090 | 71,116 | 20261222-035349-data-s0-profile-s13 |
| reduced | test | 79,708 | 63,563 | 8,099 | 30,331 | 20261222-035349-data-s0-profile-s13 |
| large | train | 970,210 | 274,259 | 29,127 | 119,467 | 20261222-035349-data-s0-profile-s13 |
| large | test | 277,348 | 95,054 | 10,922 | 42,438 | 20261222-035349-data-s0-profile-s13 |

## Sources

| Source | US queries | Run ID |
| --- | --- | --- |
| behavioral | 1,253 | 20261222-035349-data-s0-profile-s13 |
| negations | 2,899 | 20261222-035349-data-s0-profile-s13 |
| nlqec | 169 | 20261222-035349-data-s0-profile-s13 |
| other | 88,774 | 20261222-035349-data-s0-profile-s13 |
| parse_pattern | 4,250 | 20261222-035349-data-s0-profile-s13 |

## Storage

| Item | Value | Run ID |
| --- | --- | --- |
| Unique US products | 1,215,854 | 20261222-035349-data-s0-profile-s13 |
| Embedding storage (1,215,854 × 384 × 4 bytes) | 1,867,551,744 bytes (1.74 GiB) | 20261222-035349-data-s0-profile-s13 |

Observations:

- Every published US query and judgment count is reproduced exactly (difference 0).
- Published discrepancy 1: the README text says 2,621,738 judgments over all locales; the file holds
  2,621,288, which equals the README table sum. We use the file and cite the table sum.
- Published discrepancy 2: the KDD Cup used public and private test sets, but the released `split`
  column holds only `train` and `test`. There is no separate public test split.
- US queries carry no `price_pattern` source, and 169 carry `nlqec`. ESCI has no price field (O-05).
- Tooling note: the first profile run (20261222-035335, same counts) could not mirror to MLflow,
  because MLflow 3 refuses the plain `./mlruns` file store. Its `run.json` stayed complete (E01-REQ-16).
  The run folder was deleted, the backend moved to `sqlite:///mlruns/mlflow.db`, and the profile was rerun.
- E is the largest class and C the smallest in every split (C is 1.4–2.6 % of judgments).

## Budgets

| Item | Value | Status |
| --- | --- | --- |
| Pilot | 100,000 pairs ÷ effective batch 32 = 3,125 steps per epoch; hours = steps × s/step ÷ 3600 | TARGET_ONLY |
| Embedding storage | 1.74 GiB of float32 vectors for the full US catalog (see Storage); fits in 19 GB RAM | MEASURED |

Seconds per step is measured in the S2 smoke run (E03 story 1).

## Latency budget

| Item | Value | Hardware run ID | Status |
| --- | --- | --- | --- |
| L | 200 ms p95 (working value, BENCHMARK_PLAN §3) | 20261222-035248-data-hardware-probe-s13 | TARGET_ONLY |

The owner confirms or replaces L by the end of S1 (OQ-3).

## Compute

Local CPU covers S0–S1, CPU pilots, evaluation and all latency benchmarks. GPU training runs on
RunPod from S2 (D-011, D-013) under the BUILD_PLAN §3.1 guardrails.

| Question | Owner epic | Status |
| --- | --- | --- |
| O-13 | E03 | open: which RunPod account and key |
| O-14 | E03 | open: per-run and project spend caps |

## S1 decisions

| Question | Owner answer |
| --- | --- |
| O-03 | Core + Full (S0–S6) as one goal (D-018) |
| O-09 | Local MLflow (D-017) |
| OQ-1 | No Full-tier cut planned; revisit if the calendar slips (D-018) |
| OQ-9 | Bands approved with three changes (D-019) |
