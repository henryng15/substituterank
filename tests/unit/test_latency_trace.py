"""E06-REQ-01: the seeded validation trace is reproducible and hashed."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from substituterank.inference.latency import build_trace, read_trace, sha256_file

pytestmark = pytest.mark.unit

QUERIES = {"q1": "a", "q2": "b", "q3": "c", "q4": "d"}


def _ids(path: Path) -> list[str]:
    return [json.loads(ln)["query_id"] for ln in path.read_text().splitlines()]


def test_trace_is_seeded_and_hashed(tmp_path: Path):
    a, b, c = (build_trace(QUERIES, s, tmp_path / f"{n}.jsonl", split_manifest_sha256="h")
               for n, s in (("a", 7), ("b", 7), ("c", 8)))
    assert _ids(tmp_path / "a.jsonl") == _ids(tmp_path / "b.jsonl") and sorted(_ids(tmp_path / "a.jsonl")) == list(QUERIES)
    assert a["sha256"] == b["sha256"] == sha256_file(tmp_path / "a.jsonl")
    assert a["seed"] == 7 and c["seed"] == 8 and sorted(_ids(tmp_path / "c.jsonl")) == list(QUERIES)
    assert json.loads((tmp_path / "c.jsonl.meta.json").read_text()) == c and c["split_manifest_sha256"] == "h"
    trace, meta = read_trace(tmp_path / "a.jsonl")
    assert [q for q, _ in trace] == _ids(tmp_path / "a.jsonl") and meta == a
    assert len(build_trace(QUERIES, 7, tmp_path / "n.jsonl", n_queries=2)["sha256"]) == 64
    assert _ids(tmp_path / "n.jsonl") == _ids(tmp_path / "a.jsonl")[:2]
