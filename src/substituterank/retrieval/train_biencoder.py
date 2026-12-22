"""B2 bi-encoder trainer (E03 story 3.1): masked InfoNCE over in-batch negatives on one shared BGE encoder.

Usage:
  python -m substituterank.retrieval.train_biencoder --config configs/b2.yaml [--rung pilot] [--device cuda]
      [--experiments experiments] [--resume experiments/<run_id>] [--approved-by <owner>]

Pairs come only from the CT-04 `train` split (INV-1, AD-7); checkpoints are chosen on validation P-B (INV-2).
The chosen checkpoint becomes a CT-09 artifact under `models_dir` and a CT-10 flat index under `indexes_dir`.
Experiment B (story 3.3): a `negatives` config section adds one mined hard negative per row as an extra column,
from the set `mine_negatives` wrote; `negatives.parity_with` refuses a config that differs from experiment A.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch
from transformers import AutoModel, AutoTokenizer

from substituterank.common.budget import steps_per_epoch
from substituterank.common.config import load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.common.seeding import seed_everything
from substituterank.compute.guard import check_ladder, check_manifest_hashes
from substituterank.data_processing.split import normalize_query, read_split_manifest
from substituterank.evaluation.eval_data import data_dirs, load_eval_data
from substituterank.evaluation.gates import check_run_record
from substituterank.evaluation.guard import FrozenSplitError, check_access, load_split_ids
from substituterank.evaluation.protocols import judged_lists, per_query_path, write_per_query
from substituterank.evaluation.ranking import evaluate_ranking
from substituterank.evaluation.run_baselines import JUDGED_VERSION, load_catalog, run_protocol
from substituterank.inference.pipeline import SearchPipeline, catalog_info
from substituterank.retrieval.dense import DenseIndex, DownloadNotApproved, Encoder, ensure_model, model_dir, pool
from substituterank.retrieval.ablation import ParityError, check_parity
from substituterank.retrieval.manifests import sha256_file, write_manifest

RUNGS = ("smoke", "pilot", "full")
POLICIES = ("e_only", "e_plus_s", "e_plus_weighted_s")
FORMS = ("one_row_per_positive",)
MASKED_LABELS = ("E", "S")  # judged suitable for the row's query: never an in-batch negative (INV-8)
CALLER = "retriever_trainer"
CHECKPOINTS_DIR = "checkpoints"
STATE_FILE = "trainer_state.pt"
META_FILE = "checkpoint.json"
NEGATIVES_FILE = "negatives.jsonl"       # one line per query: {query_id, negatives: [{product_id, label, score}]}
NEGATIVES_META = "NEGATIVES.json"        # its SHA-256, round, source, index_id, margin and drop counts
EXPERIMENTS = {"bm25": "expb", "dense": "expc"}  # run-name prefix per negative source (A: b2)


class TrainConfigError(ValueError):
    """The train config is unset or names something not built; raised before step 1."""


class SplitAccessError(PermissionError):
    """The sampler asked for a query outside the CT-04 `train` split (AD-7)."""


class ChallengeLeakError(ValueError):
    """A training query matches a challenge-set item (INV-10)."""


class IndexBuildError(RuntimeError):
    """The encoded vectors do not cover the CT-03 catalog; nothing is written."""


class NegativeSetError(ValueError):
    """The mined negative set is missing or differs from its NEGATIVES.json; raised before step 1."""


def validate_train_config(t: dict[str, Any]) -> None:
    for key in ("rung", "positive_policy", "multi_positive_form"):
        if t.get(key) is None:
            raise TrainConfigError(f"train.{key} is unset; set it in config before step 1 (O-04, E03-REQ-06)")
    if t["rung"] not in RUNGS:
        raise TrainConfigError(f"train.rung {t['rung']!r} is not one of {RUNGS}")
    if t["positive_policy"] not in POLICIES:
        raise TrainConfigError(f"train.positive_policy {t['positive_policy']!r} is not one of {POLICIES}")
    if t["positive_policy"] == "e_plus_weighted_s" and t.get("w_s") is None:
        raise TrainConfigError("train.w_s is unset under positive_policy e_plus_weighted_s")
    if t["multi_positive_form"] not in FORMS:
        raise TrainConfigError(f"train.multi_positive_form {t['multi_positive_form']!r} is not built; "
                               f"only {FORMS} (E03 arch-epic)")
    if t.get("shared_encoder") is not True:
        raise TrainConfigError("train.shared_encoder must be true: one module encodes queries and products")


def run_name(cfg: dict[str, Any], rung: str) -> str:
    """b2-train-<rung> (A), expb-train-<rung> (B), expc-train-<rung>-r<round> (C: one run per mining round)."""
    n = cfg.get("negatives") or {}
    prefix = EXPERIMENTS.get(n.get("source"), "b2")
    return f"{prefix}-train-{rung}" + (f"-r{n['round']}" if n.get("source") == "dense" else "")


def label_weights(t: dict[str, Any]) -> dict[str, float]:
    """Row weight per label under the positive policy (O-04); C and I never make a row."""
    return {"e_only": {"E": 1.0}, "e_plus_s": {"E": 1.0, "S": 1.0},
            "e_plus_weighted_s": {"E": 1.0, "S": float(t.get("w_s") or 0.0)}}[t["positive_policy"]]


@dataclass
class TrainData:
    pairs: list[tuple[str, str, float]]  # (query_id, product_id, row weight), one row per positive
    queries: dict[str, str]
    products: dict[str, str]             # product_id -> CT-05 text
    judged: dict[str, dict[str, str]]    # query_id -> {product_id: ESCI label}, for masking
    negatives: dict[str, list[str]] = field(default_factory=dict)  # query_id -> mined hard negatives (experiment B)


def build_train_data(rows: pd.DataFrame, product_texts: Callable[[set[str]], dict[str, str]], t: dict[str, Any],
                     seed: int, negatives: dict[str, list[str]] | None = None) -> TrainData:
    """`rows`: judged US train-split pairs; `product_texts` returns CT-05 texts for the sampled products (AD-14)
    and, when `negatives` is given, for the sampled queries' mined negatives."""
    weights = label_weights(t)
    pairs = sorted((q, p, weights[label]) for q, p, label in
                   rows[["query_id", "product_id", "esci_label"]].itertuples(index=False)
                   if weights.get(label, 0.0) > 0)
    cap = t.get("max_pairs")
    if cap and len(pairs) > cap:
        keep = np.sort(np.random.default_rng(seed).choice(len(pairs), int(cap), replace=False))
        pairs = [pairs[i] for i in keep]
    judged: dict[str, dict[str, str]] = {}
    for q, p, label in rows[["query_id", "product_id", "esci_label"]].itertuples(index=False):
        judged.setdefault(q, {})[p] = label
    used_q, used_p = {q for q, _, _ in pairs}, {p for _, p, _ in pairs}
    queries = {q: text for q, text in rows[["query_id", "query"]].drop_duplicates("query_id").itertuples(index=False)
               if q in used_q}
    negs = {q: list(negatives[q]) for q in sorted(used_q) if negatives and negatives.get(q)}
    products = product_texts(used_p | {p for ps in negs.values() for p in ps})
    return TrainData(pairs, queries, products, {q: judged[q] for q in used_q}, negs)


