"""Challenge-set items, candidate generation and the blind review sheet (CT-16; E05-REQ-39 … E05-REQ-44).

Usage:
  python -m substituterank.constraints.challenge generate --config configs/challenge.yaml
  python -m substituterank.constraints.challenge sample --config configs/challenge.yaml --n 100

`generate` drafts items from `validation` queries (the Negations and Parse Pattern buckets first, then the
other buckets) and then from templates. Each candidate pool is the query's ESCI judged products (real
queries) or catalog products whose title holds the template's keyword; no model scores are needed. It
writes the drafts, which keep the rule evaluator's states away from the reviewer, and a blind sheet with
one row per (item, candidate, hard constraint). The owner fills `state` with satisfied, violated, unknown
or reject (any reject drops the item; blank rows leave it pending). `freeze` (constraints/freeze.py)
reads the filled sheet. `sample` writes a blank sheet of N drafted items for a second annotator (O-10).
"""

from __future__ import annotations

import argparse
import copy
import csv
import hashlib
import json
import random
import re
import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any

from substituterank.common.config import canonical_json, load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.constraints.evaluator import evaluate
from substituterank.constraints.query_rules import parse_query
from substituterank.constraints.schema import CONFIG_DIR, attribute_spec, load_registry, load_registry_version
from substituterank.constraints.units import to_canonical
from substituterank.data_processing.split import normalize_query
from substituterank.data_processing.text_normalize import normalize_text

TYPES = ("numeric", "categorical", "negation", "compatibility", "compound", "unit", "missing")
ORIGINS = ("esci_source_bucket", "template", "paraphrase")
ITEM_FIELDS = ["item_id", "version", "query", "constraint_type", "category", "gold_constraints", "candidates",
               "counterfactual_of", "origin", "reviewers", "review_status"]
CANDIDATE_FIELDS = ["product_id", "gold_states", "gold_eligible"]
REVIEW_STATUS = ("pending", "approved", "rejected")
STATES = ("satisfied", "violated", "unknown")
REJECT = "reject"
S, V, U = STATES
BUCKET_ORDER = {"negations": 0, "parse_pattern": 1}  # E05-REQ-42: these real buckets come first
SHEET_COLUMNS = ["item_id", "constraint_type", "origin", "query", "constraint_no", "constraint", "product_id",
                 "product_text", "state", "notes"]
TEXT_FIELDS = [("TITLE", "product_title"), ("BULLETS", "product_bullet_point"),
               ("DESCRIPTION", "product_description"), ("BRAND", "product_brand"), ("COLOR", "product_color")]


class ChallengeError(ValueError):
    """A challenge item, review sheet or freeze request breaks a CT-16 rule; nothing is written."""


@lru_cache(maxsize=16)
def _registry(version: str, config_dir: str) -> dict[str, Any]:
    return load_registry_version(version, config_dir)


def hard_constraints(item_or_parse: dict[str, Any]) -> list[dict[str, Any]]:
    parsed = item_or_parse.get("gold_constraints", item_or_parse)
    return [c for c in parsed["constraints"] if c.get("hard", True)]


def check_item(item: dict[str, Any], config_dir: str | Path = CONFIG_DIR) -> None:
    """Raise unless `item` holds every CT-16 field; gold attributes must exist in the item's schema version."""
    iid = item.get("item_id", "?")
    missing = [f for f in ITEM_FIELDS if f not in item]
    for i, cand in enumerate(item.get("candidates") or []):
        missing += [f"candidates[{i}].{f}" for f in CANDIDATE_FIELDS if f not in cand]
    if missing:
        raise ChallengeError(f"item {iid} lacks CT-16 field(s) {', '.join(missing)}")
    for field, allowed in (("constraint_type", TYPES), ("origin", ORIGINS), ("review_status", REVIEW_STATUS)):
        if item[field] not in allowed:
            raise ChallengeError(f"item {iid}: {field} {item[field]!r} is not one of {', '.join(allowed)}")
    if not item["candidates"] or not hard_constraints(item):
        raise ChallengeError(f"item {iid} needs candidates and at least one hard gold constraint")
    registry = _registry(item["gold_constraints"]["schema_version"], str(config_dir))
    for c in item["gold_constraints"]["constraints"]:
        attribute_spec(registry, c["attribute"])


