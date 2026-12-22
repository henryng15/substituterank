"""E01-REQ-10: seeding Python, NumPy and (when importable) PyTorch."""

import builtins
import random

import numpy as np
import pytest

from substituterank.common.seeding import seed_everything

pytestmark = pytest.mark.unit


def test_same_seed_same_draws(monkeypatch):
    real_import = builtins.__import__

    def no_torch(name, *args, **kwargs):
        if name == "torch" or name.startswith("torch."):
            raise ImportError("torch not installed")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_torch)
    draws = []
    for _ in range(2):
        seed_everything(13)
        draws.append((random.random(), np.random.rand(3)))
    assert draws[0][0] == draws[1][0]
    np.testing.assert_array_equal(draws[0][1], draws[1][1])
