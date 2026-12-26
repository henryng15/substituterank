"""E06 calibration (CAP-9, OKR-10): one temperature per model, fit on validation ESCI logits by NLL (E06-REQ-46 … 51).

Usage (local CPU, no model):
  python -m substituterank.training.calibrate --config configs/cascade.yaml [--experiments experiments]

Inputs are the validation P-A per-query files of the B7 student and the B4 teacher (`calibration.<model>.
per_query_validation`): their `esci_probs` give the logits up to a constant, log p (softmax(log p / T) equals
softmax(z / T)). Labels come from the validation judgments through the split guard; a frozen split raises before any
label is read (INV-3). Per model the run records NLL and top-label ECE before and after scaling, the reliability
bins (bin count `calibration_bins` of configs/evaluation.yaml, (lower, upper] bins as E02-REQ-26), the outcome
(`improved`, or `negative` when ECE does not drop; kept) and writes a `calibrator` CT-09 manifest with T.

Sensitivity of T (final tables, validation only; writes no manifest and chooses nothing):
  python -m substituterank.training.calibrate --config configs/cascade.yaml --sweep 0.5 0.75 1.0 1.25 1.5 2.0
scores the student's validation P-A file at each T and at the fitted T of `cascade.calibrator_dir`: nDCG@10 of the
B8 order Σₖ wₖ·softmax(log p / T)ₖ (weights from the student manifest), NLL and top-label ECE.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

from substituterank.common.config import load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.evaluation.calibration import calibration
from substituterank.evaluation.eval_data import EvalData, load_eval_data
from substituterank.evaluation.protocols import judged_lists, read_per_query
from substituterank.evaluation.ranking import evaluate_ranking
from substituterank.models.multitask_ranker import LABEL_INDEX, LABEL_ORDER
from substituterank.retrieval.manifests import read_manifest, write_manifest

CALLER = "calibrator"
MODELS = ("student", "teacher")
PROB_FLOOR = 1e-7  # stored esci_probs are rounded to 6 decimals; an exact 0 would give log 0
BETA_RANGE = (0.05, 20.0)  # inverse temperature 1/T searched by golden section


class CalibrationRefused(ValueError):
    pass


def load_split(cfg: dict[str, Any], split: str, ledger: Path) -> EvalData:
    """Validation judgments through the guard: a frozen split raises `FrozenSplitError` before labels (AD-7)."""
    return load_eval_data(cfg, split, ledger, caller=CALLER)


def nll(logits: np.ndarray, labels: np.ndarray, temperature: float) -> float:
    z = np.asarray(logits, dtype=np.float64) / temperature
    z = z - z.max(1, keepdims=True)
    log_p = z - np.log(np.exp(z).sum(1, keepdims=True))
    return float(-log_p[np.arange(len(labels)), labels].mean())


def fit_temperature(logits: np.ndarray, labels: np.ndarray, iters: int = 100) -> float:
    """argmin_T NLL: golden-section search on β = 1/T, where the NLL is convex (log-sum-exp minus a linear term)."""
    lo, hi = BETA_RANGE
    g = (np.sqrt(5) - 1) / 2
    for _ in range(iters):
        a, b = hi - g * (hi - lo), lo + g * (hi - lo)
        if nll(logits, labels, 1 / a) <= nll(logits, labels, 1 / b):
            hi = b
        else:
            lo = a
    return float(2 / (lo + hi))


def top_label(probs: np.ndarray, labels: np.ndarray) -> tuple[list[float], list[int]]:
    return probs.max(1).tolist(), (probs.argmax(1) == labels).astype(int).tolist()


def calibrate_model(logits: np.ndarray, labels: np.ndarray, n_bins: int) -> dict[str, Any]:
    """Fit T, then NLL, ECE and reliability bins before (T = 1) and after (T); `negative` unless ECE drops."""
    t = fit_temperature(logits, labels)
    out: dict[str, Any] = {"temperature": round(t, 6), "n_pairs": len(labels), "n_bins": n_bins}
    for name, temp in (("before", 1.0), ("after", t)):
        z = logits / temp
        probs = np.exp(z - z.max(1, keepdims=True))
        probs /= probs.sum(1, keepdims=True)
        cal = calibration(*top_label(probs, labels), n_bins)
        out.update({f"nll_{name}": nll(logits, labels, temp), f"ece_{name}": cal["ece"],
                    f"reliability_{name}": cal["bins"]})
    out["outcome"] = "improved" if out["ece_after"] < out["ece_before"] else "negative"
    return out


def validation_pairs(lines: list[dict[str, Any]], judged: dict[str, dict[str, str]]) -> tuple[np.ndarray, np.ndarray]:
    """(log-prob logits, label index) of every judged P-A item; a missing `esci_probs` or label stops the run."""
    logits, labels = [], []
    for ln in lines:
        for it in ln["ranked"]:
            label = judged.get(ln["query_id"], {}).get(it["product_id"])
            if label is None or "esci_probs" not in it:
                raise CalibrationRefused(f"query {ln['query_id']} product {it['product_id']}: no validation label or "
                                         "no esci_probs (a validation P-A file of an ESCI-head model is needed)")
            logits.append(np.log(np.clip(it["esci_probs"], PROB_FLOOR, None)))
            labels.append(LABEL_INDEX[label])
    return np.asarray(logits, dtype=np.float64), np.asarray(labels)


def write_calibrator(models_dir: Path, artifact_id: str, row: dict[str, Any], *, run_id: str,
                     split_manifest_sha256: str) -> Path:
    """E06-REQ-51: CT-09 manifest of role `calibrator` holding the temperature; no weight files."""
    ident = f"calibrator-{artifact_id}"
    return write_manifest(Path(models_dir) / ident, {
        "artifact_id": ident, "role": "calibrator", "calibrates": artifact_id, "method": "temperature_scaling",
        "temperature": row["temperature"], "label_order": LABEL_ORDER, "fit_split": "validation", "run_id": run_id,
        "split_manifest_sha256": split_manifest_sha256, "ece_before": row["ece_before"], "ece_after": row["ece_after"],
        "outcome": row["outcome"], "files": []})


def run(cfg_path: Path, experiments: Path, argv: list[str] | None = None) -> Path:
    cfg = load_config(cfg_path)
    cal = cfg["calibration"]
    missing = [m for m in MODELS if not cal[m].get("per_query_validation")]
    if missing:
        raise CalibrationRefused(f"calibration.{missing[0]}.per_query_validation is not set: name the validation P-A "
                                 "file of the trained model (B7: E06 story 2; B4: the frozen teacher run)")
    eval_cfg = load_config(cfg["evaluation_config"])
    data = load_split(cfg, "validation", Path(eval_cfg["frozen_ledger"]))
    judged = judged_lists(data.judgments, data.query_ids, "small_version")
    n_bins, rows = int(eval_cfg["calibration_bins"]), {}
    for model in MODELS:  # every input is checked before the run starts
        path = Path(cal[model]["per_query_validation"])
        source = json.loads((path.parent.parent / "run.json").read_text())
        if source["split_manifest_sha256"] != data.split_manifest_sha256:
            raise CalibrationRefused(f"{path}: written under split manifest {source['split_manifest_sha256']}")
        rows[model] = {"artifact_id": cal[model]["artifact_id"], "per_query_path": str(path),
                       "source_run_id": source["run_id"],
                       **calibrate_model(*validation_pairs(read_per_query(path), judged), n_bins)}
    ctx = RunContext.start(experiments_root=experiments, capability="calibrate", name="temperature-validation",
                           seed=int(cfg["seed"]), config=cfg, config_file=str(cfg_path), hardware=probe(),
                           command=[sys.executable, "-m", __spec__.name, *(argv or [])])
    manifests = {m: str(write_calibrator(Path(cfg["models_dir"]), r["artifact_id"], r, run_id=ctx.record["run_id"],
                                         split_manifest_sha256=data.split_manifest_sha256)) for m, r in rows.items()}
    ctx.record.update(split_manifest_sha256=data.split_manifest_sha256, splits_read=data.splits_read, protocol="P-A",
                      selection_reason="temperature = argmin validation NLL (golden section on 1/T)",
                      validation_metrics={m: {k: r[k] for k in ("temperature", "nll_before", "nll_after", "ece_before",
                                                                "ece_after", "outcome")} for m, r in rows.items()},
                      calibrator_manifests=manifests)
    outcome = "improved" if all(r["outcome"] == "improved" for r in rows.values()) else "negative"
    return ctx.finish(outcome=outcome, metrics={"split": "validation", "protocol": "P-A", "models": rows})


def temperature_sweep(lines: list[dict[str, Any]], judged: dict[str, dict[str, str]], weights: list[float],
                      temperatures: list[float], eval_cfg: dict[str, Any], n_bins: int) -> dict[str, dict[str, float]]:
    """Per T: nDCG@10 of the order by Σₖ wₖ·softmax(log p / T)ₖ (the B8 student score, E06-REQ-54), NLL and ECE."""
    logits, labels = validation_pairs(lines, judged)
    out = {}
    for t in temperatures:
        z = logits / t
        probs = np.exp(z - z.max(1, keepdims=True))
        probs /= probs.sum(1, keepdims=True)
        scores = iter((probs @ np.asarray(weights, dtype=np.float64)).tolist())
        scaled = [{**ln, "ranked": [{**it, "score": next(scores)} for it in ln["ranked"]]} for ln in lines]
        ndcg = evaluate_ranking(scaled, judged, eval_cfg)["metrics"]["ndcg@10"]
        out[f"T={t:g}"] = {"temperature": t, "ndcg@10": ndcg, "nll": nll(logits, labels, t),
                           "ece": calibration(*top_label(probs, labels), n_bins)["ece"]}
    return out


def sweep(cfg_path: Path, experiments: Path, temperatures: list[float], argv: list[str] | None = None) -> Path:
    """The T sensitivity row: the student's validation P-A file at each T plus the fitted one; no manifest written."""
    cfg = load_config(cfg_path)
    fitted = read_manifest(Path(cfg["cascade"]["calibrator_dir"]))
    student = read_manifest(Path(cfg["cascade"]["student_dir"]))
    if fitted["calibrates"] != student["artifact_id"]:
        raise CalibrationRefused(f"calibrator {fitted['artifact_id']} calibrates {fitted['calibrates']}, not the "
                                 f"student {student['artifact_id']}")
    eval_cfg = load_config(cfg["evaluation_config"])
    data = load_split(cfg, "validation", Path(eval_cfg["frozen_ledger"]))
    path = Path(cfg["calibration"]["student"]["per_query_validation"])
    source = json.loads((path.parent.parent / "run.json").read_text())
    if source["split_manifest_sha256"] != data.split_manifest_sha256:
        raise CalibrationRefused(f"{path}: written under split manifest {source['split_manifest_sha256']}")
    temps = sorted({*temperatures, float(fitted["temperature"])})
    rows = temperature_sweep(read_per_query(path), judged_lists(data.judgments, data.query_ids, "small_version"),
                             student["gain_weights"], temps, eval_cfg, int(eval_cfg["calibration_bins"]))
    chosen = f"T={float(fitted['temperature']):g}"
    ctx = RunContext.start(experiments_root=experiments, capability="calibrate", name="temperature-sweep-validation",
                           seed=int(cfg["seed"]), config=cfg, config_file=str(cfg_path), hardware=probe(),
                           command=[sys.executable, "-m", __spec__.name, *(argv or [])])
    ctx.record.update(split_manifest_sha256=data.split_manifest_sha256, splits_read=data.splits_read, protocol="P-A",
                      model_artifact_id=student["artifact_id"], calibrator_id=fitted["artifact_id"],
                      source_run_id=source["run_id"], selected_checkpoint=chosen,
                      selection_reason=f"T fitted by validation NLL in {fitted['run_id']}; this sweep chooses nothing",
                      validation_metrics={k: r["ndcg@10"] for k, r in rows.items()})
    return ctx.finish(outcome="success", metrics={"split": "validation", "protocol": "P-A", "metric": "ndcg@10",
                                                  "fitted": chosen, "calibration_run_id": fitted["run_id"],
                                                  "per_query_path": str(path), "points": rows})


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", type=Path, default=Path("configs/cascade.yaml"))
    parser.add_argument("--experiments", type=Path, default=Path("experiments"))
    parser.add_argument("--sweep", type=float, nargs="+", metavar="T",
                        help="score the student at these temperatures (sensitivity; no manifest is written)")
    args = parser.parse_args(argv)
    try:
        path = (sweep(args.config, args.experiments, args.sweep, argv) if args.sweep
                else run(args.config, args.experiments, argv))
    except (PermissionError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"run record: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
