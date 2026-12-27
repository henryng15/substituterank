"""E07-REQ-75: every relative link in README.md and docs/** resolves. Links that leave the repository point into the
planning workspace and are not checked here (a clean clone has no workspace). docs/archive/ keeps archived plans as
they were written and is not checked (its four workspace links predate the move; owner question in E07 story 3).
A missing target that git ignores (run outputs under experiments/, models/, data/) is not broken: a clean clone has
no artifacts by design."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from tests.conftest import REPO_ROOT

pytestmark = pytest.mark.gate

LINK = re.compile(r"\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*:", re.IGNORECASE)


def broken_links(root: Path) -> list[str]:
    docs = root / "docs"
    files = [root / "README.md", *(p for p in sorted(docs.rglob("*.md")) if "archive" not in p.relative_to(docs).parts)]
    out = []
    for f in files:
        text = re.sub(r"`[^`\n]*`", "", re.sub(r"```.*?```", "", f.read_text(), flags=re.DOTALL))
        for target in LINK.findall(text):
            path = target.split("#", 1)[0]
            if not path or SCHEME.match(target):
                continue
            resolved = (f.parent / path).resolve()
            if resolved.is_relative_to(root.resolve()) and not resolved.exists():
                out.append((f"{f.relative_to(root)}: {target}", str(resolved.relative_to(root.resolve()))))
    ignored = set(subprocess.run(["git", "check-ignore", "--stdin"], cwd=root, capture_output=True, text=True,
                                 input="\n".join(rel for _, rel in out)).stdout.split()) if out else set()
    return [link for link, rel in out if rel not in ignored]


def test_relative_links_resolve(tmp_path: Path):
    assert broken_links(REPO_ROOT) == []
    (tmp_path / "docs").mkdir()
    (tmp_path / "README.md").write_text("[ok](docs/a.md) [web](https://example.com) [gone](docs/missing.md#x)\n")
    (tmp_path / "docs" / "a.md").write_text("[up](../README.md) `[code](nope.md)` [workspace](../../../X.md)\n")
    assert broken_links(tmp_path) == ["README.md: docs/missing.md#x"]
