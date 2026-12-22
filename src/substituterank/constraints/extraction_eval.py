"""Rule extractor span F1 on the held-out extraction annotations (E05-REQ-50, OKR-6; P-D span F1).

Usage:
  python -m substituterank.constraints.extraction_eval sample --config configs/b6_rules.yaml --n 100
  python -m substituterank.constraints.extraction_eval run --config configs/b6_rules.yaml

`sample` writes a blank sheet (JSONL, git-ignored) of validation queries and the titles of their judged US
products, both normalized as the extractors see them; ESCI labels are never read. The owner fills each line's
`spans` with `{"attribute", "span_text"}` (add `start` when the text occurs twice) and sets `annotated: true` on
each finished line (an empty `spans` then means the text holds no attribute). `run` scores exact
(attribute, start, end) matches per attribute, query side and product side apart, and writes a CT-11 record.
"""

from __future__ import annotations

import argparse
import random
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from substituterank.common.config import load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.constraints.challenge import read_jsonl, read_parquet, write_jsonl
from substituterank.constraints.product_rules import extract_product_rules
from substituterank.constraints.query_rules import EXTRACTOR_VERSION, normalize_query, parse_query
from substituterank.data_processing.split import read_split_manifest
from substituterank.data_processing.text_normalize import normalize_text
from substituterank.evaluation.constraint_metrics import span_f1_by_side
from substituterank.evaluation.eval_data import data_dirs
from substituterank.evaluation.guard import load_split_ids

Span = tuple[str, int, int]
SIDES = ("query", "product")


def query_spans(text: str) -> set[Span]:
    parsed = parse_query(text)
    return {(c["attribute"], *c["span"]) for c in parsed["constraints"] + parsed["preferences"] if c.get("span")}


def product_spans(text: str) -> set[Span]:
    return {(r["attribute"], *r["evidence_span"]) for r in extract_product_rules({"product_title": text})}


def gold_spans(line: dict[str, Any]) -> set[Span]:
    """Offsets of each annotated `span_text` in the line's normalized text."""
    out = set()
    for s in line["spans"]:
        start = s["start"] if s.get("start") is not None else line["text"].find(s["span_text"])
        if start < 0 or line["text"][start:start + len(s["span_text"])] != s["span_text"]:
            raise ValueError(f"line {line['id']}: span {s['span_text']!r} is not in its text")
        out.add((s["attribute"], start, start + len(s["span_text"])))
    return out


def evaluate(lines: list[dict[str, Any]], extractors: dict[str, Callable[[str], set[Span]]] | None = None) -> dict:
    """Span F1 per attribute for each side; spans are keyed by line so equal offsets in two lines stay apart."""
    extractors = extractors or {"query": query_spans, "product": product_spans}
    sides: dict[str, tuple[set, set]] = {side: (set(), set()) for side in SIDES}
    for ln in lines:
        gold, pred = sides[ln["side"]]
        gold |= {(a, ln["id"], s, e) for a, s, e in gold_spans(ln)}
        pred |= {(a, ln["id"], s, e) for a, s, e in extractors[ln["side"]](ln["text"])}
    return span_f1_by_side(sides)


def sample(cfg: dict[str, Any], n: int, seed: int) -> list[dict[str, Any]]:
    """`n` validation queries and one judged US product title each, normalized; spans left blank."""
    processed, manifest = data_dirs(cfg)
    ids = random.Random(seed).sample(sorted(load_split_ids(manifest, "validation", caller="extraction-eval")), n)
    ex = read_parquet(processed / "examples.parquet", ["query_id", "query", "product_id", "product_locale"],
                      "query_id", ids)
    ex = ex[ex["product_locale"] == "us"].sort_values(["query_id", "product_id"]).drop_duplicates("query_id")
    titles = read_parquet(processed / "products.parquet", ["product_id", "product_title"], "product_id",
                          sorted(ex["product_id"]))
    title = dict(zip(titles["product_id"], titles["product_title"]))
    out = []
    for q, text, pid in ex[["query_id", "query", "product_id"]].itertuples(index=False):
        out.append({"side": "query", "id": f"q{q}", "text": normalize_query(text), "spans": []})
        out.append({"side": "product", "id": pid, "field": "title", "text": normalize_text(title.get(pid)) or "",
                    "spans": []})
    return out


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["sample", "run"])
    parser.add_argument("--config", type=Path, default=Path("configs/b6_rules.yaml"))
    parser.add_argument("--experiments", type=Path, default=Path("experiments"))
    parser.add_argument("--n", type=int, default=100)
    args = parser.parse_args(argv)
    cfg = load_config(args.config)
    path = Path(cfg["extraction_annotations"])
    if args.command == "sample":
        if path.exists():
            print(f"error: {path} exists; an annotated sheet is never overwritten", file=sys.stderr)
            return 2
        print(f"blank sheet: {write_jsonl(path, sample(cfg, args.n, int(cfg['seed'])))}")
        return 0
    lines = [ln for ln in read_jsonl(path) if ln.get("annotated")] if path.is_file() else []
    if not lines:
        print(f"error: no annotated line in {path} yet: run `sample`, then the owner annotates (E05-REQ-50)",
              file=sys.stderr)
        return 2
    ctx = RunContext.start(experiments_root=args.experiments, capability="constraints", name="extraction-eval",
                           seed=int(cfg["seed"]), config=cfg, config_file=str(args.config), tracker="none",
                           hardware=probe(), command=[sys.executable, "-m", __name__, *argv])
    ctx.record.update(annotations=str(path), extractor_version=EXTRACTOR_VERSION, splits_read=["validation"],
                      split_manifest_sha256=read_split_manifest(data_dirs(cfg)[1])["split_manifest_sha256"],
                      n_lines={side: sum(ln["side"] == side for ln in lines) for side in SIDES})
    print(f"run record: {ctx.finish(outcome='success', metrics={'span_f1': evaluate(lines)})}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
