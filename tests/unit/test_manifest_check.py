"""E02-REQ-71, REQ-73: the AD-9 startup check and the manifest schema-version check."""

from __future__ import annotations

from pathlib import Path

import pytest

from substituterank.inference.pipeline import SearchPipeline
from substituterank.retrieval.manifests import ManifestError, read_manifest
from tests.s1_fixture import edit_manifest, variant

pytestmark = pytest.mark.unit

DENSE = "b1-bge-small-flatip"


@pytest.mark.parametrize("field,value", [("model_artifact_id", "bi_encoder-other"), ("model_revision", "other-sha"), ("embedding_dim", 16),
                                         ("normalization", "none"), ("distance", "l2"),
                                         ("serialization_version", "v2"), ("catalog_sha256", "0" * 64)])
def test_mismatch_refuses_dense(s1_workspace: Path, tmp_path: Path, field: str, value):
    cfg = variant(s1_workspace, tmp_path)
    edit_manifest(tmp_path / "indexes" / DENSE, **{field: value})
    pipeline = SearchPipeline.from_config(cfg)
    assert pipeline.health["status"] == "degraded"
    assert pipeline.health["refused"] == {"retrieve_dense": field}
    assert pipeline.dense is None and pipeline.bm25 is not None
    assert "retrieve_bm25" in pipeline.health["loaded_stages"]


def test_unknown_schema_version_stops(s1_workspace: Path, tmp_path: Path):
    cfg = variant(s1_workspace, tmp_path)
    edit_manifest(tmp_path / "indexes" / DENSE, schema_version=99)
    with pytest.raises(ManifestError, match="99"):
        read_manifest(tmp_path / "indexes" / DENSE)
    with pytest.raises(ManifestError, match="99"):
        SearchPipeline.from_config(cfg)
