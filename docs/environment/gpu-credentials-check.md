# GPU credentials check (Kaggle, RunPod)

Date: 2026-12-22. Machine: owner's WSL2 laptop. Keys come from the git-ignored `substituterank/.env`
(`RUNPOD_API_KEY`, `KAGGLE_API_KEY`). They were loaded inside one shell command and never
printed. Only read-only calls were made. No pod, kernel, dataset or volume was created, and no
money was spent. Related: [gpu-options.md](gpu-options.md), D-022 (USD 10 RunPod cap) in
[../DECISIONS.md](../DECISIONS.md).

## Results (MEASURED, 2026-12-22)

| Check | Result |
|---|---|
| RunPod GraphQL auth (`myself`) | **FAIL**: HTTP 401, body `{"error":{}}`, with `Authorization: Bearer`, with a bare `Authorization` header, and with `?api_key=` |
| RunPod GraphQL auth, re-check 2026-12-22 after the owner replaced the key | **OK**: HTTP 200; `clientBalance` USD 10.09, `currentSpendPerHr` 0, no pods |
| RunPod key shape | Matches `rpa_[A-Za-z0-9]+`, with no CR, quote or space, so the 401 is not a `.env` parsing problem |
| RunPod balance, spend/h, pods | Unknown, because auth failed |
| RunPod REST (`rest.runpod.io/v1`) | Not tested: the host did not resolve from this machine |
| RunPod public GPU prices (no auth) | OK (see table below) |
| Kaggle key format | New-style access token (`KGAT_` prefix), passed as `KAGGLE_API_TOKEN`; no token file written |
| Kaggle CLI | `uvx kaggle` → Kaggle CLI 2.2.6 (not added to project deps) |
| Kaggle auth | **OK**. `kernels list --mine` → "Not found" (no kernels yet), `datasets list --mine` → "No datasets found". The same call without the token fails with the "set up a token" message, so the token is accepted |
| Kaggle quota (`kaggle quota`) | GPU 0.00 h used, **30.00 h remaining of 30.00 h**; TPU 20.00 h of 20.00 h; refresh at 2026-12-26T00:00:00Z |

RunPod community-cloud prices, single GPU, read from the public `gpuTypes` query on 2026-12-22.
These are list prices; stock is not guaranteed (the `lowestPrice` stock status is shown where
returned):

| GPU | VRAM | Community USD/h | Secure USD/h | Stock |
|---|---|---|---|---|
| RTX A5000 | 24 GB | 0.16 | 0.27 | not returned |
| RTX 3090 | 24 GB | 0.22 | 0.50 | not returned |
| RTX 4090 | 24 GB | 0.34 | 0.89 | Medium |
| L4 | 24 GB | 0.44 (communityCloud=false, so secure only in practice) | 0.69 | Low |
| RTX A4500 | 20 GB | 0.19 | 0.25 | not returned |
| A10 | — | not listed in `gpuTypes` | — | — |

## Command shapes (keys elided)

```bash
cd substituterank
# RunPod (read-only GraphQL)
set -a; . ./.env; set +a; curl -sS -X POST https://api.runpod.io/graphql \
  -H "Content-Type: application/json" -H "Authorization: Bearer $RUNPOD_API_KEY" \
  -d '{"query":"query { myself { clientBalance currentSpendPerHr pods { id name desiredStatus } } }"}'
# RunPod public prices (no key)
curl -sS -X POST https://api.runpod.io/graphql -H "Content-Type: application/json" \
  -d '{"query":"query { gpuTypes { id displayName memoryInGb communityCloud communityPrice securePrice lowestPrice(input:{gpuCount:1}) { uninterruptablePrice stockStatus } } }"}'
# Kaggle (token via env var, no ~/.kaggle file)
set -a; . ./.env; set +a; export KAGGLE_API_TOKEN="$KAGGLE_API_KEY"; unset KAGGLE_API_KEY RUNPOD_API_KEY
uvx kaggle kernels list --mine --page-size 5
uvx kaggle datasets list --mine
uvx kaggle quota
uvx kaggle datasets list -s esci
uvx kaggle datasets files notsalmankhan/amazon-esci-shopping-queries
```

## Kaggle facts from official sources (read 2026-12-22)

- **GPU quota:** 30 GPU-hours per week on this account, from `kaggle quota` (measured above).
  It resets weekly; the next reset is 2026-12-26 00:00 UTC. Colab Pro/Pro+ links add 15/30 h
  per week (promotion). Source: `kaggle quota`; https://www.kaggle.com/docs/notebooks
- **Session length:** 12 h of execution for CPU and GPU sessions, 9 h for TPU. A "Save & Run
  All" (and so a `kernels push` run) must finish within 12 h. Interactive sessions end after
  20 min idle. Source: https://www.kaggle.com/docs/notebooks
- **Hardware:** GPU T4 ×2 = 2× Tesla T4 (16 GB each), 4 CPU cores, 29 GB RAM. P100 = 1× P100,
  4 cores, 29 GB RAM, but the CLI marks `NvidiaTeslaP100` as retired: it is accepted with a
  warning and runs on a replacement. The CLI also lists `NvidiaL4`, `NvidiaL4X1` and others;
  some are limited to specific competitions or admins. Disk: 20 GB persisted in
  `/kaggle/working`, plus non-persisted scratch. Sources: https://www.kaggle.com/docs/notebooks ;
  `uvx kaggle kernels push --help` ; https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels.md
