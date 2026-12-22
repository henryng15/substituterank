"""E06-REQ-16 (HNSW without measured recall) and E06-REQ-18 (reduced index with a full-size encoder) start
`lexical_only` (FP-5, INV-16); with recall, or with the matching `dense.embedding_dim`, they serve."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from substituterank.evaluation import run_baselines as rb
from substituterank.inference.pipeline import SearchPipeline, SearchRequest
from substituterank.retrieval.dense import DenseIndex, ann_recall, build_hnsw
from tests.s1_fixture import variant

pytestmark = [pytest.mark.integration, pytest.mark.fixture]

DENSE = "b1-bge-small-flatip"
QUERY = SearchRequest(query="usb c cable 100w", system="B1", top_k=3)


def _with_dense(s1_workspace: Path, tmp: Path, **dense) -> Path:
    cfg = yaml.safe_load(s1_workspace.read_text())
    return variant(s1_workspace, tmp, dense={**cfg["dense"], **dense})


def test_hnsw_without_recall_lexical_only(s1_workspace: Path, tmp_path: Path):
    cfg = _with_dense(s1_workspace, tmp_path, index_id="b1-hnsw")
    indexes = tmp_path / "indexes"
    flat = DenseIndex.load(indexes / DENSE)
    build_hnsw(flat, index_id="b1-hnsw", m=8, ef_construction=40, ef_search=64).save(indexes / "b1-hnsw")
    p = SearchPipeline.from_config(cfg)
    assert p.health["degraded"] == ["lexical_only"] and p.health["refused"] == {"retrieve_dense": "ann_recall"}
    hnsw = build_hnsw(flat, index_id="b1-hnsw", m=8, ef_construction=40, ef_search=64)
    ann_recall(hnsw, flat, flat.vectors[:4], 3)
    hnsw.save(indexes / "b1-hnsw")
    served = SearchPipeline.from_config(cfg)
    assert served.health["degraded"] == [] and served.dense.manifest["ann_recall"]["k"] == 3
    exact = SearchPipeline.from_config(_with_dense(s1_workspace, tmp_path / "exact"))
    assert [r.product_id for r in served.search(QUERY).results] == [r.product_id for r in exact.search(QUERY).results]


def test_dimension_mismatch_lexical_only(s1_workspace: Path, tmp_path: Path):
    base = variant(s1_workspace, tmp_path / "base")
    pf = tmp_path / "pf.yaml"
    pf.write_text(yaml.safe_dump({"seed": 13, "pipeline_config": str(base), "indexes": {"reduced": [
        {"source_index_id": DENSE, "index_id": "b1-d4", "embedding_dim": 4}]}}))
    (out,) = rb.build_reduced(pf, tmp_path / "experiments")
    reduced = DenseIndex.load(out)
    assert reduced.manifest["embedding_dim"] == 4 and reduced.manifest["reduction"] == {"method": "truncate",
                                                                                         "from_dim": 8}
    cfg = yaml.safe_load(base.read_text())
    mismatch = base.parent / "mismatch.yaml"
    mismatch.write_text(yaml.safe_dump({**cfg, "dense": {**cfg["dense"], "index_id": "b1-d4"}}))
    p = SearchPipeline.from_config(mismatch)
    assert p.health["degraded"] == ["lexical_only"] and p.health["refused"] == {"retrieve_dense": "embedding_dim"}
    matched = base.parent / "matched.yaml"
    matched.write_text(yaml.safe_dump({**cfg, "dense": {**cfg["dense"], "index_id": "b1-d4", "embedding_dim": 4}}))
    served = SearchPipeline.from_config(matched)
    assert served.health["degraded"] == [] and served.encoder.encode(["usb"], query=True).shape == (1, 4)
    assert len(served.search(QUERY).results) == 3
    full = base.parent / "full.yaml"  # a full-size index refused under a reduced `embedding_dim`
    full.write_text(yaml.safe_dump({**cfg, "dense": {**cfg["dense"], "embedding_dim": 4}}))
    assert SearchPipeline.from_config(full).health["refused"] == {"retrieve_dense": "embedding_dim"}
