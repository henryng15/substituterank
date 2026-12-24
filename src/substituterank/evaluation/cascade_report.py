"""E06 story 3: the B8 threshold sweep on validation, the threshold choice, the Pareto frontier with the S5 exit
verdict, and the freeze of the chosen configuration (E06-REQ-55 … REQ-57, REQ-62 … REQ-69; INV-2).

  python -m substituterank.evaluation.cascade_report sweep  --config configs/cascade.yaml
  python -m benchmarks.pf run --config experiments/<sweep run>/pf_cascade.yaml --experiment cascade
  python -m substituterank.evaluation.cascade_report select --config configs/cascade.yaml --pf-report <P-F report run>
  python -m substituterank.evaluation.cascade_report freeze --config configs/cascade.yaml --select-run <select run> \
      --approved-by <owner>

`sweep` (CPU, the student only) scores the stored fused (RRF) validation P-B pools with the calibrated student through
`SearchPipeline.rerank_cascade` (the serving code, AD-2). The teacher reranks the same top K, so a routed query serves
the stored B4 list of the E04 pool run. Per signal and target routed fraction the threshold is that validation
quantile. It writes per-query lines (student order, signals, both nDCG@10), the per-threshold rows, the risk–coverage
curve, and `pf_cascade.yaml`: a P-F config whose `cascade` experiment replays teacher-only, student-only and every
threshold on the serving machine (AD-22) with quality linked back to this run. `select` (no model) joins the measured
P-F rows: cascade report, threshold choice, Pareto frontier, S5 verdict and any threshold shortfall. `freeze` writes
the chosen configuration (a pipeline config) with its artifact IDs and SHA-256 for S6.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from substituterank.common.config import load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.evaluation.distill_metrics import (
    THRESHOLD_UNSET,
    okr9_thresholds,
    per_query_ndcg,
    retention,
    verdict,
)
from substituterank.evaluation.eval_data import EvalData, data_dirs, load_eval_data
from substituterank.evaluation.protocols import (
    judged_lists,
    per_query_path,
    read_per_query,
    write_per_query,
)
from substituterank.evaluation.run_baselines import JUDGED_VERSION
from substituterank.inference.latency import frozen_sha256, merge
from substituterank.inference.pipeline import (
    CASCADE,
    NO_RERANK,
    SearchPipeline,
    calibrator,
    catalog_info,
)
from substituterank.models.cross_encoder import resolve_device
from substituterank.models.multitask_ranker import STUDENT_ROLE, TeacherScorer
from substituterank.ranking.router import ROUTE_ABOVE, routes
from substituterank.retrieval.manifests import read_manifest

CALLER = "router"
SPLIT = "validation"
NO_CONFIG = "no_config_meets_L"
REFERENCE, STUDENT_ONLY = "teacher_only", "student_only"


class CascadeRefused(ValueError):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(f"{code}: {message}")


def load_split(cfg: dict[str, Any], split: str, ledger: Path) -> EvalData:
    """Validation judgments through the guard: a frozen split raises `FrozenSplitError` before labels (AD-7)."""
    return load_eval_data(cfg, split, ledger, caller=CALLER)


def latency_budget(cfg: dict[str, Any]) -> float:
    """E06-REQ-55: the p95 budget L, or stop naming OQ-3."""
    budget = (cfg.get("cascade") or {}).get("latency_budget_ms")
    if budget is None:
        raise CascadeRefused("latency_budget_unset", "cascade.latency_budget_ms is not set: the p95 budget L is open "
                                                     "question OQ-3 (owner, for the serving hardware)")
    return float(budget)


# --- per-threshold rows ---------------------------------------------------------------------------------------

def threshold_at(values: list[float], signal: str, fraction: float) -> float:
    """The validation quantile that routes about `fraction` of the queries under the signal's direction."""
    return float(np.quantile(np.asarray(values, dtype=float), 1 - fraction if ROUTE_ABOVE[signal] else fraction))


