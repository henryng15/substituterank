"""E03-REQ-46 (INV-10): a mining query that matches a challenge-set item stops the miner before any write."""

from __future__ import annotations

from pathlib import Path

import pytest

from substituterank.retrieval import mine_negatives as mn
from substituterank.retrieval.train_biencoder import ChallengeLeakError
from tests.b2_fixture import write_challenge
from tests.expb_fixture import F_MINE_CANDIDATES, F_MINE_JUDGED, F_MINE_SCORES, QUERIES, ranked, split_manifest

pytestmark = [pytest.mark.gate, pytest.mark.fixture]


def test_miner_stops_on_challenge_query(tmp_path: Path):
    manifest = split_manifest(tmp_path / "splits", train=["q1", "q5"], validation=[])
    freeze = write_challenge(tmp_path / "challenge", "Wall Charger  65W", item_id="ch-001")
    qids = ["q1", "q5"]
    rank = ranked({q: F_MINE_CANDIDATES for q in qids}, {q: F_MINE_SCORES for q in qids})
    with pytest.raises(ChallengeLeakError, match="ch-001"):
        mn.mine_set(rank, {q: QUERIES[q] for q in qids}, {q: ["p1"] for q in qids},
                    {q: F_MINE_JUDGED for q in qids}, manifest_path=manifest, freeze_manifest=freeze,
                    per_query=10, margin=0.1, unjudged_below_margin="keep", out_dir=tmp_path / "neg",
                    meta={"round": 1, "source": "bm25"})
    assert not (tmp_path / "neg").exists()
