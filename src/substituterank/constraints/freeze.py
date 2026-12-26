"""Freeze a reviewed challenge-set version (CT-16; E05-REQ-43 … REQ-47, REQ-49, REQ-61 … REQ-63; INV-10, INV-11).

Usage (owner steps, after the review sheet is filled):
  python -m substituterank.constraints.freeze freeze --config configs/challenge.yaml --version v0 \
      --reviewer owner --target 150-250 --drop-pending
  python -m substituterank.constraints.freeze freeze --config configs/challenge.yaml --version v1 \
      --reviewer owner --base data/challenge_sets/v0/FREEZE.json --target 500-1000 \
      [--second-sheet data/audit/challenge/second-annotator.csv] --drop-pending
  python -m substituterank.constraints.freeze check

A version is written once to `<challenge_root>/<version>/` (items.jsonl, guidelines.md, FREEZE.json) and
never edited; a correction or an expansion is a new version, optionally built on a `--base` version.
The freeze publishes the CT-04 `challenge` pointer (path and SHA-256 of FREEZE.json), which the trainers
read; the split manifest hash ignores that pointer, so earlier run records keep their split hash.
"""

from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import shutil
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from substituterank.common.config import load_config
from substituterank.common.run_record import RunContext
from substituterank.constraints.challenge import (
    TYPES,
    ChallengeError,
    check_item,
    hard_constraints,
    read_jsonl,
    read_review,
)
from substituterank.data_processing.split import normalize_query

FREEZE_FILE = "FREEZE.json"
NO_SECOND = ("no second-annotator file: O-10 is open (owner alone, or owner plus a second annotator on "
             "about 100 items)")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def cohen_kappa(a: list, b: list) -> dict[str, Any]:
    """Cohen's kappa of two label lists (any number of classes), with p_o and p_e, rounded to six decimals."""
    n = len(a)
    if n == 0:
        return {"kappa": None, "reason": "the second annotator shares no reviewed candidate", "n_sample": 0}
    p_o = sum(x == y for x, y in zip(a, b)) / n
    ca, cb = Counter(a), Counter(b)
    p_e = sum(ca[k] * cb[k] for k in ca) / (n * n)
    if p_e == 1:
        return {"kappa": None, "reason": "undefined: both annotators gave one label only", "n_sample": n,
                "p_o": round(p_o, 6), "p_e": 1.0}
    return {"kappa": round((p_o - p_e) / (1 - p_e), 6), "p_o": round(p_o, 6), "p_e": round(p_e, 6), "n_sample": n}


def agreement(gold: list[dict], second: list[dict]) -> dict[str, Any]:
    """Kappa on `gold_eligible` over the (item, candidate) pairs both annotators approved (E05-REQ-62)."""
    a = {(it["item_id"], c["product_id"]): c["gold_eligible"] for it in gold for c in it["candidates"]}
    b = {(it["item_id"], c["product_id"]): c["gold_eligible"] for it in second if it["review_status"] == "approved"
         for c in it["candidates"]}
    keys = [k for k in a if k in b]
    return {**cohen_kappa([int(a[k]) for k in keys], [int(b[k]) for k in keys]), "field": "gold_eligible"}


def check_freeze(path: Path) -> dict[str, Any]:
    """E05-REQ-46: the item and guidelines files still match their manifest hashes; returns the manifest."""
    path = Path(path)
    m = json.loads(path.read_text())
    for file_key, hash_key in (("items_file", "sha256"), ("guidelines_file", "guidelines_sha256")):
        actual = sha256_file(path.parent / m[file_key])
        if actual != m[hash_key]:
            raise ChallengeError(f"challenge version {m['version']}: manifest {hash_key} {m[hash_key]} != "
                                 f"{m[file_key]} sha256 {actual} (a frozen version is never edited, INV-11)")
    return m


def check_all(root: Path) -> list[str]:
    """Check every frozen version under `root`; returns their folder names in order."""
    paths = sorted(Path(root).glob(f"*/{FREEZE_FILE}"))
    for p in paths:
        check_freeze(p)
    return [p.parent.name for p in paths]


def load_frozen(path: Path) -> tuple[list[dict], dict[str, Any]]:
    m = check_freeze(path)
    return read_jsonl(Path(path).parent / m["items_file"]), m


