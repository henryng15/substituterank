"""E06-REQ-31 (INV-2): alpha, T, objective and checkpoint are chosen on validation P-A nDCG@10."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.data_processing.split import read_split_manifest
from substituterank.evaluation.eval_data import data_dirs
from substituterank.evaluation.gates import check_run_record
from substituterank.common.config import load_config
from substituterank.training import distill, teacher_cache
from tests.distill_fixture import distill_config, set_keys

pytestmark = [pytest.mark.smoke, pytest.mark.fixture]


def cached_config(root: Path, **train) -> Path:
    """distill.yaml on esci_tiny with the cache built and its SHA-256 copied into the config."""
    cfg = distill_config(root, **train)
    teacher_cache.run(cfg, root / "exp_cache")
    return set_keys(cfg, cache__sha256=json.loads((root / "cache" / "MANIFEST.json").read_text())["sha256"])


def test_choices_on_validation(tmp_path: Path):
    cfg = set_keys(cached_config(tmp_path), distill__objectives=["kd"], distill__alpha=[0.3, 0.7],
                   distill__temperature=[1, 2])
    run_dir = distill.train(cfg, tmp_path / "exp")
    rec = json.loads((run_dir / "run.json").read_text())
    check_run_record(rec)
    assert rec["outcome"] in ("improved", "flat") and rec["splits_read"] == ["train", "validation"]
    names = ["kd-a0.3-t1", "kd-a0.3-t2", "kd-a0.7-t1", "kd-a0.7-t2"]
    assert [c["candidate"] for c in rec["candidates"]] == names
    best = max(rec["candidates"], key=lambda c: (c["ndcg@10"], -names.index(c["candidate"])))
    choice = rec["distill_choice"]
    assert choice["candidate"] == best["candidate"] and choice["objective"] == "kd"
    assert (choice["alpha"], choice["temperature"]) == (best["alpha"], best["temperature"])
    assert rec["selected_checkpoint"] == f"student_ce-b7-minilm-l12-esci@{best['candidate']}/{best['checkpoint']}"
    assert rec["selection_metric"] == "ndcg@10" and "validation" in rec["selection_reason"]
    manifest = read_split_manifest(data_dirs(load_config(cfg))[1])
    assert rec["validation_split_sha256"] == manifest["splits"]["validation"]["query_ids_sha256"]
    assert rec["split_manifest_sha256"] == manifest["split_manifest_sha256"]
    assert Path(rec["per_query_outputs"]).is_file()
