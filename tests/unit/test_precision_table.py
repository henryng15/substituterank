"""E06-REQ-43: a precision or backend variant records its nDCG@10 delta against the PyTorch fp32 student."""

from __future__ import annotations

import pytest

from substituterank.evaluation.precision_table import quality_delta, unsupported_reason

pytestmark = pytest.mark.unit


def test_quality_delta():
    assert quality_delta(0.44, 0.45) == pytest.approx(-0.01)
    assert quality_delta(None, 0.45) is None and quality_delta(0.44, None) is None


def test_built_pairs_are_supported():
    assert unsupported_reason("onnxruntime", "int8") is None and unsupported_reason("pytorch", "fp32") is None
    assert "fp16" in unsupported_reason("pytorch", "fp16")
