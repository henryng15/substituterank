"""Build the CT-07 attribute store from the processed US catalog (E05-REQ-19, INV-22).

Usage: python -m substituterank.constraints.attribute_store --config configs/data.yaml

Writes `<processed_dir>/attributes/<extractor_version>.parquet` and a CT-11 run folder.
`value` is JSON text so numbers, strings and booleans share one column.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

from substituterank.common.config import load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.constraints.product_rules import EXTRACTOR_VERSION, extract_product
from substituterank.constraints.schema import SCHEMA_PATH, load_registry
from substituterank.data_processing.preprocess import catalog_sha256

COLUMNS = ["product_locale", "product_id", "attribute", "value", "unit", "raw_text", "evidence_field",
           "evidence_span", "extractor", "extractor_version", "confidence", "schema_version"]


def build_store(products: pd.DataFrame, registry: dict) -> pd.DataFrame:
    rows = [row for product in products.to_dict("records") for row in extract_product(product, registry=registry)]
    store = pd.DataFrame(rows, columns=COLUMNS)
    store["value"] = [json.dumps(v) for v in store["value"]]
    return store


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--schema", default=str(SCHEMA_PATH))
    parser.add_argument("--out-dir", default=None)
    parser.add_argument("--experiments", default="experiments")
    args = parser.parse_args(argv)
    data_config = load_config(args.config)
    registry = load_registry(args.schema)
    processed = Path(data_config.get("processed_dir", "data/processed"))
    out_dir = Path(args.out_dir) if args.out_dir else processed / "attributes"
    seed = int(data_config.get("seed", 0))
    config = {"data": data_config, "schema": registry, "extractor_version": EXTRACTOR_VERSION}
    ctx = RunContext.start(
        experiments_root=Path(args.experiments), capability="constraints", name="attribute-store", seed=seed,
        config=config, config_file=args.config,
        command=[sys.executable, "-m", __spec__.name, *(argv if argv is not None else sys.argv[1:])],
        tracker="none", hardware=probe(),
    )
    ctx.record["evidence_label"] = "IMPLEMENTED_UNVERIFIED"  # until the owner reviews real rows
    products = pd.read_parquet(processed / "products.parquet")
    store = build_store(products, registry)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{EXTRACTOR_VERSION}.parquet"
    store.to_parquet(path, index=False)
    counts = {"n_rows": len(store), "n_products": len(products),
              "n_products_with_rows": int(store["product_id"].nunique())}
    ctx.record.update(catalog_sha256=catalog_sha256(products, data_config["serialization"]["version"]),
                      extractor_version=EXTRACTOR_VERSION, schema_version=registry["schema_version"],
                      store_path=str(path), **counts)
    ctx.log(json.dumps(counts))
    metrics = {**counts, "rows_per_attribute": dict(sorted(Counter(store["attribute"]).items()))}
    run_dir = ctx.finish(outcome="success", metrics=metrics)
    print(f"attribute store: {path}\nrun record: {run_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
