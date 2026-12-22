"""E03-REQ-51, REQ-54 … REQ-57 on esci_tiny: experiment C mines the previous round's fine-tuned index with
verified constraint states, refuses without E05's artifacts, and runs capped, validation-measured rounds."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

from substituterank.retrieval import mine_negatives as mn
from substituterank.retrieval import mining_rounds as mr
from substituterank.retrieval import train_biencoder as tb
from substituterank.retrieval.manifests import read_manifest
from tests.expc_fixture import fake_run, make_expc_workspace

pytestmark = [pytest.mark.integration, pytest.mark.fixture]


@pytest.fixture(scope="module")
def workspace(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path, Path]:
    """(b2.yaml, expc.yaml, experiment A training run) on one workspace; treat as read-only."""
    root = tmp_path_factory.mktemp("expc")
    a_path, c_path = make_expc_workspace(root)
    a_run = tb.run(a_path, root / "experiments")
    cfg = yaml.safe_load(c_path.read_text())
    cfg["negatives"]["previous_run"] = str(a_run)
    c_path.write_text(yaml.safe_dump(cfg))
    return a_path, c_path, a_run


def _edit(c_path: Path, tmp: Path, **negatives) -> Path:
    cfg = yaml.safe_load(c_path.read_text())
    for key, value in negatives.items():
        if isinstance(value, dict):
            cfg["negatives"][key] = {**cfg["negatives"][key], **value}
        else:
            cfg["negatives"][key] = value
    cfg["negatives"]["dir"] = str(tmp / "negatives" / "expc-dense-r1")
    tmp.mkdir(parents=True, exist_ok=True)
    out = tmp / "expc.yaml"
    out.write_text(yaml.safe_dump(cfg))
    return out


def test_experiment_c_mines_previous_round_index(workspace, tmp_path: Path):
    _, c_path, a_run = workspace
    path = _edit(c_path, tmp_path)
    run = mn.run(path, tmp_path / "exp")
    cfg = yaml.safe_load(path.read_text())
    a_record = json.loads((a_run / "run.json").read_text())
    meta = json.loads((Path(cfg["negatives"]["dir"]) / "NEGATIVES.json").read_text())
    index = read_manifest(Path(cfg["indexes_dir"]) / a_record["index_id"])
    assert (meta["source"], meta["index_id"], meta["previous_run_id"]) == ("dense", a_record["index_id"], a_run.name)
    assert meta["index_id_map_sha256"] == index["id_map_sha256"] and index["index_kind"] == "vector"
    assert meta["constraints"]["schema_version"] and meta["n_queries_with_states"] >= 1  # train queries parse
    record = json.loads((run / "run.json").read_text())
    mn.check_mining_record(record)
    assert run.name.endswith("-retrieval-expc-mine-dense-r1-s13") and record["index_id"] == a_record["index_id"]
    # A BM25 index named for experiment C is refused before anything is written.
    bm25_run = fake_run(tmp_path, "bm25-run", index_id=cfg["bm25"]["index_id"])
    with pytest.raises(mn.NegativeSourceError, match="index_kind"):
        mn.run(_edit(c_path, tmp_path / "b", previous_run=str(bm25_run)), tmp_path / "b" / "exp")
    with pytest.raises(mn.NegativeSourceError, match="previous_run"):
        mn.run(_edit(c_path, tmp_path / "c", previous_run=None), tmp_path / "c" / "exp")
    assert not (tmp_path / "b" / "exp").exists() and not (tmp_path / "c" / "exp").exists()


@pytest.mark.parametrize("missing", ["evaluator", "attribute_store", "schema"])
def test_experiment_c_refuses_without_e05_artifacts(workspace, tmp_path: Path, monkeypatch, missing: str):
    _, c_path, _ = workspace
    changes = {}
    if missing == "evaluator":
        monkeypatch.setitem(sys.modules, "substituterank.constraints.evaluator", None)
        expect = "CT-08"
    elif missing == "attribute_store":
        changes = {"constraints": {"attribute_store": str(tmp_path / "absent.parquet")}}
        expect = "CT-07"
    else:
        changes = {"constraints": {"schema": str(tmp_path / "absent.yaml")}}
        expect = "CT-06"
    path = _edit(c_path, tmp_path, **changes)
    with pytest.raises(mn.NegativeSourceError, match=expect):
        mn.run(path, tmp_path / "exp")
    assert not (tmp_path / "negatives").exists() and not (tmp_path / "exp").exists()


def test_rounds_command_on_workspace(workspace, tmp_path: Path):
    _, c_path, a_run = workspace
    cfg = yaml.safe_load(c_path.read_text())
    cfg["negatives"].update(max_rounds=2, dir=str(tmp_path / "neg" / "expc-dense-r1"))
    path = tmp_path / "expc.yaml"
    path.write_text(yaml.safe_dump(cfg))
    exp = tmp_path / "exp"
    assert mr.main(["--config", str(path), "--experiments", str(exp), "--tracker", "none"]) == 0
    rounds_run = max(exp.glob("*-retrieval-expc-rounds-s13"))
    record = json.loads((rounds_run / "run.json").read_text())
    assert record["outcome"] == "success" and 1 <= len(record["rounds"]) <= 2
    first = record["rounds"][0]
    assert first["previous_run"] == str(a_run) and set(first["validation"]) == {"recall@100", "ndcg@10"}
    trained = json.loads((Path(first["train_run"]) / "run.json").read_text())
    assert trained["negative_source"] == "dense" and trained["index_id"] == "b3-expc-r1-flatip"
    assert first["validation"]["recall@100"] == pytest.approx(max(trained["validation_metrics"].values()))
    if len(record["rounds"]) == 2:  # round 2 mined round 1's index
        mined = json.loads((tmp_path / "neg" / "expc-dense-r2" / "NEGATIVES.json").read_text())
        assert mined["index_id"] == "b3-expc-r1-flatip" and mined["previous_run_id"] == Path(first["train_run"]).name
    assert record["selected_round"] in {r["round"] for r in record["rounds"]}
    assert "validation" in record["selection_reason"]
