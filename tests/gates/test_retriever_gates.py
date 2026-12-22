"""E03 story 3.1 gates: train split only (INV-1, AD-7), frozen splits refused (INV-3), challenge items
excluded (INV-10), validation-only selection (INV-2) and git-ignored artifacts (E03-REQ-24)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
import yaml

from substituterank.evaluation.gates import RunRecordGateError, check_run_record
from substituterank.evaluation.guard import FrozenSplitError
from substituterank.retrieval import train_biencoder as tb
from tests.b2_fixture import b2_trained, copy_config, run_dirs, write_challenge  # noqa: F401
from tests.conftest import REPO_ROOT

pytestmark = [pytest.mark.gate, pytest.mark.fixture]


def _manifest(cfg_path: Path) -> Path:
    data_cfg = yaml.safe_load(Path(yaml.safe_load(cfg_path.read_text())["data_config"]).read_text())
    return Path(data_cfg["processed_dir"]) / "splits" / "MANIFEST.json"


def _no_step(exp: Path) -> dict:
    run = run_dirs(exp)[0]
    assert not (run / "checkpoints").exists()
    record = json.loads((run / "run.json").read_text())
    assert record["outcome"] == "failed"
    return record


def test_retriever_sampler_reads_train_split_only(b2_trained, tmp_path: Path, monkeypatch):
    reads, seen = [], {}
    real_load, real_train, real_check = tb.load_split_ids, tb.train, tb.check_train_only

    def load_spy(path, split, **kw):
        reads.append((split, kw.get("caller")))
        return real_load(path, split, **kw)

    def train_spy(base_dir, data, *a, **kw):
        seen["qids"] = {q for q, _, _ in data.pairs}
        return real_train(base_dir, data, *a, **kw)

    def check_spy(qids, manifest_path):
        seen["checked"] = set(qids)
        return real_check(qids, manifest_path)

    monkeypatch.setattr(tb, "load_split_ids", load_spy)
    monkeypatch.setattr(tb, "train", train_spy)
    monkeypatch.setattr(tb, "check_train_only", check_spy)
    tb.run(copy_config(b2_trained[0], tmp_path), tmp_path / "experiments")
    train_ids = set((_manifest(b2_trained[0]).parent / "train.txt").read_text().split())
    assert seen["qids"] and seen["qids"] <= train_ids and seen["checked"] == seen["qids"]
    assert reads == [("train", "retriever_trainer")]  # validation labels come only via the evaluator loader


def test_retriever_sampler_raises_on_non_train_query(b2_trained):
    manifest = _manifest(b2_trained[0])
    tb.check_train_only(["1", "2"], manifest)
    with pytest.raises(tb.SplitAccessError, match="validation"):
        tb.check_train_only(["1", "3"], manifest)
    with pytest.raises(tb.SplitAccessError, match="test_official"):
        tb.check_train_only(["2", "5"], manifest)


@pytest.mark.parametrize("split", ["test_official", "test_unseen_product", "challenge"])
def test_retriever_trainer_refuses_frozen_splits(b2_trained, tmp_path: Path, split):
    cfg_path = copy_config(b2_trained[0], tmp_path)
    cfg = yaml.safe_load(cfg_path.read_text())
    cfg["selection"]["split"] = split
    cfg_path.write_text(yaml.safe_dump(cfg))
    with pytest.raises(FrozenSplitError, match=split):
        tb.run(cfg_path, tmp_path / "experiments")
    _no_step(tmp_path / "experiments")


def test_retriever_trainer_stops_on_challenge_query(b2_trained, tmp_path: Path):
    freeze = write_challenge(tmp_path / "challenge", "USB-C cable 100W 2m braided")
    cfg_path = copy_config(b2_trained[0], tmp_path, challenge_freeze_manifest=str(freeze))
    with pytest.raises(tb.ChallengeLeakError, match="ch-001"):
        tb.run(cfg_path, tmp_path / "experiments")
    assert "ch-001" in _no_step(tmp_path / "experiments")["error"]


def test_challenge_check_passes_without_overlap(tmp_path: Path):
    freeze = write_challenge(tmp_path, "laptop 16gb ram")
    assert "0 of 1" in tb.check_challenge({"1": "usb-c cable 100w 2m braided"}, freeze)
    assert "no challenge set" in tb.check_challenge({"1": "x"}, None)


def test_selection_reason_on_test_split_rejected(b2_trained):
    record = json.loads((b2_trained[1] / "run.json").read_text())
    check_run_record(record)
    with pytest.raises(RunRecordGateError, match="test_official"):
        check_run_record({**record, "selection_reason": "max test_official P-B recall@100"})


def test_e03_artifacts_git_ignored():
    cfg = yaml.safe_load((REPO_ROOT / "configs" / "b2.yaml").read_text())
    paths = ["models/x", "checkpoints/x", "indexes/x/MANIFEST.json", "experiments/r1/checkpoints/x",
             f"{cfg['indexes_dir']}/{cfg['dense']['index_id']}/embeddings.npy",
             f"{cfg['models_dir']}/{cfg['dense']['artifact_id']}/model.safetensors",
             f"experiments/r1/{tb.CHECKPOINTS_DIR}/step-000001/{tb.STATE_FILE}"]
    out = subprocess.run(["git", "check-ignore", *paths], cwd=REPO_ROOT, capture_output=True, text=True,
                         check=False)
    assert out.stdout.split() == paths
