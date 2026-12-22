"""E03-REQ-03, REQ-04 (INV-8): masked InfoNCE over in-batch negatives, checked against hand values."""

from __future__ import annotations

import math

import pytest
import torch

from substituterank.retrieval.train_biencoder import masked_infonce, positive_mask
from tests.b2_fixture import train_cfg

pytestmark = pytest.mark.unit

# Rows (q1, p1), (q2, p2): s11 = 0.9, s12 = 0.8, s21 = 0.1, s22 = 0.7.
SCORES = [[0.9, 0.8], [0.1, 0.7]]
HAND_Q1 = math.log(1 + math.exp(-2))   # -log(e^18 / (e^18 + e^16)) = 0.1269
HAND_Q2 = math.log(1 + math.exp(-12))  # q2's row: p1 is unjudged for q2, so it stays a negative


def _rows(q1_p2_label: str, *, grad: bool = False):
    """Per-row losses with z_q = I and z_p = SCORES^T, so z_q z_p^T = SCORES; returns (losses, z_p)."""
    z_q = torch.eye(2)
    z_p = torch.tensor(SCORES).T.clone().requires_grad_(grad)
    judged = {"q1": {"p1": "E", "p2": q1_p2_label}, "q2": {"p2": "E"}}
    mask = positive_mask(["q1", "q2"], ["p1", "p2"], judged)
    return masked_infonce(z_q @ z_p.T, mask, train_cfg()["temperature"]), z_p


def test_infonce_matches_hand_value():
    assert train_cfg()["temperature"] == 0.05  # tau comes from config
    losses, _ = _rows("I")
    assert losses[0].item() == pytest.approx(0.1269, abs=1e-4)
    assert losses[0].item() == pytest.approx(HAND_Q1, abs=1e-6)
    assert losses[1].item() == pytest.approx(HAND_Q2, abs=1e-6)


def test_known_positive_masked_from_in_batch_denominator():
    losses, z_p = _rows("E", grad=True)
    assert losses[0].item() == 0.0
    losses[0].backward()
    assert torch.equal(z_p.grad[1], torch.zeros(2))  # no gradient reaches z_p2 from q1's row
    assert losses[1].item() == pytest.approx(HAND_Q2, abs=1e-6)


def test_judged_negative_stays_in_denominator():
    losses, _ = _rows("I")
    assert losses[0].item() == pytest.approx(HAND_Q1, abs=1e-4)


def test_s_positive_masked_under_e_plus_s_policy():
    assert train_cfg(positive_policy="e_plus_weighted_s", w_s=0.5)["positive_policy"] == "e_plus_weighted_s"
    losses, _ = _rows("S")
    assert losses[0].item() == 0.0


def test_unjudged_and_complement_stay_negatives():
    mask = positive_mask(["q1", "q1", "q2"], ["p1", "p3", "p4"], {"q1": {"p1": "E", "p3": "E", "p4": "C"}})
    assert mask.tolist() == [[False, True, False], [True, False, False], [False, False, False]]
