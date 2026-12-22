"""E06-REQ-34: a seeded 6-step run stopped after step 3 resumes at step 4 and ends with the same weights."""

from __future__ import annotations

from pathlib import Path

import pytest
import torch
import yaml

from substituterank.training import distill
from tests.distill_fixture import distill_config, with_teacher_columns
from tests.teacher_fixture import training_rows

pytestmark = [pytest.mark.smoke, pytest.mark.fixture]

CPU = torch.device("cpu")
KD = distill.Candidate("kd", 0.5, 2.0)


def test_resume_from_checkpoint(tmp_path: Path, monkeypatch):
    cfg = yaml.safe_load(distill_config(tmp_path / "ws", batch_size=1, max_steps=6).read_text())
    cfg["checkpoint"]["every_steps"] = 3
    base, rows = Path(cfg["model"]["model_dir"]), with_teacher_columns(training_rows())

    def fit(out: Path) -> distill.FitResult:
        return distill.fit_candidate(base, rows, cfg, out, KD, device=CPU, manifest={"artifact_id": "s"})

    full = fit(tmp_path / "full")
    real, calls = distill.distill_step, []

    def killed(*args, **kwargs):
        calls.append(1)
        if len(calls) == 4:
            raise RuntimeError("pod lost after step 3")
        return real(*args, **kwargs)

    monkeypatch.setattr(distill, "distill_step", killed)
    with pytest.raises(RuntimeError, match="pod lost"):
        fit(tmp_path / "cut")
    monkeypatch.setattr(distill, "distill_step", real)
    resumed = fit(tmp_path / "cut")
    assert full.steps == 6 and resumed.resumed_from_step == 3 and resumed.steps == 6
    assert len(resumed.losses) == 6 and resumed.losses[3:] == full.losses[3:]  # step 4 is the first new step
    want, got = full.model.state_dict(), resumed.model.state_dict()
    assert want.keys() == got.keys() and all(torch.equal(want[k], got[k]) for k in want)
