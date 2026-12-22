"""E02-REQ-67, REQ-68: B1 model manifest and the exact flat inner-product index."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import yaml

from substituterank.retrieval.dense import DenseIndex, Encoder
from substituterank.retrieval.manifests import read_manifest
from tests.s1_fixture import TINY_REVISION

pytestmark = [pytest.mark.integration, pytest.mark.fixture]


def test_model_manifest_revision_and_prefix(s1_workspace: Path):
    cfg = yaml.safe_load(s1_workspace.read_text())["dense"]
    m = read_manifest(Path(cfg["model_dir"]))
    assert m["role"] == "bi_encoder" and m["base_checkpoint"] == {"model_id": cfg["model_id"],
                                                                   "revision": TINY_REVISION}
    assert (m["embedding_dim"], m["normalization"], m["similarity"]) == (8, "l2", "cosine")
    assert m["query_prefix"] == cfg["query_prefix"] and m["query_prefix_enabled"] is True
    assert m["max_seq_len"] == 256 and all(len(f["sha256"]) == 64 for f in m["files"])


def test_flat_ip_matches_brute_force(s1_workspace: Path):
    cfg = yaml.safe_load(s1_workspace.read_text())["dense"]
    index = DenseIndex.load(s1_workspace.parent / "indexes" / cfg["index_id"])
    assert index.vectors.dtype == np.float32
    assert np.allclose(np.linalg.norm(index.vectors, axis=1), 1.0, atol=1e-6)
    encoder = Encoder(Path(cfg["model_dir"]), max_seq_length=256, query_prefix=cfg["query_prefix"])
    for query in ("usb-c cable 100w 2m braided", "phone case without ring", "65w usb-c cable"):
        q = encoder.encode([query], query=True)[0]
        dots = index.vectors @ q
        expected = sorted(range(7), key=lambda r: (-dots[r], r))
        assert [r for r, _ in index.search(q, 7)] == expected
