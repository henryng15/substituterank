"""Unit normalization to canonical units (E05-REQ-04 … E05-REQ-08). Storage is decimal GB."""

from __future__ import annotations

import re
from collections.abc import Iterator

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


# What a listing or query writes before a unit: "3/4", "4-1/2", "1,000", "1.5". Binary fractions with an odd
# numerator only, so a size list such as "12/16" or "38/40" is not read as a fraction.
FRACTION = r"(?:\d+[\s-])?(?:[13579]|[1-6][13579])/(?:2|4|8|16|32|64)(?!\d)"
AMOUNT = rf"(?:{FRACTION}|\d{{1,3}}(?:,\d{{3}})+(?:\.\d+)?|{NUMBER})"
AMOUNT_START = r"(?<![\w.])(?<!\d,)(?<!\d/)"  # never the tail of "8,27", "M8" or "38/40"
INCH_MARK = r"(?:\"|''|”|″)"
UNIT_OR_INCH_MARK = rf"(?:(?P<unit>{UNIT_ALT})\b|(?P<mark>{INCH_MARK}))"
_SEPARATOR = r"(?:\s*[×*/]\s*|\s+x\s*|x(?=\d))"  # "52 x 14", "8x10", "38/40"; not the "2x " of a count
_CHAIN_RE = re.compile(rf"{AMOUNT_START}(?P<chain>{AMOUNT}(?:{_SEPARATOR}{AMOUNT})*)\s*-?\s*{UNIT_OR_INCH_MARK}",
                       re.I | re.A)


# "5'X5'", "3.9' x 13.1'": feet marks count only in a pair of dimensions, since a lone "'" is mostly punctuation.
_FEET_PAIR_RE = re.compile(rf"{AMOUNT_START}(?P<a>{NUMBER})\s*['’]\s*[x×]\s*(?P<b>{NUMBER})\s*['’](?![\w'\"])", re.I | re.A)


def is_inch_mark(text: str, position: int) -> bool:
    """False for a mark that closes a quotation ('"iPhone 12"') or follows feet (`6' 2"`)."""
    before = text[:position]
    if re.search(r"\d\s*['’]\s*\d+(?:\.\d+)?\s*-?\s*$", before):
        return False
    if text[position] == "”":
        return before.rfind("“") <= before.rfind("”")
    last = before.rfind('"') if text[position] == '"' else -1
    opens = last >= 0 and (last == 0 or text[last - 1] in " ([{") and not text[last + 1].isspace()
    return not opens


def iter_quantities(text: str) -> Iterator[tuple[float, str, int, int]]:
    """(value, canonical unit, start, end) for every quantity written with a unit. Numbers sharing one unit
    are each returned; an "x" joins only lengths, since "4 x 1.5V" is a count of cells."""
    for match in _CHAIN_RE.finditer(text):
        if match["mark"] and not is_inch_mark(text, match.start("mark")):
            continue
        unit_raw = match["unit"] or "inch"
        numbers = re.findall(AMOUNT, match["chain"])
        if UNITS[unit_raw.lower()][0] != "m" and re.search(r"[x×*]", match["chain"], re.I):
            numbers = numbers[-1:]
        for number in numbers:
            value, unit = to_canonical(number, unit_raw)
            yield value, unit, match.start(), match.end()
    for match in _FEET_PAIR_RE.finditer(text):
        for number in (match["a"], match["b"]):
            value, unit = to_canonical(number, "ft")
            yield value, unit, match.start(), match.end()


def parse_amount(number: str) -> float:
    """`"4-1/2"` -> 4.5, `"1,000"` -> 1000.0."""
    head, slash, denominator = number.replace(",", "").partition("/")
    if not slash:
        return float(head)
    *whole, numerator = re.split(r"[\s-]+", head.strip())
    return sum(map(float, whole)) + float(numerator) / float(denominator)


def to_canonical(number: str, unit_raw: str) -> tuple[float, str] | None:
    """Convert a number and its raw unit token; None for an unrecognised unit."""
    entry = UNITS.get(unit_raw.lower())
    if entry is None:
        return None
    canonical, factor = entry
    return round(parse_amount(number) * factor, 9), canonical


def normalize_quantity(text: str, canonical: str | None = None) -> tuple[float, str] | None:
    """`"6.6 ft"` -> `(2.01168, "m")`. None if the unit is unknown or not `canonical`."""
    match = QUANTITY_RE.match(text)
    if match is None:
        return None
    out = to_canonical(match["price"], "$") if match["price"] else to_canonical(match["num"], match["unit"])
    if out is None or (canonical is not None and out[1] != canonical):
        return None
    return out
