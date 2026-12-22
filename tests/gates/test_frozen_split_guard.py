"""E03-REQ-41 (INV-1, AD-7): the negative miner mines train-split queries only."""

from __future__ import annotations

from pathlib import Path

import pytest

from substituterank.retrieval import mine_negatives as mn
from substituterank.retrieval.train_biencoder import SplitAccessError
from tests.expb_fixture import F_MINE_CANDIDATES, F_MINE_JUDGED, F_MINE_SCORES, QUERIES, ranked, split_manifest

pytestmark = [pytest.mark.gate, pytest.mark.fixture]


def _mine(tmp: Path, qids: list[str]) -> dict:
    manifest = split_manifest(tmp / "splits", train=["q1"], validation=["q3"])
    rank = ranked({q: F_MINE_CANDIDATES for q in qids}, {q: F_MINE_SCORES for q in qids})
    return mn.mine_set(rank, {q: QUERIES[q] for q in qids}, {q: ["p1"] for q in qids},
                       {q: F_MINE_JUDGED for q in qids}, manifest_path=manifest, freeze_manifest=None,
                       per_query=10, margin=0.1, unjudged_below_margin="keep", out_dir=tmp / "neg",
                       meta={"round": 1, "source": "bm25"})


def test_miner_raises_on_non_train_query(tmp_path: Path):
    with pytest.raises(SplitAccessError, match="validation"):
        _mine(tmp_path, ["q1", "q3"])
    assert not (tmp_path / "neg").exists()
    meta = _mine(tmp_path, ["q1"])
    assert meta["n_queries"] == 1 and meta["n_queries_with_negatives"] == 1
