# SubstituteRank · Constraint-aware neural product substitution

**P1 · Applied AI/ML · Plan finished with recorded limits (December 27, 2026).** Code for every epic is built and tested on fixtures. The frozen test splits were opened once on December 25, 2026. That run covered 8 systems (B0–B4, ExpB, B7, B8) on free Kaggle sessions. The final tables, with every number linked to its run record, are summarized in [s6-final-results.md](docs/evidence/s6-final-results.md). After the opening, B-A0 and B5 (B4 plus a constraint head trained on cleaned labels) were run on validation; B5 matches B4 on ranking, beats the rules on constraint states, but over-excludes on the challenge set, so OKR-5 is not met ([B5 result](docs/evidence/s6-b5-result.md)). B6 and B6-rules stay unfrozen. Two validation checks of the rule constraint layer ([first](docs/evidence/s6-b6-rules-heldout-result.md), [second](docs/evidence/s6-b6-rules-v2-result.md)) did not show fewer violations. The project is not complete: see the [completion audit](docs/evidence/s6-completion-audit.md), the [technical report](docs/reports/technical-report.md), the [model card](docs/cards/model-card.md) and the [data card](docs/cards/data-card.md). See [DECISIONS.md](docs/DECISIONS.md) for the decisions still open. SubstituteRank replaces DevSeek as the flagship for the. The DevSeek plan is kept in [archive/devseek-v0/](docs/archive/devseek-v0/ARCHIVE_NOTE.md). The folder and repository are still named `devseek` until the owner decides on a rename ([DECISIONS.md](docs/DECISIONS.md), O-01).

A shopper wants a product that is out of stock, too expensive or discontinued. SubstituteRank finds products that can take its place **without dropping the requirements the shopper stated**. Take the query *"USB-C cable, at least 100W, 2 meters, braided"*. A 100W, 2 m braided cable from another brand is a suitable substitute. A 65W, 2 m cable reads almost the same but violates the power requirement. A 100W USB-C wall charger is related, but it is a complement and cannot replace a cable.

> **Research question.** Can a specialized neural ranking model identify functionally substitutable products while respecting complex user constraints, and outperform general-purpose retrieval models under a strict inference latency budget?

**Official scope:** *Constraint-Aware Neural Product Substitution with Knowledge Distillation and Adaptive Reranking.* The system has to handle semantic understanding, product substitutability, constraint satisfaction and efficient inference at the same time. It is a product-discovery and substitution utility. It is not a chatbot, a price-comparison site or a retrieval-augmented generation (RAG) app, and no generative LLM sits in the online path.

## Three research contributions

1. **Constraint-aware hard-negative learning.** Teach the retriever the difference between *semantically similar* and *functionally suitable*. Example: a 65W cable shown for a "100W" query is a hard negative.
2. **Multi-task neural ranking.** One cross-encoder learns ESCI relevance, constraint status and ranking together. Each head has to earn its place in an ablation.
3. **Latency-aware distillation and adaptive reranking.** Small student models keep most of the teacher's ranking quality, and an uncertainty-based cascade calls the teacher only when needed.

## Reading order

| Document | Answers | Source brief sections |
|---|---|---|
| 1. [Product expectations](docs/plans/IDEAL_EXPECTATIONS.md) | What the product does, its scope, the skills it shows and when the project counts as done | Parts I, IX, X and final position |
| 2. [Research foundation](docs/RESEARCH_FOUNDATION.md) | Datasets, published baselines, the cited papers, and which claims in the brief were corrected | Part II, §16, references |
| 3. [Architecture](docs/ARCHITECTURE.md) | The pipeline end to end, the data contracts, failure paths, the codebase layout and the tech stack | Parts III, VIII |
| 4. [Training plan](docs/plans/TRAINING_PLAN.md) | Stages 0–6: data, domain-adaptive pretraining, bi-encoder, hard negatives, cross-encoder, attributes and constraints, distillation; plus hyperparameters | Part IV, §18 |
| 5. [Benchmark plan](docs/plans/BENCHMARK_PLAN.md) | Protocols, baselines B0–B8, metrics, statistics, quality–latency trade-off, adaptive reranking, success criteria | Parts V, VI |
| 6. [Build plan](docs/plans/BUILD_PLAN.md) | Milestones S0–S7 with dependencies, acceptance tests and exit gates; compute plan; timeline | Part VII |
| 7. [Decisions](docs/DECISIONS.md) | Decisions already recorded, plus open questions for the owner with a recommendation for each | — |

[Architecture diagram (SVG)](docs/diagrams/architecture.svg) · [Editable D2 source](docs/diagrams/architecture.d2)

All documentation lives under [docs/](docs/README.md). BMAD Method planning artifacts (initiative PRD, architecture spine, epics, stories with acceptance tests) are in [docs/bmad/](docs/bmad/initiative-substituterank/).

## Quick start

