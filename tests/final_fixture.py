"""E02 story 4 fixture `final_tiny`: hand-made inputs, never results (D-002).

`opening_workspace` builds the esci_tiny workspace of story 2.2 (B0 BM25, B1 tiny dense; `test_official` = queries 5
and 6, `test_unseen_product` = query 5), stub CT-09 folders for B4 (teacher) and B8 (student, teacher, calibrator),
a tiny random-init B-A0 cross-encoder, a one-item CT-16 challenge freeze and a final config for B0, B1, B4, B8, B-A0.
B4 and B8 serve through a real `SearchPipeline` over the B0 / B1 indexes with `Stub` scorers (`stub_runners`).

`tables_workspace` writes a hand-made opening run (CT-12 files per system and protocol, reports from
`final_tables.system_reports`), one validation ablation report, one validation sensitivity run per parameter except
RRF k, a calibration temperature run and the final config that names them. Every expected value in the tests is
computed by hand from the constants below.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

import yaml

from substituterank.common.config import config_sha256
from substituterank.common.run_record import RunContext
from substituterank.evaluation import final_tables as ft
from substituterank.evaluation.final_eval import PipelineRunner
from substituterank.inference.pipeline import SearchPipeline
from substituterank.retrieval.manifests import write_manifest
from tests.ba0_fixture import tiny_cross_encoder
from tests.s1_fixture import make_workspace

SYSTEMS = ["B0", "B1", "B4", "B8", "B-A0"]
TEMPERATURE = 2.0
HW = {"cpu_model": "Fixture CPU", "gpu": None, "logical_cpus": 4, "os": "Linux", "ram_gb": 8.0}


class Stub:
    """`TeacherScorer` stand-in: score and ESCI logits fixed per product (the trailing digits of its ID)."""

    gain_weights = [1.0, 0.1, 0.01, 0.0]

    def __init__(self, artifact_id: str, flip: bool = False):
        self.artifact_id, self.flip = artifact_id, flip

    def __call__(self, _query: str, keys: list) -> dict:
        return {k: (-1 if self.flip else 1) * int(k[1][1:]) / 10 for k in keys}

    def esci_logits(self, _query: str, keys: list) -> dict:
        return {k: [int(k[1][1:]) / 4, 0.5, 0.0, 1.0] for k in keys}


def _stub_dir(path: Path, artifact_id: str, role: str, **extra: Any) -> Path:
    write_manifest(path, {"artifact_id": artifact_id, "role": role, **extra})
    return path


def write_challenge(root: Path) -> Path:
    """One CT-16 item over two catalog products; P003 violates the 100 W constraint, P001 satisfies it."""
    root.mkdir(parents=True, exist_ok=True)
    gold = lambda state: [{"attribute": "power_w", "operator": ">=", "state": state,  # noqa: E731
                           "constraint_type": "numeric"}]
    item = {"item_id": "ch-1", "query": "100w usb-c cable", "constraint_type": "numeric",
            "candidates": [{"product_id": "P001", "gold_states": gold("satisfied")},
                           {"product_id": "P002", "gold_states": gold("violated")}]}
    (root / "items.jsonl").write_text(json.dumps(item, sort_keys=True) + "\n")
    sha = hashlib.sha256((root / "items.jsonl").read_bytes()).hexdigest()
    path = root / "FREEZE.json"
    path.write_text(json.dumps({"version": "fx1", "items_file": "items.jsonl", "sha256": sha, "n_items": 1}))
    return path


def opening_workspace(root: Path) -> dict[str, Any]:
    """Build once per module; tests pass their own ledger and experiments folder to `final_config`."""
    rcfg = make_workspace(root / "ws")
    base = yaml.safe_load(rcfg.read_text())
    models = root / "models"
    teacher = _stub_dir(models / "fx-teacher", "fx-teacher", "teacher")
    student = _stub_dir(models / "fx-student", "fx-student", "student_ce")
    calibrator = _stub_dir(models / "fx-calibrator", "fx-calibrator", "calibrator", temperature=TEMPERATURE,
                           calibrates="fx-student")
    configs = {"B0": rcfg, "B1": rcfg}
    for sid, rerank in (("B4", {"teacher_dir": str(teacher)}),
                        ("B8", {"teacher_dir": str(teacher), "student_dir": str(student),
                                "cascade": {"signal": "entropy", "threshold": 1.0, "calibrator_dir": str(calibrator)}})):
        configs[sid] = root / f"{sid.lower()}.yaml"
        configs[sid].write_text(yaml.safe_dump({**base, "rerank": {"rerank_k": 20, "batch_size": 4, "device": "cpu",
                                                                   **rerank}}))
    ba0 = yaml.safe_load((Path(__file__).parents[1] / "configs" / "b_a0.yaml").read_text())
    ba0.update(data_config=base["data_config"], evaluation_config=base["evaluation_config"], models_dir=str(models),
               tracker="none")
    ba0["model"]["max_seq_len"] = 64
    ba0["train"]["eval_batch_size"] = 4
    ba0["compute"]["device"] = "cpu"
    art = tiny_cross_encoder(models / ba0["model"]["artifact_id"])
    write_manifest(art, {"artifact_id": ba0["model"]["artifact_id"], "role": "baseline_ce",
                         "serialization_version": "v1-title", "max_seq_len": 64})
    configs["B-A0"] = root / "b_a0.yaml"
    configs["B-A0"].write_text(yaml.safe_dump(ba0))
    return {"root": root, "retrieval": rcfg, "configs": configs, "base": base, "challenge": write_challenge(root / "ch"),
            "student_manifest": student / "MANIFEST.json"}


def final_config(ws: dict[str, Any], tmp: Path, **changes: Any) -> Path:
    """The final config with this test's ledger (and experiments folder `tmp/experiments`)."""
    ev = yaml.safe_load(Path(ws["base"]["evaluation_config"]).read_text())
    ev.update(frozen_ledger=str(tmp / "frozen-openings.jsonl"))
    (tmp / "evaluation.yaml").write_text(yaml.safe_dump(ev))
    cfg = {"seed": 13, "data_config": ws["base"]["data_config"], "evaluation_config": str(tmp / "evaluation.yaml"),
           "challenge_freeze": str(ws["challenge"]), "top_k": 10,
           "systems": [{"system_id": s, "config": str(ws["configs"][s]), "request": s} for s in SYSTEMS], **changes}
    path = tmp / "final.yaml"
    path.write_text(yaml.safe_dump(cfg, allow_unicode=True))
    return path


