"""E02-REQ-01 … REQ-17: ranking and substitution metrics on the 3-query fixture."""

from __future__ import annotations

import pytest

from substituterank.evaluation.ranking import MISSING_STATES, dcg, ndcg_at_k, query_metrics
from substituterank.evaluation.ranking import evaluate_ranking, OFFICIAL_GAINS
from tests import metrics_3q as fx

pytestmark = pytest.mark.unit
approx = lambda v: pytest.approx(v, abs=5e-7)  # noqa: E731  six decimals


def _pq(result, metric):
    return [result["per_query"][q][metric] for q in ("q1", "q2", "q3")]


@pytest.mark.fixture
def test_ndcg_official_gains_3q():
    perfect, rev = fx.evaluate("perfect"), fx.evaluate("reversed")
    assert _pq(perfect, "ndcg@10") == [approx(1.0)] * 3
    assert _pq(rev, "ndcg@10") == [approx(0.455940), approx(0.5), approx(0.693426)]
    assert rev["metrics"]["ndcg@10"] == approx(0.549789)


@pytest.mark.fixture
def test_ideal_dcg_uses_all_judged_sorted_by_gain():
    judged = fx.judged()["q1"]
    assert dcg(sorted((OFFICIAL_GAINS[x] for x in judged.values()), reverse=True)[:2]) == approx(1.063093)
    assert ndcg_at_k(["D", "C", "B", "A"], judged, 2, OFFICIAL_GAINS) == approx(0.005935)


def test_unjudged_product_zero_gain():
    judged = {"E": "E", "F": "I", "G": "I"}
    items = [{"product_id": p, "score": s} for p, s in (("X", 3.0), ("E", 2.0), ("F", 1.0))]
    out = query_metrics(items, judged, fx.config())
    assert out["metrics"]["ndcg@10"] == approx(0.630930)
    assert out["metrics"]["recall@10"] == approx(1.0)  # X adds no relevant count
    assert out["metrics"]["substitute_precision@10"] == 0.0


@pytest.mark.fixture
def test_substitute_weighted_ndcg_beside_official():
    sub = {"E": 1.0, "S": 0.5, "C": 0.01, "I": 0.0}
    rev = fx.evaluate("reversed", substitute_gains=sub)
    assert rev["per_query"]["q1"]["ndcg_substitute_weighted@10"] == approx(0.520261)
    assert rev["metrics"]["ndcg_substitute_weighted@10"] == approx(0.571229)
    assert rev["metrics"]["ndcg@10"] == approx(0.549789)
    assert not any("substitute_weighted" in k for k in fx.evaluate("reversed")["metrics"])


@pytest.mark.fixture
def test_recall_at_k_3q():
    cut = {"recall_cutoffs": [1, 2, 10]}
    perfect, rev, ties = (fx.evaluate(r, **cut)["metrics"] for r in ("perfect", "reversed", "ties"))
    assert perfect["recall@1"] == approx(0.666667)
    assert rev["recall@1"] == approx(0.0)
    assert rev["recall@2"] == approx(0.166667)
    assert ties["recall@2"] == approx(0.833333)
    assert [m["recall@10"] for m in (perfect, rev, ties)] == [approx(1.0)] * 3


@pytest.mark.fixture
def test_mrr_3q():
    assert [fx.evaluate(r)["metrics"]["mrr"] for r in ("perfect", "reversed", "ties")] == \
        [approx(1.0), approx(0.388889), approx(1.0)]
    cut2 = fx.evaluate("reversed", mrr_cutoff=2)
    assert _pq(cut2, "mrr") == [0.0, 0.0, approx(0.5)]
    assert cut2["metrics"]["mrr"] == approx(0.166667)


@pytest.mark.fixture
def test_map_3q():
    rev = fx.evaluate("reversed")
    assert _pq(rev, "map") == [approx(0.416667), approx(0.333333), approx(0.583333)]
    assert [fx.evaluate(r)["metrics"]["map"] for r in ("perfect", "reversed", "ties")] == \
        [approx(1.0), approx(0.444444), approx(0.944444)]


