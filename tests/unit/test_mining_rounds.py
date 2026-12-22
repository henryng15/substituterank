"""E03-REQ-55 … REQ-57: at most 3 mining rounds, validation metrics per round, stop when Recall@100 stops rising."""

from __future__ import annotations

from pathlib import Path

import pytest

from substituterank.retrieval import mining_rounds as mr

pytestmark = pytest.mark.unit


def _cfg(max_rounds: int = 3) -> dict:
    return {"seed": 13,
            "dense": {"index_id": "b3-expc-r1-flatip", "artifact_id": "bi_encoder-b3-expc-r1"},
            "negatives": {"source": "dense", "round": 1, "max_rounds": max_rounds, "previous_run": "runs/exp-a",
                          "dir": "data/processed/negatives/expc-dense-r1"}}


def _run(recalls: list[float], max_rounds: int = 3) -> tuple[dict, list[dict]]:
    """Fake mine and train steps; the trained model of round r scores recalls[r - 1] on validation."""
    seen: list[dict] = []

    def mine(rc: dict) -> Path:
        seen.append(rc)
        return Path(f"mine-r{rc['negatives']['round']}")

    def train(rc: dict) -> Path:
        return Path(f"train-r{rc['negatives']['round']}")

    def measure(run: Path) -> dict:
        r = int(run.name.rsplit("-r", 1)[1])
        return {"recall@100": recalls[r - 1], "ndcg@10": recalls[r - 1] / 2}

    return mr.run_rounds(_cfg(max_rounds), mine=mine, train=train, measure=measure), seen


def test_round_cap_three():
    with pytest.raises(mr.RoundsError, match="max_rounds"):
        _run([0.5, 0.6, 0.7, 0.8], max_rounds=4)
    with pytest.raises(mr.RoundsError, match="max_rounds"):
        _run([0.5], max_rounds=0)
    summary, seen = _run([0.5, 0.6, 0.7, 0.8], max_rounds=3)
    assert [r["round"] for r in summary["rounds"]] == [1, 2, 3] and len(seen) == 3


def test_round_configs_chain_previous_round_index():
    summary, seen = _run([0.50, 0.52, 0.53])
    assert [rc["negatives"]["previous_run"] for rc in seen] == ["runs/exp-a", "train-r1", "train-r2"]
    assert [rc["negatives"]["dir"] for rc in seen] == [f"data/processed/negatives/expc-dense-r{r}" for r in (1, 2, 3)]
    assert [rc["dense"]["index_id"] for rc in seen] == [f"b3-expc-r{r}-flatip" for r in (1, 2, 3)]
    assert [rc["dense"]["artifact_id"] for rc in seen] == [f"bi_encoder-b3-expc-r{r}" for r in (1, 2, 3)]
    with pytest.raises(mr.RoundsError, match="-r1"):
        mr.round_config({**_cfg(), "dense": {"index_id": "b3", "artifact_id": "b3-r1"}}, 2, "x")


def test_each_round_records_validation_metrics():
    summary, _ = _run([0.50, 0.52, 0.53])
    for entry in summary["rounds"]:
        assert set(entry["validation"]) == {"recall@100", "ndcg@10"}
        assert entry["train_run"] == f"train-r{entry['round']}" and entry["mining_run"] == f"mine-r{entry['round']}"
    assert summary["rounds"][1]["validation"] == {"recall@100": 0.52, "ndcg@10": 0.26}


@pytest.mark.parametrize("recalls, n_rounds, kept", [([0.50, 0.49], 2, 1), ([0.50, 0.50], 2, 1),
                                                     ([0.50, 0.52, 0.53], 3, 3)])
def test_stop_when_validation_stops_improving(recalls: list[float], n_rounds: int, kept: int):
    summary, _ = _run(recalls + [0.9] * (3 - len(recalls)))  # rounds after a stop would score 0.9
    assert len(summary["rounds"]) == n_rounds
    assert summary["selected_round"] == kept and summary["selected_train_run"] == f"train-r{kept}"
    assert "validation" in summary["selection_reason"] and "recall@100" in summary["selection_reason"]
    if n_rounds < 3:
        assert "not above" in summary["rounds"][-1]["stopped"]
