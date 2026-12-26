"""E07 story 1 fixture `serving-mini` (tests/fixtures/serving/serving-mini.json), a TestClient and a pipeline spy.

`build_workspace` turns the ten hand-made US products into a processed catalog, CT-07 attribute rows, a BM25 index and
a flat-IP index over the random-init tiny encoder (CT-09 / CT-10 manifests, `schema_version` 1), and stub student and
teacher folders. The served system is B8 (calibrated student, router, teacher escalation, constraint stages). The stub
artifacts stand in for `TeacherScorer.load` only; manifests, the AD-9 check and every stage are the serving code.

Variants (story Verification names): `teacher-timeout` (every query routes; the teacher sleeps 200 ms against the
50 ms deadline and reverses the student order), `no-rerank` (student and teacher folders missing), `index-mismatch`
(dense index manifest `embedding_dim` 16, encoder 8). `bm25-down`, `retrieval-down` and `extractor-fails` make a
stage raise per request (`break_stage`). The TestClient talks to the app in memory (no port): sockets stay blocked.
"""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
import yaml
from fastapi.testclient import TestClient

from api.app import create_app
from substituterank.data_processing import preprocess
from substituterank.data_processing.download import write_manifest as write_raw_manifest
from substituterank.evaluation.run_baselines import load_catalog
from substituterank.models.multitask_ranker import LABEL_ORDER, TeacherRefused
from substituterank.retrieval.bm25 import BM25Index, encode_corpus
from substituterank.retrieval.dense import DenseIndex, Encoder
from substituterank.retrieval.manifests import read_manifest, write_manifest
from substituterank.training.calibrate import write_calibrator
from tests.conftest import EXAMPLES_FILE, PRODUCTS_FILE, REPO_ROOT, SOURCES_FILE
from tests.s1_fixture import TINY_REVISION, edit_manifest, tiny_encoder

SERVING = yaml.safe_load((REPO_ROOT / "configs" / "serving.yaml").read_text())
MINI = json.loads((REPO_ROOT / "tests" / "fixtures" / "serving" / "serving-mini.json").read_text())
Q1, Q2, Q4 = (MINI["queries"][q] for q in ("Q1", "Q2", "Q4"))
PRODUCTS = {p["product_id"]: p for p in MINI["products"]}
TITLES = [p["title"] for p in MINI["products"]]
CT15_DEGRADED = {"teacher_timeout", "no_rerank", "lexical_only", "dense_only", "query_unparsed"}
ARTIFACTS = {"fx-bi-encoder", "fx-student", "calibrator-fx-student", "fx-teacher", "fx-bm25", "fx-flat-ip"}
TEMPERATURE = 2.0       # the fixture calibrator's T: the stub student's logits are T·log p, so calibrated p is exact
GAIN = [1.0, 1.0, 1.0, 0.0]
HEAD2_FX002 = [0.99, 0.005, 0.005]   # stub teacher Head 2 on FX-002 (CONSTRAINT_ORDER): "satisfied" 0.99 (INV-12)
UNITS = {"power_w": "W", "length_m": "m"}

assert all(abs(sum(p["probs"][:3]) - p["score"]) < 1e-9 and LABEL_ORDER[int(np.argmax(p["probs"]))] == p["verdict"]
           for p in MINI["products"])  # the table's scores and verdicts hold together


class StubScorer:
    """`TeacherScorer.load` stand-in: reads the CT-09 MANIFEST.json (missing: ManifestError → refused, FP-2) and
    `stub.json` (fixed score, ESCI logits and Head 2 probabilities per product; `sleep_ms` per call)."""

    def __init__(self, manifest: dict[str, Any], stub: dict[str, Any]):
        self.manifest, self.artifact_id, self.gain_weights = manifest, manifest["artifact_id"], manifest["gain_weights"]
        self.stub, self.head2_calls = stub, 0

    @classmethod
    def load(cls, directory: Path, *, role: str, **_: Any) -> StubScorer:
        manifest = read_manifest(directory)
        if manifest.get("role") != role:
            raise TeacherRefused("role", f"{directory}: role {manifest.get('role')} is not {role}")
        return cls(manifest, json.loads((Path(directory) / "stub.json").read_text()))

    def __call__(self, _query: str, keys: list) -> dict:
        time.sleep(self.stub.get("sleep_ms", 0) / 1000)
        return {k: self.stub["scores"][k[1]] for k in keys}

    def esci_logits(self, _query: str, keys: list) -> dict:
        return {k: self.stub["logits"][k[1]] for k in keys}

    def constraint_probs(self, _query: str, keys: list) -> dict:
        self.head2_calls += 1
        return {pid: self.stub["head2"][pid] for _, pid in keys if pid in self.stub.get("head2", {})}


