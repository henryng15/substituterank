"""A/B/C hard-negative ablation report (E03 story 3.4; E03-REQ-58 … REQ-64, REQ-80; OKR-1, OKR-2).

Usage:
  python -m substituterank.retrieval.abc_report --config configs/expc.yaml --a-run <A train run>
      --b-run <B train run> --c-run <C rounds run or train run> --b1-run <eval-b1-validation run>
      [--b-config configs/expb.yaml] [--experiments experiments]

The report compares experiments A (in-batch negatives, B2), B (BM25 negatives) and C (dense negatives plus
verified violations, B3: the rounds run's selected round). It uses the stored validation P-B per-query files and
gives paired-bootstrap 95% CIs for B−A, C−A and C−B on every compared P-B metric (Recall@10/50/100, MRR,
nDCG@10/20, MAP). The S2 exit gate compares A (B2) and C (B3) with B1 on Recall@100. When neither gain's CI lies
above zero, the report carries an error analysis by rule category and ESCI source bucket. Every experiment row is
kept with its outcome. The official-test, unseen-product and challenge-set columns stay `pending` until E02's S6
opening and E05's frozen set (INV-3, AD-7). Each comparison's `decision` stays null until the owner writes keep or
drop.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from substituterank.common.config import config_sha256, load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.evaluation.eval_data import load_eval_data
from substituterank.evaluation.guard import FrozenSplitError
from substituterank.evaluation.protocols import judged_lists, per_query_path, read_per_query
from substituterank.evaluation.report import ReportError, build_report, render_comparisons
from substituterank.evaluation.run_baselines import COMPARED, JUDGED_VERSION
from substituterank.retrieval import b2_report as b2
from substituterank.retrieval.ablation import ParityError, check_seed_set

PROTOCOL, GATE_METRIC = "P-B", "recall@100"
EXPERIMENTS = ("exp-A", "exp-B", "exp-C")
SYSTEMS = (*EXPERIMENTS, "B1")
PAIRS = [("exp-B", "exp-A"), ("exp-C", "exp-A"), ("exp-C", "exp-B")]  # delta = a - b (E03-REQ-58, REQ-59)
GATE_PAIRS = [("exp-A", "B1"), ("exp-C", "B1")]                       # S2 exit: B2 or B3 over B1 (E03-REQ-61)
OUTCOME_VS = {"exp-A": "B1", "exp-B": "exp-A", "exp-C": "exp-A"}       # each row's outcome, on Recall@100
OUTCOMES = ("improved", "flat", "negative", "failed")
HELD_OUT = {"P-A/test_official": "test_official", "P-E/test_unseen_product": "test_unseen_product",
            "P-D/challenge": "challenge"}
NEGATIVES = {"exp-A": None, "exp-B": "bm25", "exp-C": "dense"}
LIMITATIONS = ["recall is a judged-recall lower bound: unjudged products count as misses",
               "mined negatives below the false-negative margin may still be unjudged substitutes",
               "constraint states come from the rules-v0 extractors; Unknown candidates were dropped, not mined"]


def _outcome(entry: dict[str, Any] | None) -> str:
    if entry is None:
        return "flat"
    return "improved" if entry["ci95_low"] > 0 else "negative" if entry["ci95_high"] < 0 else "flat"


def check_abc_report(report: dict[str, Any]) -> None:
    """E03-REQ-61 … REQ-64 on a built report."""
    if report.get("recall_is_lower_bound") is not True:
        raise ReportError("P-B report must mark recall as a lower bound")
    rows = {r["system_id"]: r for r in report.get("rows") or []}
    for s in EXPERIMENTS:
        if s not in rows or rows[s].get("outcome") not in OUTCOMES:
            raise ReportError(f"experiment row {s} is missing or has no outcome in {OUTCOMES} (E03-REQ-64)")
    for c in report["comparisons"]:
        absent = [k for k in ("win_examples", "loss_examples", "limitations", "decision") if k not in c]
        if absent:
            raise ReportError(f"comparison {c['system_a']} - {c['system_b']} {c['metric']} lacks {absent} (E03-REQ-62)")
    for column in HELD_OUT:
        if report.get("held_out", {}).get(column, {}).get("status") not in ("pending", "filled"):
            raise ReportError(f"held-out column {column} must read pending until it is opened (E03-REQ-63)")
    if not report["s2_gate"]["passed"] and not report.get("error_analysis"):
        raise ReportError("no paired 95% CI of B2's or B3's Recall@100 gain over B1 excludes zero: the report needs "
                          "an error analysis by category and source bucket (E03-REQ-61)")


def fill_held_out(report: dict[str, Any], column: str, run_record: dict[str, Any]) -> dict[str, Any]:
    """A held-out column is filled only from a run that opened its frozen split through the evaluator (AD-7)."""
    split = HELD_OUT[column]
    if not any(o.get("split") == split for o in run_record.get("frozen_openings") or []):
        raise FrozenSplitError(f"{column}: run {run_record.get('run_id')} did not open frozen split {split} through "
                               "the evaluator (AD-7, INV-3); the column stays pending")
    return {**report, "held_out": {**report["held_out"], column: {"status": "filled", "run_id": run_record["run_id"]}}}


def build_abc(rows: dict[str, dict[str, Any]], judged: dict[str, dict[str, str]], *, context: dict[str, Any],
              eval_cfg: dict[str, Any], label_sets: dict[str, list[str]], experiments_root: Path,
              sources: dict[str, str], categories: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """One CT-13 P-B A/B/C report per label set. Rows are {system_id, run_id, per_query_path, lines, seeds};
    `lines: None` marks a failed experiment, kept as a row with outcome `failed`."""
    missing = [s for s in SYSTEMS if s not in rows]
    if missing:
        raise ReportError(f"A/B/C report lacks row(s) {missing}: every experiment row is kept, negative and failed "
                          "ones included (E03-REQ-64), and B1 is needed for the S2 gate")
    ok = {s: rows[s] for s in SYSTEMS if rows[s].get("lines") is not None}
    if "B1" not in ok:
        raise ReportError("B1's per-query file is required for the S2 exit gate (E03-REQ-61)")
    prov = {s: {"protocol": PROTOCOL, "system_id": s, "run_ids": [r["run_id"]], "per_query_path": r["per_query_path"]}
            for s, r in ok.items()}
    seeds = sorted({x for r in rows.values() for x in r.get("seeds") or []})
    question = (f"Does constraint-aware mining (C) help beyond semantic closeness (B) and in-batch negatives (A) on "
                f"{context['split']} {PROTOCOL}?")
    fields = {"question": question, "split_manifest_sha256": context["split_manifest_sha256"],
              "revisions": context["revisions"], "command_and_config": context["command_and_config"], "seeds": seeds,
              "hardware": context["hardware"], "decision": "pending", "limitations": LIMITATIONS}  # null below
    reports = {}
    for name, labels in label_sets.items():
        res, metrics = b2.evaluate_systems(ok, judged, eval_cfg, labels, sources, categories)
        comparisons = []
        for sa, sb in PAIRS + GATE_PAIRS:
            for metric in (COMPARED[PROTOCOL] if (sa, sb) in PAIRS else [GATE_METRIC]):
                if sa in ok and sb in ok and (c := b2.pair_comparison(
                        res, prov, sa, sb, metric, fields=fields, metrics=metrics, eval_cfg=eval_cfg,
                        experiments_root=experiments_root, label_set=name)) is not None:
                    c.update(decision=None, win_examples=c["error_examples"]["wins"],
                             loss_examples=c["error_examples"]["losses"])
                    comparisons.append(c)
        by = {(c["system_a"], c["system_b"], c["metric"]): c for c in comparisons}
        table = []
        for s in EXPERIMENTS:
            r, row_seeds = rows[s], list(rows[s].get("seeds") or [])
            limits = list(LIMITATIONS)
            if len(row_seeds) < 3:
                limits.append(f"single seed {row_seeds}: fewer than 3 seeds ran, so seed variance is not measured "
                              "(E03-REQ-80)")
            table.append({"system_id": s, "run_id": r["run_id"], "per_query_path": r.get("per_query_path"),
                          "negative_source": NEGATIVES[s], "seeds": row_seeds, "outcome_vs": OUTCOME_VS[s],
                          "outcome": _outcome(by.get((s, OUTCOME_VS[s], GATE_METRIC))) if s in ok else "failed",
                          "metrics": {m: v[s] for m, v in metrics.items() if m != "relevant_labels"} if s in ok
                          else None, "limitations": limits})
        gate = [by[k] for k in ((sa, sb, GATE_METRIC) for sa, sb in GATE_PAIRS) if k in by]
        header = {"protocol": PROTOCOL, "question": question, "systems": list(ok), "split": context["split"],
                  "split_manifest_sha256": context["split_manifest_sha256"],
                  "run_ids": [r["run_id"] for r in ok.values()], "seeds": seeds, "hardware": context["hardware"],
                  "n_queries": len(ok["B1"]["lines"]), "evidence_label": "MEASURED",
                  "judgment_version": JUDGED_VERSION[PROTOCOL],
                  "per_query_paths": {s: r["per_query_path"] for s, r in ok.items()},
                  "positive_policy": context["positive_policy"], "w_s": context.get("w_s"),
                  "multi_positive_form": context.get("multi_positive_form"), "limitations": list(LIMITATIONS),
                  **{k: context[k] for k in ("index_ids", "model_artifact_ids") if k in context}}
        report = build_report(header, metrics, comparisons=comparisons)
        report.update(rows=table, held_out={column: {"status": "pending"} for column in HELD_OUT},
                      s2_gate={"metric": GATE_METRIC, "passed": any(c["ci95_low"] > 0 for c in gate),
                               "comparisons": [{k: c[k] for k in ("system_a", "system_b", "delta", "ci95_low",
                                                                  "ci95_high")} for c in gate]})
        if not report["s2_gate"]["passed"]:
            report["error_analysis"] = {f"{sa} vs B1": b2.error_analysis(res[sa], res["B1"], (sa, "B1"))
                                        for sa, _ in GATE_PAIRS if sa in ok}
        check_abc_report(report)
        reports[f"{PROTOCOL}/{name}"] = report
    return reports


def _train_run(run: Path) -> tuple[Path, dict[str, Any]]:
    """A training run folder and record; a rounds run resolves to its selected round's training run, looked up
    beside the rounds run first (a pod run pulled back under `<pod job>/pod/experiments/`)."""
    record = json.loads((Path(run) / "run.json").read_text())
    if record.get("selected_train_run"):
        selected = Path(record["selected_train_run"])
        beside = Path(run).parent / selected.name
        run = beside if (beside / "run.json").is_file() else selected
        record = json.loads((run / "run.json").read_text())
    return Path(run).resolve(), record


def compare(cfg_path: Path, runs: dict[str, Path], experiments: Path, *, b_config: Path, tracker: str | None = None,
            argv: list[str] | None = None) -> Path:
    cfg = load_config(cfg_path)
    eval_cfg = load_config(cfg["evaluation_config"])
    t, split = cfg["train"], cfg["selection"]["split"]
    check_seed_set([load_config(cfg["negatives"]["parity_with"]), load_config(b_config), cfg])  # E03-REQ-60
    resolved = {s: _train_run(runs[s]) for s in EXPERIMENTS}
    resolved["B1"] = (Path(runs["B1"]).resolve(), json.loads((Path(runs["B1"]) / "run.json").read_text()))
    for s in EXPERIMENTS:
        source = resolved[s][1].get("negative_source")
        if source != NEGATIVES[s]:
            raise ValueError(f"{s} run {resolved[s][1]['run_id']} has negative_source {source!r}, not {NEGATIVES[s]!r}")
    data = load_eval_data(cfg, split, Path(eval_cfg["frozen_ledger"]))
    if {r["split_manifest_sha256"] for _, r in resolved.values()} != {data.split_manifest_sha256}:
        raise ValueError("experiments A, B, C, B1 and this config do not share one split manifest")
    root = Path(os.path.commonpath([p for p, _ in resolved.values()]))
    rows = {}
    for s, (run, record) in resolved.items():
        path = per_query_path(run, PROTOCOL, split)
        failed = s != "B1" and (record.get("outcome") != "success" or not path.is_file())
        rows[s] = {"system_id": s, "run_id": str(run.relative_to(root)), "seeds": [record["seed"]],
                   "per_query_path": None if failed else str(path),
                   "lines": None if failed else [{**ln, "system_id": s} for ln in read_per_query(path)]}
    hardware = probe()
    ctx = RunContext.start(experiments_root=experiments, capability="eval", name=f"abc-{split}", seed=int(cfg["seed"]),
                           config=cfg, config_file=str(cfg_path), tracker=tracker or "none", hardware=hardware,
                           command=[sys.executable, "-m", __spec__.name, *(argv or [])])
    sources, categories = b2.breakdown_inputs(cfg, data)
    context = {"split": split, "split_manifest_sha256": data.split_manifest_sha256, "hardware": hardware,
               "positive_policy": t["positive_policy"], "w_s": t.get("w_s"), "multi_positive_form": t["multi_positive_form"],
               "revisions": {s: {"run_id": r["run_id"], "selected_checkpoint": r.get("selected_checkpoint"),
                                 "negative_source": r.get("negative_source"),
                                 "negative_set_sha256": r.get("negative_set_sha256")} for s, (_, r) in resolved.items()},
               "command_and_config": {"command": ctx.record["command"], "config_sha256": config_sha256(cfg)},
               "index_ids": [r.get("index_id") for _, r in resolved.values()],
               "model_artifact_ids": [r.get("model_artifact_id") for _, r in resolved.values()]}
    judged = judged_lists(data.judgments, data.query_ids, JUDGED_VERSION[PROTOCOL])
    reports = build_abc(rows, judged, context=context, eval_cfg=eval_cfg, label_sets=cfg["compare"]["label_sets"],
                        experiments_root=root, sources=sources, categories=categories)
    first = reports[f"{PROTOCOL}/{next(iter(cfg['compare']['label_sets']))}"]
    ctx.run_dir.mkdir(parents=True, exist_ok=True)
    (ctx.run_dir / "comparisons.md").write_text(render_comparisons([c for r in reports.values()
                                                                    for c in r["comparisons"]]))
    ctx.record.update(split_manifest_sha256=data.split_manifest_sha256, splits_read=data.splits_read,
                      per_query_outputs={s: r["per_query_path"] for s, r in rows.items()},
                      train_run_ids={s: r["run_id"] for s, (_, r) in resolved.items()},
                      bootstrap_seed=int(eval_cfg["bootstrap_seed"]), s2_gate=first["s2_gate"],
                      validation_metrics={k: {r["system_id"]: r["metrics"] for r in rep["rows"]}
                                          for k, rep in reports.items()})
    row_c = next(r for r in first["rows"] if r["system_id"] == "exp-C")
    return ctx.finish(outcome=row_c["outcome"], metrics=reports)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", required=True, type=Path, help="experiment C config (configs/expc.yaml)")
    parser.add_argument("--b-config", default=Path("configs/expb.yaml"), type=Path)
    for flag, s in (("--a-run", "exp-A"), ("--b-run", "exp-B"), ("--c-run", "exp-C"), ("--b1-run", "B1")):
        parser.add_argument(flag, required=True, type=Path, dest=s.replace("-", "_"))
    parser.add_argument("--experiments", default=Path("experiments"), type=Path)
    parser.add_argument("--tracker", default=None)
    args = parser.parse_args(argv)
    runs = {s: getattr(args, s.replace("-", "_")) for s in SYSTEMS}
    tracker = args.tracker or load_config(args.config).get("tracker", "none")
    try:
        run = compare(args.config, runs, args.experiments, b_config=args.b_config, tracker=tracker, argv=argv)
    except (ReportError, ParityError, ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"run record: {run}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
