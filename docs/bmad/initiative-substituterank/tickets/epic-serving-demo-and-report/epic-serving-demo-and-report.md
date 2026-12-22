---
type: epic
title: "Serving, demo and research report"
parent: initiative-substituterank
covers: ["CAP-11", "CAP-12", "E07"]
okrs: ["OKR-8", "OKR-11"]
invariants: ["INV-3", "INV-12", "INV-13", "INV-14", "INV-15", "INV-16", "INV-18", "INV-19", "INV-20", "INV-21", "INV-22", "INV-23", "INV-24"]
sources: ["docs/bmad/initiative-substituterank/initiative-substituterank.md", "docs/bmad/initiative-substituterank/prd-substituterank/prd-substituterank.md", "docs/plans/BUILD_PLAN.md", "docs/plans/BENCHMARK_PLAN.md", "docs/plans/IDEAL_EXPECTATIONS.md", "docs/ARCHITECTURE.md", "docs/CLAIMS.md", "docs/DECISIONS.md"]
companions: ["docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md", "docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md", "docs/bmad/initiative-substituterank/spine-prd-crosswalk.md"]
after: []
refined: true
risk: high
---

# Serving, demo and research report

## Description

This epic delivers a local inference API and demo built from frozen artifacts, and the report a reviewer reads. It is E07 of the [initiative](../../initiative-substituterank.md), adopted verbatim from the [PRD Epic Map](../../prd-substituterank/prd-substituterank.md); it advances in S6 (Full). Its Requirements were derived on 2026-12-21 from the PRD (E07 entry, journeys UJ-1 … UJ-4), the [architecture spine](../../arch-spine-substituterank/arch-spine-substituterank.md) and its [contracts](../../arch-spine-substituterank/arch-spine-substituterank-contracts.md) (CT-14, CT-15, FP-1 … FP-8), and the settled plans (BUILD_PLAN.md S6 and §4–§5, BENCHMARK_PLAN.md §5–§9, IDEAL_EXPECTATIONS.md §2, §5, §8, ARCHITECTURE.md §4–§6, CLAIMS.md, DECISIONS.md D-001 … D-013).

## Outcome

From a clean environment, the README and the local API turn a constrained query into ranked substitutes with constraint states, a caught violation, an Unknown and a degraded path, and a reviewer reads a report whose every number links to raw outputs.

## OKRs

