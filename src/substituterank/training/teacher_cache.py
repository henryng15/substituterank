"""E06 CT-17 teacher score cache: the frozen E04 teacher's ESCI logits and rank score on training pairs, hashed.

Rows come from the teacher trainer's guarded train loader with the same CT-16 exclusion and seeded whole-query
subsample; every row is re-checked against the train IDs and the freeze before anything is scored (E06-REQ-22).
The cache is `scores.parquet` plus a CT-17 `MANIFEST.json` header holding the file SHA-256 (E06-REQ-21).

Usage (device-agnostic; on a pod: --device cuda --platform runpod):
  python -m substituterank.training.teacher_cache --config configs/distill.yaml [--device cpu|cuda]
      [--platform local|runpod] [--experiments experiments] [--tracker none]
"""

from __future__ import annotations

import argparse
import math
import os
import shutil
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
from transformers import AutoTokenizer

from substituterank.common.config import load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.common.seeding import seed_everything
from substituterank.compute.guard import check_manifest_hashes
from substituterank.data_processing.split import normalize_query, read_split_manifest
from substituterank.evaluation.eval_data import EvalData, data_dirs
from substituterank.models.cross_encoder import batched, resolve_device, serialization_version
from substituterank.models.multitask_ranker import ROLE, MultiTaskRanker, TeacherRefused
from substituterank.retrieval.manifests import read_manifest, sha256_file, write_manifest
from substituterank.training import train_reranker as tr

CALLER = "teacher_cache"
SCORES_FILE = "scores.parquet"
CHECKED_FIELDS = ("sha256", "teacher_artifact_id", "serialization_version", "split_manifest_sha256")
Scorer = Callable[[pd.DataFrame], tuple[np.ndarray, np.ndarray]]  # rows -> (logits (n, 4), rank score (n,))


class CacheRowError(ValueError):
    """A cache row is not a training pair, or is a challenge-set item (INV-3, INV-10)."""


class CacheMismatch(ValueError):
    """The cache does not match the config or its own header; `field` names the mismatch (E06-REQ-23)."""

    def __init__(self, field: str, message: str):
        self.field = field
        super().__init__(f"{field}: {message}")


def load_split(cfg: dict[str, Any], split: str, ledger: Path,
               select: Callable[[pd.DataFrame], pd.DataFrame] | None = None) -> tuple[pd.DataFrame, EvalData]:
    """Labelled rows of one split; a frozen split raises `FrozenSplitError` before any label is read (AD-7)."""
    return tr.load_split(cfg, split, ledger, select=select, caller=CALLER)


def check_rows(rows: pd.DataFrame, train_ids: set[str], banned: set[tuple[str, str]]) -> None:
    """Stop naming the query IDs of rows outside the training split or in the challenge set."""
    outside = sorted(set(rows["query_id"].astype(str)) - set(train_ids))
    if outside:
        raise CacheRowError(f"cache rows outside the training split, queries {outside[:5]} (INV-3)")
    hit = sorted({q for q, text, p in zip(rows["query_id"], rows["query"], rows["product_id"])
                  if (normalize_query(text), p) in banned})
    if hit:
        raise CacheRowError(f"challenge-set rows, queries {hit[:5]} (INV-10)")
    if rows.duplicated(["query_id", "product_id"]).any():
        raise CacheRowError("duplicate (query_id, product_id) rows")


