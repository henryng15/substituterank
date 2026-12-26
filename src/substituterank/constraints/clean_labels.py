"""Clean constraint labels for B5 (docs/plans/B5_CLEAN_LABEL_PLAN.md; INV-2, INV-3, INV-10).

Usage:
  python -m substituterank.constraints.clean_labels sample --config configs/clean_labels.yaml
  python -m substituterank.constraints.clean_labels gold --config configs/clean_labels.yaml \
      --sample-run experiments/<sample run> --gold-ids FILE
  python -m substituterank.constraints.clean_labels agreement --sample-run DIR [--gold-run DIR] \
      --labels-a data/processed/clean_labels/labels/A --labels-b data/processed/clean_labels/labels/B
  python -m substituterank.constraints.clean_labels build --config configs/clean_labels.yaml \
      --sample-run DIR --gold-run DIR --labels-a A --labels-b B [--decisions FILE]

`sample` draws a seeded, weak-state-stratified sample of the rules-v1 training-set pairs (train queries) and a
query screening list from validation, without the 30 blind-check queries, the 150 held-out queries, the rule-parsed
queries of the v2 pool and every frozen challenge query text. `gold` takes the screened query ids and writes the
top 10 of the stored B4 P-B list per query. A labeller sheet row holds the item number, query and product text
only (no weak label, ESCI label or rule output); the key files that map items back stay with the runner. Item
numbers are global: training items 1 … n, gold items from `gold.item_offset` + 1. Two labellers label every item;
`--labels-a` / `--labels-b` is a JSONL file or a folder of them, rows {"item", "label"}. `build` writes the Head 2
hand-off that `training.constraint_labels` loads: every training-set pair row with the label A and B agree on, the
owner's decision (`--decisions`, rows {"item", "label"}, which wins) or null (masked). Gold is the agreed plus the
owner-decided gold pairs. The open disagreements go to the owner as JSONL and a Markdown table, training and gold
apart. No test split is read.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from substituterank.common.config import load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.constraints.challenge import STATES, read_jsonl, read_parquet, split_ids, store_rows
from substituterank.constraints.evaluator import evaluate
from substituterank.constraints.freeze import challenge_pairs, cohen_kappa, sha256_file
from substituterank.constraints.schema import load_registry
from substituterank.constraints.training_set import (HANDOFF_SCHEMA_VERSION, _parsed, check_output_path,
                                                     check_training_rows, pair_label, write_rows)
from substituterank.data_processing.split import normalize_query, read_split_manifest
from substituterank.data_processing.text_normalize import normalize_text

TRAIN_KEY, GOLD_KEY, SCREEN = "train_key.jsonl", "gold_key.jsonl", "screen.jsonl"


class CleanLabelError(ValueError):
    """A sheet, key or label file breaks the clean-label contract; nothing is written."""


# ---- pure steps ------------------------------------------------------------------------------------

def sample_training(pairs: list[dict], counts: dict[str, int | None], overlap: int, seed: int
                    ) -> tuple[list[dict], set[int]]:
    """Seeded sample of training-set pair rows per weak state (None: every row), shuffled and numbered from 1;
    plus the items labeller B also labels."""
    rng = random.Random(seed)
    chosen: list[dict] = []
    for state in STATES:
        pool = sorted((p for p in pairs if p["constraint_label"] == state), key=lambda p: p["row_id"])
        n = counts.get(state, 0)
        if n is not None and n > len(pool):
            raise CleanLabelError(f"{n} {state} pairs requested, {len(pool)} in the training set")
        chosen += pool if n is None else rng.sample(pool, n)
    rng.shuffle(chosen)
    keys = [{"item": i, "row_id": p["row_id"], "query_id": str(p["query_id"]), "query": p["query"],
             "product_id": p["product_id"], "weak_label": p["constraint_label"]} for i, p in enumerate(chosen, 1)]
    return keys, set(rng.sample([k["item"] for k in keys], min(overlap, len(keys))))


def screen_order(queries: dict[str, str], excluded_ids: set[str], banned_texts: set[str], seed: int
                 ) -> list[dict]:
    """Validation queries in a seeded order without the excluded ids and banned (normalized) texts."""
    ids = sorted(queries, key=int)
    random.Random(seed).shuffle(ids)
    return [{"query_id": q, "query": queries[q]} for q in ids
            if q not in excluded_ids and normalize_query(queries[q]) not in banned_texts]


def gold_pairs(per_query: Iterable[dict], query_ids: list[str], top_k: int) -> list[tuple[str, str, int]]:
    """(query_id, product_id, rank) of the top `top_k` of each listed query's stored P-B list."""
    wanted, out = set(query_ids), []
    for line in per_query:
        if str(line["query_id"]) in wanted:
            ranked = sorted(line["ranked"], key=lambda r: r["rank"])[:top_k]
            out += [(str(line["query_id"]), r["product_id"], int(r["rank"])) for r in ranked]
    if missing := wanted - {q for q, _, _ in out}:
        raise CleanLabelError(f"no stored P-B list for query id(s) {sorted(missing)[:5]}")
    return out


