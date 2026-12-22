"""Constraint training set for E04's Head 2 (TRAINING_PLAN §5.3; E05-REQ-64 … REQ-69; INV-2, INV-4, INV-10).

Usage: python -m substituterank.constraints.training_set --config configs/challenge.yaml

Rows come only from CT-04 `train` queries that the rule extractor parses with at least one hard
constraint. A `pair` row holds the CT-06 parse, the product's CT-07 rows and the CT-08 result (the weak
label). A `counterfactual` row links the two pair rows of one query whose products differ in exactly one
attribute, one satisfied and one violated. Every (query, product) pair of any frozen challenge version is
dropped. Output: JSONL under git-ignored `data/processed/`, never under `data/challenge_sets/`.
OQ-6 (E04's hand-off format and confidence cut-off) is open; rule rows carry no confidence, so no cut-off
is applied yet.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import pandas as pd

from substituterank.common.config import load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.constraints.challenge import find_pairs, hard_constraints, read_parquet, split_ids, store_rows
from substituterank.constraints.evaluator import evaluate
from substituterank.constraints.freeze import challenge_pairs, check_pointer
from substituterank.constraints.query_rules import parse_query
from substituterank.constraints.schema import load_registry
from substituterank.data_processing.leakage import check_unseen_products
from substituterank.data_processing.split import normalize_query, read_split_manifest

REPO_ROOT = Path(__file__).resolve().parents[3]


class TrainingSetError(ValueError):
    """The training set would touch a challenge pair or a tracked path; nothing is written."""


def _parsed(query: str, registry: dict[str, Any]) -> dict[str, Any] | None:
    parsed = parse_query(query, registry=registry)
    return parsed if parsed["parse_status"] == "parsed" and hard_constraints(parsed) else None


HANDOFF_SCHEMA_VERSION = 1  # OQ-6 v1: one pair-level weak label per (query, product) for E04's Head 2


def pair_label(result: dict[str, Any]) -> str | None:
    """Pair-level weak label of a CT-08 result: violated if any hard check is, else unknown if any is, else
    satisfied; None without hard checks. No confidence cut-off (OQ-6 v1)."""
    if not result["constraints"]:
        return None
    return "violated" if result["n_violated"] else "unknown" if result["n_unknown"] else "satisfied"


def build_rows(examples: pd.DataFrame, rows_by_pid: dict[str, list[dict]], *, train_ids: Iterable,
               banned_pairs: set[tuple[str, str]], max_pairs: int = 3, registry: dict[str, Any] | None = None
               ) -> tuple[list[dict], dict[str, Any]]:
    """Pair and counterfactual rows from the train queries of `examples` (query_id, query, product_id)."""
    registry = registry or load_registry()
    train = {str(q) for q in train_ids}
    ex = examples.assign(query_id=examples["query_id"].astype(str))
    ex = ex[ex["query_id"].isin(train)].drop_duplicates(["query_id", "product_id"])
    rows: list[dict] = []
    excluded = parsed_queries = 0
    for qid, group in ex.groupby("query_id", sort=True):
        query = group["query"].iloc[0]
        parsed = _parsed(query, registry)
        if parsed is None:
            continue
        parsed_queries += 1
        norm, kept = normalize_query(query), []
        for pid in group["product_id"]:
            if (norm, pid) in banned_pairs:  # INV-10
                excluded += 1
                continue
            attrs = rows_by_pid.get(pid, [])
            result = evaluate(parsed, attrs, pid, registry=registry)
            kept.append({"row_id": f"ctr-{qid}-{pid}", "kind": "pair", "query_id": qid, "query": query,
                         "product_id": pid, "parse": parsed, "attributes": attrs, "result": result,
                         "constraint_label": pair_label(result)})
        rows += kept
        hard = hard_constraints(parsed)
        states = {r["product_id"]: [str(c["state"]) for c in r["result"]["constraints"]] for r in kept}
        for a, b in find_pairs(hard, states, rows_by_pid, sorted(states), limit=max_pairs):
            key = hashlib.sha256(f"{qid}|{a}|{b}".encode()).hexdigest()[:10]
            rows.append({"row_id": f"cf-train-{key}", "kind": "counterfactual", "query_id": qid, "query": query,
                         "attribute": next(c["attribute"] for c, s in zip(hard, states[b]) if s == "violated"),
                         "item_ids": [f"ctr-{qid}-{a}", f"ctr-{qid}-{b}"], "product_ids": [a, b],
                         "states": ["satisfied", "violated"]})
    pairs = [r for r in rows if r["kind"] == "pair"]
    stats = {"n_train_queries": int(ex["query_id"].nunique()), "n_train_queries_parsed": parsed_queries,
             "n_pair_rows": len(pairs), "n_counterfactual_rows": len(rows) - len(pairs),
             "n_challenge_pairs_excluded": excluded,
             "n_eligible": sum(r["result"]["eligible"] for r in pairs),
             "state_counts": dict(Counter(str(c["state"]) for r in pairs for c in r["result"]["constraints"]))}
    return rows, stats


def check_training_rows(rows: list[dict], unseen_ids: Iterable[str], *, banned_pairs: set | None = None,
                        challenge_item_ids: set[str] | None = None) -> None:
    """INV-4 (LeakageError naming the product) and INV-10 (TrainingSetError naming the pair or id)."""
    pids = [r["product_id"] for r in rows if "product_id" in r] + [p for r in rows for p in r.get("product_ids", [])]
    check_unseen_products(unseen_ids, training_product_ids=pids)
    if banned_pairs:
        hits = sorted({(normalize_query(r["query"]), r["product_id"]) for r in rows if r.get("kind") == "pair"}
                      & banned_pairs)
        if hits:
            raise TrainingSetError(f"challenge pair(s) {hits} in the constraint training set (INV-10)")
    if challenge_item_ids and (clash := sorted({r["row_id"] for r in rows} & challenge_item_ids)):
        raise TrainingSetError(f"training row id(s) {clash} equal challenge item ids")


def check_output_path(path: Path, repo_root: Path = REPO_ROOT) -> None:
    """E05-REQ-68: never under data/challenge_sets/; inside the repository only on a git-ignored path."""
    path, repo = Path(path).resolve(), Path(repo_root).resolve()
    if path.is_relative_to(repo / "data" / "challenge_sets"):
        raise TrainingSetError(f"{path} is inside data/challenge_sets/ (tracked, reviewed items only)")
    if path.is_relative_to(repo):
        rel = path.relative_to(repo)
        if subprocess.run(["git", "check-ignore", "-q", str(rel)], cwd=repo, check=False).returncode != 0:
            raise TrainingSetError(f"{rel} is not git-ignored; the training set holds ESCI text")


def write_rows(path: Path, rows: list[dict]) -> str:
    check_output_path(path)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as fh:
        for r in rows:
            fh.write(json.dumps(r, sort_keys=True, default=str) + "\n")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", type=Path, default=Path("configs/challenge.yaml"))
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--experiments", type=Path, default=Path("experiments"))
    args = parser.parse_args(argv)
    cfg = load_config(args.config)
    data = load_config(cfg["data_config"])
    processed = Path(data.get("processed_dir", "data/processed"))
    splits_dir = Path(data.get("splits_dir", processed / "splits"))
    manifest = read_split_manifest(splits_dir / "MANIFEST.json")
    out = Path(args.out or cfg["training_set"]["out"])
    check_output_path(out)  # refuse before any work
    ctx = RunContext.start(experiments_root=args.experiments, capability="constraints", name="constraint-training-set",
                           seed=int(cfg.get("seed", 13)), config=cfg, config_file=str(args.config), tracker="none",
                           hardware=probe(), command=[sys.executable, "-m", __spec__.name, *argv])
    ctx.record["evidence_label"] = "IMPLEMENTED_UNVERIFIED"  # until the owner reads 20 rows (story 5.3 Notes)
    registry = load_registry()
    train_ids = [int(q) for q in split_ids(splits_dir, manifest, "train")]
    examples = read_parquet(processed / "examples.parquet", ["query_id", "query", "product_id"], "query_id", train_ids)
    queries = examples.drop_duplicates("query_id")
    keep = {q for q, text in zip(queries["query_id"], queries["query"]) if _parsed(text, registry)}
    examples = examples[examples["query_id"].isin(keep)]
    rows_by_pid = store_rows(Path(cfg["attribute_store"]), sorted(set(examples["product_id"])))
    pointer = check_pointer(splits_dir / "MANIFEST.json")
    banned, item_ids = challenge_pairs(Path(cfg["challenge_root"]))
    rows, stats = build_rows(examples, rows_by_pid, train_ids=train_ids, banned_pairs=banned, registry=registry,
                             max_pairs=int(cfg["training_set"].get("max_pairs_per_query", 3)))
    unseen = (splits_dir / manifest["unseen_product_ids_file"]).read_text().split()
    check_training_rows(rows, unseen, banned_pairs=banned, challenge_item_ids=item_ids)
    sha = write_rows(out, rows)
    ctx.record.update(split_manifest_sha256=manifest["split_manifest_sha256"], splits_read=["train"],
                      n_train_queries_total=len(queries),
                      challenge_versions=sorted(p.parent.name for p in Path(cfg["challenge_root"]).glob("*/FREEZE.json")),
                      challenge_pointer=str(pointer) if pointer else None, output=str(out), output_sha256=sha,
                      handoff_schema_version=HANDOFF_SCHEMA_VERSION,
                      handoff_contract="OQ-6 v1 (provisional): pair-level constraint_label, no confidence cut-off")
    run_dir = ctx.finish(outcome="success", metrics=stats)
    print(f"constraint training set: {out} ({stats['n_pair_rows']} pair rows, {stats['n_counterfactual_rows']} "
          f"counterfactual rows, {stats['n_challenge_pairs_excluded']} challenge pairs excluded)\nrun record: {run_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
