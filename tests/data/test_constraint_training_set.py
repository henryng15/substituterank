"""Constraint training set for E04's Head 2 (E05-REQ-64, E05-REQ-65, E05-REQ-69; INV-2) and the E04 trainer's
side of that hand-off (E04-REQ-54 … REQ-56)."""

from __future__ import annotations

import json

import pytest
import yaml

from substituterank.constraints.training_set import build_rows
from substituterank.training import train_reranker as tr
from substituterank.training.constraint_labels import ConstraintLabelError, load_constraint_labels
from tests.challenge_fixture import TRAIN, examples, items, rows_by_pid
from tests.head2_fixture import SPLIT_SHA, label_rows, write_producer
from tests.teacher_fixture import QUERIES, teacher_config, write_challenge

pytestmark = [pytest.mark.data, pytest.mark.fixture]


def _build():
    return build_rows(examples(), rows_by_pid(), train_ids=TRAIN, banned_pairs=set())


def test_rows_hold_weak_label_fields():
    rows, stats = _build()
    pairs = [r for r in rows if r["kind"] == "pair"]
    assert pairs and stats["n_pair_rows"] == len(pairs)
    for r in pairs:
        assert r["parse"]["parse_status"] == "parsed" and r["parse"]["schema_version"] == "v0"  # CT-06
        assert all({"attribute", "value", "evidence_field", "extractor_version"} <= set(a) for a in r["attributes"])
        assert r["result"]["product_id"] == r["product_id"] and "eligible" in r["result"]  # CT-08
        assert {c["state"] for c in r["result"]["constraints"]} <= {"satisfied", "violated", "unknown"}
    cf = [r for r in rows if r["kind"] == "counterfactual"]
    assert len(cf) == stats["n_counterfactual_rows"] >= 1
    by_id = {r["row_id"]: r for r in pairs}
    challenge_ids = {it["item_id"] for it in items()}
    for r in cf:
        a, b = (by_id[i] for i in r["item_ids"])
        assert {a["product_id"], b["product_id"]} == set(r["product_ids"]) and a["query_id"] == b["query_id"]
        assert r["states"] == ["satisfied", "violated"] and r["row_id"] not in challenge_ids
    assert {tuple(r["product_ids"]) for r in cf} == {("K-100", "K-65")}


def test_train_split_only():
    rows, stats = _build()
    assert {r["query_id"] for r in rows} <= set(TRAIN)
    assert not {r["query_id"] for r in rows} & {"3", "4", "5", "6"}
    assert stats["n_train_queries_parsed"] >= 1


def test_rows_match_handoff_contract():
    """OQ-6 v1: every pair row carries the pair-level label E04's loader computes from the same CT-08 checks."""
    from substituterank.training.constraint_labels import pair_state

    rows, _ = _build()
    pairs = [r for r in rows if r["kind"] == "pair"]
    assert pairs and all("constraint_label" in r for r in pairs)
    for r in pairs:
        assert r["constraint_label"] == pair_state([c["state"] for c in r["result"]["constraints"]])
    assert {r["constraint_label"] for r in pairs} >= {"satisfied", "violated"}
    assert all("constraint_label" not in r for r in rows if r["kind"] == "counterfactual")


# --- E04 story 3: the trainer's side of the hand-off (E04-REQ-54 … REQ-56); hand-made rows, tests/head2_fixture.py

def _load(spec: dict, train: set[str], banned: set | None = None, split_sha: str = SPLIT_SHA) -> list[dict]:
    return load_constraint_labels(spec, train_ids=train, banned_pairs=banned or set(), split_manifest_sha256=split_sha)


def test_labels_only_from_e05_training_portion(tmp_path, monkeypatch):
    """A constraint set not written by E05's producer stops `train` before step 1, naming the producer contract."""
    path = teacher_config(tmp_path, heads=["esci", "rank", "constraint"])
    cfg = yaml.safe_load(path.read_text())
    other = tmp_path / "20261222-120000-reranker-teacher-esci-pilot-s13"
    other.mkdir()
    (other / "run.json").write_text(json.dumps({"run_id": other.name, "capability": "reranker",
                                                "output": str(path)}))
    cfg.update(parent_run_id="20261222-000000-reranker-teacher-esci-rank-pilot-s13",
               constraint_labels={"producer_run": str(other), "schema_version": 1, "sha256": "f" * 64,
                                  "split_manifest_sha256": "f" * 64})
    cfg["loss"]["lambda_1"] = 0.5
    cfg["train"]["challenge_freeze_manifest"] = str(write_challenge(tmp_path / "challenge"))
    path.write_text(yaml.safe_dump(cfg))
    monkeypatch.setattr(tr, "fit", lambda *a, **k: pytest.fail("step 1 reached"))
    with pytest.raises(ConstraintLabelError, match=r"come only from E05's constraint training set.*constraints"):
        tr.train(path, tmp_path / "exp")
    (run,) = (tmp_path / "exp").iterdir()
    assert json.loads((run / "run.json").read_text())["outcome"] == "failed"


def test_valid_weak_label_file_loads(tmp_path):
    _, spec = write_producer(tmp_path, label_rows())
    rows = _load(spec, {"q0", "q1", "q2", "q3"})
    assert len(rows) == 12
    assert sum(r["constraint_label"] is not None for r in rows) == 5
    assert sum(r["constraint_label"] is None for r in rows) == 7


def test_contract_mismatch_stops(tmp_path):
    train = {"q0", "q1", "q2", "q3"}
    _, spec = write_producer(tmp_path / "a", label_rows(), handoff_schema_version=2)
    with pytest.raises(ConstraintLabelError, match="schema_version 2 differs from 1"):
        _load(spec, train)
    _, spec = write_producer(tmp_path / "b", label_rows())
    with pytest.raises(ConstraintLabelError, match="sha256"):
        _load({**spec, "sha256": "0" * 64}, train)
    _, spec = write_producer(tmp_path / "c", label_rows(), split_sha="b" * 64)
    with pytest.raises(ConstraintLabelError, match="split_manifest_sha256"):
        _load({**spec, "split_manifest_sha256": SPLIT_SHA}, train)


def test_non_train_rows_stop_the_run(tmp_path):
    rows = [*label_rows(3), {"kind": "pair", "query_id": "q_val_3", "query": "q", "product_id": "B020",
                             "constraint_label": "violated"}]
    _, spec = write_producer(tmp_path, rows)
    with pytest.raises(ConstraintLabelError, match=r"\(q_val_3, B020\) is not a train query"):
        _load(spec, {"q0"})


def test_challenge_item_rows_stop_the_run(tmp_path):
    banned = tr.challenge_pairs(write_challenge(tmp_path / "challenge"))          # (q7, B010), INV-10
    rows = [*label_rows(3), {"kind": "pair", "query_id": "q7", "query": QUERIES["q7"], "product_id": "B010",
                             "constraint_label": "satisfied"}]
    _, spec = write_producer(tmp_path, rows)
    with pytest.raises(ConstraintLabelError, match=r"\(q7, B010\) is a challenge item pair"):
        _load(spec, {"q0", "q7"}, banned)