def _converted(c: dict[str, Any]) -> bool:
    """True when the query wrote the value in a non-canonical unit (6 ft, 2 TB, 1.5 kW)."""
    quantity = to_canonical("1", c["unit_raw"]) if c.get("unit_raw") else None
    return quantity is not None and quantity[0] != 1.0


def constraint_type(parsed: dict[str, Any], registry: dict[str, Any]) -> str:
    """The item type from its gold constraints; `missing` is set by the generator, not here."""
    hard = hard_constraints(parsed)
    if parsed.get("exclusions") or any(c["operator"] == "!=" or c["value"] is False for c in hard):
        return "negation"
    if len(hard) > 1:
        return "compound"
    if any(_converted(c) for c in hard):
        return "unit"
    if any(c["operator"] == "compatible_with" for c in hard):
        return "compatibility"
    return "numeric" if attribute_spec(registry, hard[0]["attribute"])["type"] == "number" else "categorical"


def _selection_states(hard: list[dict], states: list[str], title: str | None) -> list[str]:
    """Rule states; a compatibility check the rules cannot read uses the title as a selection proxy only."""
    out = list(states)
    for i, c in enumerate(hard):
        if c["operator"] == "compatible_with" and out[i] == U and title is not None:
            out[i] = S if str(c["value"]).casefold() in title.casefold() else V
    return out


def _item_id(query: str, product_ids: list[str]) -> str:
    key = f"{normalize_query(query)}|{','.join(sorted(product_ids))}"
    return "ch-" + hashlib.sha256(key.encode()).hexdigest()[:10]


def _parse(query: str, constraints: list[dict] | None, registry: dict[str, Any]) -> dict[str, Any] | None:
    parsed = parse_query(query, registry=registry)
    if constraints is not None:
        full = [{"unit": None, "hard": True, "raw_text": query, "unit_raw": None, "span": None, **c}
                for c in constraints]
        parsed = {**parsed, "constraints": full, "extractor": "template", "parse_status": "parsed"}
    hard = hard_constraints(parsed)
    if parsed["parse_status"] != "parsed" or not hard or any(c["attribute"] == "price_usd" for c in hard):
        return None  # price never enters the set on ESCI (O-05 recommendation)
    return parsed


def build_item(query: str, pool_rows: dict[str, list[dict]], *, origin: str, category: str,
               constraints: list[dict] | None = None, esci_query_id: str | None = None,
               titles: dict[str, str] | None = None, candidates: list[str] | None = None,
               max_per_state: int = 2, seed: int = 0, registry: dict[str, Any] | None = None,
               missing_only: bool = False) -> dict | None:
    """A pending CT-16 draft whose candidates meet and violate the constraints, or None.

    With `candidates` the products are taken as given. Otherwise: up to `max_per_state` all-satisfied
    products, as many violators (one per constraint first) and one Unknown. With no violator but an
    Unknown, or with `missing_only`, the item is a `missing` item (Unknowns plus one all-satisfied control).
    """
    registry = registry or load_registry()
    parsed = _parse(query, constraints, registry)
    if parsed is None:
        return None
    hard = hard_constraints(parsed)
    ids = list(candidates) if candidates is not None else sorted(pool_rows)
    states = {p: [str(c["state"]) for c in evaluate(parsed, pool_rows.get(p, []), p, registry=registry)["constraints"]]
              for p in ids}
    kind = constraint_type(parsed, registry)
    if candidates is None:
        random.Random(f"{seed}|{query}").shuffle(ids)
        sel = {p: _selection_states(hard, states[p], (titles or {}).get(p)) for p in ids}
        full = [p for p in ids if all(s == S for s in sel[p])]
        viol = [p for p in ids if V in sel[p]]
        unknown = [p for p in ids if V not in sel[p] and U in sel[p]]
        first = [next((p for p in viol if sel[p][i] == V), None) for i in range(len(hard))]
        viol = list(dict.fromkeys([p for p in first if p] + viol))
        if full and viol and not missing_only:
            ids = full[:max_per_state] + viol[:max_per_state] + unknown[:1]
        elif full and unknown:
            ids, kind = unknown[:max_per_state] + full[:1], "missing"
        else:
            return None
    return {"item_id": _item_id(query, ids), "version": "draft", "query": query, "esci_query_id": esci_query_id,
            "constraint_type": kind, "category": category, "gold_constraints": parsed,
            "candidates": [{"product_id": p, "gold_states": [], "gold_eligible": None} for p in ids],
            "counterfactual_of": None, "origin": origin, "reviewers": [], "review_status": "pending",
            "draft": {p: states[p] for p in ids}}