def served(lines: list[dict[str, Any]], signal: str | None = None, threshold: float | None = None
           ) -> tuple[dict[str, float], dict[str, float], dict[str, bool]]:
    """(student, teacher per-query nDCG@10, routed) of the scored sweep lines; a query whose student failed (FP-2)
    is never routed, and no signal routes nothing (student-only)."""
    scored = [ln for ln in lines if ln.get("ndcg@10_student") is not None and ln.get("ndcg@10_teacher") is not None]
    return ({ln["query_id"]: ln["ndcg@10_student"] for ln in scored},
            {ln["query_id"]: ln["ndcg@10_teacher"] for ln in scored},
            {ln["query_id"]: bool(signal and ln["signals"] and routes(ln["signals"], signal, threshold))
             for ln in scored})


def cascade_row(student: dict[str, float], teacher: dict[str, float], routed: dict[str, bool],
                latency: dict[str, Any] | None = None) -> dict[str, Any]:
    """E06-REQ-62: nDCG@10 served, routed fraction, wrong-route cost (mean missed gain max(0, teacher − student) over
    student-answered queries; fraction of routed queries where the teacher is not better) and the P-F latency."""
    qids = sorted(student)
    answered = [q for q in qids if not routed[q]]
    sent = [q for q in qids if routed[q]]
    latency = latency or {}
    missed = [max(0.0, teacher[q] - student[q]) for q in answered]
    return {"ndcg@10": float(np.mean([teacher[q] if routed[q] else student[q] for q in qids])),
            "routed_fraction": len(sent) / len(qids), "n_queries": len(qids),
            "wrong_route_cost": {
                "missed_gain": float(np.mean(missed)) if missed else 0.0,
                "wasted_route_fraction": float(np.mean([teacher[q] <= student[q] for q in sent])) if sent else 0.0},
            **{k: latency.get(k) for k in ("mean_ms", "p95_ms", "p99_ms")}}


