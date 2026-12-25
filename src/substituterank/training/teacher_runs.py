"""E04 story 2 teacher plan: several teacher runs in one process (one pod job) on one shared seed set.

Usage:
  python -m substituterank.training.teacher_runs --plan configs/teacher_pilots.yaml [--device cpu|cuda]
      [--platform local|runpod] [--experiments experiments] [--tracker none] [--check]

A plan names a base teacher config, one seed set and its runs; each run is a `set:` of config keys over the base
(seeds stay with the plan, E04-REQ-41). Each resolved config is written as `<run>-s<seed>.yaml` in the plan run
folder and trained with `train_reranker` (the mining_rounds pattern). Before any step the plan is checked:
every config passes the trainer check, focal loss comes after class weighting and balanced sampling (REQ-36) and
a full-rung run states every REQ-37 choice with a validation reason. `--check` stops there (no data, no model).
A failed run is kept as a row and the plan goes on (REQ-48); `drop_checkpoints` removes each run's raw
checkpoints after it ends (pod disk; the selected artifact stays in `models/<artifact_id>/`).
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

import yaml

from substituterank.common.config import load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.compute.guard import GuardError, check_ladder
from substituterank.training import train_reranker as tr
from substituterank.training.teacher_selection import (
    SelectionError,
    check_choices,
    check_focal_plan,
    check_head2_config,
)


def merge(base: dict[str, Any], over: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for key, value in (over or {}).items():
        out[key] = merge(out[key], value) if isinstance(value, dict) and isinstance(out.get(key), dict) else value
    return out


def plan_configs(plan: dict[str, Any]) -> list[tuple[str, int, dict[str, Any]]]:
    """(run name, seed, resolved config) in plan order, every rule checked before anything runs."""
    seeds = [int(s) for s in plan.get("seeds") or []]
    if not seeds:
        raise SelectionError("a teacher plan needs `seeds`, the one seed set of every run (E04-REQ-41)")
    base = load_config(plan["base_config"])
    out = []
    for run in plan["runs"]:
        if "seed" in (run.get("set") or {}):
            raise SelectionError(f"run {run['name']}: seeds come from the plan's one seed set (E04-REQ-41)")
        for seed in seeds:
            cfg = merge(base, run.get("set") or {})
            cfg.update(seed=seed, run_tag=run["name"],
                       plan={"name": plan["name"], "run": run["name"], "seeds": seeds, "choices": run.get("choices")})
            tr.check_config(cfg)
            check_head2_config(cfg)   # story 3: the E05 hand-off is named before any run
            if cfg["train"]["rung"] == "full":
                check_choices(cfg, run.get("choices"))
            out.append((run["name"], seed, cfg))
    check_focal_plan([c["loss"]["imbalance"] for _, _, c in out], {})
    return out


def run_plan(plan_path: Path, experiments: Path, *, device: str | None = None, platform: str | None = None,
             tracker: str | None = None, check: bool = False, train=tr.train) -> Path | None:
    plan = load_config(plan_path)
    configs = plan_configs(plan)
    for _, _, cfg in configs:
        check_ladder(cfg["train"], experiments)  # E04-REQ-28, also in --check
    if check:
        for name, seed, cfg in configs:
            print(f"ok: {name} seed {seed}: heads {cfg['heads']}, {cfg['loss']['imbalance']}, "
                  f"rung {cfg['train']['rung']}, fields {cfg['serialization']['fields']}")
        return None
    ctx = RunContext.start(experiments_root=experiments, capability="reranker", name=f"teacher-plan-{plan['name']}",
                           seed=configs[0][1], config=plan, config_file=str(plan_path), tracker="none",
                           hardware=probe(), command=[sys.executable, "-m", __spec__.name, "--plan", str(plan_path)])
    ctx.run_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    for name, seed, cfg in configs:
        path = ctx.run_dir / f"{name}-s{seed}.yaml"
        path.write_text(yaml.safe_dump(cfg, sort_keys=False))
        before = set(Path(experiments).glob("*-reranker-teacher-*/run.json"))
        error = None
        try:
            if cfg["loss"]["imbalance"] == "focal":   # REQ-36 again, on the results that exist now
                check_focal_plan(["focal"], {r["imbalance"]: r.get("validation_pc") for r in rows})
            train(path, experiments, device=device, platform=platform, tracker=tracker,
                  argv=["--config", str(path), *(["--device", device] if device else [])])
        except Exception as exc:  # noqa: BLE001 - kept as a failed row, the plan goes on
            error = f"{type(exc).__name__}: {exc}"
            ctx.log(f"{name} seed {seed} failed: {error}")
        records = set(Path(experiments).glob("*-reranker-teacher-*/run.json")) - before
        made = sorted(p.parent for p in records)
        record = json.loads((made[-1] / "run.json").read_text()) if made else {}
        if made and plan.get("drop_checkpoints"):
            shutil.rmtree(made[-1] / tr.CHECKPOINTS_DIR, ignore_errors=True)
        rows.append({"name": name, "seed": seed, "run_id": made[-1].name if made else None,
                     "outcome": record.get("outcome", "failed"), "error": error, "imbalance": cfg["loss"]["imbalance"],
                     "heads": cfg["heads"], "lambda_1": cfg["loss"]["lambda_1"], "lambda_2": cfg["loss"]["lambda_2"],
                     "rung": cfg["train"]["rung"],
                     "serialization_fields": cfg["serialization"]["fields"],
                     "validation_pc": record.get("validation_pc"), "selection_reason": record.get("selection_reason")})
        ctx.log(f"{name} seed {seed}: {rows[-1]['outcome']} ({rows[-1]['run_id']})")
    failed = [r for r in rows if r["outcome"] == "failed"]
    ctx.record.update(runs=rows, seeds=plan["seeds"], splits_read=["train", "validation"])
    ctx.finish(outcome="failed" if failed else "success", metrics={"runs": rows})
    if failed:
        raise RuntimeError(f"{len(failed)} of {len(rows)} plan runs failed: {[r['name'] for r in failed]}")
    return ctx.run_dir


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--experiments", type=Path, default=Path("experiments"))
    parser.add_argument("--device", default=None)
    parser.add_argument("--platform", default=None)
    parser.add_argument("--tracker", default=None)
    parser.add_argument("--check", action="store_true", help="check the plan only; no data, no model")
    args = parser.parse_args(argv)
    try:
        run_dir = run_plan(args.plan, args.experiments, device=args.device, platform=args.platform,
                           tracker=args.tracker, check=args.check)
    except (SelectionError, GuardError, ValueError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if run_dir:
        print(f"plan record: {run_dir / 'run.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
