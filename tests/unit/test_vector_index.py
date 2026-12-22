"""E03-REQ-21, REQ-22: exact FAISS flat inner-product index with a CT-10 manifest, refused on a count mismatch."""

from __future__ import annotations

from pathlib import Path

import pytest

from substituterank.retrieval.dense import DenseIndex, Encoder
from substituterank.retrieval.manifests import read_manifest, sha256_file
from substituterank.retrieval.train_biencoder import IndexBuildError, build_index
from tests.b2_fixture import PRODUCTS, tiny_bert

pytestmark = pytest.mark.unit

KEYS = [("us", f"P{i}") for i in range(1, 7)]
TEXTS = [PRODUCTS[f"p{i}"] for i in range(1, 7)]
MODEL = {"artifact_id": "bi_encoder-tiny", "base_checkpoint": {"model_id": "tiny", "revision": "r0"},
         "serialization_version": "v1"}


def _vectors(tmp_path: Path):
    return Encoder(tiny_bert(tmp_path / "m"), max_seq_length=32).encode(TEXTS)


def test_flat_ip_index_and_ct10_manifest(tmp_path: Path):
    vectors = _vectors(tmp_path)
    out = tmp_path / "idx"
    build_index(vectors, KEYS, index_id="b2-tiny", model=MODEL, catalog_sha256="cat-hash", out_dir=out,
                build_seconds=0.5)
    m = read_manifest(out)
    assert (m["index_kind"], m["index_type"], m["distance"], m["normalization"]) == (
        "vector", "flat_ip", "inner_product", "l2")
    assert (m["n_items"], m["catalog_sha256"], m["serialization_version"]) == (6, "cat-hash", "v1")
    assert m["id_map_sha256"] == sha256_file(out / m["id_map_file"])
    index = DenseIndex.load(out)
    assert index.index.ntotal == 6 and index.keys == KEYS
    assert index.search(vectors[2], 1)[0][0] == 2  # p3's own vector returns p3 first


def test_vector_count_mismatch_writes_no_manifest(tmp_path: Path):
    out = tmp_path / "idx"
    with pytest.raises(IndexBuildError, match=r"5 vectors.*6 catalog rows"):
        build_index(_vectors(tmp_path)[:5], KEYS, index_id="b2-tiny", model=MODEL, catalog_sha256="h",
                    out_dir=out, build_seconds=0.1)
    assert not (out / "MANIFEST.json").exists()