@pytest.mark.fixture
def test_substitute_precision_recall_3q():
    perfect, rev = (fx.evaluate(r, substitute_k=2)["metrics"] for r in ("perfect", "reversed"))
    assert (perfect["substitute_precision@2"], rev["substitute_precision@2"]) == (approx(0.5), approx(0.166667))
    assert (perfect["substitute_recall@2"], rev["substitute_recall@2"]) == (approx(1.0), approx(0.25))
    assert perfect["excluded_no_substitute"] == 1  # q2 has no S


def _q1_with_states(c_states):
    states = {"A": [{"attribute": "a", "state": "satisfied"}], "B": [{"attribute": "a", "state": "violated"}],
              "C": c_states}
    items = fx.ranked("perfect")["q1"][:3]
    return [{**it, **({"constraint_states": states[it["product_id"]]} if states[it["product_id"]] is not None
                      else {})} for it in items]


def test_suitable_at_k():
    out = query_metrics(_q1_with_states([{"attribute": "a", "state": "unknown"}]), fx.judged()["q1"],
                        fx.config(suitable_k=3))
    assert out["metrics"]["suitable@3"] == approx(0.333333)


def test_suitable_null_without_states():
    cfg = fx.config(suitable_k=3)
    out = query_metrics(_q1_with_states(None), fx.judged()["q1"], cfg)
    assert out["metrics"]["suitable@3"] is None
    assert out["null_reasons"] == {"suitable@3": MISSING_STATES}
    q2 = [{"query_id": "q2", "ranked": [{**it, "constraint_states": []} for it in fx.ranked("perfect")["q2"]]}]
    q1 = [{"query_id": "q1", "ranked": _q1_with_states(None)}]
    agg = evaluate_ranking(q1 + q2, fx.judged(), cfg)["metrics"]
    assert agg["suitable_null"] == 1
    assert agg["suitable@3"] == approx(1 / 3)  # q2 only: E counts, F and G are I


@pytest.mark.fixture
def test_tie_break_by_product_key():
    ties = fx.evaluate("ties")
    assert ties["per_query"]["q1"]["ndcg@10"] == approx(0.567656)
    assert ties["metrics"]["ndcg@10"] == approx(0.855885)
    input_order = ndcg_at_k(["C", "B", "A", "D"], fx.judged()["q1"], 10, OFFICIAL_GAINS)
    assert input_order == approx(0.536557)


@pytest.mark.fixture
def test_duplicate_ids_kept_once():
    dups = fx.evaluate("dups")
    assert dups["per_query"]["q1"]["ndcg@10"] == approx(1.0)
    assert dups["metrics"]["duplicate_ids"] == 1
    assert ndcg_at_k(["A", "A", "B", "C", "D"], fx.judged()["q1"], 10, OFFICIAL_GAINS) == approx(1.577799)


@pytest.mark.fixture
def test_empty_lists_score_zero():
    m = fx.evaluate("empty")["metrics"]
    assert [m[k] for k in ("ndcg@10", "recall@10", "mrr", "map")] == [0.0] * 4
    assert m["n_queries"] == 3


@pytest.mark.fixture
def test_no_relevant_query_excluded_and_counted():
    rev = fx.evaluate("reversed", relevant_labels=["E"], substitute_k=2)
    assert rev["per_query"]["q3"]["mrr"] is None and rev["per_query"]["q3"]["map"] is None
    assert rev["metrics"]["mrr"] == approx(0.291667)
    assert rev["metrics"]["map"] == approx((0.25 + 1 / 3) / 2)
    assert rev["metrics"]["excluded_no_relevant"] == 1
    assert rev["per_query"]["q2"]["substitute_recall@2"] is None
    assert rev["metrics"]["excluded_no_substitute"] == 1
