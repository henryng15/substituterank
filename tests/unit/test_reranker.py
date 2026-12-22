"""E04-REQ-20, REQ-21 (INV-17, AD-19): the reranker returns a permutation of its pool with key tie-breaks."""

from __future__ import annotations

import pytest

from substituterank.inference.pipeline import rerank

pytestmark = pytest.mark.unit

POOL = [(("us", "B003"), 0.05), (("us", "B002"), 0.04), (("us", "B001"), 0.03)]


def test_scores_for_unknown_keys_are_ignored():
    scores = {("us", "B001"): 0.9, ("us", "B002"): 0.1, ("us", "B003"): 0.5, ("us", "B999"): 9.9}
    out = rerank([k for k, _ in POOL], scores)
    assert [k[1] for k, _ in out] == ["B001", "B003", "B002"]
    assert ("us", "B999") not in {k for k, _ in out} and sorted(out) == sorted((k, scores[k]) for k, _ in POOL)


def test_empty_pool_returns_empty():
    assert rerank([], {("us", "B001"): 1.0}) == []


def test_equal_scores_tie_break_by_product_key():
    keys = [("us", "B002"), ("us", "B001")]
    scores = {("us", "B002"): 0.5, ("us", "B001"): 0.5}
    assert [k[1] for k, _ in rerank(keys, scores)] == [k[1] for k, _ in rerank(keys, scores)] == ["B001", "B002"]


def test_missing_score_for_a_pool_key_raises():
    with pytest.raises(KeyError):
        rerank([("us", "B001"), ("us", "B002")], {("us", "B001"): 1.0})
