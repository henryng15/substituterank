"""CT-14 SearchPipeline: retrieval skeleton (E02-REQ-70 … REQ-77), the fused RRF pool (E03-REQ-65 … REQ-79)
the teacher rerank stage with its `no_rerank` fallback (E04-REQ-19 … REQ-26, FP-2) and the E06 student in the
`rerank_student` slot with the same fallback (B7), and the E05 constraint stages `extract`, `verify` and
`rank_and_explain` for B6-rules (B4 + rules; E05-REQ-30 … REQ-37, FP-3, AD-20), and the E06 B8 cascade: the
calibrated student in `rerank_student`, the router, and teacher escalation in `rerank_teacher` with FP-1
`teacher_timeout` (E06-REQ-52 … REQ-61). Results carry the CT-15 fields (E07 story 1): `title` from the catalog,
`verdict` and `confidence` from the calibrated student distribution (B8 head only), `explanation` from the templates.

Usage: `SearchPipeline.from_config("configs/retrieval.yaml").search(SearchRequest(query=..., system="RRF"))`.
Systems: B0 runs only BM25, B1 only the configured dense index (B1, B2 …), RRF runs both and fuses them,
B4 reranks the top `rerank_k` of the RRF pool with the teacher (`rerank_teacher`), B7 with the student
(`rerank_student`), B6-rules is B4 plus the constraint stages. B8 orders the top `rerank_k` by the student at the
calibrator's temperature and sends the query to the teacher when the configured signal is past its threshold; it runs
the constraint stages when the pipeline has them (`from_config`: an optional `constraints` section names the CT-07
attribute store, `violation_policy` and `soft_weight`; rule extractor). `rank_pool` runs the stages after `fuse` on a
given pool (evaluation only: a stored B4 list or a challenge item's candidates).
"""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field

from substituterank.common.config import load_config
from substituterank.constraints.challenge import store_rows
from substituterank.constraints.stage import QUERY_UNPARSED, ConstraintStage
from substituterank.models.cross_encoder import resolve_device
from substituterank.models.multitask_ranker import LABEL_ORDER, ROLE, STUDENT_ROLE, TeacherRefused, TeacherScorer
from substituterank.ranking.router import ENTROPY_TOP, check_router, routes, signals, softmax
from substituterank.retrieval.bm25 import BM25Index
from substituterank.retrieval.dense import DenseIndex, Encoder, model_dir
from substituterank.retrieval.fusion import Key, RetrievalUnavailable, rrf_fuse
from substituterank.retrieval.manifests import MANIFEST_FILE, ManifestError, compat_mismatch, read_manifest

STAGES = ["extract", "retrieve_bm25", "retrieve_dense", "fuse", "rerank_student", "rerank_teacher", "verify",
          "rank_and_explain"]
SYSTEM_STAGE = {"B0": "retrieve_bm25", "B1": "retrieve_dense"}
BRANCHES = ("retrieve_bm25", "retrieve_dense")
NO_RERANK = "no_rerank"
TEACHER_TIMEOUT = "teacher_timeout"
CASCADE = "B8"
Teacher = Callable[[str, list[Key]], dict[Key, float]]  # (query, pool keys) -> teacher (or student) score per key
RERANK_STAGE = {"B4": "rerank_teacher", "B6-rules": "rerank_teacher", "B7": "rerank_student", CASCADE: "rerank_student"}
CONSTRAINED = {"B6-rules"}  # systems that need `extract`, `verify` and `rank_and_explain`; B8 runs them when built


class SearchRequest(BaseModel):
    query: str = Field(min_length=1)
    system: Literal["B0", "B1", "RRF", "B4", "B6-rules", "B7", "B8"] = "B0"
    top_k: int = Field(10, ge=1)
    rerank_k: int | None = Field(None, ge=1)  # B4 / B6-rules / B7 / B8 only; None: the pipeline's configured rerank_k
    # Evaluation only (P-A): score just these product IDs instead of the whole catalog.
    candidate_ids: list[str] | None = None
    violation_policy: Literal["filter", "demote"] | None = None  # CT-15 override; None: the stage's configured policy


class SearchResult(BaseModel):
    rank: int
    product_id: str
    product_locale: str
    title: str | None = None         # CT-03 title, when the pipeline loaded the catalog (`from_config`)
    verdict: Literal["E", "S", "C", "I"] | None = None   # argmax of the calibrated student distribution (B8 head)
    score: float
    constraints: list[dict[str, Any]] | None = None  # CT-08 states from the `verify` stage (E05), when built
    eligible: bool | None = None
    confidence: float | None = None  # calibrated probability of `verdict` (B8 head), 0 to 1
    explanation: str | None = None   # template text from `constraints` (AD-11), when the constraint stages ran
    soft_score_adjustment: float | None = None


