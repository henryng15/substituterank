"""E01-REQ-66: readers stop on an unknown schema version."""

import json

import pytest

from substituterank.data_processing.raw_loader import verify_raw
from substituterank.data_processing.split import ManifestError, read_split_manifest

pytestmark = pytest.mark.unit


def test_unknown_schema_version_stops(tmp_path):
    (tmp_path / "MANIFEST.json").write_text(json.dumps({"schema_version": 99, "files": []}))
    with pytest.raises(ManifestError, match="unknown schema_version 99"):
        read_split_manifest(tmp_path / "MANIFEST.json")
    with pytest.raises(ValueError, match="unknown schema_version 99"):
        verify_raw(tmp_path)
