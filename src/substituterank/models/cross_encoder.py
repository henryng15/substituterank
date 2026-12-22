"""Cross-encoder helpers shared by B-A0 (`evaluation/b_a0.py`) and the E04 teacher (`training/train_reranker.py`).

Device choice, (query, product) pair encoding, length-sorted batched scoring, CT-05 pair loading through the
split guard, the base checkpoint, the linear warmup schedule, one optimizer step, CT-12 P-A lines and the
compute fields of the run record. No index library (bm25s, faiss) is imported at module level.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import torch

from substituterank.common.config import load_config
from substituterank.data_processing.serialize import SERIALIZATION_VERSIONS, serialize_product
from substituterank.evaluation.eval_data import EvalData, data_dirs, load_eval_data
from substituterank.evaluation.protocols import judged_lists, run_pa
from substituterank.evaluation.ranking import OFFICIAL_GAINS


def resolve_device(name: str | None) -> torch.device:
    if name in (None, "auto"):
        name = "cuda" if torch.cuda.is_available() else "cpu"
    if name.startswith("cuda") and not torch.cuda.is_available():
        raise RuntimeError(f"device {name} requested but no CUDA device is visible")
    return torch.device(name)


def encode(tokenizer: Any, queries: list[str], texts: list[str], max_len: int, device: torch.device) -> dict:
    batch = tokenizer(queries, texts, padding=True, truncation=True, max_length=max_len, return_tensors="pt")
    return {k: v.to(device) for k, v in batch.items()}


@torch.inference_mode()
def batched(fn: Callable[[dict], torch.Tensor], model: Any, tokenizer: Any, queries: list[str], texts: list[str],
            max_len: int, batch_size: int, device: torch.device) -> np.ndarray:
    """`fn(inputs)` over length-sorted batches, rows back in input order (float64, shape (n, ...))."""
    was_training = model.training
    model.eval()
    order = np.argsort([-(len(q) + len(t)) for q, t in zip(queries, texts)], kind="stable")
    out: np.ndarray | None = None
    for start in range(0, len(queries), batch_size):
        idx = order[start:start + batch_size]
        part = fn(encode(tokenizer, [queries[i] for i in idx], [texts[i] for i in idx], max_len, device))
        part = part.float().cpu().numpy().astype(np.float64)
        if out is None:
            out = np.empty((len(queries), *part.shape[1:]), dtype=np.float64)
        out[idx] = part
    model.train(was_training)
    return out if out is not None else np.empty((0,), dtype=np.float64)


def base_model(cfg: dict[str, Any], models_dir: Path, approved_by: str | None) -> Path:
    """Local base checkpoint; a missing one is downloaded only with owner approval (INV-24)."""
    m = cfg["model"]
    target = Path(m["model_dir"]) if m.get("model_dir") else Path(models_dir) / m["base_artifact_id"]
    if (target / "config.json").is_file():
        return target
    from substituterank.retrieval.dense import ensure_model  # imports faiss: only when a download is due

    spec = {"model_id": m["model_id"], "revision": m["revision"], "model_dir": m.get("model_dir"),
            "artifact_id": m["base_artifact_id"], "allow_patterns": m.get("download_patterns")}
    return ensure_model(spec, Path(models_dir), approved_by or (cfg.get("downloads") or {}).get("approved_by"))


def serialization_version(cfg: dict[str, Any]) -> str:
    """CT-05 version of the configured field variant, e.g. `v1-title`."""
    version = (load_config(cfg["data_config"]).get("serialization") or {}).get("version", "v1")
    return f"{version}-{'+'.join(cfg['serialization']['fields'])}"


def product_texts(processed: Path, version: str, fields: list[str], ids: set[str] | None = None,
                  locale: str = "us") -> dict[str, str]:
    """CT-05 texts of one locale's products (only `ids` when given), read with parquet filters."""
    columns = [SERIALIZATION_VERSIONS[version]["columns"][f][1] for f in fields]
    filters: list = [("product_locale", "==", locale)]
    if ids is not None:
        filters.append(("product_id", "in", sorted(ids)))
    products = pd.read_parquet(Path(processed) / "products.parquet", columns=["product_id", *columns],
                               filters=filters)
    return {p["product_id"]: serialize_product(p, version=version, fields=fields).text
            for p in products.to_dict("records")}


def load_pairs(cfg: dict[str, Any], split: str, ledger: Path, *, caller: str = "evaluator",
               version_column: str = "small_version",
               select: Callable[[pd.DataFrame], pd.DataFrame] | None = None) -> tuple[pd.DataFrame, EvalData]:
    """US pairs of one split and ESCI version with the gain target and the CT-05 product text.

    `select` filters the labelled rows before any product text is read (a pilot subset stays small in memory).
    """
    data = load_eval_data(cfg, split, ledger, caller=caller)
    rows = data.judgments
    rows = rows[(rows[version_column] == 1) & (rows["product_locale"] == "us")].reset_index(drop=True)
    if select is not None:
        rows = select(rows).reset_index(drop=True)
    processed, _ = data_dirs(cfg)
    version = (load_config(cfg["data_config"]).get("serialization") or {}).get("version", "v1")
    text = product_texts(processed, version, list(cfg["serialization"]["fields"]), set(rows["product_id"]))
    rows = rows.assign(text=rows["product_id"].map(text), gain=rows["esci_label"].map(OFFICIAL_GAINS))
    missing = rows.loc[rows["text"].isna(), "product_id"].unique().tolist()
    if missing:
        raise ValueError(f"{split}: no CT-03 product for {missing[:5]}")
    return rows, data


def linear_schedule(optimizer: Any, warmup: int, total: int) -> Any:
    """WarmupLinear, as in sentence-transformers fit."""
    return torch.optim.lr_scheduler.LambdaLR(
        optimizer, lambda s: s / max(1, warmup) if s < warmup else max(0.0, (total - s) / max(1, total - warmup)))


def optimizer_step(loss: torch.Tensor, model: Any, optimizer: Any, scheduler: Any, max_grad_norm: float) -> float:
    loss.backward()
    torch.nn.utils.clip_grad_norm_(model.parameters(), max_grad_norm)
    optimizer.step()
    scheduler.step()
    optimizer.zero_grad()
    return float(loss.item())


def pa_lines(rows: pd.DataFrame, scores: np.ndarray, data: EvalData, system_id: str) -> tuple[list[dict], dict]:
    """CT-12 P-A lines over the judged reduced lists, ranked by score (ties by product ID)."""
    score_of = {(q, p): float(s) for q, p, s in zip(rows["query_id"], rows["product_id"], scores)}
    judged = judged_lists(data.judgments, data.query_ids, "small_version")

    def rank_fn(q: str, cands: list[str]) -> list[dict[str, Any]]:
        items = [{"product_id": p, "product_locale": "us", "score": score_of[(q, p)]} for p in cands]
        return sorted(items, key=lambda it: (-it["score"], it["product_id"]))

    return run_pa(judged, system_id, rank_fn), judged


def compute_record(cfg: dict[str, Any], device: torch.device, seconds: float, approved_by: str | None) -> dict:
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
