"""E05-REQ-74: an LLM-drafted pre-annotation in evaluation or challenge data fails the data check; training data
may hold it (TRAINING_PLAN §6.4)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.constraints.challenge import ChallengeError, check_item, check_no_llm_drafts, write_jsonl
from substituterank.constraints.train_extractor import owner_lines
from tests.challenge_fixture import items

pytestmark = pytest.mark.gate

DRAFT = {"side": "query", "id": "q42", "text": "usb-c cable at least 100w", "annotated": True, "origin": "llm_draft",
         "spans": [{"attribute": "power_w", "span_text": "at least 100w"}]}
CLEAN = {**DRAFT, "id": "q41", "origin": "owner"}


def test_llm_draft_outside_training_fails(tmp_path: Path):
    evaluation = write_jsonl(tmp_path / "heldout.jsonl", [CLEAN, DRAFT])
    with pytest.raises(ChallengeError, match=r"heldout.jsonl line 2 \(row q42\)"):
        check_no_llm_drafts(evaluation)
    item = {**items()[0], "origin": "llm_draft"}
    challenge = write_jsonl(tmp_path / "items.jsonl", [item])
    with pytest.raises(ChallengeError, match=rf"items.jsonl line 1 \(row {item['item_id']}\)"):
        check_no_llm_drafts(challenge)
    with pytest.raises(ChallengeError, match="origin 'llm_draft'"):   # the CT-16 item check refuses it too
        check_item(item)
    training = write_jsonl(tmp_path / "train.jsonl", [DRAFT])
    lines = owner_lines([str(training)])
    assert [ln["origin"] for ln in lines] == ["llm_draft"] and lines[0]["spans"][0]["start"] == 12
    check_no_llm_drafts(write_jsonl(tmp_path / "clean.jsonl", [CLEAN]))
    assert json.loads(training.read_text())["id"] == "q42"
