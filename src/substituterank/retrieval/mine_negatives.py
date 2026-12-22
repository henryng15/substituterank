"""Experiment B negative miner (E03 story 3.3): BM25 hard negatives that pass the false-negative filters.

Usage: python -m substituterank.retrieval.mine_negatives --config configs/expb.yaml [--experiments experiments]

It mines exactly the train queries the B2 trainer samples under the same config and seed (INV-1). Candidates are the
top `negatives.top_k` rows of the B0 BM25 index named by its CT-10 manifest (E03-REQ-48). Per candidate, in order:
judged E or S is dropped (REQ-43); judged C or I is kept (REQ-42); an unjudged score above anchor - margin is dropped
(REQ-44, INV-9); an unjudged score below it follows `negatives.unjudged_below_margin` (keep | drop). The anchor is the
query's lowest-scoring sampled positive. The margin is chosen on validation (REQ-45, INV-2). The set is written with
its SHA-256 and the drop counts per reason (REQ-47). Queries are scored one at a time, so memory stays at the index
plus one score vector.
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

from substituterank.common.config import config_sha256, load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.data_processing.split import read_split_manifest
from substituterank.evaluation.eval_data import data_dirs, load_eval_data
from substituterank.evaluation.gates import check_run_record
from substituterank.evaluation.guard import FrozenSplitError
from substituterank.retrieval import train_biencoder as tb
from substituterank.retrieval.bm25 import BM25Index
from substituterank.retrieval.manifests import ManifestError, read_manifest, sha256_file, top_k_rows

SOURCES = {"bm25": "bm25"}           # negative source -> the CT-10 index_kind it must read (E03-REQ-48)
POLICIES = ("keep", "drop")          # unjudged candidates below the margin (story 3.3 open question)
SUITABLE, UNSUITABLE = ("E", "S"), ("C", "I")
MARGIN_METRIC = "youden_j"
CALLER = "negative_miner"
# query text -> (top-k candidates best first, score of any catalog product or None)
Ranked = Callable[[str], tuple[list[tuple[str, float]], Callable[[str], float | None]]]


class NegativeSourceError(ValueError):
    """The negatives config names an unknown source or an index of the wrong kind."""


class MiningRecordError(ValueError):
    """A mining run record lacks the margin, its validation reason or the set hash (E03-REQ-45)."""


def filter_candidates(candidates: list[tuple[str, float]], judged: dict[str, str], *, anchor: float, margin: float,
                      unjudged_below_margin: str) -> tuple[list[dict[str, Any]], Counter]:
    """Kept negatives in candidate order and drop counts per reason, for one query."""
    if unjudged_below_margin not in POLICIES:
        raise ValueError(f"negatives.unjudged_below_margin {unjudged_below_margin!r} is not one of {POLICIES}")
    kept, drops = [], Counter()
    for pid, score in candidates:
        label = judged.get(pid)
        if label in SUITABLE:
            drops["suitable_judged"] += 1
        elif label not in UNSUITABLE and score > anchor - margin:
            drops["false_negative_margin"] += 1
        elif label not in UNSUITABLE and unjudged_below_margin == "drop":
            drops["unjudged_below_margin"] += 1
        else:
            kept.append({"product_id": pid, "label": label, "score": round(float(score), 4)})
    return kept, drops


def margin_sweep(ranked: Ranked, queries: dict[str, str], judged: dict[str, dict[str, str]], *,
                 positive_labels: set[str], grid: list[float]) -> dict[float, float | None]:
    """Youden's J (TPR - FPR) per margin of "score > positive - margin" as a detector of judged-suitable products,
    over the other judged top-k candidates of each validation positive row; None without both classes."""
    counts = {m: [0, 0, 0, 0] for m in grid}  # flagged suitable, suitable, flagged unsuitable, unsuitable
    for q in sorted(queries):
        labels = judged.get(q, {})
        positives = sorted(p for p, label in labels.items() if label in positive_labels)
        if not positives:
            continue
        candidates, score_of = ranked(queries[q])
        seen = [(p, s, labels[p] in SUITABLE) for p, s in candidates if p in labels]
        for pos in positives:
            anchor = score_of(pos)
            if anchor is None:
                continue
            for p, s, suitable in seen:
                if p == pos:
                    continue
                for m, c in counts.items():
                    flagged = s > anchor - m
                    c[0 if suitable else 2] += flagged
                    c[1 if suitable else 3] += 1
    return {m: (c[0] / c[1] - c[2] / c[3]) if c[1] and c[3] else None for m, c in counts.items()}


def choose_margin(grid: list[float], evaluate: Callable[[float], float | None], *, metric: str
                  ) -> tuple[float, str, dict[float, float | None]]:
    """Highest validation metric wins; the smaller margin wins a tie (INV-2, E03-REQ-45)."""
    values = {m: evaluate(m) for m in grid}
    scored = [(v, -m) for m, v in values.items() if v is not None]
    if not scored:
        raise ValueError(f"no validation {metric} for any margin in {grid}")
    best_value, neg_margin = max(scored)
    margin = -neg_margin
    reason = (f"max validation {metric} of the false-negative margin rule over margins {sorted(grid)}: "
              f"margin {margin} = {best_value:.6f}")
    return margin, reason, values


def check_mining_record(record: dict[str, Any]) -> None:
    """E02's run-record gate plus the margin, its validation reason and the set hash (E03-REQ-45, REQ-47)."""
    check_run_record(record)
    for name in ("false_negative_margin", "selection_reason", "negative_set_sha256"):
        if record.get(name) is None:
            raise MiningRecordError(f"mining run record lacks {name}")
    if "validation" not in record["selection_reason"]:
        raise MiningRecordError("selection_reason must name the validation metric that chose the margin")


