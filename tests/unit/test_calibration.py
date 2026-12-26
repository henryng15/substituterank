"""E02-REQ-26: expected calibration error and reliability bins."""

from __future__ import annotations

import json

import pytest

from substituterank.evaluation.calibration import calibration
from tests.metrics_3q import CONFIDENCES, CORRECT, config

pytestmark = pytest.mark.unit
approx = lambda v: pytest.approx(v, abs=5e-7)  # noqa: E731


def test_ece_and_reliability_bins():
    out = calibration(CONFIDENCES, CORRECT, config()["calibration_bins"])
    assert out["ece"] == approx(0.35)
    assert len(out["bins"]) == 10
    high, mid = out["bins"][8], out["bins"][6]
    assert (high["lower"], high["upper"]) == (approx(0.8), approx(0.9))
    assert (high["n"], high["accuracy"], high["confidence"]) == (2, approx(0.5), approx(0.85))
    assert (mid["lower"], mid["upper"]) == (approx(0.6), approx(0.7))
    assert (mid["n"], mid["accuracy"], mid["confidence"]) == (2, approx(1.0), approx(0.65))
    assert sum(b["n"] for b in out["bins"]) == 4


# --- E06 story 3: temperature scaling on validation (E06-REQ-46, REQ-48 … REQ-51) ------------------------------

def _calibrate(tmp_path, monkeypatch=None):
    from substituterank.evaluation import eval_data
    from substituterank.training import calibrate
    from tests.cascade_fixture import calibration_config

    cfg = calibration_config(tmp_path)
    read = []
    if monkeypatch is not None:
        real = eval_data.load_split_ids
        monkeypatch.setattr(eval_data, "load_split_ids", lambda path, split, **kw: read.append(split) or
                            real(path, split, **kw))
    run = calibrate.run(cfg, tmp_path / "experiments")
    return run, json.loads((run / "metrics.json").read_text()), read


def test_temperature_fit_on_validation(tmp_path, monkeypatch):
    import numpy as np

    from substituterank.training.calibrate import fit_temperature, nll

    run, metrics, read = _calibrate(tmp_path, monkeypatch)
    student = metrics["models"]["student"]
    assert student["temperature"] > 0 and student["nll_after"] <= student["nll_before"]
    assert read == ["validation"] and json.loads((run / "run.json").read_text())["splits_read"] == ["validation"]
    # Overconfident logits [3, 0] with labels 0 and 1: NLL is lowest above T = 1 (softer).
    logits, labels = np.array([[3.0, 0.0], [3.0, 0.0], [3.0, 0.0]]), np.array([0, 0, 1])
    t = fit_temperature(logits, labels)
    assert t > 1 and nll(logits, labels, t) <= nll(logits, labels, 1.0)
    assert np.isclose(1 / (1 + np.exp(-3.0 / t)), 2 / 3, atol=1e-4)   # calibrated: p(class 0) = 2/3 = accuracy


def test_ece_hand_value(tmp_path):
    assert calibration([0.9, 0.9, 0.6, 0.6], [1, 0, 1, 1], 10)["ece"] == approx(0.40)
    _, metrics, _ = _calibrate(tmp_path)
    for model in ("student", "teacher"):
        assert {"ece_before", "ece_after", "nll_before", "nll_after"} <= set(metrics["models"][model])
    assert metrics["models"]["student"]["ece_before"] == approx(0.40)   # 0.9 confident, half right


def test_reliability_bins():
    # (lower, upper] bins as E02-REQ-26: 0.9 falls in (0.8, 0.9], 0.6 in (0.5, 0.6].
    bins = calibration([0.9, 0.9, 0.6, 0.6], [1, 0, 1, 1], 10)["bins"]
    high, mid = bins[8], bins[5]
    assert (high["upper"], high["confidence"], high["accuracy"], high["n"]) == (approx(0.9), approx(0.9), 0.5, 2)
    assert (mid["upper"], mid["confidence"], mid["accuracy"], mid["n"]) == (approx(0.6), approx(0.6), 1.0, 2)
    assert sum(b["n"] for b in bins) == 4


def test_negative_outcome_kept(tmp_path):
    import numpy as np

    from substituterank.training.calibrate import calibrate_model

    # Confidence 0.5, one right and one wrong: ECE is 0 at T = 1, so no temperature can lower it.
    probs = np.array([[0.5, 1 / 6, 1 / 6, 1 / 6], [0.5, 1 / 6, 1 / 6, 1 / 6]])
    row = calibrate_model(np.log(probs), np.array([0, 3]), 10)
    assert row["ece_before"] == approx(0.0) and row["outcome"] == "negative"
    run, metrics, _ = _calibrate(tmp_path)   # the teacher fixture is this case: its row stays in the report
    assert metrics["models"]["teacher"]["outcome"] == "negative" and "temperature" in metrics["models"]["teacher"]
    assert metrics["models"]["student"]["outcome"] == "improved"
    assert json.loads((run / "run.json").read_text())["outcome"] == "negative"


