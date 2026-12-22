"""E02-REQ-91, REQ-92: the real B-A0 validation report, or B-A0 recorded DEFERRED with the owner's reason."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.evaluation import b_a0
from substituterank.evaluation.gates import check_run_record
from tests.conftest import REPO_ROOT

pytestmark = pytest.mark.gate


def test_ba0_deferred_record(tmp_path: Path):
    path = b_a0.write_deferred(tmp_path / "b-a0-deferred.json", "no compute for B-A0", decided_by="owner")
    entry = json.loads(path.read_text())
    assert entry["system_id"] == "B-A0" and entry["evidence_label"] == "DEFERRED"
    assert entry["reason"] == "no compute for B-A0" and not list(tmp_path.glob("*ba0-train*"))
    with pytest.raises(ValueError, match="reason"):
        b_a0.write_deferred(tmp_path / "empty.json", "  ")
    assert b_a0.main(["defer", "--reason", "no compute for B-A0", "--out", str(tmp_path / "cli.json")]) == 0
    assert json.loads((tmp_path / "cli.json").read_text())["evidence_label"] == "DEFERRED"


@pytest.mark.needs_data
def test_ba0_validation_report():
    runs = sorted((REPO_ROOT / "experiments").glob("*-eval-b-a0-validation-s*"))
    if not runs:
        pytest.skip("no real B-A0 validation run yet (needs the owner's download and compute approvals)")
    record = json.loads((runs[-1] / "run.json").read_text())
    check_run_record(record)
    for rep in json.loads((runs[-1] / "metrics.json").read_text()).values():
        assert rep["systems"] == ["B0", "B1", "B-A0"] and rep["comparable_to"] is None
        assert rep["split"] == "validation" and rep["metrics"]["ndcg@10"]["B-A0"] is not None
        assert Path(rep["per_query_paths"]["B-A0"]).is_file()
