"""E06 B7 distillation: the MiniLM cross-encoder student learns the CT-17 teacher scores (TRAINING_PLAN §7).

Objectives on the ESCI head: KD (1 − α)·CE(y, p_S) + α·T²·KL(p_T ‖ p_S) (E06-REQ-25), MSE on the logits
(REQ-26), and MarginMSE on same-query pairs, comparing the student's Σ wₖ·pₖ with the teacher's rank score
(REQ-27). The loop is the teacher trainer's `fit` with a distillation step, so checkpoints and resume are the same
code (REQ-34). Each (objective, α, T) candidate trains on train rows; candidate and checkpoint are chosen by
validation P-A nDCG@10 (REQ-31, INV-2). A cache that does not match the config is refused before any step.

Usage (device-agnostic; on a pod: --device cuda --platform runpod):
  python -m substituterank.training.distill --config configs/distill.yaml [--device cpu|cuda]
      [--platform local|runpod] [--experiments experiments] [--resume experiments/<run_id>] [--approved-by <owner>]
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
from torch.nn import functional as F  # noqa: N812
from transformers import AutoTokenizer

from substituterank.common.config import load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.common.seeding import seed_everything
from substituterank.compute.guard import check_manifest_hashes
from substituterank.data_processing.split import read_split_manifest
from substituterank.evaluation.distill_metrics import okr9_thresholds, per_query_ndcg, retention
from substituterank.evaluation.eval_data import EvalData, data_dirs
from substituterank.evaluation.protocols import judged_lists, per_query_path, read_per_query, write_per_query
from substituterank.models.cross_encoder import base_model, optimizer_step, resolve_device, serialization_version
from substituterank.models.multitask_ranker import (
    LABEL_INDEX,
    STUDENT_ROLE,
    MultiTaskRanker,
    write_teacher_manifest,
)
from substituterank.retrieval.train_biencoder import META_FILE, STATE_FILE
from substituterank.training import train_reranker as tr
from substituterank.training.teacher_cache import CacheMismatch, CacheRowError, read_cache

CALLER = "distill_trainer"
SYSTEM_ID = "B7"
OBJECTIVES = ("kd", "mse", "margin_mse")
FitResult = tr.FitResult
__all__ = ["CacheMismatch", "Candidate", "FitResult", "fit_candidate", "kd_loss", "margin_mse_loss", "mse_loss",
           "train"]


def kd_loss(student: torch.Tensor, teacher: torch.Tensor, target: torch.Tensor, *, alpha: float,
            temperature: float) -> torch.Tensor:
    """(1 − α)·CE(y, p_S) + α·T²·KL(p_T ‖ p_S), both distributions at temperature T, KL averaged per row."""
    ce = F.cross_entropy(student, target)
    kl = F.kl_div(F.log_softmax(student / temperature, -1), F.softmax(teacher / temperature, -1),
                  reduction="batchmean")
    return (1 - alpha) * ce + alpha * temperature ** 2 * kl


def mse_loss(student: torch.Tensor, teacher: torch.Tensor) -> torch.Tensor:
    return F.mse_loss(student, teacher)


def margin_mse_loss(s_pos: torch.Tensor, s_neg: torch.Tensor, t_pos: torch.Tensor, t_neg: torch.Tensor) -> torch.Tensor:
    """mean [(s_S⁺ − s_S⁻) − (s_T⁺ − s_T⁻)]²."""
    return ((s_pos - s_neg) - (t_pos - t_neg)).pow(2).mean()


@dataclass(frozen=True)
class Candidate:
    objective: str
    alpha: float | None
    temperature: float | None

    @property
    def name(self) -> str:
        return f"kd-a{self.alpha:g}-t{self.temperature:g}" if self.objective == "kd" else self.objective

    def fields(self) -> dict[str, Any]:
        return {"objective": self.objective, "alpha": self.alpha, "temperature": self.temperature}


def candidates(d: dict[str, Any]) -> list[Candidate]:
    """kd once per (α, T); mse and margin_mse once each, in config order."""
    out: list[Candidate] = []
    for objective in d["objectives"]:
        if objective == "kd":
            out += [Candidate("kd", float(a), float(t)) for a in d["alpha"] for t in d["temperature"]]
        else:
            out.append(Candidate(objective, None, None))
    return out


def check_distill(cfg: dict[str, Any]) -> dict[str, Any]:
    """The teacher-trainer keys plus the distillation keys (AD-17); raises `TeacherConfigError`."""
    tr.check_config(cfg)
    for dotted in ("teacher.artifact_dir", "teacher.artifact_id", "teacher.batch_size", "teacher.per_query_validation",
                   "cache.dir", "cache.sha256", "cache.max_pairs", "distill.objectives", "distill.alpha",
                   "distill.temperature"):
        section, key = dotted.split(".")
        if key not in (cfg.get(section) or {}):
            raise tr.TeacherConfigError(f"config key {dotted} is missing (AD-17: tunables have no code default)")
    d = cfg["distill"]
    if not d["objectives"] or set(d["objectives"]) - set(OBJECTIVES):
        raise tr.TeacherConfigError(f"distill.objectives {d['objectives']!r}: a non-empty subset of {OBJECTIVES}")
    if "kd" in d["objectives"] and not (d["alpha"] and d["temperature"]
                                        and all(0 <= a <= 1 for a in d["alpha"])
                                        and all(t > 0 for t in d["temperature"])):
        raise tr.TeacherConfigError("kd needs alpha values in [0, 1] and temperatures > 0")
    if cfg["heads"] != ["esci"]:
        raise tr.TeacherConfigError("the student carries the ESCI head only (CT-17 caches ESCI logits)")
    return cfg


def load_split(cfg: dict[str, Any], split: str, ledger: Path,
               select: Callable[[pd.DataFrame], pd.DataFrame] | None = None) -> tuple[pd.DataFrame, EvalData]:
    """Labelled rows of one split; a frozen split raises `FrozenSplitError` before any label is read (AD-7)."""
    return tr.load_split(cfg, split, ledger, select=select, caller=CALLER)


def margin_pairs(query_ids: list[str], teacher_rank: list[float]) -> list[tuple[int, int]]:
    """(higher, lower) row pairs of one query where the teacher's rank scores differ."""
    return [(i, j) for i, (qi, ti) in enumerate(zip(query_ids, teacher_rank))
            for j, (qj, tj) in enumerate(zip(query_ids, teacher_rank)) if qi == qj and ti > tj]


