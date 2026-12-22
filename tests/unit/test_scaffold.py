"""Story 1.1 scaffold checks: E01-REQ-01 … E01-REQ-08."""

from __future__ import annotations

import socket
import subprocess
import tomllib
from pathlib import Path

import pytest
import pytest_socket

from tests.conftest import FIXTURE_DIR, REPO_ROOT

pytestmark = pytest.mark.unit

SPINE_MARKERS = {
    "unit", "data", "fixture", "smoke", "integration", "api", "gate",
    "needs_data", "slow", "gpu", "bench",
}


def _pytest_options() -> dict:
    return tomllib.loads((REPO_ROOT / "pyproject.toml").read_text())["tool"]["pytest"]["ini_options"]


def test_package_imports_from_src_layout():
    import substituterank

    assert Path(substituterank.__file__).resolve().is_relative_to(REPO_ROOT / "src" / "substituterank")
    lock = (REPO_ROOT / "uv.lock").read_text()
    assert 'name = "substituterank"' in lock


def test_markers_registered():
    options = _pytest_options()
    names = {m.split(":", 1)[0].strip() for m in options["markers"]}
    assert names == SPINE_MARKERS
    assert "--strict-markers" in options["addopts"].split()


def test_unregistered_marker_fails(pytester: pytest.Pytester):
    options = _pytest_options()
    marker_lines = "\n".join(f'    "{m}",' for m in options["markers"])
    pytester.makepyprojecttoml(
        "[tool.pytest.ini_options]\n"
        'addopts = "--strict-markers"\n'
        f"markers = [\n{marker_lines}\n]\n"
    )
    pytester.makepyfile(
        "import pytest\n\n@pytest.mark.foo\ndef test_x():\n    pass\n"
    )
    result = pytester.runpytest()
    assert result.ret != 0
    result.stdout.fnmatch_lines(["*'foo' not found in `markers` configuration option*"])


def test_default_selection_blocks_network():
    with pytest.raises(pytest_socket.SocketBlockedError):
        socket.create_connection(("1.1.1.1", 53), timeout=1)


def test_data_root_is_fixture_dir(data_root: Path):
    assert data_root == FIXTURE_DIR
    assert data_root == REPO_ROOT / "tests" / "fixtures" / "esci_tiny"


def _ignored(path: str) -> bool:
    result = subprocess.run(
        ["git", "check-ignore", "-q", "--no-index", path], cwd=REPO_ROOT, check=False
    )
    return result.returncode == 0


@pytest.mark.parametrize(
    "path",
    [
        "data/raw/x.parquet",
        "data/processed/examples.parquet",
        ".env",
        "mlruns/0/meta.yaml",
        "models/m.bin",
        "checkpoints/c.pt",
        "indexes/i.faiss",
    ],
)
def test_gitignore_blocks_artifacts(path: str):
    assert _ignored(path), path


@pytest.mark.parametrize(
    "path",
    [
        "data/challenge_sets/v1/items.jsonl",
        "tests/fixtures/esci_tiny/examples.csv",
        "tests/fixtures/esci_tiny/products.csv",
    ],
)
def test_gitignore_keeps_hand_made_data(path: str):
    assert not _ignored(path), path


def test_no_tensorserve_dependency():
    for name in ("pyproject.toml", "uv.lock"):
        assert "tensorserve" not in (REPO_ROOT / name).read_text().lower(), name
