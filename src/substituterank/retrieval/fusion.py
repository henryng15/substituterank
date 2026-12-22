"""Reciprocal rank fusion of the BM25 and dense branches with deterministic dedupe (E03-REQ-65 … REQ-68, AD-19)."""

from __future__ import annotations

Key = tuple[str, str]  # (product_locale, product_id)


class RetrievalUnavailable(RuntimeError):
    """FP-7: no retrieval branch returned results; evaluation keeps the query, scores it 0 and marks it failed."""

    code = "retrieval_unavailable"


def rrf_fuse(ranked_lists: list[list[Key]], k: int) -> list[tuple[Key, float]]:
    """Score each key by the sum of 1/(k + rank) over the lists that hold it (ranks 1-based).

    A key listed twice in one list keeps its best rank there. Output holds each key once, ordered by score
    descending, then key ascending.
    """
    scores: dict[Key, float] = {}
    for keys in ranked_lists:
        seen: set[Key] = set()
        for rank, key in enumerate(keys, start=1):
            if key not in seen:
                seen.add(key)
                scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))
