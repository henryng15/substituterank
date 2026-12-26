"""E06-REQ-07, 09, 10 (OKR-8): warm percentiles, per-stage breakdown, throughput and sizes (story 1);
E06-REQ-38 … REQ-40 (OKR-9, AD-22): teacher p95 ÷ student p95, only on one hardware record (story 2)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from substituterank.evaluation.distill_metrics import SpeedupRefused, speedup
from substituterank.inference.latency import (PFRefused, check_replay, frozen_sha256, resources, size_mb, summarize,
                                              throughput, variants)
from tests.pf_fixture import FakeClock, stub_pipeline

pytestmark = pytest.mark.unit


def test_speedup_same_hardware():
    out = speedup({"hardware": "hw-a", "p95_ms": 400.0}, {"hardware": "hw-a", "p95_ms": 100.0}, threshold=5.0)
    assert out["speedup"] == pytest.approx(4.0) and out["hardware"] == "hw-a" and out["verdict"] == "not_met"
    assert speedup({"hardware": "hw-a", "p95_ms": 400.0}, {"hardware": "hw-a", "p95_ms": 100.0},
                   threshold=None)["verdict"] == "threshold_unset"


def test_speedup_refused_across_hardware():
    with pytest.raises(SpeedupRefused, match="hardware_mismatch") as err:
        speedup({"hardware": "hw-a", "p95_ms": 400.0}, {"hardware": "hw-b", "p95_ms": 100.0}, threshold=5.0)
    assert err.value.code == "hardware_mismatch"


def _row(phase: str, total: float, **stages: float) -> dict:
    return {"phase": phase, "stage_ms": {**stages, "total": total}, "routed_to_teacher": "rerank_teacher" in stages,
            "degraded": []}


def test_warm_percentiles_hand_values():
    rows = [_row("cold", 900.0), _row("warm", 500.0)] + [_row("warm", 10.0 * i) for i in range(1, 11)]
    out = summarize(rows, warmup_requests=1, warm_wall_s=1.0)
    assert out["total_ms"] == {"p50": 55.0, "p95": 95.5, "p99": 99.1} and out["p95_ms"] == 95.5
    assert out["n_requests"] == 12 and out["n_warm"] == 10 and out["cold_start_ms"] == 900.0


def test_per_stage_percentiles():
    rows = [_row("cold", 50.0, rerank_teacher=40.0)] + [_row("warm", 20.0, rerank_teacher=float(i), fuse=0.5)
                                                         for i in range(1, 11)]
    out = summarize(rows, warmup_requests=0, warm_wall_s=1.0)
    assert out["stage_ms"]["rerank_teacher"] == {"p50": 5.5, "p95": 9.55, "p99": 9.91}
    assert "rerank_student" not in out["stage_ms"] and list(out["stage_ms"]) == ["fuse", "rerank_teacher"]
    assert out["routed_to_teacher_fraction"] == 1.0


def test_throughput_and_sizes(tmp_path: Path):
    assert throughput(10, 2.0, 1) == {"qps": 5.0, "concurrency": 1}
    model = tmp_path / "model"
    model.mkdir()
    with (model / "model.safetensors").open("wb") as fh:
        fh.truncate(12_500_000)
    assert size_mb([model]) == 12.5 and size_mb([model / "model.safetensors"]) == 12.5
    out = resources(stub_pipeline(FakeClock()), [model])
    assert out["model_mb"] == 12.5 and out["peak_rss_mb"] > 0
    assert out["indexes"]["stub-bm25"] == {"index_type": "bm25s", "embedding_dim": None, "size_mb": 2.0,
                                          "build_seconds": 1.5, "ann_recall": None}
    assert out["indexes"]["stub-dense-d384"]["size_mb"] == 3.84 and out["index_size_mb"] == 5.84


@pytest.mark.parametrize("bad", [0, -1, 1.5, "2", True, None])
def test_concurrency_must_be_positive_int(bad):
    with pytest.raises(PFRefused, match="concurrency") as err:
        check_replay({"rerank_k": 50, "concurrency": bad})
    assert err.value.code == "config"
    check_replay({"rerank_k": 50, "concurrency": 4})
    check_replay({"rerank_k": 50})  # absent: sequential


def test_frozen_concurrency_levels_expand(tmp_path: Path):
    doc = {"frozen": {"system": "B8", "rerank_k": 50}, "rerank": {"rerank_k": 50}}
    doc["config_sha256"] = frozen_sha256(doc)
    frozen = tmp_path / "frozen.yaml"
    frozen.write_text(yaml.safe_dump(doc))
    pf = {"replay": {"system": "B4", "rerank_k": 20, "top_k": 10, "concurrency": 1},
          "experiments": {"final": {"frozen": str(frozen)},
                          "levels": {"frozen": str(frozen), "concurrency": [1, 2, 4]}}}
    assert list(variants(pf, "final")) == ["final"]
    levels = variants(pf, "levels")
    assert list(levels) == ["c1", "c2", "c4"]
    assert [v["replay"]["concurrency"] for v in levels.values()] == [1, 2, 4]
    assert {(v["replay"]["system"], v["replay"]["rerank_k"], v["frozen_sha256"]) for v in levels.values()} == {
        ("B8", 50, doc["config_sha256"])}
    pf["experiments"]["levels"]["concurrency"] = [0]
    with pytest.raises(PFRefused, match="concurrency"):
        variants(pf, "levels")
