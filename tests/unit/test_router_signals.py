"""E06-REQ-52: the B8 router's uncertainty signals (entropy, top-1/top-2 margin, student vs retrieval disagreement)."""

from __future__ import annotations

import math

import pytest

from substituterank.ranking.router import routes, signals

pytestmark = pytest.mark.unit


def test_signal_hand_values():
    out = signals([[0.25] * 4] * 10, [0.9, 0.7, 0.1], ["a", "b", "c"], ["c", "b", "a"])
    assert out["entropy"] == pytest.approx(math.log(4)) and round(out["entropy"], 3) == 1.386
    assert out["margin"] == pytest.approx(0.2)
    assert out["disagreement"] == 1.0          # all 3 pairs discordant: a reversed order
    same = signals([[0.97, 0.01, 0.01, 0.01]], [0.5], ["a", "b", "c"], ["a", "b", "c"])
    assert same["entropy"] == pytest.approx(0.1677, abs=1e-4) and same["disagreement"] == 0.0
    assert same["margin"] == 0.5               # one score: no runner-up
    # Entropy and disagreement route above the threshold, margin below it.
    assert routes(out, "entropy", 1.0) and not routes(same, "entropy", 1.0)
    assert routes(out, "margin", 0.3) and not routes(out, "margin", 0.1)
