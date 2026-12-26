# Model card

## bi_encoder-bge-small-en-v1.5-pretrained

- Role: bi_encoder
- Base checkpoint: BAAI/bge-small-en-v1.5 @ `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`
- Run ID: `20261222-065852-retrieval-b1-build-s13`
- Split manifest: `5e7a0c4ed778580ea839479c100a4178da53774a996cc1affe62d904cfe3f8a0`
- Evaluated protocols: P-A, P-B, P-D, P-E

### Limitations

- trained and evaluated on US ESCI only (D-004)
- does not enforce query constraints (negation, sizes, materials)
- single frozen opening (INV-3): one run per system, no seed variance on test
- single run: retrieval is deterministic for fixed artifacts, no seed variance

## bi_encoder-b2-bge-small-ft

- Role: bi_encoder
- Base checkpoint: BAAI/bge-small-en-v1.5 @ `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`
- Run ID: `20261222-074101-retrieval-b2-train-pilot-s13`
- Split manifest: `5e7a0c4ed778580ea839479c100a4178da53774a996cc1affe62d904cfe3f8a0`
- Evaluated protocols: P-A, P-B, P-D, P-E

### Limitations

- trained and evaluated on US ESCI only (D-004)
- does not enforce query constraints (negation, sizes, materials)
- single frozen opening (INV-3): one run per system, no seed variance on test

## bi_encoder-b2-expb-bge-small-ft

- Role: bi_encoder
- Base checkpoint: BAAI/bge-small-en-v1.5 @ `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`
- Run ID: `20261222-084920-retrieval-expb-train-pilot-s13`
- Split manifest: `5e7a0c4ed778580ea839479c100a4178da53774a996cc1affe62d904cfe3f8a0`
- Evaluated protocols: P-A, P-B, P-D, P-E

### Limitations

- trained and evaluated on US ESCI only (D-004)
- does not enforce query constraints (negation, sizes, materials)
- single frozen opening (INV-3): one run per system, no seed variance on test

## bi_encoder-b3-expc-r3-bge-small-ft

- Role: bi_encoder
- Base checkpoint: BAAI/bge-small-en-v1.5 @ `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`
- Run ID: `20261222-160803-retrieval-expc-train-pilot-r3-s13`
- Split manifest: `5e7a0c4ed778580ea839479c100a4178da53774a996cc1affe62d904cfe3f8a0`
- Evaluated protocols: P-A, P-B, P-C, P-D, P-E

### Limitations

- trained and evaluated on US ESCI only (D-004)
- does not enforce query constraints (negation, sizes, materials)
- single frozen opening (INV-3): one run per system, no seed variance on test
- Amazon Task 2 0.23 / 0.62 and Task 3 0.44 / 0.76 are Amazon reference, not comparable split (BENCHMARK_PLAN §7)

## teacher-b4-deberta-v3-base-full

- Role: teacher
- Base checkpoint: microsoft/deberta-v3-base @ `8ccc9b6f36199bec6961081d44eb72fb3f7353f3`
- Run ID: `20261222-151619-reranker-teacher-esci-rank-full-full-s13`
- Split manifest: `5e7a0c4ed778580ea839479c100a4178da53774a996cc1affe62d904cfe3f8a0`
- Evaluated protocols: P-A, P-B, P-C, P-D, P-E

### Limitations

- trained and evaluated on US ESCI only (D-004)
- does not enforce query constraints (negation, sizes, materials)
- single frozen opening (INV-3): one run per system, no seed variance on test
- Amazon Task 2 0.23 / 0.62 and Task 3 0.44 / 0.76 are Amazon reference, not comparable split (BENCHMARK_PLAN §7)

## student_ce-b7-minilm-l12-esci

- Role: student_ce
- Base checkpoint: cross-encoder/ms-marco-MiniLM-L-12-v2 @ `7b0235231ca2674cb8ca8f022859a6eba2b1c968`
- Run ID: `20261223-163816-distill-student-ce-pilot-s13`
- Split manifest: `5e7a0c4ed778580ea839479c100a4178da53774a996cc1affe62d904cfe3f8a0`
- Evaluated protocols: P-A, P-B, P-C, P-D, P-E

### Limitations

- trained and evaluated on US ESCI only (D-004)
- does not enforce query constraints (negation, sizes, materials)
- single frozen opening (INV-3): one run per system, no seed variance on test
- Amazon Task 2 0.23 / 0.62 and Task 3 0.44 / 0.76 are Amazon reference, not comparable split (BENCHMARK_PLAN §7)
