# Invalid freeze, kept as a negative result

This freeze (owner-approved, 2026-12-24 chat: "freeze margin-r02") copied the pipeline of P-F run
`20261224-023316-bench-pf-cascade-margin-r02-s13`. That replay, and every variant of
`20261224-053807-bench-pf-report-cascade-s13`, ran retrieval on B0 + **B2** (`b2-bge-small-ft-flatip`) at the
base fusion k of configs/retrieval.yaml, because `cascade_report.pf_config` inherited configs/pf.yaml's base
pipeline. The quality numbers of the same rows come from the sweep's B0 + **B3**, k = 10 pool (D-032). So the frozen
file (`cascade.frozen.invalid.yaml`, moved here from configs/cascade.frozen.yaml) does not describe the measured
system, and this record is also `git_dirty` (the output file was untracked when the record closed).

Fixed by `fix(cascade): replay p-f on the sweep's own retrieval pool` (pool_pipeline reads the RRF run's indexes
and rrf_k). The sweep, the P-F replay and the selection are rerun; a new freeze needs a new owner approval.