def sheet_row(item: int, query: str, product: dict[str, Any] | None, bullet_chars: int) -> dict[str, Any]:
    """What a labeller sees: the item number, query and product text; nothing else."""
    p = product or {}
    text = lambda col: normalize_text(p[col]) if isinstance(p.get(col), str) else None  # noqa: E731
    bullets = text("product_bullet_point")
    return {"item": item, "query": query, "title": text("product_title"), "brand": text("product_brand"),
            "color": text("product_color"), "bullets": bullets[:bullet_chars] if bullets else None}


def read_labels(path: Path | None) -> dict[int, str]:
    """{item: label} of one labeller: a JSONL file or every *.jsonl in a folder (None: no labels)."""
    labels: dict[int, str] = {}
    if path is None:
        return labels
    files = sorted(Path(path).glob("*.jsonl")) if Path(path).is_dir() else [Path(path)]
    for f in files:
        for n, row in enumerate(read_jsonl(f), start=1):
            item, label = int(row["item"]), row["label"]
            if label not in STATES:
                raise CleanLabelError(f"{f} line {n}: label {label!r} is not one of {STATES}")
            if item in labels:
                raise CleanLabelError(f"{f} line {n}: item {item} labelled twice")
            labels[item] = label
    return labels


def final_labels(a: dict[int, str], b: dict[int, str], decisions: dict[int, str]) -> dict[int, str]:
    """The owner's decision where given, else the label A and B agree on; disagreements stay out (masked)."""
    agreed = {i: x for i, x in a.items() if b.get(i) == x}
    return {**agreed, **decisions}


def agreement(a: dict[int, str | None], b: dict[int, str | None], items: Iterable[int]) -> dict[str, Any]:
    """Count, raw agreement, confusion (rows a, columns b) and Cohen's kappa over the items both label."""
    keys = [i for i in items if i in a and i in b]
    confusion = Counter((str(a[k]), str(b[k])) for k in keys)
    return {"n": len(keys), "n_agree": sum(a[k] == b[k] for k in keys),
            "confusion": {f"{x}|{y}": n for (x, y), n in sorted(confusion.items())},
            **cohen_kappa([str(a[k]) for k in keys], [str(b[k]) for k in keys])}


def report(a: dict[int, str], b: dict[int, str], train_key: list[dict], gold_key: list[dict],
           decisions: dict[int, str] | None = None) -> dict[str, Any]:
    """A vs B on training and on gold, and the rule weak label vs the final label (agreed or owner-decided)."""
    train_items, gold_items = [k["item"] for k in train_key], [k["item"] for k in gold_key]
    weak = {k["item"]: k["weak_label"] for k in [*train_key, *gold_key]}
    final = final_labels(a, b, decisions or {})
    return {"counts_a": dict(Counter(a.values())), "counts_b": dict(Counter(b.values())),
            "n_decisions": len(decisions or {}),
            "a_vs_b_train": agreement(a, b, train_items), "a_vs_b_gold": agreement(a, b, gold_items),
            "weak_vs_final_train": agreement(weak, final, train_items),
            "weak_vs_final_gold": agreement(weak, final, gold_items)}


# ---- files -------------------------------------------------------------------------------------------

def write_batches(out_dir: Path, prefix: str, rows: list[dict], size: int) -> dict[str, str]:
    """`prefix_000.jsonl` … of at most `size` rows each; returns {path: sha256}."""
    return {str(p): write_rows(p, rows[i:i + size])
            for i in range(0, len(rows), size) for p in [Path(out_dir) / f"{prefix}_{i // size:03d}.jsonl"]}


