"""E05 story 4 extractor trainer: config check, training lines, train loop with checkpoints and resume, CT-09 / CT-11.

Usage (device-agnostic; CPU is the planned platform, D-013):
  python -m substituterank.constraints.train_extractor --config configs/extractor.yaml [--device cpu|cuda]
      [--platform local|runpod] [--experiments experiments] [--resume experiments/<run_id>] [--approved-by <owner>]

Training lines (TRAINING_PLAN §6.4): the rule extractor's spans on CT-04 `train` queries and on one judged US
title per train query (weak labels), plus the owner's `training_files` (LLM drafts allowed here only, E05-REQ-74)
and, where O-06 approves, MAVE rows minus unseen-test ASINs (INV-4). Challenge queries and candidates are dropped
(INV-10). The checkpoint is chosen on the validation portion of the held-out annotations (INV-2).
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import torch
from transformers import AutoTokenizer

from substituterank.common.config import load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.common.seeding import seed_everything
from substituterank.constraints import extraction_eval as ee
from substituterank.constraints.challenge import check_no_llm_drafts, read_jsonl, read_parquet
from substituterank.constraints.freeze import challenge_pairs
from substituterank.constraints.neural_extractor import (
    IGNORE,
    OPERATOR_ORDER,
    POLARITIES,
    ROLE,
    ROLES,
    NeuralExtractor,
    TokenTagger,
    encode_words,
    tag_vocab,
    word_labels,
    words,
)
from substituterank.constraints.product_rules import extract_product_rules
from substituterank.constraints.query_rules import normalize_query, parse_query
from substituterank.constraints.schema import load_registry
from substituterank.data_processing.leakage import check_unseen_products
from substituterank.data_processing.split import normalize_query as split_key
from substituterank.data_processing.split import read_split_manifest
from substituterank.data_processing.text_normalize import normalize_text
from substituterank.evaluation.eval_data import data_dirs
from substituterank.evaluation.guard import load_split_ids
from substituterank.models.cross_encoder import (
    base_model,
    compute_record,
    linear_schedule,
    optimizer_step,
    resolve_device,
)
from substituterank.retrieval.manifests import sha256_file, write_manifest
from substituterank.retrieval.train_biencoder import STATE_FILE, Checkpoint, list_checkpoints, save_checkpoint
from substituterank.training.train_reranker import best_eval

CALLER = "extractor_trainer"
CHECKPOINTS_DIR = "checkpoints"
METRIC = "pooled_micro_f1"
REQUIRED = ["seed", "data_config", "models_dir", "extraction_annotations", "challenge_root", "training_files",
            "compute.device", "compute.num_threads", "model.artifact_id", "model.base_artifact_id", "model.model_id",
            "model.revision", "model.max_seq_len", "train.max_lines_per_side", "train.empty_share",
            "train.batch_size", "train.epochs", "train.max_steps", "train.lr", "train.weight_decay",
            "train.warmup_ratio", "train.max_grad_norm", "checkpoint.every_steps", "selection.enabled",
            "selection.validation_fraction", "mave.enabled", "mave.path"]


class ExtractorConfigError(ValueError):
    """The extractor config misses a tunable or leaves the backbone unpinned; raised before any download."""


def check_config(cfg: dict[str, Any]) -> dict[str, Any]:
    for dotted in REQUIRED:
        node: Any = cfg
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                raise ExtractorConfigError(f"config key {dotted} is missing (AD-17: tunables have no code default)")
            node = node[part]
    m = cfg["model"]
    if not m["revision"]:
        raise ExtractorConfigError("config key model.revision is empty: pin the base checkpoint (E05-REQ-73)")
    if not m.get("model_dir") and not re.fullmatch(r"[0-9a-f]{40}", str(m["revision"])):
        raise ExtractorConfigError(f"model.revision {m['revision']!r} must be a 40-hex Hub commit before a download")
    return cfg


# --- training lines ----------------------------------------------------------------------------------------------

def query_line(qid: str, query: str) -> dict[str, Any]:
    text = normalize_query(query)
    parsed = parse_query(text)
    spans = [{"attribute": c["attribute"], "start": c["span"][0], "end": c["span"][1], "operator": c["operator"],
              "polarity": "negative" if c["value"] is False or c["operator"] == "!=" else "positive"}
             for c in parsed["constraints"] + parsed["preferences"]]
    return {"side": "query", "id": f"q{qid}", "text": text, "spans": spans, "origin": "rules"}


def title_line(pid: str, title: Any) -> dict[str, Any]:
    text = normalize_text(title) or ""
    spans = [{"attribute": r["attribute"], "start": r["evidence_span"][0], "end": r["evidence_span"][1],
              "operator": "=", "polarity": "negative" if r["value"] is False else "positive"}
             for r in extract_product_rules({"product_title": text})]
    return {"side": "product", "id": pid, "text": text, "spans": spans, "origin": "rules"}


def keep_lines(lines: list[dict[str, Any]], max_lines: int, empty_share: float, seed: int) -> list[dict[str, Any]]:
    """Up to `max_lines` lines with spans, plus span-less lines so they make `empty_share` of the kept set."""
    rng = np.random.default_rng(seed)
    spanned = [lines[i] for i in rng.permutation(len(lines)) if lines[i]["spans"]][:max_lines]
    empty = [lines[i] for i in rng.permutation(len(lines)) if not lines[i]["spans"]]
    n_empty = int(round(len(spanned) * empty_share / (1.0 - empty_share))) if empty_share < 1 else len(empty)
    return spanned + empty[:n_empty]


def mave_lines(spec: dict[str, Any], unseen_ids: set[str]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """E05-REQ-75 (INV-4). `spec.path`: MAVE rows mapped to this schema, `{id: ASIN, text, spans}`; mapping MAVE's
    keys follows the O-06 decision. Disabled: the file is never opened."""
    if not spec.get("enabled"):
        return [], {"enabled": False}
    rows = read_jsonl(Path(spec["path"]))
    kept = [r for r in rows if r["id"] not in unseen_ids]
    check_unseen_products(unseen_ids, mave_asins=[r["id"] for r in kept])
    lines = [{"side": "product", "id": r["id"], "text": r["text"], "spans": r["spans"], "origin": "mave"} for r in kept]
    return (lines,
            {"enabled": True, "path": str(spec["path"]), "sha256": sha256_file(Path(spec["path"])),
             "n_rows": len(rows), "n_dropped_unseen": len(rows) - len(kept)})


def owner_lines(paths: list[str]) -> list[dict[str, Any]]:
    """Annotated training files (held-out sheet format; `operator` / `polarity` per span optional)."""
    out = []
    for p in paths:
        out += [{**ln, "spans": ee.resolve_spans(ln), "origin": ln.get("origin", "owner")}
                for ln in read_jsonl(Path(p)) if ln.get("annotated")]
    return out


def training_lines(cfg: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any], str]:
    """(lines, stats, split manifest hash); reads only `train` queries through the split guard (INV-3)."""
    processed, manifest_path = data_dirs(cfg)
    manifest = read_split_manifest(manifest_path)
    t, seed = cfg["train"], int(cfg["seed"])
    ids = [int(q) for q in load_split_ids(manifest_path, "train", caller=CALLER)]
    ex = read_parquet(processed / "examples.parquet", ["query_id", "query", "product_id", "product_locale"],
                      "query_id", ids)
    ex = ex[ex["product_locale"] == "us"].sort_values(["query_id", "product_id"])
    banned, _ = challenge_pairs(Path(cfg["challenge_root"]))
    banned_q, banned_p = {q for q, _ in banned}, {p for _, p in banned}
    ex = ex[~ex["query"].map(split_key).isin(banned_q) & ~ex["product_id"].isin(banned_p)]   # INV-10
    queries = ex.drop_duplicates("query_id")
    titles = read_parquet(processed / "products.parquet", ["product_id", "product_locale", "product_title"],
                          "product_id", sorted(set(queries["product_id"])))
    titles = titles[titles["product_locale"] == "us"]
    q_lines = list({ln["text"]: ln for ln in (query_line(str(q), text) for q, text in
                                              zip(queries["query_id"], queries["query"]))}.values())
    p_lines = [title_line(p, title) for p, title in zip(titles["product_id"], titles["product_title"])]
    lines = (keep_lines(q_lines, int(t["max_lines_per_side"]), float(t["empty_share"]), seed)
             + keep_lines(p_lines, int(t["max_lines_per_side"]), float(t["empty_share"]), seed))
    unseen = set((manifest_path.parent / manifest["unseen_product_ids_file"]).read_text().split())
    check_unseen_products(unseen, training_product_ids=[ln["id"] for ln in lines if ln["side"] == "product"])
    extra, mave = owner_lines(cfg["training_files"]), mave_lines(cfg["mave"], unseen)
    lines += extra + mave[0]
    stats = {"n_train_queries": int(queries["query_id"].nunique()), "n_query_lines": len(q_lines),
             "n_title_lines": len(p_lines), "n_lines": len(lines), "n_owner_lines": len(extra), "mave": mave[1],
             "n_lines_with_spans": sum(bool(ln["spans"]) for ln in lines),
             "challenge_queries_banned": len(banned_q), "challenge_products_banned": len(banned_p)}
    return lines, stats, manifest["split_manifest_sha256"]


def validation_lines(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """The validation portion of the annotated held-out file (no `llm_draft` row, E05-REQ-74)."""
    path = Path(cfg["extraction_annotations"])
    if not path.is_file():
        raise FileNotFoundError(f"{path}: selection needs the owner's annotated held-out file (E05-REQ-50)")
    check_no_llm_drafts(path)
    frac = float(cfg["selection"]["validation_fraction"])
    lines = [ln for ln in read_jsonl(path) if ln.get("annotated") and ee.portion(ln["id"], frac) == "validation"]
    if not lines:
        raise ValueError(f"{path}: no annotated line falls in the validation portion")
    return lines


# --- train loop --------------------------------------------------------------------------------------------------

def _labels(lines: list[dict[str, Any]], tags: list[str]) -> list[tuple[list, tuple]]:
    out = []
    for ln in lines:
        ws = words(ln["text"])
        out.append((ws, word_labels(ws, ln["spans"], tags)))
    return out


def _target(rows: list[tuple[list, tuple]], k: int, first: torch.Tensor) -> torch.Tensor:
    t = torch.full(first.shape, IGNORE, dtype=torch.long)
    for b, (_, labels) in enumerate(rows):
        t[b, :len(labels[k])] = torch.tensor(labels[k], dtype=torch.long)
    return t.to(first.device).masked_fill(first < 0, IGNORE)


def train_step(model: TokenTagger, inputs: dict, first: torch.Tensor, rows: list[tuple[list, tuple]], optimizer: Any,
               scheduler: Any, max_grad_norm: float) -> float:
    """One step on L = CE(tag) + CE(operator) + CE(polarity), word level, IGNORE masked."""
    ce = torch.nn.CrossEntropyLoss(ignore_index=IGNORE)
    logits = model(inputs, first)
    losses = []
    for k, x in enumerate(logits):
        target = _target(rows, k, first)
        if (target != IGNORE).any():
            losses.append(ce(x.float().reshape(-1, x.size(-1)), target.reshape(-1)))
    return optimizer_step(torch.stack(losses).sum(), model, optimizer, scheduler, max_grad_norm)


@dataclass
class FitResult:
    steps: int
    losses: list[float]
    seconds_per_step: float | None
    checkpoints: list[Checkpoint]
    evals: list[dict[str, Any]]
    resumed_from_step: int | None
    model: TokenTagger
    tokenizer: Any


def write_extractor_manifest(directory: Path, tags: list[str], fields: dict[str, Any]) -> dict[str, Any]:
    """CT-09: role, label orders, heads, precision, backend and the SHA-256 of every file."""
    files = sorted(p for p in Path(directory).rglob("*") if p.is_file() and p.name != "MANIFEST.json")
    manifest = {**fields, "role": ROLE, "roles": ROLES, "label_order": tags, "operator_order": OPERATOR_ORDER,
                "polarity_order": list(POLARITIES), "heads": ["tag", "operator", "polarity"], "precision": "fp32",
                "backend": "pytorch",
                "files": [{"name": str(p.relative_to(directory)), "sha256": sha256_file(p)} for p in files]}
    write_manifest(Path(directory), manifest)
    return manifest


def fit(base: Path, lines: list[dict[str, Any]], cfg: dict[str, Any], out_dir: Path, *, device: torch.device,
        manifest: dict[str, Any], validate: Callable[[TokenTagger, Any], dict[str, Any]] | None = None,
        log: Callable[[str], None] | None = None) -> FitResult:
    """Train; checkpoint every N steps, at each epoch end and at the last step; resume from the last checkpoint."""
    t, every = cfg["train"], int(cfg["checkpoint"]["every_steps"])
    seed, bs, max_len = int(cfg["seed"]), int(t["batch_size"]), int(cfg["model"]["max_seq_len"])
    root = Path(out_dir) / CHECKPOINTS_DIR
    done = list_checkpoints(root)
    tags = tag_vocab(load_registry())
    seed_everything(seed)
    model = (TokenTagger.load(done[-1].path) if done else TokenTagger.from_base(base, tags)).to(device).train()
    tokenizer = AutoTokenizer.from_pretrained(str(base))
    rows = _labels(lines, tags)
    per_epoch = len(rows) // bs
    if per_epoch < 1:
        raise ValueError(f"{len(rows)} training lines give no full batch of {bs}")
    total = per_epoch * int(t["epochs"])
    total = min(total, int(t["max_steps"])) if t["max_steps"] else total
    optimizer = torch.optim.AdamW(model.parameters(), lr=float(t["lr"]), weight_decay=float(t["weight_decay"]))
    scheduler = linear_schedule(optimizer, int(total * float(t["warmup_ratio"])), total)
    step, epoch, start, losses, evals, resumed, times = 0, 0, 0, [], [], None, []
    if done:
        state = torch.load(done[-1].path / STATE_FILE, map_location="cpu", weights_only=True)
        optimizer.load_state_dict(state["optimizer"])
        scheduler.load_state_dict(state["scheduler"])
        torch.set_rng_state(state["rng"])
        if device.type == "cuda" and "cuda_rng" in state:
            torch.cuda.set_rng_state_all(state["cuda_rng"])
        step, epoch, start, losses, evals = (state["step"], state["epoch"], state["batch"], list(state["losses"]),
                                             list(state["evals"]))
        resumed = step
        if log:
            log(f"resumed_from_step: {resumed}")
    try:
        for ep in range(epoch, int(t["epochs"])):
            if step >= total:
                break
            order = np.random.default_rng([seed, ep]).permutation(len(rows))   # (epoch, batch) fixes the data
            for b in range(start if ep == epoch else 0, per_epoch):
                batch = [rows[i] for i in order[b * bs:(b + 1) * bs]]
                t0 = time.perf_counter()
                inputs, first = encode_words(tokenizer, [ws for ws, _ in batch], max_len, device)
                losses.append(train_step(model, inputs, first, batch, optimizer, scheduler, float(t["max_grad_norm"])))
                times.append(time.perf_counter() - t0)
                step += 1
                end, last = b == per_epoch - 1, step == total
                if log and (step % 50 == 0 or step <= 5):
                    log(f"step {step}/{total} loss {losses[-1]:.4f} {np.mean(times):.3f} s/step")
                if step % every == 0 or end or last:
                    if validate is not None:
                        evals.append({"step": step, **validate(model, tokenizer)})
                        if log:
                            log(f"step {step} validation {evals[-1]}")
                    state = {"step": step, "epoch": ep + 1 if end else ep, "batch": 0 if end else b + 1,
                             "losses": losses, "evals": evals, "optimizer": optimizer.state_dict(),
                             "scheduler": scheduler.state_dict(), "rng": torch.get_rng_state()}
                    if device.type == "cuda":
                        state["cuda_rng"] = torch.cuda.get_rng_state_all()
                    save_checkpoint(root, step, end, model, tokenizer, state)
                    write_extractor_manifest(root / f"step-{step:06d}", tags, {**manifest, "step": step})
                if last:
                    break
    finally:
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        curves = [{"step": i + 1, "loss": v} for i, v in enumerate(losses)]
        (Path(out_dir) / "curves.jsonl").write_text("".join(json.dumps(c) + "\n" for c in [*curves, *evals]))
    return FitResult(step, losses, round(float(np.mean(times)), 6) if times else None, list_checkpoints(root), evals,
                     resumed, model, tokenizer)


def validator(cfg: dict[str, Any], lines: list[dict[str, Any]], device: torch.device
              ) -> Callable[[TokenTagger, Any], dict[str, Any]]:
    """Validation-portion micro span F1 (per side and pooled) of the model in training."""
    def validate(model: TokenTagger, tokenizer: Any) -> dict[str, Any]:
        was = model.training
        neural = NeuralExtractor(model, tokenizer, max_len=cfg["model"]["max_seq_len"], version="in-training",
                                 device=device)
        out = ee.score(lines, ee.side_fns(neural), "-", 1.0)["validation"]
        model.train(was)
        return {METRIC: out[METRIC], "micro_f1": out["micro_f1"]}
    return validate


def _log(ctx: RunContext, message: str) -> None:
    print(message, file=sys.stderr, flush=True)
    ctx.log(message)


def train(cfg_path: Path, experiments: Path, *, device: str | None = None, platform: str | None = None,
          approved_by: str | None = None, resume: Path | None = None, argv: list[str] | None = None) -> Path:
    """One extractor run end to end; a CT-11 record is written whatever the outcome."""
    cfg = load_config(cfg_path)
    for key, value in (("device", device), ("platform", platform)):
        if value:
            cfg["compute"][key] = value
    check_config(cfg)   # before any download (E05-REQ-73)
    m, models_dir, seed = cfg["model"], Path(cfg["models_dir"]), int(cfg["seed"])
    base = base_model(cfg, models_dir, approved_by)
    seed_everything(seed)
    if cfg["compute"]["num_threads"]:
        torch.set_num_threads(int(cfg["compute"]["num_threads"]))
    dev = resolve_device(cfg["compute"]["device"])
    ctx = RunContext.start(experiments_root=experiments, capability="constraints", name="neural-extractor", seed=seed,
                           config=cfg, config_file=str(cfg_path), tracker="none", hardware=probe(),
                           command=[sys.executable, "-m", __spec__.name, *(argv or [])])
    if resume:
        ctx.run_dir = Path(resume)
        ctx.record["run_id"] = ctx.run_dir.name
    ctx.record.update(base_checkpoint_revision=m["revision"], device=str(dev), splits_read=["train"])
    t0 = time.monotonic()
    try:
        lines, stats, split_sha = training_lines(cfg)
        ctx.record.update(split_manifest_sha256=split_sha, training_set=stats)
        _log(ctx, f"{len(lines)} training lines ({stats['n_lines_with_spans']} with spans) on {dev}")
        validate = None
        if cfg["selection"]["enabled"]:
            val = validation_lines(cfg)
            ctx.record.update(splits_read=["train", "validation"], n_validation_lines=len(val),
                              heldout_sha256=sha256_file(Path(cfg["extraction_annotations"])))
            validate = validator(cfg, val, dev)
        manifest = {"artifact_id": m["artifact_id"], "base_checkpoint": {"model_id": m["model_id"],
                                                                         "revision": m["revision"]},
                    "run_id": ctx.record["run_id"], "split_manifest_sha256": split_sha,
                    "serialization_version": "normalized-text", "max_seq_len": int(m["max_seq_len"]),
                    "download_approved_by": approved_by or (cfg.get("downloads") or {}).get("approved_by")}
        result = fit(base, lines, cfg, ctx.run_dir, device=dev, manifest=manifest, validate=validate,
                     log=lambda msg: _log(ctx, msg))
        ctx.record.update(seconds_per_step=result.seconds_per_step, n_steps=result.steps,
                          resumed_from_step=result.resumed_from_step, curves_file=str(ctx.run_dir / "curves.jsonl"),
                          first_loss=result.losses[0], final_loss=result.losses[-1])
        chosen = result.checkpoints[-1]
        reason = "selection.enabled: false: last step kept (smoke rung, TRAINING_PLAN §8.1)"
        if validate is not None:
            best = best_eval(result.evals, METRIC)
            chosen = next(c for c in result.checkpoints if c.step == best["step"])
            reason = (f"max validation-portion {METRIC} over {len(result.evals)} checkpoints "
                      f"(step-{best['step']:06d}, {best[METRIC]:.6f})")
            ctx.record["validation_metrics"] = {f"step-{e['step']:06d}": e for e in result.evals}
        art = models_dir / m["artifact_id"]
        shutil.rmtree(art, ignore_errors=True)
        shutil.copytree(chosen.path, art, ignore=shutil.ignore_patterns(STATE_FILE, "checkpoint.json", "MANIFEST.json"))
        art_manifest = write_extractor_manifest(art, tag_vocab(load_registry()),
                                                {**manifest, "selected_step": chosen.step, "selection_reason": reason})
        shutil.copy2(art / "MANIFEST.json", ctx.run_dir / "MANIFEST.json")
        ctx.record.update(selected_checkpoint=f"{m['artifact_id']}@step-{chosen.step:06d}", selection_reason=reason,
                          model_dir=str(art), model_artifact_id=m["artifact_id"])
        return _finish(ctx, cfg, dev, t0, "success", {"losses": result.losses, "evals": result.evals,
                                                      "model_manifest": art_manifest})
    except BaseException as exc:  # a killed run still leaves a record
        _log(ctx, f"failed: {exc!r}")
        _finish(ctx, cfg, dev, t0, "failed")
        raise


def _finish(ctx: RunContext, cfg: dict[str, Any], dev: torch.device, t0: float, outcome: str,
            metrics: dict | None = None) -> Path:
    ctx.run_dir.mkdir(parents=True, exist_ok=True)
    ctx.record["compute"] = compute_record(cfg, dev, time.monotonic() - t0, cfg["compute"].get("approved_by"))
    return ctx.finish(outcome=outcome, metrics=metrics)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", type=Path, default=Path("configs/extractor.yaml"))
    parser.add_argument("--experiments", type=Path, default=Path("experiments"))
    parser.add_argument("--device", default=None)
    parser.add_argument("--platform", default=None)
    parser.add_argument("--resume", type=Path, default=None)
    parser.add_argument("--approved-by", default=None, help="owner approval of the base download (INV-24)")
    args = parser.parse_args(argv)
    try:
        path = train(args.config, args.experiments, device=args.device, platform=args.platform,
                     approved_by=args.approved_by, resume=args.resume, argv=argv)
    except (PermissionError, ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"run record: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