def _stub(directory: Path, artifact_id: str, role: str, **stub: Any) -> None:
    write_manifest(directory, {"artifact_id": artifact_id, "role": role, "label_order": LABEL_ORDER,
                               "gain_weights": GAIN, "files": []})
    (directory / "stub.json").write_text(json.dumps(stub))


def _raw(root: Path) -> Path:
    """The products as a raw ESCI-format folder: one hand-made train query judging every product."""
    raw = root / "raw"
    raw.mkdir(parents=True)
    blank = dict.fromkeys(("product_description", "product_bullet_point", "product_brand", "product_color"), None)
    pd.DataFrame([{"product_id": p["product_id"], "product_locale": "us", "product_title": p["title"], **blank}
                  for p in MINI["products"]], dtype="string").to_parquet(raw / PRODUCTS_FILE, index=False)
    pd.DataFrame([{"example_id": i + 1, "query": "usb-c cable", "query_id": 1, "product_id": p["product_id"],
                   "product_locale": "us", "esci_label": p["verdict"], "small_version": 1, "large_version": 1,
                   "split": "train"} for i, p in enumerate(MINI["products"])]).to_parquet(raw / EXAMPLES_FILE,
                                                                                         index=False)
    pd.DataFrame([{"query_id": 1, "source": "fixture"}]).to_csv(raw / SOURCES_FILE, index=False)
    write_raw_manifest(raw, approved_by="fixture", source_url="fixture://serving-mini", source_revision="fixture")
    return raw


def _attributes(path: Path) -> None:
    rows = [{"product_locale": "us", "product_id": pid, "attribute": a, "value": json.dumps(v),
             "unit": UNITS.get(a), "raw_text": str(v), "evidence_field": "title", "evidence_span": None,
             "extractor": "fixture", "extractor_version": "fixture", "confidence": None, "schema_version": "v0"}
            for pid, p in PRODUCTS.items() for a, v in p["attributes"].items()]
    pd.DataFrame(rows).to_parquet(path, index=False)


def build_workspace(root: Path) -> Path:
    """Build serving-mini under `root`; returns its pipeline config (retrieval.yaml shape + `constraints`)."""
    data = {"seed": 13, "locale": "us", "conflict_rule": "majority", "raw_dir": str(_raw(root)),
            "processed_dir": str(root / "processed"), "serialization": {"version": "v1"}}
    (root / "data.yaml").write_text(yaml.safe_dump(data))
    assert preprocess.main(["--config", str(root / "data.yaml"), "--experiments", str(root / "exp_data"),
                            "--tracker", "none"]) == 0
    models, indexes = root / "models", root / "indexes"
    cfg = {"seed": 13, "data_config": str(root / "data.yaml"), "indexes_dir": str(indexes), "models_dir": str(models),
           "bm25": {"index_id": "fx-bm25"},
           "dense": {"index_id": "fx-flat-ip", "artifact_id": "fx-bi-encoder", "model_id": "fixture/tiny-random",
                     "revision": TINY_REVISION, "model_dir": None, "max_seq_length": 32, "query_prefix": "",
                     "pooling": "cls", "batch_size": 4},
           "fusion": {"k": 60, "branch_depth": 100},
           "rerank": {"student_dir": str(models / "fx-student"), "teacher_dir": str(models / "fx-teacher"),
                      "rerank_k": 20, "deadline_ms": None, "batch_size": 4, "device": "cpu",
                      "cascade": {"signal": "entropy", "threshold": 0.0, "teacher_deadline_ms": 50,
                                  "calibrator_dir": str(models / "calibrator-fx-student")}},
           "constraints": {"attribute_store": str(root / "attributes.parquet"), "violation_policy": "filter",
                           "soft_weight": 0.05}}
    keys, texts, info = load_catalog(cfg)
    BM25Index.build(encode_corpus(texts), keys, k1=1.2, b=0.75, index_id="fx-bm25", **info).save(indexes / "fx-bm25")
    encoder = Encoder(tiny_encoder(models / "fx-bi-encoder"), max_seq_length=32, pooling="cls")
    model_m = encoder.model_manifest(cfg["dense"], serialization_version=info["serialization_version"], run_id=None,
                                     split_manifest_sha256=None, approved_by="fixture")
    write_manifest(models / "fx-bi-encoder", model_m)
    DenseIndex.build(encoder.encode(texts), keys, index_id="fx-flat-ip", model=model_m,
                     catalog_sha256=info["catalog_sha256"], build_seconds=0.0).save(indexes / "fx-flat-ip")
    _attributes(root / "attributes.parquet")
    scores = {pid: p["score"] for pid, p in PRODUCTS.items()}
    _stub(models / "fx-student", "fx-student", "student_ce", scores=scores,
          logits={pid: (TEMPERATURE * np.log(p["probs"])).tolist() for pid, p in PRODUCTS.items()})
    _stub(models / "fx-teacher", "fx-teacher", "teacher", scores=scores, head2={"FX-002": HEAD2_FX002})
    _stub(models / "fx-teacher-slow", "fx-teacher", "teacher", scores={p: 1 - s for p, s in scores.items()},
          sleep_ms=200)
    write_calibrator(models, "fx-student", {"temperature": TEMPERATURE, "ece_before": None, "ece_after": None,
                                            "outcome": "fixture"}, run_id="fixture", split_manifest_sha256="fixture")
    path = root / "pipeline.yaml"
    path.write_text(yaml.safe_dump(cfg))
    return path