def products(processed: Path, product_ids: Iterable[str]) -> dict[str, dict]:
    cols = ["product_id", "product_title", "product_brand", "product_color", "product_bullet_point", "product_locale"]
    frame = read_parquet(processed / "products.parquet", cols, "product_id", sorted(set(product_ids)))
    return {r["product_id"]: r for r in frame[frame["product_locale"] == "us"].to_dict("records")}


def training_pairs(cfg: dict[str, Any]) -> tuple[Path, str, list[dict]]:
    """The rules-v1 training set's pair rows (only the fields needed), after the producer hash check."""
    rec = json.loads((Path(cfg["training_run"]) / "run.json").read_text())
    path, sha = Path(rec["output"]), sha256_file(rec["output"])
    if sha != rec["output_sha256"]:
        raise CleanLabelError(f"{path} sha256 {sha} != producer output_sha256 {rec['output_sha256']}")
    fields = ("row_id", "kind", "query_id", "query", "product_id", "constraint_label")
    with path.open() as fh:
        pairs = [{f: r.get(f) for f in fields} for line in fh if line.strip()
                 for r in [json.loads(line)] if r.get("kind") == "pair"]
    return path, sha, pairs


def _run_files(run: Path) -> dict[str, str]:
    """{path: sha256} the run recorded, after checking every file still matches."""
    files = json.loads((Path(run) / "run.json").read_text())["files"]
    for path, sha in files.items():
        if sha256_file(path) != sha:
            raise CleanLabelError(f"{path} changed since run {Path(run).name} (sha256 differs)")
    return files


def _key(run: Path, name: str) -> list[dict]:
    path = next((p for p in _run_files(run) if Path(p).name == name), None)
    if path is None:
        raise CleanLabelError(f"run {run} wrote no {name}")
    return read_jsonl(Path(path))


def _start(cfg: dict[str, Any], cfg_path: Path, name: str, argv: list[str]) -> RunContext:
    return RunContext.start(experiments_root=Path(cfg.get("experiments", "experiments")), capability="constraints",
                            name=name, seed=int(cfg["seed"]), config=cfg, config_file=str(cfg_path), tracker="none",
                            hardware=probe(), command=[sys.executable, "-m", __spec__.name, *argv])


def _splits(cfg: dict[str, Any]) -> tuple[Path, Path, dict[str, Any]]:
    data = load_config(cfg["data_config"])
    processed = Path(data.get("processed_dir", "data/processed"))
    splits_dir = Path(data.get("splits_dir", processed / "splits"))
    return processed, splits_dir, read_split_manifest(splits_dir / "MANIFEST.json")


# ---- commands ----------------------------------------------------------------------------------------

