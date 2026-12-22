"""Raw ESCI → processed US tables (E01-REQ-36 … E01-REQ-57).

Usage: python -m substituterank.data_processing.preprocess --config configs/data.yaml

Writes to `processed_dir`: examples.parquet (CT-02), products.parquet (CT-03),
candidate_groups.parquet, products_serialized_<version>.parquet (CT-05). Every contract is
checked before anything is written.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pandas as pd

from substituterank.common.config import load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.common.seeding import seed_everything
from substituterank.data_processing.data_contract import (
    TEXT_COLUMNS,
    DataContractError,
    check_processed,
    check_signal,
)
from substituterank.data_processing.download import DEFAULT_SOURCE_URL
from substituterank.data_processing.raw_loader import load_raw, manifest_sha256
from substituterank.data_processing.serialize import _spec, serialize_product
from substituterank.data_processing.text_normalize import normalize_text

CONFLICT_RULES = ("drop", "majority")
LABELS = ["E", "S", "C", "I"]
KEY = ["product_locale", "product_id"]


class ConfigError(ValueError):
    """A config value is missing or invalid."""


def validate_config(config: dict[str, Any]) -> dict[str, Any]:
    rule = config.get("conflict_rule")
    if rule not in CONFLICT_RULES:
        raise ConfigError(f"conflict_rule must be one of {', '.join(CONFLICT_RULES)}; got {rule!r}")
    serialization = config.setdefault("serialization", {})
    _spec(serialization.setdefault("version", "v1"))  # raises on an unknown version
    return config


def resolve_conflicts(examples: pd.DataFrame, rule: str) -> tuple[pd.DataFrame, int]:
    """One row per (query_id, product key). `majority` keeps the majority label; a tie drops the pair."""
    pair = ["query_id", *KEY]
    n_labels = examples.groupby(pair)["esci_label"].transform("nunique")
    conflicted = examples[n_labels > 1]
    n_conflicts = int(conflicted[pair].drop_duplicates().shape[0])
    clean = examples[n_labels == 1].drop_duplicates(subset=pair, keep="first")
    if rule == "majority" and n_conflicts:
        counts = conflicted.groupby([*pair, "esci_label"]).size().rename("n").reset_index()
        top = counts.groupby(pair)["n"].transform("max")
        winners = counts[counts["n"] == top]
        winners = winners[winners.groupby(pair)["esci_label"].transform("size") == 1]
        kept = conflicted.merge(winners[[*pair, "esci_label"]], on=[*pair, "esci_label"])
        kept = kept.sort_values("example_id").drop_duplicates(subset=pair, keep="first")
        clean = pd.concat([clean, kept], ignore_index=True)
    return clean.sort_values(["query_id", "example_id"]).reset_index(drop=True), n_conflicts


def normalize_products(products: pd.DataFrame,
                       normalizer: Callable[[str | None], str | None] = normalize_text) -> pd.DataFrame:
    out = products.copy()
    for column in TEXT_COLUMNS:
        out[column] = [normalizer(None if pd.isna(v) else v) for v in products[column]]
    return out


def catalog_sha256(products: pd.DataFrame, serialization_version: str) -> str:
    keys = sorted(zip(products["product_locale"], products["product_id"]))
    payload = "\n".join(f"{loc}\t{pid}" for loc, pid in keys) + f"\n{serialization_version}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def label_counts(frame: pd.DataFrame) -> dict[str, int]:
    tally = frame["esci_label"].value_counts()
    return {label: int(tally.get(label, 0)) for label in LABELS}


def build(frames: dict[str, pd.DataFrame], config: dict[str, Any],
          normalizer: Callable[[str | None], str | None] = normalize_text) -> dict[str, Any]:
    """Pure transformation: raw frames → processed tables and the data-quality report."""
    config = validate_config(config)
    locale = config.get("locale", "us")
    examples = frames["examples"]
    examples = examples[examples["product_locale"] == locale]
    n_before = len(examples)
    examples = examples.drop_duplicates()
    n_duplicates = n_before - len(examples)
    examples, n_conflicts = resolve_conflicts(examples, config["conflict_rule"])
    sources = frames["sources"].drop_duplicates("query_id")
    examples = examples.merge(sources[["query_id", "source"]], on="query_id", how="left")

    raw_products = frames["products"]
    raw_products = raw_products[raw_products["product_locale"] == locale].drop_duplicates(KEY)
    raw_products = raw_products.reset_index(drop=True)
    products = normalize_products(raw_products, normalizer)

    check_processed(examples, products)
    check_signal(raw_products, products)
    if examples["source"].isna().any():
        missing = sorted(examples.loc[examples["source"].isna(), "query_id"].unique())[:20]
        raise DataContractError(f"queries without a source value: {missing}")

    version = config["serialization"]["version"]
    serialized = pd.DataFrame({
        "product_locale": products["product_locale"],
        "product_id": products["product_id"],
        "text": [serialize_product(row, version=version).text
                 for row in products[TEXT_COLUMNS].to_dict("records")],
        "serialization_version": version,
    })
    groups = (examples.groupby("query_id")[["product_locale", "product_id", "esci_label"]]
              .apply(lambda g: g.to_dict("records")).rename("candidates").reset_index())

    missing = {c.removeprefix("product_"): int(products[c].isna().sum() + (products[c] == "").sum())
               for c in TEXT_COLUMNS}
    report = {
        "rows_us_raw": n_before,
        "duplicates_removed": n_duplicates,
        "conflicting_pairs": n_conflicts,
        "conflict_rule": config["conflict_rule"],
        "rows_processed": len(examples),
        "missing_values": {**missing, "esci_label": int(examples["esci_label"].isna().sum())},
        "labels": {
            "large": label_counts(examples[examples["large_version"].astype(int) == 1]),
            "reduced": label_counts(examples[examples["small_version"].astype(int) == 1]),
        },
        "n_queries": int(examples["query_id"].nunique()),
        "n_products": len(products),
        "catalog_sha256": catalog_sha256(products, version),
        "serialization_version": version,
    }
    return {"examples": examples, "products": products, "groups": groups,
            "serialized": serialized, "report": report}


def write_outputs(result: dict[str, Any], processed_dir: Path) -> None:
    processed_dir.mkdir(parents=True, exist_ok=True)
    version = result["report"]["serialization_version"]
    result["examples"].to_parquet(processed_dir / "examples.parquet", index=False)
    result["products"].to_parquet(processed_dir / "products.parquet", index=False)
    result["groups"].to_parquet(processed_dir / "candidate_groups.parquet", index=False)
    result["serialized"].to_parquet(processed_dir / f"products_serialized_{version}.parquet", index=False)
    (processed_dir / "data_quality.json").write_text(json.dumps(result["report"], indent=2) + "\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--experiments", default="experiments")
    parser.add_argument("--tracker", default=None)
    args = parser.parse_args(argv)
    config = validate_config(load_config(args.config))
    seed = int(config["seed"])
    seed_everything(seed)
    raw_dir = Path(config.get("raw_dir", "data/raw"))
    manifest = json.loads((raw_dir / "MANIFEST.json").read_text())
    real = manifest.get("source_url") == DEFAULT_SOURCE_URL and manifest.get("dataset") == "esci"
    ctx = RunContext.start(
        experiments_root=Path(args.experiments), capability="data", name="preprocess", seed=seed,
        config=config, config_file=args.config,
        command=[sys.executable, "-m", __spec__.name, *(argv if argv is not None else sys.argv[1:])],
        tracker=args.tracker or config.get("tracker", "none"), hardware=probe(),
        raw_manifest_sha256=manifest_sha256(raw_dir),
    )
    ctx.record["evidence_label"] = "MEASURED" if real else "IMPLEMENTED_UNVERIFIED"
    try:
        result = build(load_raw(raw_dir, locale=config.get("locale", "us")), config)
    except DataContractError as exc:
        ctx.log(f"data contract failed: {exc}")
        ctx.finish(outcome="failed", metrics={"error": str(exc)})
        print(f"data contract failed: {exc}", file=sys.stderr)
        return 1
    write_outputs(result, Path(config.get("processed_dir", "data/processed")))
    report = result["report"]
    ctx.record.update(n_products=report["n_products"], catalog_sha256=report["catalog_sha256"],
                      serialization_version=report["serialization_version"])
    ctx.log(json.dumps({k: report[k] for k in ("rows_processed", "duplicates_removed", "conflicting_pairs")}))
    run_dir = ctx.finish(outcome="success", metrics=report)
    print(f"run record: {run_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
