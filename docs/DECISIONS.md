# SubstituteRank · Decisions

Recorded decisions are listed with their dates and reasons. Open questions belong to the owner. Each lists options and a recommendation, and nothing that depends on one starts until it is answered ([AGENTS.md](../AGENTS.md): ask before guessing).

## Recorded

| ID | Date | Decision | Reason | Effect |
|---|---|---|---|---|
| D-001 | 2026-12-21 | **Replace DevSeek with SubstituteRank** as the P1 Applied AI/ML flagship | Owner request. SubstituteRank trains more models (bi-encoder, multi-task teacher, extractor, students, router), has 2.62M real graded labels and public reference baselines, and fits search, ranking, recommendation and NLP roles. | DevSeek docs archived to `docs/archive/devseek-v0/`. DS-T claims superseded. Workspace roadmap updated. |
| D-002 | 2026-12-21 | Planning only: nothing downloaded, implemented or trained | Owner request | All claims TARGET_ONLY |
| D-003 | 2026-12-21 | Archive the DevSeek docs instead of deleting them | The repo had no commits, so deletion would have been permanent. Workspace rule: protect existing work. | `docs/archive/devseek-v0/ARCHIVE_NOTE.md` |
| D-004 | 2026-12-21 | MVP is English / US locale only | From the brief; also the largest locale (97,345 queries) | ES/JP out of scope until the Full tier is done |
| D-005 | 2026-12-21 | No generative LLM in the online pipeline | From the brief; positioning as a utility, not a chatbot or RAG app | An LLM appears only as an offline baseline (B-LLM) or a training-data drafting aid |
| D-006 | 2026-12-21 | Stay fully independent of TensorServe | Owner decision of 2026-12-04, still in force | No shared code, data, models or gates |
| D-007 | 2026-12-21 | Hard constraints are checked deterministically, and Unknown is never treated as Satisfied | Exact arithmetic and traceability | Evaluator is Core; the neural constraint head must add value on top |
| D-008 | 2026-12-21 | Added milestone S0 (feasibility) and split the scope into Core / Full / Stretch tiers | No local GPU; 6–8 weeks is optimistic with coursework | [BUILD_PLAN.md](plans/BUILD_PLAN.md) §1–3 |
| D-009 | 2026-12-21 | **All documentation lives under `docs/`.** The repo root keeps only code/config entry points: `README.md`, `AGENTS.md`, `.gitignore`, `_bmad/`, and later `src/`, `configs/`, `tests/`, `api/`, `frontend/`. | Owner request: docs must not sit at the top level once the project scales and deploys | Layout `docs/{plans,diagrams,bmad,archive}`, same convention as TensorServe's `docs/plans/` |
| D-010 | 2026-12-21 | BMAD Method 7.2.1 set up in this repo. `design_system` empty, `repo_topology = monorepo`, `project_name = substituterank`, `output_folder = docs/bmad`, active initiative `initiative-substituterank` | Owner approved the defaults; output folder kept inside `docs/` per D-009 | `_bmad/config.toml`; personal setting in `_bmad/custom/config.user.toml` (git-ignored) |
| D-011 | 2026-12-21 | **Paid GPU training on RunPod is authorized** (option D of O-02). Local CPU still covers S0–S1, evaluation and latency benchmarks. | Owner authorization: "for training, use the RunPod credential to rent GPUs". The local WSL machine has no GPU. | Guardrails in [BUILD_PLAN.md](plans/BUILD_PLAN.md) §3.1. The credential source is still to be confirmed (O-13), and nothing gets rented during planning. |
| D-012 | 2026-12-21 | **Clarifies D-009** (resolves SC-3 and SC-11). Only *documentation* is banned from the root. Code, config and run folders may sit at the root: `src/`, `configs/`, `tests/`, `api/`, `frontend/`, `data/`, `experiments/`, `benchmarks/`, `pyproject.toml`, `uv.lock`, and the git-ignored `models/`, `checkpoints/`, `indexes/`. Document locations: run reports in `docs/reports/`, model and data cards in `docs/cards/`, environment snapshots in `docs/environment/`. | Applies the owner's D-009 rule to the PRD/spine disagreement | Already the layout in [docs/README.md](README.md) and [ARCHITECTURE.md](ARCHITECTURE.md) §7 |
| D-013 | 2026-12-21 | **RunPod is the default for GPU training from S2 on** (resolves SC-12 and SC-13). Local CPU covers S0–S1, CPU-sized pilots, evaluation and every latency benchmark. Free notebooks are no longer planned. | The owner's D-011 instruction ("for training, use RunPod") read plainly; PRD/spine text that predates it is superseded | Every pod run still needs O-13 (account) and O-14 (caps) answered, plus a cost estimate ([BUILD_PLAN.md](plans/BUILD_PLAN.md) §3.1) |
| D-014 | 2026-12-21 | **OQ-10 / SC-10 → option (a): E05 story 5.1 (rule extractor, unit grammar, deterministic evaluator; CPU-only) is built in the S2 lane, right after E01 story 1.2 and before E03 story 3.4 (experiment C).** Options (b) and (c) are dropped. | Owner choice; it keeps experiment C as planned (verified violation negatives, Unknown dropped) without delaying it to S3 | The E04↔E05 ordering (B6-rules needs B4; the constraint head needs E05 weak labels) is still open; stories interleave across E03/E04/E05, which `tickets.py status` reports as epic-level order warnings |
| D-015 | 2026-12-21 | **ESCI download approved** (owner, story 1.1): the three Shopping Queries files from github.com/amazon-science/esci-data (Apache-2.0) into git-ignored `data/raw/`, with `data/raw/MANIFEST.json` (CT-01) | Needed for the S0 profile; license confirmed as Apache-2.0 | No model checkpoint downloads; MAVE, WDC-PAVE and TREC need their own approvals |
| D-016 | 2026-12-21 | **Python 3.12** is pinned for the project (local CPU and the RunPod CUDA image) (O-09 sibling, E01-REQ-20) | Widest wheel support for PyTorch, FAISS and transformers; uv installs it | Re-check wheels in the RunPod image before the first pod run |
| D-017 | 2026-12-21 | **Local MLflow** is the experiment tracker (resolves O-09) | No account and no data upload; `mlruns/` stays git-ignored | `run.json` stays the source of truth; MLflow is a mirror |
| D-018 | 2026-12-21 | **Scope: Core + Full (S0–S6) as one goal** (resolves O-03 and OQ-1); S7 stays optional | Owner choice | The calendar is re-estimated after the S2 smoke and pilot runs; if it slips, OQ-1's cut candidates come back as a question |

