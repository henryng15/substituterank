"""B6-rules (B4 + rules) and B6 (B5 + rules) against B4: validation Suitable@10, filter vs demote, and the S3 and S4
exit P-D readings (E05 story 2: E05-REQ-38, REQ-51 … REQ-53, REQ-55 … REQ-59; story 5: REQ-84 … REQ-86; AD-2,
AD-20, INV-2, INV-3, INV-12, INV-14, INV-22).

Usage (each run needs the owner's approval, INV-24):
  python -m substituterank.evaluation.b6_report run --config configs/b6_rules.yaml --split validation --policy filter
  python -m substituterank.evaluation.b6_report run --config configs/b6_rules.yaml --split validation --policy demote
  python -m substituterank.evaluation.b6_report run --config configs/b6_rules.yaml --split challenge --policy filter
  python -m substituterank.evaluation.b6_report run --config configs/b6_rules.yaml --split challenge --policy demote
  python -m substituterank.evaluation.b6_report report --config configs/b6_rules.yaml
  python -m substituterank.evaluation.b6_report run --config configs/b6.yaml --split validation
  python -m substituterank.evaluation.b6_report run --config configs/b6.yaml --split challenge
  python -m substituterank.evaluation.b6_report report --config configs/b6.yaml

Every list comes from `SearchPipeline.rank_pool` (the B4 rerank, `verify` and `rank_and_explain` code that serves).
`run --split validation` (CPU, no model) replays the stored B4 P-B top 100 of the E04 `pool` run with its stored
teacher scores, as B4 and as B6-rules; B4's Suitable@10 reads the rule evaluator's states as the judge (the only
states validation has, SC-E05-1). `run --split challenge` refuses until the CT-04 `challenge` pointer names a
frozen version; the B4 teacher scores each item's candidates. B4 makes no eligibility call: every result it shows
counts as shown-eligible and it reports no Unknown. `report` builds the Suitable@10 rows, the policy rows, the
P-D table per system and constraint type with counter-metrics and provenance, and records any shortfall.

The config's `system` names the constrained system (default B6-rules). B6 replays its own stored pool (the E04
`pool` run of the frozen B5, `b6_pool_run`) and scores the challenge candidates with the B5 teacher (`b6_teacher`);
its query extractor is story 4's selection (`extractor_compare_run`), the rules its fallback. Every run stores the
paired-bootstrap delta against B4 (validation Suitable@10 over queries; P-D violation rate and false eligibility
over items, pooled as the table pools them). With B5's Head 2, B6's challenge lines also carry the pair-level
`neural_constraint_probs` (D-027); `state` and the order stay the evaluator's (INV-12), and the report's
evaluator + Head 2 row stays `pending` until the owner picks the combination rule (E04-REQ-63).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from substituterank.common.config import load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.constraints.challenge import store_rows
from substituterank.constraints.freeze import check_freeze, check_pointer, load_frozen
from substituterank.constraints.product_rules import EXTRACTOR_VERSION
from substituterank.constraints.query_rules import extract_query_rules
from substituterank.constraints.stage import POLICIES, ConstraintStage, select_extractor
from substituterank.evaluation.bootstrap import paired_bootstrap, paired_ratio_bootstrap
from substituterank.evaluation.constraint_metrics import CONSTRAINT_TYPES, constraint_metrics
from substituterank.evaluation.eval_data import data_dirs, load_eval_data
from substituterank.evaluation.guard import load_split_ids
from substituterank.evaluation.protocols import (
    judged_lists,
    pd_results,
    per_query_path,
    read_per_query,
    write_per_query,
)
from substituterank.evaluation.ranking import evaluate_ranking
from substituterank.evaluation.report import ReportError, build_report
from substituterank.evaluation.run_baselines import JUDGED_VERSION
from substituterank.inference.pipeline import SearchPipeline, SearchRequest

SYSTEMS = ("B4", "B6-rules")      # story 2; `systems(cfg)` gives ("B4", "B6") for story 5
PIPELINE_SYSTEM = {"B6": "B6-rules"}  # B6 runs the B6-rules path with the B5 teacher loaded in `rerank_teacher`
P_D = ("violation_rate", "false_eligibility_rate", "unknown_detection_rate")
CALLER = "b6-report"  # not the evaluator: a frozen test split raises FrozenSplitError before any read (INV-3)
COUNTER = ["ndcg@10", "suitable@10", "unknown_detection_rate"]  # E05-REQ-55, beside each false eligibility
PROVENANCE = ["protocol", "split_manifest_sha256", "challenge_freeze_sha256", "command", "config_sha256", "seed",
              "hardware", "per_query_path"]  # E05-REQ-56
VALIDATION_PROVENANCE = [f for f in PROVENANCE if f != "challenge_freeze_sha256"]
QUESTION = {"B6-rules": "Does B6-rules (B4 + rules) lower violations against B4 on the frozen challenge slice?",
            "B6": "Does B6 (B5 + rules) lower violations and false eligibility against B4 on the frozen S4 challenge "
                  "version (S4 exit)?"}
LIMITATIONS_B6 = [("B6 - B4 changes the teacher (B5 for B4) and adds the constraint stages at once; E04's B5 report "
                   "and the B6-rules reading hold the single-change comparisons"),
                  "one seed; the paired-bootstrap CIs cover query (validation) or item (P-D) sampling only"]
NO_GOLD = "SC-E05-1: validation has no gold states; false eligibility is read on the challenge slice"
HEAD2_PENDING = ("D-027 / E04-REQ-63: the owner has not chosen how the evaluator and Head 2 combine without changing "
                 "state; Head 2 output is attached as neural_constraint_probs only")
# P-D rates as (numerator, denominator) per shown top-K result; the deltas pool them per item, as the table does
RATIOS = {"violation_rate": (lambda r: "violated" in r["gold_states"], lambda r: True),
          "false_eligibility_rate": (lambda r: r["eligible"] and "violated" in r["gold_states"],
                                     lambda r: r["eligible"])}


def systems(cfg: dict[str, Any]) -> tuple[str, str]:
    return "B4", cfg.get("system", "B6-rules")


class StoredScores:
    """A `rerank_teacher` stand-in returning the stored B4 teacher scores: the replay needs no model."""

    def __init__(self, artifact_id: str, scores: dict[tuple[str, tuple[str, str]], float]):
        self.artifact_id, self.scores = artifact_id, scores

    def __call__(self, query: str, keys: list[tuple[str, str]]) -> dict[tuple[str, str], float]:
        return {k: self.scores[(query, k)] for k in keys}


# --- per-query lines through the pipeline --------------------------------------------------------------------

def _item(r: Any) -> dict[str, Any]:
    """A CT-12 entry. The metric library orders by `score`, so `score` is the served order (1 / rank) and the
    pipeline's score (teacher head, fused tail) is kept as `rerank_score`."""
    out = {"product_id": r.product_id, "product_locale": r.product_locale, "score": 1.0 / r.rank,
           "rerank_score": r.score, "rank": r.rank}
    if r.constraints is not None:
        out.update(constraint_states=r.constraints, eligible=r.eligible, soft_score_adjustment=r.soft_score_adjustment)
    return out


