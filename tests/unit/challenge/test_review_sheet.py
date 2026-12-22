"""Blind review sheet and its reader (E05-REQ-44 person step, built for the owner's review)."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from substituterank.constraints.challenge import ChallengeError, read_review, sample_items, write_sheet
from tests.challenge_fixture import fill_sheet, items, products

pytestmark = [pytest.mark.unit, pytest.mark.fixture]


def _drafts() -> list[dict]:
    out = items()
    for it in out:
        it.update(review_status="pending", reviewers=[], version="draft")
        it["draft"] = {c["product_id"]: ["satisfied"] * len(c["gold_states"]) for c in it["candidates"]}
        for c in it["candidates"]:
            c.update(gold_states=[], gold_eligible=None)
    return out


def _rows(path: Path) -> list[dict]:
    with path.open(newline="") as fh:
        return list(csv.DictReader(fh))


def test_sheet_is_blind_and_complete(tmp_path: Path):
    sheet = tmp_path / "review.csv"
    write_sheet(sheet, _drafts(), products())
    rows = _rows(sheet)
    assert len(rows) == 12  # one row per (item, candidate, hard constraint)
    assert all(r["state"] == "" for r in rows)
    assert "satisfied" not in sheet.read_text().lower() and "draft" not in rows[0]
    assert {r["product_text"] for r in rows if r["product_id"] == "K-100"} == {"TITLE: 100W USB-C Cable"}


def test_filled_sheet_round_trips_gold(tmp_path: Path):
    sheet = tmp_path / "review.csv"
    write_sheet(sheet, _drafts(), products())
    fill_sheet(sheet, items())
    reviewed = read_review(sheet, _drafts(), reviewer="owner")
    assert all(it["review_status"] == "approved" and it["reviewers"] == ["owner"] for it in reviewed)
    assert all("draft" not in it for it in reviewed)
    gold = {(it["item_id"], c["product_id"]): (c["gold_eligible"], [s["state"] for s in c["gold_states"]])
            for it in items() for c in it["candidates"]}
    assert {(it["item_id"], c["product_id"]): (c["gold_eligible"], [s["state"] for s in c["gold_states"]])
            for it in reviewed for c in it["candidates"]} == gold


def test_reject_blank_and_partial_rows(tmp_path: Path):
    sheet = tmp_path / "review.csv"
    write_sheet(sheet, _drafts(), products())
    rows = _rows(sheet)
    for r in rows:
        r["state"] = {"ch-01": "reject", "ch-02": ""}.get(r["item_id"], "unknown")
    with sheet.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    status = {it["item_id"]: it["review_status"] for it in read_review(sheet, _drafts(), reviewer="owner")}
    assert status["ch-01"] == "rejected" and status["ch-02"] == "pending" and status["ch-03"] == "approved"
    rows[[r["item_id"] for r in rows].index("ch-06")]["state"] = ""  # one of ch-06's four rows left blank
    rows[0]["state"] = "maybe"
    with sheet.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(ChallengeError, match=r"(?s)line 2.*maybe.*ch-06.*partly"):
        read_review(sheet, _drafts(), reviewer="owner")


def test_second_annotator_sample_is_seeded():
    a, b = sample_items(_drafts(), 3, seed=7), sample_items(_drafts(), 3, seed=7)
    assert [i["item_id"] for i in a] == [i["item_id"] for i in b] and len(a) == 3
