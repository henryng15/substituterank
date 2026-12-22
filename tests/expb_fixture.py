"""Story 3.3 fixtures: the hand-made F-MINE query, a hand-written split manifest and an experiment B workspace."""

from __future__ import annotations

import json
from pathlib import Path

import yaml

from tests.b2_fixture import make_b2_workspace

# F-MINE (story 3.3 Verification): q1's BM25 candidates, best first; margin 0.10, so the threshold is 0.80 - 0.10.
F_MINE_SCORES = {"p1": 0.80, "p2": 0.78, "p3": 0.75, "p5": 0.72, "p7": 0.70, "p6": 0.65, "p4": 0.60}
F_MINE_JUDGED = {"p1": "E", "p2": "S", "p3": "C", "p4": "I"}
F_MINE_CANDIDATES = sorted(F_MINE_SCORES.items(), key=lambda kv: -kv[1])
QUERIES = {"q1": "usb c cable 100w", "q3": "phone case without ring", "q5": "wall charger 65w"}


def ranked(candidates: dict[str, list[tuple[str, float]]], scores: dict[str, dict[str, float]]):
    """A stand-in for the BM25 branch: query text -> (top candidates, score of any product)."""
    by_text = {QUERIES[q]: q for q in candidates}

    def rank(text: str):
        q = by_text[text]
        return list(candidates[q]), scores[q].get

    return rank


def f_mine_ranked():
    return ranked({"q1": F_MINE_CANDIDATES}, {"q1": F_MINE_SCORES})


def split_manifest(root: Path, train: list[str], validation: list[str]) -> Path:
    """A minimal CT-04 manifest: only the ID lists the train guard reads."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "train.txt").write_text("\n".join(train) + "\n")
    (root / "validation.txt").write_text("\n".join(validation) + "\n")
    splits = {"train": {"query_ids_file": "train.txt"}, "validation": {"query_ids_file": "validation.txt"}}
    manifest = {"schema_version": 1, "split_manifest_sha256": "fixture", "splits": splits}
    (root / "MANIFEST.json").write_text(json.dumps(manifest))
    return root / "MANIFEST.json"


def make_expb_workspace(root: Path, **negatives) -> tuple[Path, Path]:
    """(b2.yaml, expb.yaml) on the esci_tiny workspace; expb differs only in `negatives` and the output names."""
    a_path = make_b2_workspace(root)
    cfg = yaml.safe_load(a_path.read_text())
    cfg["dense"].update(index_id="b2-expb-bge-small-ft-flatip", artifact_id="bi_encoder-b2-expb-bge-small-ft")
    cfg["negatives"] = {"source": "bm25", "index_id": cfg["bm25"]["index_id"], "round": 1, "top_k": 5,
                        "per_query": 3, "margin_grid": [0.5, 1.0, 2.0], "unjudged_below_margin": "keep",
                        "dir": str(root / "negatives" / "expb-bm25-r1"), "parity_with": str(a_path), **negatives}
    b_path = root / "expb.yaml"
    b_path.write_text(yaml.safe_dump(cfg))
    return a_path, b_path
