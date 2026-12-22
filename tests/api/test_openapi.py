"""E07-REQ-25: the published `/search` and `/health` shapes equal the committed CT-15 snapshot.

A field change fails here until the snapshot and CT-15 change together. Regenerate deliberately with
`UPDATE_CT15_SNAPSHOT=1 uv run pytest tests/api/test_openapi.py`.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

pytestmark = [pytest.mark.api, pytest.mark.fixture]

SNAPSHOT = Path(__file__).parent / "snapshots" / "openapi-ct15.json"


def test_openapi_matches_ct15_snapshot(api):
    spec = api.get("/openapi.json").json()
    published = {"paths": {p: spec["paths"][p] for p in ("/search", "/health")}, "components": spec["components"]}
    if os.environ.get("UPDATE_CT15_SNAPSHOT") == "1":
        SNAPSHOT.write_text(json.dumps(published, indent=2, sort_keys=True) + "\n")
    assert published == json.loads(SNAPSHOT.read_text())
