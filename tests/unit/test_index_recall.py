"""E06-REQ-15: the HNSW builder records approximate recall against exact top-K in its CT-10 manifest."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from substituterank.retrieval.dense import DenseIndex, ann_recall, build_hnsw
from substituterank.retrieval.manifests import read_manifest

pytestmark = pytest.mark.unit


class StubANN:
    """Returns the exact top-10 with its 10th row swapped for a row outside it: 9 of 10 found."""

    def __init__(self, exact: DenseIndex):
        self.exact, self.manifest = exact, {"index_id": "stub-hnsw", "index_type": "hnsw"}

    def search(self, q: np.ndarray, k: int) -> list[tuple[int, float]]:
        hits = self.exact.search(q, k + 1)
        return hits[:k - 1] + [hits[k]]


def _flat(n: int = 50, dim: int = 8) -> DenseIndex:
    vecs = np.random.default_rng(13).normal(size=(n, dim)).astype(np.float32)
    vecs /= np.linalg.norm(vecs, axis=1, keepdims=True)
    manifest = {"index_id": "flat", "index_type": "flat_ip", "embedding_dim": dim, "embeddings_file": "embeddings.npy"}
    return DenseIndex(vecs, [("us", f"P{i:03d}") for i in range(n)], manifest)


def test_hnsw_recall_recorded(tmp_path: Path):
    flat = _flat()
    queries = flat.vectors[:5] + 0.01
    ann = StubANN(flat)
    assert ann_recall(ann, flat, queries, 10) == {"k": 10, "recall": 0.9, "n_queries": 5, "exact_index_id": "flat"}
    assert ann.manifest["ann_recall"]["recall"] == 0.9
    hnsw = build_hnsw(flat, index_id="hnsw", m=8, ef_construction=40, ef_search=64)
    assert hnsw.manifest["index_type"] == "hnsw" and "ann_recall" not in hnsw.manifest
    assert ann_recall(hnsw, flat, queries, 10)["recall"] == 1.0  # 50 items, ef 64: the graph finds them all
    hnsw.save(tmp_path / "hnsw")
    stored = read_manifest(tmp_path / "hnsw")
    assert stored["ann_recall"]["recall"] == 1.0 and stored["hnsw"]["m"] == 8 and stored["source_index_id"] == "flat"
    again = DenseIndex.load(tmp_path / "hnsw")
    assert again.search(queries[0], 10) == hnsw.search(queries[0], 10)
