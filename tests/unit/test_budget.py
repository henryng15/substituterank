"""E01-REQ-31: pilot steps per epoch."""

import pytest

from substituterank.common.budget import steps_per_epoch

pytestmark = pytest.mark.unit


def test_pilot_steps_per_epoch():
    assert steps_per_epoch(100_000, 32) == 3125
    assert steps_per_epoch(100_001, 32) == 3126
    with pytest.raises(ValueError):
        steps_per_epoch(10, 0)
