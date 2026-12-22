# esci_tiny fixture

Hand-made, ESCI-shaped rows; no real ESCI data. Defined in story 1.1
(`docs/bmad/initiative-substituterank/tickets/epic-data-foundation-and-splits/tickets/story-s0-note-from-an-approved-hashed-esci-snapshot.md`).
Row 7 of `examples.csv` repeats row 6 exactly. In `products.csv` an empty cell is an
empty string and the literal `null` is a missing value. Tests write these CSVs to
parquet under the real ESCI file names in a temporary folder.
