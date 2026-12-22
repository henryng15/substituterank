"""E01-REQ-24 (real): the downloaded ESCI files still match their CT-01 hashes."""

from __future__ import annotations

import json

import pytest

from substituterank.data_processing.raw_loader import sha256_file

pytestmark = [pytest.mark.data, pytest.mark.needs_data]


def test_real_esci_hashes_match_manifest(real_raw_dir):
    manifest = json.loads((real_raw_dir / "MANIFEST.json").read_text())
    assert len(manifest["files"]) == 3
    for entry in manifest["files"]:
        assert sha256_file(real_raw_dir / entry["name"]) == entry["sha256"], entry["name"]
