"""E07 story 2: copy `tests/fixtures/reports/report-mini` into a temporary repo and build its report.

Every number in report-mini is a synthetic test input, never a reported result."""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from typing import Any

import yaml

from substituterank.evaluation import final_report as fr

REPO_ROOT = Path(__file__).resolve().parents[1]
MINI = REPO_ROOT / "tests" / "fixtures" / "reports" / "report-mini"
RESUME = REPO_ROOT / "tests" / "fixtures" / "reports" / "claims_check.md"
# One cited number: [value](run.json) ([raw](per-query file), ...)
CITE = re.compile(r"\[(-?[\d,]+(?:\.\d+)?)\]\(([^)\s]+)\) \(((?:\[raw\]\([^)\s]+\)(?:, )?)+)\)")
RAW = re.compile(r"\[raw\]\(([^)\s]+)\)")


def mini(tmp_path: Path) -> Path:
    return Path(shutil.copytree(MINI, tmp_path / "repo"))


def edit_spec(repo: Path, **changes: Any) -> None:
    path = repo / "report.yaml"
    spec = yaml.safe_load(path.read_text())
    spec.update(changes)
    path.write_text(yaml.safe_dump(spec, sort_keys=False, allow_unicode=True))


def edit_json(path: Path, fn) -> None:
    data = json.loads(path.read_text())
    fn(data)
    path.write_text(json.dumps(data, indent=2))


def build(repo: Path) -> dict[str, Any]:
    return fr.build(repo, repo / "report.yaml")


def run(repo: Path, capsys) -> tuple[int, str, str]:
    code = fr.main(["--repo", str(repo), "--spec", str(repo / "report.yaml")])
    out = capsys.readouterr()
    return code, out.out, out.err


def report(repo: Path) -> str:
    return (repo / "docs" / "reports" / "technical-report.md").read_text()


def section(text: str, heading: str) -> str:
    """The body of the `## heading` section."""
    return text.split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0]


def cites(text: str) -> list[tuple[str, str, list[str]]]:
    return [(m.group(1), m.group(2), RAW.findall(m.group(3))) for m in CITE.finditer(text)]


def add_run(repo: Path, run_id: str, *, like: str = "fx-final-eval", **changes: Any) -> Path:
    """A copy of run `like` renamed to `run_id` (its run.json, metrics.json and per_query files)."""
    src, dst = repo / "experiments" / like, repo / "experiments" / run_id
    shutil.copytree(src, dst)
    text = (dst / "metrics.json").read_text().replace(f"experiments/{like}/", f"experiments/{run_id}/")
    (dst / "metrics.json").write_text(text.replace(f'"{like}"', f'"{run_id}"'))
    edit_json(dst / "run.json", lambda r: r.update(run_id=run_id, **changes))
    return dst
