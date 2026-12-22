"""E02-REQ-62 (INV-23): evaluation, retrieval and inference never import TensorServe."""

from __future__ import annotations

from pathlib import Path

import pytest

from substituterank.evaluation.gates import BOUNDARY_PACKAGES, tensorserve_imports
from tests.conftest import REPO_ROOT

pytestmark = pytest.mark.unit


def test_no_tensorserve_imports(tmp_path: Path):
    roots = [REPO_ROOT / "src" / "substituterank" / p for p in BOUNDARY_PACKAGES]
    assert tensorserve_imports([r for r in roots if r.exists()]) == []
    planted = tmp_path / "planted.py"
    planted.write_text("import os\nfrom tensorserve.runtime import Engine\nimport TensorServe_client\n")
    assert len(tensorserve_imports([tmp_path])) == 2