def risk_coverage(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """E06-REQ-63: validation nDCG@10 against the fraction of queries the student answers (coverage)."""
    points = [{"label": r.get("label"), "coverage": round(1 - r["routed_fraction"], 6), "ndcg@10": r["ndcg@10"]}
              for r in rows]
    return sorted(points, key=lambda p: -p["coverage"])


# --- choice, frontier, verdict --------------------------------------------------------------------------------

def choose(points: list[dict[str, Any]], budget_ms: float) -> dict[str, Any] | None:
    """Highest nDCG@10 among the points with p95 ≤ L (ties: the lower p95); None when none fits."""
    inside = [p for p in points if p["p95_ms"] <= budget_ms]
    return max(inside, key=lambda p: (p["ndcg@10"], -p["p95_ms"]), default=None)


def threshold_choice(rows: list[dict[str, Any]], cfg: dict[str, Any]) -> dict[str, Any]:
    """E06-REQ-56/57: the signal and threshold with the best validation nDCG@10 within L, or `no_config_meets_L`."""
    budget = latency_budget(cfg)
    best = choose(rows, budget)
    return {"latency_budget_ms": budget, "status": "chosen" if best else NO_CONFIG,
            "chosen": best and best["label"], "signal": best and best.get("signal"),
            "threshold": best and best.get("threshold")}


def pareto(points: list[dict[str, Any]], budget_ms: float, label: str | None = None) -> list[dict[str, Any]]:
    """E06-REQ-66/67: every point flagged `non_dominated` (no other point is at least as good on both nDCG@10 and p95
    and better on one) and `chosen` (best nDCG@10 within L, or the owner's `label`)."""
    best = choose(points, budget_ms) if label is None else next(p for p in points if p["label"] == label)

    def dominated(p: dict[str, Any]) -> bool:
        return any(q is not p and q["ndcg@10"] >= p["ndcg@10"] and q["p95_ms"] <= p["p95_ms"]
                   and (q["ndcg@10"] > p["ndcg@10"] or q["p95_ms"] < p["p95_ms"]) for q in points)

    return [{**p, "non_dominated": not dominated(p), "chosen": p is best} for p in points]


def s5_verdict(chosen: dict[str, Any] | None, reference: dict[str, Any], budget_ms: float,
               retention_threshold: float | None) -> dict[str, Any]:
    """E06-REQ-68 (epic Assumption): beats teacher-only = p95 ≤ L, p95 below the teacher-only p95 (same trace and
    hardware) and validation retention (nDCG@10 ÷ teacher-only nDCG@10) at least the OQ-2 threshold."""
    if chosen is None:
        return {"beats_teacher_only": False, "status": NO_CONFIG, "latency_budget_ms": budget_ms, "criteria": {}}
    p95, ratio = chosen["p95_ms"], chosen["ndcg@10"] / reference["ndcg@10"]
    criteria = {
        "p95_within_L": {"value": p95, "target": budget_ms, "verdict": "met" if p95 <= budget_ms else "not_met"},
        "p95_below_teacher_only": {"value": p95, "target": reference["p95_ms"],
                                   "verdict": "met" if p95 < reference["p95_ms"] else "not_met"},
        "retention": {"value": ratio, "target": retention_threshold, "verdict": verdict(ratio, retention_threshold)}}
    verdicts = [c["verdict"] for c in criteria.values()]
    beats = False if "not_met" in verdicts else THRESHOLD_UNSET if THRESHOLD_UNSET in verdicts else True
    return {"beats_teacher_only": beats, "status": "measured", "chosen": chosen["label"],
            "reference": reference["label"], "latency_budget_ms": budget_ms, "criteria": criteria}


def threshold_shortfall(v: dict[str, Any]) -> dict[str, Any] | None:
    """E06-REQ-64: None when the best threshold row beats teacher-only, else each missed criterion with its gap."""
    if v["beats_teacher_only"] is True:
        return None
    if v["status"] == NO_CONFIG:
        return {"reason": NO_CONFIG}
    out = {}
    for name, c in v["criteria"].items():
        if c["verdict"] != "met":  # retention falls short below its target, latency above it
            gap = c["target"] - c["value"] if name == "retention" else c["value"] - c["target"]
            out[name] = {**c, "gap": None if c["target"] is None else gap}
    return out


def cascade_report(rows: list[dict[str, Any]], reference: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """Per-threshold rows, risk–coverage per signal, the threshold choice, its verdict and any shortfall."""
    choice = threshold_choice(rows, cfg)
    best = next((r for r in rows if r["label"] == choice["chosen"]), None)
    v = s5_verdict(best, reference, choice["latency_budget_ms"], okr9_thresholds(cfg)[0])
    signals = sorted({r["signal"] for r in rows if r.get("signal")})
    curve = {s: risk_coverage([r for r in rows if r.get("signal") == s]) for s in signals}
    return {"rows": rows, "risk_coverage": curve,
            "threshold_choice": choice, "threshold_verdict": v, "threshold_shortfall": threshold_shortfall(v)}


# --- sweep ----------------------------------------------------------------------------------------------------

def _record(run: Path) -> dict[str, Any]:
    return json.loads((Path(run) / "run.json").read_text())


def quality_key(label: str) -> str:
    return {REFERENCE: "teacher.ndcg@10", STUDENT_ONLY: "student.ndcg@10"}.get(label, f"points.{label}.ndcg@10")


def served_line(line: dict[str, Any], ordered: list[tuple[tuple[str, str], float]], degraded: list[str]) -> dict:
    """A CT-12 P-B line in served order: `score` is 1 / rank and the stage's own score is `rerank_score`, because the
    head (student scores) and the tail (fused scores) use different scales."""
    return {"query_id": line["query_id"], "system_id": f"{CASCADE}-student", "protocol": "P-B", "degraded": degraded,
            **({"failed": True} if line.get("failed") else {}),
            "ranked": [{"product_id": p, "product_locale": loc, "rank": i + 1, "score": 1.0 / (i + 1),
                        "rerank_score": float(s)} for i, ((loc, p), s) in enumerate(ordered)]}


def pool_pipeline(rrf_dir: Path) -> dict[str, Any]:
    """The retrieval that built the sweep's fused pool, read from the RRF run itself: its BM25 and dense indexes
    (`config.resolved.yaml`) and the fusion k it chose on validation (`rrf_k`). P-F must replay that pool, not the
    base pipeline of configs/pf.yaml (the 2026-12-24 replay ran B2 at the base k against B3-pool quality)."""
    resolved, run = Path(rrf_dir) / "config.resolved.yaml", _record(rrf_dir)
    if not resolved.is_file() or run.get("rrf_k") is None:
        raise CascadeRefused("config", f"{rrf_dir} holds no config.resolved.yaml or rrf_k: the replayed pool "
                                       "cannot be matched to the sweep's pool")
    r = load_config(resolved)
    return {"bm25": {"index_id": r["bm25"]["index_id"]},
            "dense": {"index_id": r["dense"]["index_id"], "artifact_id": r["dense"]["artifact_id"]},
            "fusion": {"k": int(run["rrf_k"])}}


def pf_config(cfg: dict[str, Any], k: int, points: dict[str, dict[str, Any]], metrics_file: Path,
              retrieval: dict[str, Any]) -> dict[str, Any]:
    """configs/pf.yaml with one `cascade` experiment: teacher-only (reference), student-only and each threshold,
    every variant on the sweep's retrieval pool (`pool_pipeline`)."""
    c, pf = cfg["cascade"], load_config(cfg["pf_config"])
    pf["pipeline"] = merge(pf.get("pipeline") or {}, retrieval)

    def variant(system: str, label: str, **rerank: Any) -> dict[str, Any]:
        return {"replay": {"system": system, "rerank_k": k}, "quality": {"file": str(metrics_file),
                                                                         "ndcg@10": quality_key(label)},
                "pipeline": {"rerank": {"student_dir": c["student_dir"], "teacher_dir": c["teacher_dir"],
                                        "rerank_k": k, "cascade": None, **rerank}}}

    def router(signal: str, threshold: float) -> dict[str, Any]:
        return {"router": "threshold", "signal": signal, "threshold": threshold, "calibrator_dir": c["calibrator_dir"],
                "teacher_deadline_ms": c.get("teacher_deadline_ms")}

    first = cfg["sweep"]["signals"][0]
    pf["experiments"] = {"cascade": {"reference": REFERENCE, "variants": {
        REFERENCE: variant("B4", REFERENCE, student_dir=None),
        STUDENT_ONLY: variant(CASCADE, STUDENT_ONLY, teacher_dir=None, cascade=router(first, 0.0)),
        **{label: variant(CASCADE, label, cascade=router(p["signal"], p["threshold"]))
           for label, p in points.items()}}}}
    return pf


def sweep(cfg_path: Path, experiments: Path, *, student: Any = None, argv: list[str] | None = None) -> Path:
    cfg = load_config(cfg_path)
    c, sw = cfg["cascade"], cfg["sweep"]
    for key, what in (("rrf_run", "the eval-RRF-validation run (fused P-B top 100)"),
                      ("b4_run", "the E04 b4-pool-validation run of the frozen teacher")):
        if not sw.get(key):
            raise CascadeRefused("config", f"sweep.{key} is not set: name {what}")
    has_manifest = lambda d: bool(d) and (Path(d) / "MANIFEST.json").is_file()  # noqa: E731
    if student is None and not has_manifest(c["student_dir"]):
        raise CascadeRefused("no_student", f"no B7 student at {c['student_dir']}: train it first (E06 story 2)")
    if not has_manifest(c["calibrator_dir"]):
        raise CascadeRefused("no_calibrator", f"no calibrator at {c['calibrator_dir']}: run "
                                              "`python -m substituterank.training.calibrate` first")
    eval_cfg = load_config(cfg["evaluation_config"])
    data = load_split(cfg, SPLIT, Path(eval_cfg["frozen_ledger"]))
    rrf_dir, b4_dir = Path(sw["rrf_run"]), Path(sw["b4_run"])
    retrieval = pool_pipeline(rrf_dir)                                # fail before the student scores anything
    for d in (rrf_dir, b4_dir):
        if _record(d)["split_manifest_sha256"] != data.split_manifest_sha256:
            raise CascadeRefused("config", f"run {d.name} used another split manifest")
    k = int(_record(b4_dir)["rerank_k"])
    rrf = {ln["query_id"]: ln for ln in read_per_query(per_query_path(rrf_dir, "P-B", SPLIT))}
    b4 = read_per_query(per_query_path(b4_dir, "P-B", SPLIT))
    if not set(rrf) == {ln["query_id"] for ln in b4} == set(data.query_ids):
        raise CascadeRefused("config", "the RRF and B4 runs must hold one P-B line per validation query")
    if student is None:
        processed = data_dirs(cfg)[0]
        student = TeacherScorer.load(Path(c["student_dir"]), catalog_version=catalog_info(processed)
                                     ["serialization_version"], processed=processed, batch_size=int(c["batch_size"]),
                                     device=resolve_device(c["device"]), role=STUDENT_ROLE)
    temperature, calibrator_id = calibrator(c["calibrator_dir"], student)
    pipe = SearchPipeline(student=student, cascade={"temperature": temperature})
    lines = []
    for q in sorted(rrf):
        ln = rrf[q]
        pool = [((it.get("product_locale", "us"), it["product_id"]), float(it["score"]))
                for it in ln.get("ranked") or []]
        out = None if ln.get("failed") else pipe.rerank_cascade(data.queries[q], pool, k)
        lines.append({**served_line(ln, out[0] if out else pool, [] if out else [NO_RERANK]),
                      "signals": out[1] if out else None})
    judged = judged_lists(data.judgments, data.query_ids, JUDGED_VERSION["P-B"])
    s_ndcg, t_ndcg = per_query_ndcg(lines, judged, eval_cfg), per_query_ndcg(b4, judged, eval_cfg)
    for ln in lines:
        ln.update({"ndcg@10_student": s_ndcg.get(ln["query_id"]), "ndcg@10_teacher": t_ndcg.get(ln["query_id"])})
    student_q, teacher_q, _ = served(lines)
    points = {}
    for signal in sw["signals"]:
        values = [ln["signals"][signal] for ln in lines if ln["signals"] and ln["query_id"] in student_q]
        for f in sw["routed_fractions"]:
            label, t = f"{signal}-r{round(100 * f):02d}", threshold_at(values, signal, f)
            points[label] = {"label": label, "signal": signal, "threshold": t, "target_routed_fraction": f,
                             **cascade_row(*served(lines, signal, t))}
    ctx = RunContext.start(experiments_root=experiments, capability="eval", name="cascade-sweep-validation",
                           seed=int(cfg["seed"]), config=cfg, config_file=str(cfg_path), hardware=probe(),
                           command=[sys.executable, "-m", __spec__.name, "sweep", *(argv or [])])
    pq = write_per_query(per_query_path(ctx.run_dir, "P-B", SPLIT), lines)
    pf_path = ctx.run_dir / "pf_cascade.yaml"
    pf_path.write_text(yaml.safe_dump(pf_config(cfg, k, points, ctx.run_dir / "metrics.json", retrieval), sort_keys=False))
    ctx.record.update(split_manifest_sha256=data.split_manifest_sha256, splits_read=data.splits_read, protocol="P-B",
                      per_query_outputs=str(pq), rrf_run_id=rrf_dir.name, b4_run_id=b4_dir.name,
                      model_artifact_id=student.artifact_id, calibrator_id=calibrator_id, pf_config=str(pf_path))
    return ctx.finish(outcome="success", metrics={
        "split": SPLIT, "protocol": "P-B", "rerank_k": k, "temperature": temperature, "calibrator_id": calibrator_id,
        "student_artifact_id": student.artifact_id, "teacher_artifact_id": _record(b4_dir).get("model_artifact_id"),
        "n_queries": len(student_q), "student": {"ndcg@10": float(np.mean(list(student_q.values())))},
        "teacher": {"ndcg@10": float(np.mean(list(teacher_q.values())))}, "points": points,
        "risk_coverage": {s: risk_coverage([p for p in points.values() if p["signal"] == s]) for s in sw["signals"]},
        "pf_config": str(pf_path), "latency": "pending: replay pf_cascade.yaml on the serving machine (AD-22)"})


# --- select ---------------------------------------------------------------------------------------------------

def md_table(rows: list[dict[str, Any]], cols: list[str]) -> str:
    cell = lambda v: f"{v:.4f}" if isinstance(v, float) else "" if v is None else str(v)  # noqa: E731
    return "\n".join(["| " + " | ".join(cols) + " |", "|" + " --- |" * len(cols),
                      *("| " + " | ".join(cell(r.get(c)) for c in cols) + " |" for r in rows)]) + "\n"


def select(cfg_path: Path, pf_report: Path, experiments: Path, argv: list[str] | None = None, *,
           owner_choice: str | None = None, reason: str | None = None) -> Path:
    """The Pareto choice is the best nDCG@10 within L, unless the owner names a configuration within L
    (`owner_choice`, with the `reason` the decision record gives)."""
    cfg = load_config(cfg_path)
    budget = latency_budget(cfg)
    report = json.loads((Path(pf_report) / "metrics.json").read_text())
    sources = {r.get("quality_source") for r in report["rows"]}
    if report.get("protocol") != "P-F" or len(sources) != 1 or None in sources:
        raise CascadeRefused("config", f"{pf_report}: a P-F report whose rows all link quality to one cascade sweep "
                                       "run is needed (replay that run's pf_cascade.yaml)")
    sweep_file = Path(sources.pop())
    sweep_dir, swept = sweep_file.parent, json.loads(sweep_file.read_text())
    points = [{"label": r["label"], "system": r["system"], "rerank_k": r["rerank_k"], "ndcg@10": r["ndcg@10"],
               "mean_ms": r.get("mean_ms"), "p95_ms": r["p95_ms"], "p99_ms": r["total_ms"]["p99"],
               "trace_routed_fraction": r.get("routed_to_teacher_fraction"), "pf_run_id": r["run_id"],
               "config_sha256": r["config_sha256"], "raw_trace_path": r["raw_trace_path"], "reference": r["reference"]}
              for r in report["rows"]]
    unmeasured = [p["label"] for p in points if p["ndcg@10"] is None or p["p95_ms"] is None]
    references = [p for p in points if p["reference"]]
    if unmeasured or len(references) != 1:
        raise CascadeRefused("config", f"rows without nDCG@10 or p95: {unmeasured}; references: {len(references)}")
    reference = references[0]
    if owner_choice is not None:
        mine = next((p for p in points if p["label"] == owner_choice), None)
        if mine is None or mine["p95_ms"] > budget or not reason:
            raise CascadeRefused("config", f"owner choice {owner_choice!r} needs a measured configuration with "
                                           f"p95 <= L = {budget} ms and a reason")
    rows = [{**swept["points"][p["label"]], **{k: p[k] for k in ("mean_ms", "p95_ms", "p99_ms", "pf_run_id")}}
            for p in points if p["label"] in swept["points"]]
    cascade = cascade_report(rows, reference, cfg)
    frontier = pareto(points, budget, owner_choice)
    chosen = next((p for p in frontier if p["chosen"]), None)
    v = s5_verdict(chosen, reference, budget, okr9_thresholds(cfg)[0])
    if chosen is not None and chosen["label"] != REFERENCE:  # paired-bootstrap CI of the chosen retention
        sel = swept["points"].get(chosen["label"], {})
        student_q, teacher_q, routed = served(read_per_query(per_query_path(sweep_dir, "P-B", SPLIT)),
                                              sel.get("signal"), sel.get("threshold"))
        okr = cfg.get("okr9") or {}
        v["retention_ci"] = retention({q: teacher_q[q] if routed[q] else student_q[q] for q in student_q}, teacher_q,
                                      n_resamples=int(okr.get("n_resamples", 1000)),
                                      seed=int(okr.get("bootstrap_seed", 0)), threshold=okr9_thresholds(cfg)[0])
    ctx = RunContext.start(experiments_root=experiments, capability="eval", name="cascade-select-validation",
                           seed=int(cfg["seed"]), config=cfg, config_file=str(cfg_path), hardware=probe(),
                           command=[sys.executable, "-m", __spec__.name, "select", *(argv or [])])
    ctx.run_dir.mkdir(parents=True, exist_ok=True)
    (ctx.run_dir / "cascade_report.md").write_text(
        f"Validation P-B nDCG@10 · P-F on {report['hardware'].get('cpu_model')} · trace {report['trace_sha256'][:12]} "
        f"· L = {budget} ms\n\nPareto frontier (nDCG@10 vs p95):\n\n"
        + md_table(frontier, ["label", "system", "ndcg@10", "p95_ms", "p99_ms", "mean_ms", "non_dominated", "chosen"])
        + "\nCascade thresholds:\n\n"
        + md_table([{**r, **r["wrong_route_cost"]} for r in rows],
                   ["label", "signal", "threshold", "ndcg@10", "routed_fraction", "missed_gain",
                    "wasted_route_fraction", "mean_ms", "p95_ms", "p99_ms"])
        + f"\nS5 verdict: beats teacher-only = {v['beats_teacher_only']}\n")
    ctx.record.update(split_manifest_sha256=_record(sweep_dir)["split_manifest_sha256"], protocol="P-F",
                      sweep_run_id=sweep_dir.name, pf_report_run_id=Path(pf_report).name,
                      selected_checkpoint=chosen and chosen["label"],
                      selection_reason=f"owner choice on validation, within L = {budget} ms: {reason}"
                      if owner_choice else f"max validation nDCG@10 among configurations with p95 <= L = {budget} ms")
    return ctx.finish(outcome="success", metrics={
        "split": SPLIT, "latency_budget_ms": budget, "cascade_report": cascade,
        "threshold_shortfall": cascade["threshold_shortfall"], "pareto": {"points": frontier, "chosen": chosen and
                                                                          chosen["label"]},
        "s5_verdict": v, "owner_choice": owner_choice and {"label": owner_choice, "reason": reason},
        "rule_choice": (choose(points, budget) or {}).get("label"), "sweep_run": str(sweep_dir), "pf_report_run": str(pf_report), "hardware": report["hardware"],
        "trace_sha256": report["trace_sha256"]})


# --- freeze ---------------------------------------------------------------------------------------------------

def freeze(cfg_path: Path, select_run: Path, experiments: Path, *, approved_by: str | None,
           argv: list[str] | None = None) -> Path:
    """E06-REQ-69: the chosen configuration as a pipeline config with a `frozen` block and its SHA-256."""
    if not approved_by:
        raise CascadeRefused("approval", "a person confirms the S5 verdict before the freeze: pass --approved-by")
    cfg = load_config(cfg_path)
    out = Path(cfg["freeze"]["output"])
    if out.exists():
        raise CascadeRefused("frozen", f"{out} exists: a frozen configuration is never overwritten")
    sel = json.loads((Path(select_run) / "metrics.json").read_text())
    label = sel["pareto"]["chosen"]
    if label is None:
        raise CascadeRefused(NO_CONFIG, "no configuration has p95 <= L; nothing to freeze")
    point = next(p for p in sel["pareto"]["points"] if p["label"] == label)
    pipeline = load_config(Path(experiments) / point["pf_run_id"] / "pipeline.resolved.yaml")
    rr = pipeline["rerank"]
    rr["rerank_k"] = int(point["rerank_k"])
    routed = rr.get("cascade") if point["system"] == CASCADE else None
    if label == STUDENT_ONLY:  # no teacher is loaded and nothing is routed; the calibrator only feeds the signal
        routed = {**routed, "signal": None, "threshold": None}
    cal = read_manifest(Path(routed["calibrator_dir"])) if routed and routed.get("calibrator_dir") else None
    art = lambda key: read_manifest(Path(rr[key]))["artifact_id"] if rr.get(key) else None  # noqa: E731
    frozen = {"system": point["system"], "label": label, "rerank_k": int(point["rerank_k"]),
              "signal": routed and routed["signal"], "threshold": routed and routed["threshold"],
              "temperature": cal and cal["temperature"],
              "artifact_ids": {"student": art("student_dir"), "teacher": art("teacher_dir"),
                               "calibrator": cal and cal["artifact_id"], "bm25_index": pipeline["bm25"]["index_id"],
                               "dense_index": pipeline["dense"]["index_id"],
                               "dense_model": pipeline["dense"]["artifact_id"]},
              "validation": {k: point[k] for k in ("ndcg@10", "p95_ms", "p99_ms", "mean_ms")},
              "quality": {"file": str(Path(sel["sweep_run"]) / "metrics.json"), "ndcg@10": quality_key(label)},
              "beats_teacher_only": sel["s5_verdict"]["beats_teacher_only"], "select_run": str(select_run),
              "pf_run_id": point["pf_run_id"], "approved_by": approved_by,
              "frozen_at": datetime.now(UTC).isoformat(timespec="seconds")}
    doc = {**pipeline, "frozen": frozen}
    doc["config_sha256"] = frozen_sha256(doc)
    # the git state is read before the frozen file exists, so the file itself never makes the record dirty
    ctx = RunContext.start(experiments_root=experiments, capability="eval", name="cascade-freeze",
                           seed=int(cfg["seed"]), config=cfg, config_file=str(cfg_path), hardware=probe(),
                           command=[sys.executable, "-m", __spec__.name, "freeze", *(argv or [])])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("# E06 frozen S6 configuration (E06-REQ-69); written by cascade_report freeze, never edited.\n"
                   + yaml.safe_dump(doc, sort_keys=True))
    ctx.record.update(frozen_config=str(out), frozen_config_sha256=doc["config_sha256"], approved_by=approved_by,
                      select_run_id=Path(select_run).name, selected_checkpoint=label,
                      selection_reason=f"{Path(select_run).name}: {_record(select_run)['selection_reason']}")
    return ctx.finish(outcome="success", metrics={"frozen_config": str(out), "config_sha256": doc["config_sha256"],
                                                  "frozen": frozen})


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["sweep", "select", "freeze"])
    parser.add_argument("--config", type=Path, default=Path("configs/cascade.yaml"))
    parser.add_argument("--experiments", type=Path, default=Path("experiments"))
    parser.add_argument("--pf-report", type=Path, default=None, help="P-F report run of pf_cascade.yaml (select)")
    parser.add_argument("--select-run", type=Path, default=None, help="select run to freeze (freeze)")
    parser.add_argument("--choose", default=None, help="owner's configuration label within L, overriding the rule (select)")
    parser.add_argument("--reason", default=None, help="the owner's reason for --choose (select)")
    parser.add_argument("--approved-by", default=None, help="the person who confirms the S5 verdict (freeze)")
    args = parser.parse_args(argv)
    try:
        if args.command == "sweep":
            path = sweep(args.config, args.experiments, argv=argv[1:])
        elif args.command == "select":
            if args.pf_report is None:
                parser.error("select needs --pf-report")
            path = select(args.config, args.pf_report, args.experiments, argv=argv[1:], owner_choice=args.choose,
                          reason=args.reason)
        else:
            if args.select_run is None:
                parser.error("freeze needs --select-run")
            path = freeze(args.config, args.select_run, args.experiments, approved_by=args.approved_by, argv=argv[1:])
    except (PermissionError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"run record: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
