# B-A0 on validation P-A (2026-12-26 UTC, measured)

**B-A0 reaches validation P-A nDCG@10 0.7544**, above B0 (0.6968) and B1 (0.7330), both with paired 95% CIs above
zero. It ran on a free Kaggle T4 (0.48 GPU h, USD 0) after about 3 h in Kaggle's GPU queue. No test split was read;
the official-test row stays out of scope.

Evidence label: **MEASURED** (one seed, validation only).

## Result

| Item | Value |
|---|---|
| Runs | train `20261226-192454-ba0-train-s13` (outcome `improved`), evaluate `20261226-195353-eval-b-a0-validation-s13` (outcome `success`), both commit `41aa7a3`, `git_dirty` false |
| Hardware | Kaggle `Tesla T4` (15 GB), 4 vCPU Xeon 2.0 GHz, 31 GB RAM; Python 3.12.3 |
| Train | 375,938 small-version train pairs, 11,748 steps at 0.132 s/step, 1,734 s wall (19:24–19:53 UTC); 42,452 validation P-A pairs |
| Checkpoints (validation P-A nDCG@10) | step 5,000: 0.7407 · step 10,000: 0.7535 · step 11,748: **0.7544** (selected: "max validation P-A ndcg@10 over the fine-tuning checkpoints") |
| Evaluate (7,464 queries) | nDCG@10 0.7544, MRR 0.8261, MAP 0.6943 (P-A/e); B0 0.6968 / 0.7550 / 0.6408; B1 0.7330 / 0.7959 / 0.6719 |
| Config | resolved `config_sha256` `c8fd13a3ed7731bc5b47c0690bce3dca7cb609a936832afc2ae8223b17940a00`; split `5e7a0c4e…`; base revision `7b023523…` |

Paired bootstrap (1,000 resamples, seed 13, the 2,086 queries with a defined nDCG@10;
[script](s6-b-a0/paired_ci.py), [output](s6-b-a0/paired_ci.json)):

| Comparison | Δ nDCG@10 | 95% CI |
|---|---|---|
| B-A0 − B0 | +0.0576 | +0.0487 to +0.0666 |
| B-A0 − B1 | +0.0214 | +0.0134 to +0.0287 |

Known issue: the `comparisons` block of the evaluate run's `metrics.json` is the B1 − B0 comparison copied from the
benchmark run (Δ 0.0361), not a B-A0 comparison. The CIs above were computed separately with the project's
`evaluate_ranking` and `paired_bootstrap` (it reproduces 0.754368 exactly).

Reading: under our protocol the Amazon baseline recipe beats both of our retrieval baselines but stays below the B4
teacher (pilot validation P-A nDCG@10 0.7949) and near the B7 student (0.7631, pilot). It sits 0.076 below Amazon's
reported 0.83, which is on another split and text, so OQ-4 records no pass or fail.

## What was prepared

| Item | Value |
|---|---|
| Code | `main` at `41aa7a3`, shipped as `repo.bundle` in the private Kaggle dataset `hoannguyenhello123/sr-code` (new version 2026-12-26 16:16 UTC), cloned with `-b main` so the run record names that commit |
| Config | `configs/b_a0.yaml`, working tree: `compute.platform: kaggle` (the only change), SHA-256 of the file `80a2209891476208fe8ec5b685ba427500303ef9fc5dc8a23d7070fd8e2b4628`. The same file is shipped in `sr-code` and read from outside the clone, so the clone stays clean |
| Recipe | batch 32, lr 7e-6, 1 epoch, 5,000 warmup steps, an evaluation every 5,000 steps plus the last step, max length 512, MSE on the official gains, title-only text (`v1-title`); the checkpoint is chosen on validation P-A nDCG@10 |
| Base | `cross-encoder/ms-marco-MiniLM-L-12-v2` at revision `7b0235231ca2674cb8ca8f022859a6eba2b1c968` (public, downloaded in the kernel; download approved) |
| Seed | 13 |
| Split manifest | `split_manifest_sha256` `5e7a0c4ed778580ea839479c100a4178da53774a996cc1affe62d904cfe3f8a0` (file SHA-256 `f67159079780541c5480072a5bee9d83d7c58f49e339c7bcb90f2d10c3f6d621`) |
| Data | `hoannguyenhello123/sr-artifacts`: `processed/data/processed/` (examples, products, splits) is present; nothing re-uploaded |
| Environment | the pinned `requirements.txt` of the S6 opening (torch 2.16.0 CUDA build, transformers 5.27.1), Python 3.12 venv |
| Kernel | `hoannguyenhello123/sr-b-a0`, version 1, `NvidiaTeslaT4`, internet on, script [`s6-b-a0/kaggle_b_a0.py`](s6-b-a0/kaggle_b_a0.py) |
| Approvals | `--approved-by` and `--compute-approved-by` "owner (2026-12-26 delegation)" |

Commands run inside the kernel (repo root, `.venv/bin/python`):

```
python -m substituterank.evaluation.b_a0 train --config /root/kit/b_a0.yaml --device cuda \
    --models-dir /kaggle/working/models --tracker none \
    --approved-by "owner (2026-12-26 delegation)" --compute-approved-by "owner (2026-12-26 delegation)"
python -m substituterank.evaluation.b_a0 evaluate --config /root/kit/b_a0.yaml --device cuda \
    --models-dir /kaggle/working/models --tracker none
```

`--tracker none`: MLflow is not in the pinned Kaggle requirements; `run.json` is the record and a tracker only
mirrors it.

## What happened

| UTC | Event |
|---|---|
| 16:16 | `sr-code` re-versioned (bundle of `main` 41aa7a3, the S6 `requirements.txt`, `b_a0.yaml`) |
| 16:17 | `kaggle kernels push`: version 1 accepted, status `QUEUED` |
| 17:12 | The B5 precision probe took the account's second batch GPU slot (cap 2); both waited in Kaggle's GPU queue while CPU kernels ran at once |
| 19:24 | The session started; training and evaluation ended 19:54 |

## OQ-4 (agreement tolerance), working value

Agent decision (D-049), the owner may change it: the validation P-A nDCG@10 is reported **next to** Amazon's
official 0.83, with no pass or fail. The two numbers are on different splits (our validation cut of the official
train set vs the official test set) and different product text (title only vs the official script's fields), so a
tolerance would claim more than the comparison supports.

## Limits

- Validation only; no official-test row (out of scope, and test splits stay closed).
- Title-only product text and checkpoint selection on our validation split differ from the official recipe.
- One seed.
