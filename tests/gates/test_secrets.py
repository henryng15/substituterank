"""E07-REQ-53: the RunPod credential is named only as RUNPOD_API_KEY in the git-ignored .env, never given a value."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests import report_fixture as rf
from tests.report_fixture import REPO_ROOT

pytestmark = pytest.mark.gate
# An assignment with a value; `$RUNPOD_API_KEY` references and the story tickets' fake rp_test_/rp_fixture_ keys pass.
ASSIGNED = re.compile(r"RUNPOD_API_KEY\s*[=:]\s*(?![\s`'\"]|\$|rp_(?:test|fixture)_)\S")


def test_no_runpod_key_in_docs_or_records(tmp_path: Path):
    files = sorted((REPO_ROOT / "docs").rglob("*.md")) + sorted((REPO_ROOT / "experiments").glob("**/run.json"))
    hits = [f"{p}:{i}" for p in files for i, ln in enumerate(p.read_text().splitlines(), 1) if ASSIGNED.search(ln)]
    assert hits == []
    assert ".env" in (REPO_ROOT / ".gitignore").read_text().splitlines()
    repo = rf.mini(tmp_path)
    rf.build(repo)
    text = (repo / "docs/reports/training-instructions.md").read_text()
    assert "`RUNPOD_API_KEY`" in text and "`.env`" in text and not ASSIGNED.search(text)
    assert ASSIGNED.search("RUNPOD_API_KEY=rpa_REALVALUE") and ASSIGNED.search("RUNPOD_API_KEY: abc123")
