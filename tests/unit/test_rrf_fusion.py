"""E03-REQ-65 … REQ-68, REQ-70: RRF scores, branch depth, dedupe, tie-break and the recorded k choice."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.common.run_record import RunContext
from substituterank.evaluation.run_baselines import choose_rrf_k
from substituterank.inference.pipeline import SearchPipeline, SearchRequest
from substituterank.retrieval.fusion import rrf_fuse

pytestmark = pytest.mark.unit

A, B, C, D = (("us", f"P{x}") for x in "ABCD")


def test_rrf_scores_and_order():
    fused = rrf_fuse([[A, B, C], [B, D, A]], k=60)  # F-FUSE: BM25 then dense
    assert [key for key, _ in fused] == [B, A, D, C]
    scores = dict(fused)
    for key, expected in ((A, 0.032266), (B, 0.032522), (C, 0.015873), (D, 0.016129)):
        assert scores[key] == pytest.approx(expected, abs=1e-6)


class _Index:
    def __init__(self, keys: list[tuple[str, str]], index_id: str):
        self.keys, self.manifest = keys, {"index_id": index_id, "model_artifact_id": "model-x"}


def test_branch_depth_and_top_100(monkeypatch):
    keys = [("us", f"P{i:03d}") for i in range(210)]
    pipeline = SearchPipeline(bm25=_Index(keys, "bm25-x"), dense=_Index(keys, "dense-x"),  # type: ignore[arg-type]
                              encoder=object())  # type: ignore[arg-type]
    depths: dict[str, list[int]] = {"bm25": [], "dense": []}

    def branch(name: str, rows: range):
        def run(request: SearchRequest):
            depths[name].append(request.top_k)
            return [(r, 1.0 - i / 1000) for i, r in enumerate(rows)][:request.top_k]
        return run

    monkeypatch.setattr(pipeline, "retrieve_bm25", branch("bm25", range(120)))
    monkeypatch.setattr(pipeline, "retrieve_dense", branch("dense", range(90, 210)))  # rows 90..119 shared
    for top_k in (100, 150):
        response = pipeline.search(SearchRequest(query="q", system="RRF", top_k=top_k))
        assert len(response.results) == 100 and response.degraded == []
        assert len({(r.product_locale, r.product_id) for r in response.results}) == 100
    assert depths == {"bm25": [100, 100], "dense": [100, 100]}


def test_dedupe_by_locale_and_product_id():
    p1 = ("us", "P1")
    bm25 = [("us", "X1"), p1, ("us", "X3"), ("us", "X4"), p1]
    fused = rrf_fuse([bm25, [p1, ("us", "Y2")]], k=60)
    keys = [key for key, _ in fused]
    assert keys.count(p1) == 1 and len(keys) == len(set(keys))
    assert dict(fused)[p1] == pytest.approx(1 / 62 + 1 / 61)
    assert dict(fused)[("us", "X4")] == pytest.approx(1 / 64)  # positional ranks are kept after the duplicate


def test_equal_scores_break_by_product_key():
    x, y = ("us", "B000000002"), ("us", "B000000001")
    fused = rrf_fuse([[x], [y]], k=60)
    assert fused[0][1] == fused[1][1] == pytest.approx(1 / 61)
    assert [key for key, _ in fused] == [y, x]


def test_rrf_k_choice_recorded(tmp_path: Path):
    stub = {10: 0.41, 60: 0.47, 100: 0.47}  # validation Recall@100 per k; 100 ties 60, the earlier value wins
    fields = choose_rrf_k(stub, metric="recall@100", labels=["E", "S"], dense_index_id="b1-bge-small-flatip")
    ctx = RunContext.start(experiments_root=tmp_path, capability="eval", name="rrf-k-validation", seed=13,
                           config={"fusion": {"grid": list(stub)}}, config_file=None, command=["fixture"])
    ctx.record.update(fields)
    run = json.loads((ctx.finish(outcome="success") / "run.json").read_text())
    assert run["rrf_k"] == 60 and run["dense_index_id"] == "b1-bge-small-flatip"
    assert "recall@100" in run["selection_reason"] and "validation" in run["selection_reason"]
    assert run["validation_metrics"] == {"k=10": 0.41, "k=60": 0.47, "k=100": 0.47}
