"""E02-REQ-88 … REQ-90, REQ-93, REQ-94: B-A0 smoke runs on esci_tiny with a tiny random-init cross-encoder."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from substituterank.common.config import load_config
from substituterank.evaluation import b_a0
from substituterank.evaluation.gates import check_run_record
from substituterank.retrieval.manifests import read_manifest, sha256_file
from tests.ba0_fixture import ba0_config

pytestmark = pytest.mark.smoke


@pytest.fixture(scope="module")
def ba0_run(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    root = tmp_path_factory.mktemp("ba0")
    cfg = ba0_config(root)
    return cfg, b_a0.train(cfg, root / "experiments", device="cpu")


def _record(run: Path) -> dict:
    return json.loads((run / "run.json").read_text())


def _pairs(cfg_path: Path, split: str):
    cfg = load_config(cfg_path)
    return b_a0.load_pairs(cfg, split, Path(load_config(cfg["evaluation_config"])["frozen_ledger"]))


def test_ba0_reads_reduced_us_train_only(ba0_run):
    cfg, run = ba0_run
    rows, data = _pairs(cfg, "train")
    validation = set(_pairs(cfg, "validation")[1].query_ids)
    assert set(rows["query_id"]) == {"1", "2"} and not set(rows["query_id"]) & validation
    assert set(rows["query_id"]) <= set(data.query_ids)
    assert (rows["small_version"] == 1).all() and (rows["product_locale"] == "us").all()
    assert (rows["split"] == "train").all()  # official train rows: no test label
    record = _record(run)
    assert record["n_train_pairs"] == len(rows) == 5
    assert record["splits_read"] == ["train", "validation"]


def test_ba0_title_only_input(ba0_run):
    cfg, _ = ba0_run
    rows, _ = _pairs(cfg, "train")
    row = rows[(rows["query_id"] == "1") & (rows["product_id"] == "P001")].iloc[0]
    assert row["text"] == "[TITLE] 100W Braided USB-C Cable"
    assert (row["query"], row["gain"]) == ("usb-c cable 100w 2m braided", 1.0)
    assert all(t.startswith("[TITLE] ") and "\n" not in t for t in rows["text"])


def test_ba0_selection_on_validation(ba0_run):
    _, run = ba0_run
    record = _record(run)
    scores = record["validation_metrics"]
    assert list(scores) == ["step-1", "step-2"]  # two checkpoints
    best = max(scores, key=lambda k: (scores[k], -int(k.split("-")[1])))
    assert record["selected_checkpoint"].endswith(f"@{best}")
    assert "validation" in record["selection_reason"] and "ndcg@10" in record["selection_reason"]
    check_run_record(record)
    assert Path(record["per_query_outputs"]).is_file()


def test_ba0_manifest_fields(ba0_run):
    cfg, run = ba0_run
    mcfg = load_config(cfg)
    mdir = Path(mcfg["models_dir"]) / mcfg["model"]["artifact_id"]
    m = read_manifest(mdir)
    assert m["artifact_id"] == mcfg["model"]["artifact_id"] and m["run_id"] == _record(run)["run_id"]
    assert m["base_checkpoint"] == {"model_id": "cross-encoder/ms-marco-MiniLM-L-12-v2",
                                    "revision": "tiny-random-init-s13"}
    assert m["label_order"] == ["E", "S", "C", "I"] and m["max_seq_len"] == 64
    assert m["serialization_version"] == "v1-title" and m["serialization_fields"] == ["title"]
    assert m["files"] and all(sha256_file(mdir / f["name"]) == f["sha256"] for f in m["files"])
    assert "config.json" in {f["name"] for f in m["files"]}


def test_ba0_run_record_on_any_outcome(ba0_run, tmp_path: Path, monkeypatch):
    _, run = ba0_run
    ok = _record(run)
    assert ok["outcome"] in ("improved", "flat")
    assert ok["compute"]["provider"] == "local" and ok["compute"]["device"] == "cpu"
    assert ok["seconds_per_step"] > 0 and Path(ok["curves_file"]).is_file()
    check_run_record(ok)

    cfg = ba0_config(tmp_path, retrieval_cfg=Path(load_config(ba0_run[0])["data_config"]).parent / "retrieval.yaml")
    body = yaml.safe_load(cfg.read_text())
    body["compute"].update(platform="runpod", hourly_price_usd=0.34, pre_estimate_usd=0.1)
    cfg.write_text(yaml.safe_dump(body))
    real_step, calls = b_a0.train_step, []

    def killed(*args, **kwargs):
        calls.append(1)
        if len(calls) > 1:
            raise KeyboardInterrupt("killed after one step")
        return real_step(*args, **kwargs)

    monkeypatch.setattr(b_a0, "train_step", killed)
    with pytest.raises(KeyboardInterrupt):
        b_a0.train(cfg, tmp_path / "experiments", device="cpu")
    (failed_run,) = (tmp_path / "experiments").iterdir()
    failed = _record(failed_run)
    assert failed["outcome"] == "failed"
    check_run_record(failed)
    compute = failed["compute"]
    assert compute["provider"] == "runpod" and compute["hourly_price_usd"] == 0.34
    assert {"pod_hours", "cost_usd", "pre_estimate_usd", "pod_terminated", "volume_deleted"} <= set(compute)
