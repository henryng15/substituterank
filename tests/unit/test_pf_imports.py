"""E06-REQ-04 (AD-2): `benchmarks/` imports only `substituterank.inference`; the harness module it calls reaches
no retrieval, model, training, constraint or evaluation code itself, so every timed path is `SearchPipeline`."""

from __future__ import annotations

import ast

import pytest

from tests.conftest import REPO_ROOT
from tests.unit.test_api_imports import LAYERS, imports

pytestmark = pytest.mark.unit

HARNESS = REPO_ROOT / "src" / "substituterank" / "inference" / "latency.py"


def test_harness_imports_only_inference():
    ours = {m for m in imports(REPO_ROOT / "benchmarks") if m.startswith("substituterank")}
    assert ours and all(m.startswith("substituterank.inference") for m in ours), ours
    tree = ast.parse(HARNESS.read_text())
    reached = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    reached |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert not [m for m in reached if m.startswith("substituterank.") and m.split(".")[1] in LAYERS], reached