- **Phone verification:** The official notebooks doc does not say. Kaggle staff (product-feedback
  thread 268333) say GPU access is restricted to phone-verified users, and the community says the
  same holds for internet. Treat it as required for both. The API cannot show whether this
  account is verified. Source: https://www.kaggle.com/product-feedback/268333
- **Dataset limits:** 200 GB per dataset, 200 GB total for private datasets, and at most 50
  top-level files (use directories or archives). Datasets are private by default. Source:
  https://www.kaggle.com/docs/datasets
- **Headless runs:** Yes. `kaggle kernels push -p <dir>` uploads `kernel-metadata.json` plus
  `code_file`, then runs it. Use `--accelerator NvidiaTeslaT4` and `-t <seconds>`; `--no-run`
  saves without running. Metadata fields: `enable_gpu`, `enable_internet`, `machine_shape`
  (accelerator id), `dataset_sources`, `kernel_sources`, `model_sources`, `is_private`. There is
  no `accelerator` key in metadata; it is the `machine_shape` field or the `--accelerator` flag.
  Poll with `kaggle kernels status <user>/<slug>`, read the log with `kaggle kernels logs`, and
  download files with `kaggle kernels output <user>/<slug> -p <dir> [--file-pattern REGEX]`.
  Secrets (for example an HF token) are set only in the web UI (Add-ons → Secrets) and read
  with `kaggle_secrets.UserSecretsClient`. Sources:
  https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels.md ,
  https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels_metadata.md
- **ESCI on Kaggle:** Public mirrors exist; no upload is needed for the raw data.
  `notsalmankhan/amazon-esci-shopping-queries` is licensed apache-2.0 and holds
  `shopping_queries_dataset_examples.parquet` (51,286,808 B), `..._products.parquet`
  (1,108,857,465 B) and `..._sources.csv` (1,813,455 B). `sleepearly7z/esci-data` has the same
  parquet sizes, but its license is "unknown" and it holds extra files. These are third-party
  mirrors. Check their bytes against the upstream `amazon-science/esci-data` files before use
  (our download gate's checksums). If they do not match, enable internet and fetch upstream
  inside the kernel.

## Recommended workflow: Kaggle first, RunPod as overflow

1. **Before each job:** run `uvx kaggle quota`. Use Kaggle when remaining GPU-h ≥ the job's
   estimate + 1 h margin, the job fits 12 h (or resumes from a checkpoint), and it fits
   16 GB per T4 at fp16. T4 has no bf16.
2. **Code:** build the package (`uv build`). Upload the wheel plus `configs/` as a private
   dataset `<user>/substituterank-code`, with a new version per commit (`kaggle datasets version`).
   The pushed kernel is a thin `run.py` script. It installs the wheel offline with `pip --no-deps`,
   on top of Kaggle's preinstalled torch/transformers, after a version check. Then it calls the
   CLI entry point with an explicit config and seed, and writes `run_manifest.json` (git sha,
   config hash, data checksums, GPU name).
3. **Data:** use `dataset_sources` to attach the verified ESCI mirror and a private dataset of
   our processed splits and indexes (well under the 200 GB private cap). Leave
   `enable_internet: false` unless a model download from HF is needed. If one is needed, add the
   model as a Kaggle Model or private dataset instead, so runs stay offline and reproducible.
4. **Checkpoints:** write to `/kaggle/working/ckpt/` (20 GB persisted) every N steps, and
   finish within `-t` (for example 11.5 h). To resume, the next kernel version lists the
   previous kernel in `kernel_sources` and loads its last checkpoint. Fetch results and logs
   with `kaggle kernels output ... --file-pattern` into `runs/<run_id>/` (git-ignored). Then
   record the evidence (command, config, seed, split, hardware "Kaggle 2×T4", raw log, date).
5. **Switch to RunPod** when the weekly quota cannot cover the next job, when a job needs
   >16 GB per GPU or bf16, or when the Kaggle queue blocks progress. Use the community RTX A5000
   at USD 0.16/h, within the D-022 USD 10 cap. Use the same wheel + config + run manifest so
   results stay comparable. Stop the pod as soon as outputs are copied off.

## Owner actions needed

- ~~RunPod key returns 401.~~ Resolved 2026-12-22: the owner replaced the key, and the re-check returned HTTP 200 with a balance of USD 10.09 and no pods.
- **Kaggle phone verification:** confirm it at kaggle.com → Settings → Phone Verification.
  GPU, and internet if used, need it.
- Kaggle Secrets (for example `HF_TOKEN`) can be added only in the web UI, if ever needed.

## Kaggle GPU probe (2026-12-22, MEASURED)

I pushed a private script kernel `sr-env-probe` twice: first with `machine_shape: NvidiaTeslaT4` in its metadata, then with `kaggle kernels push --accelerator NvidiaTeslaT4`. Both versions ran on a **CPU image**:

| Check | Result |
|---|---|
| `nvidia-smi` | not found |
| `torch.cuda.is_available()` | False |
| Internet | name resolution failed |
| CPUs, RAM | 4 CPUs, 31 GB |

Libraries in the image:
- Python 3.13.18, torch 2.11.0+cpu, transformers 5.20.2, sentence-transformers 5.7.0
- pydantic 2.14.1, pyarrow 23.0.1, pandas 2.3.3, numpy 2.1.3
- missing: faiss, bm25s, mlflow

A missing GPU together with no internet points to phone verification not done (see above). **Owner action:** verify the phone at kaggle.com → Settings, then re-run the probe. Until then GPU work falls back to RunPod (D-024). A later Kaggle job also needs either internet access or wheels for faiss and bm25s shipped in a dataset, and code that runs on Python 3.13.