def run_sample(cfg_path: Path, argv: list[str]) -> Path:
    cfg = load_config(cfg_path)
    seed, size, out_dir = int(cfg["seed"]), int(cfg["batch_size"]), Path(cfg["out_dir"])
    check_output_path(out_dir / SCREEN)
    processed, splits_dir, manifest = _splits(cfg)
    ctx = _start(cfg, cfg_path, "clean-labels-sample", argv)
    ts_path, ts_sha, pairs = training_pairs(cfg)
    keys, overlap = sample_training(pairs, cfg["train_sample"], int(cfg["overlap"]), seed)
    del pairs
    # validation query ids and texts only (no ESCI label); exclusions as fixed in the plan
    val_ids = [int(q) for q in split_ids(splits_dir, manifest, "validation")]
    val = read_parquet(processed / "examples.parquet", ["query_id", "query"], "query_id", val_ids)
    queries = {str(q): t for q, t in zip(val["query_id"], val["query"])}
    ex = cfg["screen"]["exclude"]
    blind = {str(r["query_id"]) for r in read_jsonl(Path(ex["blind_check"]))}
    heldout = set(Path(ex["heldout_ids"]).read_text().split())
    registry = load_registry()
    v2_parsed = {q for q in Path(ex["v2_pool_ids"]).read_text().split() if _parsed(queries[q], registry)}
    banned, _ = challenge_pairs(Path(cfg["challenge_root"]))
    banned_texts = {q for q, _ in banned}
    order = screen_order(queries, blind | heldout | v2_parsed, banned_texts, seed)
    screen = order[: int(cfg["screen"]["n"])]
    text = products(processed, [k["product_id"] for k in keys])
    rows = [sheet_row(k["item"], k["query"], text.get(k["product_id"]), int(cfg["bullet_chars"])) for k in keys]
    files = {**write_batches(out_dir, "train_a", rows, size),
             **write_batches(out_dir, "train_b", [r for r in rows if r["item"] in overlap], size),
             str(out_dir / SCREEN): write_rows(out_dir / SCREEN, screen),
             str(out_dir / TRAIN_KEY): write_rows(out_dir / TRAIN_KEY,
                                                  [{**k, "overlap": k["item"] in overlap} for k in keys])}
    stats = {"n_train_items": len(keys), "n_overlap": len(overlap),
             "train_weak_counts": dict(Counter(k["weak_label"] for k in keys)),
             "n_train_items_without_us_text": sum(k["product_id"] not in text for k in keys),
             "n_validation_queries": len(queries), "n_blind_check": len(blind), "n_heldout": len(heldout),
             "n_v2_pool_parsed": len(v2_parsed), "n_challenge_texts": len(banned_texts),
             "n_screen_pool": len(order), "n_screen_sheet": len(screen)}
    ctx.record.update(evidence_label="IMPLEMENTED_UNVERIFIED", split_manifest_sha256=manifest["split_manifest_sha256"],
                      splits_read=["train", "validation"], training_set=str(ts_path), training_set_sha256=ts_sha,
                      training_run=str(cfg["training_run"]), guideline=str(cfg["guideline"]),
                      guideline_sha256=sha256_file(cfg["guideline"]),
                      exclusion_files={str(p): sha256_file(p) for p in ex.values()}, files=files,
                      note="labeller sheets hold item, query and product text only; keys stay with the runner")
    run_dir = ctx.finish(outcome="success", metrics=stats)
    print(f"clean-label sheets: {out_dir} ({len(keys)} training items, {len(overlap)} overlap, {len(screen)} "
          f"screening queries)\nrun record: {run_dir}")
    return run_dir


def run_gold(cfg_path: Path, sample_run: Path, gold_ids: Path, argv: list[str]) -> Path:
    cfg = load_config(cfg_path)
    g, out_dir = cfg["gold"], Path(cfg["out_dir"])
    check_output_path(out_dir / GOLD_KEY)
    screen = {r["query_id"]: r["query"] for r in _key(sample_run, SCREEN)}
    ids = Path(gold_ids).read_text().split()
    outside = sorted(set(ids) - set(screen))
    if len(set(ids)) != len(ids) or outside:
        raise CleanLabelError(f"gold ids must be unique screening-sheet ids; not on the sheet: {outside[:5]}")
    processed, _, manifest = _splits(cfg)
    ctx = _start(cfg, cfg_path, "clean-labels-gold", argv)
    pairs = gold_pairs(read_jsonl(Path(g["b4_per_query"])), ids, int(g["top_k"]))
    random.Random(int(cfg["seed"])).shuffle(pairs)
    pids = sorted({p for _, p, _ in pairs})
    text, attrs, registry = products(processed, pids), store_rows(Path(cfg["attribute_store"]), pids), load_registry()
    parses = {q: _parsed(screen[q], registry) for q in ids}
    keys, rows = [], []
    for i, (qid, pid, rank) in enumerate(pairs, 1):
        item, parsed = int(g["item_offset"]) + i, parses[qid]
        weak = pair_label(evaluate(parsed, attrs.get(pid, []), pid, registry=registry)) if parsed else None
        keys.append({"item": item, "query_id": qid, "query": screen[qid], "product_id": pid, "rank": rank,
                     "weak_label": weak})
        rows.append(sheet_row(item, screen[qid], text.get(pid), int(cfg["bullet_chars"])))
    files = {**write_batches(out_dir, "gold", rows, int(cfg["batch_size"])),
             str(out_dir / GOLD_KEY): write_rows(out_dir / GOLD_KEY, keys)}
    stats = {"n_gold_queries": len(ids), "n_gold_items": len(keys),
             "n_queries_rule_parsed": sum(p is not None for p in parses.values()),
             "gold_weak_counts": dict(Counter(str(k["weak_label"]) for k in keys)),
             "n_gold_items_without_us_text": sum(p not in text for _, p, _ in pairs)}
    ctx.record.update(evidence_label="IMPLEMENTED_UNVERIFIED", split_manifest_sha256=manifest["split_manifest_sha256"],
                      splits_read=["validation"], sample_run=str(sample_run), gold_ids=str(gold_ids),
                      gold_ids_sha256=sha256_file(gold_ids), b4_per_query=str(g["b4_per_query"]),
                      b4_per_query_sha256=sha256_file(g["b4_per_query"]), attribute_store=str(cfg["attribute_store"]),
                      guideline=str(cfg["guideline"]), guideline_sha256=sha256_file(cfg["guideline"]), files=files)
    run_dir = ctx.finish(outcome="success", metrics=stats)
    print(f"gold sheets: {len(keys)} items of {len(ids)} queries\nrun record: {run_dir}")
    return run_dir