def test_calibrator_manifest(tmp_path):
    from substituterank.inference.pipeline import calibrator
    from substituterank.retrieval.manifests import read_manifest
    from substituterank.training.calibrate import write_calibrator

    row = {"temperature": 1.5, "ece_before": 0.4, "ece_after": 0.1, "outcome": "improved"}
    path = write_calibrator(tmp_path, "student-stub", row, run_id="r1", split_manifest_sha256="s" * 64)
    m = read_manifest(path)
    assert (m["role"], m["temperature"], m["calibrates"], m["artifact_id"]) == (
        "calibrator", 1.5, "student-stub", "calibrator-student-stub")

    class Student:
        artifact_id = "student-stub"

    assert calibrator(path.parent, Student()) == (1.5, "calibrator-student-stub")


# --- final tables: sensitivity of T on validation (no manifest written, nothing chosen) -------------------------

def test_temperature_sweep_reorders_by_scaled_score():
    import numpy as np

    from substituterank.training.calibrate import nll, temperature_sweep

    # A (label E) [0.5, 0.01, 0.01, 0.48], B (label I) [0.45, 0.53, 0.01, 0.01]; score Σ wₖ·softmax(log p / T)ₖ.
    # T = 1: A 0.5011 < B 0.5031, so E sits at rank 2: nDCG@10 = 1 / log2(3). T = 0.5 (p² renormalised):
    # A 0.5202 > B 0.4768, so E is first: nDCG@10 = 1.
    a, b = [0.5, 0.01, 0.01, 0.48], [0.45, 0.53, 0.01, 0.01]
    line = {"query_id": "q", "system_id": "B7", "protocol": "P-A", "degraded": [],
            "ranked": [{"product_id": "A", "product_locale": "us", "rank": 1, "score": 0.0, "esci_probs": a},
                       {"product_id": "B", "product_locale": "us", "rank": 2, "score": 0.0, "esci_probs": b}]}
    rows = temperature_sweep([line], {"q": {"A": "E", "B": "I"}}, [1.0, 0.1, 0.01, 0.0], [0.5, 1.0],
                             config(), 10)
    assert list(rows) == ["T=0.5", "T=1"]
    assert rows["T=0.5"]["ndcg@10"] == approx(1.0) and rows["T=1"]["ndcg@10"] == approx(1 / np.log2(3))
    logits = np.log([a, b])
    assert rows["T=1"]["nll"] == approx(nll(logits, np.array([0, 3]), 1.0))
    # T = 1, top labels E at 0.5 (right, bin (0.4, 0.5]) and S at 0.53 (wrong, bin (0.5, 0.6]):
    # ECE = (|1 - 0.5| + |0 - 0.53|) / 2 = 0.515.
    assert rows["T=1"]["ece"] == approx(0.515)


def test_temperature_sweep_run_records_validation_only(tmp_path):
    from substituterank.retrieval.manifests import write_manifest
    from substituterank.training import calibrate
    from tests.cascade_fixture import GAIN, calibration_config

    cfg_path = calibration_config(tmp_path)
    cfg = yaml_load(cfg_path)
    row = {"temperature": 1.5, "ece_before": 0.4, "ece_after": 0.1, "outcome": "improved"}
    cfg["cascade"]["calibrator_dir"] = str(calibrate.write_calibrator(
        tmp_path / "models", "student-stub", row, run_id="r-fit", split_manifest_sha256="s" * 64).parent)
    cfg["cascade"]["student_dir"] = str(write_manifest(tmp_path / "models" / "student-stub", {
        "artifact_id": "student-stub", "gain_weights": GAIN}).parent)
    cfg_path.write_text(yaml_dump(cfg))
    run = calibrate.sweep(cfg_path, tmp_path / "experiments", [1.0, 2.0])
    record, metrics = (json.loads((run / f).read_text()) for f in ("run.json", "metrics.json"))
    assert record["splits_read"] == ["validation"] and record["selected_checkpoint"] == "T=1.5"
    assert list(record["validation_metrics"]) == ["T=1", "T=1.5", "T=2"]
    # esci_tiny query 3: P004 (E) scores above P005 (I) at every T, so nDCG@10 is 1 throughout.
    assert all(v == approx(1.0) for v in record["validation_metrics"].values())
    assert metrics["calibration_run_id"] == "r-fit" and set(metrics["points"]["T=2"]) >= {"nll", "ece"}
    assert sorted(p.name for p in (tmp_path / "models").iterdir()) == ["calibrator-student-stub", "student-stub"]


def yaml_load(path):
    import yaml

    return yaml.safe_load(path.read_text())


def yaml_dump(cfg):
    import yaml

    return yaml.safe_dump(cfg)
