"""Attribute schema registry v0 (E05-REQ-01 … E05-REQ-03).

The registry is the plain dict from `configs/attributes.yaml`. `feature:<term>` names
resolve to the `feature:*` boolean entry.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

SCHEMA_PATH = Path(__file__).resolve().parents[3] / "configs" / "attributes.yaml"
TYPES = {"number", "enum", "enum_set", "entity_list", "boolean"}
LIST_TYPES = {"enum_set", "entity_list"}
FEATURE_PREFIX = "feature:"


class SchemaError(ValueError):
    """An attribute is missing from, or incomplete in, the schema registry."""


def load_registry(path: str | Path | None = None) -> dict[str, Any]:
    """Load and check the registry; the default path is cached."""
    if path is None:
        return _default_registry()
    return _load(Path(path))


@lru_cache(maxsize=1)
def _default_registry() -> dict[str, Any]:
    return _load(SCHEMA_PATH)


def _load(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text()) or {}
    if not data.get("schema_version"):
        raise SchemaError(f"{path}: schema_version is missing")
    for name, spec in (data.get("attributes") or {}).items():
        if not isinstance(spec, dict) or spec.get("type") not in TYPES:
            raise SchemaError(f"attribute {name}: missing or invalid type")
        if spec["type"] == "number" and not spec.get("unit"):
            raise SchemaError(f"attribute {name}: a number needs a canonical unit")
    return data


def attribute_spec(registry: dict[str, Any], name: str) -> dict[str, Any]:
    """The registry entry for `name`; SchemaError if it is not registered."""
    attrs = registry["attributes"]
    key = FEATURE_PREFIX + "*" if name.startswith(FEATURE_PREFIX) and name != FEATURE_PREFIX else name
    if key not in attrs:
        raise SchemaError(f"attribute {name} is not in schema {registry['schema_version']}")
    return attrs[key]