def variant(pipeline_cfg: Path, tmp: Path, name: str = "serving") -> Path:
    """The pipeline config of a story variant; the workspace itself stays read-only."""
    cfg = yaml.safe_load(pipeline_cfg.read_text())
    models = Path(cfg["models_dir"])
    if name == "teacher-timeout":
        cfg["rerank"]["teacher_dir"] = str(models / "fx-teacher-slow")
    elif name == "no-rerank":
        cfg["rerank"].update(student_dir=str(tmp / "missing-student"), teacher_dir=str(tmp / "missing-teacher"))
    elif name == "index-mismatch":
        shutil.copytree(cfg["indexes_dir"], tmp / "indexes")
        cfg["indexes_dir"] = str(tmp / "indexes")
        edit_manifest(tmp / "indexes" / "fx-flat-ip", embedding_dim=16)
    elif name != "serving":
        raise ValueError(name)
    tmp.mkdir(parents=True, exist_ok=True)
    out = tmp / "pipeline.yaml"
    out.write_text(yaml.safe_dump(cfg))
    return out


def serving_config(pipeline_cfg: Path, tmp: Path, **changes: Any) -> Path:
    """The repo serving.yaml (bounds unchanged) over `pipeline_cfg`, serving B8 unless `system` is given."""
    tmp.mkdir(parents=True, exist_ok=True)
    path = tmp / "serving.yaml"
    path.write_text(yaml.safe_dump({**SERVING, "pipeline_config": str(pipeline_cfg), "system": "B8", **changes}))
    return path


def make_app(pipeline_cfg: Path, tmp: Path, name: str = "serving", **changes: Any):
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("substituterank.inference.pipeline.TeacherScorer", StubScorer)
        return create_app(serving_config(variant(pipeline_cfg, tmp, name), tmp, **changes))


def client(pipeline_cfg: Path, tmp: Path, name: str = "serving", **changes: Any) -> TestClient:
    return TestClient(make_app(pipeline_cfg, tmp, name, **changes))


def _raise(*_args: Any, **_kwargs: Any):
    raise RuntimeError("stage down: secret stack detail")


def break_stage(api: TestClient, monkeypatch, name: str) -> None:
    """`bm25-down`, `retrieval-down` (both branches) or `extractor-fails` (the stub extractor raises, no fallback)."""
    pipeline = api.app.state.pipeline
    if name in ("bm25-down", "retrieval-down"):
        monkeypatch.setattr(pipeline, "retrieve_bm25", _raise)
    if name == "retrieval-down":
        monkeypatch.setattr(pipeline, "retrieve_dense", _raise)
    if name == "extractor-fails":
        monkeypatch.setattr(pipeline.constraints, "extractor", _raise)
        monkeypatch.setattr(pipeline.constraints, "fallback", None)


def spy_on(api: TestClient, monkeypatch) -> list:
    """Record every `SearchPipeline.search` request the app makes."""
    pipeline = api.app.state.pipeline
    calls: list = []
    real = pipeline.search

    def search(request):
        calls.append(request)
        return real(request)

    monkeypatch.setattr(pipeline, "search", search)
    return calls


def ids(response, key: str = "results") -> list[str]:
    """Product IDs of a response (or its JSON body) in served order."""
    body = response if isinstance(response, dict) else response.json()
    return [r["product_id"] for r in body[key]]


def by_id(body: dict, pid: str, key: str = "results") -> dict:
    return next(r for r in body[key] if r["product_id"] == pid)


def check(result: dict, attribute: str) -> dict:
    return next(c for c in result["constraints"] if c["attribute"] == attribute)


def assert_envelope(response, status: int, code: str | None = None) -> dict:
    """CT-15: exactly `{"error": {code, message, request_id}}`, non-empty strings, no trace or product text."""
    assert response.status_code == status, response.text
    body = response.json()
    assert list(body) == ["error"]
    error = body["error"]
    assert set(error) == {"code", "message", "request_id"}
    assert all(isinstance(v, str) and v for v in error.values())
    assert "Traceback" not in response.text and not any(t in response.text for t in TITLES)
    if code is not None:
        assert error["code"] == code
    return error