def run_lines(pipeline: SearchPipeline, system: str, queries: dict[str, str],
              pools: dict[str, list[tuple[tuple[str, str], float]]], *, protocol: str, policy: str,
              rerank_k: dict[str, int], head2: Any = None) -> list[dict[str, Any]]:
    """One CT-12 line per query from `pipeline.rank_pool`; B6-rules and B6 lines carry CT-08 states (E05-REQ-57).
    `head2(query, keys)` (B5's `constraint_probs`) adds `neural_constraint_probs` to every candidate through E04's
    `with_head2` boundary; nothing else changes (INV-12)."""
    lines = []
    for q, pool in pools.items():
        request = SearchRequest(query=queries[q], system=PIPELINE_SYSTEM.get(system, system), top_k=max(len(pool), 1),
                                rerank_k=max(rerank_k.get(q) or len(pool), 1), violation_policy=policy)
        r = pipeline.rank_pool(request, pool)
        ranked, excluded = [_item(x) for x in r.results], [_item(x) for x in r.excluded]
        if head2 is not None:
            from substituterank.models.multitask_ranker import with_head2  # torch only with Head 2

            both = with_head2(ranked + excluded, lambda: head2(queries[q], [key for key, _ in pool]))  # noqa: B023
            ranked, excluded = both[:len(ranked)], both[len(ranked):]
        line = {"query_id": q, "system_id": system, "protocol": protocol, "ranked": ranked, "degraded": r.degraded}
        if r.parsed is not None:
            line.update(violation_policy=policy, parse_status=r.parsed["parse_status"], excluded=excluded)
        lines.append(line)
    return lines


def check_states(lines: list[dict[str, Any]]) -> None:
    """E05-REQ-57: every ranked product of a constrained system carries `constraint_states` and `eligible`."""
    for ln in lines:
        for it in ln["ranked"]:
            missing = [f for f in ("constraint_states", "eligible") if it.get(f) is None]
            if missing:
                raise ReportError(f"{ln['system_id']} query {ln['query_id']}: product {it['product_id']} lacks "
                                  f"{', '.join(missing)} (E05-REQ-57)")


def failure_rate(lines: list[dict[str, Any]]) -> float | None:
    """E05-REQ-59: share of queries whose rule extraction failed (FP-3)."""
    return sum(ln.get("parse_status") == "failed" for ln in lines) / len(lines) if lines else None