def check_queries(queries: dict[str, str], manifest_path: Path, freeze_manifest: Path | None) -> str:
    """Train split only (E03-REQ-41) and no challenge item (E03-REQ-46), before anything is written."""
    tb.check_train_only(sorted(queries), manifest_path)
    return tb.check_challenge(queries, freeze_manifest)


def mine_set(ranked: Ranked, queries: dict[str, str], positives: dict[str, list[str]],
             judged: dict[str, dict[str, str]], *, manifest_path: Path, freeze_manifest: Path | None, per_query: int,
             margin: float, unjudged_below_margin: str, out_dir: Path, meta: dict[str, Any]) -> dict[str, Any]:
    """Stream the negative set to `out_dir` (via a temp folder) and return its NEGATIVES.json metadata."""
    challenge = check_queries(queries, manifest_path, freeze_manifest)
    out_dir = Path(out_dir)
    tmp = out_dir.with_name(f".tmp-{out_dir.name}")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    drops, n_lines, n_negatives = Counter(), 0, 0
    with (tmp / tb.NEGATIVES_FILE).open("w") as fh:
        for q in sorted(queries):
            candidates, score_of = ranked(queries[q])
            anchors = [s for s in map(score_of, positives.get(q, [])) if s is not None]
            kept, dropped = filter_candidates(candidates, judged.get(q, {}), anchor=min(anchors, default=-math.inf),
                                              margin=margin, unjudged_below_margin=unjudged_below_margin)
            drops.update(dropped)
            if len(kept) > per_query:
                drops["per_query_cap"] += len(kept) - per_query
                kept = kept[:per_query]
            if kept:
                fh.write(json.dumps({"query_id": q, "negatives": kept}, sort_keys=True) + "\n")
                n_lines, n_negatives = n_lines + 1, n_negatives + len(kept)
    meta = {**meta, "file": tb.NEGATIVES_FILE, "sha256": sha256_file(tmp / tb.NEGATIVES_FILE),
            "false_negative_margin": margin, "unjudged_below_margin": unjudged_below_margin, "per_query": per_query,
            "anchor": "lowest-scoring sampled positive of the query", "n_queries": len(queries),
            "n_queries_with_negatives": n_lines, "n_negatives": n_negatives,
            "drop_counts": {k: v for k, v in sorted(drops.items()) if v}, "challenge_check": challenge}
    (tmp / tb.NEGATIVES_META).write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n")
    shutil.rmtree(out_dir, ignore_errors=True)
    tmp.rename(out_dir)
    return meta


def bm25_ranked(index: BM25Index, top_k: int) -> Ranked:
    def ranked(text: str):
        scores = index.scores(text)
        rows = top_k_rows(scores, top_k)
        return ([(index.keys[r][1], float(scores[r])) for r in rows],
                lambda pid: float(scores[index.row_of[pid]]) if pid in index.row_of else None)
    return ranked


def negative_source(cfg: dict[str, Any]) -> tuple[Path, dict[str, Any]]:
    """The index folder and CT-10 manifest for `negatives.source`; a wrong kind is refused (E03-REQ-48)."""
    n = cfg.get("negatives") or {}
    if n.get("source") not in SOURCES:
        raise NegativeSourceError(f"negatives.source {n.get('source')!r} is not built; only {sorted(SOURCES)}")
    for key in ("index_id", "dir", "top_k", "per_query", "margin_grid", "round"):
        if n.get(key) in (None, []):
            raise NegativeSourceError(f"negatives.{key} is unset")
    if n.get("unjudged_below_margin") not in POLICIES:
        raise NegativeSourceError(f"negatives.unjudged_below_margin must be one of {POLICIES}")
    directory = Path(cfg.get("indexes_dir", "indexes")) / n["index_id"]
    try:
        manifest = read_manifest(directory)
    except ManifestError as exc:
        raise NegativeSourceError(f"negatives.index_id {n['index_id']}: {exc}") from exc
    kind = SOURCES[n["source"]]
    if manifest.get("index_kind") != kind:
        raise NegativeSourceError(f"index {n['index_id']} has index_kind {manifest.get('index_kind')!r}; "
                                  f"negatives.source {n['source']} needs {kind}")
    return directory, manifest


