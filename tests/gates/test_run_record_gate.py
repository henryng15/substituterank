"""E02-REQ-60, REQ-61 (INV-2): the CT-11 run-record gate."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.evaluation.gates import RunRecordGateError, check_run_record

pytestmark = pytest.mark.gate


def _record(**overrides) -> dict:
    return {"run_id": "r1", "seed": 13, "split_manifest_sha256": "f" * 64,
            "selection_reason": "validation ndcg@10", **overrides}


def test_missing_seed_or_split_hash_fails(tmp_path: Path):
    no_seed = tmp_path / "run.json"
    no_seed.write_text(json.dumps({k: v for k, v in _record().items() if k != "seed"}))
    with pytest.raises(RunRecordGateError, match="seed"):
        check_run_record(no_seed)
    with pytest.raises(RunRecordGateError, match="split_manifest_sha256"):
        check_run_record(_record(split_manifest_sha256=None))
    check_run_record(_record())


def test_selection_on_validation_only():
    with pytest.raises(RunRecordGateError, match="test_official"):
        check_run_record(_record(selection_reason="test_official ndcg@10"))
    check_run_record(_record(selection_reason="validation ndcg@10"))
