"""E06-REQ-33: each objective runs 5 steps on CPU with a tiny random-init student, fixture rows, sockets blocked."""

from __future__ import annotations

import math
import socket
from pathlib import Path

import pytest
import torch
import yaml
from pytest_socket import SocketBlockedError

from substituterank.training import distill
from tests.distill_fixture import distill_config, with_teacher_columns
from tests.teacher_fixture import training_rows

pytestmark = [pytest.mark.smoke, pytest.mark.fixture]

CPU = torch.device("cpu")


@pytest.fixture(scope="module")
def cfg(tmp_path_factory: pytest.TempPathFactory) -> dict:
    root = tmp_path_factory.mktemp("distill")
    return yaml.safe_load(distill_config(root, max_steps=5).read_text())


@pytest.mark.filterwarnings("ignore:A test tried to use socket.socket")
@pytest.mark.parametrize("candidate", [distill.Candidate("kd", 0.5, 2.0), distill.Candidate("mse", None, None),
                                       distill.Candidate("margin_mse", None, None)], ids=lambda c: c.name)
def test_each_objective_runs_on_cpu(cfg: dict, tmp_path: Path, monkeypatch, candidate):
    monkeypatch.setenv("HF_HUB_OFFLINE", "1")
    with pytest.raises(SocketBlockedError):
        socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    result = distill.fit_candidate(Path(cfg["model"]["model_dir"]), with_teacher_columns(training_rows()), cfg,
                                   tmp_path, candidate, device=CPU, manifest={"artifact_id": "student-tiny"})
    assert result.steps == 5 and len(result.losses) == 5
    assert all(math.isfinite(v) for v in result.losses)
