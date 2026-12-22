"""E04-REQ-11 (INV-10): challenge-set (query, product) pairs never enter a teacher training set."""

from __future__ import annotations

from pathlib import Path

import pytest

from substituterank.training.train_reranker import exclude_challenge
from tests.teacher_fixture import CHALLENGE_PAIR, training_rows, write_challenge

pytestmark = [pytest.mark.data, pytest.mark.fixture]


def test_challenge_pairs_excluded(tmp_path: Path):
    rows = training_rows()
    assert len(rows) == 10 and CHALLENGE_PAIR in set(zip(rows["query_id"], rows["product_id"]))
    kept, excluded = exclude_challenge(rows, write_challenge(tmp_path / "challenge"))
    assert len(kept) == 9 and excluded == 1
    assert CHALLENGE_PAIR not in set(zip(kept["query_id"], kept["product_id"]))


def test_no_frozen_challenge_set_excludes_nothing():
    rows = training_rows()
    kept, excluded = exclude_challenge(rows, None)
    assert excluded == 0 and len(kept) == len(rows)