def stub_runners(ws: dict[str, Any]) -> dict[str, PipelineRunner]:
    """B4 and B8 through a real `SearchPipeline` over the built B0 / B1 indexes, with stub scorers."""
    p = SearchPipeline.from_config(ws["retrieval"])
    teacher, student = Stub("fx-teacher"), Stub("fx-student", flip=True)
    cascade = {"signal": "entropy", "threshold": 1.0, "temperature": TEMPERATURE, "calibrator_id": "fx-calibrator",
               "teacher_deadline_ms": None}
    return {"B4": PipelineRunner(SearchPipeline(bm25=p.bm25, dense=p.dense, encoder=p.encoder, teacher=teacher), "B4"),
            "B8": PipelineRunner(SearchPipeline(bm25=p.bm25, dense=p.dense, encoder=p.encoder, teacher=teacher,
                                                student=student, cascade=cascade), "B8")}


# --- tables_workspace: a hand-made opening and its validation inputs -----------------------------------------

# Per-query nDCG@10 on test_official P-A (queries 5, 6); B8 − B0 = mean(0.40, 0.35) = 0.375.
PA = {"B0": {"5": 0.50, "6": 0.40}, "B1": {"5": 0.60, "6": 0.45}, "B4": {"5": 0.80, "6": 0.70},
      "B8": {"5": 0.90, "6": 0.75}, "B-A0": {"5": 0.80, "6": 0.82}}   # B-A0 mean 0.8100
PB = {"B0": {"5": 0.30, "6": 0.20}, "B1": {"5": 0.35, "6": 0.30}, "B4": {"5": 0.55, "6": 0.45},
      "B8": {"5": 0.60, "6": 0.50}}
PE = {"B0": {"5": 0.45}, "B1": {"5": 0.50}, "B4": {"5": 0.70}, "B8": {"5": 0.85}}
SUITABLE = {"5": (0.2, 0.1, 0.5), "6": (0.1, 0.2, 1.0)}   # B8: suitable@10, substitute P@10, R@10 per query
SOURCES = {"5": "negations", "6": "behavioral"}
# P-C pairs (query, product, gold) and ESCI probabilities per system.
PC_GOLD = [("5", "P006", "E"), ("5", "P007", "I"), ("6", "P003", "E"), ("6", "P001", "C")]
PC_PROBS = {"B4": [[0.7, 0.1, 0.1, 0.1], [0.2, 0.1, 0.1, 0.6], [0.4, 0.3, 0.2, 0.1], [0.5, 0.1, 0.3, 0.1]],
            "B8": [[0.9, 0.05, 0.03, 0.02], [0.1, 0.1, 0.1, 0.7], [0.6, 0.2, 0.1, 0.1], [0.3, 0.2, 0.4, 0.1]]}