def load_train_rows(cfg: dict[str, Any], manifest_path: Path, ledger: Path, *, caller: str = "retriever_trainer"
                    ) -> pd.DataFrame:
    """Judged US rows of the CT-04 `train` split only, read through the split guard (INV-1, AD-7)."""
    processed, _ = data_dirs(cfg)
    train_ids = set(load_split_ids(manifest_path, "train", caller=caller, ledger=ledger))
    rows = pd.read_parquet(processed / "examples.parquet",
                           columns=["query_id", "query", "product_id", "product_locale", "esci_label"],
                           filters=[("split", "==", "train")])
    rows["query_id"] = rows["query_id"].astype(str)
    return rows[rows["query_id"].isin(train_ids) & (rows["product_locale"] == "us")]


def load_negative_set(directory: Path, *, source: str, split_manifest_sha256: str
                      ) -> tuple[dict[str, list[str]], dict[str, Any]]:
    """Query -> mined negatives, refused when the file's SHA-256, source or split differ from NEGATIVES.json."""
    meta_path = Path(directory) / NEGATIVES_META
    if not meta_path.is_file():
        raise NegativeSetError(f"no negative set at {directory}; run the miner first (mine_negatives)")
    meta = json.loads(meta_path.read_text())
    path = Path(directory) / meta["file"]
    if sha256_file(path) != meta["sha256"]:
        raise NegativeSetError(f"{path}: SHA-256 differs from {NEGATIVES_META}")
    if meta["source"] != source:
        raise NegativeSetError(f"negative set source {meta['source']!r} is not the config's {source!r}")
    if meta["split_manifest_sha256"] != split_manifest_sha256:
        raise NegativeSetError("negative set was mined under another split manifest; mine again")
    negatives = {}
    for line in path.read_text().splitlines():
        entry = json.loads(line)
        negatives[entry["query_id"]] = [n["product_id"] for n in entry["negatives"]]
    return negatives, meta