def distill_loss(logits: torch.Tensor, t_logits: torch.Tensor, t_rank: torch.Tensor, target: torch.Tensor,
                 query_ids: list[str], cand: Candidate, weights: torch.Tensor) -> torch.Tensor:
    if cand.objective == "kd":
        return kd_loss(logits, t_logits, target, alpha=float(cand.alpha), temperature=float(cand.temperature))
    if cand.objective == "mse":
        return mse_loss(logits, t_logits)
    pairs = margin_pairs(query_ids, t_rank.tolist())
    if not pairs:  # a batch without a same-query pair: zero loss that still has a graph
        return logits.sum() * 0.0
    score = torch.softmax(logits, -1) @ weights
    pos, neg = torch.tensor(pairs, device=logits.device).T
    return margin_mse_loss(score[pos], score[neg], t_rank[pos], t_rank[neg])


def distill_step(model: MultiTaskRanker, inputs: dict, t_logits: torch.Tensor, t_rank: torch.Tensor,
                 target: torch.Tensor, query_ids: list[str], cand: Candidate, weights: torch.Tensor, optimizer: Any,
                 scheduler: Any, *, max_grad_norm: float, autocast: bool = False) -> float:
    """One optimizer step on the candidate's distillation loss; returns the loss."""
    with torch.autocast("cuda", dtype=torch.bfloat16, enabled=autocast):
        out = model(**inputs)
    loss = distill_loss(out["esci_logits"].float(), t_logits, t_rank, target, query_ids, cand, weights)
    return optimizer_step(loss, model, optimizer, scheduler, max_grad_norm)


