"""E02-REQ-79 … REQ-81: S1 benchmark reports on the fixture."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.evaluation.run_baselines import COMPARED
from tests.s1_fixture import check_ranking_reports, check_recall_reports

pytestmark = [pytest.mark.integration, pytest.mark.fixture]


def _reports(run: Path) -> dict:
    return json.loads((run / "metrics.json").read_text())


def test_ranking_reports_shape(s1_bench: Path, s1_workspace: Path):
    manifest = json.loads((s1_workspace.parent / "processed" / "splits" / "MANIFEST.json").read_text())
    check_ranking_reports(_reports(s1_bench), manifest["split_manifest_sha256"])


def test_recall_reports_shape(s1_bench: Path):
    check_recall_reports(_reports(s1_bench))


def test_b1_minus_b0_comparisons(s1_bench: Path):
    for key, rep in _reports(s1_bench).items():
        comps = rep["comparisons"]
        assert [c["metric"] for c in comps] == COMPARED[rep["protocol"]], key
        for c in comps:
            assert (c["system_a"], c["system_b"], c["paired"]) == ("B1", "B0", True)
            assert c["ci95_low"] <= c["delta"] <= c["ci95_high"] and c["n_resamples"] == 200
    assert (s1_bench / "comparisons.md").read_text()
