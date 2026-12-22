"""Rule-based query extractor (CT-06, E05-REQ-09 … E05-REQ-16, INV-6).

The query is split into clauses at `,` `;` `.` `and` `but`. Per clause: a soft marker moves
its requirements to `preferences`; `not` / `without` / `no` + a word phrase becomes a hard
absence constraint and an exclusion; quantities become numeric constraints (a bare quantity
means `>=`). Spans are character offsets in the normalized query.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from substituterank.constraints.schema import FEATURE_PREFIX, attribute_spec, load_registry
from substituterank.constraints.units import NUMBER, UNIT_ALT, to_canonical
from substituterank.data_processing.text_normalize import normalize_text

EXTRACTOR_VERSION = "rules-v0"
OPERATORS = {"at least": ">=", "more than": ">", "over": ">", "above": ">", "under": "<",
             "less than": "<", "below": "<", "up to": "<=", "at most": "<=", "exactly": "="}
OP_ALT = "|".join(sorted(map(re.escape, OPERATORS), key=len, reverse=True))
PRICE = rf"\d{{1,3}}(?:,\d{{3}})+(?:\.\d+)?|{NUMBER}"
NUMERIC_RE = re.compile(
    rf"(?:\b(?P<neg>not|no|without)\s+)?(?:\b(?P<op>{OP_ALT})\s+)?"
    rf"(?:\$\s*(?P<price>{PRICE})|(?<![\w.])(?P<num>{NUMBER})\s*-?\s*(?P<unit>{UNIT_ALT})\b)", re.I | re.A)
NEGATION_RE = re.compile(r"\b(?:not|without|no)\s+(?P<phrase>[a-z][\w-]*(?:\s+[a-z][\w-]*)*)", re.I)
MATERIAL_RE = re.compile(r"\b(braided|nylon|pvc)\b", re.I)
SOFT_RE = re.compile(r"\b(?:preferably|ideally|prefer|if possible)\b", re.I)
DELIM_RE = re.compile(r",(?!\d{3})|;|\.(?!\d)|\band\b|\bbut\b", re.I)
CATEGORY_RE = re.compile(r"\b(laptop|phone case|charger|cable)s?\b", re.I)
RAM_RE = re.compile(r"\b(?:ram|memory)\b", re.I)
STORAGE_RE = re.compile(r"\b(?:ssd|storage|hdd|hard drive|emmc)\b", re.I)
BOOLEANS = {"touchscreen": "touchscreen", "touch_screen": "touchscreen",
            "right_angle": "right_angle", "right_angled": "right_angle"}
DIMENSION_ATTR = {"W": "power_w", "m": "length_m", "L": "capacity_l", "V": "voltage_v", "USD": "price_usd"}


def normalize_query(query: str) -> str:
    """Signal-preserving normalization: numbers, units and negation words stay (INV-6)."""
    return normalize_text(query) or ""


def _clauses(text: str):
    start = 0
    for m in DELIM_RE.finditer(text):
        yield start, text[start:m.start()]
        start = m.end()
    yield start, text[start:]


def _negated_attribute(phrase: str) -> str:
    key = re.sub(r"[\s-]+", "_", phrase.strip().lower())
    for alias, attribute in BOOLEANS.items():
        if key == alias or key.startswith(alias + "_"):
            return attribute
    return FEATURE_PREFIX + key.split("_")[0]


def _item(attribute, op, value, unit, hard, raw, unit_raw, span) -> dict[str, Any]:
    return {"attribute": attribute, "operator": op, "value": value, "unit": unit, "hard": hard,
            "raw_text": raw, "unit_raw": unit_raw, "span": span}


def extract_query_rules(text: str) -> dict[str, Any]:
    """CT-06 body (category, constraints, preferences, exclusions) for a normalized query."""
    items: list[dict[str, Any]] = []
    for offset, clause in _clauses(text):
        hard = SOFT_RE.search(clause) is None
        negated: list[tuple[int, int]] = []
        for m in NEGATION_RE.finditer(clause):
            negated.append(m.span())
            items.append(_item(_negated_attribute(m["phrase"]), "=", False, None, hard, m[0].strip(), None,
                               [offset + m.start(), offset + m.start() + len(m[0].strip())]))
        for m in NUMERIC_RE.finditer(clause):
            if m["neg"]:
                continue
            quantity = to_canonical(m["price"], "$") if m["price"] else to_canonical(m["num"], m["unit"])
            if quantity is None:
                continue
            value, unit = quantity
            attribute = DIMENSION_ATTR.get(unit)
            if unit == "GB":
                attribute = "ram_gb" if RAM_RE.search(clause) else "storage_gb" if STORAGE_RE.search(clause) else None
            if attribute is None:
                continue
            op = OPERATORS[m["op"].lower()] if m["op"] else ">="
            items.append(_item(attribute, op, value, unit, hard, m[0], "$" if m["price"] else m["unit"],
                               [offset + m.start(), offset + m.end()]))
        for m in MATERIAL_RE.finditer(clause):
            if not any(s <= m.start() < e for s, e in negated):
                items.append(_item("material", "=", m[1].lower(), None, hard, m[0], None,
                                   [offset + m.start(), offset + m.end()]))
    items.sort(key=lambda c: c["span"][0])
    category = CATEGORY_RE.search(text)
    constraints = [c for c in items if c["hard"]]
    return {
        "category": category[1].lower() if category else None,
        "constraints": constraints,
        "preferences": [c for c in items if not c["hard"]],
        "exclusions": [c["attribute"] for c in constraints if c["operator"] == "=" and c["value"] is False],
    }


def parse_query(query: str, extractor: Callable[[str], dict[str, Any]] = extract_query_rules,
                registry: dict[str, Any] | None = None) -> dict[str, Any]:
    """CT-06 object. An extractor error or unregistered attribute yields `parse_status` `failed`. An extractor
    object may carry `name` and `version` (the neural one does); a plain function is the rule extractor."""
    registry = registry or load_registry()
    record = {"schema_version": registry["schema_version"], "extractor": getattr(extractor, "name", "rules"),
              "extractor_version": getattr(extractor, "version", EXTRACTOR_VERSION)}
    try:
        body = extractor(normalize_query(query))
        for c in body["constraints"] + body["preferences"]:
            attribute_spec(registry, c["attribute"])
    except Exception:  # noqa: BLE001 - any extractor failure is reported, never raised
        return {**record, "category": None, "constraints": [], "preferences": [], "exclusions": [],
                "parse_status": "failed"}
    found = body["constraints"] or body["preferences"] or body["exclusions"]
    return {**record, **body, "parse_status": "parsed" if found else "empty"}