def fit_candidate(base: Path, rows: pd.DataFrame, cfg: dict[str, Any], out_dir: Path, cand: Candidate, *,
                  device: torch.device, manifest: dict[str, Any],
                  validate: Callable[[MultiTaskRanker], dict[str, Any]] | None = None,
                  log: Callable[[str], None] | None = None) -> tr.FitResult:
    """`train_reranker.fit` on rows that carry `teacher_logits` and `teacher_rank` (joined from the cache)."""
    t_logits = torch.tensor(np.stack(rows["teacher_logits"].to_numpy()), dtype=torch.float32, device=device)
    t_rank = torch.tensor(rows["teacher_rank"].to_numpy(), dtype=torch.float32, device=device)
    target = torch.tensor([LABEL_INDEX[label] for label in rows["esci_label"]], device=device)
    qids = rows["query_id"].astype(str).tolist()
    weights = torch.tensor(cfg["gain_weights"], dtype=torch.float32, device=device)
    max_norm = float(cfg["train"]["max_grad_norm"])

    def step(model: MultiTaskRanker, inputs: dict, idx: np.ndarray, optimizer: Any, scheduler: Any,
             autocast: bool) -> float:
        sel = torch.as_tensor(np.asarray(idx), device=device)
        return distill_step(model, inputs, t_logits[sel], t_rank[sel], target[sel], [qids[i] for i in idx], cand,
                            weights, optimizer, scheduler, max_grad_norm=max_norm, autocast=autocast)

    return tr.fit(base, rows, cfg, out_dir, device=device, manifest={**manifest, **cand.fields()}, validate=validate,
                  log=log, step_fn=step)


def join_cache(rows: pd.DataFrame, table: pd.DataFrame) -> pd.DataFrame:
    """Train rows with the cached teacher outputs; every cache row must match one train row."""
    cached = table.rename(columns={"logits": "teacher_logits", "rank_score": "teacher_rank"})
    joined = rows.merge(cached, on=["query_id", "product_id"], how="inner", validate="one_to_one")
    if len(joined) != len(table):
        raise CacheRowError(f"{len(table) - len(joined)} cache rows have no train row (INV-3)")
    return joined


