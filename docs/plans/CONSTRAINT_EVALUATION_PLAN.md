# Constraint layer: independent evaluation plan

Status: proposal, 2026-12-25 UTC. Nothing here has been run on a test split or a paid machine. Costs are estimates,
not measurements, unless a run is named.

## What exists

| Part | State |
|---|---|
| Rule query and product extractors, rule evaluator | Built and tested on fixtures; attribute store `rules-v0.parquet` |
| B6-rules pipeline (`configs/final/b6_rules.yaml`) | Loads and serves (D-039 smoke: 14.2 GB RSS, 7–8 s per query); not frozen, not evaluated (D-038) |
| Challenge set v1 (650 items) | Frozen; already read once by the S6 opening for the eight unconstrained systems |
| Constraint training set, B5, B6, neural extractor | Code only; no artifacts |
| Extraction annotations (`data/audit/extraction/heldout.jsonl`) | Missing |

## Why v1 is not an independent test of the rules

1. Its queries come from validation and from templates, and the generator keeps the ones **the rule parser can
   parse** (`constraints/challenge.py`). Queries the rules miss are mostly absent, so v1 cannot measure extraction
   misses and is likely to favour B6-rules.
2. Its labels were drafted by two LLM annotators and passed by one owner review. There is no second human.
3. Negation (7 items) and compatibility (14) are too few to report alone.

v1 can still give a paired B6-rules vs B4 reading, labelled "rule-parsable constraints only". It is a frozen test
slice, so running it needs the owner's approval.

## Plan

| Step | Work | Data | Cost | Needs |
|---|---|---|---|---|
| E0 (done 2026-12-26, negative) | Replay the stored B4 P-B top 100 as B4 and B6-rules, filter and demote | Validation | USD 0 | Nothing (CPU) |
| E1 | **Development set**: about 100 queries picked from validation *without* using the rule parser, none in v1; a person writes the constraints and labels the top candidates, blind to rule output | Validation | USD 0; about 4–6 h of annotation | Owner time or approval of LLM drafts plus owner review |
| E2 | Fix rules on E1 errors only; report parse coverage, span F1 and state accuracy; pick filter or demote (O-07) | E1 | USD 0 | O-07 decision |
| E3 | **Independent test v2**: about 200 queries, same method as E1, at least 30 negation and 30 compatibility items, frozen and hashed after the rules are frozen; a second human labels at least 100 items | New slice, neither E1 nor v1 | USD 0; about 10–15 h of annotation | Owner; second annotator |
| E4 | Open v2 once: B4 vs B6-rules, false-eligibility and violation rate with paired bootstrap CIs, plus Suitable@10, nDCG@10 and the share of excluded products that ESCI labels Exact | v2, validation | USD 0 | Owner approval |

Success for OKR-5: the B6-rules − B4 interval for false eligibility lies below zero on v2, with nDCG@10 and the
excluded-Exact share reported beside it. A null result is recorded and ends the claim.

E0 result: B6-rules is below B4 on validation (nDCG@10 0.4359 vs 0.4387, Suitable@10 delta −0.0022), parses a
constraint in 5.1% of queries, and excludes mostly Exact or Substitute items among the judged ones it removes
([audit](../evidence/s6-completion-audit.md)). E1 should therefore start from those 124 queries' failure types, then
sample E1 queries independently as above. Freezing B6-rules for v1 or v2 now is not worthwhile.

A [blind check](../evidence/s6-b6-rules-validation-check.md) on 2026-12-26 found three causes: bare numbers parsed as
minimums, junk `feature:` constraints, and demotion of Unknown. A conservative fix was run on a held-out sample afterwards
(below). E1 should be drawn from queries outside both samples.

## Fixing B6-rules (run once, 2026-12-26 UTC, inconclusive)

Done with the conservative variant the owner approved (D-047): a bare number is exact only where the context makes
it clear (voltage, bulb wattage, the size of a part to fit). The success criterion was **not met**; see the
[result](../evidence/s6-b6-rules-heldout-result.md). Owner review of the labels is open. The text below is the plan as
proposed.

This replaces E1–E2 for the rule fix. E3 (v2) still applies to any claim about negation and compatibility.

### Data split

| Set | Content | Use |
|---|---|---|
| Development | The 30 queries and 168 labels of the [blind check](../evidence/s6-b6-rules-validation-check.md) | Debug and choose the fixes. No result on it is evidence |
| Held out | Other validation queries, without the 30 and without any query text in challenge v1, in a seeded random order (13). A screener who sees only the query text takes them in order until 150 state a hard requirement | One run after the rules are frozen |

