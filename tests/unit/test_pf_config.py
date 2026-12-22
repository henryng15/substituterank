"""E06-REQ-14: a rerank K outside {10, 20, 50, 100} is rejected before the first request."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from substituterank.inference.latency import PFRefused, run_experiment
from tests.pf_fixture import HARDWARE, FakeClock, factory, workspace

pytestmark = pytest.mark.unit


def test_rerank_k_outside_set_rejected(tmp_path: Path):
    built: list = []
    cfg = workspace(tmp_path, replay={"rerank_k": 30})
    make = factory(FakeClock(), [10.0])
    with pytest.raises(PFRefused, match="rerank_k") as err:
        run_experiment(cfg, "teacher_only", experiments_root=tmp_path / "exp", hardware=HARDWARE, env={},
                       make_pipeline=lambda p: built.append(p) or make(p))
    assert err.value.code == "config" and built == [] and not (tmp_path / "exp").exists()
    sweep = yaml.safe_load(cfg.read_text())
    sweep["replay"]["rerank_k"] = 20
    sweep["experiments"] = {"rerank_k": {"rerank_k": [10, 30]}}
    cfg.write_text(yaml.safe_dump(sweep))
    with pytest.raises(PFRefused, match="rerank_k 30"):
        run_experiment(cfg, "rerank_k", experiments_root=tmp_path / "exp", hardware=HARDWARE, env={},
                       make_pipeline=lambda p: built.append(p) or make(p))
    assert built == [] and not (tmp_path / "traces").exists()
