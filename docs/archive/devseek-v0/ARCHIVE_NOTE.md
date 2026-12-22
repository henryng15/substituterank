# Archived · DevSeek v0 planning documents

**Archived December 21, 2026.** The owner replaced DevSeek (intent-based search over technical documents) with SubstituteRank (constraint-aware product substitution on Amazon ESCI). The reasons are in [DECISIONS.md](../../DECISIONS.md), entry D-001. Nothing in this folder was implemented or measured. Every DS-T claim stayed TARGET_ONLY.

These files are kept unchanged for reference. Their relative links were written for the project root, so links such as `../EVIDENCE_LOG.md` no longer resolve from this folder (now `devseek/docs/archive/devseek-v0/`). Use `../../../../EVIDENCE_LOG.md` instead.

| File | Content |
|---|---|
| [README.md](README.md) | DevSeek overview and reading order |
| [IDEAL_EXPECTATIONS.md](IDEAL_EXPECTATIONS.md) | Product expectations, scope and candidate claims DS-T1–DS-T4 |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Offline indexing and online search design |
| [BUILD_PLAN.md](BUILD_PLAN.md) | Milestones D0–D5 |
| [BENCHMARK_PLAN.md](BENCHMARK_PLAN.md) | Protocol, experiments and metric definitions |
| [CLAIMS.md](CLAIMS.md) | Evidence requirements for DS-T1–DS-T8 |
| [diagrams/](diagrams) | D2 source and rendered SVG |

Ideas carried into SubstituteRank: a BM25 baseline before neural models, a test split frozen before tuning, near-duplicate grouping before splitting, a model/index compatibility manifest, a reranker timeout fallback, and negative results kept on record.