def _attr_map(rows: list[dict]) -> dict[str, frozenset]:
    out: dict[str, set] = {}
    for r in rows:
        out.setdefault(r["attribute"], set()).add(json.dumps(r["value"], sort_keys=True))
    return {k: frozenset(v) for k, v in out.items()}


def differ_in_one(a_rows: list[dict], b_rows: list[dict]) -> bool:
    """Exactly one attribute differs and at least one other attribute is shared (CT-16 counterfactual)."""
    a, b = _attr_map(a_rows), _attr_map(b_rows)
    differ = [k for k in a.keys() | b.keys() if a.get(k) != b.get(k)]
    return len(differ) == 1 and any(a[k] == b[k] for k in a.keys() & b.keys())


def link_counterfactuals(items: list[dict], rows_by_pid: dict[str, list[dict]]) -> list[dict]:
    """Set `counterfactual_of` on one-candidate items with the same gold constraints whose products differ
    in exactly one attribute (E05-REQ-41); the later item points at the earlier one."""
    seen: dict[str, list[dict]] = {}
    for item in items:
        if len(item["candidates"]) != 1:
            continue
        key = canonical_json([[c["attribute"], c["operator"], c["value"]] for c in hard_constraints(item)])
        pid = item["candidates"][0]["product_id"]
        for other in seen.get(key, []):
            if differ_in_one(rows_by_pid.get(other["candidates"][0]["product_id"], []), rows_by_pid.get(pid, [])):
                item["counterfactual_of"] = other["item_id"]
                break
        seen.setdefault(key, []).append(item)
    return items


def find_pairs(hard: list[dict], states: dict[str, list[str]], rows_by_pid: dict[str, list[dict]],
               order: list[str], limit: int = 1) -> list[tuple[str, str]]:
    """Up to `limit` disjoint (all-satisfied, violator) pairs whose products differ only in one constrained
    attribute and share at least one other attribute."""
    maps = {p: _attr_map(rows_by_pid.get(p, [])) for p in order}
    pairs: list[tuple[str, str]] = []
    used: set[str] = set()
    for attribute in dict.fromkeys(c["attribute"] for c in hard):
        groups: dict[frozenset, list[str]] = {}
        for p in order:
            if attribute in maps[p]:
                rest = frozenset((k, v) for k, v in maps[p].items() if k != attribute)
                if rest:
                    groups.setdefault(rest, []).append(p)
        for members in groups.values():
            sat = [p for p in members if all(s == S for s in states[p])]
            vio = [p for p in members if V in states[p]]
            for a in sat:
                b = next((p for p in vio if p not in used and maps[p][attribute] != maps[a][attribute]), None)
                if b and a not in used and len(pairs) < limit:
                    pairs.append((a, b))
                    used |= {a, b}
    return pairs


