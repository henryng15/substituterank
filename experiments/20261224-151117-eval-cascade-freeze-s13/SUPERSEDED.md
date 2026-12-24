# Superseded freeze (record dirty from its own output)

This freeze of `student_only` (D-037, select run 20261224-151107) is correct in content but its run record says
`git_dirty: true`. The only change in the tree was `configs/cascade.frozen.yaml`, which the command itself wrote
before it read the git state. The freeze now reads the git state first; the file was moved here as
`cascade.frozen.superseded.yaml` and the freeze was rerun from the same select run with a clean record. Kept as a
record of the fix (the 2026-12-24 B2-pool freeze, 20261224-055039, was dirty the same way).
