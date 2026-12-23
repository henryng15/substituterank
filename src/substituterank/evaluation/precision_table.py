"""E06-REQ-41 … 43: the precision and backend table of the B7 student, on fixed student weights.

  uv run python -m substituterank.evaluation.precision_table export  --config configs/precision.yaml
  uv run python -m substituterank.evaluation.precision_table quality --config configs/precision.yaml

`export` writes the ONNX variants from `student_dir`. `quality` scores the validation P-A rows of the
distillation config (the rows the student was selected on) once per configured backend and precision pair on
the local CPU, and records nDCG@10, Macro-F1 and the nDCG@10 delta against the PyTorch fp32 student. A pair the
serving CPU does not run is recorded `unsupported` with its reason. Latency comes from the P-F harness
(configs/pf.yaml `precision`), never from this table.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import torch

from substituterank.common.config import load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.evaluation.classification import classification_metrics
from substituterank.evaluation.eval_data import data_dirs
from substituterank.evaluation.ranking import evaluate_ranking
from substituterank.models.cross_encoder import pa_lines
from substituterank.models.multitask_ranker import (
    LABEL_ORDER,
    MODEL_FILE,
    STUDENT_ROLE,
    MultiTaskRanker,
)
from substituterank.models.onnx_scorer import OnnxScorer, export
from substituterank.retrieval.manifests import read_manifest, sha256_file

SUPPORTED = {("pytorch", "fp32"), ("onnxruntime", "fp32"), ("onnxruntime", "int8")}
REFERENCE = ("pytorch", "fp32")
SYSTEM_ID = "B7"


def unsupported_reason(backend: str, precision: str) -> str | None:
    """None for a pair this CPU serving path runs, else why it does not (E06-REQ-42)."""
    if (backend, precision) in SUPPORTED:
        return None
    return f"{backend}/{precision} is not built for CPU serving (built pairs: {sorted(SUPPORTED)})"


def source_sha256(backend: str, directory: Path) -> str:
    """SHA-256 of the PyTorch student weights a variant was made from: every row must name the same one."""
    if backend == "pytorch":
        return sha256_file(Path(directory) / MODEL_FILE)
    return read_manifest(directory)["source_model_sha256"]


def quality_delta(ndcg: float | None, reference: float | None) -> float | None:
    """E06-REQ-43: variant nDCG@10 minus the PyTorch fp32 student's."""
    return None if ndcg is None or reference is None else round(ndcg - reference, 6)


def table(variants: list[dict[str, Any]], score: Any) -> list[dict[str, Any]]:
    """One row per configured pair (E06-REQ-41); `score(variant)` returns (nDCG@10, Macro-F1, seconds)."""
    rows, shas = [], set()
    for v in variants:
        backend, precision = v["backend"], v["precision"]
        row = {"backend": backend, "precision": precision, "dir": v.get("dir")}
        reason = unsupported_reason(backend, precision)
        if reason:
            rows.append({**row, "status": "unsupported", "reason": reason})
            continue
        sha = source_sha256(backend, Path(v["dir"]))
        shas.add(sha)
        ndcg, f1, seconds = score(v)
        rows.append({**row, "status": "measured", "source_model_sha256": sha, "ndcg@10": ndcg, "macro_f1": f1,
                     "scoring_seconds": seconds})
    if len(shas) > 1:
        raise ValueError(f"the variants come from different student weights: {sorted(shas)}")
    ref = next((r.get("ndcg@10") for r in rows if (r["backend"], r["precision"]) == REFERENCE), None)
    for r in rows:
        r["delta_ndcg@10"] = quality_delta(r.get("ndcg@10"), ref) if r["status"] == "measured" else None
    return rows


def render(rows: list[dict[str, Any]]) -> str:
    cols = ["backend", "precision", "status", "ndcg@10", "delta_ndcg@10", "macro_f1", "scoring_seconds", "reason"]
    lines = ["| " + " | ".join(cols) + " |", "|" + " --- |" * len(cols)]
    for r in rows:
        lines.append("| " + " | ".join("" if r.get(c) is None else str(r[c]) for c in cols) + " |")
    return "\n".join(lines) + "\n"


