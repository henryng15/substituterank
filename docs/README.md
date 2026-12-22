# SubstituteRank · Documentation

Every document lives under `docs/` (D-009). The repository root is reserved for code and configuration entry points, so the docs tree can grow without cluttering a deployable project.

```
docs/
├── README.md                 ← this index
├── ARCHITECTURE.md           ← system and software architecture (target design)
├── RESEARCH_FOUNDATION.md    ← datasets, papers, published baselines, corrections to the brief
├── DECISIONS.md              ← recorded decisions D-xxx and open owner questions O-xx
├── CLAIMS.md        ← TARGET_ONLY claims SR-T1…SR-T6 and the evidence each needs
├── plans/
│   ├── IDEAL_EXPECTATIONS.md ← product, scope tiers, skills, completion tracker
│   ├── TRAINING_PLAN.md      ← Stages 0–6 with losses and hyperparameters
│   ├── BENCHMARK_PLAN.md     ← protocols P-A…P-F, baselines B0–B8, metrics, statistics
│   ├── TEST_PLAN.md          ← index of all 653 planned test cases by epic, story and marker (generated from BMAD stories)
│   └── BUILD_PLAN.md         ← milestones S0–S7, compute plan, timeline
├── diagrams/                 ← D2 sources and rendered SVGs
├── bmad/                     ← BMAD Method output (core.output_folder)
│   └── initiative-substituterank/
│       ├── initiative-substituterank.md   ← initiative spec (Sofia)
│       ├── prd-substituterank/            ← initiative PRD (John)
│       ├── arch-spine-substituterank/     ← architecture spine (Winston)
│       └── tickets/                       ← epics → stories with acceptance tests
└── archive/devseek-v0/       ← superseded DevSeek plan, kept unchanged
```

Later additions follow the same rule: run reports go to `docs/reports/`, model and data cards to `docs/cards/`, and environment snapshots to `docs/environment/`. Raw run outputs stay in `experiments/` and `benchmarks/`; they are not documentation.
