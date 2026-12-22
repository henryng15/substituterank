"""Owner-approved ESCI download with the CT-01 manifest (E01-REQ-23, E01-REQ-24).

Usage: python -m substituterank.data_processing.download --config configs/data.yaml \
           --approved-by "owner 2026-12-21"

Without --approved-by the command exits before opening any network connection (INV-24).
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pyarrow.parquet as pq

from substituterank.common.config import load_config

ESCI_FILES = [
    "shopping_queries_dataset_examples.parquet",
    "shopping_queries_dataset_products.parquet",
    "shopping_queries_dataset_sources.csv",
]
DEFAULT_SOURCE_URL = "https://github.com/amazon-science/esci-data"
LFS_BASE = "https://media.githubusercontent.com/media/amazon-science/esci-data/{rev}/shopping_queries_dataset/{name}"
RAW_BASE = "https://raw.githubusercontent.com/amazon-science/esci-data/{rev}/shopping_queries_dataset/{name}"

Transport = Callable[[str, Path], None]


def file_url(name: str, revision: str) -> str:
    base = RAW_BASE if name.endswith(".csv") else LFS_BASE
    return base.format(rev=revision, name=name)


def http_transport(url: str, dest: Path) -> None:
    """Stream to a temporary file, then rename, so a broken download never looks complete."""
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(url, timeout=60) as response, tmp.open("wb") as out:  # noqa: S310
        shutil.copyfileobj(response, out, length=1 << 20)
    tmp.replace(dest)


def count_rows(path: Path) -> int:
    if path.suffix == ".parquet":
        return pq.ParquetFile(path).metadata.num_rows
    with path.open("rb") as handle:
        return max(sum(1 for _ in handle) - 1, 0)


def write_manifest(raw_dir: Path, *, approved_by: str, source_url: str, source_revision: str,
                   license_id: str = "Apache-2.0") -> Path:
    from substituterank.data_processing.raw_loader import sha256_file

    files = []
    for name in ESCI_FILES:
        path = raw_dir / name
        files.append({"name": name, "sha256": sha256_file(path), "bytes": path.stat().st_size,
                      "rows": count_rows(path)})
    manifest = {
        "schema_version": 1, "dataset": "esci", "source_url": source_url,
        "source_revision": source_revision, "files": files, "license": license_id,
        "downloaded_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), "approved_by": approved_by,
    }
    target = raw_dir / "MANIFEST.json"
    target.write_text(json.dumps(manifest, indent=2) + "\n")
    return target


def main(argv: list[str] | None = None, transport: Transport = http_transport) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--approved-by", help="owner name and date, e.g. 'owner 2026-12-21'")
    args = parser.parse_args(argv)
    if not args.approved_by:
        print("error: owner approval required; rerun with --approved-by '<owner> <date>'", file=sys.stderr)
        raise SystemExit(2)
    config = load_config(args.config)
    esci = config.get("esci", {})
    revision = esci.get("source_revision", "main")
    raw_dir = Path(config.get("raw_dir", "data/raw"))
    raw_dir.mkdir(parents=True, exist_ok=True)
    for name in ESCI_FILES:
        print(f"downloading {name} @ {revision}", file=sys.stderr)
        transport(file_url(name, revision), raw_dir / name)
    manifest = write_manifest(raw_dir, approved_by=args.approved_by,
                              source_url=esci.get("source_url", DEFAULT_SOURCE_URL),
                              source_revision=revision, license_id=esci.get("license", "Apache-2.0"))
    print(f"manifest: {manifest}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