## Open: owner decisions needed

| ID | Question | Options | Recommendation | Blocks |
|---|---|---|---|---|
| O-01 | Project, folder and repository name | (a) rename `devseek/` → `substituterank/` now; (b) keep the folder name until code starts; (c) keep DevSeek as the umbrella brand | **(b)** now, then (a) before the first commit. Renaming changes links, the git directory and agent memory paths. | First commit |
| O-02 | ~~Compute~~ | **Resolved 2026-12-21 → D-011** (RunPod paid GPU for training) | — | — |
| O-03 | Scope tier and calendar | **Resolved → D-018.** Core only / Core + Full / everything | Commit to **Core** with a date. Treat Full as the plan and S7 as optional. | S1 start |
| O-04 | Positive policy for retrieval training | E only / E + S equally / E + S with weight w_S chosen on validation | **E + weighted S**, since substitution is the goal | S2 |
| O-05 | Price constraints (ESCI has no price) | Drop / synthetic prices clearly labelled / external metadata after a license check | **Drop from the benchmark.** Parse price but report it as Unknown. | S3 |
| O-06 | Use MAVE (needs an Amazon Review Data 2018 access request + pipeline) | Yes, subset / no, use our own labels plus WDC-PAVE eval | **Decide in S4** after measuring rule-extractor F1. Request access early if leaning yes. | S4 |
| O-07 | Violated hard constraint: filter or demote | Filter / demote / user toggle | Pick on validation by Suitable@10 and false eligibility; default **filter, with a "show excluded" list** | S3 |
| O-08 | Frontend | React app / single server-rendered page / CLI only | **Minimal React page**, keeping to the 10% effort budget | S6 |
| O-09 | Experiment tracking | **Resolved → D-017.** Local MLflow / Weights & Biases (account) | **Local MLflow**: no external account or data upload | S1 |
| O-10 | Human review of the challenge set | Owner alone / owner + second annotator on a sample | **Owner + a second annotator on about 100 items** to report κ | S4 |
| O-11 | ~~BMAD setup values~~ | **Resolved 2026-12-21 → D-010** (defaults accepted by the owner) | — | — |
| O-12 | Commit these planning docs | **Resolved 2026-12-21: owner approved one local `docs:` commit (no push).** | — | — |
| O-13 | Which RunPod account and key to use | (a) the `RUNPOD_API` key found in `~/VSCode/MagicHour/BodySwap/.env`; none was found in tensorserve or epochflow, and that project's notes suggest a work or client account; (b) a personal RunPod key put in this repo's git-ignored `.env` | **(b)**, unless the owner confirms that (a) is a personal account allowed for this project | First GPU run (S2) |
| O-14 | GPU spend cap | A per-run cap and a total project cap in USD, e.g. per-run ≤ $[X], project ≤ $[X] | The owner sets both. Every run is pre-estimated from measured seconds/step. | First GPU run (S2) |