def train(cfg_path: Path, experiments: Path, *, device: str | None = None, platform: str | None = None,
          approved_by: str | None = None, resume: Path | None = None, tracker: str | None = None,
          argv: list[str] | None = None) -> Path:
    """One distillation run end to end; a CT-11 record is written whatever the outcome."""
    cfg = load_config(cfg_path)
    for key, value in (("device", device), ("platform", platform)):
        if value:
            cfg["compute"][key] = value
    check_distill(cfg)
    t, m, sel, te = cfg["train"], cfg["model"], cfg["selection"], cfg["teacher"]
    models_dir, seed = Path(cfg["models_dir"]), int(cfg["seed"])
    seed_everything(seed)
    if cfg["compute"].get("num_threads"):
        torch.set_num_threads(int(cfg["compute"]["num_threads"]))
    dev = resolve_device(cfg["compute"]["device"])
    eval_cfg = load_config(cfg["evaluation_config"])
    ledger = Path(eval_cfg["frozen_ledger"])
    ctx = RunContext.start(experiments_root=experiments, capability="distill", name=f"student-ce-{t['rung']}",
                           seed=seed, config=cfg, config_file=str(cfg_path),
                           tracker=tracker or cfg.get("tracker", "none"), hardware=probe(),
                           command=[sys.executable, "-m", __spec__.name, *(argv or [])])
    if resume:
        ctx.run_dir = Path(resume)
        ctx.record["run_id"] = ctx.run_dir.name
    pin = {"model_id": m["model_id"], "revision": m["revision"]}
    ctx.record.update(rung=t["rung"], distill=cfg["distill"], base_checkpoint=pin,
                      base_checkpoint_revision=m["revision"], teacher_artifact_id=te["artifact_id"],
                      splits_read=["train"], device=str(dev))
    t0 = time.monotonic()
    try:
        if not cfg["cache"]["sha256"]:
            raise CacheMismatch("sha256", "cache.sha256 is not set; copy it from the cache step's MANIFEST.json")
        cache, table = read_cache(Path(cfg["cache"]["dir"]), expected={
            "sha256": cfg["cache"]["sha256"], "teacher_artifact_id": te["artifact_id"],
            "serialization_version": serialization_version(cfg)})  # before any data, model or step
        keys = set(zip(table["query_id"], table["product_id"]))
        rows, data = load_split(cfg, "train", ledger, select=lambda labelled: labelled[
            [(q, p) in keys for q, p in zip(labelled["query_id"], labelled["product_id"])]])
        if data.split_manifest_sha256 != cache["split_manifest_sha256"]:
            raise CacheMismatch("split_manifest_sha256", f"cache {cache['split_manifest_sha256']} differs from the "
                                                         f"split manifest {data.split_manifest_sha256}")
        rows = join_cache(rows, table)
        ctx.record.update(split_manifest_sha256=data.split_manifest_sha256, teacher_cache_sha256=cache["sha256"],
                          cache_dir=str(cfg["cache"]["dir"]), n_train_pairs=len(rows),
                          n_train_queries=int(rows["query_id"].nunique()))
        upload_manifest = os.environ.get("SR_UPLOAD_MANIFEST")
        if upload_manifest:  # on a pod, stop before step 1 if any uploaded file differs from its hash
            check_manifest_hashes(Path(upload_manifest), root=Path.cwd())
            ctx.record["upload_manifest_checked"] = upload_manifest
        base = base_model(cfg, models_dir, approved_by)
        tokenizer = AutoTokenizer.from_pretrained(str(base))
        grid = candidates(cfg["distill"])[: None if sel["enabled"] else 1]  # smoke rung: first candidate only
        validate = None
        if sel["enabled"]:
            val_rows, val_data = load_split(cfg, "validation", ledger)
            ctx.record.update(splits_read=["train", "validation"], n_validation_pairs=len(val_rows),
                              n_validation_queries=len(val_data.query_ids),
                              validation_split_sha256=read_split_manifest(data_dirs(cfg)[1])["splits"]["validation"]
                              ["query_ids_sha256"])

            def validate(model: MultiTaskRanker) -> dict[str, Any]:
                return tr.evaluate_teacher(model, tokenizer, val_rows, val_data, cfg, eval_cfg, dev, SYSTEM_ID)[0]
        manifest = {"role": STUDENT_ROLE, "artifact_id": m["artifact_id"], "base_checkpoint": pin,
                    "run_id": ctx.record["run_id"], "split_manifest_sha256": data.split_manifest_sha256,
                    "serialization_version": serialization_version(cfg),
                    "serialization_fields": list(cfg["serialization"]["fields"]), "max_seq_len": int(m["max_seq_len"]),
                    "gain_weights": cfg["gain_weights"], "teacher_artifact_id": te["artifact_id"],
                    "teacher_cache_sha256": cache["sha256"],
                    "download_approved_by": approved_by or (cfg.get("downloads") or {}).get("approved_by")}
        metric, fits = sel["metric"], []
        for cand in grid:
            tr._log(ctx, f"candidate {cand.name}: {len(rows)} train pairs on {dev}")
            result = fit_candidate(base, rows, cfg, ctx.run_dir / "candidates" / cand.name, cand, device=dev,
                                   manifest=manifest, validate=validate, log=lambda msg: tr._log(ctx, msg))
            fits.append((cand, result, tr.best_eval(result.evals, metric)))
        times = [r.seconds_per_step for _, r, _ in fits if r.seconds_per_step]
        ctx.record.update(seconds_per_step=round(float(np.mean(times)), 6) if times else None,
                          n_steps=sum(r.steps for _, r, _ in fits),
                          resumed_from_step={c.name: r.resumed_from_step for c, r, _ in fits},
                          candidates=[{"candidate": c.name, **c.fields(), "steps": r.steps,
                                       "first_loss": r.losses[0] if r.losses else None,
                                       "final_loss": r.losses[-1] if r.losses else None,
                                       "checkpoint": f"step-{b['step']:06d}" if b else None,
                                       metric: (b[metric] or 0.0) if b else None,
                                       "evals": r.evals} for c, r, b in fits])
        if not sel["enabled"]:
            ctx.record.update(selected_checkpoint=None,
                              selection_reason="selection.enabled: false (smoke rung, TRAINING_PLAN §8.1)")
            return tr._finish(ctx, cfg, dev, t0, "success", {"losses": fits[0][1].losses})
        cand, result, best = fits[0]
        for c, r, b in fits[1:]:  # ties keep the earlier candidate
            if (b[metric] or 0.0) > (best[metric] or 0.0):
                cand, result, best = c, r, b
        step_name = f"step-{best['step']:06d}"
        chosen = ctx.run_dir / "candidates" / cand.name / tr.CHECKPOINTS_DIR / step_name
        reason = (f"max validation P-A {metric} over {len(fits)} candidates and their checkpoints "
                  f"({cand.name} {step_name}, {best[metric] or 0.0:.6f})")
        art = models_dir / m["artifact_id"]
        shutil.rmtree(art, ignore_errors=True)
        art.mkdir(parents=True)
        for f in chosen.iterdir():
            if f.name not in (STATE_FILE, META_FILE, "MANIFEST.json"):
                shutil.copy2(f, art / f.name)
        model = MultiTaskRanker.load(chosen).to(dev)
        metrics, lines = tr.evaluate_teacher(model, tokenizer, val_rows, val_data, cfg, eval_cfg, dev, SYSTEM_ID)
        art_manifest = write_teacher_manifest(art, model, {**manifest, **cand.fields(), "selected_step": best["step"],
                                                           "selection_reason": reason})
        pq = write_per_query(per_query_path(ctx.run_dir, "P-A", "validation"), lines)
        kept: dict[str, Any] = {"status": "teacher_per_query_missing"}
        if te["per_query_validation"]:
            judged = judged_lists(val_data.judgments, val_data.query_ids, "small_version")
            okr = cfg.get("okr9") or {}
            kept = {"protocol": "P-A", "split": "validation", "teacher_per_query": str(te["per_query_validation"]),
                    **retention(per_query_ndcg(lines, judged, eval_cfg),
                                per_query_ndcg(read_per_query(Path(te["per_query_validation"])), judged, eval_cfg),
                                n_resamples=int(okr.get("n_resamples", 1000)), seed=int(okr.get("bootstrap_seed", 0)),
                                threshold=okr9_thresholds(cfg)[0])}
        ctx.record.update(selected_checkpoint=f"{m['artifact_id']}@{cand.name}/{step_name}", selection_reason=reason,
                          selection_metric=metric, distill_choice={"candidate": cand.name, **cand.fields(),
                                                                   "checkpoint": step_name},
                          validation_metrics={c.name: r.evals for c, r, _ in fits}, per_query_outputs=str(pq),
                          model_dir=str(art), model_artifact_id=m["artifact_id"], retention=kept)
        outcome = "improved" if (best[metric] or 0.0) > (result.evals[0][metric] or 0.0) else "flat"
        return tr._finish(ctx, cfg, dev, t0, outcome, {"validation_pa": metrics, "model_manifest": art_manifest,
                                                       "retention": kept})
    except BaseException as exc:  # a killed run still leaves a record
        tr._log(ctx, f"failed: {exc!r}")
        tr._finish(ctx, cfg, dev, t0, "failed")
        raise


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", type=Path, default=Path("configs/distill.yaml"))
    parser.add_argument("--experiments", type=Path, default=Path("experiments"))
    parser.add_argument("--device", default=None, help="cpu, cuda or auto (default: compute.device)")
    parser.add_argument("--platform", default=None, help="local or runpod (default: compute.platform)")
    parser.add_argument("--resume", type=Path, default=None, help="run folder whose candidates to resume")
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
