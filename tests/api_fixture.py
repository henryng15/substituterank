"""E07 story 1 fixture: the repo's serving.yaml pointed at an s1 workspace, a TestClient and a pipeline spy.

The TestClient talks to the app in memory (no port), so the default selection keeps sockets blocked.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from fastapi.testclient import TestClient

from api.app import create_app
from tests.conftest import REPO_ROOT

SERVING = yaml.safe_load((REPO_ROOT / "configs" / "serving.yaml").read_text())
QUERY = "usb c cable 100w"
CT15_DEGRADED = {"teacher_timeout", "no_rerank", "lexical_only", "dense_only", "query_unparsed"}
TITLES = ["Braided USB-C Cable", "USB-C Wall Charger", "Phone Case", "Lightning Cable"]


def serving_config(retrieval_cfg: Path, tmp: Path, **changes: Any) -> Path:
    """The repo serving.yaml (bounds unchanged) over `retrieval_cfg`; RRF unless `system` is given."""
    tmp.mkdir(parents=True, exist_ok=True)
    path = tmp / "serving.yaml"
    path.write_text(yaml.safe_dump({**SERVING, "pipeline_config": str(retrieval_cfg), "system": "RRF", **changes}))
    return path


def client(retrieval_cfg: Path, tmp: Path, **changes: Any) -> TestClient:
    return TestClient(create_app(serving_config(retrieval_cfg, tmp, **changes)))


def spy_on(api: TestClient, monkeypatch) -> list:
    """Record every `SearchPipeline.search` request the app makes."""
    pipeline = api.app.state.pipeline
    calls: list = []
    real = pipeline.search

    def search(request):
        calls.append(request)
        return real(request)

    monkeypatch.setattr(pipeline, "search", search)
    return calls


def ids(response) -> list[str]:
    return [r["product_id"] for r in response.json()["results"]]


def assert_envelope(response, status: int, code: str | None = None) -> dict:
    """CT-15: exactly `{"error": {code, message, request_id}}`, non-empty strings, no trace or product text."""
    assert response.status_code == status, response.text
    body = response.json()
    assert list(body) == ["error"]
    error = body["error"]
    assert set(error) == {"code", "message", "request_id"}
    assert all(isinstance(v, str) and v for v in error.values())
    assert "Traceback" not in response.text and not any(t in response.text for t in TITLES)
    if code is not None:
        assert error["code"] == code
    return error
