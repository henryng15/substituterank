"""E06-REQ-25 … REQ-27: KD, MSE and MarginMSE losses against hand-computed values."""

from __future__ import annotations

import pytest
import torch

from substituterank.training.distill import kd_loss, margin_mse_loss, mse_loss

pytestmark = pytest.mark.unit


def test_kd_loss_hand_values():
    student = torch.tensor([[2.0, 0.5, -1.0, 0.0], [0.1, 0.2, 0.3, 0.4]])
    teacher = torch.tensor([[1.0, 1.0, 0.0, -2.0], [3.0, 0.0, 0.0, 0.0]])
    target = torch.tensor([0, 3])
    ce = torch.nn.functional.cross_entropy(student, target)
    for t in (1.0, 2.0, 4.0):  # alpha = 0: the loss is CE(y, p_S) whatever T is
        assert abs(kd_loss(student, teacher, target, alpha=0.0, temperature=t).item() - ce.item()) < 1e-6
    for t in (1.0, 2.0):  # alpha = 1 and p_T = p_S: KL = 0, so the loss is 0
        assert abs(kd_loss(student, student.clone(), target, alpha=1.0, temperature=t).item()) < 1e-6
    # alpha = 1, T = 2, one row: T^2 * KL(p_T || p_S) by hand
    s, tt = student[:1], teacher[:1]
    p_t, log_p_s = torch.softmax(tt / 2, -1), torch.log_softmax(s / 2, -1)
    want = 4 * (p_t * (p_t.log() - log_p_s)).sum().item()
    assert abs(kd_loss(s, tt, target[:1], alpha=1.0, temperature=2.0).item() - want) < 1e-6


def test_mse_loss_hand_value():
    assert mse_loss(torch.tensor([1.0, 2.0]), torch.tensor([1.0, 4.0])).item() == pytest.approx(2.0)


def test_margin_mse_hand_value():
    s_pos, s_neg = torch.tensor([0.7]), torch.tensor([0.2])  # student margin 0.5
    t_pos, t_neg = torch.tensor([0.9]), torch.tensor([0.1])  # teacher margin 0.8
    assert margin_mse_loss(s_pos, s_neg, t_pos, t_neg).item() == pytest.approx(0.09)
