"""E06-REQ-32 (INV-3, AD-7): the cache builder and the distillation trainer refuse frozen splits before labels."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from substituterank.common.config import load_config
from substituterank.evaluation.guard import FrozenSplitError
from substituterank.training import distill, teacher_cache
from tests.distill_fixture import distill_config

pytestmark = [pytest.mark.gate, pytest.mark.fixture]


def test_distill_frozen_split_raises(tmp_path: Path, monkeypatch):
    cfg = load_config(distill_config(tmp_path))
    ledger = Path(load_config(cfg["evaluation_config"])["frozen_ledger"])
    reads: list = []
    real = pd.read_parquet
    monkeypatch.setattr(pd, "read_parquet", lambda *a, **k: reads.append(a) or real(*a, **k))
    for module in (teacher_cache, distill):
        for split in ("test_official", "test_unseen_product", "challenge"):
            with pytest.raises(FrozenSplitError, match=f"{module.CALLER} may not load frozen split {split}"):
                module.load_split(cfg, split, ledger)
    assert reads == []