def load_product_texts(cfg: dict[str, Any], ids: set[str]) -> dict[str, str]:
    """CT-05 texts of the given US products only, so training does not hold the whole catalog in memory."""
    processed, _ = data_dirs(cfg)
    version = catalog_info(processed)["serialization_version"]
    table = pd.read_parquet(processed / f"products_serialized_{version}.parquet",
                            columns=["product_locale", "product_id", "text"],
                            filters=[("product_locale", "==", "us"), ("product_id", "in", sorted(ids))])
    return dict(zip(table["product_id"], table["text"]))


def _split_ids(manifest_path: Path, entry: dict[str, Any]) -> set[str]:
    return set((Path(manifest_path).parent / entry["query_ids_file"]).read_text().split())


def check_train_only(query_ids: list[str], manifest_path: Path) -> None:
    """Raise `SplitAccessError` naming the split of the first query that is not in `train` (E03-REQ-08)."""
    manifest = read_split_manifest(manifest_path)
    stray = sorted(set(query_ids) - _split_ids(manifest_path, manifest["splits"]["train"]))
    if not stray:
        return
    # Only ID lists are read to name the split; no label of another split is loaded.
    for name, entry in manifest["splits"].items():
        if "query_ids_file" in entry and stray[0] in _split_ids(manifest_path, entry):
            raise SplitAccessError(f"sampler asked for query {stray[0]} of split {name}; only train is allowed")
    raise SplitAccessError(f"sampler asked for query {stray[0]}, which is in no CT-04 split")


def check_challenge(queries: dict[str, str], freeze_manifest: Path | None) -> str:
    """INV-10: stop when a training query normalizes to a CT-16 challenge item's query."""
    if freeze_manifest is None:
        return "no challenge set frozen yet (CT-16); nothing to exclude"
    manifest = json.loads(Path(freeze_manifest).read_text())
    items_path = Path(freeze_manifest).parent / manifest.get("items_file", "items.jsonl")
    items = [json.loads(line) for line in items_path.read_text().splitlines() if line.strip()]
    banned = {normalize_query(item["query"]): item["item_id"] for item in items}
    hits = sorted({banned[k] for k in map(normalize_query, queries.values()) if k in banned})
    if hits:
        raise ChallengeLeakError(f"training queries match challenge item(s) {', '.join(hits)} (INV-10)")
    return f"0 of {len(banned)} challenge items match a training query"


def positive_mask(query_ids: list[str], product_ids: list[str], judged: dict[str, dict[str, str]]) -> torch.Tensor:
    """mask[i, j] is True when in-batch product j (j != i) is judged E or S for row i's query."""
    mask = torch.zeros(len(query_ids), len(product_ids), dtype=torch.bool)
    for i, q in enumerate(query_ids):
        labels = judged.get(q, {})
        for j, p in enumerate(product_ids):
            mask[i, j] = j != i and labels.get(p) in MASKED_LABELS
    return mask


def hard_negative_ids(query_ids: list[str], negatives: dict[str, list[str]], rng: np.random.Generator) -> list[str]:
    """One mined negative for each row whose query has any; they become extra columns after the B positives."""
    return [ps[int(rng.integers(len(ps)))] for ps in (negatives.get(q) for q in query_ids) if ps]


def masked_infonce(scores: torch.Tensor, mask: torch.Tensor, temperature: float) -> torch.Tensor:
    """Per-row InfoNCE; row i's positive is column i, masked cells leave the denominator (zero gradient)."""
    logits = (scores / temperature).masked_fill(mask, float("-inf"))
    return torch.nn.functional.cross_entropy(logits, torch.arange(len(scores), device=scores.device),
                                             reduction="none")


