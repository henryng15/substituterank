"""B5 clean-label plan: training sample, screening order, gold pairs, blind sheets, label merge, hand-off and
agreement on hand-made rows. Values are not measurements (D-002)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.constraints import clean_labels as cl
from substituterank.constraints.freeze import cohen_kappa
from substituterank.data_processing.split import normalize_query
from substituterank.training.constraint_labels import load_constraint_labels
from tests.head2_fixture import write_producer

pytestmark = pytest.mark.unit


def _pairs() -> list[dict]:
    states = ["violated"] * 3 + ["satisfied"] * 6 + ["unknown"] * 8
    return [{"row_id": f"ctr-q{i}-P{i}", "kind": "pair", "query_id": f"q{i}", "query": f"query {i}",
             "product_id": f"P{i}", "constraint_label": s} for i, s in enumerate(states)]


def test_training_sample_is_stratified_seeded_and_numbered():
    keys, overlap = cl.sample_training(_pairs(), {"violated": None, "satisfied": 2, "unknown": 3}, 4, seed=13)
    assert [k["item"] for k in keys] == [1, 2, 3, 4, 5, 6, 7, 8]
    counts = {s: sum(k["weak_label"] == s for k in keys) for s in ("violated", "satisfied", "unknown")}
    assert counts == {"violated": 3, "satisfied": 2, "unknown": 3}
    assert len(overlap) == 4 and overlap <= {k["item"] for k in keys}
    assert (keys, overlap) == cl.sample_training(_pairs(), {"violated": None, "satisfied": 2, "unknown": 3}, 4, 13)
    with pytest.raises(cl.CleanLabelError, match="satisfied"):
        cl.sample_training(_pairs(), {"satisfied": 99}, 0, 13)


def test_screen_order_drops_excluded_ids_and_challenge_texts():
    queries = {str(i): f"query {i}" for i in range(20)}
    banned = {normalize_query("Query  5")}   # challenge_pairs gives normalized texts
    order = cl.screen_order(queries, {"3", "4"}, banned, seed=13)
    ids = [r["query_id"] for r in order]
    assert len(ids) == 17 and not {"3", "4", "5"} & set(ids)
    assert ids != sorted(ids, key=int)
    assert ids == [r["query_id"] for r in cl.screen_order(queries, {"3", "4"}, banned, seed=13)]


def test_gold_pairs_take_the_top_k_and_refuse_missing_lists():
    lines = [{"query_id": "7", "ranked": [{"product_id": f"P{r}", "rank": r} for r in (3, 1, 2)]},
             {"query_id": "8", "ranked": [{"product_id": "X", "rank": 1}]}]
    assert cl.gold_pairs(lines, ["7"], top_k=2) == [("7", "P1", 1), ("7", "P2", 2)]
    with pytest.raises(cl.CleanLabelError, match="9"):
        cl.gold_pairs(lines, ["7", "9"], top_k=2)


def test_sheet_row_shows_text_only():
    product = {"product_title": "USB cable", "product_brand": "Acme", "product_color": None,
               "product_bullet_point": "x" * 500, "esci_label": "E"}
    row = cl.sheet_row(4, "usb cable 2m", product, bullet_chars=300)
    assert set(row) == {"item", "query", "title", "brand", "color", "bullets"}
    assert row["color"] is None and len(row["bullets"]) == 300


def test_read_labels_merges_a_folder_and_refuses_bad_rows(tmp_path: Path):
    d = tmp_path / "A"
    d.mkdir()
    (d / "train_a_000.jsonl").write_text('{"item": 1, "label": "satisfied"}\n')
    (d / "gold_000.jsonl").write_text('{"item": 100001, "label": "violated"}\n')
    assert cl.read_labels(d) == {1: "satisfied", 100001: "violated"} and cl.read_labels(None) == {}
    (d / "dup.jsonl").write_text('{"item": 1, "label": "unknown"}\n')
    with pytest.raises(cl.CleanLabelError, match="twice"):
        cl.read_labels(d)
    (tmp_path / "bad.jsonl").write_text('{"item": 2, "label": "maybe"}\n')
    with pytest.raises(cl.CleanLabelError, match="maybe"):
        cl.read_labels(tmp_path / "bad.jsonl")


def _keys() -> tuple[list[dict], list[dict]]:
    train = [{"item": i, "row_id": f"ctr-q{i}-P{i}", "query_id": f"q{i}", "query": f"query {i}",
              "product_id": f"P{i}", "weak_label": w} for i, w in ((1, "violated"), (2, "satisfied"), (3, "unknown"))]
    gold = [{"item": 100000 + i, "query_id": "v1", "query": "slim case", "product_id": f"G{i}", "rank": i,
             "weak_label": None} for i in (1, 2, 3)]
    return train, gold


def test_build_keeps_agreed_or_decided_labels_and_masks_open_disagreements():
    train, gold = _keys()
    a = {1: "violated", 2: "satisfied", 3: "unknown", 100001: "satisfied", 100002: "violated", 100003: "unknown"}
    b = {1: "violated", 2: "violated", 3: "satisfied", 100001: "satisfied", 100002: "unknown", 100003: "unknown"}
    out = cl.build(_pairs()[:5], train, gold, a, b, decisions={3: "unknown"})
    labels = {r["row_id"]: r["constraint_label"] for r in out["handoff"]}
    assert len(out["handoff"]) == 5 and labels["ctr-q0-P0"] is None   # not sampled
    assert labels["ctr-q1-P1"] == "violated" and labels["ctr-q2-P2"] is None and labels["ctr-q3-P3"] == "unknown"
    assert [(g["item"], g["label"], g["decided_by"]) for g in out["gold"]] == [
        (100001, "satisfied", "agreement"), (100003, "unknown", "agreement")]
    assert out["train_disagreements"] == [{"item": 2, "label_a": "satisfied", "label_b": "violated"}]
    assert [r["item"] for r in out["gold_disagreements"]] == [100002]
    with pytest.raises(cl.CleanLabelError, match="no key file"):
        cl.build([], train, gold, {7: "unknown"}, {}, {})


def test_handoff_loads_in_the_trainer(tmp_path: Path):
    train, gold = _keys()
    a = b = {1: "violated", 2: "satisfied"}
    rows = cl.build(_pairs()[:4], train, gold, a, b, {})["handoff"]
    _, spec = write_producer(tmp_path, rows)
    loaded = load_constraint_labels(spec, train_ids={f"q{i}" for i in range(4)}, banned_pairs=set(),
                                    split_manifest_sha256=spec["split_manifest_sha256"])
    assert [r["constraint_label"] for r in loaded] == [None, "violated", "satisfied", None]


def test_agreement_report_and_multiclass_kappa():
    train, gold = _keys()
    a = {1: "violated", 2: "satisfied", 3: "unknown", 100001: "satisfied"}
    b = {1: "violated", 2: "violated", 3: "unknown", 100001: "satisfied"}
    rep = cl.report(a, b, train, gold)
    assert rep["a_vs_b_train"]["n"] == 3 and rep["a_vs_b_train"]["n_agree"] == 2
    assert rep["a_vs_b_train"]["confusion"] == {"satisfied|violated": 1, "unknown|unknown": 1, "violated|violated": 1}
    assert rep["a_vs_b_gold"]["n"] == 1
    assert rep["weak_vs_final_train"]["n"] == 2 and rep["weak_vs_final_train"]["n_agree"] == 2
    # p_o = 2/3; p_e = (1*2 + 1*0 + 1*1) / 9 = 1/3; kappa = 0.5
    assert rep["a_vs_b_train"]["kappa"] == 0.5
    assert cohen_kappa([1, 0, 1, 1], [1, 0, 0, 1])["kappa"] == 0.5   # binary values unchanged


def test_owner_sheet_is_readable_markdown():
    rows, table = cl.owner_sheet([{"item": 2, "label_a": "satisfied", "label_b": "violated"}],
                                 {2: {"item": 2, "query": "a|b", "title": "T", "brand": None, "color": "red",
                                      "bullets": "x"}})
    assert rows == [{"item": 2, "query": "a|b", "title": "T", "brand": None, "color": "red", "bullets": "x",
                     "label_a": "satisfied", "label_b": "violated"}]
    lines = table.splitlines()
    assert lines[0].startswith("| item | query") and lines[2] == "| 2 | a\\|b | T |  | red | x | satisfied | violated |"
    assert json.dumps(rows)
