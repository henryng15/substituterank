"""B4 lines are read in served order: teacher head first, fused tail after, whatever the two score scales."""

from __future__ import annotations

from substituterank.evaluation.ranking import order_ranked
from substituterank.evaluation.teacher_report import b4_lines


def test_b4_metrics_read_the_served_order():
    rrf = [{"query_id": "q1", "system_id": "RRF", "ranked": [
        {"product_id": p, "product_locale": "us", "score": s, "rank": i + 1}
        for i, (p, s) in enumerate([("a", 0.033), ("b", 0.032), ("c", 0.031), ("d", 0.030)])]}]
    # teacher scores of the reranked head (k = 2) are below the fused tail's scores
    line = b4_lines(rrf, {("q1", "a"): 0.001, ("q1", "b"): 0.02}, {}, k=2)[0]
    served = [it["product_id"] for it in line["ranked"]]
    assert served == ["b", "a", "c", "d"]
    assert [it["product_id"] for it in order_ranked(line["ranked"])[0]] == served
    assert [it["rerank_score"] for it in line["ranked"]] == [0.02, 0.001, 0.031, 0.030]
