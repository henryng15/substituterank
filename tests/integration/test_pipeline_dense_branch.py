"""E03-REQ-23: SearchPipeline loads the fine-tuned index with its own encoder and reports no degraded code."""

from __future__ import annotations

import pytest

from substituterank.inference.pipeline import SearchPipeline, SearchRequest
from tests.b2_fixture import b2_trained  # noqa: F401

pytestmark = [pytest.mark.integration, pytest.mark.fixture]


def test_finetuned_index_loads_healthy(b2_trained):
    pipeline = SearchPipeline.from_config(b2_trained[0])
    health = pipeline.health
    assert health["status"] == "healthy" and health["refused"] == {}
    assert "retrieve_dense" in health["loaded_stages"]
    ids = {(m["kind"], m["id"]) for m in health["manifests"]}
    assert {("model", "bi_encoder-b2-bge-small-ft"), ("index", "b2-bge-small-ft-flatip")} <= ids
    resp = pipeline.search(SearchRequest(query="usb c cable", system="B1", top_k=3))  # the dense branch
    assert resp.degraded == []
    assert resp.artifacts == {"index_ids": ["b2-bge-small-ft-flatip"],
                              "model_artifact_ids": ["bi_encoder-b2-bge-small-ft"]}
    assert len(resp.results) == 3 and {r.product_id for r in resp.results} <= {f"P00{i}" for i in range(1, 8)}
