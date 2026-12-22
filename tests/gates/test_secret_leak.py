"""E03-REQ-32: the RunPod key text never appears in a run record, log, config or document."""

from __future__ import annotations

from pathlib import Path

import pytest

from substituterank.common.run_record import RunContext
from substituterank.compute.guard import GuardError, check_no_secret, find_secret

pytestmark = pytest.mark.gate
KEY = "rp_test_FAKE0000"


def test_runpod_key_never_written(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("RUNPOD_API_KEY", KEY)
    ctx = RunContext.start(experiments_root=tmp_path / "experiments", capability="compute", name="smoke", seed=13,
                           config={"note": f"header Bearer {KEY}"}, config_file=None, tracker="none", repo=tmp_path)
    ctx.log(f"calling api with {KEY}")
    run_dir = ctx.finish(outcome="success")
    assert {p.name for p in run_dir.iterdir()} >= {"run.json", "log.txt", "config.resolved.yaml"}
    check_no_secret([run_dir], KEY)
    doc = tmp_path / "docs" / "notes.md"
    doc.parent.mkdir()
    doc.write_text(f"pasted key: {KEY}\n")
    with pytest.raises(GuardError, match="notes.md"):
        check_no_secret([run_dir, tmp_path / "docs"], KEY)
    assert find_secret([tmp_path], KEY) == [doc]
