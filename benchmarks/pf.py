"""P-F latency harness CLI (E06 story 1, CT-18, AD-22). Run on the quiet local serving machine only.

  uv run python -m benchmarks.pf trace  --config configs/pf.yaml                       # seeded validation trace
  uv run python -m benchmarks.pf run    --config configs/pf.yaml --experiment teacher_only
  uv run python -m benchmarks.pf report --config configs/pf.yaml --experiment rerank_k --runs <run_id> ...

`run` replays the trace once per variant on a fresh `SearchPipeline` (one run_id each: CT-11 in experiments/,
CT-18 in benchmarks/traces/), then writes the P-F report run (metrics.json + pf_table.md). `report` re-joins
finished runs after their `quality` sources are set. Imports only `substituterank.inference` (AD-2, E06-REQ-04).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from substituterank.inference.latency import (PFRefused, build_trace, load_config, rebuild_report, run_experiment,
                                              validation_queries)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["trace", "run", "report"])
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--experiment", default=None)
    parser.add_argument("--runs", nargs="+", default=None, help="variant run_ids for `report`")
    parser.add_argument("--experiments", default=Path("experiments"), type=Path)
    args = parser.parse_args(argv)
    command = [sys.executable, "-m", "benchmarks.pf", *argv]
    cfg = load_config(args.config)
    try:
        if args.command == "trace":
            queries, split_hash = validation_queries(cfg["data_config"])
            t = cfg["trace"]
            meta = build_trace(queries, int(t["seed"]), Path(t["file"]), n_queries=t.get("n_queries"),
                               split_manifest_sha256=split_hash)
            print(f"trace: {t['file']} sha256={meta['sha256']} n={meta['n_queries']} seed={meta['seed']}")
        elif args.experiment is None:
            parser.error(f"{args.command} needs --experiment")
        elif args.command == "run":
            out = run_experiment(args.config, args.experiment, experiments_root=args.experiments, argv=command)
            print(f"P-F report run: {out}")
        else:
            if not args.runs:
                parser.error("report needs --runs")
            out = rebuild_report(args.config, args.experiment, args.runs, experiments_root=args.experiments,
                                 argv=command)
            print(f"P-F report run: {out}")
    except PFRefused as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