def run_agreement(sample_run: Path, gold_run: Path | None, labels_a: Path, labels_b: Path,
                  decisions: Path | None = None) -> dict[str, Any]:
    out = report(read_labels(labels_a), read_labels(labels_b), _key(sample_run, TRAIN_KEY),
                 _key(gold_run, GOLD_KEY) if gold_run else [], read_labels(decisions))
    print(json.dumps(out, indent=2, sort_keys=True))
    return out


def build(train_pairs: list[dict], train_key: list[dict], gold_key: list[dict], a: dict[int, str],
          b: dict[int, str], decisions: dict[int, str]) -> dict[str, list[dict]]:
    """Hand-off rows, gold rows (agreed or owner-decided) and the open training and gold disagreements."""
    keyed = {k["item"]: k for k in [*train_key, *gold_key]}
    if unknown := sorted((set(a) | set(b) | set(decisions)) - set(keyed)):
        raise CleanLabelError(f"label or decision item(s) {unknown[:5]} are in no key file")
    final = final_labels(a, b, decisions)
    by_row = {k["row_id"]: final.get(k["item"]) for k in train_key}
    handoff = [{"row_id": p["row_id"], "kind": "pair", "query_id": str(p["query_id"]), "query": p["query"],
                "product_id": p["product_id"], "constraint_label": by_row.get(p["row_id"])} for p in train_pairs]
    open_ = lambda key: [{"item": k["item"], "label_a": a[k["item"]], "label_b": b[k["item"]]} for k in key  # noqa: E731
                         if k["item"] in a and k["item"] in b and a[k["item"]] != b[k["item"]]
                         and k["item"] not in decisions]
    gold = [{**k, "label": final[k["item"]], "decided_by": "owner" if k["item"] in decisions else "agreement"}
            for k in gold_key if k["item"] in final]
    return {"handoff": handoff, "gold": gold, "train_disagreements": open_(train_key),
            "gold_disagreements": open_(gold_key)}


SHEET_FIELDS = ("item", "query", "title", "brand", "color", "bullets", "label_a", "label_b")


def owner_sheet(rows: list[dict], sheet: dict[int, dict]) -> tuple[list[dict], str]:
    """Disagreement rows with the labeller sheet text, as JSONL rows and a Markdown table."""
    full = [{f: {**sheet.get(r["item"], {}), **r}.get(f) for f in SHEET_FIELDS} for r in rows]
    cell = lambda v: "" if v is None else str(v).replace("|", "\\|").replace("\n", " ")  # noqa: E731
    lines = ["| " + " | ".join(SHEET_FIELDS) + " |", "|" + "---|" * len(SHEET_FIELDS)]
    lines += ["| " + " | ".join(cell(r[f]) for f in SHEET_FIELDS) + " |" for r in full]
    return full, "\n".join(lines) + "\n"


def _sheets(run: Path) -> dict[int, dict]:
    """{item: labeller sheet row} over every batch sheet a run wrote (not keys, not the screening list)."""
    names = (TRAIN_KEY, GOLD_KEY, SCREEN)
    return {r["item"]: r for p in _run_files(run) if Path(p).name not in names for r in read_jsonl(Path(p))}


