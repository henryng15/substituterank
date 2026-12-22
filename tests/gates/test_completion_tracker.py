"""E07-REQ-74 (OKR-11): at S6 closure each of the 12 completion-tracker items is "done" with a link to an existing
evidence file or a "gap" with its reason. The closure adds the `Status` and `Evidence or gap reason` columns to
IDEAL_EXPECTATIONS.md §8; until then the real-file half skips (closing the tracker is the owner's step)."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.conftest import REPO_ROOT

pytestmark = pytest.mark.gate

TRACKER = REPO_ROOT / "docs" / "plans" / "IDEAL_EXPECTATIONS.md"
STATUS, EVIDENCE = "Status", "Evidence or gap reason"


def table(text: str) -> tuple[list[str], list[list[str]]]:
    body = text.split("## 8. Completion tracker", 1)[1].split("\n## ", 1)[0]
    cells = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in body.splitlines() if ln.startswith("|")]
    return cells[0], [r for r in cells[2:] if r and r[0].isdigit()]


def tracker_problems(text: str, base: Path) -> list[str]:
    header, rows = table(text)
    s, e = header.index(STATUS), header.index(EVIDENCE)
    problems = [] if len(rows) == 12 else [f"{len(rows)} items, not 12"]
    for r in rows:
        status, evidence = r[s].lower(), r[e]
        links = re.findall(r"\]\(([^)#\s]+)", evidence)
        if status == "done" and links and all((base / link).is_file() for link in links):
            continue
        if status == "gap" and evidence:
            continue
        problems.append(f"item {r[0]}: status {r[s] or 'missing'}, evidence or gap reason {evidence or 'missing'}")
    return problems


def closed(text: str, tmp: Path, blank: int) -> str:
    """The real §8 table closed: every item done (linked evidence), item 12 a gap, item `blank` empty."""
    header, rows = table(text)
    (tmp / "evidence.md").write_text("# evidence\n")
    lines = ["## 8. Completion tracker", "", "| " + " | ".join([*header, STATUS, EVIDENCE]) + " |",
             "|" + " --- |" * (len(header) + 2)]
    for r in rows:
        extra = (["", ""] if r[0] == str(blank) else ["gap", "not measured in time"] if r[0] == "12"
                 else ["done", "[run](evidence.md)"])
        lines.append("| " + " | ".join([*r, *extra]) + " |")
    return "\n".join(lines) + "\n"


def test_tracker_items_done_or_gap(tmp_path: Path):
    text = TRACKER.read_text()
    assert len(table(text)[1]) == 12
    assert tracker_problems(closed(text, tmp_path, blank=0), tmp_path) == []
    assert tracker_problems(closed(text, tmp_path, blank=9), tmp_path) == [
        "item 9: status missing, evidence or gap reason missing"]
    if STATUS not in table(text)[0]:
        pytest.skip("completion tracker not closed yet: S6 closure adds its Status and evidence columns (owner)")
    assert tracker_problems(text, TRACKER.parent) == []
