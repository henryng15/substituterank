"""Unit normalization to canonical units (E05-REQ-04 … E05-REQ-08). Storage is decimal GB."""

from __future__ import annotations

import re

# unit token (lowercase) -> (canonical unit, factor to canonical)
UNITS: dict[str, tuple[str, float]] = {
    **{u: ("W", 1.0) for u in ("w", "watt", "watts")}, "kw": ("W", 1000.0),
    **{u: ("m", 1.0) for u in ("m", "meter", "meters", "metre", "metres")},
    "cm": ("m", 0.01), "mm": ("m", 0.001),
    **{u: ("m", 0.3048) for u in ("ft", "feet", "foot")},
    **{u: ("m", 0.0254) for u in ("inch", "inches")},
    "gb": ("GB", 1.0), "tb": ("GB", 1000.0), "gib": ("GB", 1024**3 / 1e9), "tib": ("GB", 1024**4 / 1e9),
    **{u: ("L", 1.0) for u in ("l", "liter", "liters", "litre", "litres")}, "ml": ("L", 0.001),
    **{u: ("V", 1.0) for u in ("v", "volt", "volts")},
    "usd": ("USD", 1.0), "$": ("USD", 1.0),
}
NUMBER = r"\d+(?:\.\d+)?"
UNIT_ALT = "|".join(sorted((re.escape(u) for u in UNITS if u != "$"), key=len, reverse=True))
QUANTITY_RE = re.compile(rf"^\s*(?:\$\s*(?P<price>{NUMBER})|(?P<num>{NUMBER})\s*-?\s*(?P<unit>[A-Za-z]+))\s*$")


def to_canonical(number: str, unit_raw: str) -> tuple[float, str] | None:
    """Convert a number and its raw unit token; None for an unrecognised unit."""
    entry = UNITS.get(unit_raw.lower())
    if entry is None:
        return None
    canonical, factor = entry
    return round(float(number.replace(",", "")) * factor, 9), canonical


def normalize_quantity(text: str, canonical: str | None = None) -> tuple[float, str] | None:
    """`"6.6 ft"` -> `(2.01168, "m")`. None if the unit is unknown or not `canonical`."""
    match = QUANTITY_RE.match(text)
    if match is None:
        return None
    out = to_canonical(match["price"], "$") if match["price"] else to_canonical(match["num"], match["unit"])
    if out is None or (canonical is not None and out[1] != canonical):
        return None
    return out
