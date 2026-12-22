"""CT-05 product text serialization (E01-REQ-48 … E01-REQ-53, AD-14).

Every trainer, the indexer and the online pipeline call `serialize_product`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

SERIALIZATION_VERSIONS = {
    "v1": {
        # field name -> (marker, CT-03 column)
        "order": ["title", "brand", "color", "features", "description"],
        "columns": {
            "title": ("[TITLE]", "product_title"),
            "brand": ("[BRAND]", "product_brand"),
            "color": ("[COLOR]", "product_color"),
            "features": ("[FEATURES]", "product_bullet_point"),
            "description": ("[DESCRIPTION]", "product_description"),
        },
        # cut first -> cut last
        "truncation_priority": ["description", "color", "brand", "features", "title"],
    }
}
DEFAULT_VERSION = "v1"


class SerializationError(ValueError):
    """Unknown serialization version or field."""


@dataclass(frozen=True)
class SerializedText:
    text: str
    serialization_version: str


def whitespace_tokens(text: str) -> int:
    return len(text.split())


def _spec(version: str) -> dict[str, Any]:
    if version not in SERIALIZATION_VERSIONS:
        raise SerializationError(
            f"unknown serialization_version {version!r}; defined: {sorted(SERIALIZATION_VERSIONS)}"
        )
    return SERIALIZATION_VERSIONS[version]


def _truncate(lines: dict[str, str], spec: dict[str, Any], max_tokens: int,
              count: Callable[[str], int]) -> dict[str, str]:
    """Drop or shorten fields in truncation-priority order until the text fits."""
    lines = dict(lines)
    total = lambda: count("\n".join(lines.values()))  # noqa: E731
    for name in spec["truncation_priority"]:
        if total() <= max_tokens:
            break
        if name not in lines:
            continue
        marker = spec["columns"][name][0]
        words = lines[name].split()[1:]
        while words and total() > max_tokens:
            words.pop()
            lines[name] = " ".join([marker, *words])
        if not words:
            del lines[name]
    return lines


def serialize_product(product: Mapping[str, Any], *, version: str = DEFAULT_VERSION,
                      fields: Sequence[str] | None = None, max_tokens: int | None = None,
                      count_tokens: Callable[[str], int] = whitespace_tokens) -> SerializedText:
    spec = _spec(version)
    wanted = list(fields) if fields is not None else spec["order"]
    unknown = [f for f in wanted if f not in spec["columns"]]
    if unknown:
        raise SerializationError(f"unknown serialization field(s) {unknown} for {version}")
    lines: dict[str, str] = {}
    for name in spec["order"]:
        if name not in wanted:
            continue
        marker, column = spec["columns"][name]
        value = product.get(column)
        if value is None or (isinstance(value, float) and value != value):  # None or NaN
            continue
        value = str(value).strip()
        if value:
            lines[name] = f"{marker} {value}"
    if max_tokens is not None:
        lines = _truncate(lines, spec, max_tokens, count_tokens)
    return SerializedText("\n".join(lines.values()), version)
