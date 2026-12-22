"""E05-REQ-51 … REQ-53, REQ-55, REQ-56, REQ-58 (OKR-5, OKR-7, INV-2, INV-22): the B6-rules vs B4 report on
the fixture workspace (`tests/b6_fixture.py`; stub teacher scores, fixture values only)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from substituterank.constraints.evaluator import ConstraintState
from substituterank.evaluation import b6_report as b6
from substituterank.evaluation.constraint_metrics import CONSTRAINT_TYPES
from substituterank.evaluation.eval_data import data_dirs
from substituterank.evaluation.guard import FrozenSplitError
from substituterank.evaluation.report import ReportError
from tests.b6_fixture import StubScorer, s3_exit

pytestmark = [pytest.mark.gate, pytest.mark.fixture]


@pytest.fixture(scope="module")
def s3(tmp_path_factory: pytest.TempPathFactory) -> dict:
    ws = s3_exit(tmp_path_factory.mktemp("b6"))
    ws["metrics"] = json.loads((ws["report"] / "metrics.json").read_text())
    return ws


def _row(s3: dict) -> dict:
    return dict(s3["metrics"]["P-D"]["rows"][0])


def test_s3_exit_report_rows(s3: dict):
    pd = s3["metrics"]["P-D"]
    v0 = json.loads(s3["freeze"].read_text())
    assert pd["challenge_freeze_sha256"] == v0["sha256"] and pd["protocol"] == "P-D"
    rows = pd["rows"]
    assert [(r["system_id"], r["constraint_type"]) for r in rows] == [(s, t) for s in b6.SYSTEMS
                                                                      for t in CONSTRAINT_TYPES]
    for r in rows:
        assert {"violation_rate", "false_eligibility_rate", "unknown_detection_rate"} <= set(r)
        assert r["challenge_freeze_sha256"] == v0["sha256"]
    b4 = pd["metrics"]["unknown_detection_rate"]["B4"]
    assert b4 == 0.0  # B4 reports no Unknown; B6-rules reads the missing wattage as Unknown
    assert pd["metrics"]["unknown_detection_rate"]["B6-rules"] > 0


def test_suitable_at_10_on_validation_only(s3: dict):
    rows = {r["system_id"]: r for r in s3["metrics"]["suitable"]}
    assert set(rows) == set(b6.SYSTEMS) and all(r["split"] == "validation" for r in rows.values())
    assert all(isinstance(r["suitable@10"], float) for r in rows.values())
    with pytest.raises(FrozenSplitError):
        b6.run(s3["cfg"], "test_official", "filter", s3["exp"])


def test_policy_comparison_rows(s3: dict):
    rows = s3["metrics"]["policies"]
    assert [r["violation_policy"] for r in rows] == ["filter", "demote"]
    for r in rows:
        assert isinstance(r["suitable@10"], float) and "false_eligibility_rate" in r
        assert r["false_eligibility_source"] == "P-D v0"


def test_counter_metrics_required(s3: dict):
    row = _row(s3)
    b6.check_pd_row(row)
    for column in ("unknown_detection_rate", "suitable@10", "ndcg@10"):
        with pytest.raises(ReportError, match=column):
            b6.check_pd_row({k: v for k, v in row.items() if k != column})


def test_provenance_fields_required(s3: dict):
    row = _row(s3)
    for field in ("challenge_freeze_sha256", "seed"):
        with pytest.raises(ReportError, match=field):
            b6.check_pd_row({k: v for k, v in row.items() if k != field})


def test_shortfall_recorded_with_analysis(s3: dict, tmp_path: Path):
    reading = {"B4": {"violation_rate": 0.2, "false_eligibility_rate": 0.25},
               "B6-rules": {"violation_rate": 0.2, "false_eligibility_rate": 0.1}}  # not lower on violation rate
    analysis = tmp_path / "error_analysis.json"
    analysis.write_text("{}")
    entries = b6.shortfalls(reading, analysis)
    assert [(e["metric"], e["error_analysis"]) for e in entries] == [("violation_rate", str(analysis))]
    with pytest.raises(ReportError, match="error analysis"):
        b6.shortfalls(reading, tmp_path / "missing.json")
    real = s3["metrics"]
    assert isinstance(real["shortfall"], list)
    path = Path(s3["report"]) / "error_analysis.json"
    cases = json.loads(path.read_text())
    assert set(cases) == {"false_eligible", "missed_unknown"}
    assert all(set(c["gold_states"]) <= {s.value for s in ConstraintState} for c in cases["false_eligible"])


def test_challenge_run_refuses_before_freeze(s3: dict, tmp_path: Path):
    """Before the owner freezes `v0`, the challenge run stops with the reason and writes no run."""
    cfg = yaml.safe_load(Path(s3["cfg"]).read_text())
    manifest = json.loads(data_dirs(cfg)[1].read_text())
    manifest["splits"]["challenge"] = {"freeze_manifest": None, "frozen": True}
    splits = tmp_path / "processed" / "splits"
    splits.mkdir(parents=True)
    (splits / "MANIFEST.json").write_text(json.dumps(manifest))
    data = yaml.safe_load(Path(cfg["data_config"]).read_text())
    data.update(processed_dir=str(tmp_path / "processed"))
    (tmp_path / "data.yaml").write_text(yaml.safe_dump(data))
    cfg["data_config"] = str(tmp_path / "data.yaml")
    path = tmp_path / "b6.yaml"
    path.write_text(yaml.safe_dump(cfg))
    with pytest.raises(ValueError, match="not frozen yet"):
        b6.run(path, "challenge", "filter", tmp_path / "exp", scorer=StubScorer())
    assert not (tmp_path / "exp").exists()
