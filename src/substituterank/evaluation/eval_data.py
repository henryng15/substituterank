"""Labelled train/validation rows through the split guard (INV-3), kept free of index libraries.

Moved out of `run_baselines` so a trainer can run where `bm25s` and `faiss` are absent (a Kaggle kernel).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from substituterank.common.config import load_config
from substituterank.data_processing.split import read_split_manifest
from substituterank.evaluation.guard import load_split_ids

LABEL_LOADABLE = {"train", "validation"}  # both live in official-train rows


@dataclass
class EvalData:
    split: str
    query_ids: list[str]
    queries: dict[str, str]
    judgments: pd.DataFrame
    split_manifest_sha256: str
    splits_read: list[str] = field(default_factory=list)


def data_dirs(cfg: dict[str, Any]) -> tuple[Path, Path]:
    """(processed folder, CT-04 split manifest path) from the config's `data_config`."""
    data_cfg = load_config(cfg["data_config"])
    processed = Path(data_cfg.get("processed_dir", "data/processed"))
    return processed, Path(data_cfg.get("splits_dir", processed / "splits")) / "MANIFEST.json"


def load_eval_data(cfg: dict[str, Any], split: str, ledger: Path, *, caller: str = "evaluator",
                   **frozen: Any) -> EvalData:
    """Split IDs through the guard; labels from official-train rows only, so no test label is read.

    A trainer passes its own `caller`, so a frozen split raises `FrozenSplitError` before any label is read.
    Only the single frozen opening (E02 story 4) reads a test split: it passes the guard's frozen-evaluation
    arguments in `frozen`, and its labels come from the official `split == test` rows.
    """
    if split not in LABEL_LOADABLE and caller == "evaluator" and not frozen.get("frozen_evaluation"):
        raise ValueError(f"S1 evaluates train/validation only, not {split} (INV-3)")
    processed, manifest_path = data_dirs(cfg)
    qids = load_split_ids(manifest_path, split, caller=caller, ledger=ledger, **frozen)
    rows = pd.read_parquet(processed / "examples.parquet",
                           columns=["query_id", "query", "product_id", "product_locale", "esci_label",
                                    "small_version", "large_version", "split"],
                           filters=[("split", "==", "train" if split in LABEL_LOADABLE else "test")])
    rows["query_id"] = rows["query_id"].astype(str)
    rows = rows[rows["query_id"].isin(set(qids))].reset_index(drop=True)
    queries = rows.drop_duplicates("query_id").set_index("query_id")["query"].to_dict()
    return EvalData(split, qids, queries, rows, read_split_manifest(manifest_path)["split_manifest_sha256"],
                    [split])
