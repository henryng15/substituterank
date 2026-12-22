"""Reproducibility gate (E01-REQ-71, E01-REQ-72).

Usage: python -m substituterank.data_processing.reproduce --config configs/data.yaml --workdir /tmp/sr-rebuild

Rebuilds processed tables and splits from raw files into `workdir`, then compares
`catalog_sha256` and `split_manifest_sha256` with the stored ones under `processed_dir`.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from substituterank.common.config import load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.data_processing import preprocess, split
from substituterank.data_processing.download import DEFAULT_SOURCE_URL
from substituterank.data_processing.raw_loader import load_raw, manifest_sha256


def rebuild(config: dict, workdir: Path) -> dict[str, str]:
    cfg = {**config, "processed_dir": str(workdir / "processed")}
    cfg.pop("splits_dir", None)
    result = preprocess.build(load_raw(Path(cfg.get("raw_dir", "data/raw")), locale=cfg.get("locale", "us")),
                              preprocess.validate_config(dict(cfg)))
    preprocess.write_outputs(result, Path(cfg["processed_dir"]))
    manifest = split.run(cfg)
    return {"catalog_sha256": result["report"]["catalog_sha256"],
            "split_manifest_sha256": manifest["split_manifest_sha256"]}


def stored_hashes(config: dict) -> dict[str, str]:
    processed = Path(config.get("processed_dir", "data/processed"))
    splits_dir = Path(config.get("splits_dir", processed / "splits"))
    return {"catalog_sha256": json.loads((processed / "data_quality.json").read_text())["catalog_sha256"],
            "split_manifest_sha256": split.read_split_manifest(splits_dir / "MANIFEST.json")["split_manifest_sha256"]}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True)
    parser.add_argument("--workdir", required=True)
    parser.add_argument("--experiments", default="experiments")
    args = parser.parse_args(argv)
    config = load_config(args.config)
    raw_dir = Path(config.get("raw_dir", "data/raw"))
    real = json.loads((raw_dir / "MANIFEST.json").read_text()).get("source_url") == DEFAULT_SOURCE_URL
    ctx = RunContext.start(
        experiments_root=Path(args.experiments), capability="data", name="reproducibility-gate",
        seed=int(config["seed"]), config=config, config_file=args.config,
        command=[sys.executable, "-m", __spec__.name, *(argv if argv is not None else sys.argv[1:])],
        hardware=probe(), raw_manifest_sha256=manifest_sha256(raw_dir),
    )
    stored = stored_hashes(config)
    rebuilt = rebuild(config, Path(args.workdir))
    match = stored == rebuilt
    ctx.record.update(stored=stored, rebuilt=rebuilt, hashes_match=match,
                      split_manifest_sha256=rebuilt["split_manifest_sha256"],
                      catalog_sha256=rebuilt["catalog_sha256"],
                      evidence_label="MEASURED" if (real and match) else "IMPLEMENTED_UNVERIFIED")
    for key in stored:
        ctx.log(f"{key}: stored {stored[key]} rebuilt {rebuilt[key]}")
    run_dir = ctx.finish(outcome="success" if match else "failed", metrics={"hashes_match": match, **rebuilt})
    print(json.dumps({"hashes_match": match, **rebuilt}, indent=2))
    print(f"run record: {run_dir}")
    return 0 if match else 1


if __name__ == "__main__":
    raise SystemExit(main())
