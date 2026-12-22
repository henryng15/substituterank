"""B-A0: the Amazon ESCI Task 1 baseline, fine-tuned and read on validation under P-A (E02-REQ-87 … REQ-94).

Recipe of amazon-science/esci-data `ranking/train.py` (US): fine-tune `cross-encoder/ms-marco-MiniLM-L-12-v2`
with one logit and MSE on the official gains (E 1.0, S 0.1, C 0.01, I 0) over reduced-version US train pairs.
Here the product side is the CT-05 title-only variant and the checkpoint is chosen on validation P-A
nDCG (INV-2). The official-test row beside 0.83 comes only from story 4's frozen opening (SC-E02-2).

Usage (device-agnostic; on a Kaggle kernel run with PYTHONPATH=src and --device cuda):
  python -m substituterank.evaluation.b_a0 train --config configs/b_a0.yaml --approved-by <owner> \
      --compute-approved-by <owner> [--device cpu|cuda] [--experiments DIR] [--models-dir DIR]
  python -m substituterank.evaluation.b_a0 evaluate --config configs/b_a0.yaml [--benchmark-run DIR]
  python -m substituterank.evaluation.b_a0 defer --reason "<owner's reason>" [--out FILE]

`train` imports no index library (bm25s, faiss), so it runs where only torch, transformers and pandas exist.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from substituterank.common.config import load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.common.seeding import seed_everything
from substituterank.data_processing.serialize import SERIALIZATION_VERSIONS, serialize_product
from substituterank.evaluation.eval_data import EvalData, data_dirs, load_eval_data
from substituterank.evaluation.protocols import judged_lists, per_query_path, run_pa, write_per_query
from substituterank.evaluation.ranking import OFFICIAL_GAINS, evaluate_ranking
from substituterank.evaluation.report import build_report
from substituterank.retrieval.manifests import read_manifest, sha256_file, write_manifest

SYSTEM_ID = "B-A0"
ROLE = "baseline_ce"  # open question: CT-09's closed role set has no cross-encoder baseline (Winston)
LABEL_ORDER = ["E", "S", "C", "I"]
REPORT_KEYS = ["schema_version", "created_at", "metrics", "comparisons", "relevant_labels", "recall_is_lower_bound"]


class ComputeNotApproved(PermissionError):
    """INV-24 / BUILD_PLAN §3.1: the owner has not approved the B-A0 compute plan."""


def _log(ctx: RunContext | None, message: str) -> None:
    print(message, file=sys.stderr, flush=True)
    if ctx is not None:
        ctx.log(message)


def check_compute(cfg: dict[str, Any], approved_by: str | None) -> str:
    who = approved_by or (cfg.get("compute") or {}).get("approved_by")
    if not who:
        raise ComputeNotApproved("B-A0 needs the owner's approval of its compute plan: pass --compute-approved-by "
                                 "or set compute.approved_by (INV-24, BUILD_PLAN §3.1)")
    return who


def base_model(cfg: dict[str, Any], models_dir: Path, approved_by: str | None) -> Path:
    """Local MiniLM checkpoint; a missing one is downloaded only with owner approval (INV-24)."""
    m = cfg["model"]
    target = Path(m["model_dir"]) if m.get("model_dir") else Path(models_dir) / m["base_artifact_id"]
    if (target / "config.json").is_file():
        return target
    from substituterank.retrieval.dense import ensure_model  # imports faiss: only when a download is due

    spec = {"model_id": m["model_id"], "revision": m["revision"], "model_dir": m.get("model_dir"),
            "artifact_id": m["base_artifact_id"]}
    return ensure_model(spec, Path(models_dir), approved_by or (cfg.get("downloads") or {}).get("approved_by"))


def serialization_version(cfg: dict[str, Any]) -> str:
    """CT-05 version of the title-only variant, e.g. `v1-title`."""
    version = (load_config(cfg["data_config"]).get("serialization") or {}).get("version", "v1")
    return f"{version}-{'+'.join(cfg['serialization']['fields'])}"


def load_pairs(cfg: dict[str, Any], split: str, ledger: Path) -> tuple[pd.DataFrame, EvalData]:
    """Reduced-version US pairs of one split with the gain target and the CT-05 title-only product text."""
    data = load_eval_data(cfg, split, ledger)
    rows = data.judgments
    rows = rows[(rows["small_version"] == 1) & (rows["product_locale"] == "us")].reset_index(drop=True)
    processed, _ = data_dirs(cfg)
    version = (load_config(cfg["data_config"]).get("serialization") or {}).get("version", "v1")
    fields = cfg["serialization"]["fields"]
    columns = [SERIALIZATION_VERSIONS[version]["columns"][f][1] for f in fields]
    products = pd.read_parquet(processed / "products.parquet", columns=["product_locale", "product_id", *columns])
    products = products[(products["product_locale"] == "us") & products["product_id"].isin(set(rows["product_id"]))]
    text = {p["product_id"]: serialize_product(p, version=version, fields=fields).text
            for p in products.to_dict("records")}
    rows = rows.assign(text=rows["product_id"].map(text), gain=rows["esci_label"].map(OFFICIAL_GAINS))
    missing = rows.loc[rows["text"].isna(), "product_id"].unique().tolist()
    if missing:
        raise ValueError(f"{split}: no CT-03 product for {missing[:5]}")
    return rows, data


def resolve_device(name: str | None) -> torch.device:
    if name in (None, "auto"):
        name = "cuda" if torch.cuda.is_available() else "cpu"
    if name.startswith("cuda") and not torch.cuda.is_available():
        raise RuntimeError(f"device {name} requested but no CUDA device is visible")
    return torch.device(name)


def encode(tokenizer: Any, queries: list[str], texts: list[str], max_len: int, device: torch.device) -> dict:
    batch = tokenizer(queries, texts, padding=True, truncation=True, max_length=max_len, return_tensors="pt")
    return {k: v.to(device) for k, v in batch.items()}


def train_step(model: Any, inputs: dict, labels: torch.Tensor, optimizer: Any, scheduler: Any,
               max_grad_norm: float) -> float:
    loss = torch.nn.functional.mse_loss(model(**inputs).logits.squeeze(-1), labels)
    loss.backward()
    torch.nn.utils.clip_grad_norm_(model.parameters(), max_grad_norm)
    optimizer.step()
    scheduler.step()
    optimizer.zero_grad()
    return float(loss.item())


@torch.inference_mode()
def score_pairs(model: Any, tokenizer: Any, rows: pd.DataFrame, max_len: int, batch_size: int,
                device: torch.device) -> np.ndarray:
    """One logit per row, batched by similar length."""
    was_training = model.training
    model.eval()
    queries, texts = rows["query"].tolist(), rows["text"].tolist()
    order = np.argsort([-(len(q) + len(t)) for q, t in zip(queries, texts)], kind="stable")
    out = np.empty(len(rows), dtype=np.float64)
    for start in range(0, len(rows), batch_size):
        idx = order[start:start + batch_size]
        inputs = encode(tokenizer, [queries[i] for i in idx], [texts[i] for i in idx], max_len, device)
        out[idx] = model(**inputs).logits.squeeze(-1).float().cpu().numpy()
    model.train(was_training)
    return out


def pa_lines(rows: pd.DataFrame, scores: np.ndarray, data: EvalData) -> tuple[list[dict], dict]:
    """CT-12 P-A lines over the judged reduced lists, ranked by score (ties by product ID)."""
    score_of = {(q, p): float(s) for q, p, s in zip(rows["query_id"], rows["product_id"], scores)}
    judged = judged_lists(data.judgments, data.query_ids, "small_version")

    def rank_fn(q: str, cands: list[str]) -> list[dict[str, Any]]:
        items = [{"product_id": p, "product_locale": "us", "score": score_of[(q, p)]} for p in cands]
        return sorted(items, key=lambda it: (-it["score"], it["product_id"]))

    return run_pa(judged, SYSTEM_ID, rank_fn), judged


def _compute_record(cfg: dict[str, Any], device: torch.device, seconds: float, approved_by: str) -> dict[str, Any]:
    """Platform, GPU and cost fields (D-022, D-023); RunPod adds the BUILD_PLAN §3.1 cost fields."""
    c = cfg.get("compute") or {}
    gpu = torch.cuda.get_device_name(device) if device.type == "cuda" else None
    hours = round(seconds / 3600, 4)
    out: dict[str, Any] = {"provider": c.get("platform", "local"), "device": str(device), "gpu_type": gpu,
                           "gpu_hours": hours if gpu else 0.0, "approved_by": approved_by}
    if out["provider"] == "runpod":
        price = c.get("hourly_price_usd")
        out.update(pod_hours=hours, hourly_price_usd=price, cost_usd=round(hours * price, 4) if price else None,
                   pre_estimate_usd=c.get("pre_estimate_usd"), pod_terminated=None, volume_deleted=None)
    return out


def _model_manifest(cfg: dict[str, Any], out_dir: Path, run_id: str, split_hash: str, step: int,
                    approvals: dict[str, str | None]) -> dict[str, Any]:
    m = cfg["model"]
    files = sorted(p for p in out_dir.rglob("*") if p.is_file() and p.name != "MANIFEST.json")
    return {"artifact_id": m["artifact_id"], "role": ROLE, "system_id": SYSTEM_ID,
            "base_checkpoint": {"model_id": m["model_id"], "revision": m["revision"]},
            "run_id": run_id, "split_manifest_sha256": split_hash, "serialization_version": serialization_version(cfg),
            "serialization_fields": list(cfg["serialization"]["fields"]), "max_seq_len": int(m["max_seq_len"]),
            "label_order": LABEL_ORDER, "target_gains": OFFICIAL_GAINS, "heads": ["relevance"],
            "selected_step": step, "precision": "fp32", "backend": "pytorch",
            "files": [{"name": str(p.relative_to(out_dir)), "sha256": sha256_file(p)} for p in files],
            "download_approved_by": approvals["download"], "compute_approved_by": approvals["compute"]}


def train(cfg_path: Path, experiments: Path, *, device: str | None = None, approved_by: str | None = None,
          compute_approved_by: str | None = None, models_dir: Path | None = None, tracker: str | None = None,
          argv: list[str] | None = None) -> Path:
    """Fine-tune B-A0, keep the best validation P-A checkpoint, write CT-09 and CT-11 (any outcome)."""
    cfg = load_config(cfg_path)
    compute_by = check_compute(cfg, compute_approved_by)  # both gates before any data, network or step
    models_dir = Path(models_dir or cfg.get("models_dir", "models"))
    base = base_model(cfg, models_dir, approved_by)
    download_by = approved_by or (cfg.get("downloads") or {}).get("approved_by")
    tcfg, mcfg = cfg["train"], cfg["model"]
    seed = int(cfg["seed"])
    seed_everything(seed)
    dev = resolve_device(device or (cfg.get("compute") or {}).get("device"))
    eval_cfg = load_config(cfg["evaluation_config"])
    ledger = Path(eval_cfg["frozen_ledger"])
    metric = tcfg["selection_metric"]
    ctx = RunContext.start(experiments_root=experiments, capability="ba0", name="train", seed=seed, config=cfg,
                           config_file=str(cfg_path), tracker=tracker or cfg.get("tracker", "none"), hardware=probe(),
                           command=[sys.executable, "-m", __name__, *(argv or [])])
    ctx.record.update(base_checkpoint_revision=mcfg["revision"], splits_read=["train", "validation"])
    t0 = time.monotonic()
    out_dir = models_dir / mcfg["artifact_id"]
    curves: list[dict[str, Any]] = []
    try:
        rows, data = load_pairs(cfg, "train", ledger)
        val_rows, val_data = load_pairs(cfg, "validation", ledger)
        ctx.record.update(split_manifest_sha256=data.split_manifest_sha256, n_train_pairs=len(rows),
                          n_validation_pairs=len(val_rows), n_validation_queries=len(val_data.query_ids))
        _log(ctx, f"B-A0 {len(rows)} train pairs, {len(val_rows)} validation P-A pairs on {dev}")
        tokenizer = AutoTokenizer.from_pretrained(str(base))
        model = AutoModelForSequenceClassification.from_pretrained(str(base), num_labels=1).to(dev)
        model.train()
        bs, max_len = int(tcfg["batch_size"]), int(mcfg["max_seq_len"])
        per_epoch = len(rows) // bs  # drop_last, as in the official script
        total = per_epoch * int(tcfg["epochs"])
        if tcfg.get("max_steps"):
            total = min(total, int(tcfg["max_steps"]))
        if total < 1:
            raise ValueError(f"{len(rows)} train pairs give no full batch of {bs}")
        warmup = int(tcfg["warmup_steps"])
        optimizer = torch.optim.AdamW(model.parameters(), lr=float(tcfg["lr"]),
                                      weight_decay=float(tcfg["weight_decay"]))
        scheduler = torch.optim.lr_scheduler.LambdaLR(  # WarmupLinear, as in sentence-transformers fit
            optimizer, lambda s: s / max(1, warmup) if s < warmup else max(0.0, (total - s) / max(1, total - warmup)))
        rng = np.random.default_rng(seed)
        queries, texts = rows["query"].tolist(), rows["text"].tolist()
        labels = torch.tensor(rows["gain"].to_numpy(), dtype=torch.float32)
        scores: dict[str, float | None] = {}
        best: tuple[str, float, list[dict]] | None = None
        step, step_seconds = 0, 0.0
        while step < total:
            perm = rng.permutation(len(rows))
            for b in range(per_epoch):
                if step >= total:
                    break
                idx = perm[b * bs:(b + 1) * bs]
                s0 = time.monotonic()
                loss = train_step(model, encode(tokenizer, [queries[i] for i in idx], [texts[i] for i in idx],
                                                max_len, dev), labels[idx].to(dev), optimizer, scheduler,
                                  float(tcfg["max_grad_norm"]))
                step_seconds += time.monotonic() - s0
                step += 1
                curves.append({"step": step, "loss": loss, "lr": scheduler.get_last_lr()[0]})
                if step % int(tcfg["eval_every_steps"]) == 0 or step == total:
                    lines, judged = pa_lines(val_rows, score_pairs(model, tokenizer, val_rows, max_len,
                                                                   int(tcfg["eval_batch_size"]), dev), val_data)
                    value = evaluate_ranking(lines, judged, eval_cfg)["metrics"][metric]
                    name = f"step-{step}"
                    scores[name] = value
                    curves[-1][f"validation_pa_{metric}"] = value
                    _log(ctx, f"{name} loss={loss:.5f} validation P-A {metric}={value}")
                    if best is None or (value or 0.0) > (best[1] or 0.0):  # ties keep the earlier checkpoint
                        best = (name, value or 0.0, lines)
                        model.save_pretrained(str(out_dir))
                        tokenizer.save_pretrained(str(out_dir))
        assert best is not None
        ctx.run_dir.mkdir(parents=True, exist_ok=True)
        pq = write_per_query(per_query_path(ctx.run_dir, "P-A", "validation"), best[2])
        manifest = _model_manifest(cfg, out_dir, ctx.record["run_id"], data.split_manifest_sha256,
                                   int(best[0].split("-")[1]), {"download": download_by, "compute": compute_by})
        write_manifest(out_dir, manifest)
        first = next(iter(scores.values())) or 0.0
        outcome = "improved" if best[1] > first else "flat"
        ctx.record.update(selected_checkpoint=f"{mcfg['artifact_id']}@{best[0]}",
                          selection_reason=f"max validation P-A {metric} over the fine-tuning checkpoints "
                                           f"({best[0]}, {best[1]:.6f})",
                          validation_metrics=scores, per_query_outputs=str(pq), seconds_per_step=round(
                              step_seconds / max(step, 1), 4), n_steps=step, model_dir=str(out_dir))
    except BaseException as exc:  # a killed run still leaves a gated record (E02-REQ-94)
        _log(ctx, f"failed: {exc!r}")
        _finish(ctx, cfg, dev, t0, compute_by, curves, "failed")
        raise
    return _finish(ctx, cfg, dev, t0, compute_by, curves, outcome, metrics={"validation_pa": scores,
                                                                           "model_manifest": manifest})


def _finish(ctx: RunContext, cfg: dict[str, Any], dev: torch.device, t0: float, approved_by: str,
            curves: list[dict], outcome: str, metrics: dict | None = None) -> Path:
    ctx.run_dir.mkdir(parents=True, exist_ok=True)
    curves_file = ctx.run_dir / "curves.jsonl"
    curves_file.write_text("".join(json.dumps(c) + "\n" for c in curves))
    ctx.record.update(curves_file=str(curves_file),
                      compute=_compute_record(cfg, dev, time.monotonic() - t0, approved_by))
    return ctx.finish(outcome=outcome, metrics=metrics)


def evaluate(cfg_path: Path, experiments: Path, *, benchmark_run: Path | None = None, device: str | None = None,
             models_dir: Path | None = None, tracker: str | None = None, argv: list[str] | None = None) -> Path:
    """Score the selected B-A0 on validation P-A and report it beside B0 and B1 (E02-REQ-91)."""
    from substituterank.evaluation.run_baselines import latest_run

    cfg = load_config(cfg_path)
    eval_cfg = load_config(cfg["evaluation_config"])
    seed = int(cfg["seed"])
    seed_everything(seed)
    mdir = Path(models_dir or cfg.get("models_dir", "models")) / cfg["model"]["artifact_id"]
    manifest = read_manifest(mdir)
    if manifest["serialization_version"] != serialization_version(cfg):
        raise ValueError(f"{mdir}: serialization_version {manifest['serialization_version']} differs from "
                         f"the config's {serialization_version(cfg)}")
    bench = Path(benchmark_run) if benchmark_run else latest_run(experiments, f"eval-s1-benchmark-validation-s{seed}")
    bench_reports = json.loads((bench / "metrics.json").read_text())
    dev = resolve_device(device or (cfg.get("compute") or {}).get("device"))
    hardware = probe()
    ctx = RunContext.start(experiments_root=experiments, capability="eval", name="b-a0-validation", seed=seed,
                           config=cfg, config_file=str(cfg_path), tracker=tracker or cfg.get("tracker", "none"),
                           hardware=hardware, command=[sys.executable, "-m", __name__, *(argv or [])])
    rows, data = load_pairs(cfg, "validation", Path(eval_cfg["frozen_ledger"]))
    tokenizer = AutoTokenizer.from_pretrained(str(mdir))
    model = AutoModelForSequenceClassification.from_pretrained(str(mdir)).to(dev)
    scores = score_pairs(model, tokenizer, rows, int(manifest["max_seq_len"]), int(cfg["train"]["eval_batch_size"]),
                         dev)
    lines, judged = pa_lines(rows, scores, data)
    pq = write_per_query(per_query_path(ctx.run_dir, "P-A", "validation"), lines)
    own: dict[str, Any] = {}
    reports: dict[str, Any] = {}
    for key, rep in bench_reports.items():
        if rep["protocol"] != "P-A":
            continue
        own[key] = evaluate_ranking(lines, judged, {**eval_cfg, "relevant_labels": rep["relevant_labels"]})["metrics"]
        reports[key] = beside(rep, own[key], run_id=ctx.record["run_id"], artifact_id=manifest["artifact_id"],
                              per_query=str(pq))
    ctx.record.update(split_manifest_sha256=data.split_manifest_sha256, splits_read=data.splits_read,
                      base_checkpoint_revision=manifest["base_checkpoint"]["revision"],
                      selected_checkpoint=manifest["artifact_id"], per_query_outputs=str(pq),
                      selection_reason=f"step {manifest['selected_step']} chosen on validation P-A "
                                       f"{cfg['train']['selection_metric']} when fine-tuned",
                      validation_metrics=own, benchmark_run=str(bench), model_run_id=manifest["run_id"])
    return ctx.finish(outcome="success", metrics=reports)


def beside(report: dict[str, Any], metrics: dict[str, Any], *, run_id: str, artifact_id: str,
           per_query: str) -> dict[str, Any]:
    """The B0/B1 P-A report with a B-A0 column; `comparable_to` stays unset on validation (SC-E02-2)."""
    header = {k: v for k, v in report.items() if k not in REPORT_KEYS}
    header.update(systems=[*report["systems"], SYSTEM_ID], run_ids=[*report["run_ids"], run_id],
                  model_artifact_ids=[*report.get("model_artifact_ids", []), artifact_id],
                  per_query_paths={**report.get("per_query_paths", {}), SYSTEM_ID: per_query}, comparable_to=None,
                  question=f"How do B0, B1 and B-A0 compare on {report['split']} P-A?",
                  limitations=[*report.get("limitations", []), ("B-A0 on validation only; its official-test row "
                                                                "beside 0.83 comes from the single frozen opening "
                                                                "(SC-E02-2)")])
    merged = {n: ({**v, SYSTEM_ID: metrics.get(n)} if isinstance(v, dict) else v)
              for n, v in report["metrics"].items()}
    return build_report(header, merged, comparisons=report.get("comparisons"))


def write_deferred(path: Path, reason: str, decided_by: str | None = None) -> Path:
    """E02-REQ-92: the evidence entry when the owner rules out compute for B-A0."""
    if not reason or not reason.strip():
        raise ValueError("a DEFERRED B-A0 entry needs the owner's reason (E02-REQ-92)")
    entry = {"system_id": SYSTEM_ID, "protocol": "P-A", "split": "validation", "evidence_label": "DEFERRED",
             "reason": reason.strip(), "decided_by": decided_by,
             "date": datetime.now(UTC).strftime("%Y-%m-%d")}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(entry, indent=2, sort_keys=True) + "\n")
    return path


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["train", "evaluate", "defer"])
    parser.add_argument("--config", type=Path, default=Path("configs/b_a0.yaml"))
    parser.add_argument("--experiments", default=Path("experiments"), type=Path)
    parser.add_argument("--models-dir", type=Path, default=None)
    parser.add_argument("--device", default=None, help="cpu, cuda or auto (default: compute.device)")
    parser.add_argument("--tracker", default=None)
    parser.add_argument("--approved-by", default=None, help="owner approval of the MiniLM download (INV-24)")
    parser.add_argument("--compute-approved-by", default=None, help="owner approval of the compute plan")
    parser.add_argument("--benchmark-run", type=Path, default=None)
    parser.add_argument("--reason", default=None)
    parser.add_argument("--decided-by", default=None)
    parser.add_argument("--out", type=Path, default=Path("experiments/b-a0-deferred.json"))
    args = parser.parse_args(argv)
    try:
        common = {"device": args.device, "models_dir": args.models_dir, "tracker": args.tracker, "argv": argv}
        if args.command == "train":
            path = train(args.config, args.experiments, approved_by=args.approved_by,
                         compute_approved_by=args.compute_approved_by, **common)
            print(f"run record: {path}")
        elif args.command == "evaluate":
            print(f"run record: {evaluate(args.config, args.experiments, benchmark_run=args.benchmark_run, **common)}")
        else:
            print(f"evidence entry: {write_deferred(args.out, args.reason or '', args.decided_by)}")
    except (PermissionError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
