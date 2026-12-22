---
id: 3
type: story
title: "A clean environment runs the demo gate"
parent: epic-serving-demo-and-report
covers: [E07-REQ-60, E07-REQ-61, E07-REQ-62, E07-REQ-63, E07-REQ-64, E07-REQ-65, E07-REQ-66, E07-REQ-67, E07-REQ-68, E07-REQ-69, E07-REQ-70, E07-REQ-71, E07-REQ-72, E07-REQ-73, E07-REQ-74, E07-REQ-75, E07-REQ-76, E07-REQ-77]
okrs: [OKR-11]
invariants: [INV-13, INV-18, INV-21, INV-23, INV-24]
context: [docs/plans/BUILD_PLAN.md, docs/plans/IDEAL_EXPECTATIONS.md, docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md, docs/DECISIONS.md]
after: [1, 2]
refined: false
hitl: true
risk: medium
---

# A clean environment runs the demo gate

## Description

From a clean clone, the README quick-start starts the frozen system behind the story-1 API, and the minimal demo (O-08) with its demo script runs the five BUILD_PLAN.md §4 steps, step 5 reproducing a story-2 report row; S6 then closes with the 12-item completion tracker. The owner does part of the work: the owner answers O-08 before the start, runs the clean-environment demo gate, and closes the tracker.

## Requirements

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

## Invariants & Boundaries

- Binding invariants: `INV-13` (Unknown is not Satisfied), `INV-18` (teacher timeout), `INV-21` (no online LLM), `INV-23` (TensorServe independence), `INV-24` (owner-gated actions)
- Must not change: the CT-15 contract and the story-1 API behaviour; the demo is a client of the API only.
- Must not change: the story-2 report; step 5 reruns a row and compares, never rewrites it.
- Must not change: the effort budget; the demo stays a minimal surface within the 10% backend-and-frontend share.

## Verification

Fixtures: `serving-mini` and its `teacher-timeout.yaml` from story 1 (products FX-001 … FX-010, queries Q1 = "USB-C cable at least 100W 2m braided", Q2 = "phone case without ring"); fixture B0 and B1 pipeline configs over the same products; `report-mini` from story 2 with row "B0 · P-A · nDCG@10" whose synthetic value equals a BM25 rerun on the fixture judged list. Demo checks run against the demo script, which drives the same API calls as the page; page rendering is checked by hand.