def teacher_scorer(teacher_dir: Path, *, device: torch.device, batch_size: int) -> tuple[Scorer, dict[str, Any]]:
    """The frozen teacher (role checked first) as rows -> (ESCI logits, rank score), fp32; and its manifest."""
    manifest = read_manifest(teacher_dir)
    if manifest.get("role") != ROLE:
        raise TeacherRefused("role", f"{teacher_dir}: role {manifest.get('role')!r} is not {ROLE!r}")
    model = MultiTaskRanker.load(teacher_dir).to(device).eval()
    tokenizer = AutoTokenizer.from_pretrained(str(teacher_dir))
    weights = torch.tensor(manifest["gain_weights"], dtype=torch.float32, device=device)

    def outputs(inputs: dict) -> torch.Tensor:
        out = model(**inputs)
        logits = out["esci_logits"].float()
        rank = out["rank"].float() if out["rank"] is not None else torch.softmax(logits, -1) @ weights
        return torch.cat([logits, rank[:, None]], 1)

    def score(rows: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
        out = batched(outputs, model, tokenizer, rows["query"].tolist(), rows["text"].tolist(),
                      int(manifest["max_seq_len"]), batch_size, device)
        return out[:, :-1], out[:, -1]

    return score, manifest


def cache_header(teacher_manifest: dict[str, Any], *, split_manifest_sha256: str) -> dict[str, Any]:
    return {"teacher_artifact_id": teacher_manifest["artifact_id"], "split_manifest_sha256": split_manifest_sha256,
            "serialization_version": teacher_manifest["serialization_version"],
            "label_order": teacher_manifest["label_order"]}


def build_cache(rows: pd.DataFrame, score: Scorer, out_dir: Path, *, header: dict[str, Any], train_ids: set[str],
                banned: set[tuple[str, str]]) -> dict[str, Any]:
    """Check every row, score them, write `scores.parquet` and the CT-17 header; returns the header."""
    check_rows(rows, train_ids, banned)  # before any scoring or file
    logits, rank = score(rows)
    table = pd.DataFrame({"query_id": rows["query_id"].astype(str).tolist(), "product_id": rows["product_id"].tolist(),
                          "logits": [[float(x) for x in row] for row in logits],
                          "rank_score": np.asarray(rank, dtype=np.float64)})
    out_dir = Path(out_dir)
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True)
    table.to_parquet(out_dir / SCORES_FILE, index=False)
    digest = sha256_file(out_dir / SCORES_FILE)
    write_manifest(out_dir, {**header, "n_rows": len(table), "n_queries": int(table["query_id"].nunique()),
                             "sha256": digest, "files": [{"name": SCORES_FILE, "sha256": digest}]})
    return read_manifest(out_dir)


def read_cache(directory: Path, expected: dict[str, Any] | None = None) -> tuple[dict[str, Any], pd.DataFrame]:
    """Header (unknown `schema_version` stops here, E06-REQ-24), the config checks, the file hash, then the rows."""
    directory = Path(directory)
    manifest = read_manifest(directory)
    for field in CHECKED_FIELDS:
        if expected and field in expected and manifest.get(field) != expected[field]:
            raise CacheMismatch(field, f"cache {manifest.get(field)!r} differs from the config {expected[field]!r}")
    if sha256_file(directory / SCORES_FILE) != manifest["sha256"]:
        raise CacheMismatch("sha256", f"{directory / SCORES_FILE} differs from its header SHA-256")
    return manifest, pd.read_parquet(directory / SCORES_FILE)