| ID | Measure | Baseline | Passable | Good | Excellent | How Measured | Owning Stories |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **OKR-8 — End-to-end latency** | p50/p95/p99 latency (ms, client-observed, warm; cold start separate), per-stage breakdown, QPS at stated concurrency, peak RSS/VRAM | Not measured. Working budget L = 200 ms p95, TARGET_ONLY (OQ-3) | L fixed for the documented serving hardware in S0/S1 and recorded with the hardware | Chosen configuration meets p95 ≤ L on the documented hardware (the source target is "test the p95 < 200 ms target") | ONNX/INT8 or HNSW adds a point to the Pareto frontier with its quality delta | P-F, fixed query trace; L in S0/S1; traces in S5, S6 | S1 (served-path stage timings, E07-REQ-22), S2 (report reads E06's P-F results, E07-REQ-43 … E07-REQ-46) |
| **OKR-11 — Completion and traceability** | 12-item completion tracker ([expectations §8](../../../../plans/IDEAL_EXPECTATIONS.md#8-completion-tracker-012)); share of reported numbers linked to raw outputs | 0/12 | Core items done: 1, 2, 3, 4, plus the Core parts of 5, 7 and 10 | 12/12 done with gaps recorded (S6 exit) | Each chosen S7 item has its own question, baseline, ablation and leakage check | Tracker review after each milestone (build plan §5) | S2 (linked-number share, E07-REQ-32 … E07-REQ-34, E07-REQ-42), S3 (tracker closure, E07-REQ-74) |

Counter-metrics that bind this epic (PRD, verbatim):

- **Approximate-index recall** (HNSW vs exact top-K) keeps **OKR-8** honest when ANN buys speed (E07-REQ-46).
- **Negative and flat results kept in every report** keep **OKR-11** honest (E07-REQ-42).

Bands are proposals the owner has not reviewed (PRD A-1, OQ-9); every value is TARGET_ONLY until a real run is recorded (D-002). This epic presents OKR-8 numbers that E06's P-F harness measures; it measures none itself.

## Invariants

This epic inherits every INV-1 … INV-24 from the parent. These bind it most directly (PRD, verbatim):

- **INV-3 — Test opened once:** The owner shall open the official test and the unseen-product test once, in S6, with the configuration frozen.
- **INV-12 — Deterministic hard checks:** The deterministic evaluator shall decide the state of every hard constraint (D-007).
- **INV-13 — Unknown is not Satisfied:** IF the evidence for a hard constraint is missing, THEN the deterministic evaluator shall return Unknown (D-007).
- **INV-14 — Unknown ranks below Satisfied:** The constraint-aware ranker shall rank a candidate with an Unknown hard constraint below every all-Satisfied candidate.
- **INV-15 — Soft preferences never remove:** The constraint-aware ranker shall use soft preferences only to adjust the score.
- **INV-16 — Manifest match:** IF the model/index manifest does not match the loaded model, THEN the inference pipeline shall refuse the dense index and serve with `degraded=lexical_only`.
- **INV-18 — Teacher timeout:** IF the teacher misses its deadline in the cascade, THEN the cascade shall return the student order with `degraded=teacher_timeout`.
- **INV-19 — Reranker unavailable:** IF the student or reranker is unavailable, THEN the inference pipeline shall return the fused retrieval order with constraint evaluation and `degraded=no_rerank`.
- **INV-20 — Bounded request:** IF a query is empty, exceeds N characters, or both retrieval branches fail, THEN the API shall return an explicit error. (N is open, OQ-5.)
- **INV-21 — No online LLM:** The online pipeline shall contain no generative LLM (D-005).
- **INV-22 — Protocol-labelled numbers:** Each reported number shall name its protocol, split manifest hash, command, config, seed, hardware and raw per-query output path.
- **INV-23 — TensorServe independence:** SubstituteRank shall share no code, data, model or gate with TensorServe (D-006).
- **INV-24 — Owner-gated actions:** IF a download, training run, paid compute, commit, push or public deployment lacks the owner's explicit approval, THEN the agent shall not start the action.

## Requirements

Search API over the inference pipeline (CT-14, CT-15, FP-1 … FP-8):

- **E07-REQ-01 — Ranked results:** WHEN a client posts a valid query to `/search`, the API shall return at most `top_k` results in the order `SearchPipeline` returns.
- **E07-REQ-02 — Result fields:** The API shall return each result with `rank`, `product_id`, `product_locale`, `title`, `verdict`, `constraints`, `eligible`, `confidence` and `explanation`.
- **E07-REQ-03 — Calibrated confidence:** The API shall return each result's `confidence` as the pipeline's calibrated value within 0 to 1.
- **E07-REQ-04 — One pipeline object:** The API shall obtain every `/search` and `/health` answer through `SearchPipeline` only (CT-14, AD-2).
- **E07-REQ-05 — Health:** WHEN a client calls `/health`, the API shall return each loaded artifact and index ID with its manifest `schema_version` and the startup degraded modes.
- **E07-REQ-06 — Response provenance:** The API shall return in each `/search` response its `request_id` and the model and index artifact IDs that served it.
- **E07-REQ-07 — Empty query:** IF the query is empty, THEN the API shall return status 422 with the error envelope without calling the pipeline.
- **E07-REQ-08 — Oversized query:** IF the query exceeds N characters, THEN the API shall return status 422 with the error envelope without calling the pipeline.
- **E07-REQ-09 — top_k bound:** IF `top_k` is outside 1 to 10, THEN the API shall return status 422 with the error envelope.
- **E07-REQ-10 — rerank_k bound:** IF `rerank_k` is not 10, 20, 50 or 100, THEN the API shall return status 422 with the error envelope.
- **E07-REQ-11 — Error envelope:** The API shall return every error body as the CT-15 envelope holding `code`, `message` and `request_id`.
- **E07-REQ-12 — Retrieval unavailable:** IF both retrieval branches fail, THEN the API shall return status 503 with error code `retrieval_unavailable` (FP-7).
- **E07-REQ-13 — Closed degraded set:** The API shall return `degraded` as a list of CT-15 reason codes that is empty when every stage is healthy.
- **E07-REQ-14 — Teacher timeout:** IF the teacher misses its deadline, THEN the API shall return the student order with `degraded` containing `teacher_timeout` (FP-1).
- **E07-REQ-15 — No rerank:** IF the student or reranker is unavailable, THEN the API shall return the fused retrieval order with `degraded` containing `no_rerank` (FP-2).
- **E07-REQ-16 — Unparsed query:** IF query extraction fails or finds nothing, THEN the API shall return unconstrained results with `degraded` containing `query_unparsed` (FP-3).
- **E07-REQ-17 — Lexical only:** IF the index manifest does not match the loaded encoder, THEN the API shall serve BM25 results with `degraded` containing `lexical_only` (FP-5).
- **E07-REQ-18 — Dense only:** IF the BM25 branch fails while the dense branch works, THEN the API shall return dense results with `degraded` containing `dense_only` (FP-6).
- **E07-REQ-19 — Unknown state:** IF a candidate lacks evidence for a hard constraint, THEN the API shall return that constraint's state as `unknown` (FP-4).
- **E07-REQ-20 — Excluded list:** WHEN `violation_policy` is `filter` and `include_excluded` is true, the API shall list each Violated candidate in `excluded`.
- **E07-REQ-21 — Demote:** WHEN `violation_policy` is `demote`, the API shall rank each Violated candidate below every eligible candidate.
- **E07-REQ-22 (OKR-8) — Stage timings:** WHEN `debug_timings` is true, the API shall return `timings_ms` with every CT-18 stage key and `total`.
- **E07-REQ-23 — Deterministic order:** WHEN a client repeats an identical request against unchanged artifacts, the API shall return the identical result order.
- **E07-REQ-24 — Template explanations:** The API shall return each `explanation` as template text filled from that result's constraint checks (AD-11).
- **E07-REQ-25 — OpenAPI contract:** The API shall publish an OpenAPI schema whose `/search` and `/health` shapes equal the committed CT-15 snapshot.

Final report, cards and evidence (CT-11, CT-12, CT-13, CT-18, BENCHMARK_PLAN.md §9, D-012):

- **E07-REQ-26 — Single test opening:** The report build shall take every official-test and unseen-product-test number from the one S6 frozen-evaluation opening recorded under AD-7.
- **E07-REQ-27 — Repeated opening:** IF the run records show a frozen test split opened more than once, THEN the report build shall fail naming each opening run.
- **E07-REQ-28 — Frozen config mismatch:** IF a test-split number's run record has a `config_sha256` other than the frozen hash, THEN the report build shall fail naming the run.
- **E07-REQ-29 — Frozen hashes shown:** The report shall state the frozen `config_sha256` and the split manifest hash beside every test-split table.
- **E07-REQ-30 — Comparison template:** The report shall present each comparison with every BENCHMARK_PLAN.md §9 template field.
- **E07-REQ-31 — Missing template field:** IF a comparison lacks a §9 template field, THEN the report build shall fail naming the comparison and the field.
- **E07-REQ-32 (OKR-11) — Raw-output links:** The report shall link every reported number to its CT-11 run record and its CT-12 per-query output file.
- **E07-REQ-33 (OKR-11) — Broken link:** IF a linked run record or per-query file does not exist, THEN the report build shall fail naming the number and the path.
- **E07-REQ-34 (OKR-11) — Linked-number count:** WHEN the report builds, the report build shall print the count of reported numbers beside the count linked to existing raw outputs.
- **E07-REQ-35 — Final tables:** The report shall present E02's final B0–B8, ablation and sensitivity tables with their protocol labels.
- **E07-REQ-36 — Cross-protocol comparison:** IF a report comparison mixes two protocols, THEN the report build shall fail naming the comparison (AD-16).
- **E07-REQ-37 — P-E beside official:** The report shall present each P-E unseen-product result beside its official-test P-A result.
- **E07-REQ-38 — Paired CIs:** The report shall show the paired-bootstrap 95% CI over queries and its resample count for every comparison.
- **E07-REQ-39 — Seed limitation:** IF a main model has fewer than 3 seeds, THEN the report shall state the single-seed limitation beside its numbers.
- **E07-REQ-40 — Error analysis:** The report shall include error analysis by product category and by query source bucket.
- **E07-REQ-41 — Published references:** The report shall label 0.83, 0.23/0.62, 0.44/0.76 and 0.9043 as published references with their protocol differences.
- **E07-REQ-42 (OKR-11) — Negative results kept:** The report shall keep every negative, flat and inconclusive comparison with its keep or drop decision.
- **E07-REQ-43 (OKR-8) — Pareto plot:** The report shall present E06's nDCG@10 versus p95 Pareto plot with the chosen configuration marked.
- **E07-REQ-44 (OKR-8) — Latency read:** The report shall state warm p50, p95 and p99, cold start separately, and whether p95 meets L on the named serving hardware.
- **E07-REQ-45 (OKR-8) — Latency provenance:** IF a latency number lacks a CT-18 trace file or comes from a RunPod training pod, THEN the report build shall fail.
- **E07-REQ-46 (OKR-8) — HNSW recall:** IF the report shows an HNSW point, THEN the report shall show its approximate-index recall against exact top-K beside it.
- **E07-REQ-47 — Model card:** The model card shall state each served model's base checkpoint revision, run ID, split manifest hash, evaluated protocols and limitations.
- **E07-REQ-48 — Data card:** The data card shall state the ESCI source, license, file hashes, US counts, split definitions, challenge-set freeze hash and label limitations.
- **E07-REQ-49 — Environment snapshot:** WHEN the final report builds, the report build shall write the library versions and hardware of its runs to `docs/environment/`.
- **E07-REQ-50 — Document locations:** The report build shall write the technical and run reports to `docs/reports/` and both cards to `docs/cards/` (D-012).
- **E07-REQ-51 — No root documentation:** IF a documentation file other than `README.md` or `AGENTS.md` sits at the repository root, THEN the docs gate shall fail (AD-18).
- **E07-REQ-52 — Training instructions:** The reproducible training instructions shall list each trained artifact's command, config, seed, split manifest hash, hardware and run record path.
- **E07-REQ-53 — Credential reference:** The training instructions shall name the RunPod credential only as `RUNPOD_API_KEY` in the git-ignored `.env`.
- **E07-REQ-54 — Owner gates in instructions:** The training instructions shall mark each download, training run and pod rental as needing the owner's approval.
- **E07-REQ-55 — Evidence rows:** WHEN a report number is measured, the report build shall draft its evidence register row with every BUILD_PLAN.md §5 field.
- **E07-REQ-56 — Claims stay TARGET_ONLY:** IF an SR-T claim lacks its required evidence, THEN the evidence update shall keep that claim TARGET_ONLY with its `[X]` placeholders.
- **E07-REQ-57 — Claims become MEASURED:** WHEN an SR-T number is measured, the evidence update shall set that claim to MEASURED with the number linked to its report row.
- **E07-REQ-58 — Owner verifies claims:** IF the owner has not passed the CLAIMS.md checklist for a claim, THEN the evidence update shall not set VERIFIED.
- **E07-REQ-59 — Technology listing:** The evidence update shall list a technology in the SubstituteRank entry only after a run record shows its use.

Demo gate, quick-start and S6 closure (BUILD_PLAN.md §4–§5, IDEAL_EXPECTATIONS.md §8):

- **E07-REQ-60 — Frozen artifacts:** The demo shall start from the frozen chosen configuration whose artifact IDs match the report's final tables.
- **E07-REQ-61 — Artifact mismatch:** IF the `/health` artifact IDs differ from the report's frozen artifact IDs, THEN the demo script shall stop printing both ID lists.
- **E07-REQ-62 — Demo step 1:** WHEN the operator runs demo step 1, the demo shall show B0 and B1 results beside the final system with constraint states per result.
- **E07-REQ-63 — Demo step 2:** WHEN the operator runs demo step 2 "phone case without ring", the demo shall show a ring-bearing candidate's negation constraint as Violated.
- **E07-REQ-64 — Demo step 3:** WHEN the operator runs demo step 3, the demo shall show the missing-attribute constraint as Unknown.
- **E07-REQ-65 — Demo step 4:** WHEN the operator runs demo step 4 with the forced-timeout serving config, the demo shall show the result labelled `teacher_timeout`.
- **E07-REQ-66 — Demo step 5:** WHEN the operator runs demo step 5, the demo script shall rerun one report row's command and print recomputed beside reported values.
- **E07-REQ-67 — Step 5 mismatch:** IF a recomputed value differs beyond the `configs/evaluation.yaml` tolerance, THEN the demo script shall fail naming the report row.
- **E07-REQ-68 — API only:** The demo shall call only the local `/search` and `/health` endpoints.
- **E07-REQ-69 — Demo error display:** IF the API returns an error envelope, THEN the demo shall display its code and message in place of results.
- **E07-REQ-70 — ESCI text only:** The demo shall display only ESCI product text and local placeholder graphics.
- **E07-REQ-71 — No illustrative values:** The demo shall display confidence values only from API responses.
- **E07-REQ-72 — Quick-start:** WHEN a reader follows the README quick-start in a clean environment built with `uv sync`, the API shall return ranked substitutes with constraint states.
- **E07-REQ-73 — Missing artifact:** IF a frozen artifact that the quick-start needs is missing, THEN the quick-start check shall stop naming the missing path and its build command.
- **E07-REQ-74 (OKR-11) — Tracker closure:** WHEN S6 closes, the completion tracker shall show each of its 12 items done with an evidence link or as a recorded gap.
- **E07-REQ-75 — Milestone checklist:** WHEN S6 closes, the agent shall update the README status, diagrams, limitations and DECISIONS.md per BUILD_PLAN.md §5.
- **E07-REQ-76 — Tests pass:** WHEN S6 closes, the default CPU test selection shall pass with zero failures.
- **E07-REQ-77 — Deployment statement:** The README shall state that public deployment needs the owner's separate authorization.

## Story Coverage Matrix

| Story | Chunky Vertical Slice | Requirements Covered | Binding Invariants | OKRs Moved |
| --- | --- | --- | --- | --- |
| **S1** `story-viewers-search-the-local-api` | A client posts a constrained query to the local FastAPI app and gets ranked results with verdicts, constraint states, confidence, provenance and every degraded or error path, on fixture artifacts | E07-REQ-01 … E07-REQ-25 | INV-12, INV-13, INV-14, INV-15, INV-16, INV-18, INV-19, INV-20, INV-21 | OKR-8 |
| **S2** `story-reviewers-trace-every-report-number` | The final technical report, model card, data card, environment snapshot, training instructions and evidence updates are built from the one S6 test opening, and every number links to raw outputs | E07-REQ-26 … E07-REQ-59 | INV-3, INV-22, INV-24 | OKR-8, OKR-11 |
| **S3** `story-a-clean-environment-runs-the-demo-gate` | From a clean clone, the README quick-start starts the frozen system and the demo runs the five demo-gate steps; S6 closes with the 12-item tracker | E07-REQ-60 … E07-REQ-77 | INV-13, INV-18, INV-21, INV-23, INV-24 | OKR-11 |

## Done when

- Exit gate (PRD Epic Map, verbatim): S6 — "From a clean environment, the README turns a query into ranked substitutes with constraint states. A failure case and a degraded path are reproducible. Tests pass. Every reported number links to raw outputs. **Exit:** the 12-item completion tracker ([IDEAL_EXPECTATIONS.md](../../../../plans/IDEAL_EXPECTATIONS.md), §8) is done, with any gaps recorded. Public deployment needs separate authorization."
- Check when done (PRD Epic Map): a clean environment runs the five demo-gate steps (BUILD_PLAN.md §4), observed by the owner (S3 Verify).
- The OKR-8, OKR-11 bands named in the OKRs table for this epic's tier are read on validation (INV-2), with paired-bootstrap 95% CIs over queries, and any shortfall is recorded with its error analysis; test-split numbers come only from the one S6 opening (INV-3).
- The default CPU test selection (`-m "not needs_data and not slow and not gpu and not bench"`) passes, including this epic's tests: `api` (`/search` and `/health` shapes match CT-15, bounds return 422, both-branches-down returns the error envelope, OpenAPI snapshot), `integration` (every failure path FP-1 … FP-8 through the API, demo steps 1–5 on fixtures) and `gate` (report links, single test opening, template fields, docs locations).
- Every number this epic reports names its protocol, split manifest hash, command, config, seed, hardware and raw per-query output path (INV-22), the report build prints a linked-number count equal to the reported-number count, and the after-milestone checklist (BUILD_PLAN.md §5) has run: README, diagrams, limitations, evidence rows, negative results kept.

## Boundaries

- Non-goal: public deployment; it needs separate owner authorization (INV-24).
- Non-goal: an online generative LLM, chatbot, RAG app or price-comparison site (INV-21, D-005).
- Non-goal: third-party retailer product photos; ESCI text only or placeholder graphics.
- Non-goal: showing the brief's illustrative values (e.g. "96%" confidence) as model output.
- Non-goal: frontend work beyond the 10% backend-and-frontend effort budget.
- Non-goal: new `SearchPipeline` stages; E07 adds no stage, only request bounds and serialization (CT-14 stage table).
- Non-goal: running P-F latency benchmarks; E06's harness measures them and this epic presents them.
- Touch point: final B0–B8 tables, ablation and sensitivity tables, the one-time S6 test opening — owner: epic-evaluation-harness-and-baselines (PRD A-4; see Source conflict SC-E07-1).
- Touch point: frozen chosen configuration, P-F traces (CT-18) and the Pareto plot — owner: epic-efficient-inference.
- Touch point: `SearchPipeline` (CT-14) stages, degraded codes and explanation templates — owners: epic-evaluation-harness-and-baselines (skeleton), epic-neural-retrieval-hard-negatives (FP-5 … FP-7), epic-multi-task-neural-reranking (FP-2), epic-constraint-intelligence-and-challenge-set (FP-3, FP-4, templates), epic-efficient-inference (FP-1); this epic consumes them through the API.
- Touch point: workspace evidence register (`../EVIDENCE_LOG.md`) — evidence rows only; owner: the owner (workspace).

## References

- parent — docs/bmad/initiative-substituterank/initiative-substituterank.md, sections Capabilities, Invariants, Notes
- prd — docs/bmad/initiative-substituterank/prd-substituterank/prd-substituterank.md, section Epic map › E07: Serving, demo and research report
- prd — docs/bmad/initiative-substituterank/prd-substituterank/prd-substituterank.md, sections OKRs, Invariants, Shared nouns and seams, Journeys, Deferred decisions and risks, Assumptions
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, sections Invariants and decisions (AD-2, AD-7, AD-9, AD-11, AD-15, AD-16, AD-18, AD-20, AD-22), Failure and degradation paths, Telemetry and provenance, Test architecture, Explicitly deferred decisions
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, CT-11, CT-12, CT-13, CT-14, CT-15, CT-18
- crosswalk — docs/bmad/initiative-substituterank/spine-prd-crosswalk.md, sections 2, 4, 6, 7, 8
- plan — docs/plans/BUILD_PLAN.md, sections 2 Milestones (S6), 3.1 RunPod guardrails, 4 Demo gate, 5 Checklist after each milestone
- plan — docs/plans/BENCHMARK_PLAN.md, sections 5.5, 6, 7, 9
- plan — docs/plans/IDEAL_EXPECTATIONS.md, sections 2, 5, 8
- plan — docs/ARCHITECTURE.md, sections 4, 5, 6
- evidence — docs/CLAIMS.md
- decisions — docs/DECISIONS.md, D-005, D-009, D-011, D-012, D-013, O-08, O-12

## Notes

- Waits on epic-efficient-inference because: S6 "requires S5"; the API and demo serve the frozen chosen configuration. E06's final efficiency tables run in S6 beside this epic, so the epic file carries no whole-epic gate; stories 1 and 2 pin epic-efficient-inference.
- Waits on epic-evaluation-harness-and-baselines because: the report presents E02's one-time S6 test opening, final B0–B8, ablation and sensitivity tables and per-query outputs; story 2 pins epic-evaluation-harness-and-baselines (needs line in the initiative `tickets.toml`).
- Decision: 2026-12-21 — PRD judgment gate: no `prd-epic`. The PRD E07 entry, journeys UJ-1 … UJ-4, BUILD_PLAN.md §4, CT-14 and CT-15 settle the behaviour, failure paths and OKR reads; stakes are internal (PRD A-5).
- Decision: 2026-12-21 — Requirements E07-REQ-01 … E07-REQ-77 derived from the sources; `refined: true` because no open question blocks a Requirements line: O-08 gates only the start of story 3, and OQ-5 changes only the configured value of N.
- Decision: 2026-12-21 — Sliced into three journey stories in build order: 1 search API, 2 traceable report, 3 clean-environment demo gate. Stories 1 and 2 share no code and run in parallel; story 3 waits on both. No standalone setup, frontend or test story (slice.md).
- Decision: 2026-12-21 — SC-2, SC-3 and SC-4 read as resolved for this epic: spine and contracts v1.1.0 stage CT-14 by epic and give the report and cards to E07; D-012 fixes `docs/reports/`, `docs/cards/` and `docs/environment/`. The initiative Notes still list them as open; Sofia updates them at initiative level.
- Decision: 2026-12-21 — The commit step was skipped: the owner has not approved commits (AGENTS.md, O-12, INV-24).
- Source conflict: SC-E07-1 Final evaluation ownership — the coordinator's guidance for this refinement says E07 owns the final held-out evaluation (frozen config, opening the official and unseen-product tests once), the ablation and sensitivity tables and the Pareto plot integration; PRD A-4, the initiative `tickets.toml` and E02's Boundaries give the opening and the tables to E02, with E07 presenting them. The initiative Open question "E02 reads later epics' outputs", option (c), is the same move. This epic follows the settled tree: story 2 consumes and verifies the opening (E07-REQ-26 … E07-REQ-29) and integrates E06's Pareto plot (E07-REQ-43). Each E07-REQ line holds under either outcome; option (c) would add the opening command to story 2. Owner: John and the owner.
- Assumption: No `ux-epic` from Sally exists for the demo. UX stays light inside the 10% effort budget; story 3 keeps its criteria functional, and the builder chooses layout. Offer Sally only if the owner wants more than the five demo-gate views.
- Assumption: CT-15 spine assumptions hold until the E07 `arch-epic` (S6 start) confirms them: N = 256 read from `configs/serving.yaml`, status 422 for bounds and 503 for `retrieval_unavailable`, `degraded` as a list with `dense_only` and `query_unparsed`, lowercase wire states. Tests read N from config, so OQ-5 changes no test.
- Assumption: `/health` also reports each manifest's `schema_version` (beyond the CT-15 spine-fixed artifact IDs), so a served result shows which manifest versions it ran.
- Assumption: The demo gets B0 and B1 results from `SearchPipeline` instances built from the B0 and B1 configs (CT-14 E02 skeleton), not from a new CT-15 field.
- Assumption: API and demo tests run on hand-made fixture artifacts with deterministic stub rerankers (fixed scores per fixture product), not real ESCI rows (spine fixture rules).
- Assumption: Card contents are limited to fields the contracts already carry (CT-01, CT-04, CT-09, CT-11, CT-16); the training instructions live under `docs/reports/`; drafted evidence rows go to a file under `docs/reports/` that the owner copies into the workspace register.
- Open question: O-08 — Frontend (React app / single server-rendered page / CLI only); source recommendation: minimal React page. Blocks the start of story 3 (`unknown` on its entry). Owner.
- Open question: OQ-5 — Query length bound N and bounds on K values in the API contract (spine assumes N = 256, `top_k` 1–10, `rerank_k` ∈ {10, 20, 50, 100}); Winston / owner, by S6 or earlier if E06 benchmarks the API path.
- Open question: O-12 — Commit the planning docs; owner reviews first.
- Open question: Request deadlines and frontend framework detail (spine deferred decisions); this epic's `arch-epic` at S6 start.
