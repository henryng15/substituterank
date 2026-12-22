"""E01-REQ-15, E01-REQ-16: tracking adapter mirrors the run record and never breaks it."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.common.run_record import CT11_FIELDS, RunContext

pytestmark = pytest.mark.unit


class FakeBackend:
    def __init__(self, fail: bool = False):
        self.calls: list[tuple[dict, dict]] = []
        self.fail = fail

    def log_run(self, run_id: str, params: dict, metrics: dict) -> None:
        if self.fail:
            raise RuntimeError("backend down")
        self.calls.append((params, metrics))


def _run(tmp_path: Path, tracker) -> Path:
    ctx = RunContext.start(
        experiments_root=tmp_path, capability="data", name="tracking-test", seed=13,
        config={"seed": 13, "conflict_rule": "majority"}, config_file="configs/data.yaml",
        command=["test"], tracker=tracker,
    )
    return ctx.finish(outcome="success", metrics={"n_products": 7})


def test_adapter_mirrors_params_and_metrics(tmp_path: Path):
    backend = FakeBackend()
    _run(tmp_path, backend)
    assert backend.calls == [({"seed": 13, "conflict_rule": "majority"}, {"n_products": 7})]


@pytest.mark.parametrize("tracker", ["failing", "none"])
def test_backend_failure_keeps_run_record(tmp_path: Path, tracker):
    backend = FakeBackend(fail=True) if tracker == "failing" else "none"
    run_dir = _run(tmp_path, backend)
    record = json.loads((run_dir / "run.json").read_text())
    assert set(CT11_FIELDS) <= set(record)
    log = (run_dir / "log.txt").read_text()
    warnings = [line for line in log.splitlines() if line.startswith("WARNING tracker")]
    assert len(warnings) == (1 if tracker == "failing" else 0)


@pytest.mark.unit
def test_mlflow_name_sanitizes_metric_keys():
    from substituterank.common.tracking import mlflow_name

    assert mlflow_name("chosen.ndcg@10") == "chosen.ndcg_at_10"
    assert mlflow_name("grid[0].k1") == "grid_0_.k1"
    assert mlflow_name("recall@100/es") == "recall_at_100/es"
