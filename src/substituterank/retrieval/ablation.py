"""Hard-negative ablation (E03 story 3.3): config parity (E03-REQ-49) and experiment B vs A on validation P-B
with paired-bootstrap 95% CIs (E03-REQ-50).

Usage:
  python -m substituterank.retrieval.ablation --config configs/expb.yaml --a-run <A train run> --b-run <B train run>
      [--experiments experiments]

Both runs are B2-trainer runs; their stored validation per-query files (CT-12) of the selected checkpoint are compared.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from substituterank.common.config import config_sha256, load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.evaluation.eval_data import load_eval_data
from substituterank.evaluation.protocols import judged_lists, per_query_path, read_per_query
from substituterank.evaluation.report import ReportError, render_comparisons
from substituterank.evaluation.run_baselines import JUDGED_VERSION
from substituterank.retrieval import b2_report

PROTOCOL = "P-B"
NAMES = ("exp-B", "exp-A")
# Keys that may differ between experiments: the negative source and the output names, so B never overwrites A.
PARITY_FREE = ("negatives", "dense.artifact_id", "dense.index_id")
LIMITATIONS = ["recall is a judged-recall lower bound: unjudged products count as misses",
               "single seed per experiment; the seed set is shared (E03-REQ-49)",
               "BM25 negatives below the false-negative margin may still be unjudged substitutes"]
_MISSING = object()


class ParityError(ValueError):
    """Two experiment configs differ in a key besides the negative source."""


def _leaves(cfg: Any, prefix: str = "") -> Iterator[tuple[str, Any]]:
    if isinstance(cfg, dict) and cfg:
        for key, value in cfg.items():
            yield from _leaves(value, f"{prefix}{key}.")
    else:
        yield prefix.rstrip("."), cfg


def check_parity(cfg_a: dict[str, Any], cfg_b: dict[str, Any]) -> None:
    """Refuse when the configs differ outside `negatives` and the output names (E03-REQ-49)."""
    a, b = dict(_leaves(cfg_a)), dict(_leaves(cfg_b))
    free = [k for k in a.keys() | b.keys() if any(k == f or k.startswith(f + ".") for f in PARITY_FREE)]
    diff = sorted(k for k in a.keys() | b.keys() if k not in free and a.get(k, _MISSING) != b.get(k, _MISSING))
    if diff:
        raise ParityError(f"experiment configs differ outside the negative source in: {', '.join(diff)} "
                          "(E03-REQ-49); align them before training")


def check_seed_set(cfgs: list[dict[str, Any]]) -> list[int]:
    """E03-REQ-60: experiments A, B and C declare one shared `seeds` list of at least 3 seeds, holding each `seed`."""
    sets = [c.get("seeds") for c in cfgs]
    if any(s is None for s in sets):
        raise ParityError("every experiment config needs `seeds`, the one shared seed set (E03-REQ-60)")
    if any(s != sets[0] for s in sets):
        raise ParityError(f"experiment seed sets differ: {sets} (E03-REQ-60)")
    if len(set(sets[0])) < 3:
        raise ParityError(f"seed set {sets[0]} needs at least 3 distinct seeds (E03-REQ-60)")
    for c in cfgs:
        if c.get("seed") not in sets[0]:
            raise ParityError(f"seed {c.get('seed')} is not in the shared seed set {sets[0]}")
    return list(sets[0])


def _record(run: Path) -> dict[str, Any]:
    return json.loads((Path(run) / "run.json").read_text())


def compare_runs(cfg_path: Path, a_run: Path, b_run: Path, experiments: Path, tracker: str | None = None,
                 argv: list[str] | None = None) -> Path:
    """Experiment B (mined negatives) vs A (in-batch only): CT-13 P-B reports per label set (E03-REQ-50)."""
    cfg = load_config(cfg_path)
    eval_cfg = load_config(cfg["evaluation_config"])
    sel, t, seed = cfg["selection"], cfg["train"], int(cfg["seed"])
    a_run, b_run = Path(a_run).resolve(), Path(b_run).resolve()
    if a_run == b_run:
        raise ValueError("experiment A and B name the same run")
    rec = {"A": _record(a_run), "B": _record(b_run)}
    if not rec["B"].get("negative_set_sha256") or rec["A"].get("negative_set_sha256"):
        raise ValueError("--b-run must be a run with a mined negative set and --a-run one without")
    for name, r in rec.items():
        if r.get("outcome") != "success" or not r.get("selected_checkpoint"):
            raise ValueError(f"experiment {name} run {r['run_id']} has no selected checkpoint")
    data = load_eval_data(cfg, sel["split"], Path(eval_cfg["frozen_ledger"]))
    if {r["split_manifest_sha256"] for r in rec.values()} != {data.split_manifest_sha256}:
        raise ValueError("experiments A and B and this config do not share one split manifest")
    root = Path(os.path.commonpath([a_run, b_run]))  # pulled-back pod runs live in different launch folders
    rows = {}
    for system, run in zip(NAMES, (b_run, a_run)):
        path = per_query_path(run, PROTOCOL, sel["split"])
        rows[system] = {"system_id": system, "run_id": str(run.relative_to(root)), "per_query_path": str(path),
                        "lines": [{**ln, "system_id": system} for ln in read_per_query(path)]}
    hardware = probe()
    ctx = RunContext.start(experiments_root=experiments, capability="eval", name=f"expb-vs-expa-{sel['split']}",
                           seed=seed, config=cfg, config_file=str(cfg_path), tracker=tracker or "none",
                           hardware=hardware, command=[sys.executable, "-m", __spec__.name, *(argv or [])])
    sources, categories = b2_report.breakdown_inputs(cfg, data)
    context = {"split": sel["split"], "split_manifest_sha256": data.split_manifest_sha256, "seeds": [seed],
               "hardware": hardware, "positive_policy": t["positive_policy"], "w_s": t.get("w_s"),
               "multi_positive_form": t["multi_positive_form"],
               "revisions": {s: {"train_run_id": r["run_id"], "selected_checkpoint": r["selected_checkpoint"],
                                 "negative_source": r.get("negative_source") or "in_batch",
                                 "negative_set_sha256": r.get("negative_set_sha256")}
                             for s, r in zip(NAMES, (rec["B"], rec["A"]))},
               "command_and_config": {"command": ctx.record["command"], "config_sha256": config_sha256(cfg)},
               "index_ids": [r.get("index_id") for r in (rec["B"], rec["A"])],
               "model_artifact_ids": [r.get("model_artifact_id") for r in (rec["B"], rec["A"])]}
    question = (f"Do BM25 hard negatives (experiment B) beat in-batch negatives (experiment A) on "
                f"{sel['split']} {PROTOCOL}?")
    reports = b2_report.compare_lines(
        rows["exp-B"], rows["exp-A"], judged_lists(data.judgments, data.query_ids, JUDGED_VERSION[PROTOCOL]),
        context=context, eval_cfg=eval_cfg, label_sets=cfg["compare"]["label_sets"], experiments_root=root,
        sources=sources, categories=categories, names=NAMES, question=question, limitations=LIMITATIONS)
    gate = b2_report._gate(reports[f"{PROTOCOL}/{next(iter(cfg['compare']['label_sets']))}"])
    outcome = ("flat" if b2_report._includes_zero(gate) else "improved" if gate["ci95_low"] > 0 else "negative")
    ctx.run_dir.mkdir(parents=True, exist_ok=True)
    (ctx.run_dir / "comparisons.md").write_text(render_comparisons([c for r in reports.values()
                                                                    for c in r["comparisons"]]))
    ctx.record.update(split_manifest_sha256=data.split_manifest_sha256, splits_read=data.splits_read,
                      per_query_outputs={s: r["per_query_path"] for s, r in rows.items()},
                      a_train_run_id=rec["A"]["run_id"], b_train_run_id=rec["B"]["run_id"],
                      negative_set_sha256=rec["B"]["negative_set_sha256"],
                      validation_metrics={k: {m: r["metrics"][m] for m in b2_report.ANALYSED}
                                          for k, r in reports.items()})
    return ctx.finish(outcome=outcome, metrics=reports)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--a-run", required=True, type=Path, help="experiment A (B2) training run folder")
    parser.add_argument("--b-run", required=True, type=Path, help="experiment B training run folder")
    parser.add_argument("--experiments", default=Path("experiments"), type=Path)
    parser.add_argument("--tracker", default=None)
    args = parser.parse_args(argv)
    tracker = args.tracker or load_config(args.config).get("tracker", "none")
    try:
        run = compare_runs(args.config, args.a_run, args.b_run, args.experiments, tracker, argv)
    except (ReportError, ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"run record: {run}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
