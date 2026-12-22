"""Rule extractor span F1 on the held-out extraction annotations (E05-REQ-50, OKR-6; P-D span F1).

Usage:
  python -m substituterank.constraints.extraction_eval sample --config configs/b6_rules.yaml --n 100
  python -m substituterank.constraints.extraction_eval run --config configs/b6_rules.yaml

`sample` writes a blank sheet (JSONL, git-ignored) of validation queries and the titles of their judged US
products, both normalized as the extractors see them; ESCI labels are never read. The owner fills each line's
`spans` with `{"attribute", "span_text"}` (add `start` when the text occurs twice) and sets `annotated: true` on
each finished line (an empty `spans` then means the text holds no attribute). `run` scores exact
(attribute, start, end) matches per attribute, query side and product side apart, and writes a CT-11 record.

Story 4 (E05-REQ-76 … REQ-79): `compare --config configs/extractor.yaml [--reason "..."]` scores the rule and
the neural extractor on the same annotated file, split by a hash of each line id into a `validation` portion
(checkpoint and extractor choice, INV-2) and a `heldout` portion (the reported span F1). The report cites the
file's SHA-256, picks per side the extractor with the higher validation micro F1, needs a `reason` when the neural
extractor does not beat the rules on held-out micro F1 on a side, and carries the WDC-PAVE section (run or not).
An annotated file with an `llm_draft` row is refused (E05-REQ-74).
"""

from __future__ import annotations

import argparse
import hashlib
import math
import random
import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

from substituterank.common.config import load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.constraints.challenge import check_no_llm_drafts, read_jsonl, read_parquet, write_jsonl
from substituterank.constraints.product_rules import extract_product_rules
from substituterank.constraints.query_rules import EXTRACTOR_VERSION, extract_query_rules, normalize_query, parse_query
from substituterank.constraints.units import normalize_quantity
from substituterank.data_processing.raw_loader import sha256_file
from substituterank.data_processing.split import read_split_manifest
from substituterank.data_processing.text_normalize import normalize_text
from substituterank.evaluation.constraint_metrics import span_f1, span_f1_by_side
from substituterank.evaluation.eval_data import data_dirs
from substituterank.evaluation.guard import load_split_ids
from substituterank.evaluation.report import ReportError

Span = tuple[str, int, int]
SIDES = ("query", "product")


def query_spans(text: str, extractor: Callable[[str], dict] = extract_query_rules) -> set[Span]:
    parsed = parse_query(text, extractor)
    return {(c["attribute"], *c["span"]) for c in parsed["constraints"] + parsed["preferences"] if c.get("span")}


def product_spans(text: str, rows: Callable[[dict], list[dict]] = extract_product_rules) -> set[Span]:
    return {(r["attribute"], *r["evidence_span"]) for r in rows({"product_title": text})}


def side_fns(neural: Any = None) -> dict[str, Callable[[str], set[Span]]]:
    """Span functions per side: the rules, or a `NeuralExtractor` (query parse and product rows)."""
    if neural is None:
        return {"query": query_spans, "product": product_spans}
    return {"query": partial(query_spans, extractor=neural),
            "product": partial(product_spans, rows=neural.product_rows)}


def resolve_spans(line: dict[str, Any]) -> list[dict[str, Any]]:
    """Each annotated span with `start` and `end` in the line's normalized text (other keys kept)."""
    out = []
    for s in line["spans"]:
        start = s["start"] if s.get("start") is not None else line["text"].find(s["span_text"])
        if start < 0 or line["text"][start:start + len(s["span_text"])] != s["span_text"]:
            raise ValueError(f"line {line['id']}: span {s['span_text']!r} is not in its text")
        out.append({**s, "start": start, "end": start + len(s["span_text"])})
    return out


def gold_spans(line: dict[str, Any]) -> set[Span]:
    """Offsets of each annotated `span_text` in the line's normalized text."""
    return {(s["attribute"], s["start"], s["end"]) for s in resolve_spans(line)}


