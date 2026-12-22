"""INV-10: challenge items never train. E05-REQ-48 (story 5.2); E05-REQ-66, E05-REQ-68 (story 5.3)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from substituterank.constraints.freeze import challenge_pairs, freeze_version
from substituterank.constraints.training_set import (
    TrainingSetError,
    build_rows,
    check_output_path,
    check_training_rows,
    write_rows,
)
from substituterank.data_processing.split import normalize_query, read_split_manifest
from substituterank.evaluation.guard import FrozenSplitError, check_access
from tests.challenge_fixture import GUIDELINES, TRAIN, UNSEEN, examples, items, rows_by_pid, split_manifest
from tests.conftest import REPO_ROOT

pytestmark = pytest.mark.gate
DEFAULT_OUT = "data/processed/constraint_training/rules-v0.jsonl"


@pytest.mark.parametrize("caller", ["trainer", "constraint_training_set"])
def test_trainer_request_raises(tmp_path: Path, caller: str):
    manifest = read_split_manifest(split_manifest(tmp_path))
    with pytest.raises(FrozenSplitError, match="challenge"):
        check_access(manifest, "challenge", caller=caller, ledger=tmp_path / "ledger.jsonl")
    assert not (tmp_path / "ledger.jsonl").exists()


def test_training_set_disjoint_from_challenge(tmp_path: Path):
    freeze_version(items(), version="v0", guidelines=GUIDELINES, root=tmp_path / "sets")
    banned, item_ids = challenge_pairs(tmp_path / "sets")
    assert (normalize_query("usb-c cable at least 100W"), "K-100") in banned
    rows, stats = build_rows(examples(), rows_by_pid(), train_ids=TRAIN, banned_pairs=banned)
    assert stats["n_challenge_pairs_excluded"] == 1
    pairs = {(normalize_query(r["query"]), r["product_id"]) for r in rows if r["kind"] == "pair"}
    assert (normalize_query("usb-c cable at least 100W"), "K-100") not in pairs and pairs & banned == set()
    check_training_rows(rows, UNSEEN, banned_pairs=banned, challenge_item_ids=item_ids)
    leaked = rows + [{**rows[0], "row_id": "x", "query": "usb-c cable at least 100W", "product_id": "K-100"}]
    with pytest.raises(TrainingSetError, match="K-100"):
        check_training_rows(leaked, UNSEEN, banned_pairs=banned, challenge_item_ids=item_ids)


def test_training_set_untracked_path(tmp_path: Path):
    check_output_path(REPO_ROOT / DEFAULT_OUT)
    ignored = subprocess.run(["git", "check-ignore", "-q", DEFAULT_OUT], cwd=REPO_ROOT, check=False)
    assert ignored.returncode == 0
    check_output_path(tmp_path / "rows.jsonl")  # outside the repository: allowed
    inside = REPO_ROOT / "data" / "challenge_sets" / "constraint-training.jsonl"
    with pytest.raises(TrainingSetError, match="challenge_sets"):
        write_rows(inside, [{"row_id": "r"}])
    assert not inside.exists()
    with pytest.raises(TrainingSetError, match="git-ignored"):
        check_output_path(REPO_ROOT / "configs" / "constraint-training.jsonl")