def judge(stage: ConstraintStage, queries: dict[str, str], lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """B4 lines with the rule evaluator's states as the Suitable@10 judge; the order is untouched (no `eligible`)."""
    out = []
    for ln in lines:
        checked = stage.verify(stage.extract(queries[ln["query_id"]]), ln["ranked"])
        out.append({**ln, "ranked": [{**{k: v for k, v in it.items() if k not in ("constraints", "eligible",
                                                                                  "soft_score_adjustment")},
                                       "constraint_states": it["constraints"]} for it in checked]})
    return out


def pd_system(items: list[dict[str, Any]], lines: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """`pd_results` input: shown candidates by item with rank, eligibility and the states matched to each gold
    constraint by attribute and operator (None: the system has no such constraint)."""
    out: dict[str, dict[str, Any]] = {}
    by_id = {ln["query_id"]: ln for ln in lines}
    for item in items:
        gold = item["candidates"][0]["gold_states"]
        shown = {}
        for it in by_id[item["item_id"]]["ranked"]:
            checks = it.get("constraint_states")
            states = [next((c["state"] for c in checks or [] if c["attribute"] == g["attribute"]
                            and c["operator"] == g["operator"]), None) for g in gold]
            shown[it["product_id"]] = {"rank": it["rank"], "states": states, "eligible": it.get("eligible", True)}
        out[item["item_id"]] = shown
    return out


# --- run: one split, one policy ------------------------------------------------------------------------------

def stage_options(cfg: dict[str, Any]) -> dict[str, Any]:
    """B6's query extractor: story 4's selection on the compare run's validation query span F1, the rules as its
    fallback (E05-REQ-79, REQ-80). B6-rules uses the rules (no options)."""
    if systems(cfg)[1] != "B6":
        return {}
    if not cfg.get("extractor_compare_run"):
        raise ValueError("extractor_compare_run is not set: name the `constraints.extraction_eval compare` run whose "
                         "validation span F1 selects B6's query extractor (E05-REQ-79)")
    compare = _load(cfg["extractor_compare_run"])

    def load_neural():
        from substituterank.constraints.neural_extractor import NeuralExtractor  # torch only for neural

        return NeuralExtractor.load(Path(compare["record"]["model_dir"]))

    extractor, selection = select_extractor(compare["metrics"]["validation_micro_f1"]["query"], load_neural)
    return {"extractor": extractor, "fallback": extract_query_rules,
            "selection": {**selection, "compare_run_id": compare["record"]["run_id"]}}


def _stage(cfg: dict[str, Any], pids: list[str], policy: str, opts: dict[str, Any]) -> ConstraintStage:
    return ConstraintStage(store_rows(Path(cfg["attribute_store"]), pids), policy=policy,
                           soft_weight=cfg["soft_weight"],
                           unknown_policy=cfg.get("unknown_policy", "below_satisfied"), **opts)


def validation_inputs(cfg: dict[str, Any], ledger: Path, split: str = "validation"):
    """Eval data and {system: (pool run record, stored P-B lines)}: B4 and B6-rules replay `b4_pool_run`; B6 replays
    `b6_pool_run` (the frozen B5's E04 `pool` run) over the same RRF candidates."""
    if split != "validation":
        load_split_ids(data_dirs(cfg)[1], split, caller=CALLER, ledger=ledger)  # frozen: FrozenSplitError (INV-3)
        raise ValueError(f"B6 reads validation and the challenge slice only, not {split} (INV-2)")
    sid = systems(cfg)[1]
    keys = {"B4": "b4_pool_run", **({sid: "b6_pool_run"} if sid == "B6" else {})}
    for key in keys.values():
        if not cfg.get(key):
            raise ValueError(f"{key} is not set: name the E04 `teacher_report pool` run whose P-B file is replayed")
    data = load_eval_data(cfg, split, ledger, caller=CALLER)
    pools = {}
    for s, key in keys.items():
        run = Path(cfg[key])
        record = json.loads((run / "run.json").read_text())
        if record["split_manifest_sha256"] != data.split_manifest_sha256:
            raise ValueError(f"pool run {run.name} used another split manifest")
        pools[s] = (record, read_per_query(per_query_path(run, "P-B", "validation")))
    pools.setdefault(sid, pools["B4"])
    (r4, b4), (r6, b6) = pools["B4"], pools[sid]
    if r4.get("rrf_run_id") != r6.get("rrf_run_id") or {ln["query_id"] for ln in b4} != {ln["query_id"] for ln in b6}:
        raise ValueError(f"pool runs {r4['run_id']} and {r6['run_id']} do not rerank the same RRF run and queries")
    return data, pools


def _pool(ln: dict[str, Any]) -> list[tuple[tuple[str, str], float]]:
    return [((it.get("product_locale", "us"), it["product_id"]), it.get("rerank_score", it["score"]))  # stored B4
            for it in ln["ranked"]]                                                       # lines: score is 1 / rank


def _replay(cfg: dict[str, Any], pools: dict[str, tuple[dict, list]], queries: dict[str, str], policy: str,
            opts: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """B4 (judged by the constrained system's stage) and the constrained system's lines, each from its own stored
    pool with its stored teacher scores, `rows_chunk` queries per store read."""
    out: dict[str, list[dict[str, Any]]] = {s: [] for s in pools}
    stored = {s: {ln["query_id"]: ln for ln in lines} for s, (_, lines) in pools.items()}
    qids, chunk = [ln["query_id"] for ln in pools["B4"][1]], int(cfg.get("rows_chunk", 1000))
    for i in range(0, len(qids), chunk):
        part = qids[i:i + chunk]
        pids = sorted({it["product_id"] for s in pools for q in part for it in stored[s][q]["ranked"]})
        stage = _stage(cfg, pids, policy, opts)
        for s, (record, _) in pools.items():
            lines = [stored[s][q] for q in part]
            pool = {ln["query_id"]: _pool(ln) for ln in lines}
            rerank_k = {ln["query_id"]: int(ln.get("rerank_k") or record.get("rerank_k") or len(ln["ranked"]))
                        for ln in lines}
            scores = {(queries[q], key): sc for q, items in pool.items() for key, sc in items[:rerank_k[q]]}
            pipe = SearchPipeline(teacher=StoredScores(record.get("model_artifact_id") or "b4", scores),
                                  constraints=stage)
            plain = run_lines(pipe, "B4", queries, pool, protocol="P-B", policy=policy, rerank_k=rerank_k)
            for ln, kept in zip(plain, lines):  # AD-2: the pipeline replay reproduces the stored teacher order
                if [it["product_id"] for it in ln["ranked"]] != [it["product_id"] for it in kept["ranked"]]:
                    raise ValueError(f"query {ln['query_id']}: the {s} pool replay differs from the stored order")
            got = judge(stage, queries, plain) if s == "B4" else run_lines(pipe, s, queries, pool, protocol="P-B",
                                                                         policy=policy, rerank_k=rerank_k)
            for ln, kept in zip(got, lines):  # FP-7 lines stay failed (kept in n_queries, scored 0)
                ln.update({"failed": True} if kept.get("failed") else {})
            out[s] += got
    return out


def challenge_inputs(cfg: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any], Path]:
    _, manifest_path = data_dirs(cfg)
    path = check_pointer(manifest_path)
    if path is None:
        raise ValueError("the challenge set is not frozen yet: the owner reviews the review sheet, approves "
                         "docs/CHALLENGE_GUIDELINES.md and runs `constraints.freeze freeze --version v0` (E05-REQ-44)")
    items, manifest = load_frozen(path)
    return items, manifest, path


def load_scorer(cfg: dict[str, Any], product_ids: set[str], device: str | None, section: str = "teacher"):
    """The teacher of `cfg[section]` (B4: `teacher`, B5: `b6_teacher`) after the AD-9 manifest check, with the
    texts of the given products only."""
    from transformers import AutoTokenizer

    from substituterank.evaluation.teacher_report import catalog_version, load_teacher_manifest
    from substituterank.models.cross_encoder import product_texts, resolve_device
    from substituterank.models.multitask_ranker import MultiTaskRanker, TeacherScorer

    if not (cfg.get(section) or {}).get("artifact_dir"):
        raise ValueError(f"{section}.artifact_dir is not set: name the frozen teacher artifact")
    art, manifest = load_teacher_manifest({**cfg, "teacher": cfg[section]})
    texts = product_texts(data_dirs(cfg)[0], catalog_version(cfg), list(manifest["serialization_fields"]), product_ids)
    return TeacherScorer(MultiTaskRanker.load(art), AutoTokenizer.from_pretrained(str(art)), texts, manifest,
                         batch_size=int(cfg["compute"]["eval_batch_size"]),
                         device=resolve_device(device or cfg["compute"]["device"]))


def head2_meta(scorer: Any) -> dict[str, Any]:
    """Whether the B5 artifact holds Head 2 (its manifest `heads`, E04-REQ-50)."""
    heads = list((getattr(scorer, "manifest", None) or {}).get("heads") or [])
    return {"present": "constraint" in heads, "artifact_id": getattr(scorer, "artifact_id", None), "heads": heads}


def _challenge(cfg: dict[str, Any], items: list[dict[str, Any]], policy: str, scorers: dict[str, Any],
               opts: dict[str, Any], head2: Any = None) -> dict[str, list]:
    queries = {it["item_id"]: it["query"] for it in items}
    pools = {it["item_id"]: [(("us", c["product_id"]), 0.0) for c in it["candidates"]] for it in items}
    stage = _stage(cfg, sorted({c["product_id"] for it in items for c in it["candidates"]}), policy, opts)
    k = {q: len(p) for q, p in pools.items()}  # the teacher orders every candidate
    return {s: run_lines(SearchPipeline(teacher=scorer, constraints=stage), s, queries, pools, protocol="P-D",
                         policy=policy, rerank_k=k, head2=None if s == "B4" else head2)
            for s, scorer in scorers.items()}


def item_counts(items: list[dict[str, Any]], results: list[dict[str, Any]], k: int, metric: str
                ) -> dict[str, tuple[int, int]]:
    """{item_id: (numerator, denominator)} of a P-D rate over the item's shown top-K results (every item, so the
    two systems pair)."""
    num, den = RATIOS[metric]
    out = {it["item_id"]: [0, 0] for it in items}
    for r in results:
        if r["rank"] <= k:
            out[r["query_id"]][0] += int(bool(num(r)))
            out[r["query_id"]][1] += int(bool(den(r)))
    return {q: (n, d) for q, (n, d) in out.items()}


def run(cfg_path: Path, split: str, policy: str, experiments: Path, *, scorer: Any = None, b6_scorer: Any = None,
        device: str | None = None, argv: list[str] | None = None) -> Path:
    cfg = load_config(cfg_path)
    eval_cfg = load_config(cfg["evaluation_config"])
    k = int(eval_cfg["suitable_k"])
    sids, sid = systems(cfg), systems(cfg)[1]
    boot = {"n_resamples": int(eval_cfg["n_resamples"]), "seed": int(eval_cfg["bootstrap_seed"])}
    opts = stage_options(cfg)
    extra: dict[str, Any] = {"extractor_selection": opts["selection"]} if opts else {}
    head2 = None
    if split == "challenge":
        items, manifest, freeze_path = challenge_inputs(cfg)
        data_hash = json.loads(data_dirs(cfg)[1].read_text())["split_manifest_sha256"]
        pids = {c["product_id"] for it in items for c in it["candidates"]}
        scorer = scorer or load_scorer(cfg, pids, device)
        b6s = (b6_scorer or load_scorer(cfg, pids, device, "b6_teacher")) if sid == "B6" else scorer
        head2 = head2_meta(b6s) if sid == "B6" else None
        lines = _challenge(cfg, items, policy, {"B4": scorer, sid: b6s}, opts,
                           b6s.constraint_probs if head2 and head2["present"] else None)
        if head2:
            head2["n_with_probs"] = sum(it.get("neural_constraint_probs") is not None for ln in lines[sid]
                                        for it in ln["ranked"] + ln.get("excluded", []))
        results = {s: pd_results(items, pd_system(items, lines[s])) for s in sids}
        metrics = {s: constraint_metrics(results[s], k) for s in sids}
        deltas = {m: paired_ratio_bootstrap(item_counts(items, results[sid], k, m),
                                            item_counts(items, results["B4"], k, m), **boot) for m in RATIOS}
        extra.update(challenge_freeze_manifest=str(freeze_path), challenge_freeze_sha256=manifest["sha256"],
                     challenge_version=manifest["version"], model_artifact_id=getattr(scorer, "artifact_id", None),
                     **({"b6_model_artifact_id": b6s.artifact_id} if sid == "B6" else {}))
        protocol, n = "P-D", len(items)
    else:
        data, pools = validation_inputs(cfg, Path(eval_cfg["frozen_ledger"]), split)
        data_hash = data.split_manifest_sha256
        lines = _replay(cfg, pools, data.queries, policy, opts)
        judged = judged_lists(data.judgments, data.query_ids, JUDGED_VERSION["P-B"])
        evals = {s: evaluate_ranking(lines[s], judged, eval_cfg) for s in sids}
        metrics = {s: evals[s]["metrics"] for s in sids}
        name = f"suitable@{k}"
        per_q = {s: {q: m[name] for q, m in evals[s]["per_query"].items() if m[name] is not None} for s in sids}
        both = sorted(set(per_q["B4"]) & set(per_q[sid]))
        deltas = {name: paired_bootstrap({q: per_q[sid][q] for q in both}, {q: per_q["B4"][q] for q in both},
                                         **boot)} if both else {}
        (r4, _), (r6, _) = pools["B4"], pools[sid]
        extra.update(b4_pool_run_id=r4["run_id"], model_artifact_id=r4.get("model_artifact_id"),
                     **({"b6_pool_run_id": r6["run_id"], "b6_model_artifact_id": r6.get("model_artifact_id")}
                        if sid == "B6" else {}))
        protocol, n = "P-B", len(pools["B4"][1])
    return write_run(experiments, cfg, cfg_path, split=split, policy=policy, protocol=protocol, lines=lines,
                     metrics=metrics, n_queries=n, split_manifest_sha256=data_hash, extra=extra, argv=argv,
                     deltas=deltas, head2=head2)


def write_run(experiments: Path, cfg: dict[str, Any], cfg_path: Path | str, *, split: str, policy: str, protocol: str,
              lines: dict[str, list[dict[str, Any]]], metrics: dict[str, Any], n_queries: int,
              split_manifest_sha256: str, extra: dict[str, Any] | None = None, argv: list[str] | None = None,
              deltas: dict[str, Any] | None = None, head2: dict[str, Any] | None = None) -> Path:
    """The CT-11 run folder: per-query files per system, the `violation_policy` (E05-REQ-38), the query
    extractor failure rate (E05-REQ-59), the paired deltas against B4 and, for B6, whether Head 2 ran."""
    sids, sid = systems(cfg), systems(cfg)[1]
    check_states(lines[sid])
    ctx = RunContext.start(experiments_root=experiments, capability="eval", name=f"{sid.lower()}-{split}-{policy}",
                           seed=int(cfg["seed"]), config=cfg, config_file=str(cfg_path), tracker="none",
                           hardware=probe(), command=[sys.executable, "-m", __spec__.name, *(argv or [])])
    paths = {s: str(write_per_query(ctx.run_dir / "per_query" / f"{protocol}-{split}-{s}.jsonl", lines[s]))
             for s in sids}
    ctx.record.update(split_manifest_sha256=split_manifest_sha256, splits_read=[split], per_query_outputs=paths,
                      violation_policy=policy, protocol=protocol, attribute_store=cfg.get("attribute_store"),
                      extractor_version=EXTRACTOR_VERSION, soft_weight=cfg.get("soft_weight"), **(extra or {}))
    return ctx.finish(outcome="success", metrics={"protocol": protocol, "split": split, "violation_policy": policy,
                                                  "n_queries": n_queries,
                                                  "query_extractor_failure_rate": failure_rate(lines[sid]),
                                                  "systems": metrics, "deltas": deltas or {},
                                                  **({"head2": head2} if head2 is not None else {})})


# --- report --------------------------------------------------------------------------------------------------

def check_pd_row(row: dict[str, Any], provenance: list[str] = PROVENANCE) -> None:
    """E05-REQ-55 counter-metrics beside false eligibility; E05-REQ-56 provenance of every number."""
    if "false_eligibility_rate" in row:
        missing = [c for c in COUNTER if c not in row]
        if missing:
            raise ReportError(f"P-D row {row.get('system_id')}/{row.get('constraint_type')} lacks counter-metric "
                              f"column(s) {', '.join(missing)} (E05-REQ-55)")
    missing = [f for f in provenance if row.get(f) is None or row.get(f) == ""]
    if missing:
        raise ReportError(f"P-D row {row.get('system_id')}/{row.get('constraint_type')} lacks provenance field(s) "
                          f"{', '.join(missing)} (E05-REQ-56)")


def _constrained(run: dict[str, Any]) -> str:
    return next(s for s in run["metrics"]["systems"] if s != "B4")


def _pd_row(challenge: dict[str, Any], validation: dict[str, Any], s: str, cell: dict[str, Any]) -> dict[str, Any]:
    rec, vmet = challenge["record"], validation["metrics"]["systems"]
    return {"system_id": s, "n_results": cell["n_results"], **{m: cell[m] for m in P_D},
            "ndcg@10": vmet[s]["ndcg@10"], "suitable@10": vmet[s]["suitable@10"],
            "counter_metrics_run_id": validation["record"]["run_id"], "protocol": "P-D",
            "violation_policy": rec["violation_policy"], "per_query_path": rec["per_query_outputs"][s],
            **{f: rec.get(f) for f in ("split_manifest_sha256", "challenge_freeze_sha256", "command", "config_file",
                                       "config_sha256", "seed", "hardware", "run_id")}}


def pd_rows(challenge: dict[str, Any], validation: dict[str, Any]) -> list[dict[str, Any]]:
    """E05-REQ-51: one row per system and constraint type, counter-metrics from the validation run beside."""
    met = challenge["metrics"]["systems"]
    rows = []
    for s in met:
        for t in CONSTRAINT_TYPES:
            row = {**_pd_row(challenge, validation, s, met[s]["per_type"][t]), "constraint_type": t}
            check_pd_row(row)
            rows.append(row)
    return rows


def delta_row(run: dict[str, Any], metric: str, provenance: list[str]) -> dict[str, Any]:
    """The constrained system minus B4 on one metric, with the run's paired-bootstrap 95% CI (E05-REQ-84, REQ-85)
    and the provenance of the run that computed it (E05-REQ-56)."""
    rec, ci, sid = run["record"], run["metrics"]["deltas"][metric], _constrained(run)
    row = {"system_id": f"{sid} - B4", "constraint_type": "all", "metric": metric, "systems": [sid, "B4"],
           **{f: ci.get(f) for f in ("delta", "ci95_low", "ci95_high", "ci_excludes_zero", "n_queries")},
           "bootstrap": ci, "protocol": rec["protocol"], "split": rec["splits_read"][0],
           "violation_policy": rec["violation_policy"], "challenge_version": rec.get("challenge_version"),
           "per_query_path": {s: rec["per_query_outputs"][s] for s in (sid, "B4")},
           **{f: rec.get(f) for f in ("split_manifest_sha256", "challenge_freeze_sha256", "command", "config_file",
                                      "config_sha256", "seed", "hardware", "run_id")}}
    check_pd_row(row, provenance)
    return row


def check_s4(record: dict[str, Any], version: str | None) -> None:
    """E05-REQ-84: the S4 exit reads only the frozen S4 version (story 3's freeze, its hashes unchanged)."""
    got, path = record.get("challenge_version"), Path(record.get("challenge_freeze_manifest") or "")
    if not version or got != version or not path.is_file():
        raise ReportError(f"challenge version {got!r} is not the frozen S4 version {version!r} "
                          f"(s4_version; freeze manifest {path}); the S4 exit reads only that version (E05-REQ-84)")
    check_freeze(path)


def head2_ablation(challenge: dict[str, Any], validation: dict[str, Any]) -> dict[str, Any]:
    """E05-REQ-86: evaluator alone beside evaluator + Head 2 when B5 has Head 2, else the statement that it has none.
    The evaluator + Head 2 numbers stay `pending` until the owner picks the combination rule (D-027, E04-REQ-63)."""
    h, sid = challenge["metrics"]["head2"], _constrained(challenge)
    if not h["present"]:
        return {"head2": "absent", "rows": [],
                "statement": f"the B5 artifact {h['artifact_id']} has no constraint head (heads {h['heads']}); no "
                             "evaluator + Head 2 ablation is reported (E05-REQ-86)"}
    alone = {**_pd_row(challenge, validation, sid, challenge["metrics"]["systems"][sid]), "constraint_type": "all"}
    check_pd_row(alone)
    combined = {**alone, **dict.fromkeys(["n_results", *P_D, "ndcg@10", "suitable@10"]), "status": "pending",
                "reason": HEAD2_PENDING, "n_with_head2_probs": h["n_with_probs"]}
    return {"head2": "present", "artifact_id": h["artifact_id"],
            "rows": [{"variant": "evaluator alone", **alone}, {"variant": "evaluator + Head 2", **combined}]}


def policy_rows(validation: dict[str, dict], challenge: dict[str, dict]) -> list[dict[str, Any]]:
    """E05-REQ-53: Suitable@10 (validation) and false eligibility per policy (the slice, SC-E05-1)."""
    rows = []
    for policy in [p for p in POLICIES if p in validation]:
        v, c = validation[policy], challenge.get(policy)
        sid = _constrained(v)
        b6v = v["metrics"]["systems"][sid]
        rows.append({"violation_policy": policy, "suitable@10": b6v["suitable@10"], "ndcg@10": b6v["ndcg@10"],
                     "false_eligibility_rate": c["metrics"]["systems"][sid]["false_eligibility_rate"] if c
                     else None,
                     "false_eligibility_source": f"P-D {c['record']['challenge_version']}" if c else NO_GOLD,
                     "validation_run_id": v["record"]["run_id"],
                     "challenge_run_id": c["record"]["run_id"] if c else None})
    return rows


def shortfalls(pd_metrics: dict[str, dict[str, Any]], analysis: Path) -> list[dict[str, Any]]:
    """E05-REQ-58: the constrained system not below B4 on violation rate or false eligibility is recorded with its
    analysis."""
    sid = next(s for s in pd_metrics if s != "B4")
    out = []
    for m in ("violation_rate", "false_eligibility_rate"):
        a, b = pd_metrics["B4"][m], pd_metrics[sid][m]
        if a is not None and b is not None and b >= a:
            out.append({"metric": m, "B4": a, sid: b, "band": f"{sid} below B4 (OKR-5)",
                        "error_analysis": str(analysis)})
    if out and not Path(analysis).is_file():
        raise ReportError(f"shortfall on {', '.join(s['metric'] for s in out)} needs its error analysis at {analysis}")
    return out


def error_analysis(items: list[dict[str, Any]], lines: list[dict[str, Any]]) -> dict[str, Any]:
    """Every B6-rules false-eligible and missed-Unknown candidate of the slice, with gold and system states."""
    sysout = pd_system(items, lines)
    cases: dict[str, list] = {"false_eligible": [], "missed_unknown": []}
    for it in items:
        for c in it["candidates"]:
            got = sysout[it["item_id"]].get(c["product_id"])
            if got is None:
                continue
            gold = [s["state"] for s in c["gold_states"]]
            case = {"item_id": it["item_id"], "constraint_type": it["constraint_type"], "query": it["query"],
                    "product_id": c["product_id"], "gold_states": gold, "system_states": got["states"]}
            if got["eligible"] and "violated" in gold:
                cases["false_eligible"].append(case)
            if any(g == "unknown" and s != "unknown" for g, s in zip(gold, got["states"])):
                cases["missed_unknown"].append(case)
    return cases


def _load(run: str | Path) -> dict[str, Any]:
    run = Path(run)
    return {"record": json.loads((run / "run.json").read_text()),
            "metrics": json.loads((run / "metrics.json").read_text())}


def report(cfg_path: Path, experiments: Path, argv: list[str] | None = None) -> Path:
    cfg = load_config(cfg_path)
    runs, default = cfg["runs"], cfg["violation_policy"]
    val = {p: _load(r) for p, r in (runs.get("validation") or {}).items() if r}
    chal = {p: _load(r) for p, r in (runs.get("challenge") or {}).items() if r}
    if default not in val:
        raise ValueError(f"runs.validation.{default} is not set: run `--split validation --policy {default}` first")
    sids, sid = systems(cfg), systems(cfg)[1]
    if other := [r["record"]["run_id"] for r in [*val.values(), *chal.values()] if _constrained(r) != sid]:
        raise ValueError(f"run(s) {', '.join(other)} do not hold {sid} (config `system`)")
    pending = [f"{s}.{p}" for s in ("validation", "challenge") for p in ("filter", "demote")
               if not (runs.get(s) or {}).get(p)] + ([] if runs.get("extraction") else ["extraction"])
    ctx = RunContext.start(experiments_root=experiments, capability="eval", name="b6-report", seed=int(cfg["seed"]),
                           config=cfg, config_file=str(cfg_path), tracker="none", hardware=probe(),
                           command=[sys.executable, "-m", __spec__.name, *(argv or [])])
    v = val[default]
    out: dict[str, Any] = {
        "violation_policy": default, "pending": pending,
        "suitable": [{"system_id": s, "split": "validation", "suitable@10": v["metrics"]["systems"][s]["suitable@10"],
                      "ndcg@10": v["metrics"]["systems"][s]["ndcg@10"], "run_id": v["record"]["run_id"],
                      "per_query_path": v["record"]["per_query_outputs"][s]} for s in sids],
        "suitable_delta": delta_row(v, "suitable@10", VALIDATION_PROVENANCE)
        if "suitable@10" in v["metrics"].get("deltas", {}) else None,
        "policies": policy_rows(val, chal),
        "limitations": [*(LIMITATIONS_B6 if sid == "B6" else []),
                        "validation Suitable@10 judges Violated with the rule evaluator's states for both systems, so "
                        f"{sid} under filter has no rule-Violated result by construction (SC-E05-1)",
                        "false eligibility does not separate filter from demote: both mark the same candidates "
                        "eligible; the policies differ in what is shown (violation rate, Suitable@10)",
                        "nDCG@10 and Suitable@10 beside the P-D figures are validation P-B readings"]}
    if default in chal:
        c = chal[default]
        rec = c["record"]
        if "s4_version" in cfg:
            check_s4(rec, cfg["s4_version"])
        items, _ = load_frozen(Path(rec["challenge_freeze_manifest"]))
        ctx.run_dir.mkdir(parents=True, exist_ok=True)
        analysis = ctx.run_dir / "error_analysis.json"
        analysis.write_text(json.dumps(error_analysis(items, read_per_query(rec["per_query_outputs"][sid])),
                                       indent=2, sort_keys=True) + "\n")
        sysm = c["metrics"]["systems"]
        span = _load(runs["extraction"])["metrics"]["span_f1"] if runs.get("extraction") else {}
        header = {"protocol": "P-D", "question": QUESTION[sid], "systems": list(sids), "split": "challenge",
                  "split_manifest_sha256": rec["split_manifest_sha256"],
                  "challenge_freeze_sha256": rec["challenge_freeze_sha256"], "run_ids": [rec["run_id"]],
                  "seeds": [rec["seed"]], "hardware": rec["hardware"], "n_queries": c["metrics"]["n_queries"],
                  "evidence_label": "MEASURED", "limitations": out["limitations"]}
        metrics = {m: {s: sysm[s][m] for s in sids} for m in ("violation_rate", "false_eligibility_rate",
                                                                 "unknown_detection_rate", "per_type")}
        out["P-D"] = build_report(header, {**metrics, "span_f1": span})
        out["P-D"]["rows"] = pd_rows(c, v)
        out["P-D"]["deltas"] = [delta_row(c, m, PROVENANCE) for m in RATIOS if m in c["metrics"].get("deltas", {})]
        out["shortfall"] = shortfalls(sysm, analysis)
        if "head2" in c["metrics"]:
            out["head2_ablation"] = head2_ablation(c, v)
            pending += ["evaluator + Head 2 (D-027, E04-REQ-63)"] if c["metrics"]["head2"]["present"] else []
    ctx.record.update(split_manifest_sha256=v["record"]["split_manifest_sha256"], violation_policy=default,
                      splits_read=sorted({r["record"]["splits_read"][0] for r in [*val.values(), *chal.values()]}),
                      per_query_outputs={f"{s}/{p}": r["record"]["per_query_outputs"] for s, d in
                                         (("validation", val), ("challenge", chal)) for p, r in d.items()})
    return ctx.finish(outcome="success", metrics=out)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["run", "report"])
    parser.add_argument("--config", type=Path, default=Path("configs/b6_rules.yaml"))
    parser.add_argument("--experiments", type=Path, default=Path("experiments"))
    parser.add_argument("--split", choices=["validation", "challenge"], default="validation")
    parser.add_argument("--policy", choices=["filter", "demote"], default=None, help="default: the config's policy")
    parser.add_argument("--device", default=None)
    args = parser.parse_args(argv)
    try:
        if args.command == "run":
            policy = args.policy or load_config(args.config)["violation_policy"]
            path = run(args.config, args.split, policy, args.experiments, device=args.device, argv=argv)
        else:
            path = report(args.config, args.experiments, argv=argv)
    except (PermissionError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"run record: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
