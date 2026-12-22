"""Story 3.4 fixtures: the hand-made F-CON query, its CT-07 rows and an experiment C workspace on esci_tiny."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import yaml

from substituterank.constraints.attribute_store import build_store
from substituterank.constraints.schema import SCHEMA_PATH, load_registry
from tests.expb_fixture import make_expb_workspace

# F-CON (story 3.4 Verification): q2 asks for power_w >= 100 (hard); positive p8 scores 0.80; margin 0.10.
F_CON_QUERY = "usb-c cable at least 100w"
F_CON_SCORES = {"p8": 0.80, "p9": 0.74, "p11": 0.66, "p10": 0.62, "p12": 0.61, "p7": 0.55}
F_CON_CANDIDATES = sorted(F_CON_SCORES.items(), key=lambda kv: -kv[1])
F_CON_JUDGED = {"p8": "E", "p10": "I", "p11": "E", "p12": "C"}
# p10 has no power_w row, so its state is Unknown; p7, p9 and p11 are Violated; p8 and p12 are Satisfied.
F_CON_ROWS = {pid: [{"attribute": "power_w", "value": w, "unit": "W"}] for pid, w in
              {"p7": 65.0, "p8": 100.0, "p9": 60.0, "p11": 65.0, "p12": 100.0}.items()}
EMPTY_QUERY = "phone case"  # CT-06 parse_status `empty`: no constraint, so no state
EMPTY_CANDIDATES = [("p20", 0.5)]
EMPTY_JUDGED = {"p20": "I"}


def make_expc_workspace(root: Path, previous_run: Path | None = None, **negatives) -> tuple[Path, Path]:
    """(b2.yaml, expc.yaml) on the esci_tiny workspace with a CT-07 store of its products; expc differs from
    b2 only in `negatives` and the output names. `previous_run` is experiment A's training run (round 1);
    set it once A has trained."""
    a_path, _ = make_expb_workspace(root)
    cfg = yaml.safe_load(a_path.read_text())
    processed = Path(yaml.safe_load(Path(cfg["data_config"]).read_text())["processed_dir"])
    store = root / "attributes" / "rules-v0.parquet"
    store.parent.mkdir(parents=True, exist_ok=True)
    build_store(pd.read_parquet(processed / "products.parquet"), load_registry()).to_parquet(store, index=False)
    cfg["dense"].update(index_id="b3-expc-r1-flatip", artifact_id="bi_encoder-b3-expc-r1")
    cfg["negatives"] = {"source": "dense", "previous_run": str(previous_run) if previous_run else None,
                        "round": 1, "max_rounds": 3, "top_k": 7, "per_query": 3, "margin_grid": [0.05, 0.1, 0.2],
                        "unjudged_below_margin": "keep", "dir": str(root / "negatives" / "expc-dense-r1"),
                        "parity_with": str(a_path),
                        "constraints": {"attribute_store": str(store), "schema": str(SCHEMA_PATH)}, **negatives}
    c_path = root / "expc.yaml"
    c_path.write_text(yaml.safe_dump(cfg))
    return a_path, c_path


def fake_run(root: Path, name: str, **record) -> Path:
    """A run folder holding only a run.json."""
    run = root / name
    run.mkdir(parents=True, exist_ok=True)
    (run / "run.json").write_text(json.dumps({"run_id": name, **record}))
    return run