def embed(model, tokenizer, texts: list[str], *, max_length: int, pooling: str,
          device: torch.device | str = "cpu") -> torch.Tensor:
    batch = tokenizer(texts, padding=True, truncation=True, max_length=max_length, return_tensors="pt").to(device)
    return pool(model(**batch).last_hidden_state, batch["attention_mask"], pooling)


def resolve_device(name: str) -> torch.device:
    return torch.device(("cuda" if torch.cuda.is_available() else "cpu") if name == "auto" else name)


@dataclass
class Checkpoint:
    step: int
    path: Path
    epoch_end: bool


@dataclass
class TrainResult:
    steps: int
    losses: list[float]
    seconds_per_step: float | None
    checkpoints: list[Checkpoint]
    resumed_from_step: int | None
    device: str
    model: Any
    tokenizer: Any


def list_checkpoints(root: Path) -> list[Checkpoint]:
    metas = [json.loads((d / META_FILE).read_text()) for d in Path(root).glob("step-*") if (d / META_FILE).is_file()]
    return sorted((Checkpoint(m["step"], Path(root) / f"step-{m['step']:06d}", m["epoch_end"]) for m in metas),
                  key=lambda c: c.step)


def save_checkpoint(root: Path, step: int, epoch_end: bool, model, tokenizer, state: dict[str, Any]) -> None:
    """Write to a temp folder, then rename, so a crash never leaves a half checkpoint (AD-21)."""
    tmp, final = root / f".tmp-step-{step:06d}", root / f"step-{step:06d}"
    shutil.rmtree(tmp, ignore_errors=True)
    model.save_pretrained(str(tmp))
    tokenizer.save_pretrained(str(tmp))
    torch.save(state, tmp / STATE_FILE)
    (tmp / META_FILE).write_text(json.dumps({"step": step, "epoch_end": epoch_end}))
    shutil.rmtree(final, ignore_errors=True)
    tmp.rename(final)


