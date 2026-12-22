"""E06-REQ-47 (INV-3, AD-7): the calibrator and the threshold sweep refuse frozen splits before any label is read."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from substituterank.common.config import load_config
from substituterank.evaluation import cascade_report
from substituterank.evaluation.guard import FrozenSplitError
from substituterank.training import calibrate
from tests.cascade_fixture import calibration_config

pytestmark = [pytest.mark.gate, pytest.mark.fixture]


def test_calibration_frozen_split_raises(tmp_path: Path, monkeypatch):
    cfg = load_config(calibration_config(tmp_path))
    ledger = Path(load_config(cfg["evaluation_config"])["frozen_ledger"])
    reads: list = []
    real = pd.read_parquet
    monkeypatch.setattr(pd, "read_parquet", lambda *a, **k: reads.append(a) or real(*a, **k))
    for module in (calibrate, cascade_report):
        for split in ("test_official", "test_unseen_product", "challenge"):
            with pytest.raises(FrozenSplitError, match=f"{module.CALLER} may not load frozen split {split}"):
                module.load_split(cfg, split, ledger)
    assert reads == [] and not ledger.exists()
