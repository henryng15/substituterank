"""CT-14 SearchPipeline, retrieval-only skeleton (E02-REQ-70 … REQ-77).

Usage: `SearchPipeline.from_config("configs/retrieval.yaml").search(SearchRequest(query=..., system="B0"))`.
"""

from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from substituterank.common.config import load_config
from substituterank.retrieval.bm25 import BM25Index
from substituterank.retrieval.dense import DenseIndex, Encoder, model_dir
from substituterank.retrieval.manifests import MANIFEST_FILE, compat_mismatch, read_manifest

STAGES = ["extract", "retrieve_bm25", "retrieve_dense", "fuse", "rerank_student", "rerank_teacher", "verify",
          "rank_and_explain"]
SYSTEM_STAGE = {"B0": "retrieve_bm25", "B1": "retrieve_dense"}


class SearchRequest(BaseModel):
    query: str = Field(min_length=1)
    system: Literal["B0", "B1"] = "B0"
    top_k: int = Field(10, ge=1)
    # Evaluation only (P-A): score just these product IDs instead of the whole catalog.
    candidate_ids: list[str] | None = None


class SearchResult(BaseModel):
    rank: int
    product_id: str
    product_locale: str
    score: float


class SearchResponse(BaseModel):
    request_id: str
    system_id: str
    results: list[SearchResult]
    degraded: list[str] = []
    artifacts: dict[str, list[str]]
    timings_ms: dict[str, float]


class IndexRefused(RuntimeError):
    """The system's index was refused or never built; `field` names the AD-9 mismatch."""

    def __init__(self, system: str, field: str | None):
        self.system, self.field = system, field
        super().__init__(f"{system} unavailable: " + (f"dense index field {field} differs from the encoder "
                                                      "or catalog (AD-9)" if field else "index not built"))


def catalog_info(processed_dir: Path) -> dict[str, str]:
    report = json.loads((Path(processed_dir) / "data_quality.json").read_text())
    return {"catalog_sha256": report["catalog_sha256"], "serialization_version": report["serialization_version"]}


class SearchPipeline:
    """One object for every caller (AD-2); each system runs only its own retrieval branch."""

    def __init__(self, *, bm25: BM25Index | None = None, dense: DenseIndex | None = None,
                 encoder: Encoder | None = None, manifests: list[dict[str, Any]] | None = None,
                 refused: dict[str, str] | None = None):
        self.bm25, self.dense, self.encoder = bm25, dense, encoder
        self.refused = dict(refused or {})
        built = {"retrieve_bm25": bm25 is not None, "retrieve_dense": dense is not None and encoder is not None}
        self.health: dict[str, Any] = {
            "status": "degraded" if self.refused else "healthy",
            "manifests": list(manifests or []),
            "refused": self.refused,
            "loaded_stages": [s for s in STAGES if built.get(s)],
            "absent_stages": [s for s in STAGES if not built.get(s)],
        }

    @classmethod
    def from_config(cls, config_path: str | Path) -> SearchPipeline:
        """Load CT-09 / CT-10 manifests, run the AD-9 check, record health (CT-14)."""
        cfg = load_config(config_path)
        data_cfg = load_config(cfg["data_config"])
        catalog = catalog_info(data_cfg.get("processed_dir", "data/processed"))
        indexes = Path(cfg.get("indexes_dir", "indexes"))
        manifests: list[dict[str, Any]] = []
        refused: dict[str, str] = {}
        bm25 = dense = encoder = None
        bm25_dir = indexes / cfg["bm25"]["index_id"]
        if (bm25_dir / MANIFEST_FILE).is_file():
            bm25 = BM25Index.load(bm25_dir)
            manifests.append(_entry("index", bm25.manifest["index_id"], bm25.manifest))
        dcfg = cfg["dense"]
        dense_dir = indexes / dcfg["index_id"]
        if (dense_dir / MANIFEST_FILE).is_file():
            mdir = model_dir(dcfg, cfg.get("models_dir", "models"))
            model_m = read_manifest(mdir)
            index_m = read_manifest(dense_dir)
            manifests += [_entry("model", model_m["artifact_id"], model_m),
                          _entry("index", index_m["index_id"], index_m)]
            field = compat_mismatch(model_m, index_m, catalog["catalog_sha256"])
            if field:
                refused["retrieve_dense"] = field
            else:
                encoder = Encoder(mdir, max_seq_length=model_m["max_seq_len"], query_prefix=model_m["query_prefix"],
                                  pooling=model_m["pooling"])
                dense = DenseIndex.load(dense_dir, index_m)
        return cls(bm25=bm25, dense=dense, encoder=encoder, manifests=manifests, refused=refused)

    def available(self, system: str) -> None:
        stage = SYSTEM_STAGE[system]
        if stage in self.refused:
            raise IndexRefused(system, self.refused[stage])
        if stage not in self.health["loaded_stages"]:
            raise IndexRefused(system, None)

    def retrieve_bm25(self, request: SearchRequest) -> list[tuple[int, float]]:
        assert self.bm25 is not None
        if request.candidate_ids is not None:
            rows = [self.bm25.row_of[p] for p in request.candidate_ids]
            return list(zip(rows, self.bm25.score_rows(request.query, rows)))
        return self.bm25.search(request.query, request.top_k)

    def retrieve_dense(self, request: SearchRequest) -> list[tuple[int, float]]:
        assert self.dense is not None and self.encoder is not None
        qvec = self.encoder.encode([request.query], query=True)[0]
        if request.candidate_ids is not None:
            rows = [self.dense.row_of[p] for p in request.candidate_ids]
            return list(zip(rows, self.dense.score_rows(qvec, rows)))
        return self.dense.search(qvec, request.top_k)

    def search(self, request: SearchRequest) -> SearchResponse:
        self.available(request.system)
        stage = SYSTEM_STAGE[request.system]
        t0 = time.perf_counter_ns()
        hits = getattr(self, stage)(request)
        t1 = time.perf_counter_ns()
        index = self.bm25 if request.system == "B0" else self.dense
        assert index is not None
        hits = sorted(hits, key=lambda h: (-h[1], h[0]))[:request.top_k]  # rows are in key order (AD-19)
        results = [SearchResult(rank=i + 1, product_id=index.keys[r][1], product_locale=index.keys[r][0], score=s)
                   for i, (r, s) in enumerate(hits)]
        artifacts = {"index_ids": [index.manifest["index_id"]],
                     "model_artifact_ids": [index.manifest["model_artifact_id"]] if request.system == "B1" else []}
        t2 = time.perf_counter_ns()
        return SearchResponse(request_id=uuid.uuid4().hex, system_id=request.system, results=results,
                              artifacts=artifacts,
                              timings_ms={stage: (t1 - t0) / 1e6, "total": (t2 - t0) / 1e6})


def _entry(kind: str, ident: str, manifest: dict[str, Any]) -> dict[str, Any]:
    return {"kind": kind, "id": ident, "schema_version": manifest["schema_version"]}