def train(base_dir: Path, data: TrainData, t: dict[str, Any], out_dir: Path, *, seed: int, max_seq_length: int,
          query_prefix: str, pooling: str, on_step: Callable[[int], None] | None = None,
          log: Callable[[str], None] | None = None) -> TrainResult:
    """Train, checkpoint every N steps and at each epoch end, and resume from the last checkpoint in `out_dir`."""
    device = resolve_device(t.get("device", "cpu"))
    amp = bool(t.get("amp")) and device.type == "cuda"
    root = Path(out_dir) / CHECKPOINTS_DIR
    n, bs, every = len(data.pairs), int(t["batch_size"]), int(t["checkpoint_every"])
    per_epoch = steps_per_epoch(n, bs)
    total, warm = per_epoch * int(t["epochs"]), int(per_epoch * int(t["epochs"]) * t.get("warmup_ratio", 0.0))
    done = list_checkpoints(root)
    seed_everything(seed)
    model = AutoModel.from_pretrained(str(done[-1].path if done else base_dir)).to(device).train()
    tokenizer = AutoTokenizer.from_pretrained(str(base_dir))
    opt = torch.optim.AdamW(model.parameters(), lr=float(t["learning_rate"]),
                            weight_decay=float(t.get("weight_decay", 0)))
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: s / warm if s < warm else max(0.0, (total - s) / max(1, total - warm)))
    scaler = torch.amp.GradScaler("cuda", enabled=amp)
    step, epoch, start, losses, resumed = 0, 0, 0, [], None
    if done:
        state = torch.load(done[-1].path / STATE_FILE, map_location="cpu", weights_only=True)
        opt.load_state_dict(state["optimizer"])
        sched.load_state_dict(state["scheduler"])
        if amp and state.get("scaler"):
            scaler.load_state_dict(state["scaler"])
        torch.set_rng_state(state["rng"])
        if device.type == "cuda" and "cuda_rng" in state:
            torch.cuda.set_rng_state_all(state["cuda_rng"])
        step, epoch, start, losses, resumed = (state["step"], state["epoch"], state["batch"], list(state["losses"]),
                                               state["step"])
        if log:
            log(f"resumed_from_step: {resumed}")
    tau, clip, times = float(t["temperature"]), float(t.get("max_grad_norm") or 0), []
    try:
        for ep in range(epoch, int(t["epochs"])):
            order = np.random.default_rng([seed, ep]).permutation(n)  # data position = (epoch, batch)
            for b in range(start if ep == epoch else 0, per_epoch):
                if on_step:
                    on_step(step + 1)
                rows = [data.pairs[i] for i in order[b * bs:(b + 1) * bs]]
                t0 = time.perf_counter()
                qids, pids = [r[0] for r in rows], [r[1] for r in rows]
                pids += hard_negative_ids(qids, data.negatives, np.random.default_rng([seed, ep, b]))
                weight = torch.tensor([r[2] for r in rows], device=device)
                with torch.autocast("cuda", dtype=torch.float16, enabled=amp):
                    zq = embed(model, tokenizer, [query_prefix + data.queries[q] for q in qids],
                               max_length=max_seq_length, pooling=pooling, device=device)
                    zp = embed(model, tokenizer, [data.products[p] for p in pids], max_length=max_seq_length,
                               pooling=pooling, device=device)
                row_loss = masked_infonce(zq @ zp.T, positive_mask(qids, pids, data.judged).to(device), tau)
                loss = (row_loss * weight).sum() / weight.sum()
                opt.zero_grad(set_to_none=True)
                scaler.scale(loss).backward()
                if clip:
                    scaler.unscale_(opt)
                    torch.nn.utils.clip_grad_norm_(model.parameters(), clip)
                scaler.step(opt)
                scaler.update()
                sched.step()
                step += 1
                losses.append(float(loss.item()))
                times.append(time.perf_counter() - t0)
                end = b == per_epoch - 1
                if log and (step % 50 == 0 or step <= 5):
                    log(f"step {step}/{total} loss {losses[-1]:.4f} {np.mean(times):.3f} s/step")
                if step % every == 0 or end:
                    state = {"step": step, "epoch": ep + 1 if end else ep, "batch": 0 if end else b + 1,
                             "losses": losses, "optimizer": opt.state_dict(), "scheduler": sched.state_dict(),
                             "scaler": scaler.state_dict() if amp else {}, "rng": torch.get_rng_state()}
                    if device.type == "cuda":
                        state["cuda_rng"] = torch.cuda.get_rng_state_all()
                    save_checkpoint(root, step, end, model, tokenizer, state)
    finally:
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        (Path(out_dir) / "curves.jsonl").write_text(
            "".join(json.dumps({"step": i + 1, "loss": v}) + "\n" for i, v in enumerate(losses)))
    return TrainResult(step, losses, round(float(np.mean(times)), 6) if times else None, list_checkpoints(root),
                       resumed, str(device), model, tokenizer)


@dataclass
class Selection:
    step: int
    path: Path
    reason: str
    values: dict[str, float | None]
    payload: Any


def select_checkpoint(candidates: list[Checkpoint], evaluate: Callable[[Checkpoint], tuple[float | None, Any]], *,
                      split: str, protocol: str, metric: str, labels: list[str]) -> Selection:
    """Highest validation metric wins; the earlier step wins a tie (INV-2, E03-REQ-12)."""
    if split != "validation":
        raise ValueError(f"checkpoints are selected on validation only, not {split} (INV-2)")
    if not candidates:
        raise ValueError("no checkpoint to select")
    values: dict[str, float | None] = {}
    best: tuple[float, Checkpoint, Any] | None = None
    for c in candidates:
        value, payload = evaluate(c)
        values[f"step-{c.step}"] = value
        score = float("-inf") if value is None else value
        if best is None or score > best[0]:
            best = (score, c, payload)
    assert best is not None
    reason = (f"max {split} {protocol} {metric} (labels {'+'.join(labels)}) over checkpoints at steps "
              f"{[c.step for c in candidates]}: step {best[1].step} = {best[0]:.6f}")
    return Selection(best[1].step, best[1].path, reason, values, best[2])


def build_index(vectors: np.ndarray, keys: list[tuple[str, str]], *, index_id: str, model: dict[str, Any],
                catalog_sha256: str, out_dir: Path, build_seconds: float) -> dict[str, Any]:
    """CT-10 flat inner-product index (AD-10); refused before any write when vectors miss catalog rows."""
    if len(vectors) != len(keys):
        raise IndexBuildError(f"encoded {len(vectors)} vectors for {len(keys)} catalog rows; no index written")
    shutil.rmtree(out_dir, ignore_errors=True)
    return DenseIndex.build(vectors, keys, index_id=index_id, model=model, catalog_sha256=catalog_sha256,
                            build_seconds=build_seconds).save(out_dir)


