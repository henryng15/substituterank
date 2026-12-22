"""Challenge-set freeze (CT-16): E05-REQ-43 … REQ-47, REQ-49 (story 5.2) and REQ-61 … REQ-63, INV-11 (story 5.3)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from substituterank.constraints.challenge import ChallengeError, read_review, write_sheet
from substituterank.constraints.freeze import (
    check_all,
    check_freeze,
    check_pointer,
    freeze_version,
    publish_pointer,
)
from substituterank.data_processing.split import manifest_hash
from substituterank.evaluation.protocols import load_challenge_gold
from tests.challenge_fixture import GUIDELINES, fill_sheet, items, products, split_manifest
from tests.conftest import REPO_ROOT

pytestmark = pytest.mark.gate


def _freeze(root: Path, version: str = "v0", its: list[dict] | None = None, **kw) -> Path:
    return freeze_version(items() if its is None else its, version=version, guidelines=GUIDELINES,
                          root=root, **kw)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_slice_covers_every_type(tmp_path: Path):
    _freeze(tmp_path)
    no_compound = [it for it in items() if it["constraint_type"] != "compound"]
    with pytest.raises(ChallengeError, match="compound"):
        _freeze(tmp_path, "v1", no_compound)
    assert not (tmp_path / "v1").exists()


def test_unreviewed_item_blocks_freeze(tmp_path: Path):
    its = items()
    its[2]["review_status"] = "pending"
    its[4]["reviewers"] = []
    with pytest.raises(ChallengeError, match=r"ch-03.*ch-05|ch-05.*ch-03"):
        _freeze(tmp_path, its=its)
    assert not (tmp_path / "v0").exists()


def test_freeze_writes_manifest(tmp_path: Path):
    path = _freeze(tmp_path)
    m = json.loads(path.read_text())
    assert m["version"] == "v0" and m["n_items"] == 7
    assert m["sha256"] == _sha(path.parent / m["items_file"]) and len(m["sha256"]) == 64
    assert m["sha256"] == m["sha256"].lower()
    assert m["guidelines_sha256"] == _sha(GUIDELINES) == _sha(path.parent / m["guidelines_file"])
    assert m["frozen_at"].endswith("+00:00") and "T" in m["frozen_at"]
    gold, header = load_challenge_gold(path)  # the P-D and trainer reader accepts it
    assert len(gold) == 7 and header["challenge_version"] == "v0"
    assert all(it["version"] == "v0" for it in gold)


def test_one_byte_edit_fails(tmp_path: Path):
    path = _freeze(tmp_path)
    m = json.loads(path.read_text())
    v0_items, v0_manifest = (path.parent / m["items_file"]).read_bytes(), path.read_bytes()
    corrected = items()[:1]
    corrected[0]["candidates"][0]["gold_states"][0]["state"] = "unknown"
    _freeze(tmp_path, "v1", corrected, base=path)  # the S4 version, built on v0 (INV-11)
    assert (path.parent / m["items_file"]).read_bytes() == v0_items and path.read_bytes() == v0_manifest
    assert check_all(tmp_path) == ["v0", "v1"]
    items_file = path.parent / m["items_file"]
    data = bytearray(items_file.read_bytes())
    data[10] ^= 1
    items_file.write_bytes(bytes(data))
    with pytest.raises(ChallengeError, match=rf"v0.*{m['sha256']}.*{_sha(items_file)}"):
        check_freeze(path)


def test_correction_writes_new_version(tmp_path: Path):
    v0 = _freeze(tmp_path)
    before = {p.name: p.read_bytes() for p in v0.parent.iterdir()}
    fix = items()[2:3]
    fix[0]["candidates"][1]["gold_states"][0]["state"] = "violated"
    fix[0]["candidates"][1]["gold_eligible"] = False
    v1 = _freeze(tmp_path, "v1", fix, base=v0)
    m0, m1 = json.loads(v0.read_text()), json.loads(v1.read_text())
    assert m1["version"] == "v1" and m1["base_version"] == "v0" and m1["n_items"] == 7
    assert m1["sha256"] != m0["sha256"]
    assert {p.name: p.read_bytes() for p in v0.parent.iterdir()} == before
    gold, _ = load_challenge_gold(v1)
    assert next(it for it in gold if it["item_id"] == "ch-03")["candidates"][1]["gold_eligible"] is False
    with pytest.raises(ChallengeError, match="v0 already exists"):
        _freeze(tmp_path, "v0")


def test_split_pointer_matches_manifest(tmp_path: Path):
    manifest = split_manifest(tmp_path / "splits")
    before = json.loads(manifest.read_text())
    assert check_pointer(manifest) is None
    freeze = _freeze(tmp_path / "sets", split_manifest=manifest)
    after = json.loads(manifest.read_text())
    entry = after["splits"]["challenge"]
    assert entry["freeze_manifest"] == str(freeze) and entry["freeze_manifest_sha256"] == _sha(freeze)
    assert entry["version"] == "v0" and entry["frozen"] is True
    # the pointer never changes the partition hash that earlier run records cite
    assert after["split_manifest_sha256"] == before["split_manifest_sha256"] == manifest_hash(after)
    assert check_pointer(manifest) == freeze
    entry["freeze_manifest_sha256"] = "0" * 64
    manifest.write_text(json.dumps(after))
    with pytest.raises(ChallengeError, match="0{64}"):
        check_pointer(manifest)
    publish_pointer(manifest, freeze)
    assert check_pointer(manifest) == freeze


def test_s4_manifest_records_count_vs_target(tmp_path: Path):
    m = json.loads(_freeze(tmp_path, "v1", target=(500, 1000)).read_text())
    assert m["n_items"] == 7
    assert m["n_items_target"] == {"min": 500, "max": 1000, "met": False}


def _second_annotator(tmp_path: Path) -> list[dict]:
    """Annotator B on the ten fixture candidates: `1 1 1 1 1 0 0 0 0 1` (A is `1 1 1 1 1 1 0 0 0 0`)."""
    sheet = tmp_path / "second.csv"
    write_sheet(sheet, items(), products())
    fill_sheet(sheet, items(), flips={("ch-04", "K-NOWATT"): "violated", ("ch-07", "K-65"): "satisfied"})
    return read_review(sheet, items(), reviewer="annotator-b")


def test_kappa_recorded(tmp_path: Path):
    m = json.loads(_freeze(tmp_path, second=_second_annotator(tmp_path)).read_text())
    agreement = m["agreement"]
    assert agreement["kappa"] == 0.583333 and agreement["p_o"] == 0.8 and agreement["p_e"] == 0.52
    assert agreement["n_sample"] == 10 and agreement["field"] == "gold_eligible"


def test_kappa_null_with_reason(tmp_path: Path):
    agreement = json.loads(_freeze(tmp_path).read_text())["agreement"]
    assert agreement["kappa"] is None and "O-10" in agreement["reason"]


def test_tracked_versions_match_their_hashes():
    """E05-REQ-46 on the real tracked sets: every frozen version under data/challenge_sets/ matches its hashes."""
    root = REPO_ROOT / "data" / "challenge_sets"
    versions = check_all(root)
    assert versions == sorted(p.parent.name for p in root.glob("*/FREEZE.json"))
