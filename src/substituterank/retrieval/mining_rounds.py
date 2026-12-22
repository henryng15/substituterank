"""Experiment C mining rounds (E03 story 3.4; E03-REQ-51, REQ-55 … REQ-57).

Usage: python -m substituterank.retrieval.mining_rounds --config configs/expc.yaml [--experiments experiments]
           [--rung pilot] [--device cuda] [--tracker none]

Round r mines dense hard negatives plus verified constraint violations (`mine_negatives`, source `dense`) from the
index that round r-1's training run built; round 1 reads `negatives.previous_run`, experiment A's B2 run. It then
retrains the bi-encoder on that set (`train_biencoder`). After each round, the retrained model's validation P-B
Recall@100 and nDCG@10 are recomputed from its stored CT-12 file. At most `negatives.max_rounds` (≤ 3) rounds run.
A round that does not raise validation Recall@100 strictly stops the loop, and the previous round is kept (INV-2).
Each round's resolved config is written as `round-<r>.yaml` in the rounds run folder. The `-r1` tag in the
output names (`dense.index_id`, `dense.artifact_id`, `negatives.dir`) becomes `-r<r>`.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

from substituterank.common.config import load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.data_processing.split import read_split_manifest
from substituterank.evaluation.eval_data import data_dirs, load_eval_data
from substituterank.evaluation.protocols import judged_lists, per_query_path, read_per_query
from substituterank.evaluation.ranking import evaluate_ranking
from substituterank.evaluation.run_baselines import JUDGED_VERSION
from substituterank.retrieval import mine_negatives as mn
from substituterank.retrieval import train_biencoder as tb
from substituterank.retrieval.ablation import ParityError, check_parity

MAX_ROUNDS = 3                       # E03-REQ-55; TRAINING_PLAN §4.1 step 7
MEASURED = ("recall@100", "ndcg@10")  # E03-REQ-56
ROUND_TAG = re.compile(r"-r\d+(?=-|$)")


class RoundsError(ValueError):
    """The rounds config breaks the round cap or the round naming."""


def check_rounds(n: dict[str, Any]) -> int:
    rounds = n.get("max_rounds")
    if not isinstance(rounds, int) or not 1 <= rounds <= MAX_ROUNDS:
        raise RoundsError(f"negatives.max_rounds {rounds!r} must be 1 … {MAX_ROUNDS} (E03-REQ-55)")
    return rounds


def _with_round(name: str, r: int) -> str:
    if len(ROUND_TAG.findall(name)) != 1:
        raise RoundsError(f"{name!r} needs exactly one round tag such as -r1, so rounds never overwrite each other")
    return ROUND_TAG.sub(f"-r{r}", name)


def round_config(cfg: dict[str, Any], r: int, previous_run: str | Path) -> dict[str, Any]:
    """Round r's config: it mines `previous_run`'s index and writes round-tagged outputs."""
    n, d = cfg["negatives"], cfg["dense"]
    neg_dir = Path(n["dir"])
    return {**cfg, "dense": {**d, "index_id": _with_round(d["index_id"], r),
                             "artifact_id": _with_round(d["artifact_id"], r)},
            "negatives": {**n, "round": r, "previous_run": str(previous_run),
                          "dir": str(neg_dir.with_name(_with_round(neg_dir.name, r)))}}


def run_rounds(cfg: dict[str, Any], *, mine: Callable[[dict], Path], train: Callable[[dict], Path],
               measure: Callable[[Path], dict[str, float]], log: Callable[[str], None] = print) -> dict[str, Any]:
    """Mine → train → measure per round; stop when validation Recall@100 does not rise (E03-REQ-57)."""
    max_rounds = check_rounds(cfg["negatives"])
    previous, best, rounds = cfg["negatives"]["previous_run"], None, []
    for r in range(1, max_rounds + 1):
        rc = round_config(cfg, r, previous)
        mining_run = mine(rc)
        train_run = train(rc)
        values = measure(Path(train_run))
        entry = {"round": r, "previous_run": str(previous), "mining_run": str(mining_run),
                 "train_run": str(train_run), "negative_set": rc["negatives"]["dir"],
                 "index_id": rc["dense"]["index_id"], "validation": {m: values[m] for m in MEASURED}}
        rounds.append(entry)
        log(f"round {r}: validation {entry['validation']}")
        if best is not None and not entry["validation"]["recall@100"] > best["validation"]["recall@100"]:
            entry["stopped"] = (f"validation recall@100 {entry['validation']['recall@100']:.6f} is not above round "
                                f"{best['round']}'s {best['validation']['recall@100']:.6f}; round {best['round']} kept")
            log(entry["stopped"])
            break
        best, previous = entry, train_run
    assert best is not None
    reason = (f"max validation P-B recall@100 over rounds {[e['round'] for e in rounds]}, stopping at the first round "
              f"that does not raise it: round {best['round']} = {best['validation']['recall@100']:.6f}")
    return {"rounds": rounds, "selected_round": best["round"], "selected_train_run": best["train_run"],
            "selection_reason": reason}


def measure_run(run: Path, cfg: dict[str, Any], judged: dict[str, dict[str, str]], eval_cfg: dict[str, Any]
                ) -> dict[str, float]:
    """Validation Recall@100 and nDCG@10 of a training run's selected checkpoint, from its CT-12 file."""
    sel = cfg["selection"]
    lines = read_per_query(per_query_path(run, sel["protocol"], sel["split"]))
    metrics = evaluate_ranking(lines, judged, {**eval_cfg, "relevant_labels": list(sel["relevant_labels"])})["metrics"]
    return {m: metrics[m] for m in MEASURED}


