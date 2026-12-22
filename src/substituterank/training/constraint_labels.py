"""Head 2 weak labels from E05's constraint training set (E04-REQ-54 … REQ-56; INV-2, INV-10; OQ-6 v1 proposal).

The hand-off is E05's `constraints.training_set` run: its `run.json` names the JSONL (`output`) and states
`output_sha256`, `split_manifest_sha256` and `handoff_schema_version`. Each `pair` row holds `query_id`, `query`,
`product_id` and `constraint_label`: the pair-level state (`pair_state` of its CT-08 checks) or null (no usable
label, e.g. below a later OQ-6 confidence cut-off). Counterfactual link rows add no label (their two pair rows
carry it). The trainer config names the expected producer run and hashes (`constraint_labels`); any mismatch, a
row outside the train split or a challenge pair stops the run before step 1. Rows the file does not label stay
masked in L_constraint.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from substituterank.data_processing.split import normalize_query
from substituterank.models.multitask_ranker import CONSTRAINT_ORDER
from substituterank.retrieval.manifests import sha256_file

SCHEMA_VERSION = 1
PRODUCER_CAPABILITY, PRODUCER_NAME = "constraints", "constraint-training-set"
PRODUCER = ("E05's constraint training set: a `constraints` run record named constraint-training-set "
            "(python -m substituterank.constraints.training_set) with output, output_sha256, split_manifest_sha256 "
            "and handoff_schema_version (OQ-6)")
CONTRACT_KEYS = ("producer_run", "schema_version", "sha256", "split_manifest_sha256")


class ConstraintLabelError(ValueError):
    """The constraint set breaks the E05 hand-off contract, the train split or INV-10; nothing trains."""


def pair_state(states: list[str]) -> str | None:
    """Pair-level state of one (query, product): violated if any check is, else unknown if any is, else
    satisfied; None without checks."""
    if not states:
        return None
    return next((s for s in ("violated", "unknown") if s in states), "satisfied")


def load_constraint_labels(spec: dict[str, Any], *, train_ids: set[str], banned_pairs: set[tuple[str, str]],
                           split_manifest_sha256: str) -> list[dict[str, Any]]:
    """The label rows of the configured E05 set after every contract, split and challenge check."""
    run = Path(spec.get("producer_run") or "")
    rec_path = run / "run.json"
    rec = json.loads(rec_path.read_text()) if rec_path.is_file() else {}
    if (rec.get("capability") != PRODUCER_CAPABILITY or f"-{PRODUCER_NAME}-" not in str(rec.get("run_id"))
            or not rec.get("output")):
        raise ConstraintLabelError(f"{run}: constraint labels come only from {PRODUCER} (E04-REQ-54)")
    path = Path(rec["output"])
    actual = sha256_file(path)
    checks = (("schema_version", rec.get("handoff_schema_version"), spec["schema_version"]),
              ("sha256", actual, spec["sha256"]), ("sha256", rec.get("output_sha256"), actual),
              ("split_manifest_sha256", rec.get("split_manifest_sha256"), spec["split_manifest_sha256"]),
              ("split_manifest_sha256", split_manifest_sha256, spec["split_manifest_sha256"]))
    for field, have, want in checks:
        if have != want:
            raise ConstraintLabelError(f"constraint set {path}: {field} {have!r} differs from {want!r} "
                                       "(E04-REQ-55)")
    rows = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    train = {str(q) for q in train_ids}
    out = []
    for r in rows:
        pid = r.get("product_id")
        if str(r["query_id"]) not in train:
            raise ConstraintLabelError(f"constraint row ({r['query_id']}, {pid}) is not a train query "
                                       "(E04-REQ-56, INV-2)")
        if (normalize_query(r["query"]), pid) in banned_pairs:
            raise ConstraintLabelError(f"constraint row ({r['query_id']}, {pid}) is a challenge item pair (INV-10)")
        if r.get("kind", "pair") != "pair":
            continue
        if r.get("constraint_label") not in (*CONSTRAINT_ORDER, None):
            raise ConstraintLabelError(f"constraint row ({r['query_id']}, {pid}): label {r.get('constraint_label')!r}"
                                       f" is not one of {CONSTRAINT_ORDER} or null")
        out.append({"query_id": str(r["query_id"]), "product_id": pid, "constraint_label": r.get("constraint_label")})
    return out


def label_column(rows: pd.DataFrame, labels: list[dict[str, Any]]) -> list[int]:
    """Per training row the label index in `CONSTRAINT_ORDER`, or −1 (masked) when the set gives none."""
    index = {(r["query_id"], r["product_id"]): CONSTRAINT_ORDER.index(r["constraint_label"])
             for r in labels if r["constraint_label"] is not None}
    return [index.get((str(q), p), -1) for q, p in zip(rows["query_id"], rows["product_id"])]
