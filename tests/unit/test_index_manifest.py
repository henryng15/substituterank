"""E02-REQ-65, REQ-69: CT-10 manifests of the B0 and B1 indexes."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.retrieval.manifests import read_manifest
from tests.s1_fixture import TINY_REVISION

pytestmark = pytest.mark.unit


def _catalog_sha(ws: Path) -> str:
    return json.loads((ws.parent / "processed" / "data_quality.json").read_text())["catalog_sha256"]


def test_bm25_manifest_fields(s1_workspace: Path):
    m = read_manifest(s1_workspace.parent / "indexes" / "b0-bm25")
    assert m["index_kind"] == "bm25" and m["index_type"].startswith("bm25s-")
    assert m["k1"] in (0.9, 1.2) and m["b"] in (0.4, 0.75)
    assert m["tokenizer"] == {"lowercase": True, "pattern": r"[^\W_]+", "stopwords": None, "stemmer": None}
    assert m["catalog_sha256"] == _catalog_sha(s1_workspace) and m["serialization_version"] == "v1"
    assert m["build_seconds"] >= 0 and m["size_bytes"] > 0 and m["id_map_sha256"]


def test_vector_manifest_fields(s1_workspace: Path):
    m = read_manifest(s1_workspace.parent / "indexes" / "b1-bge-small-flatip")
    assert (m["index_kind"], m["index_type"], m["distance"], m["normalization"]) == (
        "vector", "flat_ip", "inner_product", "l2")
    assert m["model_revision"] == TINY_REVISION and m["embedding_dim"] == 8 and m["n_items"] == 7
    assert m["catalog_sha256"] == _catalog_sha(s1_workspace) and m["serialization_version"] == "v1"
    assert m["id_map_sha256"] and m["size_bytes"] > 0
