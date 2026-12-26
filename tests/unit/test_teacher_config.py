"""E04-REQ-02, REQ-08, REQ-09, REQ-12: the reranker config holds every tunable and is checked before step 1."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest
import yaml

from substituterank.common.config import config_sha256
from substituterank.training.train_reranker import IMBALANCE_OPTIONS, TeacherConfigError, check_config
from tests.conftest import REPO_ROOT

pytestmark = pytest.mark.unit


@pytest.fixture
def cfg() -> dict:
    return yaml.safe_load((REPO_ROOT / "configs" / "reranker.yaml").read_text())


def test_gain_weights_need_four_values(cfg: dict):
    cfg["gain_weights"] = [1.0, 0.1, 0.01]
    with pytest.raises(TeacherConfigError, match="gain_weights"):
        check_config(cfg)


def test_unknown_imbalance_option_rejected(cfg: dict):
    cfg["loss"]["imbalance"] = "smote"
    with pytest.raises(TeacherConfigError) as err:
        check_config(cfg)
    assert len(IMBALANCE_OPTIONS) == 5
    for option in IMBALANCE_OPTIONS:
        assert option in str(err.value)


def test_three_heads_without_parent_stage_refused(cfg: dict):
    cfg.update(heads=["esci", "rank", "constraint"], parent_run_id=None)
    with pytest.raises(TeacherConfigError, match=r"parent_run_id.*esci \+ rank"):
        check_config(cfg)


def test_staged_and_single_task_configs_accepted(cfg: dict):
    for heads, parent in ((["esci"], None), (["esci", "rank"], "20261222-000000-reranker-teacher-esci-s13"),
                          (["constraint"], None)):
        check_config({**copy.deepcopy(cfg), "heads": heads, "parent_run_id": parent})


def test_config_hash_tracks_tunables(cfg: dict):
    cfg["loss"]["lambda_2"] = 0.5
    first, second = config_sha256(check_config(copy.deepcopy(cfg))), config_sha256(check_config(copy.deepcopy(cfg)))
    cfg["loss"]["lambda_2"] = 1.0
    assert first == second != config_sha256(check_config(cfg))


def test_missing_tunable_fails(cfg: dict, tmp_path: Path):
    del cfg["model"]["max_seq_len"]
    with pytest.raises(TeacherConfigError, match=r"model\.max_seq_len"):
        check_config(cfg)


def test_unknown_early_stop_metric_rejected(cfg: dict):
    """E04-REQ-39: the early-stop metric is the selection metric, Macro-F1 or nDCG@10."""
    cfg["selection"]["metric"] = "accuracy"
    with pytest.raises(TeacherConfigError) as err:
        check_config(cfg)
    assert "macro_f1" in str(err.value) and "ndcg@10" in str(err.value)
    cfg["selection"].update(metric="macro_f1", patience=0)
    with pytest.raises(TeacherConfigError, match="patience"):
        check_config(cfg)


def test_score_challenge_must_be_bool(cfg: dict):
    """B5 clean-label plan: train.score_challenge is true by default; anything but a bool is refused."""
    assert cfg["train"]["score_challenge"] is True
    del cfg["train"]["score_challenge"]
    check_config(copy.deepcopy(cfg))   # earlier configs without the key keep scoring the challenge set
    cfg["train"]["score_challenge"] = "no"
    with pytest.raises(TeacherConfigError, match="score_challenge"):
        check_config(cfg)
