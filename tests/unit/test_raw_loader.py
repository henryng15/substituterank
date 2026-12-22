"""E01-REQ-25: a raw file whose SHA-256 differs from CT-01 stops loading."""

from __future__ import annotations

from pathlib import Path

import pytest

from substituterank.data_processing.download import write_manifest
from substituterank.data_processing.raw_loader import RawHashMismatch, load_raw
from tests.conftest import PRODUCTS_FILE

pytestmark = pytest.mark.unit


def test_hash_mismatch_stops(tiny_raw: Path, tmp_path: Path):
    write_manifest(tiny_raw, approved_by="fixture", source_url="fixture://", source_revision="fixture")
    frames = load_raw(tiny_raw)
    assert len(frames["examples"]) == 17

    target = tiny_raw / PRODUCTS_FILE
    data = bytearray(target.read_bytes())
    data[len(data) // 2] ^= 0xFF
    target.write_bytes(bytes(data))
    with pytest.raises(RawHashMismatch, match=PRODUCTS_FILE):
        load_raw(tiny_raw)
    assert not (tmp_path / "processed").exists()