class SearchResponse(BaseModel):
    request_id: str
    system_id: str
    results: list[SearchResult]
    parsed: dict[str, Any] | None = None  # CT-06 from the `extract` stage (B6-rules)
    excluded: list[SearchResult] = []     # Violated candidates under `filter` (AD-20)
    degraded: list[str] = []
    artifacts: dict[str, list[str]]
    timings_ms: dict[str, float]


class IndexRefused(RuntimeError):
    """The system's index was refused or never built; `field` names the AD-9 mismatch."""

    def __init__(self, system: str, field: str | None):
        self.system, self.field = system, field
        super().__init__(f"{system} unavailable: " + (f"dense index field {field} differs from the encoder "
                                                      "or catalog (AD-9)" if field else "index not built"))


def degraded_modes(served: list[str]) -> list[str]:
    """FP-5 / FP-6 mode for the retrieval branches that serve; FP-7 when none does."""
    if len(served) == len(BRANCHES):
        return []
    if not served:
        return [RetrievalUnavailable.code]
    return ["lexical_only"] if served == ["retrieve_bm25"] else ["dense_only"]


def rerank(keys: list[Key], scores: dict[Key, float]) -> list[tuple[Key, float]]:
    """The pool keys ordered by teacher score, ties by key (AD-19); only pool keys come back (INV-17)."""
    return sorted(((k, float(scores[k])) for k in keys), key=lambda item: (-item[1], item[0]))


def catalog_info(processed_dir: Path) -> dict[str, str]:
    report = json.loads((Path(processed_dir) / "data_quality.json").read_text())
    return {"catalog_sha256": report["catalog_sha256"], "serialization_version": report["serialization_version"]}


