"""E07-REQ-55: a drafted evidence-register row for every measured report number (BUILD_PLAN.md §5 fields)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests import report_fixture as rf

pytestmark = pytest.mark.gate
FIELDS = ["command", "config", "seed", "dataset_revision", "split_manifest_sha256", "hardware", "raw_log_path", "date"]


def _label(repo: Path, run_id: str) -> str:
    return json.loads(next((repo / "experiments").glob(f"**/{run_id}/run.json")).read_text())["evidence_label"]


def test_each_measured_number_has_a_draft_row(tmp_path: Path):
    repo = rf.mini(tmp_path)
    assert _label(repo, "fx-final-eval") == "MEASURED"
    result = rf.build(repo)
    rows = json.loads((repo / "docs/reports/evidence-rows.draft.json").read_text())["rows"]
    measured = [n for n in result["numbers"] if _label(repo, n["run_id"]) == "MEASURED"]
    assert len(measured) < len(result["numbers"])  # fx-b7-single-seed is IMPLEMENTED_UNVERIFIED: no row
    assert [r["number"] for r in rows] == [n["id"] for n in measured]
    for row in rows:
        assert all(row[f] not in (None, "", [], {}) for f in FIELDS), row["number"]
        assert row["status"] == "proposed: awaiting owner approval"
    final = [r for r in rows if r["run_id"] == "fx-final-eval"]
    assert final and all(r["dataset_revision"] == "9" * 40 for r in final)
