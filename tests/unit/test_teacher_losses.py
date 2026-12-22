"""E04-REQ-04 … REQ-08: pairwise ranking loss, pair forming, total loss and the imbalance options;
E04-REQ-52, REQ-53 (story 3): the masked constraint loss."""

from __future__ import annotations

import math
from collections import Counter

import numpy as np
import pytest
import torch

from substituterank.models.multitask_ranker import (
    balanced_batches,
    class_weights,
    constraint_loss,
    esci_loss,
    pairwise_loss,
    rank_loss,
    rank_pairs,
    total_loss,
)

pytestmark = pytest.mark.unit


def _loss(s_pos: float, s_neg: float) -> tuple[float, float]:
    pos = torch.tensor([s_pos], requires_grad=True)
    loss = pairwise_loss(pos, torch.tensor([s_neg]))
    loss.backward()
    return float(loss.detach()), float(pos.grad[0])


def test_pairwise_loss_misordered_pair():
    loss, _ = _loss(0.0, 1.0)
    assert loss == pytest.approx(math.log(1 + math.e), abs=1e-4) == pytest.approx(1.3133, abs=1e-4)
    assert loss > math.log(2)


def test_pairwise_loss_values_and_gradient_sign():
    tie, grad_tie = _loss(0.5, 0.5)
    good, grad_good = _loss(2.0, 0.0)
    assert tie == pytest.approx(0.6931, abs=1e-4) and good == pytest.approx(0.1269, abs=1e-4)
    assert grad_tie < 0 and grad_good < 0


def test_pair_orientation_follows_esci_order():
    assert rank_pairs(["q1", "q1"], ["C", "S"]) == [(1, 0)]  # the S product is s+
    scores = torch.tensor([0.0, 1.0])  # C scored 0, S scored 1: correctly ordered, small loss
    assert float(rank_loss(scores, ["q1", "q1"], ["C", "S"])) == pytest.approx(math.log(1 + math.exp(-1)), abs=1e-6)


def test_no_pairs_across_queries():
    assert rank_pairs(["q1", "q2"], ["E", "I"]) == []
    assert float(rank_loss(torch.tensor([0.3, 0.9]), ["q1", "q2"], ["E", "I"])) == 0.0


def test_no_pairs_between_equal_labels():
    pids = ["B001", "B002", "B003"]
    pairs = rank_pairs(["q1"] * 3, ["E", "E", "S"])
    assert sorted((pids[i], pids[j]) for i, j in pairs) == [("B001", "B003"), ("B002", "B003")]


def test_four_labels_give_six_pairs():
    assert len(rank_pairs(["q1"] * 4, ["E", "S", "C", "I"])) == 6


def test_total_loss_uses_config_lambdas():
    total = total_loss(["esci", "rank", "constraint"], lambda_1=0.5, lambda_2=2.0, l_esci=torch.tensor(1.2),
                       l_constraint=torch.tensor(0.6), l_rank=torch.tensor(0.4))
    assert float(total) == pytest.approx(2.3, abs=1e-6)


def test_total_loss_without_constraint_head():
    total = total_loss(["esci", "rank"], lambda_1=0.5, lambda_2=2.0, l_esci=torch.tensor(1.2),
                       l_constraint=torch.tensor(0.6), l_rank=torch.tensor(0.4))
    assert float(total) == pytest.approx(2.0, abs=1e-6)


COUNTS = {"E": 600, "S": 200, "C": 100, "I": 100}


def test_class_weights_inverse_frequency():
    w = class_weights(COUNTS, "inverse_frequency")
    assert [w[1] / w[0], w[2] / w[0], w[3] / w[0]] == pytest.approx([3.0, 6.0, 6.0], abs=1e-9)


def test_class_weights_sqrt_inverse_frequency():
    w = class_weights(COUNTS, "sqrt_inverse_frequency")
    assert [w[1] / w[0], w[2] / w[0], w[3] / w[0]] == pytest.approx([1.7321, 2.4495, 2.4495], abs=1e-4)


def test_balanced_sampler_stratifies_batches():
    labels = [k for k, n in COUNTS.items() for _ in range(n)]
    batches = balanced_batches(labels, 8, np.random.default_rng(13), n_batches=50)
    assert len(batches) == 50
    for batch in batches:
        assert len(batch) == 8 and Counter(labels[i] for i in batch) == {"E": 2, "S": 2, "C": 2, "I": 2}


def test_focal_gamma_zero_equals_cross_entropy():
    logits, target = torch.zeros(5, 4), torch.tensor([0, 1, 2, 3, 0])
    ce = esci_loss(logits, target, "ce")
    assert float(ce) == pytest.approx(math.log(4), abs=1e-4) == pytest.approx(1.3863, abs=1e-4)
    assert float(esci_loss(logits, target, "focal", gamma=0.0)) == pytest.approx(float(ce), abs=1e-7)
    logits = torch.randn(6, 4, generator=torch.Generator().manual_seed(13))
    target = torch.tensor([0, 1, 2, 3, 1, 0])
    assert float(esci_loss(logits, target, "focal", gamma=0.0)) == pytest.approx(
        float(esci_loss(logits, target, "ce")), abs=1e-6)


def test_masked_constraint_loss_ignores_unlabelled_rows():
    """Labels [null, null, violated, null]: only row 3 counts, ln 3 at zero logits; other rows get no gradient."""
    target = torch.tensor([-1, -1, 1, -1])
    logits = torch.zeros(4, 3, requires_grad=True)
    loss = constraint_loss(logits, target)
    loss.backward()
    assert float(loss.detach()) == pytest.approx(math.log(3), abs=1e-4) == pytest.approx(1.0986, abs=1e-4)
    assert torch.all(logits.grad[[0, 1, 3]] == 0) and torch.any(logits.grad[2] != 0)
    other = torch.zeros(4, 3)
    other[[0, 1, 3]] = torch.randn(3, 3, generator=torch.Generator().manual_seed(13)) * 5
    assert float(constraint_loss(other, target)) == pytest.approx(float(loss.detach()), abs=1e-7)


def test_all_unlabelled_batch_gives_zero_constraint_loss():
    logits = torch.randn(4, 3, requires_grad=True)
    l_con = constraint_loss(logits, torch.tensor([-1, -1, -1, -1]))
    assert float(l_con.detach()) == 0.0 and math.isfinite(float(l_con.detach()))
    total = total_loss(["esci", "rank", "constraint"], lambda_1=0.5, lambda_2=2.0, l_esci=torch.tensor(1.2),
                       l_constraint=l_con, l_rank=torch.tensor(0.4))
    assert float(total.detach()) == pytest.approx(2.0, abs=1e-6)
    l_con.backward()   # still on the graph: a batch with no label trains nothing and does not crash
    assert torch.all(logits.grad == 0)
