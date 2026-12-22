"""E04-REQ-11, REQ-12, REQ-18 (INV-22): a teacher run writes a gated CT-11 record and a CT-09 artifact."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from substituterank.common.config import load_config
from substituterank.evaluation.gates import RunRecordGateError, check_run_record
from substituterank.retrieval.manifests import read_manifest
from substituterank.training import train_reranker as tr
from tests.teacher_fixture import teacher_config, write_challenge

pytestmark = [pytest.mark.gate, pytest.mark.fixture]


@pytest.fixture(scope="module")
def record(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict, Path]:
    root = tmp_path_factory.mktemp("teacher-run")
    freeze = write_challenge(root / "challenge", query="usb-c cable 100w 2m braided", product_id="P003")
    path = teacher_config(root, challenge_freeze_manifest=str(freeze))
    run_dir = tr.train(path, root / "experiments")
    return json.loads((run_dir / "run.json").read_text()), path


def test_teacher_run_record_fields(record):
    rec, path = record
    for name in ("command", "config_sha256", "split_manifest_sha256", "hardware", "per_query_outputs",
                 "evidence_label", "selected_checkpoint", "selection_reason", "base_checkpoint_revision"):
        assert rec[name] not in (None, "", []), name
    assert rec["seed"] == 13 and rec["capability"] == "reranker"
    assert rec["challenge_excluded_pairs"] == 1 and rec["splits_read"] == ["train", "validation"]
    assert Path(rec["per_query_outputs"]).is_file()
    assert "validation" in rec["selection_reason"]
    check_run_record(rec)
    cfg = load_config(path)
    art = read_manifest(Path(cfg["models_dir"]) / cfg["model"]["artifact_id"])
    assert art["role"] == "teacher" and art["run_id"] == rec["run_id"]
    assert rec["selected_checkpoint"].endswith(f"step-{art['selected_step']:06d}")


def test_teacher_run_record_without_seed_rejected(record):
    rec = {k: v for k, v in record[0].items() if k != "seed"}
    with pytest.raises(RunRecordGateError, match="seed"):
        check_run_record(rec)


def test_config_hash_in_record_is_resolved_config(record):
    rec, path = record
    from substituterank.common.config import config_sha256

    cfg = tr.check_config(yaml.safe_load(path.read_text()))
    cfg["compute"]["device"] = "cpu"
    assert rec["config_sha256"] == config_sha256(cfg)


POD_COMPUTE = {"provider": "runpod", "gpu_type": "NVIDIA RTX 4000 Ada Generation", "pod_hours": 0.5,
               "hourly_price_usd": 0.20, "cost_usd": 0.10, "pre_estimate_usd": 0.45, "pod_terminated": True,
               "volume_deleted": True}


def test_runpod_record_cost_fields():
    """E04-REQ-30: a teacher pod record carries every cost field (fixture values)."""
    from substituterank.compute.guard import GuardError, check_runpod_record

    with pytest.raises(GuardError, match="gpu_type"):
        check_runpod_record({"compute": {k: v for k, v in POD_COMPUTE.items() if k != "gpu_type"}})
    check_runpod_record({"compute": POD_COMPUTE})


def test_pod_record_requires_shutdown_flags():
    """E04-REQ-31: the pod is terminated and every network volume deleted."""
    from substituterank.compute.guard import GuardError, check_runpod_record

    for flag in ("pod_terminated", "volume_deleted"):
        with pytest.raises(GuardError, match=flag):
            check_runpod_record({"compute": {**POD_COMPUTE, flag: False}})


def test_selection_reason_names_validation_metric():
    """E04-REQ-38: the reason names the validation metric and value; empty or test-split reasons are rejected."""
    from substituterank.training.teacher_selection import SelectionError, check_selection_reason

    check_selection_reason("validation macro_f1 at step 3000")
    for bad in ("", "test_official macro_f1 at step 3000"):
        with pytest.raises(SelectionError, match="E04-REQ-38"):
            check_selection_reason(bad)
