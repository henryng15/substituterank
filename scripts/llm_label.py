"""Label constraint sheets with a Claude model through the local `claude` CLI (B5 clean labels, D-052).

Each sheet row is {"item", "query", "title", "brand", "color", "bullets"}; the labeller sees nothing else (no rule
output, no ESCI label). Output: <out>/<labeller>/<sheet basename>.jsonl with {"item", "label"} rows, plus the raw
responses and a usage log. Two prompt variants word the same guideline differently (A: the guideline as written;
B: a step-by-step reading, items in reverse order), so two labellers do not share one context.

  python scripts/llm_label.py --labeller A --model claude-opus-5-5 --variant A --out data/processed/clean_labels/labels \
      data/processed/clean_labels/train_a_*.jsonl
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

LABELS = ("satisfied", "violated", "unknown")

PROMPT_A = """You label whether a product meets the requirements of a shopping query, using only the product text given.

For one query and one product, from the title, brand, color and bullet text only:
- violated: the text states a value or property that contradicts a requirement of the query.
- satisfied: the text supports every requirement.
- unknown: otherwise.

A number without "at least", "under" or similar is the value asked for. A product offered in several values satisfies
if one of them is the value asked for. Brand and product type are not requirements. A query whose words only look like a
requirement (a title, a name) gets satisfied for every product.

Answer with one JSON object per line, {"item": <item>, "label": "satisfied" | "violated" | "unknown"}, one line per
item given, and no other text."""

PROMPT_B = """You are checking shopping search results. For every item, decide if the product can meet what the
shopper explicitly required.

Work through each item silently:
1. Find the hard requirements in the query: a size, quantity or measurement; a color; a material; something the
   product must not have ("without", "no", "free"); or a named device or part it must fit. Brand, product type,
   gender, age group and style are NOT requirements. If the query only names a title or a product (words that look
   like a requirement but are a name), it has no requirement.
2. Read the product's title, brand, color and bullets. A bare number in the query ("2 m", "100W") asks for exactly
   that value; "at least", "under", "up to" and similar set a bound. A listing that offers several values meets the
   requirement if one of them matches.
3. Decide:
   - "violated" if the product text contradicts any requirement;
   - "satisfied" if the text supports every requirement, or the query has no requirement;
   - "unknown" if the text does not say enough to tell.

Output only JSON Lines: {"item": <item>, "label": "..."} for every item, nothing else."""


def render(rows: list[dict]) -> str:
    keep = ("item", "query", "title", "brand", "color", "bullets")
    return "\n".join(json.dumps({k: r.get(k) for k in keep}, ensure_ascii=False) for r in rows)


def call(model: str, system: str, rows: list[dict], effort: str | None) -> tuple[str, dict]:
    cmd = ["claude", "-p", "--model", model, "--system-prompt", system, "--tools", "", "--strict-mcp-config",
           "--setting-sources", "", "--no-session-persistence", "--output-format", "json"]
    if effort:
        cmd += ["--effort", effort]
    msg = f"Label these {len(rows)} items:\n\n{render(rows)}"
    p = subprocess.run(cmd, input=msg, capture_output=True, text=True, timeout=1800)
    if p.returncode != 0:
        raise RuntimeError(f"claude exited {p.returncode}: {p.stderr[-500:]}")
    d = json.loads(p.stdout)
    return d.get("result") or "", {"usage": d.get("usage"), "models": list(d.get("modelUsage") or {}),
                                    "duration_ms": d.get("duration_ms")}


def parse(text: str, wanted: set[int]) -> dict[int, str]:
    out: dict[int, str] = {}
    for line in text.splitlines():
        line = line.strip().strip(",")
        if not line.startswith("{"):
            continue
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if r.get("item") in wanted and r.get("label") in LABELS:
            out[int(r["item"])] = r["label"]
    return out


def label_chunk(model: str, system: str, rows: list[dict], effort: str | None, raw_dir: Path, tag: str) -> dict[int, str]:
    got: dict[int, str] = {}
    todo = rows
    for attempt in range(3):
        text, meta = call(model, system, todo, effort)
        (raw_dir / f"{tag}-try{attempt}.json").write_text(json.dumps({"meta": meta, "result": text}, ensure_ascii=False))
        got.update(parse(text, {r["item"] for r in todo}))
        todo = [r for r in rows if r["item"] not in got]
        if not todo:
            break
    return got


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("sheets", nargs="+", type=Path)
    ap.add_argument("--labeller", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--variant", choices=["A", "B"], required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--chunk", type=int, default=80)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--effort", default=None)
    a = ap.parse_args(argv)
    system = PROMPT_A if a.variant == "A" else PROMPT_B
    out_dir = a.out / a.labeller
    raw_dir = out_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    jobs = []
    for sheet in a.sheets:
        dest = out_dir / sheet.name
        if dest.exists():
            print(f"skip {sheet.name}: labels exist", file=sys.stderr)
            continue
        rows = [json.loads(x) for x in sheet.read_text().splitlines() if x.strip()]
        if a.variant == "B":
            rows = rows[::-1]
        chunks = [rows[i:i + a.chunk] for i in range(0, len(rows), a.chunk)]
        jobs.append((sheet, dest, rows, chunks))
    t0 = time.time()
    with ThreadPoolExecutor(a.workers) as pool:
        for sheet, dest, rows, chunks in jobs:
            futs = [pool.submit(label_chunk, a.model, system, c, a.effort, raw_dir, f"{sheet.stem}-{i:03d}")
                    for i, c in enumerate(chunks)]
            got: dict[int, str] = {}
            for f in futs:
                got.update(f.result())
            missing = [r["item"] for r in rows if r["item"] not in got]
            order = sorted(got)
            dest.write_text("".join(json.dumps({"item": i, "label": got[i]}) + "\n" for i in order))
            print(f"{sheet.name}: {len(got)}/{len(rows)} labelled, missing {missing[:10]}, "
                  f"{time.time() - t0:.0f} s", file=sys.stderr, flush=True)
    meta = {"labeller": a.labeller, "model": a.model, "variant": a.variant, "chunk": a.chunk, "effort": a.effort,
            "sheets": [str(s) for s in a.sheets], "finished_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    (out_dir / f"meta-{int(t0)}.json").write_text(json.dumps(meta, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
