"""E06-REQ-45 (INV-23): distillation code, configs and dependencies name no TensorServe package, path or model."""

from __future__ import annotations

import tomllib

import pytest

from substituterank.evaluation.gates import tensorserve_imports
from tests.conftest import REPO_ROOT

pytestmark = pytest.mark.unit

SRC = REPO_ROOT / "src" / "substituterank"
FILES = [SRC / "training" / "teacher_cache.py", SRC / "training" / "distill.py",
         SRC / "evaluation" / "distill_metrics.py", REPO_ROOT / "configs" / "distill.yaml",
         REPO_ROOT / "configs" / "distill_smoke.yaml", REPO_ROOT / "configs" / "jobs" / "teacher-cache.yaml",
         REPO_ROOT / "configs" / "jobs" / "student-ce.yaml"]


def test_no_tensorserve_dependency():
    project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text())
    deps = [*project["project"]["dependencies"], *sum(project["project"].get("optional-dependencies", {}).values(),
                                                       []), *sum(project.get("dependency-groups", {}).values(), [])]
    assert deps and not [d for d in deps if "tensorserve" in d.lower()]
    assert "tensorserve" not in (REPO_ROOT / "uv.lock").read_text().lower()
    assert tensorserve_imports([f for f in FILES if f.suffix == ".py"]) == []
    hits = [f.name for f in FILES if "tensorserve" in f.read_text().lower()]
    assert hits == [], f"TensorServe named in {hits}"
