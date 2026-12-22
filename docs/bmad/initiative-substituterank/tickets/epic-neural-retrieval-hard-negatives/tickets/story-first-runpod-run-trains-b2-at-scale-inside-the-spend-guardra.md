---
id: 2
type: story
title: "First RunPod run trains B2 at scale inside the spend guardrails"
parent: epic-neural-retrieval-hard-negatives
covers: [E03-REQ-29, E03-REQ-30, E03-REQ-31, E03-REQ-32, E03-REQ-33, E03-REQ-34, E03-REQ-35, E03-REQ-36, E03-REQ-37, E03-REQ-38, E03-REQ-39, E03-REQ-40]
okrs: [OKR-2]
invariants: [INV-2, INV-22, INV-24]
context: [docs/plans/BUILD_PLAN.md, docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md]
after: [1]
refined: false
hitl: true
risk: high
---

<!-- Refined Story draft (headless Sofia run, 2026-12-21): Requirements and Verification written; `refined: true` waits for the owner's approval. Test cases are specifications for bmad-build to write test-first; no test code exists yet. -->

# First RunPod run trains B2 at scale inside the spend guardrails

## Description

A person confirms the RunPod account (O-13) and sets the spend caps (O-14), then runs the first pod job under the BUILD_PLAN.md §3.1 guardrails: GPU checks, a pre-estimate from measured seconds/step, the full-rung B2 once the pilot gained or was explained, pull-back, teardown and the cost in the run record. The person rents, watches and terminates the pod; the agent never starts a pod.

## Requirements

- **E03-REQ-29 — Owner gate (INV-24):** IF the RunPod account (O-13) or the per-run and project caps (O-14) are unrecorded, THEN the agent shall not launch a pod.
- **E03-REQ-30 — Pre-estimate gate:** IF a pod run lacks a pre-estimate from measured seconds/step, or exceeds the per-run or remaining project cap, THEN the launch check shall refuse it.
- **E03-REQ-31 — Credential source:** The pod tooling shall read the RunPod key only from the `RUNPOD_API_KEY` environment variable loaded from the git-ignored `.env`.
- **E03-REQ-32 — Key never written:** IF the RunPod key text appears in a run record, log, config or document, THEN the secret-leak gate shall fail.
- **E03-REQ-33 — Right-sized GPU:** The operator shall rent a 16–24 GB GPU for BGE-small runs unless a measured run shows a 24 GB card cannot finish the job.
- **E03-REQ-34 — Upload hash check:** IF pod data or config differs from the SHA-256 values in the run record, THEN the retriever trainer shall stop before step 1.
- **E03-REQ-35 — GPU checks first:** WHEN the first pod starts, the operator shall run the `gpu`-marked trainer tests before any pilot or full training step.
- **E03-REQ-36 — Ladder gate:** IF a full-subset run names no pilot run with outcome `improved` or a linked error analysis, THEN the training command shall refuse to start.
- **E03-REQ-37 — Pull back:** WHEN a pod run ends, the operator shall copy checkpoints and the run record from `/workspace` to `experiments/<run-id>/` before shutdown.
- **E03-REQ-38 — Teardown:** WHEN the copied files match their SHA-256 values, the operator shall terminate the pod and delete every network volume.
- **E03-REQ-39 — Cost fields:** IF a RunPod run record lacks gpu_type, pod_hours, hourly_price_usd, cost_usd, pre_estimate_usd, pod_terminated or volume_deleted, THEN the run-record gate shall reject it.
- **E03-REQ-40 (OKR-2) — Scaled B2 re-read:** WHEN the full-rung B2 checkpoint is pulled back, the evaluation run shall repeat the E03-REQ-25 and E03-REQ-26 comparisons against B1.

## Invariants & Boundaries

- Binding invariants: `INV-2` (validation-only selection), `INV-22` (protocol-labelled numbers, now with GPU type, hours and price), `INV-24` (owner-gated paid compute).
- Must not change: latency is never measured on the training pod (BUILD_PLAN.md §3.1 item 7, AD-22); S0–S1 work, evaluation and latency stay on local CPU (D-013).
- Must not change: the trainer, sampler, masking and manifests from story 1; this story only runs them on a pod.

