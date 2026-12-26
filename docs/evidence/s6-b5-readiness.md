# B5 / B6 readiness (2026-12-26 UTC): not run

**Decision: B5 and B6 stay deferred.** The weak labels the constraint head would learn from are not reliable enough,
and changing how they are made is a research decision for the owner. No GPU was used.

## Weak labels

`constraints.training_set` now runs (CPU, 5 s, 0.7 GB; run `20261226-064152-constraints-constraint-training-set-s13`,
store `rules-v1`): 32,743 pairs from 1,741 `train` queries, 319 counterfactual rows. Weak states: 9,078 satisfied
(28%), 2,248 violated (7%), 22,317 unknown (68%).

A separate LLM session that had not read the rule code labelled 40 random pairs of each weak state
([pairs](s6-b5-weak-label-check.jsonl), SHA-256 `fffe99db1df6efe34411fb6e7b7915c117dc44d260584c27282edc6c95107bb8`):

| Weak label | LLM: satisfied | LLM: violated | LLM: unknown |
|---|---|---|---|
| satisfied | 25 | **12** | 3 |
| violated | 2 | 35 | 3 |
| unknown | 17 | 18 | 5 |

One LLM labeller, title, brand, color and first bullet only, no owner review. The LLM is not ground truth, but 30% of
`satisfied` labels contradicting it is too high to train on without checking.

## What is still missing

| Item | State |
|---|---|
| Constraint training set | Built as above; label quality is the blocker |
| `configs/teacher_b5.yaml` | λ₂, parent run id and the label hashes are empty placeholders |
| Full-scale B5 plan and job | Only the pilot plan exists |
| Kaggle port of the job | Missing; the job file targets a RunPod pod |
| Model for choosing λ₁ | The pilot plan also scores challenge v1, a slice already read at the S6 opening. Choose on validation only |
| Extraction annotations | Missing, so span F1 is unmeasured |

## Resources (if the owner decides to go ahead)

- Kaggle quota checked with `kaggle quota`: 30.00 GPU h free, resets 2027-01-02. Cost USD 0.
- Time: the pilot is 16,700 steps, about 2 h at the 0.426 s/step measured on an RTX 4000 Ada. Speed on a Kaggle T4 is
  unmeasured. A full run is about 2.6 h on the same assumption as the [plan](../plans/CONSTRAINT_EVALUATION_PLAN.md).
- Memory: B4 scored (inference only) on Kaggle T4 sessions for the opening; B5 adds one small head. Training memory on T4 is unmeasured.
- Checkpoints: the trainer saves and resumes checkpoints; a Kaggle session keeps `/kaggle/working` when it ends, so a
  multi-session run would have to upload the checkpoint folder as a dataset. Not tested.

## Options

1. **Recommended:** first improve the labels (LLM-labelled training pairs, or keep only `violated` weak labels plus
   LLM-checked `satisfied` ones), with an owner-checked sample to measure them.
2. Train on the rule labels as they are and report it as a weak-label experiment.
3. Stop the constraint head and report the constraint layer as a negative result.