def run_build(cfg_path: Path, sample_run: Path, gold_run: Path, labels_a: Path, labels_b: Path,
              decisions_path: Path | None, argv: list[str]) -> Path:
    cfg = load_config(cfg_path)
    out, out_dir = Path(cfg["handoff_out"]), Path(cfg["out_dir"])
    for p in (out, out_dir / "gold.jsonl"):
        check_output_path(p)
    processed, splits_dir, manifest = _splits(cfg)
    ctx = _start(cfg, cfg_path, "constraint-training-set-clean", argv)  # the name training.constraint_labels accepts
    ts_path, ts_sha, pairs = training_pairs(cfg)
    train_key, gold_key = _key(sample_run, TRAIN_KEY), _key(gold_run, GOLD_KEY)
    a, b, decisions = read_labels(labels_a), read_labels(labels_b), read_labels(decisions_path)
    out_rows = build(pairs, train_key, gold_key, a, b, decisions)
    handoff, gold = out_rows["handoff"], out_rows["gold"]
    banned, item_ids = challenge_pairs(Path(cfg["challenge_root"]))
    unseen = (splits_dir / manifest["unseen_product_ids_file"]).read_text().split()
    check_training_rows(handoff, unseen, banned_pairs=banned, challenge_item_ids=item_ids)
    if outside := {r["query_id"] for r in handoff} - set(split_ids(splits_dir, manifest, "train")):
        raise CleanLabelError(f"hand-off query id(s) {sorted(outside)[:5]} are not train queries (INV-2)")
    sha = write_rows(out, handoff)
    files = {str(out_dir / "gold.jsonl"): write_rows(out_dir / "gold.jsonl", gold)}
    sheet = {**_sheets(sample_run), **_sheets(gold_run)}
    for name in ("train_disagreements", "gold_disagreements"):
        rows, table = owner_sheet(out_rows[name], sheet)
        files[str(out_dir / f"{name}.jsonl")] = write_rows(out_dir / f"{name}.jsonl", rows)
        (out_dir / f"{name}.md").write_text(table)
        files[str(out_dir / f"{name}.md")] = sha256_file(out_dir / f"{name}.md")
    stats = {"n_pair_rows": len(handoff), "label_counts": dict(Counter(str(r["constraint_label"]) for r in handoff)),
             "n_gold": len(gold), "n_train_disagreements_open": len(out_rows["train_disagreements"]),
             "n_gold_disagreements_open": len(out_rows["gold_disagreements"]),
             "gold_label_counts": dict(Counter(r["label"] for r in gold)),
             **report(a, b, train_key, gold_key, decisions)}
    ctx.record.update(evidence_label="IMPLEMENTED_UNVERIFIED", split_manifest_sha256=manifest["split_manifest_sha256"],
                      splits_read=["train", "validation"], output=str(out), output_sha256=sha,
                      handoff_schema_version=HANDOFF_SCHEMA_VERSION,
                      handoff_contract="OQ-6 v1: pair-level constraint_label = A and B agree or owner decision, "
                                       "null = masked",
                      training_set=str(ts_path), training_set_sha256=ts_sha, sample_run=str(sample_run),
                      gold_run=str(gold_run), labels=_label_hashes(labels_a, labels_b, decisions_path), files=files,
                      note="LLM labels (two models agree) plus owner decisions; open disagreements stay masked")
    run_dir = ctx.finish(outcome="success", metrics=stats)
    print(f"hand-off: {out} ({stats['label_counts']}); gold {len(gold)} pairs, open disagreements "
          f"{stats['n_train_disagreements_open']} training, {stats['n_gold_disagreements_open']} gold\n"
          f"run record: {run_dir}")
    return run_dir


def _label_hashes(*paths: Path | None) -> dict[str, str]:
    files = [f for p in paths if p for f in (sorted(Path(p).glob("*.jsonl")) if Path(p).is_dir() else [Path(p)])]
    return {str(f): sha256_file(f) for f in files}


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["sample", "gold", "agreement", "build"])
    parser.add_argument("--config", type=Path, default=Path("configs/clean_labels.yaml"))
    parser.add_argument("--sample-run", type=Path)
    parser.add_argument("--gold-run", type=Path)
    parser.add_argument("--gold-ids", type=Path)
    parser.add_argument("--labels-a", type=Path)
    parser.add_argument("--labels-b", type=Path)
    parser.add_argument("--decisions", type=Path, default=None, help="owner decisions, rows {item, label}")
    args = parser.parse_args(argv)
    if args.command == "sample":
        run_sample(args.config, argv)
    elif args.command == "gold":
        run_gold(args.config, args.sample_run, args.gold_ids, argv)
    elif args.command == "agreement":
        run_agreement(args.sample_run, args.gold_run, args.labels_a, args.labels_b, args.decisions)
    else:
        run_build(args.config, args.sample_run, args.gold_run, args.labels_a, args.labels_b, args.decisions, argv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
