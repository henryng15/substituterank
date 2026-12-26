"""E07-REQ-52 … REQ-54 (INV-24): reproducible training instructions, every gated step marked for the owner."""

from __future__ import annotations

import json
import re
import shlex
import subprocess
from pathlib import Path

import pytest

from tests import report_fixture as rf

pytestmark = pytest.mark.gate
APPROVAL = "Needs the owner's approval"


def _instructions(tmp_path: Path) -> tuple[Path, str]:
    repo = rf.mini(tmp_path)
    rf.build(repo)
    return repo, (repo / "docs/reports/training-instructions.md").read_text()


def test_every_trained_artifact_has_instructions(tmp_path: Path):
    repo, text = _instructions(tmp_path)
    for path in sorted((repo / "models").glob("*/MANIFEST.json")):
        m = json.loads(path.read_text())
        part = text.split(f"## {m['artifact_id']} ({m['role']})\n", 1)[1].split("\n## ", 1)[0]
        run_json = next((repo / "experiments").glob(f"**/{m['run_id']}/run.json"))
        rec = json.loads(run_json.read_text())
        assert f"```bash\nuv run {shlex.join(rec['command'])}\n```" in part
        assert f"- Config: `{rec['config_file']}` (config_sha256 `{rec['config_sha256']}`)" in part
        assert f"- Seed: {rec['seed']}" in part
        assert f"- Split manifest: `{rec['split_manifest_sha256']}`" in part
        assert f"- Hardware: {rec['hardware']['cpu_model']}" in part
        assert f"- Run record: `{run_json.relative_to(repo).as_posix()}`" in part
    teacher = text.split("## teacher-fx-deberta (teacher)\n", 1)[1]
    assert "substituterank.compute.runpod" in teacher  # the pod rental that trained it


def test_gated_steps_carry_owner_approval_note(tmp_path: Path, monkeypatch):
    def no_process(*_a, **_k):
        raise AssertionError("the report build starts no process")

    monkeypatch.setattr(subprocess, "Popen", no_process)  # sockets are blocked for every test (pytest-socket)
    _, text = _instructions(tmp_path)
    blocks = [m.start() for m in re.finditer(r"^```bash$", text, re.MULTILINE)]
    assert len(blocks) == 4  # three training runs and one pod rental
    for start in blocks:
        before = text[:start].rstrip("\n").splitlines()[-1]
        assert before == APPROVAL