| Case / ID | Input / Condition | Expected Observable Output | Check Method |
| --- | --- | --- | --- |
| E07-REQ-60 | demo script start against `serving-mini` with `report-mini` listing the same artifact IDs | the script prints the frozen artifact IDs from `/health`, equal to the report's frozen IDs, and proceeds to step 1 | `tests/integration/test_demo_gate.py::test_demo_starts_from_frozen_artifacts` [`integration`] |
| E07-REQ-61 | `report-mini` lists `fx-student-v2` while `/health` reports `fx-student` | the script exits non-zero before step 1 and prints both ID lists | `tests/integration/test_demo_gate.py::test_artifact_mismatch_stops_demo` [`integration`] |
| E07-REQ-62 | step 1 with Q1 | output holds three ranked columns "B0", "B1" and "final"; the final column starts with FX-001; every final-column result shows its `power_w` and `length_m` states | `tests/integration/test_demo_gate.py::test_step1_b0_b1_beside_final_with_states` [`integration`] |
| E07-REQ-63 | step 2 with Q2, `include_excluded` true | FX-005 "Phone case with ring holder" is shown with its ring constraint "Violated"; FX-006 ranks first with the constraint "Satisfied" | `tests/integration/test_demo_gate.py::test_step2_negation_violation_caught` [`integration`] |
| E07-REQ-64, INV-13 | step 3 with Q1 | FX-004 shows `power_w` "Unknown", never "Satisfied", and ranks below every all-Satisfied result | `tests/integration/test_demo_gate.py::test_step3_missing_attribute_shows_unknown` [`integration`] |
| E07-REQ-65, INV-18 | step 4 with `teacher-timeout.yaml` | the output shows "degraded: teacher_timeout" and the stub student order with FX-001 first | `tests/integration/test_demo_gate.py::test_step4_forced_teacher_timeout` [`integration`] |
| E07-REQ-66 | step 5 on row "B0 · P-A · nDCG@10" of `report-mini` | the script runs the row's recorded command and prints recomputed and reported values side by side; they are equal (BM25 is deterministic) | `tests/integration/test_demo_gate.py::test_step5_reproduces_report_row` [`integration`] |
| E07-REQ-67 | the same row with the reported value raised by 0.01 | the script exits non-zero naming "B0 · P-A · nDCG@10" and both values | `tests/integration/test_demo_gate.py::test_step5_mismatch_fails` [`integration`] |
| E07-REQ-68, INV-21 | static scan of `frontend/` sources and the demo script | every HTTP call targets `/search` or `/health` on the configured local base URL; no other host, no LLM client and no external API appears | `tests/unit/test_demo_static.py::test_demo_calls_only_local_api` [`unit`] |
| E07-REQ-69 | API stub answers 503 with `retrieval_unavailable` | the demo script prints the code "retrieval_unavailable" and the message, and no result rows | `tests/integration/test_demo_gate.py::test_error_envelope_displayed` [`integration`]; Manual (browser): the page shows the same code and message |
| E07-REQ-70 | static scan of `frontend/` sources and built assets | no `<img>`, `srcset` or CSS `url()` points at an http(s) host; every image file sits in the frontend's local placeholder folder | `tests/unit/test_demo_static.py::test_no_external_images` [`unit`] |
| E07-REQ-71 | static scan; step 1 with Q1 | no hard-coded percentage such as "96%" in `frontend/` or the demo script; the confidence shown for FX-001 equals the API `confidence` rounded to 2 decimals | `tests/unit/test_demo_static.py::test_no_hardcoded_confidence` [`unit`]; `tests/integration/test_demo_gate.py::test_confidence_comes_from_api` [`integration`] |
| E07-REQ-72 | README quick-start code blocks | every command's entry point, config and path exists or is produced by an earlier quick-start command; the API host in the quick-start is 127.0.0.1 | `tests/gates/test_readme_quickstart.py::test_quickstart_commands_resolve` [`gate`] |
| E07-REQ-72 | fresh clone into an empty folder, `uv sync`, then the README quick-start with the frozen artifacts | POST Q1 to `/search` returns ranked substitutes with constraint states; the owner saves the terminal transcript under `docs/environment/` | Manual (owner, clean environment) |
| E07-REQ-73 | temporary copy with `indexes/` renamed; run the quick-start check | exit non-zero; message names the missing `indexes/<index_id>/MANIFEST.json` path and the command that builds it | `tests/gates/test_readme_quickstart.py::test_missing_artifact_named_with_build_command` [`gate`] |
| E07-REQ-74 | `docs/plans/IDEAL_EXPECTATIONS.md` §8 after closure; a fixture copy with item 9 lacking both status and gap reason | real file → 12 rows, each "done" with a link to an existing evidence file or "gap" with a non-empty reason; fixture → gate fails naming item 9 | `tests/gates/test_completion_tracker.py::test_tracker_items_done_or_gap` [`gate`] |
| E07-REQ-75 | the repository after S6 | every relative link in `README.md` and `docs/**` resolves; README status names S6; diagrams re-rendered with the SVG linked; limitations and DECISIONS.md scope changes recorded | `tests/gates/test_docs_links.py::test_relative_links_resolve` [`gate`]; Manual: owner review against BUILD_PLAN.md §5 |
| E07-REQ-76 | `uv run pytest -m "not needs_data and not slow and not gpu and not bench"` on the owner's CPU machine | exit code 0, zero failures and zero errors | Manual (local CI run before closure) |
| E07-REQ-77, INV-24 | `README.md` | it holds the sentence "Public deployment needs separate authorization from the owner."; no deployment step runs in the quick-start | `tests/gates/test_readme_quickstart.py::test_readme_states_deployment_gate` [`gate`] |
| INV-23 | `pyproject.toml`, `uv.lock`, imports under `src/`, `api/`, `frontend/` | no path, git or package dependency on TensorServe and no `tensorserve` import | `tests/gates/test_independence.py::test_no_tensorserve_dependency` [`gate`] |

Verify: BUILD_PLAN.md §4 demo gate, run by the owner from a fresh clone: `uv sync`, follow the README quick-start with the frozen artifacts, then run the five demo steps: (1) "USB-C cable at least 100W 2m braided" shows B0 and B1 beside the final system with constraint states; (2) "phone case without ring" shows the ring case as Violated; (3) a missing-attribute product shows Unknown; (4) the forced-timeout config shows `teacher_timeout`; (5) one report row recomputes to its reported value; the completion tracker then shows 12 items done or with recorded gaps.

## References

- parent — docs/bmad/initiative-substituterank/tickets/epic-serving-demo-and-report/epic-serving-demo-and-report.md, sections Requirements, Notes
- plan — docs/plans/BUILD_PLAN.md, sections 2 (S6), 4 Demo gate, 5 Checklist after each milestone
- plan — docs/plans/IDEAL_EXPECTATIONS.md, sections 2, 5, 8
- contract — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank-contracts.md, CT-15
- architecture — docs/bmad/initiative-substituterank/arch-spine-substituterank/arch-spine-substituterank.md (AD-11, AD-12, AD-18), Structural seed and operations, Test architecture
- decisions — docs/DECISIONS.md, O-08

## Notes

- Open question: O-08 — Frontend: minimal React page / single server-rendered page / CLI only; source recommendation: minimal React page. The start waits on the owner's answer (`unknown` on the entry); the criteria hold for each option.
- Assumption: No `ux-epic` exists; the builder picks the layout, and the page shows for each result its title, verdict, constraint states, confidence, explanation and the `degraded` codes, with B0, B1 and final columns for step 1.
- Assumption: Demo step 4 uses a separate serving config that forces the teacher deadline to pass, never a request field, so CT-15 stays unchanged.
- Assumption: The demo gets B0 and B1 results from `SearchPipeline` instances built from the B0 and B1 configs (epic Notes).
- Risk: medium — a failed demo blocks the S6 exit, but every step has an automated fixture check before the owner's run.
