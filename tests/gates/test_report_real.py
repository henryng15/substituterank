"""E07-REQ-34 on the real S6 runs (manual): every link of the built report resolves, and the counts are equal."""

from __future__ import annotations

from pathlib import Path

import pytest

from substituterank.common.config import load_config
from substituterank.evaluation import final_report as fr
from tests import report_fixture as rf
from tests.report_fixture import REPO_ROOT

pytestmark = [pytest.mark.gate, pytest.mark.needs_data, pytest.mark.slow]
SPEC = REPO_ROOT / "configs" / "report.yaml"


def test_real_report_links_resolve(tmp_path: Path, capsys):
    if not SPEC.is_file():
        pytest.skip("configs/report.yaml names the S6 frozen-evaluation runs; it is written after E02 story 4")
    if not fr.frozen_openings(REPO_ROOT / load_config(SPEC).get("experiments", "experiments")):
        pytest.skip("no S6 frozen-evaluation opening recorded yet (INV-3: the test splits open once, last)")
    code = fr.main(["--repo", str(REPO_ROOT), "--spec", str(SPEC), "--out", str(tmp_path)])
    out_dir = tmp_path / "docs" / "reports"
    found = rf.cites((out_dir / "technical-report.md").read_text())
    assert code == 0 and f"Linked numbers: {len(found)} of {len(found)}" in capsys.readouterr().out
    assert all((out_dir / p).resolve().is_file() for _, run, raws in found for p in (run, *raws))