def span_sets(lines: list[dict[str, Any]], extractors: dict[str, Callable[[str], set[Span]]]) -> dict[str, tuple]:
    """(gold, predicted) per side; spans are keyed by line so equal offsets in two lines stay apart."""
    sides: dict[str, tuple[set, set]] = {side: (set(), set()) for side in SIDES}
    for ln in lines:
        gold, pred = sides[ln["side"]]
        gold |= {(a, ln["id"], s, e) for a, s, e in gold_spans(ln)}
        pred |= {(a, ln["id"], s, e) for a, s, e in extractors[ln["side"]](ln["text"])}
    return sides


def evaluate(lines: list[dict[str, Any]], extractors: dict[str, Callable[[str], set[Span]]] | None = None) -> dict:
    """Span F1 per attribute for each side."""
    return span_f1_by_side(span_sets(lines, extractors or side_fns()))


def micro_f1(gold: set, pred: set) -> float:
    tp = len(gold & pred)
    return 2 * tp / (len(gold) + len(pred)) if gold or pred else 0.0


def portion(line_id: str, validation_fraction: float) -> str:
    """`validation` or `heldout`, fixed by a hash of the line id (no seed, stable when lines are added)."""
    h = int(hashlib.sha256(str(line_id).encode()).hexdigest()[:8], 16) / 0x100000000
    return "validation" if h < validation_fraction else "heldout"


def score(lines: list[dict[str, Any]], extractors: dict[str, Callable[[str], set[Span]]], heldout_sha256: str,
          validation_fraction: float) -> dict[str, Any]:
    """One extractor on both portions: validation micro F1 per side and pooled; held-out span F1 per attribute
    and micro F1 per side."""
    out: dict[str, Any] = {"heldout_sha256": heldout_sha256}
    for name in ("validation", "heldout"):
        sets = span_sets([ln for ln in lines if portion(ln["id"], validation_fraction) == name], extractors)
        gold = set().union(*(g for g, _ in sets.values()))
        pred = set().union(*(p for _, p in sets.values()))
        out[name] = {"micro_f1": {side: micro_f1(*sets[side]) for side in SIDES},
                     "pooled_micro_f1": micro_f1(gold, pred),
                     "n_lines": {side: sum(portion(ln["id"], validation_fraction) == name and ln["side"] == side
                                           for ln in lines) for side in SIDES}}
        if name == "heldout":
            out[name]["span_f1"] = span_f1_by_side(sets)
    return out


def build_comparison(results: dict[str, dict[str, Any]], reason: str | None = None) -> dict[str, Any]:
    """E05-REQ-77 … REQ-79: both extractors on one held-out file; a reason when neural does not beat the rules."""
    hashes = {name: r["heldout_sha256"] for name, r in results.items()}
    if len(set(hashes.values())) != 1:
        raise ReportError(f"extractors were scored on different held-out sets: {hashes}")
    rules, neural = results["rules"], results["neural"]
    held = {side: (rules["heldout"]["micro_f1"][side], neural["heldout"]["micro_f1"][side]) for side in SIDES}
    beats = {side: n > r for side, (r, n) in held.items()}
    if not all(beats.values()) and not reason:
        raise ReportError(f"neural does not beat rules on held-out micro span F1 (rules, neural) {held}: write the "
                          "reason (`comparison.reason` or --reason) before the report is built (E05-REQ-78)")
    val = {side: {name: r["validation"]["micro_f1"][side] for name, r in results.items()} for side in SIDES}
    return {"heldout_sha256": next(iter(hashes.values())), "extractors": results, "neural_beats_rules": beats,
            "reason": reason, "validation_micro_f1": val,
            "selected": {side: "neural" if v["neural"] > v["rules"] else "rules" for side, v in val.items()}}


