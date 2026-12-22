"""B2 vs B1 on validation P-B with paired-bootstrap 95% CIs (E03-REQ-25 … REQ-28).

Usage: python -m substituterank.retrieval.b2_report --config configs/b2.yaml [--experiments experiments]

B2 ranks through `SearchPipeline.from_config` on the fine-tuned index (AD-2). B1's CT-12 lines come from E02's
stored `eval-b1-<split>-s<seed>` benchmark run, so both systems rank the same validation queries.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import pandas as pd

from substituterank.common.config import config_sha256, load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.constraints.query_rules import extract_query_rules, normalize_query
from substituterank.evaluation.eval_data import data_dirs, load_eval_data
from substituterank.evaluation.protocols import judged_lists, per_query_path, read_per_query, write_per_query
from substituterank.evaluation.ranking import evaluate_ranking
from substituterank.evaluation.report import ReportError, build_comparison, build_report, render_comparisons
from substituterank.evaluation.run_baselines import COMPARED, JUDGED_VERSION, GateError, latest_run, run_protocol
from substituterank.inference.pipeline import IndexRefused, SearchPipeline
from substituterank.retrieval.dense import model_dir
from substituterank.retrieval.manifests import read_manifest

PROTOCOL = "P-B"
GATE_METRIC = "recall@100"  # E03-REQ-27: an error analysis is due when this CI includes zero
ANALYSED = ["recall@100", "ndcg@10"]
LIMITATIONS = ["recall is a judged-recall lower bound: unjudged products count as misses",
               "single seed; B1 is deterministic, B2 is one training run"]


def _includes_zero(entry: dict[str, Any] | None) -> bool:
    return entry is None or entry["ci95_low"] <= 0 <= entry["ci95_high"]


def _gate(report: dict[str, Any]) -> dict[str, Any] | None:
    return next((c for c in report["comparisons"] if c["metric"] == GATE_METRIC), None)


def check_b2_report(report: dict[str, Any]) -> None:
    """E03-REQ-27, REQ-28: lower bound and positive policy named; error analysis when Recall@100 shows no gain."""
    if report.get("recall_is_lower_bound") is not True:
        raise ReportError("P-B report must mark recall as a lower bound (E03-REQ-28)")
    if not report.get("positive_policy"):
        raise ReportError("P-B report lacks positive_policy (E03-REQ-28)")
    if _includes_zero(_gate(report)) and not report.get("error_analysis"):
        raise ReportError("Recall@100 paired CI includes zero: the report needs an error analysis by category "
                          "and source bucket (E03-REQ-27)")


def error_analysis(res_a: dict[str, Any], res_b: dict[str, Any], names: tuple[str, str] = ("B2", "B1")
                   ) -> dict[str, Any]:
    """Means of both systems and a - b deltas per rule category and per ESCI source bucket."""
    out = {}
    for name, key in (("by_category", "category"), ("by_source_bucket", "source")):
        a, b = res_a["metrics"]["breakdowns"][key], res_b["metrics"]["breakdowns"][key]
        out[name] = {bucket: {"n": a[bucket]["n"], **{m: {names[0]: a[bucket][m], names[1]: b[bucket][m],
                                                          "delta": None if None in (a[bucket][m], b[bucket][m])
                                                          else a[bucket][m] - b[bucket][m]} for m in ANALYSED}}
                     for bucket in a}
    return out


def evaluate_systems(rows: dict[str, dict[str, Any]], judged: dict[str, dict[str, str]], eval_cfg: dict[str, Any],
                     labels: list[str], sources: dict[str, str], categories: dict[str, Any]
                     ) -> tuple[dict[str, Any], dict[str, Any]]:
    """(evaluate_ranking result per system, report metrics {metric: {system: value}}) for one label set."""
    cfg = {**eval_cfg, "relevant_labels": list(labels)}
    res = {s: evaluate_ranking([{**ln, "category": categories.get(ln["query_id"])} for ln in r["lines"]],
                               judged, cfg, sources) for s, r in rows.items()}
    first = next(iter(res.values()))["metrics"]
    metrics: dict[str, Any] = {n: {s: res[s]["metrics"][n] for s in res} for n in first
                               if n not in ("relevant_labels", "breakdowns")}
    metrics["relevant_labels"] = list(labels)
    return res, metrics


def pair_comparison(res: dict[str, Any], prov: dict[str, dict[str, Any]], sa: str, sb: str, metric: str, *,
                    fields: dict[str, Any], metrics: dict[str, Any], eval_cfg: dict[str, Any], experiments_root: Path,
                    label_set: str) -> dict[str, Any] | None:
    """One paired-bootstrap `comparisons[]` entry, `sa` - `sb` on `metric`; None when no query has both values."""
    a, b = res[sa]["per_query"], res[sb]["per_query"]
    qids = [q for q in a if q in b and a[q][metric] is not None and b[q][metric] is not None]
    if not qids:
        return None
    entry = build_comparison(prov[sa], prov[sb], {q: a[q][metric] for q in qids}, {q: b[q][metric] for q in qids},
                             {**fields, "metrics": {metric: metrics[metric]}}, experiments_root=experiments_root,
                             metric=metric, n_resamples=int(eval_cfg["n_resamples"]),
                             seed=int(eval_cfg["bootstrap_seed"]), n_examples=int(eval_cfg["n_examples"]))
    ci = entry["paired_ci"]
    entry.update(system_a=sa, system_b=sb, label_set=label_set, delta=ci["delta"], ci95_low=ci["ci95_low"],
                 ci95_high=ci["ci95_high"], n_resamples=ci["n_resamples"], paired=True,
                 decision="keep" if ci["ci95_low"] > 0 else "drop")
    return entry


def compare_lines(b2: dict[str, Any], b1: dict[str, Any], judged: dict[str, dict[str, str]], *,
                  context: dict[str, Any], eval_cfg: dict[str, Any], label_sets: dict[str, list[str]],
                  experiments_root: Path, sources: dict[str, str], categories: dict[str, Any],
                  names: tuple[str, str] = ("B2", "B1"), question: str | None = None,
                  limitations: list[str] | None = None) -> dict[str, Any]:
    """One CT-13 P-B report per label set, system `names[0]` vs `names[1]` (default B2 vs B1);
    rows are {system_id, run_id, per_query_path, lines}."""
    sa, sb = names
    limitations = list(LIMITATIONS if limitations is None else limitations)
    rows = {r["system_id"]: r for r in (b2, b1)}
    prov = {s: {"protocol": PROTOCOL, "system_id": s, "run_ids": [r["run_id"]], "per_query_path": r["per_query_path"]}
            for s, r in rows.items()}
    question = question or f"Does fine-tuned B2 beat pretrained B1 on {context['split']} {PROTOCOL}?"
    fields = {"question": question, "split_manifest_sha256": context["split_manifest_sha256"],
              "revisions": context["revisions"], "command_and_config": context["command_and_config"],
              "seeds": context["seeds"], "hardware": context["hardware"], "decision": "pending",
              "limitations": limitations}
    reports = {}
    for name, labels in label_sets.items():
        res, metrics = evaluate_systems({s: rows[s] for s in names}, judged, eval_cfg, labels, sources, categories)
        comparisons = [c for metric in COMPARED[PROTOCOL]
                       if (c := pair_comparison(res, prov, sa, sb, metric, fields=fields, metrics=metrics,
                                                eval_cfg=eval_cfg, experiments_root=experiments_root,
                                                label_set=name)) is not None]
        header = {"protocol": PROTOCOL, "question": question, "systems": [sa, sb], "split": context["split"],
                  "split_manifest_sha256": context["split_manifest_sha256"],
                  "run_ids": [b2["run_id"], b1["run_id"]], "seeds": context["seeds"], "hardware": context["hardware"],
                  "n_queries": len(rows[sa]["lines"]), "evidence_label": "MEASURED",
                  "judgment_version": JUDGED_VERSION[PROTOCOL],
                  "per_query_paths": {s: r["per_query_path"] for s, r in rows.items()},
                  "positive_policy": context["positive_policy"], "w_s": context.get("w_s"),
                  "multi_positive_form": context.get("multi_positive_form"), "limitations": list(limitations),
                  **{k: context[k] for k in ("index_ids", "model_artifact_ids") if k in context}}
        report = build_report(header, metrics, comparisons=comparisons)
        if _includes_zero(_gate(report)):
            report["error_analysis"] = error_analysis(res[sa], res[sb], names)
        check_b2_report(report)
        reports[f"{PROTOCOL}/{name}"] = report
    return reports


def breakdown_inputs(cfg: dict[str, Any], data) -> tuple[dict[str, str], dict[str, Any]]:
    """(ESCI source bucket, rule category) per query, for the error analysis."""
    processed, _ = data_dirs(cfg)
    src = pd.read_parquet(processed / "examples.parquet", columns=["query_id", "source"]).drop_duplicates("query_id")
    sources = dict(zip(src["query_id"].astype(str), src["source"]))
    return sources, {q: extract_query_rules(normalize_query(data.queries[q]))["category"] for q in data.query_ids}


def compare(cfg_path: Path, experiments: Path, tracker: str | None = None, argv: list[str] | None = None) -> Path:
    cfg = load_config(cfg_path)
    eval_cfg = load_config(cfg["evaluation_config"])
    dcfg, sel, t = cfg["dense"], cfg["selection"], cfg["train"]
    seed, split = int(cfg["seed"]), sel["split"]
    pipeline = SearchPipeline.from_config(cfg_path)
    pipeline.available("B1")  # the dense branch, which holds B2 here; stop before any CT-12 file
    b1_dir = Path(cfg["compare"]["b1_run"]) if cfg["compare"].get("b1_run") else latest_run(
        experiments, f"eval-b1-{split}-s{seed}")
    b1_record = json.loads((b1_dir / "run.json").read_text())
    data = load_eval_data(cfg, split, Path(eval_cfg["frozen_ledger"]))
    if b1_record["split_manifest_sha256"] != data.split_manifest_sha256:
        raise ValueError(f"B1 run {b1_dir.name} used another split manifest; rerun the E02 benchmark")
    hardware = probe()
    ctx = RunContext.start(experiments_root=experiments, capability="eval", name=f"b2-vs-b1-{split}", seed=seed,
                           config=cfg, config_file=str(cfg_path), tracker=tracker or "none", hardware=hardware,
                           command=[sys.executable, "-m", __spec__.name, *(argv or [])])
    assert pipeline.dense is not None
    model_m = read_manifest(model_dir(dcfg, Path(cfg.get("models_dir", "models"))))
    lines = run_protocol(pipeline, "B1", PROTOCOL, data, sel["top_k"], [pid for _, pid in pipeline.dense.keys])
    b2_path = write_per_query(per_query_path(ctx.run_dir, PROTOCOL, split), [{**ln, "system_id": "B2"} for ln in lines])
    b1_path = per_query_path(b1_dir, PROTOCOL, split)
    sources, categories = breakdown_inputs(cfg, data)
    context = {"split": split, "split_manifest_sha256": data.split_manifest_sha256, "seeds": [seed],
               "hardware": hardware, "positive_policy": t["positive_policy"], "w_s": t.get("w_s"),
               "multi_positive_form": t["multi_positive_form"],
               "revisions": {"B2": {"model_revision": pipeline.dense.manifest["model_revision"],
                                    "model_artifact_id": model_m["artifact_id"], "selected_step":
                                        model_m.get("selected_step"), "index_type": "flat_ip"},
                             "B1": {"run_id": b1_dir.name, "base_checkpoint_revision":
                                        b1_record.get("base_checkpoint_revision"), "index_type": "flat_ip"}},
               "command_and_config": {"command": ctx.record["command"], "config_sha256": config_sha256(cfg)},
               "index_ids": [pipeline.dense.manifest["index_id"], *b1_record.get("index_ids", [])],
               "model_artifact_ids": [model_m["artifact_id"]]}
    reports = compare_lines(
        {"system_id": "B2", "run_id": model_m["run_id"], "per_query_path": str(b2_path),
         "lines": read_per_query(b2_path)},
        {"system_id": "B1", "run_id": b1_dir.name, "per_query_path": str(b1_path), "lines": read_per_query(b1_path)},
        judged_lists(data.judgments, data.query_ids, JUDGED_VERSION[PROTOCOL]), context=context, eval_cfg=eval_cfg,
        label_sets=cfg["compare"]["label_sets"], experiments_root=experiments, sources=sources, categories=categories)
    first = reports[f"{PROTOCOL}/{next(iter(cfg['compare']['label_sets']))}"]
    gate = _gate(first)
    outcome = ("flat" if _includes_zero(gate) else "improved" if gate["ci95_low"] > 0 else "negative")
    (ctx.run_dir / "comparisons.md").write_text(render_comparisons([c for r in reports.values()
                                                                    for c in r["comparisons"]]))
    ctx.record.update(split_manifest_sha256=data.split_manifest_sha256, splits_read=data.splits_read,
                      per_query_outputs={"B2": str(b2_path), "B1": str(b1_path)},
                      base_checkpoint_revision=dcfg["revision"], b2_train_run_id=model_m["run_id"],
                      b1_run_id=b1_dir.name, pipeline_health=pipeline.health,
                      validation_metrics={k: {m: r["metrics"][m] for m in ANALYSED} for k, r in reports.items()})
    return ctx.finish(outcome=outcome, metrics=reports)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--experiments", default=Path("experiments"), type=Path)
    parser.add_argument("--tracker", default=None)
    args = parser.parse_args(argv)
    tracker = args.tracker or load_config(args.config).get("tracker", "none")
    try:
        print(f"run record: {compare(args.config, args.experiments, tracker, argv)}")
    except (IndexRefused, GateError, ReportError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
