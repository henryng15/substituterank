"""E06-REQ-12 (INV-22): a P-F report names protocol, split hash, command, config hash, seed, hardware, trace hash
and raw trace paths, or it is not built."""

from __future__ import annotations

from pathlib import Path

import pytest

from substituterank.inference.latency import PF_LABELS, PFRefused, build_pf_report, run_experiment
from tests.pf_fixture import HARDWARE, SPLIT_HASH, FakeClock, factory, report_of, workspace

pytestmark = pytest.mark.gate


def test_pf_report_requires_labels(tmp_path: Path):
    cfg = workspace(tmp_path)
    report = report_of(run_experiment(cfg, "teacher_only", experiments_root=tmp_path / "exp", hardware=HARDWARE,
                                      env={}, make_pipeline=factory(FakeClock(), [10.0])))
    assert len(PF_LABELS) == 8 and all(report[k] not in (None, "", [], {}) for k in PF_LABELS)
    assert report["protocol"] == "P-F" and report["split_manifest_sha256"] == SPLIT_HASH
    assert report["hardware"] == HARDWARE and Path(report["raw_trace_paths"]["teacher_only"]).is_file()
    header = {k: report[k] for k in PF_LABELS}
    with pytest.raises(PFRefused, match="seed") as err:
        build_pf_report({k: v for k, v in header.items() if k != "seed"}, report["rows"])
    assert err.value.code == "report_labels"
    with pytest.raises(PFRefused, match="P-F"):
        build_pf_report({**header, "protocol": "P-B"}, report["rows"])


def test_pf_report_speedup_against_the_reference(tmp_path: Path):
    """E06-REQ-38/39: each row gets reference p95 / its p95; a row on other hardware gets none."""
    cfg = workspace(tmp_path)
    report = report_of(run_experiment(cfg, "teacher_only", experiments_root=tmp_path / "exp", hardware=HARDWARE,
                                      env={}, make_pipeline=factory(FakeClock(), [10.0])))
    header = {k: report[k] for k in PF_LABELS}
    rows = [{"label": "teacher", "reference": True, "hardware": "hw-a", "p95_ms": 400.0},
            {"label": "student", "reference": False, "hardware": "hw-a", "p95_ms": 100.0},
            {"label": "elsewhere", "reference": False, "hardware": "hw-b", "p95_ms": 50.0}]
    out = {r["label"]: r["p95_speedup_vs_reference"] for r in build_pf_report(header, rows)["rows"]}
    assert out == {"teacher": 1.0, "student": 4.0, "elsewhere": None}
