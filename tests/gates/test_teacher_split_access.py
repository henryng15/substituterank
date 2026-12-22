"""E04-REQ-10 (INV-3, AD-7): the teacher trainer's split loader refuses frozen splits before reading labels."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from substituterank.common.config import load_config
from substituterank.evaluation.guard import FrozenSplitError
from substituterank.training import train_reranker as tr
from tests.teacher_fixture import teacher_config

pytestmark = [pytest.mark.gate, pytest.mark.fixture]


def test_teacher_trainer_refuses_frozen_splits(tmp_path: Path, monkeypatch):
    cfg = load_config(teacher_config(tmp_path))
    ledger = Path(load_config(cfg["evaluation_config"])["frozen_ledger"])
    reads: list = []
    real = pd.read_parquet
    monkeypatch.setattr(pd, "read_parquet", lambda *a, **k: reads.append(a) or real(*a, **k))
    for split in ("test_official", "test_unseen_product", "challenge"):
        with pytest.raises(FrozenSplitError, match=split):
            tr.load_split(cfg, split, ledger)
    assert reads == []
    for split in ("train", "validation"):
        rows, data = tr.load_split(cfg, split, ledger)
        assert len(rows) > 0 and data.split == split
