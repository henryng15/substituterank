# SubstituteRank Agent Guidelines

This folder is still named `devseek`; the project is SubstituteRank (constraint-aware
product substitution on Amazon ESCI) since 2026-12-21. See `docs/DECISIONS.md`.
All documentation lives under `docs/`; BMAD planning output goes to `docs/bmad/`.
Keep the repository root for code, config and the short README only.

## Ask before guessing

When unsure about the next direction, a design or tooling choice, scope, or
whether a result passes, stop and ask the owner. List the options, recommend
one, and wait. Record the decision and its reason.

## Commits

- Commit only with the owner's approval; pushing needs separate approval.
- One purpose per commit: small, reviewable, safe to revert.
- Never commit failing builds or tests, secrets, `.env`, model weights, vector
  indexes, raw or processed datasets (ESCI, MAVE, TREC), or experiment-tracker
  stores. The human-reviewed challenge set in `data/challenge_sets/` is tracked.

## Commit messages

One line only, no body: `<type>(<scope>): <imperative summary>`. `(<scope>)` is
optional; add it only when it helps.

- Types: `feat` `fix` `docs` `test` `refactor` `perf` `build` `ci` `chore` `style`.
- English, lowercase, no trailing period, about 72 characters at most.
- Scopes: `data` `splits` `bm25` `retriever` `negatives` `reranker` `attributes`
  `constraints` `distill` `cascade` `eval` `bench` `api` `demo` `docs`.
- Breaking change: add `!` before the colon.
- Record the command, config, seed, and split of training or evaluation runs in
  the evidence docs, not in the commit message.

Example: `fix(splits): keep near-duplicate queries inside a single split`