def check_training_record(record: dict[str, Any]) -> None:
    """E02's run-record gate plus the E03 fields: rung, pair count, positive policy (E03-REQ-05, REQ-17)."""
    check_run_record(record)
    if record.get("rung") not in RUNGS:
        raise TrainConfigError(f"run record rung {record.get('rung')!r} is not one of {RUNGS}")
    missing = [k for k in ("n_train_pairs", "positive_policy", "w_s", "multi_positive_form", "seconds_per_step")
               if k not in record]
    if missing:
        raise TrainConfigError(f"training run record lacks {', '.join(missing)}")


def _log(ctx: RunContext, message: str) -> None:
    print(message, file=sys.stderr, flush=True)
    ctx.log(message)


def _evaluator(cfg: dict[str, Any], eval_cfg: dict[str, Any], val, keys, texts, info, device: str, amp: bool,
               ctx: RunContext) -> Callable[[Checkpoint], tuple[float | None, Any]]:
    """Encode the full catalog with one checkpoint and score validation P-B through SearchPipeline (AD-2)."""
    dcfg, sel = cfg["dense"], cfg["selection"]
    judged = judged_lists(val.judgments, val.query_ids, JUDGED_VERSION[sel["protocol"]])
    ids = [pid for _, pid in keys]
    metric_cfg = {**eval_cfg, "relevant_labels": list(sel["relevant_labels"])}
    stub = {"artifact_id": dcfg["artifact_id"], "base_checkpoint": {"revision": dcfg["revision"]},
            "serialization_version": info["serialization_version"]}

    def evaluate(c: Checkpoint) -> tuple[float | None, Any]:
        enc = Encoder(c.path, max_seq_length=dcfg["max_seq_length"], query_prefix=dcfg["query_prefix"] or "",
                      pooling=dcfg["pooling"], device=device, amp=amp, num_threads=dcfg.get("num_threads"))
        t0 = time.monotonic()
        vectors = enc.encode(texts, batch_size=dcfg["batch_size"], log=lambda m: _log(ctx, m))
        seconds = time.monotonic() - t0
        index = DenseIndex.build(vectors, keys, index_id=dcfg["index_id"], model=stub,
                                 catalog_sha256=info["catalog_sha256"], build_seconds=seconds)
        lines = run_protocol(SearchPipeline(dense=index, encoder=enc), "B1", sel["protocol"], val, sel["top_k"], ids)
        lines = [{**ln, "system_id": "B2"} for ln in lines]  # served by the dense branch (pipeline slot B1)
        value = evaluate_ranking(lines, judged, metric_cfg)["metrics"][sel["metric"]]
        _log(ctx, f"checkpoint step {c.step}: validation {sel['protocol']} {sel['metric']}={value}")
        return value, (vectors, lines, seconds)

    return evaluate