The API runs on the local CPU machine. `configs/serving.yaml` serves B8, the frozen final system (a MiniLM student reranking a BM25 + fine-tuned BGE pool). On the development machine it took about 140 s to load, peaked at about 15 GB of RAM, and answered a warm query in 1.4–1.9 s. It does not enforce query constraints: for example, "without" is not handled. The frozen artifacts are git-ignored, so a clean clone needs them first.

1. Install the locked environment:

   ```bash
   uv sync
   ```

2. Copy the frozen artifacts that `configs/serving.yaml` names into `data/processed/`, `indexes/` and `models/`, then check them. The check names each missing path and the command that builds it:

   ```bash
   uv run python -m substituterank.evaluation.demo_gate check --serving configs/serving.yaml
   ```

3. Start the API (it binds to 127.0.0.1), then search from a second terminal:

   ```bash
   uv run python -m api.app --config configs/serving.yaml --host 127.0.0.1 --port 8000
   curl -s http://127.0.0.1:8000/health
   curl -s -X POST http://127.0.0.1:8000/search -H 'Content-Type: application/json' -d '{"query": "USB-C cable at least 100W 2m braided"}'
   ```

Public deployment needs separate authorization from the owner.

## Demo gate (S6)

The owner runs it from a fresh clone after the quick-start, with the S6 report spec `configs/report.yaml` ([BUILD_PLAN.md §4](docs/plans/BUILD_PLAN.md)). The demo script calls only the local `/search` and `/health` endpoints, and every step first checks that `/health` serves the report's frozen artifact IDs.

Status (2026-12-27): a fresh clone passes the quick-start (transcript in [docs/environment/](docs/environment/s6-clean-clone-transcript.txt)). Step 4 passes and step 5 reproduces its row (B0 · P-A · nDCG@10, equal within 1e-06). For steps 2 and 3, serve `configs/serving_constraints.yaml` (frozen B8 plus the rule constraint states, attribute rows read per request, 12.4 GB): step 3 shows Unknown states; step 2 parses "without ring" but the ring-holder case shows Unknown, because the product rules extract no ring feature. Step 1 was not run: the three APIs together need more than 19.5 GB of RAM.

```bash
uv run python -m api.app --config configs/serving_b0.yaml --port 8001   # column B0, own terminal
uv run python -m api.app --config configs/serving_b1.yaml --port 8002   # column B1, own terminal
uv run python -m substituterank.evaluation.demo_gate step 1 --spec configs/report.yaml
uv run python -m substituterank.evaluation.demo_gate step 2 --spec configs/report.yaml
uv run python -m substituterank.evaluation.demo_gate step 3 --spec configs/report.yaml
# restart the port-8000 API with configs/serving_timeout.yaml (1 ms rerank deadline), then:
uv run python -m substituterank.evaluation.demo_gate step 4 --spec configs/report.yaml
uv run python -m substituterank.evaluation.demo_gate step 5 --spec configs/report.yaml --row "B0 · P-A · nDCG@10"
```

## Why this replaces DevSeek

| Question | DevSeek (archived) | SubstituteRank |
|---|---|---|
| Labels | No large in-domain labelled set. CQADupStack was a candidate, with sparse duplicate labels. | 2.62M human ESCI judgments with four graded classes, Apache-2.0 |
| Models trained | One bi-encoder; reranker fine-tuning optional | Bi-encoder, multi-task cross-encoder teacher, attribute extractor, distilled students, cascade router |
| Public reference points | None directly comparable | Amazon baselines (nDCG 0.83; Macro-F1 0.23/0.44) and the KDD Cup 2022 Task 1 winner (nDCG 0.9043) |
| Research angle beyond reproduction | Relevance by intent | Constraint satisfaction (numbers, units, negation, compatibility) and a self-built challenge set |
| Roles it fits | Search / IR | Search, ranking, recommendations, NLP, applied ML |

Weak spots, recorded so they are planned for rather than ignored: much heavier compute, no price or stock fields in ESCI, labels only for the 20–40 products judged per query, and a scope that is too large for a fixed 6–8 week window. [RESEARCH_FOUNDATION.md](docs/RESEARCH_FOUNDATION.md) §8 and [BUILD_PLAN.md](docs/plans/BUILD_PLAN.md) cover each one.

## Boundaries

- **Independent of TensorServe.** No shared code, data, models or gates (owner decision, December 4, 2026). Quantization and ONNX here are model-selection experiments, not serving infrastructure. Kubernetes, Kafka and microservices are out of scope.
- **Evidence labels** follow the [workspace evidence register](../EVIDENCE_LOG.md): TARGET_ONLY, IMPLEMENTED_UNVERIFIED, MEASURED, VERIFIED, DEFERRED. Every figure in these documents is either a verified fact about a public source (with a link) or TARGET_ONLY.
- Downloads, training runs, paid compute, commits and pushes each need the owner's go-ahead.

[overview](../OVERVIEW.md) · [Build roadmap](../ROADMAP.md) · [Evidence register](../EVIDENCE_LOG.md)
