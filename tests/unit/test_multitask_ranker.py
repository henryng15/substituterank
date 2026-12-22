"""E04-REQ-01 … REQ-03: ESCI probabilities, the Σwₖpₖ score and the ranking head of the multi-task ranker."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import torch
from transformers import AutoTokenizer

from substituterank.models.cross_encoder import encode
from substituterank.models.multitask_ranker import (
    DEFAULT_GAIN_WEIGHTS,
    LABEL_ORDER,
    MultiTaskRanker,
    expected_gain,
    teacher_scores,
)
from substituterank.training.train_reranker import check_config
from tests.teacher_fixture import PRODUCTS, QUERIES, tiny_teacher_base

pytestmark = pytest.mark.unit

P_A = np.array([0.2, 0.75, 0.04, 0.01])
P_B = np.array([0.7, 0.2, 0.05, 0.05])
PAIRS = [("q1", "B001"), ("q1", "B003"), ("q2", "B004")]


def _predict(base: Path, heads: list[str]):
    model = MultiTaskRanker.from_base(base, heads).eval()
    tok = AutoTokenizer.from_pretrained(str(base))
    inputs = encode(tok, [QUERIES[q] for q, _ in PAIRS], [PRODUCTS[p] for _, p in PAIRS], 32, torch.device("cpu"))
    with torch.inference_mode():
        return model, model.predict(inputs)


def test_esci_probs_shape_order_and_sum(tmp_path: Path):
    model, (probs, rank) = _predict(tiny_teacher_base(tmp_path / "base"), ["esci"])
    assert probs.shape == (3, 4) and rank is None
    assert bool((probs >= 0).all())
    assert torch.allclose(probs.sum(-1), torch.ones(3, dtype=probs.dtype), atol=1e-6)
    assert model.label_order == LABEL_ORDER == ["E", "S", "C", "I"]


def test_expected_gain_score_default_weights():
    assert DEFAULT_GAIN_WEIGHTS == (1.0, 0.1, 0.01, 0.0)
    assert expected_gain(P_A, DEFAULT_GAIN_WEIGHTS) == pytest.approx(0.2754, abs=1e-9)


def test_expected_gain_score_orders_products():
    a, b = expected_gain(np.stack([P_A, P_B]), DEFAULT_GAIN_WEIGHTS)
    assert b == pytest.approx(0.7205, abs=1e-9) and b > a == pytest.approx(0.2754, abs=1e-9)


def test_expected_gain_score_config_weights():
    import yaml

    from tests.conftest import REPO_ROOT

    cfg = yaml.safe_load((REPO_ROOT / "configs" / "reranker.yaml").read_text())
    cfg["gain_weights"] = [1.0, 0.5, 0.01, 0.0]
    weights = check_config(cfg)["gain_weights"]
    assert expected_gain(P_A, weights) == pytest.approx(0.5754, abs=1e-9)


def test_rank_head_returns_one_scalar_per_pair(tmp_path: Path):
    _, (probs, rank) = _predict(tiny_teacher_base(tmp_path / "base"), ["esci", "rank"])
    assert rank is not None and rank.shape == (3,) and bool(torch.isfinite(rank).all())
    scores = teacher_scores(probs.numpy(), rank.numpy(), DEFAULT_GAIN_WEIGHTS)
    assert np.array_equal(scores, rank.numpy())  # ordering uses Head 3, not Σwₖpₖ
    assert not np.allclose(scores, expected_gain(probs.numpy(), DEFAULT_GAIN_WEIGHTS))