LADDER_STEPS = [("B1→B2", ["B2", "B1"]), ("B2→B3", ["B3", "B2"]), ("B3→B4", ["B4", "B3"]), ("B4→B5", ["B5", "B4"]),
                ("B5→B6", ["B6", "B5"]), ("B6→B7", ["B7", "B6"]), ("B7→B8", ["B8", "B7"]), ("A/B/C", ["C", "A"]),
                ("single vs multi-task", ["B5", "B4"]), ("title-only vs full text", ["full", "title"])]
SENSITIVITY_RUNS = ["lambda1", "lambda2", "alpha", "T", "cascade_threshold", "rerank_k"]   # no RRF k run


def _metrics(v: float, sub: tuple[float | None, float, float] = (None, 0.0, 0.0)) -> dict[str, Any]:
    su, sp, sr = sub
    return {"ndcg@10": v, "ndcg@20": v, "map": v, "recall@10": v, "recall@50": v, "recall@100": v, "mrr": v,
            "substitute_precision@10": sp, "substitute_recall@10": sr, "suitable@10": su}


def _run(experiments: Path, name: str, *, config: dict, record: dict, metrics: dict) -> Path:
    ctx = RunContext.start(experiments_root=experiments, capability="eval", name=name, seed=13, config=config,
                           config_file=None, hardware=HW, command=["python", "-m", "fixture", name])
    ctx.record.update(record)
    return ctx.finish(outcome="success", metrics=metrics)


def freeze_record(path: Path, *, ba0_deferred: bool = False) -> Path:
    systems = [{"system_id": s, "config_sha256": "f" * 64, "model_artifact_ids": [f"fx-{s.lower()}"],
                "index_ids": ["fx-bm25"]} for s in SYSTEMS if s != "B-A0"]
    systems.append({"system_id": "B-A0", "evidence_label": "DEFERRED",
                    "deferred": {"reason": "no GPU budget for the MiniLM fine-tune"}} if ba0_deferred else
                   {"system_id": "B-A0", "config_sha256": "f" * 64, "model_artifact_ids": ["fx-b-a0"], "index_ids": []})
    body = {"schema_version": 1, "systems": systems, "split_manifest_sha256": "5" * 64,
            "challenge_freeze_sha256": "a" * 64}
    path.write_text(json.dumps({**body, "config_sha256": config_sha256(body)}))
    return path


def opening_files(run_dir: Path) -> dict[str, dict[str, dict[str, Any]]]:
    """CT-12 lines per protocol and system, written under the opening's per_query folder."""
    def line(q: str, sid: str, protocol: str, metrics: dict, ranked: list | None = None) -> dict:
        return {"query_id": q, "system_id": sid, "protocol": protocol, "ranked": ranked or [], "degraded": [],
                "metrics": metrics, "source_bucket": SOURCES[q], "category": "cable"}

    spec = {"P-A": {s: [line(q, s, "P-A", _metrics(v)) for q, v in PA[s].items()] for s in PA},
            "P-B": {s: [line(q, s, "P-B", _metrics(v, SUITABLE[q] if s == "B8" else (None, 0.0, 0.0)))
                        for q, v in PB[s].items()] for s in PB},
            "P-E": {s: [line(q, s, "P-E", _metrics(v)) for q, v in PE[s].items()] for s in PE},
            "P-C": {s: [line(q, s, "P-C", {}, [{"product_id": p, "esci_label": g, "esci_probs": probs,
                                                "predicted": "ESCI"[probs.index(max(probs))]}
                                               for (qq, p, g), probs in zip(PC_GOLD, PC_PROBS[s]) if qq == q])
                        for q in ("5", "6")] for s in PC_PROBS}}
    files: dict[str, dict[str, dict[str, Any]]] = {}
    for protocol, by_system in spec.items():
        for sid, lines in by_system.items():
            path = run_dir / "per_query" / sid / f"{protocol}-{ft.SPLIT[protocol]}.jsonl"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("".join(json.dumps(x, sort_keys=True) + "\n" for x in lines))
            files.setdefault(protocol, {})[sid] = {"path": str(path), "lines": lines}
    return files


