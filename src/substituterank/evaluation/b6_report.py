"""B6-rules (B4 + rules) against B4: validation Suitable@10, filter vs demote, and the S3 exit P-D reading
(E05 story 2: E05-REQ-38, REQ-51 … REQ-53, REQ-55 … REQ-59; AD-2, AD-20, INV-2, INV-3, INV-22).

Usage (each run needs the owner's approval, INV-24):
  python -m substituterank.evaluation.b6_report run --config configs/b6_rules.yaml --split validation --policy filter
  python -m substituterank.evaluation.b6_report run --config configs/b6_rules.yaml --split validation --policy demote
  python -m substituterank.evaluation.b6_report run --config configs/b6_rules.yaml --split challenge --policy filter
  python -m substituterank.evaluation.b6_report run --config configs/b6_rules.yaml --split challenge --policy demote
  python -m substituterank.evaluation.b6_report report --config configs/b6_rules.yaml

Every list comes from `SearchPipeline.rank_pool` (the B4 rerank, `verify` and `rank_and_explain` code that serves).
`run --split validation` (CPU, no model) replays the stored B4 P-B top 100 of the E04 `pool` run with its stored
teacher scores, as B4 and as B6-rules; B4's Suitable@10 reads the rule evaluator's states as the judge (the only
states validation has, SC-E05-1). `run --split challenge` refuses until the CT-04 `challenge` pointer names a
frozen version; the B4 teacher scores each item's candidates. B4 makes no eligibility call: every result it shows
counts as shown-eligible and it reports no Unknown. `report` builds the Suitable@10 rows, the policy rows, the
P-D table per system and constraint type with counter-metrics and provenance, and records any shortfall.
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
from substituterank.constraints.freeze import check_pointer, load_frozen
from substituterank.constraints.product_rules import EXTRACTOR_VERSION
from substituterank.constraints.stage import POLICIES, ConstraintStage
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

SYSTEMS = ("B4", "B6-rules")
CALLER = "b6-report"  # not the evaluator: a frozen test split raises FrozenSplitError before any read (INV-3)
COUNTER = ["ndcg@10", "suitable@10", "unknown_detection_rate"]  # E05-REQ-55, beside each false eligibility
PROVENANCE = ["protocol", "split_manifest_sha256", "challenge_freeze_sha256", "command", "config_sha256", "seed",
              "hardware", "per_query_path"]  # E05-REQ-56
NO_GOLD = "SC-E05-1: validation has no gold states; false eligibility is read on the challenge slice"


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
              rerank_k: dict[str, int]) -> list[dict[str, Any]]:
    """One CT-12 line per query from `pipeline.rank_pool`; B6-rules lines carry CT-08 states (E05-REQ-57)."""
    lines = []
    for q, pool in pools.items():
        request = SearchRequest(query=queries[q], system=system, top_k=max(len(pool), 1),
                                rerank_k=max(rerank_k.get(q) or len(pool), 1), violation_policy=policy)
        r = pipeline.rank_pool(request, pool)
        line = {"query_id": q, "system_id": system, "protocol": protocol, "ranked": [_item(x) for x in r.results],
                "degraded": r.degraded}
        if r.parsed is not None:
            line.update(violation_policy=policy, parse_status=r.parsed["parse_status"],
                        excluded=[_item(x) for x in r.excluded])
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

def validation_inputs(cfg: dict[str, Any], ledger: Path, split: str = "validation"):
    if split != "validation":
        load_split_ids(data_dirs(cfg)[1], split, caller=CALLER, ledger=ledger)  # frozen: FrozenSplitError (INV-3)
        raise ValueError(f"B6 reads validation and the challenge slice only, not {split} (INV-2)")
    if not cfg.get("b4_pool_run"):
        raise ValueError("b4_pool_run is not set: name the E04 `teacher_report pool` run whose B4 P-B file is replayed")
    data = load_eval_data(cfg, split, ledger, caller=CALLER)
    run = Path(cfg["b4_pool_run"])
    record = json.loads((run / "run.json").read_text())
    if record["split_manifest_sha256"] != data.split_manifest_sha256:
        raise ValueError(f"B4 pool run {run.name} used another split manifest")
    b4 = read_per_query(per_query_path(run, "P-B", "validation"))
    return data, record, b4


def _replay(cfg: dict[str, Any], b4: list[dict[str, Any]], queries: dict[str, str], record: dict[str, Any],
            policy: str) -> dict[str, list[dict[str, Any]]]:
    """B4 (judged by the rules) and B6-rules lines from the stored B4 lists, `rows_chunk` queries per store read."""
    out: dict[str, list[dict[str, Any]]] = {s: [] for s in SYSTEMS}
    chunk = int(cfg.get("rows_chunk", 1000))
    for i in range(0, len(b4), chunk):
        part = b4[i:i + chunk]
        pools = {ln["query_id"]: [((it.get("product_locale", "us"), it["product_id"]),
                                   it.get("rerank_score", it["score"]))  # stored B4 lines: score is 1 / rank
                                  for it in ln["ranked"]] for ln in part}
        rerank_k = {ln["query_id"]: int(ln.get("rerank_k") or record.get("rerank_k") or len(ln["ranked"]))
                    for ln in part}
        scores = {(queries[q], key): s for q, pool in pools.items() for key, s in pool[:rerank_k[q]]}
        pids = sorted({key[1] for pool in pools.values() for key, _ in pool})
        stage = ConstraintStage(store_rows(Path(cfg["attribute_store"]), pids), policy=policy,
                                soft_weight=cfg["soft_weight"])
        pipe = SearchPipeline(teacher=StoredScores(record.get("model_artifact_id") or "b4", scores),
                              constraints=stage)
        b4_lines = run_lines(pipe, "B4", queries, pools, protocol="P-B", policy=policy, rerank_k=rerank_k)
        for ln, stored in zip(b4_lines, part):  # AD-2: the pipeline replay reproduces the stored B4 order
            if [it["product_id"] for it in ln["ranked"]] != [it["product_id"] for it in stored["ranked"]]:
                raise ValueError(f"query {ln['query_id']}: the B4 replay differs from the stored B4 order")
        b6_lines = run_lines(pipe, "B6-rules", queries, pools, protocol="P-B", policy=policy, rerank_k=rerank_k)
        for stored, *replayed in zip(part, b4_lines, b6_lines):
            for ln in replayed:  # FP-7 lines stay failed (kept in n_queries, scored 0)
                ln.update({"failed": True} if stored.get("failed") else {})
        out["B4"] += judge(stage, queries, b4_lines)
        out["B6-rules"] += b6_lines
    return out


def challenge_inputs(cfg: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any], Path]:
    _, manifest_path = data_dirs(cfg)
    path = check_pointer(manifest_path)
    if path is None:
        raise ValueError("the challenge set is not frozen yet: the owner reviews the review sheet, approves "
                         "docs/CHALLENGE_GUIDELINES.md and runs `constraints.freeze freeze --version v0` (E05-REQ-44)")
    items, manifest = load_frozen(path)
    return items, manifest, path


def load_scorer(cfg: dict[str, Any], product_ids: set[str], device: str | None):
    """The B4 teacher after the AD-9 manifest check, with the texts of the given products only."""
    from transformers import AutoTokenizer

    from substituterank.evaluation.teacher_report import catalog_version, load_teacher_manifest
    from substituterank.models.cross_encoder import product_texts, resolve_device
    from substituterank.models.multitask_ranker import MultiTaskRanker, TeacherScorer

    art, manifest = load_teacher_manifest(cfg)
    texts = product_texts(data_dirs(cfg)[0], catalog_version(cfg), list(manifest["serialization_fields"]), product_ids)
    return TeacherScorer(MultiTaskRanker.load(art), AutoTokenizer.from_pretrained(str(art)), texts, manifest,
                         batch_size=int(cfg["compute"]["eval_batch_size"]),
                         device=resolve_device(device or cfg["compute"]["device"]))


def _challenge(cfg: dict[str, Any], items: list[dict[str, Any]], policy: str, scorer: Any) -> dict[str, list]:
    queries = {it["item_id"]: it["query"] for it in items}
    pools = {it["item_id"]: [(("us", c["product_id"]), 0.0) for c in it["candidates"]] for it in items}
    pids = sorted({c["product_id"] for it in items for c in it["candidates"]})
    stage = ConstraintStage(store_rows(Path(cfg["attribute_store"]), pids), policy=policy,
                            soft_weight=cfg["soft_weight"])
    pipe = SearchPipeline(teacher=scorer, constraints=stage)
    k = {q: len(p) for q, p in pools.items()}  # the teacher orders every candidate
    return {s: run_lines(pipe, s, queries, pools, protocol="P-D", policy=policy, rerank_k=k) for s in SYSTEMS}


def run(cfg_path: Path, split: str, policy: str, experiments: Path, *, scorer: Any = None, device: str | None = None,
        argv: list[str] | None = None) -> Path:
    cfg = load_config(cfg_path)
    eval_cfg = load_config(cfg["evaluation_config"])
    k = int(eval_cfg["suitable_k"])
    if split == "challenge":
        items, manifest, freeze_path = challenge_inputs(cfg)
        data_hash = json.loads(data_dirs(cfg)[1].read_text())["split_manifest_sha256"]
        scorer = scorer or load_scorer(cfg, {c["product_id"] for it in items for c in it["candidates"]}, device)
        lines = _challenge(cfg, items, policy, scorer)
        metrics = {s: constraint_metrics(pd_results(items, pd_system(items, lines[s])), k) for s in SYSTEMS}
        extra = {"challenge_freeze_manifest": str(freeze_path), "challenge_freeze_sha256": manifest["sha256"],
                 "challenge_version": manifest["version"],
                 "model_artifact_id": getattr(scorer, "artifact_id", None)}
        protocol, n = "P-D", len(items)
    else:
        data, record, b4 = validation_inputs(cfg, Path(eval_cfg["frozen_ledger"]), split)
        data_hash = data.split_manifest_sha256
        lines = _replay(cfg, b4, data.queries, record, policy)
        judged = judged_lists(data.judgments, data.query_ids, JUDGED_VERSION["P-B"])
        metrics = {s: evaluate_ranking(lines[s], judged, eval_cfg)["metrics"] for s in SYSTEMS}
        extra = {"b4_pool_run_id": record["run_id"], "model_artifact_id": record.get("model_artifact_id")}
        protocol, n = "P-B", len(b4)
    return write_run(experiments, cfg, cfg_path, split=split, policy=policy, protocol=protocol, lines=lines,
                     metrics=metrics, n_queries=n, split_manifest_sha256=data_hash, extra=extra, argv=argv)


def write_run(experiments: Path, cfg: dict[str, Any], cfg_path: Path | str, *, split: str, policy: str, protocol: str,
              lines: dict[str, list[dict[str, Any]]], metrics: dict[str, Any], n_queries: int,
              split_manifest_sha256: str, extra: dict[str, Any] | None = None, argv: list[str] | None = None) -> Path:
    """The CT-11 run folder: per-query files per system, the `violation_policy` (E05-REQ-38) and the query
    extractor failure rate (E05-REQ-59)."""
    check_states(lines["B6-rules"])
    ctx = RunContext.start(experiments_root=experiments, capability="eval", name=f"b6-{split}-{policy}",
                           seed=int(cfg["seed"]), config=cfg, config_file=str(cfg_path), tracker="none",
                           hardware=probe(), command=[sys.executable, "-m", __spec__.name, *(argv or [])])
    paths = {s: str(write_per_query(ctx.run_dir / "per_query" / f"{protocol}-{split}-{s}.jsonl", lines[s]))
             for s in SYSTEMS}
    ctx.record.update(split_manifest_sha256=split_manifest_sha256, splits_read=[split], per_query_outputs=paths,
                      violation_policy=policy, protocol=protocol, attribute_store=cfg.get("attribute_store"),
                      extractor_version=EXTRACTOR_VERSION, soft_weight=cfg.get("soft_weight"), **(extra or {}))
    return ctx.finish(outcome="success", metrics={"protocol": protocol, "split": split, "violation_policy": policy,
                                                  "n_queries": n_queries,
                                                  "query_extractor_failure_rate": failure_rate(lines["B6-rules"]),
                                                  "systems": metrics})


# --- report --------------------------------------------------------------------------------------------------

def check_pd_row(row: dict[str, Any]) -> None:
    """E05-REQ-55 counter-metrics beside false eligibility; E05-REQ-56 provenance of every number."""
    if "false_eligibility_rate" in row:
        missing = [c for c in COUNTER if c not in row]
        if missing:
            raise ReportError(f"P-D row {row.get('system_id')}/{row.get('constraint_type')} lacks counter-metric "
                              f"column(s) {', '.join(missing)} (E05-REQ-55)")
    missing = [f for f in PROVENANCE if row.get(f) is None or row.get(f) == ""]
    if missing:
        raise ReportError(f"P-D row {row.get('system_id')}/{row.get('constraint_type')} lacks provenance field(s) "
                          f"{', '.join(missing)} (E05-REQ-56)")


def pd_rows(challenge: dict[str, Any], validation: dict[str, Any]) -> list[dict[str, Any]]:
    """E05-REQ-51: one row per system and constraint type, counter-metrics from the validation run beside."""
    rec, met = challenge["record"], challenge["metrics"]["systems"]
    vmet = validation["metrics"]["systems"]
    rows = []
    for s in SYSTEMS:
        for t in CONSTRAINT_TYPES:
            cell = met[s]["per_type"][t]
            row = {"system_id": s, "constraint_type": t, "n_results": cell["n_results"],
                   **{m: cell[m] for m in ("violation_rate", "false_eligibility_rate", "unknown_detection_rate")},
                   "ndcg@10": vmet[s]["ndcg@10"], "suitable@10": vmet[s]["suitable@10"],
                   "counter_metrics_run_id": validation["record"]["run_id"], "protocol": "P-D",
                   "violation_policy": rec["violation_policy"], "per_query_path": rec["per_query_outputs"][s],
                   **{f: rec.get(f) for f in ("split_manifest_sha256", "challenge_freeze_sha256", "command",
                                              "config_file", "config_sha256", "seed", "hardware", "run_id")}}
            check_pd_row(row)
            rows.append(row)
    return rows


def policy_rows(validation: dict[str, dict], challenge: dict[str, dict]) -> list[dict[str, Any]]:
    """E05-REQ-53: Suitable@10 (validation) and false eligibility per policy (the slice, SC-E05-1)."""
    rows = []
    for policy in [p for p in POLICIES if p in validation]:
        v, c = validation[policy], challenge.get(policy)
        b6v = v["metrics"]["systems"]["B6-rules"]
        rows.append({"violation_policy": policy, "suitable@10": b6v["suitable@10"], "ndcg@10": b6v["ndcg@10"],
                     "false_eligibility_rate": c["metrics"]["systems"]["B6-rules"]["false_eligibility_rate"] if c
                     else None,
                     "false_eligibility_source": f"P-D {c['record']['challenge_version']}" if c else NO_GOLD,
                     "validation_run_id": v["record"]["run_id"],
                     "challenge_run_id": c["record"]["run_id"] if c else None})
    return rows


def shortfalls(pd_metrics: dict[str, dict[str, Any]], analysis: Path) -> list[dict[str, Any]]:
    """E05-REQ-58: B6-rules not below B4 on violation rate or false eligibility is recorded with its analysis."""
    out = []
    for m in ("violation_rate", "false_eligibility_rate"):
        a, b = pd_metrics["B4"][m], pd_metrics["B6-rules"][m]
        if a is not None and b is not None and b >= a:
            out.append({"metric": m, "B4": a, "B6-rules": b, "band": "B6-rules below B4 (OKR-5)",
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
                      "per_query_path": v["record"]["per_query_outputs"][s]} for s in SYSTEMS],
        "policies": policy_rows(val, chal),
        "limitations": ["validation Suitable@10 judges Violated with the rule evaluator's states for both systems, so "
                        "B6-rules under filter has no rule-Violated result by construction (SC-E05-1)",
                        "false eligibility does not separate filter from demote: both mark the same candidates "
                        "eligible; the policies differ in what is shown (violation rate, Suitable@10)",
                        "nDCG@10 and Suitable@10 beside the P-D figures are validation P-B readings"]}
    if default in chal:
        c = chal[default]
        rec = c["record"]
        items, _ = load_frozen(Path(rec["challenge_freeze_manifest"]))
        ctx.run_dir.mkdir(parents=True, exist_ok=True)
        analysis = ctx.run_dir / "error_analysis.json"
        analysis.write_text(json.dumps(error_analysis(items, read_per_query(rec["per_query_outputs"]["B6-rules"])),
                                       indent=2, sort_keys=True) + "\n")
        sysm = c["metrics"]["systems"]
        span = _load(runs["extraction"])["metrics"]["span_f1"] if runs.get("extraction") else {}
        header = {"protocol": "P-D", "question": "Does B6-rules (B4 + rules) lower violations against B4 on the frozen "
                                                 "challenge slice?", "systems": list(SYSTEMS), "split": "challenge",
                  "split_manifest_sha256": rec["split_manifest_sha256"],
                  "challenge_freeze_sha256": rec["challenge_freeze_sha256"], "run_ids": [rec["run_id"]],
                  "seeds": [rec["seed"]], "hardware": rec["hardware"], "n_queries": c["metrics"]["n_queries"],
                  "evidence_label": "MEASURED", "limitations": out["limitations"]}
        metrics = {m: {s: sysm[s][m] for s in SYSTEMS} for m in ("violation_rate", "false_eligibility_rate",
                                                                 "unknown_detection_rate", "per_type")}
        out["P-D"] = build_report(header, {**metrics, "span_f1": span})
        out["P-D"]["rows"] = pd_rows(c, v)
        out["shortfall"] = shortfalls(sysm, analysis)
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