def _stage(module: str, args: list[str]) -> Path:
    """Run one mining or training stage in its own process, so each round starts with the memory of a fresh
    process (the in-process chain of mine -> train -> select ran a 24 GB pod out of RAM, 2026-12-22).
    The stage's output is streamed through; its last `run record: <dir>` line names the run folder."""
    proc = subprocess.Popen([sys.executable, "-m", module, *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, bufsize=1)
    run_dir = None
    for line in proc.stdout:  # type: ignore[union-attr]
        sys.stdout.write(line)
        if line.startswith("run record: "):
            run_dir = Path(line.removeprefix("run record: ").strip())
    if proc.wait() != 0 or run_dir is None:
        raise RoundsError(f"{module} {' '.join(args)} exited with {proc.returncode}")
    return run_dir


def run(cfg_path: Path, experiments: Path, *, rung: str | None = None, device: str | None = None,
        tracker: str | None = None, argv: list[str] | None = None) -> Path:
    cfg = load_config(cfg_path)
    n = cfg.get("negatives") or {}
    if n.get("source") != "dense":
        raise RoundsError("mining rounds are experiment C's: negatives.source must be dense")
    check_rounds(n)
    round_config(cfg, 1, n.get("previous_run"))  # round tags present, before any work
    if n.get("parity_with"):
        check_parity(load_config(n["parity_with"]), cfg)
    eval_cfg = load_config(cfg["evaluation_config"])
    ledger = Path(eval_cfg["frozen_ledger"])
    _, manifest_path = data_dirs(cfg)
    split_m = read_split_manifest(manifest_path)
    if cfg["selection"]["split"] != "validation":
        raise RoundsError("rounds are measured on validation only (INV-2)")
    ctx = RunContext.start(experiments_root=experiments, capability="retrieval", name="expc-rounds",
                           seed=int(cfg["seed"]), config=cfg, config_file=str(cfg_path), tracker=tracker or "none",
                           hardware=probe(), command=[sys.executable, "-m", __spec__.name, *(argv or [])])
    ctx.record.update(split_manifest_sha256=split_m["split_manifest_sha256"], max_rounds=n["max_rounds"],
                      rung=rung or cfg["train"]["rung"])
    try:
        val = load_eval_data(cfg, "validation", ledger)
        judged = judged_lists(val.judgments, val.query_ids, JUDGED_VERSION[cfg["selection"]["protocol"]])
        ctx.run_dir.mkdir(parents=True, exist_ok=True)

        def write(rc: dict[str, Any]) -> Path:
            path = ctx.run_dir / f"round-{rc['negatives']['round']}.yaml"
            path.write_text(yaml.safe_dump(rc, sort_keys=False))
            return path

        common = ["--experiments", str(experiments), *(["--tracker", tracker] if tracker else [])]

        def mine(rc: dict[str, Any]) -> Path:
            return _stage(mn.__name__, ["--config", str(write(rc)), *common])

        def train(rc: dict[str, Any]) -> Path:
            return _stage(tb.__name__, ["--config", str(write(rc)), *common, *(["--rung", rung] if rung else []),
                                        *(["--device", device] if device else [])])

        summary = run_rounds(cfg, mine=mine, train=train, measure=lambda r: measure_run(r, cfg, judged, eval_cfg),
                             log=ctx.log)
        chosen = json.loads((Path(summary["selected_train_run"]) / "run.json").read_text())
        ctx.record.update(rounds=summary["rounds"], selected_round=summary["selected_round"],
                          selected_train_run=summary["selected_train_run"],
                          selected_checkpoint=f"round-{summary['selected_round']}/{chosen['selected_checkpoint']}",
                          selection_reason=summary["selection_reason"],
                          validation_metrics={f"round-{e['round']}": e["validation"] for e in summary["rounds"]},
                          model_artifact_id=chosen["model_artifact_id"], index_id=chosen["index_id"],
                          per_query_outputs=chosen["per_query_outputs"], splits_read=["train", "validation"])
        return ctx.finish(outcome="success", metrics=summary)
    except BaseException as exc:
        ctx.record["error"] = f"{type(exc).__name__}: {exc}"
        ctx.finish(outcome="failed")
        raise


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--experiments", default=Path("experiments"), type=Path)
    parser.add_argument("--tracker", default=None)
    parser.add_argument("--rung", choices=tb.RUNGS, default=None)
    parser.add_argument("--device", default=None, help="cpu | cuda | auto (default: train.device)")
    args = parser.parse_args(argv)
    tracker = args.tracker or load_config(args.config).get("tracker", "none")
    try:
        run_dir = run(args.config, args.experiments, rung=args.rung, device=args.device, tracker=tracker, argv=argv)
    except (RoundsError, ParityError, mn.NegativeSourceError, mn.MiningRecordError, tb.TrainConfigError,
            tb.SplitAccessError, tb.ChallengeLeakError, tb.NegativeSetError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"run record: {run_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
