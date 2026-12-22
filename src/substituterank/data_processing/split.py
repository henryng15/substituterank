"""Frozen, hashed CT-04 split manifest (E01-REQ-58 … E01-REQ-66; D-020, D-021).

Usage: python -m substituterank.data_processing.split --config configs/data.yaml

Partition: train / validation / test_official (INV-1). `test_unseen_product` is a frozen view
of test_official: the test queries whose every judged product is absent from train and
validation (D-020).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from substituterank.common.config import canonical_json, config_sha256, load_config
from substituterank.common.run_record import RunContext
from substituterank.common.seeding import seed_everything
from substituterank.data_processing.raw_loader import sha256_file

SCHEMA_VERSION = 1
LABELS = ["E", "S", "C", "I"]
SPLITS = ["train", "validation", "test_official", "test_unseen_product"]
FROZEN = {"train": False, "validation": False, "test_official": True,
          "test_unseen_product": True, "challenge": True}
NEAR_DUPLICATE_METHODS = ("token_sorted_text", "normalized_text")
PATH_KEYS = ("raw_dir", "processed_dir", "splits_dir", "tracker")
# The `challenge` entry before any freeze. The CT-16 pointer is published later and carries its own
# hash (E05-REQ-49), so the manifest hash always reads this value and earlier run records stay valid.
UNPUBLISHED_CHALLENGE = {"freeze_manifest": None, "frozen": True}


class ManifestError(ValueError):
    """A manifest is unreadable or has an unknown schema version."""


def normalize_query(text: str, method: str = "token_sorted_text") -> str:
    if method not in NEAR_DUPLICATE_METHODS:
        raise ManifestError(f"unknown near_duplicate method {method!r}")
    words = re.sub(r"[^\w\s]", " ", str(text).lower()).split()
    return " ".join(sorted(words) if method == "token_sorted_text" else words)


def semantic_config(config: dict[str, Any]) -> dict[str, Any]:
    """The config without machine paths, so a rebuild elsewhere gives the same manifest hash."""
    return {k: v for k, v in config.items() if k not in PATH_KEYS}


def manifest_hash(manifest: dict[str, Any]) -> str:
    body = {k: v for k, v in manifest.items() if k != "split_manifest_sha256"}
    if "challenge" in body.get("splits", {}):
        body["splits"] = {**body["splits"], "challenge": UNPUBLISHED_CHALLENGE}
    return hashlib.sha256(canonical_json(body).encode("utf-8")).hexdigest()


def read_split_manifest(path: Path) -> dict[str, Any]:
    manifest = json.loads(Path(path).read_text())
    if manifest.get("schema_version") != SCHEMA_VERSION:
        raise ManifestError(f"{path}: unknown schema_version {manifest.get('schema_version')}")
    return manifest


def assign_splits(examples: pd.DataFrame, config: dict[str, Any]) -> dict[str, Any]:
    """Pure split logic. Returns query-id lists per split plus bookkeeping."""
    split_cfg = config.get("splits") or {}
    fraction = float(split_cfg.get("validation_fraction", 0.10))
    method = (split_cfg.get("near_duplicate") or {}).get("method", "token_sorted_text")
    seed = int(config["seed"])

    # A query with any official-test row is a test query (ESCI has one query, 79706, carved by
    # row at the source); its official-train rows are dropped from every split.
    split_sets = examples.groupby("query_id")["split"].agg(lambda s: frozenset(s))
    row_carved = sorted(split_sets.index[split_sets.map(len) > 1])
    queries = examples[["query_id", "query"]].drop_duplicates("query_id")
    queries = queries.assign(split=queries["query_id"].map(lambda q: "test" if "test" in split_sets[q] else "train"),
                             cluster=queries["query"].map(lambda q: normalize_query(q, method)))
    test_clusters = set(queries.loc[queries["split"] == "test", "cluster"])
    train_q = queries[queries["split"] == "train"]
    cross = train_q[train_q["cluster"].isin(test_clusters)]
    eligible = train_q[~train_q["cluster"].isin(test_clusters)]

    clusters = sorted(eligible["cluster"].unique())
    order = np.random.default_rng(seed).permutation(len(clusters))
    members = eligible.groupby("cluster")["query_id"].apply(sorted).to_dict()
    target = round(fraction * len(eligible))
    validation: list[int] = []
    for index in order:
        if len(validation) >= target:
            break
        validation.extend(members[clusters[index]])
    validation_set = set(validation)
    train = sorted(set(eligible["query_id"]) - validation_set)
    test_official = sorted(queries.loc[queries["split"] == "test", "query_id"])

    seen_products = set(examples.loc[examples["query_id"].isin(set(train) | validation_set), "product_id"])
    test_rows = examples[examples["query_id"].isin(test_official) & (examples["split"] == "test")]
    all_unseen = (~test_rows["product_id"].isin(seen_products)).groupby(test_rows["query_id"]).all()
    unseen_queries = sorted(all_unseen.index[all_unseen])
    unseen_ids = sorted(set(test_rows.loc[test_rows["query_id"].isin(unseen_queries), "product_id"]))
    return {
        "ids": {"train": train, "validation": sorted(validation_set), "test_official": test_official,
                "test_unseen_product": unseen_queries},
        "unseen_product_ids": unseen_ids,
        "removed_cross_boundary_queries": sorted(cross["query_id"]),
        "source_row_carved_queries": row_carved,
        "n_dropped_train_rows_of_test_queries": int(((examples["split"] == "train")
                                                     & examples["query_id"].isin(row_carved)).sum()),
        "near_duplicate_method": method,
        "validation_fraction": fraction,
        "clusters": queries.set_index("query_id")["cluster"].to_dict(),
    }


def _write_ids(path: Path, ids: list) -> str:
    path.write_text("".join(f"{i}\n" for i in ids))
    return sha256_file(path)


def build_manifest(examples: pd.DataFrame, assignment: dict[str, Any], config: dict[str, Any],
                   splits_dir: Path, inputs: dict[str, Any]) -> dict[str, Any]:
    splits_dir.mkdir(parents=True, exist_ok=True)
    entries: dict[str, Any] = {}
    for name in SPLITS:
        ids = assignment["ids"][name]
        official = "test" if name.startswith("test") else "train"
        rows = examples[examples["query_id"].isin(ids) & (examples["split"] == official)]
        tally = rows["esci_label"].value_counts()
        file = splits_dir / f"{name}.txt"
        entries[name] = {
            "query_ids_file": file.name, "query_ids_sha256": _write_ids(file, ids),
            "n_queries": len(ids), "n_pairs": int(len(rows)),
            "label_distribution": {label: int(tally.get(label, 0)) for label in LABELS},
            "frozen": FROZEN[name],
        }
    entries["test_unseen_product"]["subset_of"] = "test_official"
    entries["challenge"] = dict(UNPUBLISHED_CHALLENGE)
    unseen_file = splits_dir / "unseen_product_ids.txt"
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "inputs": inputs,
        "config_sha256": config_sha256(semantic_config(config)),
        "seed": int(config["seed"]),
        "splits": entries,
        "unseen_product_ids_file": unseen_file.name,
        "unseen_product_ids_sha256": _write_ids(unseen_file, assignment["unseen_product_ids"]),
        "n_unseen_product_ids": len(assignment["unseen_product_ids"]),
        "near_duplicate_method": assignment["near_duplicate_method"],
        "near_duplicate_threshold": None,
        "validation_fraction": assignment["validation_fraction"],
        "removed_cross_boundary_queries": assignment["removed_cross_boundary_queries"],
        "n_removed_cross_boundary_queries": len(assignment["removed_cross_boundary_queries"]),
        "source_row_carved_queries": assignment["source_row_carved_queries"],
        "n_dropped_train_rows_of_test_queries": assignment["n_dropped_train_rows_of_test_queries"],
    }
    manifest["split_manifest_sha256"] = manifest_hash(manifest)
    (splits_dir / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def build_inputs(raw_dir: Path, processed_dir: Path) -> dict[str, Any]:
    raw = json.loads((raw_dir / "MANIFEST.json").read_text())
    return {"raw_files": {f["name"]: f["sha256"] for f in raw["files"]},
            "examples_parquet_sha256": sha256_file(processed_dir / "examples.parquet")}


def run(config: dict[str, Any]) -> dict[str, Any]:
    processed = Path(config.get("processed_dir", "data/processed"))
    examples = pd.read_parquet(processed / "examples.parquet",
                               columns=["query_id", "query", "product_id", "esci_label", "split"])
    assignment = assign_splits(examples, config)
    from substituterank.data_processing.leakage import check_query_partition, check_unseen_products

    check_query_partition(assignment["ids"], assignment["clusters"])
    train_val = set(assignment["ids"]["train"]) | set(assignment["ids"]["validation"])
    check_unseen_products(assignment["unseen_product_ids"],
                          training_product_ids=examples.loc[examples["query_id"].isin(train_val), "product_id"])
    splits_dir = Path(config.get("splits_dir", processed / "splits"))
    inputs = build_inputs(Path(config.get("raw_dir", "data/raw")), processed)
    return build_manifest(examples, assignment, config, splits_dir, inputs)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--experiments", default="experiments")
    parser.add_argument("--tracker", default=None)
    args = parser.parse_args(argv)
    config = load_config(args.config)
    seed = int(config["seed"])
    seed_everything(seed)
    ctx = RunContext.start(
        experiments_root=Path(args.experiments), capability="data", name="split", seed=seed,
        config=config, config_file=args.config,
        command=[sys.executable, "-m", __spec__.name, *(argv if argv is not None else sys.argv[1:])],
        tracker=args.tracker or config.get("tracker", "none"),
    )
    manifest = run(config)
    ctx.record["split_manifest_sha256"] = manifest["split_manifest_sha256"]
    summary = {name: {k: entry[k] for k in ("n_queries", "n_pairs", "label_distribution")}
               for name, entry in manifest["splits"].items() if name != "challenge"}
    summary["n_removed_cross_boundary_queries"] = manifest["n_removed_cross_boundary_queries"]
    summary["n_unseen_product_ids"] = manifest["n_unseen_product_ids"]
    run_dir = ctx.finish(outcome="success", metrics=summary)
    print(f"split_manifest_sha256 {manifest['split_manifest_sha256']}")
    print(f"run record: {run_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