def generate(real: list[dict], templates: list[dict], rows_by_pid: dict[str, list[dict]], *, cap: int,
             titles: dict[str, str] | None = None, seed: int = 0, max_per_state: int = 2,
             missing_items: bool = False, max_pairs: int = 1,
             registry: dict[str, Any] | None = None) -> tuple[list[dict], dict[str, Any]]:
    """Drafts in priority order (real Negations, Parse Pattern, other real, templates). Each main item is
    followed by a `missing` item when `missing_items` and the pool allows one, then by up to `max_pairs`
    counterfactual pairs; generation stops at `cap` items."""
    registry = registry or load_registry()
    ordered = sorted(real, key=lambda q: BUCKET_ORDER.get(q.get("bucket"), len(BUCKET_ORDER))) + list(templates)
    items: list[dict] = []
    seen: set[str] = set()
    skipped = 0
    for q in ordered:
        if len(items) >= cap:
            break
        pool = {p: rows_by_pid.get(p, []) for p in q["pool"]}
        common = dict(origin=q["origin"], category=q["category"], constraints=q.get("constraints"),
                      esci_query_id=q.get("esci_query_id"), titles=titles, registry=registry)
        item = build_item(q["query"], pool, max_per_state=max_per_state, seed=seed, **common)
        if item is None:
            skipped += 1
            continue
        new = [item]
        if item["constraint_type"] != "missing":
            if missing_items and (extra := build_item(q["query"], pool, max_per_state=max_per_state, seed=seed,
                                                      missing_only=True, **common)):
                new.append(extra)
            hard = hard_constraints(item)
            sel = {p: _selection_states(hard, [str(c["state"]) for c in evaluate(item["gold_constraints"], rows,
                                                                                  p, registry=registry)["constraints"]],
                                        (titles or {}).get(p)) for p, rows in pool.items()}
            for pair in find_pairs(hard, sel, pool, sorted(pool), limit=max_pairs):
                new += link_counterfactuals([build_item(q["query"], pool, candidates=[p], **common) for p in pair],
                                            pool)
        for it in new:
            if it["item_id"] not in seen and len(items) < cap:
                seen.add(it["item_id"])
                items.append(it)
    stats = {"n_queries_considered": len(ordered), "n_queries_skipped": skipped, "n_items": len(items),
             "by_type": dict(Counter(it["constraint_type"] for it in items)),
             "by_origin": dict(Counter(it["origin"] for it in items)),
             "n_counterfactual_items": sum(it["counterfactual_of"] is not None for it in items)}
    return items, stats


def interleave_by_type(items: list[dict]) -> list[dict]:
    """Round-robin over constraint types so the first ~200 sheet rows already cover every type."""
    queues = [[it for it in items if it["constraint_type"] == t] for t in TYPES]
    out: list[dict] = []
    while any(queues):
        out += [q.pop(0) for q in queues if q]
    return out


def product_text(product: dict[str, Any]) -> str:
    parts = []
    for label, column in TEXT_FIELDS:
        value = product.get(column)
        text = normalize_text(value) if isinstance(value, str) else None
        if text:
            parts.append(f"{label}: {text}")
    return " | ".join(parts)


def describe(c: dict[str, Any]) -> str:
    value = c["value"]
    if isinstance(value, bool):
        return f"{c['attribute']} = {'yes' if value else 'no'}"
    if isinstance(value, float | int):
        return f"{c['attribute']} {c['operator']} {value:g} {c.get('unit') or ''}".rstrip()
    return f"{c['attribute']} {c['operator']} {value}"


