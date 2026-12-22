"""CT-09 model and CT-10 index manifests, the AD-9 compatibility check and the shared ID map."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np

SCHEMA_VERSION = 1
KNOWN_SCHEMA_VERSIONS = {1}
MANIFEST_FILE = "MANIFEST.json"
ID_MAP_FILE = "id_map.tsv"
# CT-10 compatibility rule (AD-9): a vector index is refused when one of these differs.
COMPAT_FIELDS = ("model_artifact_id", "model_revision", "embedding_dim", "normalization", "distance", "serialization_version",
                 "catalog_sha256")
DISTANCE_FOR = {"cosine": "inner_product", "dot": "inner_product"}


class ManifestError(ValueError):
    """A manifest is missing or has an unknown schema version."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def dir_size(directory: Path) -> int:
    return sum(p.stat().st_size for p in Path(directory).rglob("*") if p.is_file())


def write_manifest(directory: Path, manifest: dict[str, Any]) -> Path:
    path = Path(directory) / MANIFEST_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"schema_version": SCHEMA_VERSION, **manifest}, indent=2, sort_keys=True) + "\n")
    return path


def read_manifest(location: Path) -> dict[str, Any]:
    """Read `MANIFEST.json` (a folder or the file); stop on an unknown `schema_version` (E02-REQ-73)."""
    path = Path(location)
    path = path / MANIFEST_FILE if path.is_dir() else path
    if not path.is_file():
        raise ManifestError(f"no manifest at {path}")
    manifest = json.loads(path.read_text())
    version = manifest.get("schema_version")
    if version not in KNOWN_SCHEMA_VERSIONS:
        raise ManifestError(f"{path}: unknown schema_version {version} (known: {sorted(KNOWN_SCHEMA_VERSIONS)})")
    return manifest


def compat_mismatch(model: dict[str, Any], index: dict[str, Any], catalog_sha256: str) -> str | None:
    """First CT-10 compatibility field where the index differs from the encoder or catalog, else None."""
    expected = {
        "model_artifact_id": model["artifact_id"],  # a fine-tuned encoder shares the base revision (B2 vs B1)
        "model_revision": model["base_checkpoint"]["revision"],
        "embedding_dim": model["embedding_dim"],
        "normalization": model["normalization"],
        "distance": DISTANCE_FOR.get(model["similarity"]),
        "serialization_version": model["serialization_version"],
        "catalog_sha256": catalog_sha256,
    }
    for name in COMPAT_FIELDS:
        if index.get(name) != expected[name]:
            return name
    return None


def write_id_map(directory: Path, keys: list[tuple[str, str]]) -> dict[str, str]:
    """Row position -> (product_locale, product_id); returns the CT-10 id-map fields."""
    path = Path(directory) / ID_MAP_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{loc}\t{pid}\n" for loc, pid in keys))
    return {"id_map_file": ID_MAP_FILE, "id_map_sha256": sha256_file(path)}


def read_id_map(directory: Path, manifest: dict[str, Any]) -> list[tuple[str, str]]:
    path = Path(directory) / manifest["id_map_file"]
    if sha256_file(path) != manifest["id_map_sha256"]:
        raise ManifestError(f"{path}: id map hash differs from the manifest")
    return [tuple(line.split("\t")) for line in path.read_text().splitlines()]  # type: ignore[misc]


def top_k_rows(scores: np.ndarray, k: int) -> np.ndarray:
    """Rows of the k best scores; ties by row ascending, which is key order (AD-19)."""
    k = min(k, len(scores))
    if k <= 0:
        return np.empty(0, dtype=np.int64)
    if k < len(scores):
        kth = np.partition(scores, len(scores) - k)[len(scores) - k]
        pool = np.flatnonzero(scores >= kth)
    else:
        pool = np.arange(len(scores))
    order = np.lexsort((pool, -scores[pool]))
    return pool[order][:k]
