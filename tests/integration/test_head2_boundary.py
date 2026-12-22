"""E04-REQ-51, REQ-57 (AD-3, INV-12): Head 2 beside the deterministic evaluator. Head 2 fills only
`neural_constraint_probs`; the evaluator's `state` and `eligible` stand, also when Head 2 fails or is absent.
`with_head2` is the boundary SearchPipeline's constraint stage calls. Stub evaluator and Head 2; no real data."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest
import torch
from transformers import AutoTokenizer

from substituterank.models.multitask_ranker import MultiTaskRanker, TeacherScorer, with_head2
from substituterank.retrieval.manifests import read_manifest
from tests.teacher_fixture import PRODUCTS, QUERIES, teacher_artifact, tiny_teacher_base

pytestmark = [pytest.mark.integration, pytest.mark.fixture]


def stub_evaluator(query: str, product_ids: list[str]) -> list[dict]:
    """CT-08 results: (q1, B001) satisfies power_w >= 100; B005 has no power_w (unknown)."""
    states = {"B001": "satisfied", "B005": "unknown"}
    return [{"product_id": p, "eligible": states[p] != "violated", "n_satisfied": int(states[p] == "satisfied"),
             "n_unknown": int(states[p] == "unknown"), "n_violated": 0,
             "constraints": [{"attribute": "power_w", "operator": ">=", "target_value": 100.0, "state": states[p],
                              "neural_constraint_probs": None}]} for p in product_ids]


def _states(results: list[dict]) -> list[tuple]:
    return [(r["product_id"], r["eligible"], [c["state"] for c in r["constraints"]]) for r in results]


def test_head2_never_overwrites_evaluator_state():
    evaluator = stub_evaluator(QUERIES["q1"], ["B001"])
    out = with_head2(copy.deepcopy(evaluator), lambda: {"B001": [0.005, 0.99, 0.005]})
    (r,) = out
    assert r["constraints"][0]["state"] == "satisfied" and r["eligible"] is True
    assert r["neural_constraint_probs"]["violated"] == pytest.approx(0.99)
    assert _states(out) == _states(evaluator)


def test_head2_failure_leaves_evaluator_states(tmp_path: Path):
    evaluator = stub_evaluator(QUERIES["q1"], ["B001", "B005"])

    def broken() -> dict:
        raise RuntimeError("Head 2 crashed")

    base = tiny_teacher_base(tmp_path / "base")
    art = teacher_artifact(tmp_path / "teacher", base, heads=["esci", "rank"])        # no constraint head
    scorer = TeacherScorer(MultiTaskRanker.load(art), AutoTokenizer.from_pretrained(str(art)), PRODUCTS,
                           read_manifest(art), batch_size=2, device=torch.device("cpu"))
    absent = lambda: scorer.constraint_probs(QUERIES["q1"], [("us", "B001"), ("us", "B005")])  # noqa: E731
    for head2 in (broken, absent, None):
        out = with_head2(copy.deepcopy(evaluator), head2)
        assert _states(out) == _states(evaluator)
        assert all(r["neural_constraint_probs"] is None for r in out)
        assert all(set(r) == set(e) | {"neural_constraint_probs"} for r, e in zip(out, evaluator))  # no degraded code
