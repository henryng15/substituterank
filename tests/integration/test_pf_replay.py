"""E06-REQ-03, 05, 06, 08, 19: trace replay through SearchPipeline, CT-18 rows, cold start, teacher-only row."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import pytest

from substituterank.inference.latency import CT18_FIELDS, replay, run_experiment, summarize
from substituterank.inference.pipeline import SearchPipeline
from tests.integration.test_rerank_stage import SCORES, StubEncoder, StubIndex
from tests.pf_fixture import HARDWARE, QUERIES, FakeClock, factory, report_of, rows, stub_pipeline, workspace
from tests.teacher_fixture import FUSED_Q1

pytestmark = [pytest.mark.integration, pytest.mark.fixture]

REPLAY = {"system": "B4", "top_k": 5, "rerank_k": 20, "warmup_requests": 0}


def _replay(pipeline, ids: list[str], out: Path, clock: FakeClock, **cfg) -> dict:
    return replay(pipeline, [(q, QUERIES[q]) for q in ids], {**REPLAY, **cfg}, out, config_sha256="cfg",
                  hardware="s0-hw", validation_ids=set(QUERIES), clock=clock)


def test_replay_follows_trace_file_order(tmp_path: Path):
    for n in (1, 2):  # two replays of one trace file order, each in its own workspace
        cfg = workspace(tmp_path / f"ws{n}", trace_ids=["q3", "q1", "q2"])
        run = run_experiment(cfg, "teacher_only", experiments_root=tmp_path / f"exp{n}", hardware=HARDWARE, env={},
                             make_pipeline=factory(FakeClock(), [10.0]))
        path = Path(report_of(run)["raw_trace_paths"]["teacher_only"])
        assert [r["query_id"] for r in rows(path)] == ["q3", "q1", "q2"]
        assert (path.parent / "queries.jsonl").read_bytes() == (tmp_path / f"ws{n}" / "trace.jsonl").read_bytes()


def test_one_ct18_row_per_request(tmp_path: Path):
    clock = FakeClock()
    out = _replay(stub_pipeline(clock, [10.0]), ["q1", "q2", "q3"], tmp_path / "trace.jsonl", clock)
    written = rows(tmp_path / "trace.jsonl")
    assert written == out["rows"] and len(written) == 3
    for row in written:
        assert set(CT18_FIELDS) <= set(row), set(CT18_FIELDS) - set(row)
        assert row["routed_to_teacher"] is True and row["rerank_k"] == 20 and row["concurrency"] == 1
        assert row["config_sha256"] == "cfg" and row["hardware"] == "s0-hw" and row["degraded"] == []
        assert row["stage_ms"]["total"] == pytest.approx(10.0) and row["stage_ms"]["rerank_teacher"] == pytest.approx(10.0)
    assert len({r["request_id"] for r in written}) == 3


def test_absent_stage_key_omitted(tmp_path: Path):
    clock = FakeClock()
    _replay(stub_pipeline(clock, dense=False), ["q1", "q2"], tmp_path / "t.jsonl", clock, system="RRF")
    for row in rows(tmp_path / "t.jsonl"):
        assert "retrieve_dense" not in row["stage_ms"] and "rerank_teacher" not in row["stage_ms"]
        assert set(row["stage_ms"]) == {"retrieve_bm25", "fuse", "total"} and row["rerank_k"] is None
        assert row["degraded"] == ["lexical_only"] and row["routed_to_teacher"] is False


def test_first_request_tagged_cold(tmp_path: Path):
    clock = FakeClock()
    ids = ["q1", "q2", "q3", "q4", "q1", "q2"]
    out = _replay(stub_pipeline(clock, [900.0, 100.0, 40.0, 60.0, 80.0, 20.0]), ids, tmp_path / "t.jsonl", clock)
    assert [r["phase"] for r in out["rows"]] == ["cold"] + ["warm"] * 5
    summary = summarize(out["rows"], 0, out["warm_wall_s"])
    assert summary["cold_start_ms"] == 900.0 and summary["total_ms"]["p99"] <= 100.0
    assert summary["n_warm"] == 5 and summary["qps"] == pytest.approx(5 / 0.3, abs=1e-3)


def test_teacher_only_reference_row(tmp_path: Path):
    quality = tmp_path / "b4-pool-metrics.json"
    quality.write_text(json.dumps({"rerank_k": 20, "grid": {"rerank_k=20": 0.4321}}))
    cfg = workspace(tmp_path, replay={"warmup_requests": 1}, experiments={"teacher_only": {
        "reference": "teacher_only",
        "variants": {"teacher_only": {"quality": {"file": str(quality), "ndcg@10": "grid.rerank_k=20"}}}}})
    clock = FakeClock()  # the teacher advances the harness clock: hand-computed totals
    run = run_experiment(cfg, "teacher_only", experiments_root=tmp_path / "exp", hardware=HARDWARE, env={},
                         make_pipeline=factory(clock, [300.0, 50.0]), clock=clock)
    (row,) = report_of(run)["rows"]
    assert row["label"] == "teacher_only" and row["reference"] is True and row["system"] == "B4"
    assert row["ndcg@10"] == 0.4321 and row["quality_source"] == str(quality)
    assert row["p95_ms"] == pytest.approx(50.0) and row["cold_start_ms"] == pytest.approx(300.0) and row["n_warm"] == 2
    assert "| teacher_only | B4 | 20 |" in (run / "pf_table.md").read_text()
    record = json.loads((tmp_path / "exp" / row["run_id"] / "run.json").read_text())
    assert record["protocol"] == "P-F" and record["per_query_outputs"] == row["raw_trace_path"]


class BarrierTeacher:
    """After `sequential` calls, each call waits until `parties` calls are in flight at once (BrokenBarrierError after
    5 s otherwise, which the pipeline serves as `no_rerank`): an undegraded row proves the requests overlapped."""

    artifact_id = "teacher-barrier"

    def __init__(self, parties: int, sequential: int):
        self.barrier, self.sequential, self.calls, self.lock = threading.Barrier(parties, timeout=5), sequential, 0, \
            threading.Lock()

    def __call__(self, _query: str, keys: list) -> dict:
        with self.lock:
            self.calls += 1
            n = self.calls
        if n > self.sequential:
            self.barrier.wait()
        return {k: SCORES.get(k[1], 0.0) for k in keys}


def test_concurrency_one_rows_unchanged(tmp_path: Path):
    """An explicit `concurrency: 1` replays exactly like the sequential default (same rows but request_id)."""
    ids = ["q1", "q2", "q3", "q4"]
    runs = []
    for name, extra in (("default", {}), ("c1", {"concurrency": 1})):
        clock = FakeClock()
        out = _replay(stub_pipeline(clock, [30.0, 10.0, 20.0]), ids, tmp_path / f"{name}.jsonl", clock,
                      warmup_requests=1, **extra)
        assert rows(tmp_path / f"{name}.jsonl") == out["rows"] and out["concurrency"] == 1
        runs.append(([{**{k: v for k, v in r.items() if k != "request_id"},  # retrieval stages use the real clock
                       "stage_ms": {s: r["stage_ms"][s] for s in ("rerank_teacher", "total")}} for r in out["rows"]],
                     out["warm_wall_s"]))
    assert runs[0] == runs[1]
    assert [r["query_id"] for r in runs[0][0]] == ids and {r["concurrency"] for r in runs[0][0]} == {1}
    assert runs[0][1] == pytest.approx(0.04)


def test_concurrent_replay_overlaps_requests(tmp_path: Path):
    """Concurrency 2: cold + warm-up run alone, then two client threads share the pipeline; every request is served
    (no barrier timeout), rows return in trace order, and qps counts only the concurrent part."""
    teacher = BarrierTeacher(parties=2, sequential=2)  # 1 cold + 1 warm-up
    pipeline = SearchPipeline(bm25=StubIndex(FUSED_Q1, "stub-bm25"), dense=StubIndex(FUSED_Q1, "stub-dense"),
                              encoder=StubEncoder(), teacher=teacher, rerank_k=20, clock=time.perf_counter)
    ids = ["q1", "q2", "q3", "q4", "q1", "q2"]
    out = replay(pipeline, [(q, QUERIES[q]) for q in ids], {**REPLAY, "warmup_requests": 1, "concurrency": 2},
                 tmp_path / "t.jsonl", config_sha256="cfg", hardware="s0-hw", validation_ids=set(QUERIES))
    assert [r["query_id"] for r in out["rows"]] == ids and [r["phase"] for r in out["rows"]] == ["cold"] + ["warm"] * 5
    assert [r["concurrency"] for r in out["rows"]] == [1, 1, 2, 2, 2, 2]
    assert all(r["degraded"] == [] and r["routed_to_teacher"] for r in out["rows"]) and teacher.calls == 6
    written = rows(tmp_path / "t.jsonl")
    assert sorted(r["request_id"] for r in written) == sorted(r["request_id"] for r in out["rows"])
    assert [r["query_id"] for r in written[:2]] == ["q1", "q2"]  # the sequential part is written first
    summary = summarize(out["rows"], 1, out["warm_wall_s"], out["concurrency"])
    assert summary["n_warm"] == 4 and summary["concurrency"] == 2
    assert summary["qps"] == pytest.approx(4 / out["warm_wall_s"], rel=1e-3)
    assert isinstance(out["torch_threads"], list)  # torch threads per client thread ([] when torch is not loaded)


def test_concurrency_experiment_writes_one_run_per_level(tmp_path: Path):
    cfg = workspace(tmp_path, experiments={"levels": {"variants": {"c1": {"replay": {"concurrency": 1}},
                                                                    "c2": {"replay": {"concurrency": 2}}}}})
    run = run_experiment(cfg, "levels", experiments_root=tmp_path / "exp", hardware=HARDWARE, env={},
                         make_pipeline=factory(FakeClock(), [10.0]))
    report = report_of(run)
    assert [(r["label"], r["concurrency"], r["n_warm"]) for r in report["rows"]] == [("c1", 1, 3), ("c2", 2, 3)]
    assert "concurrency [1, 2]" in report["limitations"][0]
    assert "| qps | concurrency |" in (run / "pf_table.md").read_text()
