"""E06-REQ-70 (OKR-8, S6): the trace replays on the frozen cascade configuration and writes the final P-F table;
every CT-18 row carries the frozen SHA-256.

Manual, on the quiet serving machine only, after `cascade_report freeze`:
  uv run pytest -m bench tests/bench/test_pf_final.py -p no:cacheprovider
Writes real runs to experiments/ and benchmarks/traces/. Skips when an input is missing or the machine is refused.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.common.config import load_config
from substituterank.inference.latency import frozen_sha256, run_experiment
from tests.bench.test_pf_replay import CONFIG, _ready
from tests.conftest import REPO_ROOT

pytestmark = [pytest.mark.bench, pytest.mark.needs_data, pytest.mark.slow]


def test_final_table_on_frozen_config(monkeypatch):
    frozen = REPO_ROOT / load_config(CONFIG)["experiments"]["final"]["frozen"]
    if not frozen.is_file():
        pytest.skip(f"no frozen cascade config at {frozen} (run `cascade_report freeze` after the S5 choice)")
    _ready()
    doc = load_config(frozen)
    assert frozen_sha256(doc) == doc["config_sha256"]
    monkeypatch.chdir(REPO_ROOT)
    report_dir = run_experiment(CONFIG, "final")
    (row,) = json.loads((report_dir / "metrics.json").read_text())["rows"]
    trace = [json.loads(ln) for ln in Path(row["raw_trace_path"]).read_text().splitlines() if ln.strip()]
    assert trace and {r["config_sha256"] for r in trace} == {doc["config_sha256"]} == {row["config_sha256"]}
    print((report_dir / "pf_table.md").read_text())