def write_sheet(path: Path, items: list[dict], products: dict[str, dict], seed: int = 0) -> str:
    """The blind sheet: no rule state, candidates shuffled within each item. Returns its SHA-256."""
    rng = random.Random(seed)
    rows = []
    for it in items:
        pids = [c["product_id"] for c in it["candidates"]]
        rng.shuffle(pids)
        for pid in pids:
            text = product_text(products.get(pid, {}))
            for n, c in enumerate(hard_constraints(it), start=1):
                rows.append({"item_id": it["item_id"], "constraint_type": it["constraint_type"],
                             "origin": it["origin"], "query": it["query"], "constraint_no": n,
                             "constraint": describe(c), "product_id": pid, "product_text": text,
                             "state": "", "notes": ""})
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=SHEET_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_review(sheet: Path, items: list[dict], reviewer: str) -> list[dict]:
    """Items with the sheet's states: approved (every row labelled), rejected (any reject) or pending
    (every row blank). Raises naming each bad value, partly reviewed item and missing row."""
    expected = {(it["item_id"], c["product_id"], n) for it in items for c in it["candidates"]
                for n in range(1, len(hard_constraints(it)) + 1)}
    cells: dict[tuple, tuple[str, str]] = {}
    seen: set[tuple] = set()
    errors: list[str] = []
    with Path(sheet).open(newline="") as fh:
        for line, row in enumerate(csv.DictReader(fh), start=2):  # line 1 is the header
            key = (row["item_id"], row["product_id"], int(row["constraint_no"]))
            if key not in expected:
                errors.append(f"line {line}: {key} is not a drafted row")
                continue
            seen.add(key)
            value = (row.get("state") or "").strip().lower()
            if value and value not in (*STATES, REJECT):
                errors.append(f"line {line}: state {row['state']!r} is not satisfied, violated, unknown, reject "
                              f"or blank")
                continue
            cells[key] = (value, (row.get("notes") or "").strip())
    errors += [f"missing from sheet: {k}" for k in sorted(expected - seen)]
    out = []
    for it in items:
        new = copy.deepcopy(it)
        new.pop("draft", None)
        hard = hard_constraints(it)
        keys = [(it["item_id"], c["product_id"], n) for c in it["candidates"] for n in range(1, len(hard) + 1)]
        values = [cells.get(k, ("", ""))[0] for k in keys]
        if REJECT in values:
            new.update(review_status="rejected", reviewers=[reviewer])
        elif not any(values):
            new.update(review_status="pending", reviewers=[])
        elif "" in values:
            errors.append(f"item {it['item_id']} is partly reviewed (fill or reject every row)")
            continue
        else:
            for cand in new["candidates"]:
                got = [cells[(it["item_id"], cand["product_id"], n)] for n in range(1, len(hard) + 1)]
                cand["gold_states"] = [{"attribute": c["attribute"], "operator": c["operator"],
                                        "target_value": c["value"], "product_value": None, "state": state,
                                        "evidence_field": None, "evidence_span": None}
                                       for c, (state, _) in zip(hard, got)]
                cand["gold_eligible"] = all(state != V for state, _ in got)
                if notes := "; ".join(n for _, n in got if n):
                    cand["review_notes"] = notes
            new.update(review_status="approved", reviewers=[reviewer])
        out.append(new)
    if errors:
        raise ChallengeError("review sheet " + str(sheet) + ": " + "; ".join(errors))
    return out


def sample_items(items: list[dict], n: int, seed: int) -> list[dict]:
    """A seeded sample of `n` items in their original order (the second annotator's share, O-10)."""
    keep = set(random.Random(seed).sample(range(len(items)), min(n, len(items))))
    return [it for i, it in enumerate(items) if i in keep]


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def check_no_llm_drafts(path: Path) -> None:
    """E05-REQ-74: an evaluation or challenge file holds no LLM-drafted pre-annotation (training data only)."""
    for n, row in enumerate(read_jsonl(path), start=1):
        if row.get("origin") == "llm_draft":
            raise ChallengeError(f"{path} line {n} (row {row.get('item_id') or row.get('id')}): origin llm_draft is "
                                 "allowed in training data only (TRAINING_PLAN §6.4)")


def write_jsonl(path: Path, rows: list[dict]) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, sort_keys=True, default=str) + "\n" for r in rows))
    return path


# ---- real data (CLI) -------------------------------------------------------------------------------

def category_of(query: str, categories: dict[str, list[str]]) -> str | None:
    text = query.lower()
    for name, words in categories.items():
        if any(re.search(rf"\b{re.escape(w)}s?\b", text) for w in words):
            return name
    return None


def split_ids(splits_dir: Path, manifest: dict[str, Any], split: str) -> list[str]:
    return (splits_dir / manifest["splits"][split]["query_ids_file"]).read_text().split()


def read_parquet(path: Path, columns: list[str] | None, key: str | None = None, values: list | None = None):
    """Columns of a parquet file; with `key`, only rows whose key is in `values`, filtered batch by batch
    so a large text table is never held whole."""
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    pf = pq.ParquetFile(path)
    if key is None:
        return pf.read(columns=columns).to_pandas()
    wanted = pa.array(values)
    batches = [b.filter(pc.is_in(b[key], value_set=wanted)) for b in pf.iter_batches(batch_size=65536, columns=columns)]
    return pa.Table.from_batches(batches).to_pandas()


def store_rows(store_path: Path, product_ids: list[str] | None = None) -> dict[str, list[dict]]:
    """CT-07 rows of the given products (None: every product) from the attribute store (JSON `value` decoded)."""
    frame = read_parquet(store_path, ["product_id", "attribute", "value", "unit", "raw_text", "evidence_field",
                               "evidence_span", "extractor_version", "schema_version"],
                         None if product_ids is None else "product_id", product_ids)
    out: dict[str, list[dict]] = {}
    for r in frame.to_dict("records"):
        r["value"] = json.loads(r["value"])
        r["evidence_span"] = None if r["evidence_span"] is None else [int(x) for x in r["evidence_span"]]
        out.setdefault(r["product_id"], []).append(r)
    return out