## Verification

Markers follow the spine Test architecture. Cost markers (`needs_data`, `slow`, `gpu`, `bench`) are excluded from the default CPU selection `-m "not needs_data and not slow and not gpu and not bench"`; they run manually after the owner's approval (INV-24). Fixture values are hand-made inputs, not measurements.

Fixture values below (prices, step counts) are hand-made test inputs, not RunPod prices or measurements.

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E03-REQ-29 | Launch-guard configs: (a) `runpod.account_confirmed` absent; (b) account set, `caps.per_run_usd: null`; (c) `caps.project_usd: null` | Each launch is refused with an error naming O-13 or O-14; zero network calls (socket blocked) | `tests/gates/test_runpod_guard.py::test_launch_refused_without_account_or_caps` [`gate`] |
| E03-REQ-29 (person) | Owner answers O-13 and sets both O-14 caps | DECISIONS.md records the account choice and both USD caps before the first pod | Manual (hitl): owner review |
| E03-REQ-30 | Pilot `run.json` with `seconds_per_step: 0.40`; 3,125 steps; hourly price $0.50; setup overhead $0.25 → estimate $0.4236. (a) per-run cap $0.40; (b) per-run cap $0.50, remaining project cap $0.30; (c) caps $0.50 / $5.00; (d) no pilot run named | (a) refused; (b) refused; (c) allowed and `pre_estimate_usd` 0.42 recorded; (d) refused | `tests/gates/test_runpod_guard.py::test_pre_estimate_against_caps` [`gate`] |
| E03-REQ-31 | (a) env `RUNPOD_API_KEY=rp_test_FAKE0000`. (b) env unset and `configs/runpod.yaml` holds `api_key: x` | (a) tooling reads the env value. (b) tooling refuses with "RUNPOD_API_KEY not set" and rejects the config key field; `git check-ignore .env` succeeds | `tests/unit/test_runpod_credentials.py::test_key_from_env_only` [`unit`] |
| E03-REQ-32 | env `RUNPOD_API_KEY=rp_test_FAKE0000`; a smoke run writes `run.json`, `log.txt`, `config.resolved.yaml`; then a planted temp doc containing the key | Gate passes on the three run files (key text absent); gate fails on the planted doc and names it | `tests/gates/test_secret_leak.py::test_runpod_key_never_written` [`gate`] |
| E03-REQ-33 | The first pod's `run.json` | `compute.gpu_type` is a 16–24 GB card, or the record links the measured run that showed a 24 GB card cannot finish | Manual (hitl): owner reviews `experiments/<run-id>/run.json` before the next pod |
| E03-REQ-34 | Run record `config_sha256` = hash of config X; the pod receives config Y with one changed key | Trainer exits before step 1 naming the mismatched file; no checkpoint written | `tests/training/test_retriever_smoke.py::test_upload_hash_mismatch_stops_before_step_1` [`smoke`] |
| E03-REQ-35 | First pod run | `pytest -m gpu tests/training/` output is saved in `experiments/<run-id>/` with timestamps before the first training step; mixed-precision step has a finite loss; CUDA resume matches the uninterrupted run | `tests/training/test_retriever_gpu.py::test_mixed_precision_step_finite_loss` [`gpu`], `tests/training/test_retriever_gpu.py::test_cuda_resume_after_interrupt` [`gpu`]; manual on the pod |
| E03-REQ-36 | Full-rung config whose `pilot_run_id` points at (a) `outcome: flat`, no error analysis; (b) `outcome: improved`; (c) `outcome: negative` with an `error_analysis` path; (d) no `pilot_run_id` | (a) refused; (b) allowed; (c) allowed; (d) refused | `tests/gates/test_ladder_gate.py::test_full_rung_requires_pilot_gain_or_analysis` [`gate`] |
| E03-REQ-37 | Fixture run folder with pulled-back checkpoint and CT-09 `files[]` | Gate passes when each checkpoint SHA-256 equals its CT-09 value; fails and names the file on a one-byte change | `tests/gates/test_run_record.py::test_pulled_checkpoint_hashes_match_manifest` [`gate`] |
| E03-REQ-37 (person) | Real pod run ends | `experiments/<run-id>/` holds `run.json`, `log.txt` and checkpoints copied from `/workspace` before shutdown | Manual (hitl) |
| E03-REQ-38 | Copied files verified | RunPod console shows no pod and no network volume for the run; `run.json` has `pod_terminated: true`, `volume_deleted: true` | Manual (hitl): owner checks the console and billing page |
| E03-REQ-39 | Fixture RunPod `run.json` variants: complete; missing `cost_usd`; `pod_terminated: false`; `volume_deleted` absent; missing `gpu_type` | Complete record passes; each other variant is rejected naming the field | `tests/gates/test_run_record.py::test_runpod_record_requires_cost_and_teardown_fields` [`gate`] |
| E03-REQ-40 | Pulled-back full-rung B2 and E02's B1 on validation | Recall@10/50/100, MRR, nDCG@10/20 and MAP comparison rows against B1 with paired CIs, same format as story 1 | `tests/integration/test_retriever_eval_report.py::test_b2_vs_b1_recall_paired_ci` [`integration`] on the fixture; manual owner-approved evaluation [`needs_data`, `slow`] |

