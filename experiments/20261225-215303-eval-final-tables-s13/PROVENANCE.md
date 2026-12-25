# Provenance of this tables run

- **Why:** the report code gained row anchors and fuller evidence-proposal rows after
  `20261225-191947-eval-final-tables-s13` was written. That run folder is kept unchanged.
- **Code:** git commit `43fa700` plus [code.patch](code.patch) (sha256 `35ca290bda18d208513bd258ad805aca8bc4ada215e1654e747e3618a19029b9`).
  `run.json` records `git_dirty: true` for this reason.
- **Inputs:** the files of opening `20261225-191229-eval-final-opening-s13` and the validation runs named in
  `configs/final.yaml`. No model was loaded, no split was read, and `experiments/frozen-openings.jsonl` did not change.
- **Compared with `191947`:** the same 130 numbers with the same values. `final-tables.md` differs only by the
  `<a id>` anchors (also inside the text fields of `metrics.json`). The evidence proposal adds `evaluated_in`,
  `hardware_role` and `raw_log_paths`, and one absolute raw path is now relative.
