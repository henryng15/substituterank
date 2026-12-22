"""B0: BM25 over the CT-05 serialization of the CT-03 catalog (E02-REQ-63 … REQ-65)."""

from __future__ import annotations

import re
import time
from collections.abc import Iterable
from importlib import metadata
from pathlib import Path
from typing import Any

import bm25s
import numpy as np

from substituterank.retrieval.manifests import (dir_size, read_id_map, read_manifest, top_k_rows, write_id_map,
                                                write_manifest)

# No stopwords and no stemming: negations such as "without" or "no" must survive (INV-6).
TOKENIZER = {"lowercase": True, "pattern": r"[^\W_]+", "stopwords": None, "stemmer": None}
_TOKEN = re.compile(TOKENIZER["pattern"])
METHOD = "lucene"
BM25_DIR = "bm25s"


def tokenize(text: str) -> list[str]:
    """Lowercase, split on non-alphanumerics; '100w' and 'a2337' stay whole."""
    return _TOKEN.findall(text.lower())


def encode_corpus(texts: Iterable[str]) -> tuple[list[np.ndarray], dict[str, int]]:
    """Token IDs per document (int32 arrays keep 1.2M documents in memory) and the vocabulary."""
    vocab: dict[str, int] = {}
    ids = []
    for text in texts:
        tokens = tokenize(text)
        ids.append(np.fromiter((vocab.setdefault(t, len(vocab)) for t in tokens), dtype=np.int32, count=len(tokens)))
    return ids, vocab


class BM25Index:
    """A bm25s index plus its row -> (product_locale, product_id) map and CT-10 manifest."""

    def __init__(self, model: bm25s.BM25, keys: list[tuple[str, str]], manifest: dict[str, Any]):
        self.model, self.keys, self.manifest = model, keys, manifest
        self.row_of = {pid: i for i, (_, pid) in enumerate(keys)}

    @classmethod
    def build(cls, corpus: tuple[list[np.ndarray], dict[str, int]], keys: list[tuple[str, str]], *, k1: float,
              b: float, index_id: str, catalog_sha256: str, serialization_version: str) -> BM25Index:
        t0 = time.monotonic()
        model = bm25s.BM25(k1=k1, b=b, method=METHOD)
        model.index((corpus[0], dict(corpus[1])), show_progress=False)
        manifest = {
            "index_id": index_id, "index_kind": "bm25",
            "index_type": f"bm25s-{metadata.version('bm25s')}", "method": METHOD,
            "k1": k1, "b": b, "tokenizer": TOKENIZER,
            "model_artifact_id": None, "model_revision": None, "embedding_dim": None,
            "normalization": None, "distance": None,
            "catalog_sha256": catalog_sha256, "serialization_version": serialization_version,
            "n_items": len(keys), "build_seconds": round(time.monotonic() - t0, 3),
        }
        return cls(model, keys, manifest)

    def save(self, directory: Path) -> dict[str, Any]:
        directory = Path(directory)
        self.model.save(str(directory / BM25_DIR), show_progress=False)
        self.manifest.update(write_id_map(directory, self.keys))
        self.manifest["size_bytes"] = dir_size(directory)
        write_manifest(directory, self.manifest)
        return self.manifest

    @classmethod
    def load(cls, directory: Path) -> BM25Index:
        manifest = read_manifest(directory)
        model = bm25s.BM25.load(str(Path(directory) / BM25_DIR))
        return cls(model, read_id_map(directory, manifest), manifest)

    def scores(self, query: str) -> np.ndarray:
        tokens = [t for t in tokenize(query) if t in self.model.vocab_dict]
        if not tokens:
            return np.zeros(len(self.keys), dtype=np.float32)
        return self.model.get_scores(tokens)

    def search(self, query: str, k: int) -> list[tuple[int, float]]:
        scores = self.scores(query)
        return [(int(r), float(scores[r])) for r in top_k_rows(scores, k)]

    def score_rows(self, query: str, rows: list[int]) -> list[float]:
        scores = self.scores(query)
        return [float(scores[r]) for r in rows]