def run(cfg_path: Path, experiments: Path, *, device: str | None = None, platform: str | None = None,
        tracker: str | None = None, argv: list[str] | None = None) -> Path:
    """Build the cache named by `cache.dir`; a CT-11 record is written whatever the outcome."""
    cfg = load_config(cfg_path)
    for key, value in (("device", device), ("platform", platform)):
        if value:
            cfg["compute"][key] = value
    tr.check_config(cfg)
    te, ca, seed = cfg["teacher"], cfg["cache"], int(cfg["seed"])
    seed_everything(seed)
    if cfg["compute"].get("num_threads"):
        torch.set_num_threads(int(cfg["compute"]["num_threads"]))
    dev = resolve_device(cfg["compute"]["device"])
    ledger = Path(load_config(cfg["evaluation_config"])["frozen_ledger"])
    ctx = RunContext.start(experiments_root=experiments, capability="distill", name="teacher-cache", seed=seed,
                           config=cfg, config_file=str(cfg_path), tracker=tracker or cfg.get("tracker", "none"),
                           hardware=probe(), command=[sys.executable, "-m", __spec__.name, *(argv or [])])
    ctx.record.update(splits_read=["train"], device=str(dev), teacher_artifact_id=te["artifact_id"])
    t0 = time.monotonic()
    try:
        upload_manifest = os.environ.get("SR_UPLOAD_MANIFEST")
        if upload_manifest:  # on a pod, stop before scoring if any uploaded file differs from its hash
            check_manifest_hashes(Path(upload_manifest), root=Path.cwd())
            ctx.record["upload_manifest_checked"] = upload_manifest
        score, teacher = teacher_scorer(Path(te["artifact_dir"]), device=dev, batch_size=int(te["batch_size"]))
        if teacher["artifact_id"] != te["artifact_id"]:
            raise CacheMismatch("teacher_artifact_id", f"{te['artifact_dir']} holds {teacher['artifact_id']!r}, "
                                                       f"not {te['artifact_id']!r}")
        if teacher["serialization_version"] != serialization_version(cfg):
            raise CacheMismatch("serialization_version", f"teacher {teacher['serialization_version']!r} differs "
                                                         f"from the config {serialization_version(cfg)!r}")
        freeze = (ca["challenge_freeze_manifest"]
                  or read_split_manifest(data_dirs(cfg)[1])["splits"]["challenge"].get("freeze_manifest"))
        freeze = Path(freeze) if freeze else None
        counted: dict[str, int] = {}

        def select(labelled: pd.DataFrame) -> pd.DataFrame:  # the teacher trainer's exclusion and subsample
            kept, counted["excluded"] = tr.exclude_challenge(labelled, freeze)
            return tr.subsample_queries(kept, ca["max_pairs"], seed)

        rows, data = load_split(cfg, "train", ledger, select=select)
        start = time.perf_counter()
        header = build_cache(rows, score, Path(ca["dir"]),
                             header=cache_header(teacher, split_manifest_sha256=data.split_manifest_sha256),
                             train_ids=set(data.query_ids), banned=tr.challenge_pairs(freeze))
        seconds = time.perf_counter() - start
        n_batches = max(1, math.ceil(len(rows) / int(te["batch_size"])))
        ctx.record.update(split_manifest_sha256=data.split_manifest_sha256, n_train_pairs=len(rows),
                          n_train_queries=int(rows["query_id"].nunique()), challenge_excluded_pairs=counted["excluded"],
                          challenge_freeze_manifest=str(freeze) if freeze else None, cache_dir=str(ca["dir"]),
                          cache_sha256=header["sha256"], n_steps=n_batches,
                          seconds_per_step=round(seconds / n_batches, 6),
                          base_checkpoint_revision=teacher["base_checkpoint"]["revision"], selected_checkpoint=None,
                          selection_reason="no selection: the cache step scores the frozen teacher")
        tr._log(ctx, f"cache {ca['dir']}: {len(rows)} pairs, sha256 {header['sha256']}")
        return tr._finish(ctx, cfg, dev, t0, "success", {"cache": header})
    except BaseException as exc:  # a killed run still leaves a record
        tr._log(ctx, f"failed: {exc!r}")
        tr._finish(ctx, cfg, dev, t0, "failed")
        raise


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", type=Path, default=Path("configs/distill.yaml"))
    parser.add_argument("--experiments", type=Path, default=Path("experiments"))
    parser.add_argument("--device", default=None, help="cpu, cuda or auto (default: compute.device)")
    parser.add_argument("--platform", default=None, help="local or runpod (default: compute.platform)")
    parser.add_argument("--tracker", default=None)
    args = parser.parse_args(argv)
    try:
        path = run(args.config, args.experiments, device=args.device, platform=args.platform, tracker=args.tracker,
                   argv=argv)
    except (PermissionError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"run record: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
