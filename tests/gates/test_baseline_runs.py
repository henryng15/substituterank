"""E02-REQ-79, REQ-80, REQ-85 on real data: the stored S1 benchmark and the evidence proposal."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.evaluation.run_baselines import GateError, latest_run
from tests.conftest import REPO_ROOT
from tests.s1_fixture import check_proposal, check_ranking_reports, check_recall_reports

pytestmark = [pytest.mark.gate, pytest.mark.needs_data]

EXPERIMENTS = REPO_ROOT / "experiments"


def _latest(name: str) -> Path:
    try:
        return latest_run(EXPERIMENTS, name)
    except GateError:
        pytest.skip(f"no stored {name} run yet")


def test_s1_ranking_reports():
    reports = json.loads((_latest("eval-s1-benchmark-validation-s13") / "metrics.json").read_text())
    manifest = json.loads((REPO_ROOT / "data" / "processed" / "splits" / "MANIFEST.json").read_text())
    check_ranking_reports(reports, manifest["split_manifest_sha256"])


def test_s1_recall_reports():
    check_recall_reports(json.loads((_latest("eval-s1-benchmark-validation-s13") / "metrics.json").read_text()))


def test_evidence_rows_proposed():
    path = _latest("eval-s1-reproducibility-gate-s13") / "evidence_proposal.json"
    if not path.exists():
        pytest.skip("both reproducibility gates have not passed together yet")
    check_proposal(path)
