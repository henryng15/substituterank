"""E03-REQ-42 … REQ-45, REQ-47: the negative miner's keep and drop rules on F-MINE, the validation-chosen
margin and the hashed, repeatable negative set."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.retrieval import mine_negatives as mn
from tests.expb_fixture import (F_MINE_CANDIDATES, F_MINE_JUDGED, QUERIES, f_mine_ranked, ranked,
                                split_manifest)

pytestmark = [pytest.mark.unit, pytest.mark.fixture]


def _filter(policy: str = "keep"):
    kept, drops = mn.filter_candidates(F_MINE_CANDIDATES, F_MINE_JUDGED, anchor=0.80, margin=0.10,
                                       unjudged_below_margin=policy)
    return [k["product_id"] for k in kept], drops


def test_judged_c_and_i_kept():
    kept, _ = _filter()
    assert {"p3", "p4"} <= set(kept)


def test_judged_e_and_s_never_negative():
    kept, drops = _filter()
    assert not {"p1", "p2"} & set(kept)
    assert drops["suitable_judged"] == 2


def test_unjudged_above_margin_dropped():
    kept, drops = _filter()
    assert "p5" not in kept and drops["false_negative_margin"] == 1
    assert "p7" in kept  # exactly at 0.80 - 0.10: not above the threshold, so this rule keeps it


@pytest.mark.parametrize("policy", ["keep", "drop"])
def test_unjudged_below_margin_policy(policy: str):
    kept, drops = _filter(policy)
    if policy == "keep":
        assert kept == ["p3", "p7", "p6", "p4"] and "unjudged_below_margin" not in drops
    else:
        assert kept == ["p3", "p4"] and drops["unjudged_below_margin"] == 2
    with pytest.raises(ValueError, match="unjudged_below_margin"):
        mn.filter_candidates(F_MINE_CANDIDATES, F_MINE_JUDGED, anchor=0.8, margin=0.1, unjudged_below_margin="?")


def test_margin_sweep_youden_j():
    # Validation q1 with positive p1 (0.80): judged p2 S (0.78) is suitable; p3 C (0.75), p4 I (0.60) are not.
    rank = ranked({"q1": F_MINE_CANDIDATES}, {"q1": dict(F_MINE_CANDIDATES)})
    values = mn.margin_sweep(rank, {"q1": QUERIES["q1"]}, {"q1": {"p1": "E", **{p: F_MINE_JUDGED[p]
                                                                            for p in ("p2", "p3", "p4")}}},
                             positive_labels={"E"}, grid=[0.01, 0.03, 0.10, 0.30])
    # TPR - FPR: 0.01 flags nothing; 0.03 flags p2 only; 0.10 adds p3; 0.30 adds p4.
    assert values == pytest.approx({0.01: 0.0, 0.03: 1.0, 0.10: 0.5, 0.30: 0.0})


def test_margin_and_reason_recorded():
    stub = {0.05: 0.31, 0.10: 0.42, 0.20: 0.42}  # tie: the smaller margin wins
    margin, reason, values = mn.choose_margin([0.05, 0.10, 0.20], stub.get, metric="youden_j")
    assert margin == 0.10 and values == stub
    assert "validation" in reason and "youden_j" in reason
    record = {"seed": 13, "split_manifest_sha256": "h", "false_negative_margin": margin,
              "selection_reason": reason, "negative_set_sha256": "x" * 64}
    mn.check_mining_record(record)
    with pytest.raises(mn.MiningRecordError, match="selection_reason"):
        mn.check_mining_record({**record, "selection_reason": None})
    with pytest.raises(mn.MiningRecordError, match="false_negative_margin"):
        mn.check_mining_record({**record, "false_negative_margin": None})
    with pytest.raises(ValueError, match="no validation"):
        mn.choose_margin([0.1], lambda m: None, metric="youden_j")


def _mine(tmp: Path, name: str) -> dict:
    manifest = split_manifest(tmp / "splits", train=["q1"], validation=["q3"])
    return mn.mine_set(f_mine_ranked(), {"q1": QUERIES["q1"]}, {"q1": ["p1"]}, {"q1": F_MINE_JUDGED},
                       manifest_path=manifest, freeze_manifest=None, per_query=10, margin=0.10,
                       unjudged_below_margin="keep", out_dir=tmp / name,
                       meta={"round": 1, "source": "bm25", "index_id": "b0-fixture"})


def test_negative_set_provenance_and_repeatable_hash(tmp_path: Path):
    first, again = _mine(tmp_path, "a"), _mine(tmp_path, "b")
    assert len(first["sha256"]) == 64 and first["sha256"] == again["sha256"]
    assert (first["round"], first["source"], first["index_id"]) == (1, "bm25", "b0-fixture")
    assert first["drop_counts"] == {"suitable_judged": 2, "false_negative_margin": 1}
    assert first["false_negative_margin"] == 0.10 and first["n_negatives"] == 4
    meta = json.loads((tmp_path / "a" / "NEGATIVES.json").read_text())
    assert meta["sha256"] == first["sha256"]
    line = json.loads((tmp_path / "a" / "negatives.jsonl").read_text())
    assert line["query_id"] == "q1" and [n["product_id"] for n in line["negatives"]] == ["p3", "p7", "p6", "p4"]


def test_per_query_cap_counts_and_anchor_without_positive(tmp_path: Path):
    manifest = split_manifest(tmp_path / "splits", train=["q1"], validation=[])
    meta = mn.mine_set(f_mine_ranked(), {"q1": QUERIES["q1"]}, {"q1": ["p1"]}, {"q1": F_MINE_JUDGED},
                       manifest_path=manifest, freeze_manifest=None, per_query=2, margin=0.10,
                       unjudged_below_margin="keep", out_dir=tmp_path / "cap", meta={"round": 1, "source": "bm25"})
    assert meta["drop_counts"]["per_query_cap"] == 2 and meta["n_negatives"] == 2
    # No positive score known: the anchor is -inf, so every unjudged candidate is above the margin.
    kept, drops = mn.filter_candidates(F_MINE_CANDIDATES, F_MINE_JUDGED, anchor=float("-inf"), margin=0.1,
                                       unjudged_below_margin="keep")
    assert [k["product_id"] for k in kept] == ["p3", "p4"] and drops["false_negative_margin"] == 3


# --- Experiment C (story 3.4): verified constraint violations on F-CON (E03-REQ-52, REQ-53) ---

from substituterank.constraints.query_rules import parse_query  # noqa: E402
from substituterank.constraints.schema import load_registry  # noqa: E402
from tests.expc_fixture import (EMPTY_CANDIDATES, EMPTY_JUDGED, EMPTY_QUERY, F_CON_CANDIDATES,  # noqa: E402
                                F_CON_JUDGED, F_CON_QUERY, F_CON_ROWS)


def _states() -> dict[str, str] | None:
    pids = [p for p, _ in F_CON_CANDIDATES]
    return mn.candidate_states(parse_query(F_CON_QUERY), F_CON_ROWS, pids, load_registry())


def _con(policy: str = "keep"):
    kept, drops = mn.filter_candidates(F_CON_CANDIDATES, F_CON_JUDGED, anchor=0.80, margin=0.10,
                                       unjudged_below_margin=policy, states=_states())
    return {k["product_id"]: k for k in kept}, drops


def test_f_con_states_come_from_the_evaluator():
    assert _states() == {"p8": "satisfied", "p9": "violated", "p11": "violated", "p10": "unknown",
                         "p12": "satisfied", "p7": "violated"}
    assert mn.candidate_states(parse_query(EMPTY_QUERY), {}, ["p20"], load_registry()) is None


@pytest.mark.parametrize("policy", ["keep", "drop"])
def test_verified_violation_kept(policy: str):
    kept, _ = _con(policy)  # p7: unjudged, Violated, 0.55 < 0.70; kept even when unjudged rows are dropped
    assert kept["p7"]["reason"] == "verified_violation" and kept["p7"]["state"] == "violated"


def test_violation_above_margin_still_dropped():
    kept, drops = _con()  # p9: unjudged, Violated, 0.74 > 0.70
    assert "p9" not in kept and drops["false_negative_margin"] == 1


def test_judged_e_wins_over_violation(tmp_path: Path):
    kept, drops = _con()
    assert "p11" not in kept and drops["suitable_judged"] == 2  # p8 (E, Satisfied) and p11 (E, Violated)
    assert mn.disagreements(F_CON_CANDIDATES, F_CON_JUDGED, _states()) == [{"product_id": "p11", "label": "E"}]
    meta = _mine_con(tmp_path)
    assert meta["label_evaluator_disagreements"] == {"n": 1, "examples": [
        {"query_id": "q2", "product_id": "p11", "label": "E"}]}


def _mine_con(tmp: Path) -> dict:
    queries = {"q2": F_CON_QUERY, "q4": EMPTY_QUERY}
    manifest = split_manifest(tmp / "splits", train=["q2", "q4"], validation=[])
    by_text = {F_CON_QUERY: (F_CON_CANDIDATES, dict(F_CON_CANDIDATES).get),
               EMPTY_QUERY: (EMPTY_CANDIDATES, dict(EMPTY_CANDIDATES).get)}
    return mn.mine_set(lambda text: by_text[text], queries, {"q2": ["p8"], "q4": []},
                       {"q2": F_CON_JUDGED, "q4": EMPTY_JUDGED}, manifest_path=manifest, freeze_manifest=None,
                       per_query=10, margin=0.10, unjudged_below_margin="keep", out_dir=tmp / "c",
                       meta={"round": 1, "source": "dense"}, states={"q2": _states(), "q4": None})


def test_unknown_state_dropped(tmp_path: Path):
    kept, drops = _con()  # p10: judged I, power_w missing -> Unknown (INV-9)
    assert "p10" not in kept and drops["unknown_state"] == 1
    meta = _mine_con(tmp_path)
    assert meta["drop_counts"]["unknown_state"] == 1
    lines = {json.loads(x)["query_id"]: json.loads(x)["negatives"]
             for x in (tmp_path / "c" / "negatives.jsonl").read_text().splitlines()}
    assert lines["q4"] == [{"product_id": "p20", "label": "I", "score": 0.5}]  # empty parse: no state, kept
    assert meta["kept_counts"] == {"judged_unsuitable": 1, "verified_violation": 1}
    assert meta["n_queries_with_states"] == 1


def test_judged_c_with_satisfied_state_kept():
    kept, drops = _con()  # p12: judged C, Satisfied -> the E03-REQ-42 path
    assert kept["p12"]["reason"] == "judged_unsuitable" and kept["p12"]["state"] == "satisfied"
    assert list(kept) == ["p12", "p7"] and sum(drops.values()) == 4
