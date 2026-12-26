"""E04 teacher trainer: config check, training set, train loop with checkpoints and resume, CT-09 / CT-11.

Story 1 proves this path on fixtures; story 2 runs it as a RunPod pod job (configs/jobs/teacher-pilot.yaml).
Labels come only from `train` (INV-3) through the split guard; checkpoints are chosen on validation only (INV-2).

Story 2 adds early stopping (`selection.patience`), the full-rung ladder gate (`train.pilot_run_id`), the focal-loss
gate (`loss.focal_after`) and a validation P-C pass (large version) on the selected checkpoint.

Story 3 adds Head 2: with `constraint` in `heads` the weak labels come from E05's constraint set
(`constraint_labels`, checked before step 1), L_constraint is masked on unlabelled rows, and the kept model scores
the frozen challenge candidates into `per_query/P-D-challenge.jsonl` (`neural_constraint_probs`, the only Head 2
gold; the weights may stay on the pod) unless `train.score_challenge` is false (B5 clean-label runs; the challenge
pairs are still excluded from training). Any head subset trains; without the ESCI head there is no P-C pass.

Usage (device-agnostic; on a pod: --device cuda):
  python -m substituterank.training.train_reranker --config configs/reranker.yaml [--device cpu|cuda]
      [--experiments experiments] [--resume experiments/<run_id>] [--approved-by <owner>] [--tracker none]
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
from transformers import AutoTokenizer

from substituterank.common.config import load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.common.seeding import seed_everything
from substituterank.compute.guard import check_ladder, check_manifest_hashes
from substituterank.data_processing.split import normalize_query, read_split_manifest
from substituterank.evaluation.classification import classification_metrics
from substituterank.evaluation.eval_data import EvalData, data_dirs
from substituterank.evaluation.protocols import (
    load_challenge_gold,
    per_query_path,
    run_pc,
    run_ranking,
    write_per_query,
)
from substituterank.evaluation.ranking import evaluate_ranking
from substituterank.models.cross_encoder import (
    base_model,
    batched,
    compute_record,
    encode,
    linear_schedule,
    load_pairs,
    optimizer_step,
    pa_lines,
    product_texts,
    resolve_device,
    serialization_version,
)
from substituterank.models.multitask_ranker import (
    CONSTRAINT_ORDER,
    LABEL_INDEX,
    LABEL_ORDER,
    MultiTaskRanker,
    balanced_batches,
    class_weights,
    constraint_loss,
    esci_loss,
    query_batches,
    rank_loss,
    teacher_scores,
    total_loss,
    write_teacher_manifest,
)
from substituterank.retrieval.train_biencoder import (
    META_FILE,
    STATE_FILE,
    Checkpoint,
    list_checkpoints,
    save_checkpoint,
)
from substituterank.training.constraint_labels import label_column, load_constraint_labels
from substituterank.training.teacher_selection import check_focal_plan, check_head2_config

CALLER = "teacher_trainer"
SYSTEM_ID = "B4"
CHECKPOINTS_DIR = "checkpoints"
IMBALANCE_OPTIONS = ("ce", "inverse_frequency", "sqrt_inverse_frequency", "balanced_sampling", "focal")
HEAD_NAMES = ("esci", "rank", "constraint")
SELECTION_METRICS = ("ndcg@10", "macro_f1")
REQUIRED = ["seed", "data_config", "evaluation_config", "models_dir", "compute.device", "compute.precision",
            "model.artifact_id", "model.base_artifact_id", "model.model_id", "model.revision", "model.max_seq_len",
            "heads", "parent_run_id", "serialization.fields", "gain_weights", "loss.imbalance", "loss.focal_gamma",
            "loss.lambda_1", "loss.lambda_2", "train.rung", "train.version_column", "train.max_pairs",
            "train.batch_size", "train.epochs", "train.max_steps", "train.lr", "train.weight_decay",
            "train.warmup_ratio", "train.max_grad_norm", "train.eval_batch_size", "train.challenge_freeze_manifest",
            "checkpoint.every_steps", "checkpoint.prune", "selection.enabled", "selection.metric"]


class TeacherConfigError(ValueError):
    """The reranker config misses a tunable or holds an invalid value; raised before any data or step."""


def check_config(cfg: dict[str, Any]) -> dict[str, Any]:
    """Every tunable must be in the config (AD-17); returns the config unchanged."""
    for dotted in REQUIRED:
        node: Any = cfg
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                raise TeacherConfigError(f"config key {dotted} is missing (AD-17: tunables have no code default)")
            node = node[part]
    w = cfg["gain_weights"]
    if not (isinstance(w, list) and len(w) == len(LABEL_ORDER) and all(isinstance(x, int | float) for x in w)):
        raise TeacherConfigError(f"gain_weights needs four numbers in label order E, S, C, I; got {w!r}")
    heads = cfg["heads"]
    if not heads or len(set(heads)) != len(heads) or set(heads) - set(HEAD_NAMES):
        raise TeacherConfigError(f"heads {heads!r}: a non-empty, duplicate-free subset of {list(HEAD_NAMES)}")
    if len(heads) == len(HEAD_NAMES) and not cfg["parent_run_id"]:
        raise TeacherConfigError("heads [esci, rank, constraint] need parent_run_id: the missing parent stage is "
                                 "esci + rank (E04-REQ-09, never three heads at once)")
    option = cfg["loss"]["imbalance"]
    if option not in IMBALANCE_OPTIONS:
        raise TeacherConfigError(f"loss.imbalance {option!r} is not one of {', '.join(IMBALANCE_OPTIONS)}")
    if option == "balanced_sampling" and int(cfg["train"]["batch_size"]) % len(LABEL_ORDER):
        raise TeacherConfigError("train.batch_size must be a multiple of 4 for balanced_sampling")
    checks = {"compute.precision": (cfg["compute"]["precision"], ("fp32", "bf16")),
              "selection.metric": (cfg["selection"]["metric"], SELECTION_METRICS),
              "train.rung": (cfg["train"]["rung"], ("smoke", "pilot", "full")),
              "train.version_column": (cfg["train"]["version_column"], ("small_version", "large_version"))}
    for key, (value, allowed) in checks.items():
        if value not in allowed:
            raise TeacherConfigError(f"{key} {value!r} is not one of {', '.join(allowed)}")
    if not isinstance(cfg["train"].get("score_challenge", True), bool):
        raise TeacherConfigError("train.score_challenge must be true or false (false: no P-D scoring of the frozen "
                                 "challenge set; the INV-10 exclusion stays)")
    patience = cfg["selection"].get("patience")
    if patience is not None and (not isinstance(patience, int) or patience < 1):
        raise TeacherConfigError(f"selection.patience {patience!r}: a positive number of validation passes or null")
    return cfg


def load_split(cfg: dict[str, Any], split: str, ledger: Path,
               select: Callable[[pd.DataFrame], pd.DataFrame] | None = None,
               caller: str = CALLER) -> tuple[pd.DataFrame, EvalData]:
    """Teacher rows of one split; a frozen split raises `FrozenSplitError` before any label is read (AD-7)."""
    version = cfg["train"]["version_column"] if split == "train" else "small_version"  # validation reads P-A lists
    return load_pairs(cfg, split, ledger, caller=caller, version_column=version, select=select)


def challenge_pairs(freeze_manifest: Path | None) -> set[tuple[str, str]]:
    """(normalized query, product_id) of every CT-16 item candidate; the freeze hash is checked."""
    if freeze_manifest is None:
        return set()
    items, _ = load_challenge_gold(freeze_manifest)
    return {(normalize_query(it["query"]), c["product_id"]) for it in items for c in it.get("candidates", [])}


def exclude_challenge(rows: pd.DataFrame, freeze_manifest: Path | None) -> tuple[pd.DataFrame, int]:
    """Drop rows whose (normalized query, product_id) is a CT-16 item candidate (INV-10); returns the count."""
    if freeze_manifest is None:
        return rows.reset_index(drop=True), 0
    banned = challenge_pairs(freeze_manifest)
    hit = np.array([(normalize_query(q), p) in banned for q, p in zip(rows["query"], rows["product_id"])], dtype=bool)
    return rows[~hit].reset_index(drop=True), int(hit.sum())


def subsample_queries(rows: pd.DataFrame, max_pairs: int | None, seed: int) -> pd.DataFrame:
    """Whole queries in seeded random order until `max_pairs` rows are reached (pilot rung)."""
    if not max_pairs or len(rows) <= max_pairs:
        return rows
    sizes = rows.groupby("query_id").size()
    order = sizes.index.to_numpy()[np.random.default_rng(seed).permutation(len(sizes))]
    keep = order[:int(np.searchsorted(np.cumsum(sizes[order].to_numpy()), max_pairs)) + 1]
    return rows[rows["query_id"].isin(set(keep))].reset_index(drop=True)


def train_step(model: MultiTaskRanker, inputs: dict, query_ids: list[str], labels: list[str], cfg: dict[str, Any],
               optimizer: Any, scheduler: Any, *, class_w: torch.Tensor | None = None, autocast: bool = False,
               constraint_labels: list[int] | None = None) -> float:
    """One optimizer step on L_total (E04-REQ-07); returns the loss. `constraint_labels`: index in
    `CONSTRAINT_ORDER` per row, −1 masked (E04-REQ-52)."""
    loss_cfg = cfg["loss"]
    with torch.autocast("cuda", dtype=torch.bfloat16, enabled=autocast):
        out = model(**inputs)
    l_esci = l_rank = l_con = None
    if out["esci_logits"] is not None:
        logits = out["esci_logits"].float()
        target = torch.tensor([LABEL_INDEX[label] for label in labels], device=logits.device)
        l_esci = esci_loss(logits, target, loss_cfg["imbalance"], weight=class_w, gamma=float(loss_cfg["focal_gamma"]))
    if out["rank"] is not None:
        l_rank = rank_loss(out["rank"].float(), query_ids, labels)
    if out["constraint_logits"] is not None:
        c = out["constraint_logits"].float()
        l_con = constraint_loss(c, torch.tensor(constraint_labels if constraint_labels is not None
                                                else [-1] * len(c), device=c.device))
    loss = total_loss(cfg["heads"], lambda_1=float(loss_cfg["lambda_1"]), lambda_2=float(loss_cfg["lambda_2"]),
                      l_esci=l_esci, l_constraint=l_con, l_rank=l_rank)
    return optimizer_step(loss, model, optimizer, scheduler, float(cfg["train"]["max_grad_norm"]))


def best_eval(evals: list[dict[str, Any]], metric: str) -> dict[str, Any] | None:
    """Highest validation value; ties keep the earlier checkpoint."""
    best = None
    for e in evals:
        if best is None or (e[metric] or 0.0) > (best[metric] or 0.0):
            best = e
    return best


def should_stop(evals: list[dict[str, Any]], metric: str, patience: int | None) -> bool:
    """Early stop (E04-REQ-39): `patience` validation passes in a row without a new best `metric`."""
    best = best_eval(evals, metric)
    return bool(patience) and best is not None and len(evals) - 1 - evals.index(best) >= int(patience)


StepFn = Callable[[MultiTaskRanker, dict, np.ndarray, Any, Any, bool], float]


@dataclass
class FitResult:
    steps: int
    losses: list[float]
    seconds_per_step: float | None
    checkpoints: list[Checkpoint]
    evals: list[dict[str, Any]]
    resumed_from_step: int | None
    model: MultiTaskRanker
    tokenizer: Any
    early_stopped_at: int | None = None


def fit(base: Path, rows: pd.DataFrame, cfg: dict[str, Any], out_dir: Path, *, device: torch.device,
        manifest: dict[str, Any], validate: Callable[[MultiTaskRanker], dict[str, Any]] | None = None,
        log: Callable[[str], None] | None = None, step_fn: StepFn | None = None) -> FitResult:
    """Train; checkpoint every N steps, at each epoch end and at the last step; resume from the last checkpoint.

    `step_fn(model, inputs, idx, optimizer, scheduler, autocast)` replaces the teacher step (E06 distillation)."""
    t, ck = cfg["train"], cfg["checkpoint"]
    seed, bs = int(cfg["seed"]), int(t["batch_size"])
    root = Path(out_dir) / CHECKPOINTS_DIR
    done = list_checkpoints(root)
    seed_everything(seed)
    model = MultiTaskRanker.load(done[-1].path) if done else MultiTaskRanker.from_base(base, cfg["heads"])
    model = model.to(device).train()
    tokenizer = AutoTokenizer.from_pretrained(str(base))
    per_epoch = len(rows) // bs
    if per_epoch < 1:
        raise ValueError(f"{len(rows)} train pairs give no full batch of {bs}")
    total = per_epoch * int(t["epochs"])
    if t["max_steps"]:
        total = min(total, int(t["max_steps"]))
    optimizer = torch.optim.AdamW(model.parameters(), lr=float(t["lr"]), weight_decay=float(t["weight_decay"]))
    scheduler = linear_schedule(optimizer, int(total * float(t["warmup_ratio"])), total)
    amp = device.type == "cuda" and cfg["compute"]["precision"] == "bf16"
    qids, labels = rows["query_id"].astype(str).tolist(), rows["esci_label"].tolist()
    queries, texts = rows["query"].tolist(), rows["text"].tolist()
    clabels = rows["constraint_label"].tolist() if "constraint_label" in rows else None
    weights = class_weights(Counter(labels), cfg["loss"]["imbalance"])
    class_w = torch.tensor(weights, dtype=torch.float32, device=device) if weights else None
    step, epoch, start, losses, evals, resumed = 0, 0, 0, [], [], None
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
    every, times, metric = int(ck["every_steps"]), [], cfg["selection"]["metric"]
    patience, stopped = cfg["selection"].get("patience"), None
    if step_fn is None:
        def step_fn(model, inputs, idx, optimizer, scheduler, autocast):  # noqa: ANN001 - the teacher step
            return train_step(model, inputs, [qids[i] for i in idx], [labels[i] for i in idx], cfg, optimizer,
                              scheduler, class_w=class_w, autocast=autocast,
                              constraint_labels=None if clabels is None else [clabels[i] for i in idx])
    try:
        for ep in range(epoch, int(t["epochs"])):
            if step >= total or stopped:
                break
            rng = np.random.default_rng([seed, ep])  # data position = (epoch, batch), so resume replays it
            batches = (balanced_batches(labels, bs, rng, per_epoch) if cfg["loss"]["imbalance"] == "balanced_sampling"
                       else query_batches(qids, bs, rng))
            for b in range(start if ep == epoch else 0, per_epoch):
                idx = batches[b]
                t0 = time.perf_counter()
                inputs = encode(tokenizer, [queries[i] for i in idx], [texts[i] for i in idx],
                                int(cfg["model"]["max_seq_len"]), device)
                losses.append(step_fn(model, inputs, idx, optimizer, scheduler, amp))
                times.append(time.perf_counter() - t0)
                step += 1
                end, last = b == per_epoch - 1, step == total
                if log and (step % 50 == 0 or step <= 5):
                    log(f"step {step}/{total} loss {losses[-1]:.4f} {np.mean(times):.3f} s/step")
                if step % every == 0 or end or last:
                    if validate is not None:
                        evals.append({"step": step, **validate(model)})
                        if log:
                            log(f"step {step} validation {evals[-1]}")
                        if should_stop(evals, metric, patience):
                            stopped = step
                    state = {"step": step, "epoch": ep + 1 if end else ep, "batch": 0 if end else b + 1,
                             "losses": losses, "evals": evals, "optimizer": optimizer.state_dict(),
                             "scheduler": scheduler.state_dict(), "rng": torch.get_rng_state()}
                    if device.type == "cuda":
                        state["cuda_rng"] = torch.cuda.get_rng_state_all()
                    save_checkpoint(root, step, end, model, tokenizer, state)
                    write_teacher_manifest(root / f"step-{step:06d}", model, {**manifest, "step": step})
                    if ck["prune"]:
                        best = best_eval(evals, metric)
                        keep = {step, best["step"] if best else step}
                        for c in list_checkpoints(root):
                            if c.step not in keep:
                                shutil.rmtree(c.path)
                if last or stopped:
                    if stopped and log:
                        log(f"early stop at step {step}: {patience} validation passes without a better {metric}")
                    break
    finally:
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        curves = [{"step": i + 1, "loss": v} for i, v in enumerate(losses)]
        (Path(out_dir) / "curves.jsonl").write_text("".join(json.dumps(c) + "\n" for c in [*curves, *evals]))
    return FitResult(step, losses, round(float(np.mean(times)), 6) if times else None, list_checkpoints(root), evals,
                     resumed, model, tokenizer, stopped)


def head_outputs(model: MultiTaskRanker, tokenizer: Any, queries: list[str], texts: list[str], max_len: int,
                 batch_size: int, device: torch.device, amp: bool) -> dict[str, np.ndarray | None]:
    """ESCI probabilities (n, 4), rank score (n,) and Head 2 probabilities (n, 3) in input order; None per
    missing head."""
    width = {"esci": len(LABEL_ORDER) if model.esci is not None else 0, "rank": int(model.rank is not None),
             "constraint": len(CONSTRAINT_ORDER) if model.constraint is not None else 0}

    def outputs(inputs: dict) -> torch.Tensor:
        with torch.autocast("cuda", dtype=torch.bfloat16, enabled=amp):
            out = model.outputs(inputs)
        return torch.cat([out[k].reshape(len(out[k]), -1) for k in width if width[k]], 1)

    out, res, at = batched(outputs, model, tokenizer, queries, texts, max_len, batch_size, device), {}, 0
    for k, w in width.items():
        res[k] = (out[:, at] if k == "rank" else out[:, at:at + w]) if w and len(out) else None
        at += w
    return res


def teacher_outputs(model: MultiTaskRanker, tokenizer: Any, queries: list[str], texts: list[str], max_len: int,
                    batch_size: int, device: torch.device, amp: bool) -> tuple[np.ndarray | None, np.ndarray | None]:
    """(ESCI probabilities (n, 4) or None, rank-head score (n,) or None) in input order."""
    out = head_outputs(model, tokenizer, queries, texts, max_len, batch_size, device, amp)
    return out["esci"], out["rank"]


def _amp(cfg: dict[str, Any], device: torch.device) -> bool:
    return device.type == "cuda" and cfg["compute"]["precision"] == "bf16"


def _probs_of(rows: pd.DataFrame, probs: np.ndarray) -> dict[tuple[str, str], list[float]]:
    return {(q, p): [round(float(x), 6) for x in pr] for q, p, pr in zip(rows["query_id"], rows["product_id"], probs)}


def evaluate_pc(model: MultiTaskRanker, tokenizer: Any, rows: pd.DataFrame, cfg: dict[str, Any],
                device: torch.device, system_id: str = SYSTEM_ID) -> tuple[dict, list[dict]]:
    """Validation P-C (large version, US): E/S/C/I and S-vs-not-S metrics, and CT-12 lines with `esci_probs`."""
    probs, rank = teacher_outputs(model, tokenizer, rows["query"].tolist(), rows["text"].tolist(),
                                  int(cfg["model"]["max_seq_len"]), int(cfg["train"]["eval_batch_size"]), device,
                                  _amp(cfg, device))
    pred = [LABEL_ORDER[i] for i in probs.argmax(1)]
    metrics = run_pc(rows, lambda _: pred)
    score_of = dict(zip(zip(rows["query_id"], rows["product_id"]), teacher_scores(probs, rank, cfg["gain_weights"])))
    probs_of = _probs_of(rows, probs)
    cands = rows.groupby("query_id", sort=True)["product_id"].apply(list).to_dict()
    lines = run_ranking("P-C", system_id, cands, lambda q, ps: sorted(
        ({"product_id": p, "product_locale": "us", "score": float(score_of[(q, p)]), "esci_probs": probs_of[(q, p)]}
         for p in ps), key=lambda it: (-it["score"], it["product_id"])))
    return metrics, lines


def evaluate_teacher(model: MultiTaskRanker, tokenizer: Any, rows: pd.DataFrame, data: EvalData,
                     cfg: dict[str, Any], eval_cfg: dict[str, Any], device: torch.device,
                     system_id: str = SYSTEM_ID) -> tuple[dict, list[dict]]:
    """Validation P-A nDCG@10 and Macro-F1 over the same judged rows; CT-12 lines carry `esci_probs`."""
    probs, rank = teacher_outputs(model, tokenizer, rows["query"].tolist(), rows["text"].tolist(),
                                  int(cfg["model"]["max_seq_len"]), int(cfg["train"]["eval_batch_size"]), device,
                                  _amp(cfg, device))
    lines, judged = pa_lines(rows, teacher_scores(probs, rank, cfg["gain_weights"]), data, system_id)
    macro_f1 = None
    if probs is not None:   # a rank-only model has no ESCI probabilities
        probs_of = _probs_of(rows, probs)
        for line in lines:
            for item in line["ranked"]:
                item["esci_probs"] = probs_of[(line["query_id"], item["product_id"])]
        pred = [LABEL_ORDER[i] for i in probs.argmax(1)]
        macro_f1 = classification_metrics(rows["esci_label"].tolist(), pred)["macro_f1"]
    metrics = {"ndcg@10": evaluate_ranking(lines, judged, eval_cfg)["metrics"]["ndcg@10"], "macro_f1": macro_f1}
    return metrics, lines


def challenge_inputs(freeze_manifest: Path, cfg: dict[str, Any]) -> tuple[list[dict], dict[str, str], dict]:
    """CT-16 items (hash-checked), the CT-05 text of every candidate and the freeze header; read before step 1."""
    items, header = load_challenge_gold(freeze_manifest)
    pids = {c["product_id"] for it in items for c in it["candidates"]}
    version = (load_config(cfg["data_config"]).get("serialization") or {}).get("version", "v1")
    texts = product_texts(data_dirs(cfg)[0], version, list(cfg["serialization"]["fields"]), pids)
    missing = sorted(pids - set(texts))
    if missing:
        raise ValueError(f"challenge candidates {missing[:5]} have no US catalog text; Head 2 cannot score them")
    return items, texts, header


def head2_lines(model: MultiTaskRanker, tokenizer: Any, challenge: tuple[list[dict], dict[str, str], dict],
                cfg: dict[str, Any], device: torch.device, system_id: str = SYSTEM_ID) -> list[dict[str, Any]]:
    """P-D CT-12 lines over the frozen challenge candidates with `neural_constraint_probs`; `score` is the candidate
    order (1 / rank, as B4 P-B lines) and `rerank_score` the teacher score when the model ranks. Head 2 is graded
    only on these (E04-REQ-61)."""
    items, texts, header = challenge
    pairs = [(it, c) for it in items for c in it["candidates"]]
    out = head_outputs(model, tokenizer, [it["query"] for it, _ in pairs], [texts[c["product_id"]] for _, c in pairs],
                       int(cfg["model"]["max_seq_len"]), int(cfg["train"]["eval_batch_size"]), device,
                       _amp(cfg, device))
    ranks = out["esci"] is not None or out["rank"] is not None
    scores = teacher_scores(out["esci"], out["rank"], cfg["gain_weights"]) if ranks else None
    at, lines = 0, []
    for it in items:
        ranked = []
        for r, c in enumerate(it["candidates"], start=1):
            ranked.append({"product_id": c["product_id"], "product_locale": "us", "rank": r, "score": 1.0 / r,
                           "rerank_score": None if scores is None else float(scores[at]),   # served-order rule
                           "neural_constraint_probs": dict(zip(CONSTRAINT_ORDER, (round(float(x), 6)
                                                                                  for x in out["constraint"][at])))})
            at += 1
        lines.append({"query_id": it["item_id"], "system_id": system_id, "protocol": "P-D", "ranked": ranked,
                      "degraded": [], **header})
    return lines


def _log(ctx: RunContext, message: str) -> None:
    print(message, file=sys.stderr, flush=True)
    ctx.log(message)


def train(cfg_path: Path, experiments: Path, *, device: str | None = None, platform: str | None = None,
          approved_by: str | None = None, resume: Path | None = None, tracker: str | None = None,
          argv: list[str] | None = None) -> Path:
    """One teacher run end to end; a CT-11 record is written whatever the outcome (E04-REQ-18)."""
    cfg = load_config(cfg_path)
    for key, value in (("device", device), ("platform", platform)):
        if value:
            cfg["compute"][key] = value  # the resolved config is hashed into the record
    check_config(cfg)
    check_head2_config(cfg)
    t, m, sel = cfg["train"], cfg["model"], cfg["selection"]
    check_ladder(t, experiments)  # E04-REQ-28: a full rung needs a pilot that improved or was explained
    if cfg["loss"]["imbalance"] == "focal":  # E04-REQ-36: weighting and sampling results come first
        earlier = [json.loads((Path(r) / "run.json").read_text()) for r in cfg["loss"].get("focal_after") or []]
        check_focal_plan(["focal"], {r["imbalance"]: r.get("validation_pc") for r in earlier})
    models_dir = Path(cfg["models_dir"])
    base = base_model(cfg, models_dir, approved_by)
    seed = int(cfg["seed"])
    seed_everything(seed)
    if cfg["compute"].get("num_threads"):
        torch.set_num_threads(int(cfg["compute"]["num_threads"]))
    dev = resolve_device(cfg["compute"]["device"])
    eval_cfg = load_config(cfg["evaluation_config"])
    ledger = Path(eval_cfg["frozen_ledger"])
    ctx = RunContext.start(experiments_root=experiments, capability="reranker",
                           name="-".join(["teacher", *cfg["heads"], t["rung"], *filter(None, [cfg.get("run_tag")])]),
                           seed=seed, config=cfg,
                           config_file=str(cfg_path), tracker=tracker or cfg.get("tracker", "none"), hardware=probe(),
                           command=[sys.executable, "-m", __spec__.name, *(argv or [])])
    if resume:
        ctx.resume(resume)
    ctx.record.update(rung=t["rung"], heads=cfg["heads"], imbalance=cfg["loss"]["imbalance"],
                      lambda_1=cfg["loss"]["lambda_1"], lambda_2=cfg["loss"]["lambda_2"],
                      gain_weights=cfg["gain_weights"], base_checkpoint_revision=m["revision"],
                      parent_run_id=cfg["parent_run_id"], splits_read=["train"], device=str(dev),
                      serialization_fields=list(cfg["serialization"]["fields"]), plan=cfg.get("plan"))
    t0 = time.monotonic()
    try:
        freeze = (t["challenge_freeze_manifest"]
                  or read_split_manifest(data_dirs(cfg)[1])["splits"]["challenge"].get("freeze_manifest"))
        counted: dict[str, int] = {}

        def select(labelled: pd.DataFrame) -> pd.DataFrame:  # before any product text is read
            kept, counted["excluded"] = exclude_challenge(labelled, Path(freeze) if freeze else None)
            return subsample_queries(kept, t["max_pairs"], seed)

        rows, data = load_split(cfg, "train", ledger, select=select)
        excluded = counted["excluded"]
        challenge = None
        if "constraint" in cfg["heads"]:   # E04-REQ-54 … REQ-56, before step 1
            if not freeze:
                raise ValueError("the constraint head needs the frozen CT-16 challenge set (INV-10 exclusion and the "
                                 "only Head 2 gold, E04-REQ-61); none is configured or published")
            spec = cfg["constraint_labels"]
            labels_rows = load_constraint_labels(spec, train_ids=set(map(str, data.query_ids)),
                                                 banned_pairs=challenge_pairs(Path(freeze)),
                                                 split_manifest_sha256=data.split_manifest_sha256)
            rows["constraint_label"] = label_column(rows, labels_rows)
            if t.get("score_challenge", True):   # false: the frozen slice is not scored (it stays excluded)
                challenge = challenge_inputs(Path(freeze), cfg)
            ctx.record["score_challenge"] = challenge is not None
            ctx.record["constraint_labels"] = {
                "producer_run": str(spec["producer_run"]), "sha256": spec["sha256"],
                "schema_version": spec["schema_version"], "n_label_rows": len(labels_rows),
                "n_labelled_train_pairs": int((rows["constraint_label"] >= 0).sum()),
                "label_counts": {CONSTRAINT_ORDER[k]: v for k, v in
                                 sorted(Counter(x for x in rows["constraint_label"] if x >= 0).items())}}
        ctx.record.update(split_manifest_sha256=data.split_manifest_sha256, n_train_pairs=len(rows),
                          n_train_queries=int(rows["query_id"].nunique()), challenge_excluded_pairs=excluded,
                          challenge_freeze_manifest=str(freeze) if freeze else None,
                          class_counts=dict(Counter(rows["esci_label"])))
        _log(ctx, f"{len(rows)} train pairs from {ctx.record['n_train_queries']} queries on {dev}; "
                  f"{excluded} challenge pairs excluded")
        upload_manifest = os.environ.get("SR_UPLOAD_MANIFEST")
        if upload_manifest:  # on a pod, stop before step 1 if any uploaded file differs from its hash
            check_manifest_hashes(Path(upload_manifest), root=Path.cwd())
            ctx.record["upload_manifest_checked"] = upload_manifest
        tokenizer = AutoTokenizer.from_pretrained(str(base))
        validate = None
        if sel["enabled"]:
            val_rows, val_data = load_split(cfg, "validation", ledger)
            ctx.record.update(splits_read=["train", "validation"], n_validation_pairs=len(val_rows),
                              n_validation_queries=len(val_data.query_ids))
            def validate(model: MultiTaskRanker) -> dict[str, Any]:
                return evaluate_teacher(model, tokenizer, val_rows, val_data, cfg, eval_cfg, dev)[0]
        manifest = {"artifact_id": m["artifact_id"], "base_checkpoint": {"model_id": m["model_id"],
                                                                         "revision": m["revision"]},
                    "run_id": ctx.record["run_id"], "split_manifest_sha256": data.split_manifest_sha256,
                    "serialization_version": serialization_version(cfg),
                    "serialization_fields": list(cfg["serialization"]["fields"]), "max_seq_len": int(m["max_seq_len"]),
                    "gain_weights": cfg["gain_weights"], "imbalance": cfg["loss"]["imbalance"],
                    "download_approved_by": approved_by or (cfg.get("downloads") or {}).get("approved_by")}
        result = fit(base, rows, cfg, ctx.run_dir, device=dev, manifest=manifest, validate=validate,
                     log=lambda msg: _log(ctx, msg))
        ctx.record.update(seconds_per_step=result.seconds_per_step, n_steps=result.steps,
                          resumed_from_step=result.resumed_from_step, curves_file=str(ctx.run_dir / "curves.jsonl"),
                          first_loss=result.losses[0], final_loss=result.losses[-1],
                          early_stopped_at_step=result.early_stopped_at)
        if not sel["enabled"]:
            ctx.record.update(selected_checkpoint=None,
                              selection_reason="selection.enabled: false (smoke rung, TRAINING_PLAN §8.1)")
            if cfg["heads"] == ["constraint"]:   # Head 2 alone keeps its last step: no validation gold
                ctx.record["selection_reason"] = ("selection.enabled: false: last step kept (no validation gold for "
                                                  "Head 2 alone; graded on the challenge set, E04-REQ-61)")
            if challenge:
                ctx.record["per_query_pd"] = str(_write_pd(ctx, result.model, tokenizer, challenge, cfg, dev))
            return _finish(ctx, cfg, dev, t0, "success", {"losses": result.losses})
        best = best_eval(result.evals, sel["metric"])
        assert best is not None
        chosen = Path(ctx.run_dir) / CHECKPOINTS_DIR / f"step-{best['step']:06d}"
        reason = (f"max validation P-A {sel['metric']} over {len(result.evals)} checkpoints "
                  f"(step-{best['step']:06d}, {best[sel['metric']] or 0.0:.6f})")
        art = models_dir / m["artifact_id"]
        shutil.rmtree(art, ignore_errors=True)
        art.mkdir(parents=True)
        for f in chosen.iterdir():
            if f.name not in (STATE_FILE, META_FILE, "MANIFEST.json"):
                shutil.copy2(f, art / f.name)
        model = MultiTaskRanker.load(chosen).to(dev)
        metrics, lines = evaluate_teacher(model, tokenizer, val_rows, val_data, cfg, eval_cfg, dev)
        art_manifest = write_teacher_manifest(art, model, {**manifest, "selected_step": best["step"],
                                                           "selection_reason": reason})
        pq = write_per_query(per_query_path(ctx.run_dir, "P-A", "validation"), lines)
        shutil.copy2(art / "MANIFEST.json", ctx.run_dir / "MANIFEST.json")  # pulled back even when weights stay
        pc, pc_path = None, None
        if model.esci is not None:
            pc_rows, _ = load_pairs(cfg, "validation", ledger, caller=CALLER, version_column="large_version")
            pc, pc_lines = evaluate_pc(model, tokenizer, pc_rows, cfg, dev)
            pc_path = write_per_query(per_query_path(ctx.run_dir, "P-C", "validation"), pc_lines)
        if challenge:
            ctx.record["per_query_pd"] = str(_write_pd(ctx, model, tokenizer, challenge, cfg, dev))
        first = result.evals[0][sel["metric"]] or 0.0
        ctx.record.update(selected_checkpoint=f"{m['artifact_id']}@step-{best['step']:06d}", selection_reason=reason,
                          validation_metrics={f"step-{e['step']:06d}": e for e in result.evals},
                          per_query_outputs=str(pq), per_query_pc=str(pc_path) if pc_path else None,
                          model_dir=str(art), model_artifact_id=m["artifact_id"],
                          validation_pc={k: pc[k] for k in ("macro_f1", "micro_f1", "task3_macro_f1",
                                                            "task3_micro_f1", "n_pairs")} if pc else None)
        outcome = "improved" if (best[sel["metric"]] or 0.0) > first else "flat"
        return _finish(ctx, cfg, dev, t0, outcome, {"validation_pa": metrics, "validation_pc": pc,
                                                    "model_manifest": art_manifest})
    except BaseException as exc:  # a killed run still leaves a record
        _log(ctx, f"failed: {exc!r}")
        _finish(ctx, cfg, dev, t0, "failed")
        raise


def _write_pd(ctx: RunContext, model: MultiTaskRanker, tokenizer: Any, challenge: tuple, cfg: dict[str, Any],
              dev: torch.device) -> Path:
    return write_per_query(per_query_path(ctx.run_dir, "P-D", "challenge"),
                           head2_lines(model, tokenizer, challenge, cfg, dev))


def _finish(ctx: RunContext, cfg: dict[str, Any], dev: torch.device, t0: float, outcome: str,
            metrics: dict | None = None) -> Path:
    ctx.run_dir.mkdir(parents=True, exist_ok=True)
    ctx.record["compute"] = compute_record(cfg, dev, time.monotonic() - t0, cfg["compute"].get("approved_by"))
    return ctx.finish(outcome=outcome, metrics=metrics)


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", type=Path, default=Path("configs/reranker.yaml"))
    parser.add_argument("--experiments", type=Path, default=Path("experiments"))
    parser.add_argument("--device", default=None, help="cpu, cuda or auto (default: compute.device)")
    parser.add_argument("--platform", default=None, help="local or runpod (default: compute.platform)")
    parser.add_argument("--resume", type=Path, default=None, help="run folder whose last checkpoint to resume")
    parser.add_argument("--approved-by", default=None, help="owner approval of the base download (INV-24)")
    parser.add_argument("--tracker", default=None)
    args = parser.parse_args(argv)
    try:
        path = train(args.config, args.experiments, device=args.device, platform=args.platform,
                     approved_by=args.approved_by, resume=args.resume, tracker=args.tracker, argv=argv)
    except (PermissionError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"run record: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
