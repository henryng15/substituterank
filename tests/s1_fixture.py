"""Story 2.2 fixture workspace: esci_tiny processed with a validation split, tiny encoder, B0 and B1 built."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import yaml

from substituterank.data_processing import preprocess, split
from substituterank.data_processing.download import write_manifest
from substituterank.evaluation import run_baselines as rb
from tests.conftest import REPO_ROOT, write_tiny_raw

TINY_ENCODER = REPO_ROOT / "tests" / "fixtures" / "tiny_encoder"
TINY_REVISION = "tiny-random-init-s13"
ABSENT = ["extract", "fuse", "rerank_student", "rerank_teacher", "verify", "rank_and_explain"]


def tiny_encoder(target: Path) -> Path:
    """Random-init BERT (hidden 8) from the hand-written vocab and config; no download."""
    import torch
    from transformers import BertConfig, BertModel, BertTokenizer

    target.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(13)
    BertModel(BertConfig.from_json_file(str(TINY_ENCODER / "config.json"))).save_pretrained(str(target))
    BertTokenizer(vocab=str(TINY_ENCODER / "vocab.txt"), do_lower_case=True).save_pretrained(str(target))
    return target


def make_workspace(root: Path, *, build: bool = True) -> Path:
    """Write configs under `root`, preprocess and split esci_tiny (validation = queries 3, 4); return retrieval.yaml."""
    raw = write_tiny_raw(root / "raw")
    write_manifest(raw, approved_by="fixture", source_url="fixture://esci_tiny", source_revision="fixture")
    data = {"seed": 13, "locale": "us", "conflict_rule": "majority", "raw_dir": str(raw),
            "processed_dir": str(root / "processed"), "serialization": {"version": "v1"},
            "splits": {"validation_fraction": 0.5, "near_duplicate": {"method": "token_sorted_text"}}}
    (root / "data.yaml").write_text(yaml.safe_dump(data))
    common = ["--config", str(root / "data.yaml"), "--experiments", str(root / "exp_data"), "--tracker", "none"]
    assert preprocess.main(common) == 0 and split.main(common) == 0
    ev = yaml.safe_load((REPO_ROOT / "configs" / "evaluation.yaml").read_text())
    ev.update(frozen_ledger=str(root / "frozen-openings.jsonl"), n_resamples=200)
    (root / "evaluation.yaml").write_text(yaml.safe_dump(ev))
    cfg = yaml.safe_load((REPO_ROOT / "configs" / "retrieval.yaml").read_text())
    cfg.update(data_config=str(root / "data.yaml"), evaluation_config=str(root / "evaluation.yaml"),
               indexes_dir=str(root / "indexes"), models_dir=str(root / "models"), tracker="none")
    cfg["bm25"]["grid"] = {"k1": [0.9, 1.2], "b": [0.4, 0.75]}
    cfg["dense"].update(model_dir=str(tiny_encoder(root / "models" / "tiny")), revision=TINY_REVISION, batch_size=4)
    path = root / "retrieval.yaml"
    path.write_text(yaml.safe_dump(cfg))
    if build:
        rb.build_b0(path, root / "experiments")
        rb.build_b1(path, root / "experiments")
    return path


def variant(cfg_path: Path, tmp: Path, **changes) -> Path:
    """Copy of the workspace config with its own indexes folder, safe to edit."""
    cfg = yaml.safe_load(cfg_path.read_text())
    shutil.copytree(cfg["indexes_dir"], tmp / "indexes")
    cfg.update(indexes_dir=str(tmp / "indexes"), **changes)
    out = tmp / "retrieval.yaml"
    out.write_text(yaml.safe_dump(cfg))
    return out


def edit_manifest(directory: Path, **fields) -> None:
    path = directory / "MANIFEST.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), **fields}))


def check_ranking_reports(reports: dict, split_hash: str) -> None:
    for protocol in ("P-A", "P-B"):
        for labels in ("es", "e"):
            rep = reports[f"{protocol}/{labels}"]
            assert rep["protocol"] == protocol and rep["systems"] == ["B0", "B1"]
            assert rep["split"] == "validation" and rep["split_manifest_sha256"] == split_hash
            for metric in ("ndcg@10", "ndcg@20", "map"):
                assert set(rep["metrics"][metric]) == {"B0", "B1"}


def check_recall_reports(reports: dict) -> None:
    for labels, expected in (("es", ["E", "S"]), ("e", ["E"])):
        rep = reports[f"P-B/{labels}"]
        assert rep["recall_is_lower_bound"] is True and rep["relevant_labels"] == expected
        for metric in ("recall@10", "recall@50", "recall@100", "mrr"):
            assert set(rep["metrics"][metric]) == {"B0", "B1"}


def check_proposal(path: Path) -> None:
    rows = json.loads(path.read_text())["rows"]
    assert {r["system_id"] for r in rows} == {"B0", "B1"}
    for row in rows:
        for name in ("protocol", "split_manifest_sha256", "command", "config_sha256", "seed", "hardware",
                     "per_query_path", "date"):
            assert row[name] not in (None, "", []), name
        assert row["status"].startswith("proposed")