def _train_and_select(ctx: RunContext, cfg: dict[str, Any], t: dict[str, Any], base: Path,
                      on_step: Callable[[int], None] | None) -> Path:
    dcfg, sel = cfg["dense"], cfg["selection"]
    eval_cfg = load_config(cfg["evaluation_config"])
    ledger = Path(eval_cfg["frozen_ledger"])
    seed = int(cfg["seed"])
    _, manifest_path = data_dirs(cfg)
    split_m = read_split_manifest(manifest_path)
    split_hash = split_m["split_manifest_sha256"]
    ctx.record["split_manifest_sha256"] = split_hash
    check_access(split_m, sel["split"], caller=CALLER, ledger=ledger)  # frozen selection split raises (INV-3)
    if sel["split"] != "validation":
        raise ValueError(f"selection.split must be validation, not {sel['split']} (INV-2)")
    rows = load_train_rows(cfg, manifest_path, ledger, caller=CALLER)
    negatives, neg_fields = None, {}
    if cfg.get("negatives"):  # experiment B: the mined set, hash-checked before step 1 (E03-REQ-47)
        negatives, meta = load_negative_set(Path(cfg["negatives"]["dir"]), source=cfg["negatives"]["source"],
                                            split_manifest_sha256=split_hash)
        neg_fields = {"negative_source": meta["source"], "negative_set_sha256": meta["sha256"],
                      "negative_set_dir": str(cfg["negatives"]["dir"]), "negative_round": meta["round"]}
        ctx.record.update(neg_fields)
    data = build_train_data(rows, lambda ids: load_product_texts(cfg, ids), t, seed, negatives)
    del rows  # only the sampled products' texts are read; the full catalog is loaded for selection only
    check_train_only(sorted(data.queries), manifest_path)
    freeze = t.get("challenge_freeze_manifest") or split_m["splits"]["challenge"].get("freeze_manifest")
    ctx.record["challenge_check"] = check_challenge(data.queries, Path(freeze) if freeze else None)
    ctx.record.update(n_train_pairs=len(data.pairs), n_train_queries=len(data.queries))
    if negatives is not None:
        ctx.record["n_pairs_with_negatives"] = sum(1 for q, _, _ in data.pairs if q in data.negatives)
        _log(ctx, f"{ctx.record['n_pairs_with_negatives']} of {len(data.pairs)} pairs have mined negatives")
    _log(ctx, f"{len(data.pairs)} pairs from {len(data.queries)} train queries; {ctx.record['challenge_check']}")

    upload_manifest = os.environ.get("SR_UPLOAD_MANIFEST")
    if upload_manifest:  # E03-REQ-34: on a pod, stop before step 1 if any uploaded file differs from its hash
        check_manifest_hashes(Path(upload_manifest), root=Path.cwd())
        ctx.record["upload_manifest_checked"] = upload_manifest

    result = train(base, data, t, ctx.run_dir, seed=seed, max_seq_length=dcfg["max_seq_length"],
                   query_prefix=dcfg["query_prefix"] or "", pooling=dcfg["pooling"], on_step=on_step,
                   log=lambda m: _log(ctx, m))
    ctx.record.update(seconds_per_step=result.seconds_per_step, resumed_from_step=result.resumed_from_step,
                      steps=result.steps, curves_file=str(ctx.run_dir / "curves.jsonl"),
                      first_loss=result.losses[0], final_loss=result.losses[-1])
    del result.model, data
    if sel["checkpoints"] == "none":  # smoke rung: plumbing and step time only, no full-catalog selection (§8.1)
        ctx.record.update(selected_checkpoint=None, splits_read=["train"],
                          selection_reason="selection.checkpoints: none (smoke rung, TRAINING_PLAN §8.1)")
        return ctx.finish(outcome="success", metrics={"losses": result.losses,
                                                      "seconds_per_step": result.seconds_per_step})

    val = load_eval_data(cfg, sel["split"], ledger)
    keys, texts, info = load_catalog(cfg)
    cands = [c for c in result.checkpoints if sel["checkpoints"] == "all" or c.epoch_end]
    chosen = select_checkpoint(cands, _evaluator(cfg, eval_cfg, val, keys, texts, info, result.device,
                                                 bool(t.get("amp")), ctx),
                               split=sel["split"], protocol=sel["protocol"], metric=sel["metric"],
                               labels=list(sel["relevant_labels"]))
    vectors, lines, seconds = chosen.payload

    art = model_dir(dcfg, Path(cfg.get("models_dir", "models")))
    shutil.rmtree(art, ignore_errors=True)
    art.mkdir(parents=True)
    for f in chosen.path.iterdir():
        if f.name not in (STATE_FILE, META_FILE):
            shutil.copy2(f, art / f.name)
    model_m = Encoder(art, max_seq_length=dcfg["max_seq_length"], query_prefix=dcfg["query_prefix"] or "",
                      pooling=dcfg["pooling"]).model_manifest(
        dcfg, serialization_version=info["serialization_version"], run_id=ctx.record["run_id"],
        split_manifest_sha256=split_hash, approved_by=None)
    model_m.update(fine_tuned=True, selected_step=chosen.step, selection_reason=chosen.reason,
                   positive_policy=t["positive_policy"], w_s=t.get("w_s"),
                   multi_positive_form=t["multi_positive_form"], **neg_fields)
    write_manifest(art, model_m)
    index_m = build_index(vectors, keys, index_id=dcfg["index_id"], model=model_m,
                          catalog_sha256=info["catalog_sha256"],
                          out_dir=Path(cfg.get("indexes_dir", "indexes")) / dcfg["index_id"], build_seconds=seconds)
    pq = write_per_query(per_query_path(ctx.run_dir, sel["protocol"], sel["split"]), lines)
    ctx.record.update(selected_checkpoint=f"step-{chosen.step:06d}", selection_reason=chosen.reason,
                      validation_metrics=chosen.values, per_query_outputs=str(pq),
                      model_artifact_id=dcfg["artifact_id"], index_id=dcfg["index_id"],
                      splits_read=["train", *val.splits_read])
    return ctx.finish(outcome="success", metrics={"validation": chosen.values, "losses": result.losses,
                                                  "index_manifest": index_m})


