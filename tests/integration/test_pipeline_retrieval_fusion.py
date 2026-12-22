"""E03-REQ-69, REQ-78, REQ-79: fused order repeats, the fuse stage is timed and startup health is recorded."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from substituterank.inference.pipeline import SearchPipeline, SearchRequest
from tests.conftest import REPO_ROOT
from tests.s1_fixture import edit_manifest, variant

pytestmark = [pytest.mark.integration, pytest.mark.fixture]

QUERY = "usb c cable 100w"
CT18_KEYS = {"extract", "retrieve_bm25", "retrieve_dense", "fuse", "rerank_student", "rerank_teacher", "verify",
             "rank_and_explain", "total"}
FRESH = ("import json, sys\n"
         "from substituterank.inference.pipeline import SearchPipeline, SearchRequest\n"
         "pipeline = SearchPipeline.from_config(sys.argv[1])\n"
         "r = pipeline.search(SearchRequest(query=sys.argv[2], system='RRF', top_k=100))\n"
         "print(json.dumps([[x.product_locale, x.product_id, x.score] for x in r.results]))\n")


def _fused(pipeline: SearchPipeline) -> list[list]:
    response = pipeline.search(SearchRequest(query=QUERY, system="RRF", top_k=100))
    assert response.system_id == "RRF" and response.degraded == []
    return [[r.product_locale, r.product_id, r.score] for r in response.results]


def test_fused_order_repeatable(s1_workspace: Path):
    pipeline = SearchPipeline.from_config(s1_workspace)
    first, second = _fused(pipeline), _fused(pipeline)
    env = {**os.environ, "PYTHONPATH": str(REPO_ROOT / "src")}
    out = subprocess.run([sys.executable, "-c", FRESH, str(s1_workspace), QUERY], capture_output=True, text=True,
                         check=True, cwd=REPO_ROOT, env=env)
    assert first == second == json.loads(out.stdout.strip().splitlines()[-1])
    assert len(first) > 1 and len({(loc, pid) for loc, pid, _ in first}) == len(first)


def test_fuse_stage_timing_recorded(s1_workspace: Path):
    pipeline = SearchPipeline.from_config(s1_workspace)
    for query in (QUERY, "phone case without ring", "65w usb-c cable"):
        timings = pipeline.search(SearchRequest(query=query, system="RRF")).timings_ms
        assert timings["fuse"] >= 0 and set(timings) <= CT18_KEYS
        assert {"retrieve_bm25", "retrieve_dense", "fuse", "total"} <= set(timings)


def test_startup_health_lists_modes_and_index_ids(s1_workspace: Path, tmp_path: Path):
    health = SearchPipeline.from_config(s1_workspace).health
    assert health["degraded"] == [] and health["status"] == "healthy"
    assert health["index_ids"] == ["b0-bm25", "b1-bge-small-flatip"]
    cfg = variant(s1_workspace, tmp_path)
    edit_manifest(tmp_path / "indexes" / "b1-bge-small-flatip", model_revision="other-sha")
    health = SearchPipeline.from_config(cfg).health
    assert health["degraded"] == ["lexical_only"] and health["status"] == "degraded"
    assert health["index_ids"] == ["b0-bm25"]
