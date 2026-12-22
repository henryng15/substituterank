"""B1: pretrained bi-encoder and the exact flat inner-product index (E02-REQ-66 … REQ-69, AD-10)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import faiss
import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer

from substituterank.retrieval.manifests import (dir_size, read_id_map, read_manifest, sha256_file, write_id_map,
                                                write_manifest)

EMBEDDINGS_FILE = "embeddings.npy"
DOWNLOAD_PATTERNS = ["*.json", "vocab.txt", "model.safetensors"]
APPROVAL_KEY = "downloads.approved_by"
TIE_MARGIN = 16  # extra neighbours fetched so equal scores at the cut-off still break by key


class DownloadNotApproved(PermissionError):
    """INV-24: the model download was not approved by the owner."""


def model_dir(dense: dict[str, Any], models_dir: Path) -> Path:
    return Path(dense["model_dir"]) if dense.get("model_dir") else Path(models_dir) / dense["artifact_id"]


def ensure_model(dense: dict[str, Any], models_dir: Path, approved_by: str | None) -> Path:
    """Local checkpoint folder; downloads the pinned revision only with owner approval, gate first."""
    target = model_dir(dense, models_dir)
    if (target / "config.json").is_file():
        return target
    if dense.get("model_dir"):
        raise FileNotFoundError(f"no checkpoint in {target}")
    if not approved_by:
        raise DownloadNotApproved(f"downloading {dense['model_id']} needs owner approval: pass --approved-by "
                                  f"or set {APPROVAL_KEY} (INV-24)")
    from huggingface_hub import snapshot_download

    snapshot_download(repo_id=dense["model_id"], revision=dense["revision"], local_dir=str(target),
                      allow_patterns=dense.get("allow_patterns") or DOWNLOAD_PATTERNS)
    return target


def pool(hidden: torch.Tensor, attention_mask: torch.Tensor, pooling: str) -> torch.Tensor:
    """CLS or mean pooling, then L2 normalization; shared by the encoder and the trainer."""
    if pooling == "cls":
        pooled = hidden[:, 0]
    else:
        mask = attention_mask.unsqueeze(-1).to(hidden.dtype)
        pooled = (hidden * mask).sum(1) / mask.sum(1).clamp(min=1e-9)
    return torch.nn.functional.normalize(pooled.float(), p=2, dim=1)


class Encoder:
    """Hugging Face encoder with CLS or mean pooling and L2 normalization; fp32 on CPU by default."""

    def __init__(self, path: Path, *, max_seq_length: int, query_prefix: str = "", pooling: str = "cls",
                 device: str = "cpu", amp: bool = False, num_threads: int | None = None):
        if num_threads:
            torch.set_num_threads(num_threads)  # process-wide; fewer threads can be faster on hybrid CPUs
        self.path, self.max_seq_length, self.query_prefix, self.pooling = Path(path), max_seq_length, query_prefix, pooling
        self.device = torch.device(device)
        self.amp = amp and self.device.type == "cuda"  # fp16 autocast only on a GPU
        self.tokenizer = AutoTokenizer.from_pretrained(str(path))
        self.model = AutoModel.from_pretrained(str(path)).to(self.device).eval()
        self.dim = int(self.model.config.hidden_size)

    @torch.inference_mode()
    def encode(self, texts: list[str], *, query: bool = False, batch_size: int = 64,
               log: Callable[[str], None] | None = None) -> np.ndarray:
        if query:
            texts = [self.query_prefix + t for t in texts]
        order = np.argsort([-len(t) for t in texts], kind="stable")  # similar lengths share a batch
        out = np.empty((len(texts), self.dim), dtype=np.float32)
        for n, start in enumerate(range(0, len(texts), batch_size)):
            rows = order[start:start + batch_size]
            batch = self.tokenizer([texts[i] for i in rows], padding=True, truncation=True,
                                   max_length=self.max_seq_length, return_tensors="pt").to(self.device)
            with torch.autocast("cuda", dtype=torch.float16, enabled=self.amp):
                hidden = self.model(**batch).last_hidden_state
            out[rows] = pool(hidden, batch["attention_mask"], self.pooling).cpu().numpy()
            if log and n % 500 == 0:
                log(f"encoded {min(start + batch_size, len(texts))}/{len(texts)}")
        return out

    def model_manifest(self, dense: dict[str, Any], *, serialization_version: str, run_id: str | None,
                       split_manifest_sha256: str | None, approved_by: str | None) -> dict[str, Any]:
        """CT-09 fields for the pretrained bi-encoder (E02-REQ-67)."""
        files = sorted(p for p in self.path.rglob("*") if p.is_file() and p.name != "MANIFEST.json"
                       and ".cache" not in p.parts)
        return {
            "artifact_id": dense["artifact_id"], "role": "bi_encoder",
            "base_checkpoint": {"model_id": dense["model_id"], "revision": dense["revision"]},
            "run_id": run_id, "split_manifest_sha256": split_manifest_sha256,
            "serialization_version": serialization_version, "max_seq_len": self.max_seq_length,
            "embedding_dim": self.dim, "normalization": "l2", "similarity": "cosine", "pooling": self.pooling,
            "query_prefix": self.query_prefix, "query_prefix_enabled": bool(self.query_prefix),
            "files": [{"name": str(p.relative_to(self.path)), "sha256": sha256_file(p)} for p in files],
            "precision": "fp32", "backend": "pytorch", "download_approved_by": approved_by,
        }


class DenseIndex:
    """faiss IndexFlatIP over L2-normalized float32 vectors, rows in catalog key order."""

    def __init__(self, vectors: np.ndarray, keys: list[tuple[str, str]], manifest: dict[str, Any]):
        self.vectors, self.keys, self.manifest = vectors, keys, manifest
        self.row_of = {pid: i for i, (_, pid) in enumerate(keys)}
        self.index = faiss.IndexFlatIP(vectors.shape[1])
        self.index.add(np.ascontiguousarray(vectors, dtype=np.float32))

    @classmethod
    def build(cls, vectors: np.ndarray, keys: list[tuple[str, str]], *, index_id: str, model: dict[str, Any],
              catalog_sha256: str, build_seconds: float) -> DenseIndex:
        manifest = {
            "index_id": index_id, "index_kind": "vector", "index_type": "flat_ip",
            "faiss_version": faiss.__version__,
            "model_artifact_id": model["artifact_id"], "model_revision": model["base_checkpoint"]["revision"],
            "embedding_dim": int(vectors.shape[1]), "normalization": "l2", "distance": "inner_product",
            "catalog_sha256": catalog_sha256, "serialization_version": model["serialization_version"],
            "n_items": len(keys), "build_seconds": round(build_seconds, 3),
            "embeddings_file": EMBEDDINGS_FILE,
        }
        return cls(vectors, keys, manifest)

    def save(self, directory: Path) -> dict[str, Any]:
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)
        np.save(directory / EMBEDDINGS_FILE, self.vectors)
        self.manifest.update(write_id_map(directory, self.keys))
        self.manifest["embeddings_sha256"] = sha256_file(directory / EMBEDDINGS_FILE)
        self.manifest["size_bytes"] = dir_size(directory)
        write_manifest(directory, self.manifest)
        return self.manifest

    @classmethod
    def load(cls, directory: Path, manifest: dict[str, Any] | None = None) -> DenseIndex:
        manifest = manifest or read_manifest(directory)
        vectors = np.load(Path(directory) / manifest["embeddings_file"], mmap_mode="r")  # faiss holds the RAM copy
        return cls(vectors, read_id_map(directory, manifest), manifest)

    def search(self, query_vec: np.ndarray, k: int) -> list[tuple[int, float]]:
        n = min(k + TIE_MARGIN, len(self.keys))
        scores, rows = self.index.search(query_vec.reshape(1, -1).astype(np.float32), n)
        scores, rows = scores[0], rows[0]
        order = np.lexsort((rows, -scores))[:k]  # score desc, then row (= key) asc (AD-19)
        return [(int(rows[i]), float(scores[i])) for i in order]

    def score_rows(self, query_vec: np.ndarray, rows: list[int]) -> list[float]:
        return [float(s) for s in self.vectors[rows] @ query_vec]