def export_variants(cfg_path: Path) -> list[Path]:
    cfg = load_config(cfg_path)
    out = []
    for v in cfg["variants"]:
        if v["backend"] == "onnxruntime" and not unsupported_reason(v["backend"], v["precision"]):
            export(Path(cfg["student_dir"]), Path(v["dir"]), v["precision"])
            out.append(Path(v["dir"]))
            print(f"exported {v['dir']} ({v['precision']})")
    return out


def quality(cfg_path: Path, experiments: Path, argv: list[str] | None = None) -> Path:
    from substituterank.inference.pipeline import catalog_info
    from substituterank.training import distill
    from substituterank.training.train_reranker import teacher_outputs

    cfg = load_config(cfg_path)
    dcfg = load_config(cfg["distill_config"])
    eval_cfg = load_config(dcfg["evaluation_config"])
    threads = int(cfg.get("num_threads") or torch.get_num_threads())
    torch.set_num_threads(threads)
    ctx = RunContext.start(experiments_root=experiments, capability="bench", name="precision-quality",
                           seed=int(cfg["seed"]), config=cfg, config_file=str(cfg_path), tracker="none",
                           hardware=probe(), command=[sys.executable, "-m", __spec__.name, *(argv or [])])
    rows_df, data = distill.load_split(dcfg, "validation", Path(eval_cfg["frozen_ledger"]))
    queries, texts = rows_df["query"].tolist(), rows_df["text"].tolist()
    catalog_version = catalog_info(data_dirs(dcfg)[0])["serialization_version"]
    batch, weights = int(cfg["batch_size"]), np.asarray(dcfg["gain_weights"])

    def score(v: dict[str, Any]) -> tuple[float, float, float]:
        t0 = time.monotonic()
        if v["backend"] == "pytorch":
            model = MultiTaskRanker.load(Path(v["dir"]))
            from transformers import AutoTokenizer

            tok = AutoTokenizer.from_pretrained(str(v["dir"]))
            probs = teacher_outputs(model, tok, queries, texts, int(read_manifest(v["dir"])["max_seq_len"]), batch,
                                    torch.device("cpu"), False)[0]
        else:
            scorer = OnnxScorer.load(Path(v["dir"]), catalog_version=catalog_version, processed=None,
                                     batch_size=batch, role=STUDENT_ROLE, num_threads=threads)
            probs = scorer.probs(queries, texts)
        seconds = round(time.monotonic() - t0, 3)
        lines, judged = pa_lines(rows_df, probs @ weights, data, SYSTEM_ID)
        ndcg = evaluate_ranking(lines, judged, eval_cfg)["metrics"]["ndcg@10"]
        pred = [LABEL_ORDER[i] for i in probs.argmax(1)]
        f1 = classification_metrics(rows_df["esci_label"].tolist(), pred)["macro_f1"]
        print(f"{v['backend']}/{v['precision']}: ndcg@10 {ndcg:.6f}, macro-F1 {f1:.6f}, {seconds} s", flush=True)
        return ndcg, f1, seconds

    rows = table(cfg["variants"], score)
    ctx.run_dir.mkdir(parents=True, exist_ok=True)
    (ctx.run_dir / "precision_table.md").write_text(render(rows))
    ctx.record.update(split_manifest_sha256=data.split_manifest_sha256, splits_read=data.splits_read,
                      n_validation_pairs=len(rows_df), n_validation_queries=len(data.query_ids),
                      protocol="P-A", num_threads=threads, selected_checkpoint=None,
                      selection_reason="no selection: precision table on fixed student weights")
    return ctx.finish(outcome="success", metrics={"protocol": "P-A", "split": "validation", "rows": rows})


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["export", "quality"])
    parser.add_argument("--config", type=Path, default=Path("configs/precision.yaml"))
    parser.add_argument("--experiments", type=Path, default=Path("experiments"))
    args = parser.parse_args(argv)
    if args.command == "export":
        export_variants(args.config)
    else:
        print(f"run record: {quality(args.config, args.experiments, argv)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
