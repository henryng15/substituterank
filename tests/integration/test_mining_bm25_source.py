"""E03-REQ-48 and the experiment B workflow on esci_tiny: mine from B0, train on the set, refuse a vector index
and a config that breaks parity with experiment A."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from substituterank.retrieval import mine_negatives as mn
from substituterank.retrieval import train_biencoder as tb
from substituterank.retrieval.ablation import ParityError
from substituterank.retrieval.bm25 import BM25Index
from tests.expb_fixture import make_expb_workspace

pytestmark = [pytest.mark.integration, pytest.mark.fixture]


@pytest.fixture(scope="module")
def mined(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path, Path]:
    """(b2.yaml, expb.yaml, mining run folder) on one workspace; treat as read-only."""
    root = tmp_path_factory.mktemp("expb")
    a_path, b_path = make_expb_workspace(root)
    return a_path, b_path, mn.run(b_path, root / "experiments")


def test_experiment_b_mines_from_b0_index(mined):
    _, b_path, run = mined
    cfg = yaml.safe_load(b_path.read_text())
    index_dir = Path(cfg["indexes_dir"]) / cfg["negatives"]["index_id"]
    meta = json.loads((Path(cfg["negatives"]["dir"]) / "NEGATIVES.json").read_text())
    index = BM25Index.load(index_dir)
    assert index.manifest["index_kind"] == "bm25"
    assert (meta["index_id"], meta["source"], meta["round"]) == (index.manifest["index_id"], "bm25", 1)
    assert meta["index_id_map_sha256"] == index.manifest["id_map_sha256"]
    lines = [json.loads(x) for x in (Path(cfg["negatives"]["dir"]) / "negatives.jsonl").read_text().splitlines()]
    assert lines, "esci_tiny train queries 1 and 2 have BM25 candidates judged C or I"
    for line in lines:
        query = {"1": "usb-c cable 100w 2m braided", "2": "USB-C Cable 100W 2m Braided "}[line["query_id"]]
        top = [index.keys[r][1] for r, _ in index.search(query, cfg["negatives"]["top_k"])]
        assert all(n["product_id"] in top for n in line["negatives"])
    record = json.loads((run / "run.json").read_text())
    mn.check_mining_record(record)
    assert record["negative_set_sha256"] == meta["sha256"] and record["index_id"] == meta["index_id"]
    assert record["false_negative_margin"] in cfg["negatives"]["margin_grid"]
    assert record["splits_read"] == ["train", "validation"] and record["outcome"] == "success"
    assert meta["drop_counts"].get("suitable_judged", 0) >= 1


def test_vector_index_refused_for_bm25_source(mined, tmp_path: Path):
    _, b_path, _ = mined
    cfg = yaml.safe_load(b_path.read_text())
    cfg["negatives"]["index_id"] = "b1-bge-small-flatip"  # the workspace's B1 dense index
    bad = tmp_path / "vector.yaml"
    bad.write_text(yaml.safe_dump(cfg))
    with pytest.raises(mn.NegativeSourceError, match="index_kind"):
        mn.run(bad, tmp_path / "exp")
    assert not (tmp_path / "exp").exists()


def test_experiment_b_trains_on_the_mined_set(mined, tmp_path: Path):
    _, b_path, _ = mined
    run = tb.run(b_path, tmp_path / "exp")
    record = json.loads((run / "run.json").read_text())
    meta = json.loads((Path(yaml.safe_load(b_path.read_text())["negatives"]["dir"]) / "NEGATIVES.json").read_text())
    assert record["outcome"] == "success" and record["negative_source"] == "bm25"
    assert record["negative_set_sha256"] == meta["sha256"] and record["n_pairs_with_negatives"] >= 1
    tb.check_training_record(record)


def test_parity_break_refused_before_step_1(mined, tmp_path: Path):
    _, b_path, _ = mined
    cfg = yaml.safe_load(b_path.read_text())
    cfg["train"]["learning_rate"] = 0.5
    bad = tmp_path / "expb.yaml"
    bad.write_text(yaml.safe_dump(cfg))
    with pytest.raises(ParityError, match=r"train\.learning_rate"):
        tb.run(bad, tmp_path / "exp")
    assert not (tmp_path / "exp").exists()


def test_b_vs_a_report_from_stored_training_runs(mined, tmp_path: Path):
    from substituterank.retrieval import ablation

    a_path, b_path, _ = mined
    exp = tmp_path / "exp"
    a_run, b_run = tb.run(a_path, exp), tb.run(b_path, exp)
    assert ablation.main(["--config", str(b_path), "--a-run", str(a_run), "--b-run", str(b_run),
                          "--experiments", str(exp), "--tracker", "none"]) == 0
    report_run = max(exp.glob("*-eval-expb-vs-expa-validation-s13"))
    record = json.loads((report_run / "run.json").read_text())
    assert record["outcome"] in {"improved", "flat", "negative"}
    assert (record["a_train_run_id"], record["b_train_run_id"]) == (a_run.name, b_run.name)
    rep = json.loads((report_run / "metrics.json").read_text())["P-B/es"]
    assert rep["systems"] == ["exp-B", "exp-A"] and rep["n_queries"] == 2
    assert all(c["paired"] is True for c in rep["comparisons"])
    assert ablation.main(["--config", str(b_path), "--a-run", str(a_run), "--b-run", str(a_run),
                          "--experiments", str(exp)]) == 2