def tables_workspace(root: Path, *, ba0_deferred: bool = False, lambda1_split: str = "validation",
                     tolerance: float | None = 0.03) -> dict[str, Any]:
    exp = root / "experiments"
    eval_cfg = {**yaml.safe_load((Path(__file__).parents[1] / "configs" / "evaluation.yaml").read_text()),
                "n_resamples": 200}
    (root / "evaluation.yaml").write_text(yaml.safe_dump(eval_cfg))
    freeze = freeze_record(root / "freeze.json", ba0_deferred=ba0_deferred)
    frozen = {s["system_id"]: s for s in json.loads(freeze.read_text())["systems"]}
    ctx = RunContext.start(experiments_root=exp, capability="eval", name="final-opening", seed=13,
                           config={"freeze": "fixture"}, config_file=str(freeze), hardware=HW,
                           command=["python", "-m", "substituterank.evaluation.final_eval", "open"])
    files = opening_files(ctx.run_dir)
    if ba0_deferred:
        files["P-A"].pop("B-A0")
    context = {"run_id": ctx.record["run_id"], "split_manifest_sha256": "5" * 64, "seeds": [13], "hardware": HW,
               "systems": frozen, "command_and_config": {"command": ctx.record["command"], "config_sha256": "f" * 64},
               "n_queries": {"test_official": 2, "test_unseen_product": 1}, "pd_header": {}, "pd_n_items": 0}
    reports = ft.system_reports(files, {}, context, eval_cfg)
    opened = [{"split": s, "config_sha256": "f" * 64, "run_id": ctx.record["run_id"], "repeat": False,
               "time": "2026-12-22T00:00:00+00:00"} for s in ft.TEST_SPLITS]
    ctx.record.update(frozen_evaluation=True, freeze_record=str(freeze), frozen_openings=opened,
                      split_manifest_sha256="5" * 64, splits_read=list(ft.TEST_SPLITS))
    opening = ctx.finish(outcome="success", metrics=reports)

    pq = exp / "fx-val" / "P-A-validation.jsonl"
    pq.parent.mkdir(parents=True, exist_ok=True)
    pq.write_text(json.dumps({"query_id": "3", "system_id": "B2", "protocol": "P-A", "ranked": []}) + "\n")
    comparisons = [{"systems": systems, "metric": "ndcg@10", "per_query_paths": [str(pq), str(pq)],
                    "paired_ci": {"delta": 0.01 * (i + 1), "ci95_low": 0.0, "ci95_high": 0.02 * (i + 1)}}
                   for i, (_, systems) in enumerate(LADDER_STEPS)]
    val = _run(exp, "fx-val-ablation", config={"ablation": "fixture"},
               record={"splits_read": ["validation"]},
               metrics={"P-A": {"protocol": "P-A", "split": "validation", "systems": ["B1", "B2"],
                                "comparisons": comparisons}})
    sens = {}
    for key in SENSITIVITY_RUNS:
        split = lambda1_split if key == "lambda1" else "validation"
        sens[key] = _run(exp, f"fx-sens-{key.lower().replace('_', '-')}", config={"sweep": key},
                         record={"splits_read": [split], "selected_checkpoint": f"{key}=b",
                                 "selection_reason": "max validation ndcg@10",
                                 "validation_metrics": {f"{key}=a": 0.30, f"{key}=b": 0.32}},
                         metrics={"grid": {f"{key}=a": 0.30, f"{key}=b": 0.32}}).name
    temp = _run(exp, "fx-temperature", config={"calibrate": "fixture"},
                record={"splits_read": ["validation"], "validation_metrics": {"fx-student": {"temperature": TEMPERATURE}}},
                metrics={"temperature": TEMPERATURE}).name
    ablation = {"B0→B1": {"run": "opening", "key": "P-A", "systems": ["B1", "B0"]},
                **{step: {"run": val.name, "key": "P-A", "systems": systems} for step, systems in LADDER_STEPS}}
    cfg = {"seed": 13, "evaluation_config": str(root / "evaluation.yaml"), "b_a0_tolerance": tolerance,
           "ablation": ablation, "sensitivity": sens,
           "calibration": {"teacher": "B4", "student": "B8", "temperature_run": temp, "temperature_model": "fx-student"}}
    path = root / "final.yaml"
    path.write_text(yaml.safe_dump(cfg, allow_unicode=True))
    return {"root": root, "experiments": exp, "opening": opening, "config": path, "reports": reports,
            "val_run": val.name, "sensitivity": sens}


def copy_tree(src: Path, dst: Path) -> Path:
    shutil.copytree(src, dst)
    return dst