def real_queries(cfg: dict[str, Any], examples_path: Path, splits_dir: Path, manifest: dict[str, Any]) -> list[dict]:
    """Source-split queries with their judged pools; ESCI labels are never read."""
    split = cfg.get("source_split", "validation")
    if split != "validation":
        raise ChallengeError(f"source_split {split!r}: real challenge queries come from validation only "
                             "(train would trip the trainers' INV-10 query check; test stays closed, INV-3)")
    qids = [int(q) for q in split_ids(splits_dir, manifest, split)]
    ex = read_parquet(examples_path, ["query_id", "query", "product_id", "source"], "query_id", qids)
    out = []
    for qid, group in ex.groupby("query_id", sort=True):
        query = group["query"].iloc[0]
        category = category_of(query, cfg["categories"])
        if category:
            out.append({"query": query, "origin": "esci_source_bucket", "bucket": group["source"].iloc[0],
                        "category": category, "pool": sorted(set(group["product_id"])), "esci_query_id": str(qid)})
    return out


def template_queries(cfg: dict[str, Any], store_path: Path, products_path: Path, train_norm: set[str],
                     seed: int) -> tuple[list[dict], dict[str, str], int]:
    """Filled templates with title-keyword pools; a template equal to a train query (INV-10) or outside the
    categories is dropped."""
    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    registry = load_registry()
    table = pq.read_table(products_path, columns=["product_id", "product_title"])
    mask = None
    for word in {t["title_has"].format(v=v) for t in cfg.get("templates", []) for v in t["values"]}:
        hit = pc.fill_null(pc.match_substring(table["product_title"], word, ignore_case=True), False)
        mask = hit if mask is None else pc.or_(mask, hit)
    sub = table.filter(mask).to_pandas() if mask is not None else table.slice(0, 0).to_pandas()
    del table
    titles = dict(zip(sub["product_id"], sub["product_title"]))
    has = (read_parquet(store_path, ["product_id", "attribute"], "product_id", sorted(titles))
           .groupby("attribute")["product_id"].agg(set).to_dict())
    rng, out, dropped, used = random.Random(seed), [], 0, {}
    size = int(cfg.get("template_pool", 300))
    lowered = {p: str(title).lower() for p, title in titles.items()}
    for t in cfg.get("templates", []):
        for v in t["values"]:
            query, word = t["query"].format(v=v), t["title_has"].format(v=v).lower()
            category = category_of(query, cfg["categories"])
            if category is None or normalize_query(query) in train_norm:
                dropped += 1
                continue
            constraints = None
            if t.get("constraints"):
                constraints = [{**c, "value": c["value"].format(v=v) if isinstance(c["value"], str) else c["value"]}
                               for c in t["constraints"]]
            parsed = _parse(query, constraints, registry)
            if parsed is None:
                dropped += 1
                continue
            matches = sorted(p for p, title in lowered.items() if word in title)
            attrs = {c["attribute"] for c in hard_constraints(parsed)}
            with_rows = [p for p in matches if any(p in has.get(a, ()) for a in attrs)] or matches
            pool = rng.sample(with_rows, min(size, len(with_rows)))
            if constraints:  # compatibility: make sure the pool holds titles that name the target
                target = str(constraints[0]["value"]).lower()
                named = [p for p in matches if target in lowered[p]]
                pool = sorted(set(pool) | set(rng.sample(named, min(size // 4, len(named)))))
            used.update({p: titles[p] for p in pool})
            out.append({"query": query, "origin": "template", "category": category, "pool": sorted(pool),
                        "constraints": constraints})
    return out, used, dropped


def run_generate(cfg_path: Path, experiments: Path, argv: list[str] | None = None) -> Path:
    from substituterank.data_processing.split import read_split_manifest

    cfg = load_config(cfg_path)
    data = load_config(cfg["data_config"])
    seed = int(cfg.get("seed", 13))
    processed = Path(data.get("processed_dir", "data/processed"))
    splits_dir = Path(data.get("splits_dir", processed / "splits"))
    manifest = read_split_manifest(splits_dir / "MANIFEST.json")
    store_path = Path(cfg["attribute_store"])
    ctx = RunContext.start(experiments_root=experiments, capability="constraints", name="challenge-generate",
                           seed=seed, config=cfg, config_file=str(cfg_path), tracker="none", hardware=probe(),
                           command=[sys.executable, "-m", __spec__.name, *(argv or [])])
    ctx.record["evidence_label"] = "IMPLEMENTED_UNVERIFIED"  # drafts only; the owner's review makes gold
    examples_path = processed / "examples.parquet"
    real = real_queries(cfg, examples_path, splits_dir, manifest)
    train_ids = [int(q) for q in split_ids(splits_dir, manifest, "train")]
    train_norm = set(read_parquet(examples_path, ["query_id", "query"], "query_id", train_ids)["query"]
                     .drop_duplicates().map(normalize_query))
    templates, titles, dropped = template_queries(cfg, store_path, processed / "products.parquet", train_norm, seed)
    pool_ids = sorted({p for q in real + templates for p in q["pool"]})
    rows = store_rows(store_path, pool_ids)
    items, stats = generate(real, templates, rows, cap=int(cfg.get("max_items", 1200)), titles=titles, seed=seed,
                            max_per_state=int(cfg.get("max_per_state", 2)),
                            missing_items=bool(cfg.get("missing_items", False)), max_pairs=int(cfg.get("max_pairs", 1)))
    items = interleave_by_type(items)
    cand_ids = sorted({c["product_id"] for it in items for c in it["candidates"]})
    products = {r["product_id"]: r for r in read_parquet(processed / "products.parquet", None, "product_id", cand_ids)
                .to_dict("records")}
    drafts = write_jsonl(Path(cfg["drafts"]), items)
    sheet_sha = write_sheet(Path(cfg["sheet"]), items, products, seed=seed)
    n_rows = sum(len(it["candidates"]) * len(hard_constraints(it)) for it in items)
    ctx.record.update(split_manifest_sha256=manifest["split_manifest_sha256"], splits_read=["validation"],
                      train_query_text_read_for="dropping templates equal to a train query (INV-10)",
                      esci_labels_read=False, drafts=str(drafts), sheet=str(cfg["sheet"]), sheet_sha256=sheet_sha)
    metrics = {**stats, "n_real_queries": len(real), "n_template_queries": len(templates),
               "n_templates_dropped": dropped, "n_sheet_rows": n_rows, "n_candidates": len(cand_ids)}
    ctx.log(json.dumps(metrics))
    run_dir = ctx.finish(outcome="success", metrics=metrics)
    print(f"drafts: {drafts}\nsheet: {cfg['sheet']} ({n_rows} rows, {len(items)} items)\nrun record: {run_dir}")
    return run_dir


def run_sample(cfg_path: Path, n: int, out: Path | None) -> Path:
    cfg = load_config(cfg_path)
    data = load_config(cfg["data_config"])
    processed = Path(data.get("processed_dir", "data/processed"))
    items = sample_items(read_jsonl(Path(cfg["drafts"])), n, int(cfg.get("seed", 13)) + 1)
    ids = sorted({c["product_id"] for it in items for c in it["candidates"]})
    products = {r["product_id"]: r for r in read_parquet(processed / "products.parquet", None, "product_id", ids)
                .to_dict("records")}
    path = Path(out or cfg["second_sheet"])
    write_sheet(path, items, products, seed=int(cfg.get("seed", 13)) + 1)
    print(f"second-annotator sheet: {path} ({len(items)} items)")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["generate", "sample"])
    parser.add_argument("--config", type=Path, default=Path("configs/challenge.yaml"))
    parser.add_argument("--experiments", type=Path, default=Path("experiments"))
    parser.add_argument("--n", type=int, default=100, help="sample: items for the second annotator")
    parser.add_argument("--out", type=Path, default=None, help="sample: sheet path (default: second_sheet)")
    args = parser.parse_args(argv)
    if args.command == "generate":
        run_generate(args.config, args.experiments, argv if argv is not None else sys.argv[1:])
    else:
        run_sample(args.config, args.n, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