class SearchPipeline:
    """One object for every caller (AD-2); B0 and B1 run one branch, RRF runs both and fuses them."""

    def __init__(self, *, bm25: BM25Index | None = None, dense: DenseIndex | None = None,
                 encoder: Encoder | None = None, manifests: list[dict[str, Any]] | None = None,
                 refused: dict[str, str] | None = None, rrf_k: int = 60, branch_depth: int = 100,
                 teacher: Teacher | None = None, student: Teacher | None = None, rerank_k: int = 20,
                 rerank_deadline_ms: float | None = None, constraints: ConstraintStage | None = None,
                 cascade: dict[str, Any] | None = None, titles: dict[Key, str] | None = None,
                 clock: Callable[[], float] = time.perf_counter):
        self.bm25, self.dense, self.encoder = bm25, dense, encoder
        self.refused = dict(refused or {})
        self.rrf_k, self.branch_depth = rrf_k, branch_depth
        self.teacher, self.student = teacher, student
        self.rerank_k, self.rerank_deadline_ms = rerank_k, rerank_deadline_ms
        self.constraints, self.clock, self.titles = constraints, clock, titles or {}
        self.cascade = cascade  # B8: signal, threshold, temperature, teacher_deadline_ms (see `cascade_settings`)
        self.fallback_counts = {NO_RERANK: 0}
        built = {"retrieve_bm25": bm25 is not None, "retrieve_dense": dense is not None and encoder is not None,
                 "rerank_teacher": teacher is not None, "rerank_student": student is not None,
                 **{s: constraints is not None for s in ("extract", "verify", "rank_and_explain")}}
        built["fuse"] = built["retrieve_bm25"] and built["retrieve_dense"]  # RRF needs both branches
        degraded = degraded_modes([s for s in BRANCHES if built[s]])
        if {"rerank_teacher", "rerank_student"} & set(self.refused):  # FP-2 at startup: a configured reranker
            degraded.append(NO_RERANK)                                   # did not load (E04-REQ-25)
        self.health: dict[str, Any] = {
            "status": "degraded" if degraded else "healthy",
            "degraded": degraded,
            "index_ids": [self._index(s).manifest["index_id"] for s in BRANCHES if built[s]],
            "manifests": list(manifests or []),
            "refused": self.refused,
            "loaded_stages": [s for s in STAGES if built.get(s)],
            "absent_stages": [s for s in STAGES if not built.get(s)],
            "fallback_counts": self.fallback_counts,
        }
        if cascade is not None:  # AD-9: a refused (or absent) teacher disables escalation; the student order serves
            self.health["cascade"] = {**cascade, "teacher_escalation": "enabled" if teacher is not None else "disabled",
                                      "teacher_refused": self.refused.get("rerank_teacher")}

    @classmethod
    def from_config(cls, config_path: str | Path, device: str | None = None) -> SearchPipeline:
        """Load CT-09 / CT-10 manifests, run the AD-9 check, record health (CT-14). `device` overrides the
        rerankers' `rerank.device` (a hardware choice, so the config and its hash stay as frozen)."""
        cfg = load_config(config_path)
        data_cfg = load_config(cfg["data_config"])
        processed = Path(data_cfg.get("processed_dir", "data/processed"))
        catalog = catalog_info(processed)
        products = pd.read_parquet(processed / "products.parquet", columns=["product_locale", "product_id",
                                                                             "product_title"])
        titles = dict(zip(zip(products["product_locale"], products["product_id"]), products["product_title"]))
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
            # A reduced-size index (E06) serves with `dense.embedding_dim`; the encoder truncates to it (E06-REQ-18).
            serve_dim = dcfg.get("embedding_dim") or model_m["embedding_dim"]
            field = compat_mismatch({**model_m, "embedding_dim": serve_dim}, index_m, catalog["catalog_sha256"])
            if not field and index_m.get("index_type") == "hnsw" and "ann_recall" not in index_m:
                field = "ann_recall"  # E06-REQ-16: an approximate index is served only with its measured recall
            if not field:
                try:
                    dense = DenseIndex.load(dense_dir, index_m)
                except ManifestError:  # the id map file does not hash to the manifest (AD-9)
                    field = "id_map_sha256"
            if field:
                refused["retrieve_dense"] = field
            else:
                encoder = Encoder(mdir, max_seq_length=model_m["max_seq_len"], query_prefix=model_m["query_prefix"],
                                  pooling=model_m["pooling"], output_dim=dcfg.get("embedding_dim"),
                                  num_threads=dcfg.get("num_threads"))
        fusion = cfg.get("fusion") or {}
        rr = cfg.get("rerank") or {}
        scorers: dict[str, TeacherScorer | None] = {}
        for stage, key, role in (("rerank_teacher", "teacher_dir", ROLE), ("rerank_student", "student_dir",
                                                                         STUDENT_ROLE)):
            scorers[stage] = None
            if not rr.get(key):
                continue
            try:  # configured: a reranker that does not load is refused, not fatal (E04-REQ-23)
                if read_manifest(Path(rr[key])).get("backend") == "onnxruntime":  # E06-REQ-41: an exported student
                    from substituterank.models.onnx_scorer import OnnxScorer

                    scorer = OnnxScorer.load(Path(rr[key]), catalog_version=catalog["serialization_version"],
                                             processed=processed, batch_size=int(rr["batch_size"]), role=role)
                else:
                    scorer = TeacherScorer.load(Path(rr[key]), catalog_version=catalog["serialization_version"],
                                                processed=processed, batch_size=int(rr["batch_size"]),
                                                device=resolve_device(device or rr["device"]), role=role)
                manifests.append(_entry("model", scorer.artifact_id, scorer.manifest))
                scorers[stage] = scorer
            except TeacherRefused as exc:
                refused[stage] = exc.field
            except ManifestError:
                refused[stage] = "manifest"
            except Exception:  # noqa: BLE001 - a broken checkpoint folder degrades to the fused order (FP-2)
                refused[stage] = "load_failed"
        cascade = cascade_settings(rr["cascade"], scorers["rerank_student"]) if rr.get("cascade") else None
        if cascade and cascade["calibrator_id"]:   # it changes the served confidence, so /health names it
            manifests.append(_entry("model", cascade["calibrator_id"],
                                    read_manifest(Path(rr["cascade"]["calibrator_dir"]))))
        cc = cfg.get("constraints")  # B6-rules / B8 constraint stages over the CT-07 store
        store = Path(cc["attribute_store"]) if cc else None   # load: all (rows in memory) or per_request (candidates)
        rows = (lambda ids: store_rows(store, ids)) if cc and cc.get("load") == "per_request" else \
            (store_rows(store) if cc else None)
        constraints = ConstraintStage(rows, policy=cc.get("violation_policy",
                                      "filter"), soft_weight=float(cc.get("soft_weight", 0.05)),
                                      unknown_policy=cc.get("unknown_policy", "below_satisfied")) if cc else None
        return cls(bm25=bm25, dense=dense, encoder=encoder, manifests=manifests, refused=refused,
                   rrf_k=int(fusion.get("k", 60)), branch_depth=int(fusion.get("branch_depth", 100)),
                   teacher=scorers["rerank_teacher"], student=scorers["rerank_student"],
                   rerank_k=int(rr.get("rerank_k", 20)), rerank_deadline_ms=rr.get("deadline_ms"), cascade=cascade,
                   constraints=constraints, titles=titles)

    def available(self, system: str) -> None:
        """Evaluation guard: the system's branches (both for RRF) must be loaded, never degraded."""
        for stage in BRANCHES if system == "RRF" else [SYSTEM_STAGE[system]]:
            if stage in self.refused:
                raise IndexRefused(system, self.refused[stage])
            if stage not in self.health["loaded_stages"]:
                raise IndexRefused(system, None)

    def _index(self, stage: str) -> Any:
        return self.bm25 if stage == "retrieve_bm25" else self.dense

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

    def rerank_teacher(self, query: str, pool: list[tuple[Key, float]], k: int) -> list[tuple[Key, float]] | None:
        """Top `k` of the pool by teacher score, the rest in fused order; None (FP-2) when the teacher is absent,
        raises, misses a pool key or passes the rerank deadline."""
        return self._rerank(self.teacher, query, pool, k, self.rerank_deadline_ms)

    def rerank_student(self, query: str, pool: list[tuple[Key, float]], k: int) -> list[tuple[Key, float]] | None:
        """The same contract with the E06 student (B7)."""
        return self._rerank(self.student, query, pool, k, self.rerank_deadline_ms)

    def rerank_cascade(self, query: str, pool: list[tuple[Key, float]], k: int,
                       probs: dict[Key, np.ndarray] | None = None
                       ) -> tuple[list[tuple[Key, float]], dict[str, float]] | None:
        """B8 first half: the top `k` by the calibrated student, Σₖ wₖ·softmax(z/T)ₖ (E06-REQ-54), and the router
        signals (REQ-52); None (FP-2) like `rerank_student`. `probs`, when given, receives the calibrated
        distribution per head key. Offline sweeps call it too (AD-2)."""
        student = self.student
        if student is None:
            return None
        weights = np.asarray(student.gain_weights, dtype=np.float64)
        probs = {} if probs is None else probs

        def calibrated(q: str, keys: list[Key]) -> dict[Key, float]:
            logits = student.esci_logits(q, keys)
            probs.update((key, softmax(z, self.cascade["temperature"])) for key, z in logits.items())
            return {key: float(probs[key] @ weights) for key in keys}

        reranked = self._rerank(calibrated, query, pool, k, self.rerank_deadline_ms)
        if reranked is None:
            return None
        head = reranked[:k]
        order = [key for key, _ in head]
        return reranked, signals([probs[key] for key in order[:ENTROPY_TOP]], [s for _, s in head], order,
                                 [key for key, _ in pool[:k]])

    def _rerank(self, scorer: Teacher | None, query: str, pool: list[tuple[Key, float]], k: int,
                deadline_ms: float | None) -> list[tuple[Key, float]] | None:
        if scorer is None:
            return None
        head = [key for key, _ in pool[:k]]
        start = self.clock()
        try:
            reranked = rerank(head, scorer(query, head))
        except Exception:  # noqa: BLE001 - FP-2: any teacher failure serves the fused order
            return None
        if deadline_ms is not None and (self.clock() - start) * 1000 > deadline_ms:
            return None
        return reranked + pool[k:]

    def _cascade(self, query: str, pool: list[tuple[Key, float]], k: int, timings: dict[str, float],
                 degraded: list[str], artifacts: dict[str, list[str]],
                 probs: dict[Key, np.ndarray]) -> tuple[list[tuple[Key, float]], int]:
        """B8: calibrated student, then the teacher on a routed query; (served pool, leading same-scale items)."""
        if self.cascade is None:  # never served as B7 under the B8 name (CT-14: not faked)
            raise RuntimeError("B8 needs the cascade settings (rerank.cascade: signal, threshold, calibrator_dir)")
        start = self.clock()
        out = self.rerank_cascade(query, pool, k, probs)
        if self.student is not None:
            timings["rerank_student"] = (self.clock() - start) * 1000
        if out is None:  # FP-2: the fused order (with constraint evaluation when built), no verdicts
            probs.clear()
            degraded.append(NO_RERANK)
            self.fallback_counts[NO_RERANK] += 1
            return pool, len(pool)
        student_order, values = out
        if self.cascade.get("calibrator_id"):
            artifacts["model_artifact_ids"].append(self.cascade["calibrator_id"])
        artifacts["model_artifact_ids"].append(getattr(self.student, "artifact_id", "student"))
        if self.teacher is None or not routes(values, self.cascade["signal"], self.cascade["threshold"]):
            return student_order, k
        start = self.clock()
        deadline = self.cascade.get("teacher_deadline_ms")
        routed = self._rerank(self.teacher, query, student_order, k,
                              self.rerank_deadline_ms if deadline is None else deadline)
        timings["rerank_teacher"] = (self.clock() - start) * 1000
        if routed is None:  # FP-1 (INV-18): the teacher missed its deadline or failed; the student order serves
            degraded.append(TEACHER_TIMEOUT)
            self.fallback_counts[TEACHER_TIMEOUT] = self.fallback_counts.get(TEACHER_TIMEOUT, 0) + 1
            return student_order, k
        artifacts["model_artifact_ids"].append(getattr(self.teacher, "artifact_id", "teacher"))
        return routed, k

    def _extract(self, request: SearchRequest, timings: dict[str, float]) -> dict[str, Any] | None:
        """The CT-06 parse, first in CT-14 order; constrained systems (B6-rules) need it, B8 runs it when built."""
        if request.system not in CONSTRAINED and not (request.system == CASCADE and self.constraints is not None):
            return None
        if self.constraints is None:  # never served as plain B4 under the B6-rules name (CT-14: not faked)
            raise RuntimeError(f"{request.system} needs the constraint stages (extract, verify, rank_and_explain)")
        start = time.perf_counter_ns()
        parsed = self.constraints.extract(request.query)
        timings["extract"] = (time.perf_counter_ns() - start) / 1e6
        return parsed

    def fused(self, request: SearchRequest) -> SearchResponse:
        """Both branches at `branch_depth`, RRF, top `min(top_k, branch_depth)`; a failed branch degrades (FP-5 … 7).

        B4 / B6-rules / B7 keep `max(top_k, rerank_k)` fused candidates, rerank the top `rerank_k` and then cut to
        `top_k`; B6-rules verifies and orders that whole pool before the cut."""
        t0 = time.perf_counter_ns()
        timings: dict[str, float] = {}
        parsed = self._extract(request, timings)
        depth = len(request.candidate_ids) if request.candidate_ids is not None else self.branch_depth
        branch_request = request.model_copy(update={"top_k": depth})
        ranked, served = [], []
        for stage in BRANCHES:
            if stage not in self.health["loaded_stages"]:
                continue
            start = time.perf_counter_ns()
            try:
                hits = getattr(self, stage)(branch_request)
            except Exception:  # noqa: BLE001 - FP-6 (or a dense failure): this branch drops out of the request
                hits = None
            timings[stage] = (time.perf_counter_ns() - start) / 1e6
            if hits is not None:
                keys = self._index(stage).keys
                ranked.append([keys[r] for r, _ in sorted(hits, key=lambda h: (-h[1], h[0]))[:depth]])
                served.append(stage)
        if not served:
            raise RetrievalUnavailable("no retrieval branch returned results (FP-7)")
        k = request.rerank_k or self.rerank_k
        start = time.perf_counter_ns()
        width = max(request.top_k, k) if request.system in RERANK_STAGE else request.top_k
        pool = rrf_fuse(ranked, self.rrf_k)[:min(width, depth)]
        timings["fuse"] = (time.perf_counter_ns() - start) / 1e6
        artifacts = {"index_ids": [self._index(s).manifest["index_id"] for s in served],
                     "model_artifact_ids": [self.dense.manifest["model_artifact_id"]]  # type: ignore[union-attr]
                     if "retrieve_dense" in served else []}
        return self._after_fuse(request, pool, parsed, timings, degraded_modes(served), artifacts, t0)

    def rank_pool(self, request: SearchRequest, pool: list[tuple[Key, float]]) -> SearchResponse:
        """Evaluation only: the stages after `fuse` on a given (key, score) pool in fused order, e.g. a stored B4
        list or a challenge item's candidates (AD-2: the same rerank, verify and ranking code as `search`)."""
        t0 = time.perf_counter_ns()
        timings: dict[str, float] = {}
        parsed = self._extract(request, timings)
        return self._after_fuse(request, list(pool), parsed, timings, [], {"index_ids": [], "model_artifact_ids": []},
                                t0)

    def _after_fuse(self, request: SearchRequest, pool: list[tuple[Key, float]], parsed: dict[str, Any] | None,
                    timings: dict[str, float], degraded: list[str], artifacts: dict[str, list[str]],
                    t0: int) -> SearchResponse:
        stage = RERANK_STAGE.get(request.system)
        k = request.rerank_k or self.rerank_k
        head = len(pool)  # the leading items that share one score scale
        probs: dict[Key, np.ndarray] = {}  # calibrated student distribution per head key (B8): verdict, confidence
        if request.system == CASCADE:
            pool, head = self._cascade(request.query, pool, k, timings, degraded, artifacts, probs)
        elif stage:
            scorer = self.teacher if stage == "rerank_teacher" else self.student
            start = self.clock()
            reranked = getattr(self, stage)(request.query, pool, k)
            if scorer is not None:
                timings[stage] = (self.clock() - start) * 1000
            if reranked is None:
                degraded.append(NO_RERANK)
                self.fallback_counts[NO_RERANK] += 1
            else:
                pool, head = reranked, k
                artifacts["model_artifact_ids"].append(getattr(scorer, "artifact_id", stage.removeprefix("rerank_")))
        items = [{"product_locale": key[0], "product_id": key[1], "score": score} for key, score in pool]
        kept, out = items, []
        if parsed is not None:  # B6-rules / B8; also on the fused order after `no_rerank` (E04-REQ-24)
            assert self.constraints is not None
            start = time.perf_counter_ns()
            items = self.constraints.verify(parsed, items)
            timings["verify"] = (time.perf_counter_ns() - start) / 1e6
            start = time.perf_counter_ns()
            kept, out = self.constraints.rank_and_explain(parsed, items, request.violation_policy, head)
            timings["rank_and_explain"] = (time.perf_counter_ns() - start) / 1e6
            if parsed["parse_status"] != "parsed":
                degraded.append(QUERY_UNPARSED)  # FP-3
        results = [self._result(i + 1, it, probs) for i, it in enumerate(kept[:request.top_k])]
        excluded = [self._result(i + 1, it, probs) for i, it in enumerate(out)]
        timings["total"] = (time.perf_counter_ns() - t0) / 1e6
        return SearchResponse(request_id=uuid.uuid4().hex, system_id=request.system, results=results, parsed=parsed,
                              excluded=excluded, degraded=degraded, artifacts=artifacts, timings_ms=timings)

    def _result(self, rank: int, item: dict[str, Any], probs: dict[Key, np.ndarray]) -> SearchResult:
        key = (item["product_locale"], item["product_id"])
        p = probs.get(key)
        return SearchResult(rank=rank, title=self.titles.get(key), **item, **({} if p is None else {
            "verdict": LABEL_ORDER[int(np.argmax(p))], "confidence": float(np.max(p))}))

    def search(self, request: SearchRequest) -> SearchResponse:
        if request.system in ("RRF", *RERANK_STAGE):
            return self.fused(request)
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


