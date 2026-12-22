"""Shared fixture for the challenge-set tooling (E05 stories 5.2 and 5.3); see tests/fixtures/challenge/README.md."""

from __future__ import annotations

import copy
import csv
import json
from pathlib import Path

import pandas as pd

from substituterank.constraints.attribute_store import build_store
from substituterank.constraints.product_rules import extract_product
from substituterank.constraints.schema import load_registry
from substituterank.data_processing.split import manifest_hash
from tests.conftest import REPO_ROOT, load_tiny_frames

CHALLENGE = REPO_ROOT / "tests" / "fixtures" / "challenge"
CASES = json.loads((REPO_ROOT / "tests" / "fixtures" / "constraints" / "cases.json").read_text())
ITEMS = [json.loads(line) for line in (CHALLENGE / "items.jsonl").read_text().splitlines() if line.strip()]
GUIDELINES = CHALLENGE / "guidelines.md"
TRAIN, VALIDATION, TEST = ["1", "2", "8", "9"], ["3", "4"], ["5", "6"]  # validation as in s1_fixture
UNSEEN = ["P006", "P007"]
EXTRA_QUERIES = {"8": ("usb-c cable at least 100W", ["K-100", "K-65", "P001", "P002"]),  # holds the v0 pair
                 "9": ("usb-c cable at least 80W", ["K-100", "K-65"])}  # a training-portion counterfactual


def items() -> list[dict]:
    return copy.deepcopy(ITEMS)


def products() -> dict[str, dict]:
    """esci_tiny US products, the story 5.1 case products and K-100 / K-65, keyed by product_id."""
    tiny = load_tiny_frames()["products"]
    out = {r["product_id"]: r for r in tiny[tiny["product_locale"] == "us"].to_dict("records")}
    out.update(CASES["products"])
    out.update({k: v for k, v in json.loads((CHALLENGE / "products.json").read_text()).items() if k != "_note"})
    return out


def rows_by_pid() -> dict[str, list[dict]]:
    registry = load_registry()
    return {pid: extract_product(p, registry=registry) for pid, p in products().items()}


def store() -> pd.DataFrame:
    """The CT-07 attribute store of every fixture product (values as JSON text, like the real store)."""
    frame = pd.DataFrame(list(products().values()))
    return build_store(frame, load_registry())


def examples() -> pd.DataFrame:
    """esci_tiny US judged pairs plus train queries 8 and 9 (query_id as text)."""
    tiny = load_tiny_frames()["examples"]
    tiny = tiny[tiny["product_locale"] == "us"][["query_id", "query", "product_id"]].astype({"query_id": str})
    extra = [{"query_id": q, "query": text, "product_id": p} for q, (text, pids) in EXTRA_QUERIES.items() for p in pids]
    return pd.concat([tiny, pd.DataFrame(extra)], ignore_index=True)


def split_manifest(root: Path) -> Path:
    """A CT-04 manifest: train 1, 2, 8, 9; validation 3, 4; test 5, 6; unseen products P006, P007."""
    root.mkdir(parents=True, exist_ok=True)
    splits = {}
    for name, ids in (("train", TRAIN), ("validation", VALIDATION), ("test_official", TEST),
                      ("test_unseen_product", ["5"])):
        (root / f"{name}.txt").write_text("".join(f"{i}\n" for i in ids))
        splits[name] = {"query_ids_file": f"{name}.txt", "n_queries": len(ids),
                        "frozen": name.startswith("test")}
    splits["challenge"] = {"freeze_manifest": None, "frozen": True}
    (root / "unseen_product_ids.txt").write_text("".join(f"{p}\n" for p in UNSEEN))
    manifest = {"schema_version": 1, "seed": 13, "splits": splits, "unseen_product_ids_file": "unseen_product_ids.txt"}
    manifest["split_manifest_sha256"] = manifest_hash(manifest)
    (root / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return root / "MANIFEST.json"


def fill_sheet(sheet: Path, gold: list[dict], flips: dict[tuple[str, str], str] | None = None) -> Path:
    """Fill a blank review sheet with each candidate's gold states; `flips` sets every state of one candidate."""
    states = {(it["item_id"], c["product_id"]): [s["state"] for s in c["gold_states"]]
              for it in gold for c in it["candidates"]}
    with sheet.open(newline="") as fh:
        reader = csv.DictReader(fh)
        fields, rows = reader.fieldnames, list(reader)
    for row in rows:
        key = (row["item_id"], row["product_id"])
        row["state"] = (flips or {}).get(key) or states[key][int(row["constraint_no"]) - 1]
    with sheet.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return sheet
