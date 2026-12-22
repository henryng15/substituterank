"""E06-REQ-02 (INV-2, INV-3): a trace holding a frozen-split query stops before the first request."""

from __future__ import annotations

from pathlib import Path

import pytest

from substituterank.inference.latency import PFRefused, replay, run_experiment
from tests.pf_fixture import HARDWARE, QUERIES, FakeClock, factory, stub_pipeline, workspace

pytestmark = pytest.mark.gate

REPLAY = {"system": "B4", "top_k": 5, "rerank_k": 20, "warmup_requests": 0}


class Spy:
    def __init__(self) -> None:
        self.calls = 0

    def search(self, _request):
        self.calls += 1
        raise AssertionError("no request may be sent")


def test_trace_with_frozen_query_stops(tmp_path: Path):
    spy = Spy()
    with pytest.raises(PFRefused, match="qt9") as err:
        replay(spy, [("q1", "usb c"), ("qt9", "frozen query")], REPLAY, tmp_path / "trace.jsonl",
               config_sha256="c", hardware="hw", validation_ids=set(QUERIES))
    assert err.value.code == "frozen_query" and spy.calls == 0 and not (tmp_path / "trace.jsonl").exists()
    cfg = workspace(tmp_path / "ws", trace_ids=["q1", "qt9"])
    built: list = []
    make = factory(FakeClock(), [10.0])
    with pytest.raises(PFRefused, match="qt9"):
        run_experiment(cfg, "teacher_only", experiments_root=tmp_path / "exp", hardware=HARDWARE, env={},
                       make_pipeline=lambda p: built.append(p) or make(p))
    assert built == [] and not (tmp_path / "exp").exists() and not (tmp_path / "ws" / "traces").exists()
    ok = replay(stub_pipeline(FakeClock(), [5.0]), [("q1", "usb c")], REPLAY, tmp_path / "ok.jsonl",
                config_sha256="c", hardware="hw", validation_ids=set(QUERIES))
    assert len(ok["rows"]) == 1