The screen does not use the rule parser, so parser misses stay in. The ordered ID list is hashed before any code
changes. Aggregate output over all 380 parsed queries (including the junk feature names) has already been seen.

### Fixes

| Cause | Proposed change (`constraints/query_rules.py`, `constraints/stage.py`) | Owner decision |
|---|---|---|
| Bare number means `>=` (documented E05 behaviour) | A bare quantity means equal, within 2% after unit conversion. Explicit words ("at least", "under") keep their operator. A listing with several sizes satisfies if one matches | Yes: changes the specification |
| Junk `feature:` constraints | Make an absence constraint only for a list of known features (ring, kickstand, MagSafe, touchscreen and the other registry names); otherwise none | No |
| Unknown demoted below satisfied | Unknown keeps its retrieval position; only Violated is filtered or moved down | Yes: changes the ranking rule |

Each fix gets unit tests from the development cases and is measured on its own there.

### Held-out measurement

1. Freeze the rules (commit and hash), then replay B4 and B6-rules on the held-out queries (CPU, about a minute each).
2. Label only the products that differ between the two top 10 lists, shuffled, with the system hidden.
3. Primary result: violations per top 10, B6-rules − B4, with a paired bootstrap 95% CI over queries. Guard: nDCG@10
   falls by no more than 0.005 (owner may change this before the run). Also report Suitable@10, the number of queries
   changed, removed products that ESCI labels Exact, and Unknown labels.
4. Success needs the whole interval below zero and the guard met. A null or negative result is recorded and the
   held-out set is then spent: it cannot judge a further fix.

### Checking the labels

- Written guideline, with the reading of a bare number, fixed and hashed before labelling.
- Two labellers work separately and see neither rule states nor the system: two LLM annotators, one in a fresh session
  that has not read the rule code. Report agreement and Cohen's κ; below 0.7, revise the guideline and relabel.
- The owner decides every disagreement and audits 100 random agreed labels; the audit error rate is reported.
- Labels are frozen and hashed. They are described as LLM labels with owner review, not as human annotation.

### Cost and limits

- Money: USD 0 (CPU replay, no paid compute). LLM labelling uses session quota.
- Volume: at most about 1,500 pairs (estimate from the 8 swaps per query seen on changed queries); fewer if the fixes
  change fewer lists.
- Owner time: about 1.5–2 h (about 10% disagreements, as in D-040, plus the audit, at 20 s a label). A fully human
  second labeller would need about 8 h.
- Precision: if the spread matches the check, 150 queries narrow the interval on the violation share of swapped
  products from about ±0.17 to about ±0.08. A small effect may still be unresolved.
- Limits: validation, not test; US English; product text only; two LLM labellers share biases; queries with
  constraints are a small share of traffic, so the effect on the whole system is small.

A second check after the unit-reading fix was also **not met** ([result](../evidence/s6-b6-rules-v2-result.md)).
B5 readiness and the weak-label problem are in [this note](../evidence/s6-b5-readiness.md).

## B5, B6 and B-A0

| System | Missing | GPU estimate | Cost |
|---|---|---|---|
| B5 (B4 + constraint head) | The constraint training set (CPU, `constraints.training_set`); filled placeholders in `configs/jobs/teacher-b5.yaml`; a full-scale plan and job (only the pilot job exists); approval | Pilot: 16,700 steps at the measured 0.426 s/step on an RTX 4000 Ada, about 2 h. Full run with pool scoring: about 2.6 h, assumed equal to the B4 full job | RunPod: about USD 0.7 pilot and USD 0.8 full, USD 1.5–2 together. Kaggle: USD 0, after porting the job; slower by an unmeasured factor |
| B6 (B5 + constraint stages) | B5; a full B5 pool run; the constraint stage choices from E2. The neural extractor is optional and needs hand annotations first | Evaluation only after B5 | No extra GPU for the validation replay |
| B-A0 (Amazon Task 1 MiniLM) | The fine-tune; the OQ-4 tolerance; approval | About 39,000 steps at batch 32 over 1,248,326 train pairs; at the 0.11 s/step measured for the student's MiniLM-L-12 (different input length), about 1.5 h with evaluations | Kaggle: USD 0. RunPod: about USD 0.6 |

Money already spent is USD 3.93 of the USD 10 cap (D-022).

Recommended order: E0, E1, E2, E3, E4. Train B5 only after E4 shows the rules' error types, because B5 learns from
the rules' weak labels and is likely to repeat their mistakes. B-A0 is independent; run it on Kaggle if the 0.83
agreement check is wanted. B-A0 and B5 would be validation-only: their test numbers need another opening, which is
not proposed.