def run(cfg_path: Path, experiments: Path, *, rung: str | None = None, device: str | None = None,
        approved_by: str | None = None, resume: Path | None = None, tracker: str | None = None,
        argv: list[str] | None = None, on_step: Callable[[int], None] | None = None) -> Path:
    """One training run end to end; a CT-11 record is written whatever the outcome (E03-REQ-19)."""
    cfg = load_config(cfg_path)
    parity_with = (cfg.get("negatives") or {}).get("parity_with")
    if parity_with:  # E03-REQ-49: experiment B starts only if it differs from A in the negative source alone
        check_parity(load_config(parity_with), cfg)
    t = {**cfg["train"], **({"rung": rung} if rung else {}), **({"device": device} if device else {})}
    cfg = {**cfg, "train": t}  # the resolved config is hashed into the record
    validate_train_config(t)
    check_ladder(t, experiments)  # E03-REQ-36: a full rung needs a pilot that improved or was explained
    dcfg = cfg["dense"]
    base = ensure_model({**dcfg, "artifact_id": t["base_artifact_id"], "model_dir": t.get("base_model_dir")},
                        Path(cfg.get("models_dir", "models")),
                        approved_by or (cfg.get("downloads") or {}).get("approved_by"))
    seed = int(cfg["seed"])
    seed_everything(seed)
    if dcfg.get("num_threads"):
        torch.set_num_threads(int(dcfg["num_threads"]))  # training and encoding share the CPU thread count
    ctx = RunContext.start(experiments_root=experiments, capability="retrieval",
                           name=run_name(cfg, t["rung"]),
                           seed=seed, config=cfg, config_file=str(cfg_path), tracker=tracker or "none",
                           hardware=probe(), command=[sys.executable, "-m", __spec__.name, *(argv or [])])
    if resume:
        ctx.run_dir = Path(resume)
        ctx.record["run_id"] = ctx.run_dir.name
    ctx.record.update(rung=t["rung"], positive_policy=t["positive_policy"], w_s=t.get("w_s"),
                      multi_positive_form=t["multi_positive_form"], temperature=t["temperature"],
                      learning_rate=t["learning_rate"], batch_size=t["batch_size"], epochs=t["epochs"],
                      device=str(resolve_device(t.get("device", "cpu"))), base_checkpoint_revision=dcfg["revision"],
                      n_train_pairs=None)
    try:
        return _train_and_select(ctx, cfg, t, base, on_step)
    except BaseException as exc:
        ctx.record["error"] = f"{type(exc).__name__}: {exc}"
        ctx.finish(outcome="failed")
        raise


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--experiments", default=Path("experiments"), type=Path)
    parser.add_argument("--tracker", default=None)
    parser.add_argument("--rung", choices=RUNGS, default=None)
    parser.add_argument("--device", default=None, help="cpu | cuda | auto (default: train.device)")
    parser.add_argument("--approved-by", default=None, help="owner approval of the base BGE download (INV-24)")
    parser.add_argument("--resume", type=Path, default=None, help="run folder whose last checkpoint to resume")
    args = parser.parse_args(argv)
    tracker = args.tracker or load_config(args.config).get("tracker", "none")
    try:
        run_dir = run(args.config, args.experiments, rung=args.rung, device=args.device,
                      approved_by=args.approved_by, resume=args.resume, tracker=tracker, argv=argv)
    except (TrainConfigError, SplitAccessError, ChallengeLeakError, FrozenSplitError, IndexBuildError,
            DownloadNotApproved, NegativeSetError, ParityError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"run record: {run_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
