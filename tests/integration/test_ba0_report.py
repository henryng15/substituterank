"""E02-REQ-91 (OKR-4): B-A0 read on validation P-A beside B0 and B1 (fixture workspace)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.evaluation import b_a0
from substituterank.evaluation.gates import check_run_record
from tests.ba0_fixture import ba0_config

pytestmark = [pytest.mark.integration, pytest.mark.fixture]


def test_ba0_beside_b0_b1(s1_workspace: Path, s1_bench: Path, tmp_path: Path):
    cfg = ba0_config(tmp_path, retrieval_cfg=s1_workspace)
    train_run = b_a0.train(cfg, tmp_path / "experiments", device="cpu")
    run = b_a0.evaluate(cfg, tmp_path / "experiments", benchmark_run=s1_bench, device="cpu")
    reports = json.loads((run / "metrics.json").read_text())
    assert set(reports) == {"P-A/es", "P-A/e"}
    record = json.loads((run / "run.json").read_text())
    check_run_record(record)
    for key, rep in reports.items():
        assert rep["protocol"] == "P-A" and rep["split"] == "validation"
        assert rep["systems"] == ["B0", "B1", "B-A0"] and rep["comparable_to"] is None
        for metric in ("ndcg@10", "ndcg@20", "map"):
            assert set(rep["metrics"][metric]) == {"B0", "B1", "B-A0"}
            assert rep["metrics"][metric]["B-A0"] == record["validation_metrics"][key][metric]
        assert Path(rep["per_query_paths"]["B-A0"]).is_file() and record["run_id"] in rep["run_ids"]
    # the evaluate run reproduces the training run's selected validation value
    trained = json.loads((train_run / "run.json").read_text())
    best = trained["selected_checkpoint"].rsplit("@", 1)[1]
    assert reports["P-A/es"]["metrics"]["ndcg@10"]["B-A0"] == pytest.approx(trained["validation_metrics"][best])
