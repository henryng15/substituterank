"""Training budget arithmetic (E01-REQ-31)."""

from __future__ import annotations

import math


def steps_per_epoch(pairs: int, effective_batch: int) -> int:
    if effective_batch <= 0:
        raise ValueError("effective_batch must be positive")
    return math.ceil(pairs / effective_batch)


def hours(steps: int, seconds_per_step: float) -> float:
    return steps * seconds_per_step / 3600
