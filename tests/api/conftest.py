"""API layer fixtures: one healthy app (B8 over `serving-mini`) per test module."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.api_fixture import client


@pytest.fixture(scope="module")
def api(serving_mini: Path, tmp_path_factory: pytest.TempPathFactory) -> TestClient:
    return client(serving_mini, tmp_path_factory.mktemp("serving"))