def run(cfg_path: Path, experiments: Path, *, tracker: str | None = None, argv: list[str] | None = None) -> Path:
    """One mining run end to end; a CT-11 record is written whatever the outcome."""
    cfg = load_config(cfg_path)
    t, n = cfg["train"], cfg.get("negatives") or {}
    index_dir, index_m = negative_source(cfg)
    tb.validate_train_config(t)
    eval_cfg = load_config(cfg["evaluation_config"])
    ledger, seed = Path(eval_cfg["frozen_ledger"]), int(cfg["seed"])
    _, manifest_path = data_dirs(cfg)
    split_m = read_split_manifest(manifest_path)
    ctx = RunContext.start(experiments_root=experiments, capability="retrieval",
                           name=f"expb-mine-{n['source']}-r{n['round']}", seed=seed, config=cfg,
                           config_file=str(cfg_path), tracker=tracker or "none", hardware=probe(),
                           command=[sys.executable, "-m", __name__, *(argv or [])])
    ctx.record.update(split_manifest_sha256=split_m["split_manifest_sha256"], index_id=n["index_id"],
                      negative_source=n["source"], unjudged_below_margin=n["unjudged_below_margin"])
    try:
        # The trainer's own sample under this config and seed: the miner sees the queries B will train on.
        data = tb.build_train_data(tb.load_train_rows(cfg, manifest_path, ledger, caller=CALLER), lambda ids: {},
                                   t, seed)
        positives: dict[str, list[str]] = {}
        for q, p, _ in data.pairs:
            positives.setdefault(q, []).append(p)
        freeze = t.get("challenge_freeze_manifest") or split_m["splits"]["challenge"].get("freeze_manifest")
        freeze = Path(freeze) if freeze else None
        check_queries(data.queries, manifest_path, freeze)  # fail before the index loads
        ctx.log(f"{len(data.queries)} train queries, {len(data.pairs)} positive rows")
        ranked = bm25_ranked(BM25Index.load(index_dir), int(n["top_k"]))
        val = load_eval_data(cfg, "validation", ledger)
        us = val.judgments[val.judgments["product_locale"] == "us"]
        val_judged: dict[str, dict[str, str]] = {}
        for q, p, label in us[["query_id", "product_id", "esci_label"]].itertuples(index=False):
            val_judged.setdefault(q, {})[p] = label
        grid = [float(m) for m in n["margin_grid"]]
        positive_labels = {label for label, w in tb.label_weights(t).items() if w > 0}
        sweep = margin_sweep(ranked, val.queries, val_judged, positive_labels=positive_labels, grid=grid)
        margin, reason, values = choose_margin(grid, sweep.get, metric=MARGIN_METRIC)
        ctx.log(reason)
        meta = mine_set(ranked, data.queries, positives, data.judged, manifest_path=manifest_path,
                        freeze_manifest=freeze, per_query=int(n["per_query"]), margin=margin,
                        unjudged_below_margin=n["unjudged_below_margin"], out_dir=Path(n["dir"]),
                        meta={"round": int(n["round"]), "source": n["source"], "index_id": n["index_id"],
                              "index_id_map_sha256": index_m["id_map_sha256"],
                              "catalog_sha256": index_m["catalog_sha256"], "top_k": int(n["top_k"]),
                              "split_manifest_sha256": split_m["split_manifest_sha256"],
                              "selection_reason": reason, "run_id": ctx.record["run_id"],
                              "config_sha256": config_sha256(cfg)})
        ctx.record.update(false_negative_margin=margin, selection_reason=reason,
                          validation_metrics={MARGIN_METRIC: {str(m): v for m, v in values.items()}},
                          negative_set=str(n["dir"]), negative_set_sha256=meta["sha256"],
                          drop_counts=meta["drop_counts"], n_negatives=meta["n_negatives"],
                          n_queries=meta["n_queries"], n_queries_with_negatives=meta["n_queries_with_negatives"],
                          challenge_check=meta["challenge_check"], splits_read=["train", "validation"])
        check_mining_record(ctx.record)
        return ctx.finish(outcome="success", metrics={"negative_set": meta, MARGIN_METRIC: ctx.record[
            "validation_metrics"][MARGIN_METRIC]})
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
    args = parser.parse_args(argv)
    tracker = args.tracker or load_config(args.config).get("tracker", "none")
    try:
        run_dir = run(args.config, args.experiments, tracker=tracker, argv=argv)
    except (NegativeSourceError, MiningRecordError, tb.TrainConfigError, tb.SplitAccessError,
            tb.ChallengeLeakError, FrozenSplitError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"run record: {run_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
