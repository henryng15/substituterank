# B5 with cleaned constraint labels: plan

Status: plan, 2026-12-26 UTC. The owner chose "clean the labels first" over training B5 on raw rule labels or stopping
(2026-12-26 chat; [readiness note](../evidence/s6-b5-readiness.md), option 1). The design choices below are agent
decisions under the owner's delegation of non-critical choices (D-052). Nothing here reads a test split or the
frozen challenge set v1, and nothing uses paid compute.

## Why

The rule weak labels disagree with an independent LLM reading on 30% of `satisfied` and most `unknown` pairs
([check](../evidence/s6-b5-weak-label-check.jsonl)). B5 trained on them would learn the rules' mistakes. The trainer
already masks L_constraint on pairs whose `constraint_label` is null (`training/train_reranker.py`), so cleaner labels
need a new label file, not a trainer change.

## Design

| Part | Choice | Reason |
|---|---|---|
| Training label pool | The 32,743 pairs of the rules-v1 training set (`constraints.training_set`, run `20261226-064152`), all from `train` queries | Same hand-off format; already disjoint from every challenge pair |
| Training sample | 4,000 pairs, seeded (13), stratified by weak state: all 2,248 `violated`, 1,252 `satisfied`, 500 `unknown`. Every other pair gets a null label (masked) | About the label budget of one session; keeps the rare violated class whole |
| Head 2 gold | About 1,200 pairs from validation: 120 queries that state a hard requirement, screened by query text only (not the rule parser), from a seeded order that leaves out the 30 blind-check queries, the 150 held-out queries, the 108 parsed queries of the v2 pool and every challenge v1 query text; the top 10 of the stored B4 P-B list per query | Head 2 has no other validation gold (E04-REQ-61 names challenge v1, which the S6 opening already read) |
| Labels | Pair state from query text and product title, brand, color and first two bullets, by the [held-out guideline](../evidence/s6-b6-rules-heldout-guideline.md) (bare number = the value asked for, D-047). The labeller sees neither rule output nor ESCI label | One fixed guideline, already used twice |
| Labellers | Owner change, 2026-12-26: two labellers label **every** training and gold item. A is `claude-opus-5-5`, B is `claude-opus-5-6` with a differently worded prompt. A training pair's `constraint_label` is the label A and B agree on, else null (masked) unless the owner decides it. Gold is the agreed plus the owner-decided pairs. Report agreement, confusion and Cohen's κ for A vs B on training and on gold, and the rule weak label vs the final label. The 800-item `train_b` overlap sheets of the sample run are unused | κ on both sets; a label both models give is the stronger label |
| Owner check | `clean_labels build` writes the open A/B disagreements, training and gold apart, as JSONL and a Markdown table (item, query, title, brand, color, bullets, label A, label B). The owner's decisions file ({"item", "label"}) wins over both labellers. No separate 100-label audit | The owner reads only the pairs the two models dispute |
| B5 run | Full scale like frozen B4 (`configs/teacher_full.yaml` plus the constraint head), from the base encoder, seed 13, λ₂ as B4, λ₁ in {0.3, 1.0}, one free Kaggle T4 session each. Selection on validation P-A nDCG@10 (unchanged). Scoring of challenge v1 is switched off by a config flag | B5 vs B4 changes one thing; the frozen slice is not read again |
| Evaluation | Validation only: B5 vs B4 nDCG@10 on P-A and the stored P-B pool, P-C Macro-F1; Head 2 accuracy and per-state F1 on the gold pairs, beside the rule evaluator on the same pairs | The rules are the baseline Head 2 must beat |

## Steps

1. Code (CPU, tested on fixtures): `constraints/clean_labels.py` with `sample` (training sample and gold sheets,
   hidden weak labels, hashed), `build` (merge labels into a hand-off file: one row per training-set pair, label or
   null; run record with `output_sha256`), `agreement` (counts and κ); a `train.score_challenge` flag (default true,
   so earlier configs are unchanged); a Head 2 evaluation on gold pairs; a Kaggle kernel for the B5 runs.
2. Labelling in batches by agent sessions, under the hashed guideline.
3. `build`, then fill `configs/teacher_b5.yaml` (labels hashes, λ₂, parent) and `--check` it.
4. Two Kaggle sessions (λ₁ 0.3 and 1.0); evaluation as above; evidence and DECISIONS row.

## Limits

