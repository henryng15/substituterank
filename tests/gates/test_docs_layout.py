"""E07-REQ-51 (AD-18): only README.md and AGENTS.md sit at the repository root as documentation."""

from __future__ import annotations

from pathlib import Path

import pytest

from substituterank.evaluation.gates import root_docs
from tests.report_fixture import REPO_ROOT

pytestmark = pytest.mark.gate


def test_no_documentation_at_repo_root(tmp_path: Path):
    assert root_docs(REPO_ROOT) == []
    for p in REPO_ROOT.iterdir():
        if p.is_file():
            (tmp_path / p.name).write_text("")
    (tmp_path / "NOTES.md").write_text("# notes\n")
    assert root_docs(tmp_path) == ["NOTES.md"]