def calibrator(directory: str | Path | None, student: Any) -> tuple[float, str | None]:
    """(temperature, calibrator artifact_id) from the student's `calibrator` CT-09 manifest (E06-REQ-51); (1.0, None)
    without one. A calibrator of another student is refused at startup."""
    if not directory:
        return 1.0, None
    m = read_manifest(Path(directory))
    if m.get("role") != "calibrator" or (student is not None and m.get("calibrates") != student.artifact_id):
        raise ManifestError(f"{directory}: not a calibrator of student {getattr(student, 'artifact_id', None)} "
                            f"(calibrates {m.get('calibrates')!r})")
    return float(m["temperature"]), m["artifact_id"]


def cascade_settings(cfg: dict[str, Any], student: Any) -> dict[str, Any]:
    """B8 settings from `rerank.cascade` (signal, threshold, calibrator_dir, teacher_deadline_ms, router); a learned
    router is refused (E06-REQ-65)."""
    check_router(cfg)
    temperature, calibrator_id = calibrator(cfg.get("calibrator_dir"), student)
    return {"signal": cfg["signal"], "threshold": float(cfg["threshold"]), "temperature": temperature,
            "calibrator_id": calibrator_id, "teacher_deadline_ms": cfg.get("teacher_deadline_ms")}


def _entry(kind: str, ident: str, manifest: dict[str, Any]) -> dict[str, Any]:
    return {"kind": kind, "id": ident, "schema_version": manifest["schema_version"]}
