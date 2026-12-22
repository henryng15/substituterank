"""E06-REQ-11 (AD-22): no P-F number off the serving machine: a RunPod pod, another CPU, or a busy machine."""

from __future__ import annotations

from pathlib import Path

import pytest

from substituterank.inference.latency import PFRefused, run_experiment
from tests.pf_fixture import HARDWARE, FakeClock, factory, workspace

pytestmark = pytest.mark.gate


@pytest.mark.parametrize("env,hardware,code", [
    ({"RUNPOD_POD_ID": "abc123"}, HARDWARE, "training_pod"),
    ({}, {**HARDWARE, "cpu_model": "AMD EPYC 7B13"}, "hardware_mismatch"),
    ({}, {**HARDWARE, "logical_cpus": 32}, "hardware_mismatch"),
])
def test_no_pf_numbers_off_serving_machine(tmp_path: Path, env, hardware, code):
    cfg = workspace(tmp_path)
    with pytest.raises(PFRefused) as err:
        run_experiment(cfg, "teacher_only", experiments_root=tmp_path / "exp", hardware=hardware, env=env,
                       make_pipeline=factory(FakeClock(), [10.0]))
    assert err.value.code == code
    assert not (tmp_path / "exp").exists() and not (tmp_path / "traces").exists()


def test_busy_machine_refused(tmp_path: Path):
    cfg = workspace(tmp_path, replay={"max_load_1m": 1.0})
    with pytest.raises(PFRefused, match="machine_busy"):
        run_experiment(cfg, "teacher_only", experiments_root=tmp_path / "exp", hardware=HARDWARE, env={},
                       make_pipeline=factory(FakeClock(), [10.0]), loadavg=lambda: (6.5, 6.0, 5.0))
    assert not (tmp_path / "exp").exists()
    out = run_experiment(cfg, "teacher_only", experiments_root=tmp_path / "exp", hardware=HARDWARE, env={},
                         make_pipeline=factory(FakeClock(), [10.0]), loadavg=lambda: (0.4, 0.5, 0.5))
    assert (out / "metrics.json").is_file()
