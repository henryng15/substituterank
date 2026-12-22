"""E02-REQ-26: expected calibration error and reliability bins."""

from __future__ import annotations

import pytest

from substituterank.evaluation.calibration import calibration
from tests.metrics_3q import CONFIDENCES, CORRECT, config

pytestmark = pytest.mark.unit
approx = lambda v: pytest.approx(v, abs=5e-7)  # noqa: E731


def test_ece_and_reliability_bins():
    out = calibration(CONFIDENCES, CORRECT, config()["calibration_bins"])
    assert out["ece"] == approx(0.35)
    assert len(out["bins"]) == 10
    high, mid = out["bins"][8], out["bins"][6]
    assert (high["lower"], high["upper"]) == (approx(0.8), approx(0.9))
    assert (high["n"], high["accuracy"], high["confidence"]) == (2, approx(0.5), approx(0.85))
    assert (mid["lower"], mid["upper"]) == (approx(0.6), approx(0.7))
    assert (mid["n"], mid["accuracy"], mid["confidence"]) == (2, approx(1.0), approx(0.65))
    assert sum(b["n"] for b in out["bins"]) == 4
