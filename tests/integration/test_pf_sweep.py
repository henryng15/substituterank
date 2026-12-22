"""E06-REQ-13 (rerank-K sweep holds every other factor) and E06-REQ-17 (embedding-size table)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from substituterank.inference.latency import rebuild_report, run_experiment
from tests.pf_fixture import HARDWARE, FakeClock, factory, report_of, rows, workspace

pytestmark = [pytest.mark.integration, pytest.mark.fixture]


def _flat(d: dict, prefix: str = "") -> dict:
    out = {}
    for k, v in d.items():
        out.update(_flat(v, f"{prefix}{k}.") if isinstance(v, dict) else {f"{prefix}{k}": v})
    return out


def test_rerank_k_sweep_holds_factors(tmp_path: Path):
    cfg = workspace(tmp_path, experiments={"rerank_k": {"rerank_k": [10, 20, 50, 100]}})
    report = report_of(run_experiment(cfg, "rerank_k", experiments_root=tmp_path / "exp", hardware=HARDWARE, env={},
                                      make_pipeline=factory(FakeClock(), [10.0])))
    assert [r["label"] for r in report["rows"]] == ["k10", "k20", "k50", "k100"]
    assert [r["rerank_k"] for r in report["rows"]] == [10, 20, 50, 100]
    configs = [_flat(yaml.safe_load((tmp_path / "exp" / r["run_id"] / "config.resolved.yaml").read_text()))
               for r in report["rows"]]
    differing = {k for c in configs for k in c if len({str(x.get(k)) for x in configs}) > 1}
    assert differing == {"replay.rerank_k"}
    for r in report["rows"]:
        assert {row["rerank_k"] for row in rows(Path(r["raw_trace_path"]))} == {r["rerank_k"]}
    assert len({r["config_sha256"] for r in report["rows"]}) == 4


def test_embedding_size_table_columns(tmp_path: Path):
    files = {}
    for dim, (r100, ndcg) in {384: (0.71, 0.40), 128: (0.62, 0.35)}.items():
        files[dim] = tmp_path / f"b1-d{dim}.json"
        files[dim].write_text(json.dumps({"P-B/es": {"recall@100": r100, "ndcg@10": ndcg}}))
    q = {d: {"file": str(f), "ndcg@10": "P-B/es.ndcg@10", "recall@100": "P-B/es.recall@100"} for d, f in files.items()}
    cfg = workspace(tmp_path, experiments={"embedding_dim": {"variants": {
        "d384": {"replay": {"system": "B1"}, "pipeline": {"rerank": {"teacher_dir": None}}, "quality": None},
        "d128": {"replay": {"system": "B1"}, "quality": q[128],
                 "pipeline": {"rerank": {"teacher_dir": None}, "dense": {"index_id": "stub-d128", "embedding_dim": 128}}}}}})
    run = run_experiment(cfg, "embedding_dim", experiments_root=tmp_path / "exp", hardware=HARDWARE, env={},
                         make_pipeline=factory(FakeClock(), [10.0]))
    report = report_of(run)
    assert [r["embedding_dim"] for r in report["rows"]] == [384, 128]
    assert report["rows"][0]["ndcg@10"] is None and any("d384" in lim for lim in report["limitations"])
    # the d384 quality run finishes later: set its source and re-join without replaying
    pf = yaml.safe_load(cfg.read_text())
    pf["experiments"]["embedding_dim"]["variants"]["d384"]["quality"] = q[384]
    cfg.write_text(yaml.safe_dump(pf, sort_keys=False))
    table = report_of(rebuild_report(cfg, "embedding_dim", [r["run_id"] for r in report["rows"]],
                                     experiments_root=tmp_path / "exp"))
    assert len(table["rows"]) == 2
    for row, dim in zip(table["rows"], (384, 128)):
        assert row["embedding_dim"] == dim and row["rerank_k"] is None and row["routed_to_teacher_fraction"] == 0.0
        assert row["recall@100"] == {384: 0.71, 128: 0.62}[dim] and row["ndcg@10"] == {384: 0.40, 128: 0.35}[dim]
        assert row["index_size_mb"] == pytest.approx(2.0 + dim / 100) and row["p95_ms"] is not None
    assert not any("quality not linked" in lim for lim in table["limitations"])
