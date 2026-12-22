"""E06-REQ-20: the `bench` replay on the serving machine writes CT-18 and CT-11 under one run_id (AD-22).

Manual, on the quiet serving machine only: `uv run pytest -m bench tests/bench/test_pf_replay.py -p no:cacheprovider`.
Writes real runs to experiments/ and benchmarks/traces/. Skips when an input is missing or the machine is refused.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.common.config import load_config
from substituterank.common.hardware import probe
from substituterank.inference.latency import PFRefused, check_quiet, check_serving_machine, run_experiment
from tests.conftest import REPO_ROOT

pytestmark = [pytest.mark.bench, pytest.mark.needs_data, pytest.mark.slow]

CONFIG = REPO_ROOT / "configs" / "pf.yaml"


def _ready() -> dict:
    cfg = load_config(CONFIG)
    pipeline = load_config(REPO_ROOT / cfg["pipeline_config"])
    needed = [cfg["serving_hardware_run"], cfg["trace"]["file"], f"{cfg['trace']['file']}.meta.json",
              "data/processed/examples.parquet",
              Path(pipeline.get("indexes_dir", "indexes")) / pipeline["bm25"]["index_id"] / "MANIFEST.json",
              Path("indexes") / cfg["pipeline"]["dense"]["index_id"] / "MANIFEST.json",
              Path(cfg["pipeline"]["rerank"]["teacher_dir"]) / "MANIFEST.json"]
    missing = [str(p) for p in needed if not (REPO_ROOT / p).exists()]
    if missing:
        pytest.skip(f"P-F inputs missing (build the trace: `python -m benchmarks.pf trace`): {', '.join(missing)}")
    try:
        check_serving_machine(REPO_ROOT / cfg["serving_hardware_run"], probe())
        check_quiet(cfg["replay"].get("max_load_1m"))
    except PFRefused as exc:
        pytest.skip(f"not the quiet serving machine: {exc}")
    return cfg


@pytest.mark.parametrize("experiment", ["teacher_only", "rerank_k"])
def test_bench_run_writes_trace_and_run_record(experiment: str, monkeypatch):
    _ready()
    monkeypatch.chdir(REPO_ROOT)
    report_dir = run_experiment(CONFIG, experiment)
    report = json.loads((report_dir / "metrics.json").read_text())
    for row in report["rows"]:
        trace = REPO_ROOT / "benchmarks" / "traces" / row["run_id"] / "trace.jsonl"
        record = json.loads((REPO_ROOT / "experiments" / row["run_id"] / "run.json").read_text())
        assert trace.is_file() and record["run_id"] == row["run_id"] and record["per_query_outputs"] == str(trace.relative_to(REPO_ROOT))
        assert row["n_warm"] > 0 and row["hardware"] == Path(load_config(CONFIG)["serving_hardware_run"]).name
    print((report_dir / "pf_table.md").read_text())