def challenge_pairs(root: Path) -> tuple[set[tuple[str, str]], set[str]]:
    """(normalized query, product_id) pairs and item ids of every frozen version under `root` (INV-10)."""
    pairs, ids = set(), set()
    for p in sorted(Path(root).glob(f"*/{FREEZE_FILE}")):
        items, _ = load_frozen(p)
        ids |= {it["item_id"] for it in items}
        pairs |= {(normalize_query(it["query"]), c["product_id"]) for it in items for c in it["candidates"]}
    return pairs, ids


def publish_pointer(split_manifest: Path, freeze_path: Path) -> None:
    """E05-REQ-49: the CT-04 `challenge` entry cites the freeze manifest path and its SHA-256."""
    m = check_freeze(freeze_path)
    manifest = json.loads(Path(split_manifest).read_text())
    manifest["splits"]["challenge"] = {"freeze_manifest": str(freeze_path),
                                       "freeze_manifest_sha256": sha256_file(freeze_path),
                                       "version": m["version"], "frozen": True}
    Path(split_manifest).write_text(json.dumps(manifest, indent=2) + "\n")


def check_pointer(split_manifest: Path) -> Path | None:
    """The published freeze manifest, after checking the pointer hash and the version's hashes."""
    entry = json.loads(Path(split_manifest).read_text())["splits"]["challenge"]
    if not entry.get("freeze_manifest"):
        return None
    path = Path(entry["freeze_manifest"])
    actual = sha256_file(path)
    if actual != entry.get("freeze_manifest_sha256"):
        raise ChallengeError(f"CT-04 challenge pointer hash {entry.get('freeze_manifest_sha256')} != {path} "
                             f"sha256 {actual}")
    check_freeze(path)
    return path


def _not_reviewed(item: dict) -> bool:
    if item["review_status"] != "approved" or not item["reviewers"]:
        return True
    n = len(hard_constraints(item))
    return any(len(c["gold_states"]) != n or not isinstance(c["gold_eligible"], bool) for c in item["candidates"])


def freeze_version(items: list[dict], *, version: str, guidelines: Path, root: Path, split_manifest: Path | None = None,
                   second: list[dict] | None = None, target: tuple[int, int] | None = None, base: Path | None = None,
                   drop_pending: bool = False) -> Path:
    """Write `<root>/<version>/` once and return its FREEZE.json; every check runs before anything is written."""
    out = Path(root) / version
    if out.exists():
        raise ChallengeError(f"{version} already exists at {out}; a frozen version is never edited (INV-11)")
    merged: dict[str, dict] = {}
    base_version = None
    if base is not None:
        base_items, base_manifest = load_frozen(base)
        base_version = base_manifest["version"]
        merged = {it["item_id"]: it for it in base_items}
    for it in items:  # a corrected item replaces its base version
        merged[it["item_id"]] = it
    status = Counter(it["review_status"] for it in merged.values())
    bad = [iid for iid, it in merged.items() if it["review_status"] != "rejected" and _not_reviewed(it)
           and not (drop_pending and it["review_status"] == "pending")]
    if bad:
        raise ChallengeError(f"item(s) {', '.join(bad)} lack the owner's review (approved, reviewer named, every "
                             "candidate labelled); E05-REQ-44")
    keep = [copy.deepcopy(it) for it in merged.values() if it["review_status"] == "approved"]
    for it in keep:
        check_item(it)
    present = {it["constraint_type"] for it in keep}
    if missing := [t for t in TYPES if t not in present]:
        raise ChallengeError(f"{version} lacks constraint type(s) {', '.join(missing)} (E05-REQ-43)")
    ids = {it["item_id"] for it in keep}
    unlinked = 0
    for it in keep:
        it["version"] = version
        it.pop("draft", None)
        if it["counterfactual_of"] and it["counterfactual_of"] not in ids:
            it["counterfactual_of"], unlinked = None, unlinked + 1
    out.mkdir(parents=True)
    items_path = out / "items.jsonl"
    items_path.write_text("".join(json.dumps(it, sort_keys=True, ensure_ascii=False) + "\n" for it in keep))
    shutil.copyfile(guidelines, out / "guidelines.md")
    manifest = {
        "version": version, "n_items": len(keep), "items_file": items_path.name, "sha256": sha256_file(items_path),
        "guidelines_file": "guidelines.md", "guidelines_sha256": sha256_file(out / "guidelines.md"),
        "frozen_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "agreement": agreement(keep, second) if second else {"kappa": None, "reason": NO_SECOND},
        "base_version": base_version, "n_rejected": status["rejected"],
        "n_pending_dropped": status["pending"] if drop_pending else 0, "n_counterfactual_unlinked": unlinked,
        "type_counts": dict(sorted(Counter(it["constraint_type"] for it in keep).items())),
        "schema_versions": sorted({it["gold_constraints"]["schema_version"] for it in keep}),
    }
    if target:
        manifest["n_items_target"] = {"min": target[0], "max": target[1], "met": target[0] <= len(keep) <= target[1]}
    path = out / FREEZE_FILE
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    if split_manifest is not None:
        publish_pointer(split_manifest, path)
    return path


