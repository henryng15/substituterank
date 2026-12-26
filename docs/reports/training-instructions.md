# Reproducible training instructions

Pod runs read the RunPod credential only from `RUNPOD_API_KEY` in this repo's git-ignored `.env` (D-011, D-022); never write its value into a command, document or record.

Every download, training run and pod rental below needs the owner's approval (INV-24). The raw ESCI data must already be downloaded with the owner's approval (CT-01).

Commands are the recorded ones with the recording machine's interpreter and checkout paths removed; each run record holds the argv as it ran. Run them from the repository root.

## bi_encoder-bge-small-en-v1.5-pretrained (bi_encoder)

- Run record: `experiments/20261222-065852-retrieval-b1-build-s13/run.json`
- Config: `configs/retrieval.yaml` (config_sha256 `90e2f9a1b3089c59f7a0feeab5def679e2b8cc61ccd25cba534ba23431772b3c`)
- Seed: 13
- Split manifest: `5e7a0c4ed778580ea839479c100a4178da53774a996cc1affe62d904cfe3f8a0`
- Hardware: None

Needs the owner's approval

```bash
uv run python -m substituterank.evaluation.run_baselines build-b1 --config configs/retrieval.yaml --approved-by 'owner-overnight-authorization (D-024)'
```

## bi_encoder-b2-bge-small-ft (bi_encoder)

- Run record: `experiments/20261222-073830-compute-runpod-b2-pilot-s13/pod/experiments/20261222-074101-retrieval-b2-train-pilot-s13/run.json`
- Config: `configs/b2.yaml` (config_sha256 `4d301d9032b315d95482ef8e4704eb12200c6a18672177013806e9c2244408f6`)
- Seed: 13
- Split manifest: `5e7a0c4ed778580ea839479c100a4178da53774a996cc1affe62d904cfe3f8a0`
- Hardware: Intel(R) Xeon(R) Gold 6342 CPU @ 2.80GHz, 96 logical CPUs, 503.5 GB RAM, GPU NVIDIA RTX A5000

Needs the owner's approval

```bash
uv run python -m substituterank.retrieval.train_biencoder --config configs/b2.yaml --rung pilot --device cuda --tracker none
```

Trained on a RunPod pod (NVIDIA RTX A5000) rented by pod job `20261222-073830-compute-runpod-b2-pilot-s13`:

Needs the owner's approval

```bash
uv run python -m substituterank.compute.runpod launch --job configs/jobs/b2-pilot.yaml
```

## bi_encoder-b2-expb-bge-small-ft (bi_encoder)

- Run record: `experiments/20261222-084614-compute-runpod-expb-pilot-s13/pod/experiments/20261222-084920-retrieval-expb-train-pilot-s13/run.json`
- Config: `configs/expb.yaml` (config_sha256 `0238847dfff509935091552692ff59bde3419ff8f8b24d27d65cd6818edba16f`)
- Seed: 13
- Split manifest: `5e7a0c4ed778580ea839479c100a4178da53774a996cc1affe62d904cfe3f8a0`
- Hardware: AMD EPYC 7K62 48-Core Processor, 96 logical CPUs, 251.5 GB RAM, GPU NVIDIA RTX A4000

Needs the owner's approval

```bash
uv run python -m substituterank.retrieval.train_biencoder --config configs/expb.yaml --rung pilot --device cuda --tracker none
```

Trained on a RunPod pod (NVIDIA RTX A4000) rented by pod job `20261222-084614-compute-runpod-expb-pilot-s13`:

Needs the owner's approval

```bash
uv run python -m substituterank.compute.runpod launch --job configs/jobs/expb-pilot.yaml
```

## bi_encoder-b3-expc-r3-bge-small-ft (bi_encoder)

- Run record: `experiments/20261222-131240-compute-runpod-expc-pilot-s13/pod/experiments/20261222-160803-retrieval-expc-train-pilot-r3-s13/run.json`
- Config: `experiments/20261222-131558-retrieval-expc-rounds-s13/round-3.yaml` (config_sha256 `36f6bd79ef52006c7e8b8adab44b6b25d792bca4a86c63a318228a716151524b`)
- Seed: 13
- Split manifest: `5e7a0c4ed778580ea839479c100a4178da53774a996cc1affe62d904cfe3f8a0`
- Hardware: Intel(R) Xeon(R) CPU E5-2650 v4 @ 2.20GHz, 48 logical CPUs, 251.8 GB RAM, GPU NVIDIA RTX 4000 Ada Generation

Needs the owner's approval

```bash
uv run python -m substituterank.retrieval.train_biencoder --config experiments/20261222-131558-retrieval-expc-rounds-s13/round-3.yaml --experiments experiments --tracker none --rung pilot --device cuda
```

Trained on a RunPod pod (NVIDIA RTX 4000 Ada Generation) rented by pod job `20261222-131240-compute-runpod-expc-pilot-s13`:

Needs the owner's approval

```bash
uv run python -m substituterank.compute.runpod launch --job configs/jobs/expc-pilot.yaml
```

## teacher-b4-deberta-v3-base-full (teacher)

- Run record: `experiments/20261222-151059-compute-runpod-teacher-full-s13/pod/experiments/20261222-151619-reranker-teacher-esci-rank-full-full-s13/run.json`
- Config: `experiments/20261222-151618-reranker-teacher-plan-teacher-full-s13/full-s13.yaml` (config_sha256 `de805fba5af9bf0b40beff372fcb55734cb05a8b53a8419905ffd2a0d6a495a3`)
- Seed: 13
- Split manifest: `5e7a0c4ed778580ea839479c100a4178da53774a996cc1affe62d904cfe3f8a0`
- Hardware: AMD EPYC 7C13 64-Core Processor, 128 logical CPUs, 251.5 GB RAM, GPU NVIDIA GeForce RTX 3090

Needs the owner's approval

```bash
uv run python -m substituterank.training.train_reranker --config experiments/20261222-151618-reranker-teacher-plan-teacher-full-s13/full-s13.yaml --device cuda
```

Trained on a RunPod pod (NVIDIA GeForce RTX 3090) rented by pod job `20261222-151059-compute-runpod-teacher-full-s13`:

Needs the owner's approval

```bash
uv run python -m substituterank.compute.runpod launch --job configs/jobs/teacher-full.yaml
```

## student_ce-b7-minilm-l12-esci (student_ce)

- Run record: `experiments/20261223-162549-compute-runpod-student-ce-s13/pod/experiments/20261223-163816-distill-student-ce-pilot-s13/run.json`
- Config: `configs/distill.yaml` (config_sha256 `01ed62d867c271dadb1f23161d64a25a31e16961d7ddb9df7c01be7c8a88b112`)
- Seed: 13
- Split manifest: `5e7a0c4ed778580ea839479c100a4178da53774a996cc1affe62d904cfe3f8a0`
- Hardware: AMD EPYC 7B13 64-Core Processor, 128 logical CPUs, 251.5 GB RAM, GPU NVIDIA RTX A5000

Needs the owner's approval

```bash
uv run python -m substituterank.training.distill --config configs/distill.yaml --device cuda --platform runpod --tracker none
```

Trained on a RunPod pod (NVIDIA RTX A5000) rented by pod job `20261223-162549-compute-runpod-student-ce-s13`:

Needs the owner's approval

```bash
uv run python -m substituterank.compute.runpod launch --job configs/jobs/student-ce.yaml --retries 6 --retry-wait 600
```
