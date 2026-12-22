"""Rule-based product extractor (CT-07, E05-REQ-17, E05-REQ-18).

Fields are normalized with `normalize_text`; spans are offsets in that normalized text.
There is no price rule: ESCI has no price, so `price_usd` never gets a row (O-05).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from substituterank.constraints.schema import FEATURE_PREFIX, attribute_spec, load_registry
from substituterank.constraints.units import NUMBER, UNIT_ALT, to_canonical
from substituterank.data_processing.text_normalize import normalize_text

EXTRACTOR_VERSION = "rules-v0"
FIELDS = [("title", "product_title"), ("bullet", "product_bullet_point"),
          ("description", "product_description"), ("color", "product_color")]
QUANTITY_RE = re.compile(rf"(?<![\w.])(?P<num>{NUMBER})\s*-?\s*(?P<unit>{UNIT_ALT})\b", re.I | re.A)
GB_KIND_RE = re.compile(r"\s*(?:ddr\d\s+)?(?P<kind>ram|memory|ssd|storage|hdd|emmc)\b", re.I)
CONNECTOR_RE = re.compile(r"\b(?:(USB[\s-]?C|Type[\s-]?C)|(Lightning)|(USB[\s-]?A)|(Micro[\s-]?USB))\b", re.I)
CONNECTORS = ["USB-C", "Lightning", "USB-A", "Micro-USB"]  # by regex group
NEG = r"(?P<neg>\b(?:not|without|no|non)[\s-]+)?"
MATERIAL_RE = re.compile(NEG + r"\b(?P<term>braided|nylon|pvc)\b", re.I)
DIMENSION_ATTR = {"W": "power_w", "m": "length_m", "L": "capacity_l", "V": "voltage_v"}


def _boolean_rules(registry: dict[str, Any]) -> list[tuple[str, re.Pattern]]:
    terms = registry["attributes"][FEATURE_PREFIX + "*"].get("terms", [])
    rules = [("touchscreen", re.compile(NEG + r"\btouch[\s-]?screen\b", re.I)),
             ("right_angle", re.compile(NEG + r"\bright[\s-]angled?\b", re.I))]
    return rules + [(FEATURE_PREFIX + t, re.compile(NEG + rf"\b{re.escape(t)}\b", re.I)) for t in terms]


def _text(value: Any) -> str | None:
    if value is None or value != value:  # None or NaN
        return None
    return normalize_text(value) or None


def extract_product_rules(product: dict[str, Any], registry: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Attribute rows (without ids and versions) for one CT-03 product."""
    registry = registry or load_registry()
    rows: list[dict[str, Any]] = []

    def add(attribute, value, unit, field, m, group=0):
        rows.append({"attribute": attribute, "value": value, "unit": unit, "raw_text": m[group],
                     "evidence_field": field, "evidence_span": [m.start(group), m.end(group)]})

    for field, column in FIELDS:
        text = _text(product.get(column))
        if text is None:
            continue
        if field == "color":
            rows.append({"attribute": "color", "value": text.lower(), "unit": None, "raw_text": text,
                         "evidence_field": field, "evidence_span": [0, len(text)]})
            continue
        for m in QUANTITY_RE.finditer(text):
            if (quantity := to_canonical(m["num"], m["unit"])) is None:
                continue
            value, unit = quantity
            attribute = DIMENSION_ATTR.get(unit)
            if unit == "GB" and (kind := GB_KIND_RE.match(text, m.end())):
                attribute = "ram_gb" if kind["kind"].lower() in ("ram", "memory") else "storage_gb"
            if attribute:
                add(attribute, value, unit, field, m)
        for m in CONNECTOR_RE.finditer(text):
            add("connector", CONNECTORS[m.lastindex - 1], None, field, m)
        for m in MATERIAL_RE.finditer(text):
            if not m["neg"]:
                add("material", m["term"].lower(), None, field, m, "term")
        for attribute, pattern in _boolean_rules(registry):
            for m in pattern.finditer(text):
                add(attribute, not m["neg"], None, field, m)
    return rows


def extract_product(product: dict[str, Any], extractor: Callable[[dict[str, Any]], list[dict]] | None = None,
                    registry: dict[str, Any] | None = None, *, name: str = "rules",
                    version: str = EXTRACTOR_VERSION) -> list[dict[str, Any]]:
    """CT-07 rows for one product. Raises SchemaError on an unregistered attribute. A row's own `confidence`
    (neural) overrides the rules' null."""
    registry = registry or load_registry()
    raw = extractor(product) if extractor else extract_product_rules(product, registry)
    for row in raw:
        attribute_spec(registry, row["attribute"])
    base = {"product_locale": product.get("product_locale"), "product_id": product.get("product_id"),
            "extractor": name, "extractor_version": version, "confidence": None,
            "schema_version": registry["schema_version"]}
    return [{**base, **row} for row in raw]
