"""E07-REQ-72, REQ-73, REQ-77 (INV-24): the README quick-start resolves, the quick-start check names a missing
artifact with its build command, and the README states the deployment gate. The clean-machine run is the owner's."""

from __future__ import annotations

import re
import shlex
import shutil
from pathlib import Path
from urllib.parse import urlsplit

import pytest
import yaml

from substituterank.evaluation import demo_gate
from tests.api_fixture import serving_config
from tests.conftest import REPO_ROOT

pytestmark = pytest.mark.gate

README = (REPO_ROOT / "README.md").read_text()
PROGRAMS = {"uv", "curl"}
ARTIFACT_ROOTS = {"data", "indexes", "models", "experiments", "checkpoints"}
OUTPUT_FLAGS = {"--out", "--output", "-o", ">"}
DEPLOY = re.compile(r"\b(deploy\w*|docker|kubectl|flyctl|heroku|ngrok|git push|gh)\b|0\.0\.0\.0", re.IGNORECASE)


def quickstart() -> str:
    return README.split("## Quick start\n", 1)[1].split("\n## ", 1)[0]


def commands(section: str) -> list[list[str]]:
    blocks = re.findall(r"```bash\n(.*?)```", section, re.DOTALL)
    lines = [ln.strip() for b in blocks for ln in b.replace("\\\n", " ").splitlines()]
    return [shlex.split(ln, comments=True) for ln in lines if ln and not ln.startswith("#")]


def unresolved(cmds: list[list[str]], root: Path) -> list[str]:
    """Entry points, modules and repository paths that neither exist nor come from an earlier command."""
    problems, produced = [], set()
    tops = {p.name for p in root.iterdir()} | ARTIFACT_ROOTS
    for argv in cmds:
        if argv[0] not in PROGRAMS:
            problems.append(f"unknown entry point {argv[0]}")
        if "-m" in argv:
            module = argv[argv.index("-m") + 1].replace(".", "/")
            if not any((root / base / f"{module}.py").is_file() for base in ("", "src")):
                problems.append(f"module {argv[argv.index('-m') + 1]} not found")
        for i, tok in enumerate(argv):
            if i and argv[i - 1] in OUTPUT_FLAGS:
                produced.add(tok)
            elif tok.split("/")[0] in tops and "/" in tok and tok not in produced and not (root / tok).exists():
                problems.append(f"path {tok} does not exist")
            if tok.startswith("http") and urlsplit(tok).hostname != "127.0.0.1":
                problems.append(f"host of {tok} is not 127.0.0.1")
            if i and argv[i - 1] == "--host" and tok != "127.0.0.1":
                problems.append(f"--host {tok} is not 127.0.0.1")
    return problems


def test_quickstart_commands_resolve():
    cmds = commands(quickstart())
    assert [c[:2] for c in cmds][:1] == [["uv", "sync"]] and any("api.app" in c for c in cmds)
    assert unresolved(cmds, REPO_ROOT) == []
    assert any(t.startswith("http://127.0.0.1") and t.endswith("/search") for c in cmds for t in c)
    bad = [["uv", "run", "python", "-m", "api.nope", "--config", "configs/nope.yaml", "--host", "0.0.0.0"],
           ["curl", "https://example.com/search"]]
    assert len(unresolved(bad, REPO_ROOT)) == 4


def test_missing_artifact_named_with_build_command(serving_mini: Path, tmp_path: Path, capsys):
    cfg = yaml.safe_load(serving_mini.read_text())
    pipeline = tmp_path / "pipeline.yaml"
    pipeline.write_text(yaml.safe_dump(cfg))
    serving = serving_config(pipeline, tmp_path)
    assert demo_gate.main(["check", "--serving", str(serving)]) == 0       # every artifact present
    capsys.readouterr()
    shutil.copytree(cfg["indexes_dir"], tmp_path / "indexes")
    (tmp_path / "indexes").rename(tmp_path / "indexes.moved")
    pipeline.write_text(yaml.safe_dump({**cfg, "indexes_dir": str(tmp_path / "indexes")}))
    assert demo_gate.main(["check", "--serving", str(serving)]) != 0
    err = capsys.readouterr().err
    assert (f"missing frozen artifact {tmp_path / 'indexes' / 'fx-bm25' / 'MANIFEST.json'}; build it with: "
            f"uv run python -m substituterank.evaluation.run_baselines build-b0 --config {pipeline}") in err
    assert f"{tmp_path / 'indexes' / 'fx-flat-ip' / 'MANIFEST.json'}; build it with: " in err


def test_readme_states_deployment_gate():
    assert "Public deployment needs separate authorization from the owner." in README
    assert [m.group(0) for m in DEPLOY.finditer(" ".join(" ".join(c) for c in commands(quickstart())))] == []
