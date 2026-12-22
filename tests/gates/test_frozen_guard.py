"""E02-REQ-53 … REQ-59 (AD-7, INV-3, INV-10): the frozen-split access guard."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.data_processing.split import FROZEN, SCHEMA_VERSION
from substituterank.evaluation.guard import FrozenSplitError, check_access, load_split_ids
from tests.conftest import REPO_ROOT

pytestmark = pytest.mark.gate
FROZEN_SPLITS = ["test_official", "test_unseen_product", "challenge"]
AAA, BBB, CCC = "a" * 64, "b" * 64, "c" * 64


def _manifest(tmp_path: Path, with_test_files: bool = False) -> Path:
    """A CT-04 manifest with the E01 `frozen` flags; test ID files are absent unless asked."""
    splits = {}
    for name in ("train", "validation", "test_official", "test_unseen_product"):
        splits[name] = {"query_ids_file": f"{name}.txt", "frozen": FROZEN[name]}
        if with_test_files or not FROZEN[name]:
            (tmp_path / f"{name}.txt").write_text(f"{name}-q1\n{name}-q2\n")
    splits["challenge"] = {"freeze_manifest": None, "frozen": True}
    path = tmp_path / "MANIFEST.json"
    path.write_text(json.dumps({"schema_version": SCHEMA_VERSION, "splits": splits}))
    return path


def _freeze(tmp_path: Path, config_hash: str) -> Path:
    path = tmp_path / "freeze.json"
    path.write_text(json.dumps({"config_sha256": config_hash}))
    return path


def _flagged(tmp_path: Path, config_hash: str, **extra) -> dict:
    return {"caller": "evaluator", "frozen_evaluation": True, "config_hash": config_hash, "run_id": "run-1",
            "ledger": tmp_path / "frozen-openings.jsonl", **extra}


def _ledger(tmp_path: Path) -> list[dict]:
    path = tmp_path / "frozen-openings.jsonl"
    return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []


def test_training_loader_refuses_frozen(tmp_path: Path):
    manifest = _manifest(tmp_path, with_test_files=True)
    calls = 0
    for caller in ("trainer", "miner", "calibrator", "router"):
        for split in FROZEN_SPLITS:
            with pytest.raises(FrozenSplitError):
                load_split_ids(manifest, split, caller=caller)
            calls += 1
        assert load_split_ids(manifest, "train", caller=caller) == ["train-q1", "train-q2"]
        assert load_split_ids(manifest, "validation", caller=caller) == ["validation-q1", "validation-q2"]
    assert calls == 12 and _ledger(tmp_path) == []


def test_evaluation_needs_flag_and_hash(tmp_path: Path):
    manifest = _manifest(tmp_path)  # no test ID file: opening it would raise FileNotFoundError instead
    with pytest.raises(FrozenSplitError, match="flag"):
        load_split_ids(manifest, "test_official", caller="evaluator", config_hash=AAA)
    with pytest.raises(FrozenSplitError, match="config hash"):
        load_split_ids(manifest, "test_official", caller="evaluator", frozen_evaluation=True)


def test_test_split_before_freeze_raises(tmp_path: Path):
    manifest = _manifest(tmp_path)
    with pytest.raises(FrozenSplitError, match="no freeze record"):
        load_split_ids(manifest, "test_official", **_flagged(tmp_path, AAA))
    assert _ledger(tmp_path) == []


def test_config_hash_mismatch_raises(tmp_path: Path):
    manifest = _manifest(tmp_path)
    with pytest.raises(FrozenSplitError, match=f"{BBB}.*{AAA}"):
        load_split_ids(manifest, "test_official", **_flagged(tmp_path, BBB, freeze_record=_freeze(tmp_path, AAA)))


def test_opening_logged(tmp_path: Path):
    manifest = _manifest(tmp_path, with_test_files=True)
    record: dict = {"run_id": "run-1"}
    ids = load_split_ids(manifest, "test_official",
                         **_flagged(tmp_path, AAA, freeze_record=_freeze(tmp_path, AAA), run_record=record))
    assert ids == ["test_official-q1", "test_official-q2"]
    [line] = _ledger(tmp_path)
    assert {k: line[k] for k in ("split", "config_sha256", "run_id", "repeat")} == \
        {"split": "test_official", "config_sha256": AAA, "run_id": "run-1", "repeat": False}
    assert line["time"]
    assert record["frozen_openings"] == [line]


def test_second_opening_other_hash_raises(tmp_path: Path):
    manifest = _manifest(tmp_path, with_test_files=True)
    load_split_ids(manifest, "test_official", **_flagged(tmp_path, AAA, freeze_record=_freeze(tmp_path, AAA)))
    with pytest.raises(FrozenSplitError, match="already opened"):
        load_split_ids(manifest, "test_official", **_flagged(tmp_path, CCC, freeze_record=_freeze(tmp_path, CCC)))
    load_split_ids(manifest, "test_official", **_flagged(tmp_path, AAA, freeze_record=_freeze(tmp_path, AAA)))
    assert [x["repeat"] for x in _ledger(tmp_path)] == [False, True]


def test_challenge_reads_logged(tmp_path: Path):
    manifest = json.loads(_manifest(tmp_path).read_text())
    check_access(manifest, "challenge", **_flagged(tmp_path, AAA))
    [line] = _ledger(tmp_path)
    assert line["split"] == "challenge" and line["config_sha256"] == AAA
    with pytest.raises(FrozenSplitError):
        check_access(manifest, "challenge", caller="trainer", ledger=tmp_path / "frozen-openings.jsonl")


@pytest.mark.needs_data
def test_real_manifest_refuses_frozen_splits(tmp_path: Path):
    """The guard reads the real CT-04 manifest; only refusal is checked on test splits."""
    manifest = REPO_ROOT / "data" / "processed" / "splits" / "MANIFEST.json"
    if not manifest.exists():
        pytest.skip("real split manifest not built")
    assert load_split_ids(manifest, "validation", caller="trainer")
    for split in FROZEN_SPLITS:
        with pytest.raises(FrozenSplitError):
            load_split_ids(manifest, split, caller="trainer", ledger=tmp_path / "ledger.jsonl")
        with pytest.raises(FrozenSplitError, match="no freeze record|flag"):
            load_split_ids(manifest, split, caller="evaluator", ledger=tmp_path / "ledger.jsonl")


def test_s1_benchmark_reads_no_frozen_split(s1_bench: Path, s1_workspace: Path):
    """E02-REQ-86: the S1 benchmark opens no frozen split and reads labels of train/validation only."""
    assert not (s1_workspace.parent / "frozen-openings.jsonl").exists()
    runs = [p for p in s1_bench.parent.iterdir() if "-eval-" in p.name or "-b0-build-" in p.name]
    assert len(runs) == 4
    for run in runs:
        record = json.loads((run / "run.json").read_text())
        assert set(record["splits_read"]) <= {"train", "validation"}, run.name
        assert "frozen_openings" not in record


def test_s3_exit_reads_no_frozen_test(tmp_path: Path):
    """INV-3 (E05 story 2): the S3 exit runs open no frozen test split; they read validation and the challenge
    slice only, and the slice through its freeze manifest hash, not the opening ledger."""
    from tests.b6_fixture import s3_exit

    ws = s3_exit(tmp_path)
    assert not ws["ledger"].exists()
    runs = [Path(r) for d in ws["runs"].values() if isinstance(d, dict) for r in d.values()] + [ws["report"]]
    for run in runs:
        record = json.loads((run / "run.json").read_text())
        assert set(record["splits_read"]) <= {"validation", "challenge"}, run.name
        assert "frozen_openings" not in record
    assert {json.loads((r / "run.json").read_text())["splits_read"][0] for r in runs[:-1]} == {"validation",
                                                                                                "challenge"}


def test_s4_exit_reads_no_frozen_test(tmp_path: Path):
    """INV-3 (E05 story 5): the S4 exit runs (B6 vs B4) open no frozen test split; the ledger stays empty."""
    from tests.b6_fixture import s4_exit

    ws = s4_exit(tmp_path)
    assert not ws["ledger"].exists()
    runs = [Path(r) for d in ws["runs"].values() if isinstance(d, dict) for r in d.values() if r] + [ws["report"]]
    assert len(runs) == 3
    for run in runs:
        record = json.loads((run / "run.json").read_text())
        assert set(record["splits_read"]) <= {"validation", "challenge"}, run.name
        assert "frozen_openings" not in record