def _sheet_ids(sheet: Path) -> set[str]:
    with Path(sheet).open(newline="") as fh:
        return {row["item_id"] for row in csv.DictReader(fh)}


def run_freeze(args: argparse.Namespace, argv: list[str]) -> Path:
    cfg = load_config(args.config)
    data = load_config(cfg["data_config"])
    processed = Path(data.get("processed_dir", "data/processed"))
    split_manifest = Path(data.get("splits_dir", processed / "splits")) / "MANIFEST.json"
    drafts = read_jsonl(Path(cfg["drafts"]))
    items = read_review(Path(args.sheet or cfg["sheet"]), drafts, reviewer=args.reviewer)
    second = None
    if args.second_sheet:
        ids = _sheet_ids(args.second_sheet)
        second = read_review(args.second_sheet, [d for d in drafts if d["item_id"] in ids], reviewer="second")
    target = tuple(int(x) for x in args.target.split("-")) if args.target else None
    ctx = RunContext.start(experiments_root=args.experiments, capability="constraints", name="challenge-freeze",
                           seed=int(cfg.get("seed", 13)), config=cfg, config_file=str(args.config), tracker="none",
                           command=[sys.executable, "-m", __spec__.name, *argv])
    path = freeze_version(items, version=args.version, guidelines=Path(cfg["guidelines"]),
                          root=Path(cfg["challenge_root"]), split_manifest=None if args.no_pointer else split_manifest,
                          second=second, target=target, base=args.base, drop_pending=args.drop_pending)
    m = json.loads(path.read_text())
    ctx.record.update(challenge_freeze_manifest=str(path), challenge_freeze_sha256=m["sha256"],
                      challenge_version=m["version"], split_pointer_published=not args.no_pointer)
    run_dir = ctx.finish(outcome="success", metrics={k: m[k] for k in ("n_items", "n_rejected", "n_pending_dropped",
                                                                         "type_counts", "agreement")})
    print(f"frozen {m['version']}: {m['n_items']} items, sha256 {m['sha256']}\nmanifest: {path}\nrun record: {run_dir}")
    return path


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["freeze", "check"])
    parser.add_argument("--config", type=Path, default=Path("configs/challenge.yaml"))
    parser.add_argument("--experiments", type=Path, default=Path("experiments"))
    parser.add_argument("--version")
    parser.add_argument("--reviewer", default="owner")
    parser.add_argument("--sheet", type=Path, default=None, help="filled review sheet (default: config sheet)")
    parser.add_argument("--second-sheet", type=Path, default=None)
    parser.add_argument("--base", type=Path, default=None, help="FREEZE.json of the version this one builds on")
    parser.add_argument("--target", default=None, help="item-count target MIN-MAX, e.g. 500-1000")
    parser.add_argument("--drop-pending", action="store_true", help="leave items with blank rows out")
    parser.add_argument("--no-pointer", action="store_true", help="do not publish the CT-04 challenge pointer")
    parser.add_argument("--root", type=Path, default=None, help="check: challenge root (default: config)")
    args = parser.parse_args(argv)
    if args.command == "check":
        root = args.root or Path(load_config(args.config)["challenge_root"])
        print(f"frozen versions match their hashes: {', '.join(check_all(root)) or 'none yet'}")
        return 0
    if not args.version:
        parser.error("freeze needs --version")
    run_freeze(args, argv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
