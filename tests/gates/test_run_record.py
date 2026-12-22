"""E03-REQ-37, E03-REQ-39: pulled-back checkpoint hashes and RunPod cost/teardown fields."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.compute.guard import COST_FIELDS, GuardError, check_manifest_hashes, check_runpod_record
from substituterank.data_processing.raw_loader import sha256_file

pytestmark = pytest.mark.gate


def _complete() -> dict:
    return {"run_id": "r1", "compute": {"provider": "runpod", "gpu_type": "NVIDIA RTX A5000", "pod_hours": 0.6,
                                        "hourly_price_usd": 0.16, "cost_usd": 0.096, "pre_estimate_usd": 0.42,
                                        "pod_terminated": True, "volume_deleted": True}}


def test_runpod_record_requires_cost_and_teardown_fields(tmp_path: Path):
    path = tmp_path / "run.json"
    path.write_text(json.dumps(_complete()))
    check_runpod_record(path)
    assert set(COST_FIELDS) <= set(_complete()["compute"])
    variants = {"cost_usd": lambda c: c.pop("cost_usd"), "pod_terminated": lambda c: c.update(pod_terminated=False),
                "volume_deleted": lambda c: c.pop("volume_deleted"), "gpu_type": lambda c: c.pop("gpu_type")}
    for field, change in variants.items():
        record = _complete()
        change(record["compute"])
        with pytest.raises(GuardError, match=field):
            check_runpod_record(record)
    with pytest.raises(GuardError, match="gpu_type"):
        check_runpod_record({"run_id": "r1"})


def test_pulled_checkpoint_hashes_match_manifest(tmp_path: Path):
    artifact = tmp_path / "experiments" / "r1" / "checkpoints" / "step-200"
    artifact.mkdir(parents=True)
    (artifact / "model.safetensors").write_bytes(b"\x00weights" * 10)
    (artifact / "tokenizer.json").write_text("{}")
    files = [{"name": p.name, "sha256": sha256_file(p)} for p in sorted(artifact.iterdir())]
    (artifact / "MANIFEST.json").write_text(json.dumps({"schema_version": 1, "files": files}))
    check_manifest_hashes(artifact / "MANIFEST.json")
    data = bytearray((artifact / "model.safetensors").read_bytes())
    data[0] ^= 1
    (artifact / "model.safetensors").write_bytes(bytes(data))
    with pytest.raises(GuardError, match="model.safetensors"):
        check_manifest_hashes(artifact / "MANIFEST.json")


def test_pod_fields_required(tmp_path: Path):
    """E05-REQ-83: an extractor pod run record holds the D-022 cost and teardown fields; without
    `pod_terminated` it fails validation. The trainer writes them through `compute_record` (platform runpod)."""
    import torch

    from substituterank.models.cross_encoder import compute_record

    cfg = {"compute": {"platform": "runpod", "hourly_price_usd": 0.16, "pre_estimate_usd": 0.4}}
    written = compute_record(cfg, torch.device("cpu"), 1800.0, "owner")
    assert set(COST_FIELDS) - {"gpu_type"} <= set(written)   # filled in by the pod runner after pull-back
    record = {"run_id": "20261222-000000-constraints-neural-extractor-s13", "capability": "constraints",
              "compute": {**written, "gpu_type": "NVIDIA RTX A5000", "pod_terminated": True, "volume_deleted": True}}
    path = tmp_path / "run.json"
    path.write_text(json.dumps(record))
    check_runpod_record(path)
    record["compute"].pop("pod_terminated")
    path.write_text(json.dumps(record))
    with pytest.raises(GuardError, match="pod_terminated"):
        check_runpod_record(path)
