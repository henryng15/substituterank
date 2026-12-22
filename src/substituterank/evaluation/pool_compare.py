"""Compare stored validation P-B runs across candidate pools with paired-bootstrap 95% CIs (CT-13).

Usage: python -m substituterank.evaluation.pool_compare --config configs/pool_b3.yaml [--experiments experiments]

Each entry of `runs` is a run folder whose `per_query/P-B-<split>.jsonl` was written by the SearchPipeline path
(the dense, RRF and B4-pool runs), so nothing is re-ranked here. Every run must hold the same split manifest and the
same query IDs, so each `pairs` row is a paired comparison over identical queries. The report also lists each run's
wall time and hardware, read from its run record. Validation only: this never reads a test split (INV-3).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from substituterank.common.config import config_sha256, load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.evaluation.eval_data import load_eval_data
from substituterank.evaluation.protocols import judged_lists, per_query_path, read_per_query
from substituterank.evaluation.report import ReportError, build_report, render_comparisons
from substituterank.evaluation.run_baselines import COMPARED, JUDGED_VERSION
from substituterank.retrieval.b2_report import evaluate_systems, pair_comparison

PROTOCOL = "P-B"


def load_rows(runs: dict[str, str], split: str, split_hash: str) -> dict[str, dict[str, Any]]:
    """{system: {system_id, run_id, per_query_path, lines, record}}; refuses runs on another split or query set."""
    rows: dict[str, dict[str, Any]] = {}
    for name, run in runs.items():
        if not run:
            raise ReportError(f"runs.{name} is not set")
        record = json.loads((Path(run) / "run.json").read_text())
        if record.get("split_manifest_sha256") != split_hash:
            raise ReportError(f"runs.{name} ({Path(run).name}) used another split manifest")
        path = per_query_path(Path(run), PROTOCOL, split)
        rows[name] = {"system_id": name, "run_id": record["run_id"], "per_query_path": str(path),
                      "lines": read_per_query(path), "record": record}
    qsets = {name: {ln["query_id"] for ln in r["lines"]} for name, r in rows.items()}
    first = next(iter(qsets.values()))
    if any(q != first for q in qsets.values()):
        raise ReportError(f"runs rank different query sets: { {n: len(q) for n, q in qsets.items()} }")
    return rows


def runtime(record: dict[str, Any]) -> dict[str, Any]:
    hw = record.get("hardware") or {}
    gpu = (hw.get("gpu") or {}).get("name") if isinstance(hw.get("gpu"), dict) else None
    return {"run_id": record["run_id"], "wall_seconds": record.get("wall_seconds"),
            "device": gpu or hw.get("cpu_model"), "platform": (record.get("compute") or {}).get("platform")}


def compare(cfg_path: Path, experiments: Path, tracker: str | None = None, argv: list[str] | None = None) -> Path:
    cfg = load_config(cfg_path)
    eval_cfg = load_config(cfg["evaluation_config"])
    split = cfg.get("split", "validation")
    if split != "validation":
        raise ReportError("pool_compare reads validation only (INV-3)")
    data = load_eval_data(cfg, split, Path(eval_cfg["frozen_ledger"]))
    rows = load_rows(cfg["runs"], split, data.split_manifest_sha256)
    pairs = [tuple(p) for p in cfg["pairs"]]
    unknown = sorted({s for p in pairs for s in p} - set(rows))
    if unknown:
        raise ReportError(f"pairs name systems without a run: {unknown}")
    hardware = probe()
    ctx = RunContext.start(experiments_root=experiments, capability="eval", name=f"{cfg['name']}-{split}",
                           seed=int(cfg["seed"]), config=cfg, config_file=str(cfg_path), tracker=tracker or "none",
                           hardware=hardware, command=[sys.executable, "-m", __spec__.name, *(argv or [])])
    judged = judged_lists(data.judgments, data.query_ids, JUDGED_VERSION[PROTOCOL])
    prov = {s: {"protocol": PROTOCOL, "system_id": s, "run_ids": [r["run_id"]], "per_query_path": r["per_query_path"]}
            for s, r in rows.items()}
    fields = {"question": cfg["question"], "split_manifest_sha256": data.split_manifest_sha256,
              "revisions": {s: {"run_id": r["run_id"], "index_ids": r["record"].get("index_ids")}
                            for s, r in rows.items()},
              "command_and_config": {"command": ctx.record["command"], "config_sha256": config_sha256(cfg)},
              "seeds": [int(cfg["seed"])], "hardware": hardware, "decision": "pending",
              "limitations": list(cfg.get("limitations") or [])}
    reports, comparisons_all = {}, []
    for name, labels in cfg["label_sets"].items():
        res, metrics = evaluate_systems({s: {"lines": r["lines"]} for s, r in rows.items()}, judged, eval_cfg,
                                        labels, {}, {})
        comparisons = [c for a, b in pairs for metric in COMPARED[PROTOCOL]
                       if (c := pair_comparison(res, prov, a, b, metric, fields=fields, metrics=metrics,
                                                eval_cfg=eval_cfg, experiments_root=experiments,
                                                label_set=name)) is not None]
        header = {"protocol": PROTOCOL, "question": cfg["question"], "systems": list(rows), "split": split,
                  "split_manifest_sha256": data.split_manifest_sha256,
                  "run_ids": [r["run_id"] for r in rows.values()], "seeds": fields["seeds"], "hardware": hardware,
                  "n_queries": len(data.query_ids), "evidence_label": "MEASURED",
                  "judgment_version": JUDGED_VERSION[PROTOCOL],
                  "per_query_paths": {s: r["per_query_path"] for s, r in rows.items()},
                  "index_ids": list(dict.fromkeys(i for r in rows.values()
                                                  for i in r["record"].get("index_ids") or [])),
                  "limitations": fields["limitations"]}
        reports[f"{PROTOCOL}/{name}"] = build_report(header, metrics, comparisons=comparisons)
        comparisons_all += comparisons
    ctx.run_dir.mkdir(parents=True, exist_ok=True)
    (ctx.run_dir / "comparisons.md").write_text(render_comparisons(comparisons_all))
    ctx.record.update(split_manifest_sha256=data.split_manifest_sha256, splits_read=data.splits_read,
                      per_query_outputs={s: r["per_query_path"] for s, r in rows.items()},
                      runtime={s: runtime(r["record"]) for s, r in rows.items()},
                      selected_checkpoint=None, selection_reason="no selection: comparison of stored runs")
    return ctx.finish(outcome="success", metrics=reports)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--experiments", default=Path("experiments"), type=Path)
    parser.add_argument("--tracker", default=None)
    args = parser.parse_args(argv)
    try:
        print(f"run record: {compare(args.config, args.experiments, args.tracker, argv)}")
    except ReportError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
