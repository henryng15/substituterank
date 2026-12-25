"""Two runs with one capability, name and seed in the same second must not share a run folder."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.common import run_record
from substituterank.evaluation.run_baselines import latest_run

pytestmark = pytest.mark.unit

TAKEN, NEXT = "20261225-000000-eval-x-s13", "20261225-000001-eval-x-s13"


@pytest.fixture
def clock(monkeypatch):
    """The second only changes on the third ask, so the second run collides once."""
    ids = iter([TAKEN, TAKEN, NEXT])
    monkeypatch.setattr(run_record, "make_run_id", lambda *a, **k: next(ids))


def _start(root: Path) -> run_record.RunContext:
    return run_record.RunContext.start(experiments_root=root, capability="eval", name="x", seed=13, config={},
                                       config_file=None, command=["x"])


def test_same_second_runs_keep_their_own_folders(tmp_path: Path, clock):
    first, second = _start(tmp_path), _start(tmp_path)   # both started before either wrote a record
    for ctx, value in ((first, 1), (second, 2)):
        ctx.finish(outcome="success", metrics={"value": value})
    assert [first.record["run_id"], second.record["run_id"]] == [TAKEN, NEXT]
    for ctx, value in ((first, 1), (second, 2)):
        assert ctx.run_dir.name == ctx.record["run_id"]
        assert json.loads((ctx.run_dir / "metrics.json").read_text()) == {"value": value}


def test_resume_leaves_no_reserved_folder(tmp_path: Path, clock):
    old = tmp_path / "20261201-000000-eval-x-s13"
    old.mkdir()
    ctx = _start(tmp_path)
    ctx.resume(old)
    assert ctx.run_dir == old and ctx.record["run_id"] == old.name
    assert list(tmp_path.iterdir()) == [old]


def test_latest_run_skips_a_folder_without_a_record(tmp_path: Path):
    done, dead = tmp_path / "20261225-000000-eval-x-s13", tmp_path / "20261225-000001-eval-x-s13"
    done.mkdir()
    (done / "run.json").write_text("{}")
    dead.mkdir()
    assert latest_run(tmp_path, "eval-x-s13") == done
