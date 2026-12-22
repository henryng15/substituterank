"""E01-REQ-23, E01-REQ-24: approval-gated ESCI download and the CT-01 manifest."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path

import pytest

from substituterank.data_processing import download
from tests.conftest import EXAMPLES_FILE, PRODUCTS_FILE, SOURCES_FILE, write_tiny_raw

pytestmark = pytest.mark.unit


def _config(tmp_path: Path) -> Path:
    cfg = tmp_path / "data.yaml"
    cfg.write_text(
        "seed: 13\n"
        f"raw_dir: {tmp_path / 'raw'}\n"
        "esci:\n"
        "  source_url: https://github.com/amazon-science/esci-data\n"
        "  source_revision: fixture\n"
        "  license: Apache-2.0\n"
    )
    return cfg


def test_download_refuses_without_approval(tmp_path: Path, capsys):
    calls = []
    with pytest.raises(SystemExit) as exc:
        download.main(["--config", str(_config(tmp_path))], transport=lambda *a: calls.append(a))
    assert exc.value.code != 0
    assert "owner approval required" in capsys.readouterr().err
    assert calls == []
    assert not (tmp_path / "raw").exists()


def test_manifest_written_after_download(tmp_path: Path):
    served = write_tiny_raw(tmp_path / "served")

    def fake_transport(url: str, dest: Path) -> None:
        shutil.copyfile(served / url.rsplit("/", 1)[-1], dest)

    download.main(
        ["--config", str(_config(tmp_path)), "--approved-by", "owner 2026-12-21"],
        transport=fake_transport,
    )
    manifest = json.loads((tmp_path / "raw" / "MANIFEST.json").read_text())
    assert manifest["schema_version"] == 1
    assert manifest["dataset"] == "esci"
    assert manifest["license"] == "Apache-2.0"
    assert manifest["approved_by"] == "owner 2026-12-21"
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", manifest["downloaded_at"])
    rows = {EXAMPLES_FILE: 17, PRODUCTS_FILE: 8, SOURCES_FILE: 7}
    assert [f["name"] for f in manifest["files"]] == list(rows)
    for entry in manifest["files"]:
        data = (served / entry["name"]).read_bytes()
        assert re.fullmatch(r"[0-9a-f]{64}", entry["sha256"])
        assert entry["sha256"] == hashlib.sha256(data).hexdigest()
        assert entry["bytes"] == len(data)
        assert entry["rows"] == rows[entry["name"]]
