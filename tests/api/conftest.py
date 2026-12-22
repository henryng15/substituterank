"""API layer fixtures: one healthy app (RRF over the s1 workspace) per test module."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.api_fixture import client


@pytest.fixture(scope="module")
def api(s1_workspace: Path, tmp_path_factory: pytest.TempPathFactory) -> TestClient:
    return client(s1_workspace, tmp_path_factory.mktemp("serving"))
