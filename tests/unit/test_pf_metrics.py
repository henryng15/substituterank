"""E06-REQ-38 … REQ-40 (OKR-9, AD-22): teacher p95 ÷ student p95, only on one hardware record."""

from __future__ import annotations

import pytest

from substituterank.evaluation.distill_metrics import SpeedupRefused, speedup

pytestmark = pytest.mark.unit


def test_speedup_same_hardware():
    out = speedup({"hardware": "hw-a", "p95_ms": 400.0}, {"hardware": "hw-a", "p95_ms": 100.0}, threshold=5.0)
    assert out["speedup"] == pytest.approx(4.0) and out["hardware"] == "hw-a" and out["verdict"] == "not_met"
    assert speedup({"hardware": "hw-a", "p95_ms": 400.0}, {"hardware": "hw-a", "p95_ms": 100.0},
                   threshold=None)["verdict"] == "threshold_unset"


def test_speedup_refused_across_hardware():
    with pytest.raises(SpeedupRefused, match="hardware_mismatch") as err:
        speedup({"hardware": "hw-a", "p95_ms": 400.0}, {"hardware": "hw-b", "p95_ms": 100.0}, threshold=5.0)
    assert err.value.code == "hardware_mismatch"