- LLM labels with an owner audit, not human annotation; both labellers are LLMs and may share biases.
- Training pairs come only from queries the rule parser reads, so Head 2 sees few requirement types the rules miss.
- Gold is validation, not test. No test claim follows from it.
- One seed.

## Run log

### Phase A run (2026-12-26 UTC)

Code: `constraints/clean_labels.py` (`sample`, `gold`, `agreement`, `build`), `configs/clean_labels.yaml`. CPU, seed 13.

- Sample run `experiments/20261226-162301-constraints-clean-labels-sample-s13`. Training set: rules-v1
  (`20261226-064152`, SHA-256 `6c38691e…b8ba83d`). The plan's 2,248 violated counted constraint checks; the set
  holds 2,202 violated **pairs**. The sample keeps all 2,202, plus 1,252 satisfied and 500 unknown: **3,954** items
  (not 4,000), numbered 1 … 3,954 in shuffled order, in `train_a_000 … 015.jsonl` (250 per file). `train_b_000 … 003`
  (800 items) are unused since the owner's change. Key: `train_key.jsonl` (`041e5569…df63ed0d`).
- Screening list: 7,464 validation queries in a seeded order, without 30 blind-check, 150 held-out, the 108
  rules-v1-parsed v2-pool queries (re-derived, matches the v2 result) and 162 query texts of every frozen challenge
  version (v0 and v1); 7,169 remain, the first 600 in `screen.jsonl` (`c2520699…fb095d5e0`).
- Guideline SHA-256 `ef434723…f6338`; exclusion files hashed in the run record.
- Gold run `experiments/20261226-162859-constraints-clean-labels-gold-s13`: 120 screened ids
  (`data/processed/clean_labels/gold_ids.txt`, `b111b1d8…ccca39077`, screener `claude-opus-5-6`), top 10 of the
  stored B4 P-B list (`…064122…/per_query/P-B-validation-B4.jsonl`, `17d9d3f4…21874055`): **1,200** items, numbered
  100,001 … 101,200, in `gold_000 … 004.jsonl`; key `gold_key.jsonl` (`e9b3a55e…fc16c7c`).
- Rule coverage on gold is **0 of 120 queries**: every rule-parsed validation query is in an excluded set (blind
  check, held-out, v2 pool, challenge), so the rule baseline on gold is "all satisfied" by construction.


### B5 launch (2026-12-26 UTC)

- Labels: both models labelled every item (training κ 0.910, gold κ 0.744); the owner decided all 325
  disagreements; hand-off `clean-v1.jsonl` from run `20261226-170358` (SHA-256 `e9359c8e…`).
- Only 1,890 of the 3,954 labelled pairs are `small_version` train rows, the rows the full run trains on (as frozen
  B4 did). Keeping B4's training rows was preferred over more labels; Head 2 therefore learns from about 1,890 rows.
- Precision bf16, as frozen B4. The probe (`sr-b5-probe`, T4, 120 steps each, 2026-12-26 20:12–20:56 UTC; logs in
  `docs/evidence/b5-kaggle/probe/`) ran bf16 at 2.2 s/step and fp32 ran out of GPU memory at step 2 (batch 32,
  length 256, 14.5 GB). A first λ₁ 1.0 kernel pushed with fp32 before the probe ran was deleted while still queued.
  At 2.2 s/step a full run is about 11,748 steps, 7–8 h plus validation, inside the 12 h session limit.
- Kaggle datasets `sr-b5-code` (bundle of `main` `2477cae`) and `sr-b5-artifacts`; kernels `sr-b5-full-l1-10` and
  `sr-b5-full-l1-03` (bf16), pushed 2026-12-26 ~21:00 UTC.

### B5 result (2026-12-27 UTC)

- Both kernels completed in one session each (λ₁ 0.3: 10.3 h, λ₁ 1.0: 11.0 h; 2.35 s/step). λ₁ 0.3 selected on
  validation P-A nDCG@10 (0.8064 vs 0.8052). B5 equals B4 on validation P-A and P-C (CIs include 0).
- Head 2 on the gold pairs: accuracy 0.788 vs 0.717 (rules = all satisfied); no Unknown predicted. P-D on v1:
  false eligibility 3.3% vs 35.8%, but 649 of 827 gold-eligible candidates excluded. Full numbers:
  [B5 result](../evidence/s6-b5-result.md).