Verify: After the owner records O-13 and O-14 and approves one pod run, its `run.json` shows a pre-estimate under both caps, the actual GPU type, hours, price and cost, `pod_terminated: true` and `volume_deleted: true`, the console shows nothing left running, and the pulled-back B2 checkpoint regenerates the B2 vs B1 validation comparison.

## References

- parent — docs/bmad/initiative-substituterank/tickets/epic-neural-retrieval-hard-negatives/epic-neural-retrieval-hard-negatives.md, sections Requirements (E03-REQ-29 … E03-REQ-40), Boundaries (RunPod touch point), Notes
- plan — docs/plans/BUILD_PLAN.md, sections 3 Compute plan, 3.1 RunPod guardrails
- plan — docs/plans/TRAINING_PLAN.md, section 8.1 Scale-up ladder
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, AD-21, AD-22; sections Structural seed and operations (cost envelope), Test architecture (GPU checks)
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, CT-09, CT-11 (`compute` fields)
- decisions — docs/DECISIONS.md, D-011, D-013, O-13, O-14

## Notes

- Unknown: O-13 and O-14: which RunPod account and key, and which per-run and project USD caps, does the owner set?
- Open question: O-13 — (a) the `RUNPOD_API` key in another local project, which may be a work or client account; (b) a personal key in this repo's git-ignored `.env`. Source recommendation (b). Owner.
- Open question: O-14 — per-run and project USD caps. Owner.
- Person-in-the-loop steps: confirm the account; set both caps; approve the pod run after reading the pre-estimate; rent the right-sized card; upload the US ESCI subset and configs; run the `gpu` tests; watch the run; pull back checkpoints and the run record; terminate the pod; delete every network volume; check the console and billing page.
- Assumption: Pod image, GPU type per run and checkpoint interval N are fixed in the E03 arch-epic within O-13 and O-14 (spine deferred decisions).
- Assumption: Experiments B and C reuse this story's launch guard and teardown checks for any pod run they need.
- Risk: high — paid spend, a leaked key or a pod left billing. Extra check: one day after teardown the owner confirms on the RunPod billing page that no charge accrued after `ended_at`.
- Decision (2026-12-22): Simplest design that meets E03-REQ-29 … E03-REQ-39 without new dependencies. One package `src/substituterank/compute/`: `guard.py` holds plain gate functions (launch guard, key loading, spend ledger, secret-leak scan, cost-field gate, ladder gate, SHA-256 manifest check), and `runpod.py` is a single-file runner (GraphQL over `urllib`, `ssh`/`scp` subprocesses, no RunPod SDK). Settings live in `configs/runpod.yaml`; actual spend is appended to the tracked `experiments/runpod-spend.jsonl`, and remaining project cap = `caps.project_usd` minus its sum. Pods use container disk only (no network volume), so `volume_deleted` is true by construction. The pod is terminated in a `finally` block. The job timeout is clamped so the run cannot exceed the per-run cap. Pulled outputs land under `experiments/<run-id>/pod/`, so no local file is overwritten. Per D-024, the agent launches pods only through this runner. Reason: owner rule "no over-engineering"; every requirement maps to one function.
