"""INV-23: no path, git or package dependency on TensorServe, and no `tensorserve` import under src/, api/ or
frontend/ (E07 story 3; the E06 unit test covers the distillation files only)."""

from __future__ import annotations

import pytest

from substituterank.evaluation.gates import tensorserve_imports
from tests.conftest import REPO_ROOT

pytestmark = pytest.mark.gate


def test_no_tensorserve_dependency():
    for name in ("pyproject.toml", "uv.lock"):  # package names, [tool.uv.sources] paths and git URLs alike
        assert "tensorserve" not in (REPO_ROOT / name).read_text().lower(), name
    roots = [REPO_ROOT / d for d in ("src", "api", "frontend") if (REPO_ROOT / d).is_dir()]
    assert tensorserve_imports(roots) == []
    js = [p for p in (REPO_ROOT / "frontend").rglob("*") if p.is_file() and "node_modules" not in p.parts
          and "tensorserve" in p.read_text(errors="ignore").lower()] if (REPO_ROOT / "frontend").is_dir() else []
    assert js == []