def wdc_pave(spec: dict[str, Any] | None, product_rows: dict[str, Callable[[dict], list[dict]]]) -> dict[str, Any]:
    """E05-REQ-76. `spec.path`: WDC-PAVE pairs mapped to this schema, one JSONL row per pair
    `{id, text, attribute, value, normalized: {value, unit} | null}`. Extraction: exact (attribute, offer, value text)
    matches per attribute, gold attributes only. Normalization: the unit grammar on each gold value text."""
    spec = spec or {}
    if not spec.get("enabled"):
        return {"status": "not_run",
                "reason": spec.get("reason") or "WDC-PAVE download not approved by the owner (INV-24)"}
    rows = read_jsonl(Path(spec["path"]))
    gold = {(r["attribute"], r["id"], r["value"].lower()) for r in rows}
    attrs, texts = {r["attribute"] for r in rows}, {r["id"]: r["text"] for r in rows}
    extraction = {name: span_f1(gold, {(x["attribute"], pid, x["raw_text"].lower()) for pid, text in texts.items()
                                       for x in fn({"product_title": text}) if x["attribute"] in attrs})
                  for name, fn in product_rows.items()}
    normalization: dict[str, dict[str, Any]] = {}
    for r in rows:
        if r.get("normalized"):
            got = normalize_quantity(r["value"])
            want = r["normalized"]
            n = normalization.setdefault(r["attribute"], {"n": 0, "n_correct": 0})
            n["n"] += 1
            n["n_correct"] += bool(got and got[1] == want["unit"] and math.isclose(got[0], want["value"], rel_tol=1e-6))
    for n in normalization.values():
        n["accuracy"] = n["n_correct"] / n["n"]
    return {"status": "run", "path": str(spec["path"]), "sha256": sha256_file(Path(spec["path"])),
            "n_pairs": len(rows), "extraction": extraction, "normalization": normalization}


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
    parser.add_argument("command", choices=["sample", "run", "compare"])
    parser.add_argument("--config", type=Path, default=Path("configs/b6_rules.yaml"))
    parser.add_argument("--experiments", type=Path, default=Path("experiments"))
    parser.add_argument("--n", type=int, default=100)
    parser.add_argument("--reason", default=None, help="compare: why neural does not beat the rules (E05-REQ-78)")
    parser.add_argument("--device", default="cpu")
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
    check_no_llm_drafts(path)
    if args.command == "compare":
        return compare(cfg, args, lines, argv)
    ctx = RunContext.start(experiments_root=args.experiments, capability="constraints", name="extraction-eval",
                           seed=int(cfg["seed"]), config=cfg, config_file=str(args.config), tracker="none",
                           hardware=probe(), command=[sys.executable, "-m", __spec__.name, *argv])
    ctx.record.update(annotations=str(path), extractor_version=EXTRACTOR_VERSION, splits_read=["validation"],
                      split_manifest_sha256=read_split_manifest(data_dirs(cfg)[1])["split_manifest_sha256"],
                      n_lines={side: sum(ln["side"] == side for ln in lines) for side in SIDES})
    print(f"run record: {ctx.finish(outcome='success', metrics={'span_f1': evaluate(lines)})}")
    return 0


def compare(cfg: dict[str, Any], args: argparse.Namespace, lines: list[dict[str, Any]], argv: list[str]) -> int:
    from substituterank.constraints.neural_extractor import NeuralExtractor  # torch only for `compare`

    path, frac = Path(cfg["extraction_annotations"]), float(cfg["selection"]["validation_fraction"])
    art = Path(cfg["models_dir"]) / cfg["model"]["artifact_id"]
    neural = NeuralExtractor.load(art, device=args.device)
    sha = sha256_file(path)
    results = {"rules": score(lines, side_fns(), sha, frac), "neural": score(lines, side_fns(neural), sha, frac)}
    try:
        report = build_comparison(results, args.reason or (cfg.get("comparison") or {}).get("reason"))
    except ReportError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    report["wdc_pave"] = wdc_pave(cfg.get("wdc_pave"), {"rules": extract_product_rules, "neural": neural.product_rows})
    ctx = RunContext.start(experiments_root=args.experiments, capability="constraints", name="extractor-compare",
                           seed=int(cfg["seed"]), config=cfg, config_file=str(args.config), tracker="none",
                           hardware=probe(), command=[sys.executable, "-m", __spec__.name, *argv])
    ctx.record.update(annotations=str(path), heldout_sha256=sha, splits_read=["validation"],
                      split_manifest_sha256=read_split_manifest(data_dirs(cfg)[1])["split_manifest_sha256"],
                      extractor_versions={"rules": EXTRACTOR_VERSION, "neural": neural.version},
                      model_dir=str(art), extractor_selection=report["selected"],
                      selection_reason="higher validation-portion micro span F1 per side (E05-REQ-79, INV-2)",
                      validation_metrics=report["validation_micro_f1"])
    print(f"run record: {ctx.finish(outcome='success', metrics=report)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
