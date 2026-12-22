"""E06 story 2 fixture: a tiny teacher `t-fix`, a tiny student base and configs/distill.yaml on esci_tiny.

Hand-made inputs, not measurements (D-002). The three training triplets give six (query, product) pairs.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import yaml

from tests.conftest import REPO_ROOT
from tests.teacher_fixture import PRODUCTS, QUERIES, TINY_REVISION, teacher_config, tiny_teacher_base

TEACHER_ID = "t-fix"
TRIPLETS = [("q1", "B001", "B003"), ("q2", "B003", "B002"), ("q1", "B002", "B005")]
LABELS = {("q1", "B001"): "E", ("q1", "B002"): "S", ("q1", "B003"): "I", ("q1", "B005"): "C",
          ("q2", "B003"): "E", ("q2", "B002"): "I"}


def triplet_rows() -> pd.DataFrame:
    """The six distinct pairs of the three triplets, in triplet order."""
    pairs = [(q, p) for q, pos, neg in TRIPLETS for p in (pos, neg)]
    return pd.DataFrame([{"query_id": q, "query": QUERIES[q], "product_id": p, "product_locale": "us",
                          "text": PRODUCTS[p], "esci_label": LABELS[(q, p)]} for q, p in pairs])


def tiny_teacher(target: Path, base: Path, *, artifact_id: str = TEACHER_ID, serialization_version: str = "v1-title",
                 heads: list[str] | None = None, role: str = "teacher") -> Path:
    """A random-init tiny teacher (or, with role `student_ce`, student) with its CT-09 manifest."""
    import torch
    from transformers import AutoTokenizer

    from substituterank.models.multitask_ranker import MultiTaskRanker, write_teacher_manifest

    torch.manual_seed(13)
    model = MultiTaskRanker.from_base(base, heads or ["esci"])
    model.save_pretrained(target)
    AutoTokenizer.from_pretrained(str(base)).save_pretrained(str(target))
    write_teacher_manifest(target, model, {
        "role": role, "artifact_id": artifact_id, "base_checkpoint": {"model_id": "tiny", "revision": TINY_REVISION},
        "run_id": "fixture", "split_manifest_sha256": "fixture", "serialization_version": serialization_version,
        "serialization_fields": ["title"], "max_seq_len": 32, "gain_weights": [1.0, 0.1, 0.01, 0.0]})
    return target


def distill_config(root: Path, **train) -> Path:
    """configs/distill.yaml on the esci_tiny workspace: tiny teacher `t-fix`, tiny student base, fp32 on CPU."""
    teacher_cfg = yaml.safe_load(teacher_config(root, heads=["esci"]).read_text())
    base = Path(teacher_cfg["model"]["model_dir"])
    cfg = yaml.safe_load((REPO_ROOT / "configs" / "distill.yaml").read_text())
    for key in ("data_config", "evaluation_config", "models_dir", "tracker", "compute"):
        cfg[key] = teacher_cfg[key]
    cfg["serialization"]["fields"] = ["title"]
    cfg["teacher"].update(artifact_dir=str(tiny_teacher(root / "teacher", base)), artifact_id=TEACHER_ID,
                          batch_size=4, per_query_validation=None)
    cfg["cache"].update(dir=str(root / "cache"), max_pairs=None)
    cfg["model"].update(model_dir=str(base), max_seq_len=32)
    cfg["train"].update({"max_pairs": None, "batch_size": 2, "epochs": 1, "lr": 1e-3, "warmup_ratio": 0.0,
                         "eval_batch_size": 4, **train})
    cfg["checkpoint"].update(every_steps=2, prune=False)
    path = root / "distill.yaml"
    path.write_text(yaml.safe_dump(cfg))
    return path


def with_teacher_columns(rows: pd.DataFrame, seed: int = 13) -> pd.DataFrame:
    """Rows plus made-up cached teacher outputs (logits in label order, rank score), as the trainer joins them."""
    import numpy as np

    rng = np.random.default_rng(seed)
    return rows.assign(teacher_logits=list(rng.normal(size=(len(rows), 4))), teacher_rank=rng.random(len(rows)))


def set_keys(path: Path, **dotted) -> Path:
    """Edit config keys given as `section__key=value`; returns the same path."""
    cfg = yaml.safe_load(path.read_text())
    for name, value in dotted.items():
        node = cfg
        *parents, leaf = name.split("__")
        for part in parents:
            node = node[part]
        node[leaf] = value
    path.write_text(yaml.safe_dump(cfg))
    return path


__all__ = ["TEACHER_ID", "TRIPLETS", "distill_config", "set_keys", "tiny_teacher", "tiny_teacher_base",
           "triplet_rows", "with_teacher_columns"]
