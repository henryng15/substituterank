"""E03-REQ-01, REQ-02: one pinned shared BGE encoder; L2-normalized float32 vectors scored by inner product."""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pytest
import yaml

from substituterank.retrieval.dense import DenseIndex, Encoder
from substituterank.retrieval.train_biencoder import TrainConfigError, validate_train_config
from tests.b2_fixture import PRODUCTS, tiny_bert, train_cfg
from tests.conftest import REPO_ROOT

pytestmark = pytest.mark.unit


def test_bge_small_shared_encoder_pinned():
    cfg = yaml.safe_load((REPO_ROOT / "configs" / "b2.yaml").read_text())
    assert cfg["dense"]["model_id"] == "BAAI/bge-small-en-v1.5"
    assert re.fullmatch(r"[0-9a-f]{40}", cfg["dense"]["revision"])
    assert cfg["train"]["shared_encoder"] is True
    validate_train_config(cfg["train"])
    with pytest.raises(TrainConfigError, match="shared_encoder"):
        validate_train_config({**cfg["train"], "shared_encoder": False})


def test_embeddings_l2_normalized_float32_inner_product(tmp_path: Path):
    enc = Encoder(tiny_bert(tmp_path / "m"), max_seq_length=32)
    q = enc.encode(["usb c cable 100w"], query=True)
    p = enc.encode([PRODUCTS["p1"], PRODUCTS["p3"]])
    for vecs in (q, p):
        assert vecs.dtype == np.float32
        assert np.allclose(np.linalg.norm(vecs, axis=1), 1.0, atol=1e-6)
    index = DenseIndex(p, [("us", "p1"), ("us", "p3")], {})
    cosine = (p @ q[0]) / (np.linalg.norm(p, axis=1) * np.linalg.norm(q[0]))
    for row, score in index.search(q[0], 2):
        assert score == pytest.approx(float(cosine[row]), abs=1e-6)


def test_train_config_refuses_unknown_rung_policy_and_form():
    for key, value in (("rung", "medium"), ("positive_policy", "c_only"), ("multi_positive_form", "listwise")):
        with pytest.raises(TrainConfigError, match=key):
            validate_train_config(train_cfg(**{key: value}))


def test_encoder_num_threads_from_config(tmp_path: Path):
    import torch

    before = torch.get_num_threads()
    try:
        Encoder(tiny_bert(tmp_path / "m"), max_seq_length=32, num_threads=2)
        assert torch.get_num_threads() == 2
    finally:
        torch.set_num_threads(before)
    for name in ("b2.yaml", "retrieval.yaml"):
        assert yaml.safe_load((REPO_ROOT / "configs" / name).read_text())["dense"]["num_threads"] == 6
