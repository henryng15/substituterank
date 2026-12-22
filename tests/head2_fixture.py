"""E04 story 3 fixture: a hand-made E05 constraint-set producer run (OQ-6 v1 shape) and a CT-16 challenge freeze.

Hand-made test inputs, not measurements (D-002). The producer run looks like E05's `constraints.training_set`
record: run.json with `output`, `output_sha256`, `split_manifest_sha256` and `handoff_schema_version`.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

SPLIT_SHA = "a" * 64
RUN_ID = "20261222-120000-constraints-constraint-training-set-s13"


def label_rows(n: int = 12, labelled: dict[int, str] | None = None, query_ids: list[str] | None = None) -> list[dict]:
    """`n` pair rows (`q<i>`, `B0<i>`); rows in `labelled` carry that label, the rest null."""
    labelled = {0: "satisfied", 2: "violated", 5: "unknown", 7: "violated", 9: "satisfied"} if labelled is None \
        else labelled
    qids = query_ids or [f"q{i // 3}" for i in range(n)]
    return [{"row_id": f"ctr-{qids[i]}-B{i:03d}", "kind": "pair", "query_id": qids[i], "query": f"query {qids[i]}",
             "product_id": f"B{i:03d}", "constraint_label": labelled.get(i)} for i in range(n)]


def write_producer(root: Path, rows: list[dict], *, split_sha: str = SPLIT_SHA, **record) -> tuple[Path, dict]:
    """(producer run folder, matching trainer `constraint_labels` spec)."""
    run = root / RUN_ID
    run.mkdir(parents=True, exist_ok=True)
    out = root / "constraint_training" / "rules-v0.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
    sha = hashlib.sha256(out.read_bytes()).hexdigest()
    (run / "run.json").write_text(json.dumps({
        "run_id": RUN_ID, "capability": "constraints", "output": str(out), "output_sha256": sha,
        "split_manifest_sha256": split_sha, "handoff_schema_version": 1, **record}))
    return run, {"producer_run": str(run), "schema_version": 1, "sha256": sha, "split_manifest_sha256": split_sha}


def write_freeze(root: Path, items: list[dict]) -> Path:
    """A CT-16 FREEZE.json over `items` (items.jsonl beside it)."""
    root.mkdir(parents=True, exist_ok=True)
    path = root / "items.jsonl"
    path.write_text("".join(json.dumps(it, sort_keys=True) + "\n" for it in items))
    (root / "FREEZE.json").write_text(json.dumps({"version": "v-fixture", "n_items": len(items),
                                                  "items_file": path.name,
                                                  "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}))
    return root / "FREEZE.json"


def item(item_id: str, query: str, constraint_type: str, candidates: dict[str, list[str]]) -> dict:
    """One CT-16 item; `candidates`: product_id -> gold states of its hard constraints."""
    return {"item_id": item_id, "version": "v-fixture", "query": query, "constraint_type": constraint_type,
            "candidates": [{"product_id": p, "gold_eligible": "violated" not in states,
                            "gold_states": [{"attribute": "a", "state": s} for s in states]}
                           for p, states in candidates.items()]}
