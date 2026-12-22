"""E06 story 1 fixture: a tiny P-F workspace (validation IDs, S0 record, seeded trace, pf.yaml) and stub pipelines
whose teacher advances a fake clock, so every latency below is hand-computed."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from substituterank.data_processing.split import SCHEMA_VERSION
from substituterank.inference.latency import build_trace, sha256_file
from substituterank.inference.pipeline import SearchPipeline
from tests.integration.test_rerank_stage import SCORES, StubEncoder, StubIndex
from tests.teacher_fixture import FUSED_Q1

QUERIES = {"q1": "usb c cable 100w", "q2": "phone case", "q3": "lightning cable", "q4": "wall charger"}
HARDWARE = {"cpu_model": "Fixture CPU 1", "logical_cpus": 4, "ram_gb": 8.0, "gpu": None}
SPLIT_HASH = "f" * 64


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


class SlowTeacher:
    """Scores from SCORES; each call advances the clock by the next duration (the last one repeats)."""

    artifact_id = "teacher-stub"

    def __init__(self, clock: FakeClock, durations_ms: list[float]):
        self.clock, self.durations, self.calls = clock, durations_ms, 0

    def __call__(self, _query: str, keys: list) -> dict:
        self.clock.now += self.durations[min(self.calls, len(self.durations) - 1)] / 1000
        self.calls += 1
        return {k: SCORES.get(k[1], 0.0) for k in keys}


def stub_pipeline(clock: FakeClock, durations_ms: list[float] | None = None, *, dense: bool = True,
                  dim: int = 384, rerank_k: int = 20) -> SearchPipeline:
    teacher = SlowTeacher(clock, durations_ms) if durations_ms else None
    bm25 = StubIndex(FUSED_Q1, "stub-bm25")
    bm25.manifest.update(size_bytes=2_000_000, build_seconds=1.5, index_type="bm25s")
    dense_index = None
    if dense:
        dense_index = StubIndex(FUSED_Q1, f"stub-dense-d{dim}")
        dense_index.manifest.update(size_bytes=dim * 10_000, build_seconds=3.0, index_type="flat_ip",
                                    embedding_dim=dim)
    return SearchPipeline(bm25=bm25, dense=dense_index, encoder=StubEncoder() if dense else None, teacher=teacher,
                          rerank_k=rerank_k, clock=clock)


def factory(clock: FakeClock, durations_ms: list[float]) -> Callable[[Path], SearchPipeline]:
    """`make_pipeline` for `run_experiment`: a fresh stub per variant, shaped by the resolved pipeline config."""
    def make(path: Path) -> SearchPipeline:
        cfg = yaml.safe_load(Path(path).read_text())
        teacher = (cfg.get("rerank") or {}).get("teacher_dir")
        return stub_pipeline(clock, durations_ms if teacher else None,
                             dim=int(cfg["dense"].get("embedding_dim") or 384))
    return make


def workspace(root: Path, *, trace_ids: list[str] | None = None, experiments: dict[str, Any] | None = None,
              replay: dict[str, Any] | None = None, s0_hardware: dict[str, Any] | None = None) -> Path:
    """Write the data folder, S0 run, base pipeline config, trace and pf.yaml under `root`; return pf.yaml."""
    processed = root / "processed"
    (processed / "splits").mkdir(parents=True)
    pd.DataFrame({"query_id": [*QUERIES, "qt9"], "query": [*QUERIES.values(), "frozen query"],
                  "split": ["train"] * 4 + ["test"]}).to_parquet(processed / "examples.parquet", index=False)
    (processed / "splits" / "validation.txt").write_text("\n".join(QUERIES) + "\n")
    (processed / "splits" / "MANIFEST.json").write_text(json.dumps({
        "schema_version": SCHEMA_VERSION, "split_manifest_sha256": SPLIT_HASH,
        "splits": {"validation": {"query_ids_file": "validation.txt", "frozen": False},
                   "test_official": {"query_ids_file": "test_official.txt", "frozen": True}}}))
    (root / "data.yaml").write_text(yaml.safe_dump({"processed_dir": str(processed)}))
    s0 = root / "experiments" / "s0-hardware-probe"
    s0.mkdir(parents=True)
    (s0 / "run.json").write_text(json.dumps({"hardware": s0_hardware or HARDWARE}))
    (root / "pipeline.yaml").write_text(yaml.safe_dump({
        "data_config": str(root / "data.yaml"), "models_dir": str(root / "models"),
        "bm25": {"index_id": "stub-bm25"}, "dense": {"index_id": "stub-dense", "artifact_id": "stub-encoder"},
        "rerank": {"teacher_dir": None, "rerank_k": 20}}))
    trace = root / "trace.jsonl"
    queries = {**QUERIES, "qt9": "frozen query"}
    meta = build_trace(QUERIES, 7, trace, split_manifest_sha256=SPLIT_HASH)
    if trace_ids:  # this exact order, as a hand-edited trace file would hold
        trace.write_text("".join(json.dumps({"query_id": q, "query": queries[q]}) + "\n" for q in trace_ids))
        Path(f"{trace}.meta.json").write_text(json.dumps({**meta, "sha256": sha256_file(trace)}))
    cfg = {"seed": 13, "data_config": str(root / "data.yaml"), "pipeline_config": str(root / "pipeline.yaml"),
           "serving_hardware_run": str(s0), "traces_dir": str(root / "traces"),
           "trace": {"file": str(trace), "seed": 7},
           "replay": {"system": "B4", "top_k": 5, "rerank_k": 20, "warmup_requests": 0, "concurrency": 1,
                      "num_threads": None, "max_load_1m": None, **(replay or {})},
           "pipeline": {"rerank": {"teacher_dir": str(root / "teacher")}},
           "experiments": experiments or {"teacher_only": {"reference": "teacher_only",
                                                           "variants": {"teacher_only": {}}}}}
    path = root / "pf.yaml"
    path.write_text(yaml.safe_dump(cfg, sort_keys=False))  # variant order is report row order
    return path


def rows(path: Path) -> list[dict[str, Any]]:
    return [json.loads(ln) for ln in Path(path).read_text().splitlines() if ln.strip()]


def report_of(run_dir: Path) -> dict[str, Any]:
    return json.loads((Path(run_dir) / "metrics.json").read_text())
