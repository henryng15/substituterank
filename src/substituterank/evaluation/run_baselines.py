"""S1 baselines B0 (BM25) and B1 (pretrained BGE, exact) on validation (E02 story 2.2), and RRF (E03 story 3.5).

Usage:
  python -m substituterank.evaluation.run_baselines build-b0 --config configs/retrieval.yaml
  python -m substituterank.evaluation.run_baselines build-b1 --config configs/retrieval.yaml --approved-by <owner>
  python -m substituterank.evaluation.run_baselines benchmark --config configs/retrieval.yaml
  python -m substituterank.evaluation.run_baselines gate --config configs/retrieval.yaml --workdir /tmp/sr-s1-gate
  python -m substituterank.evaluation.run_baselines rrf --config configs/retrieval.yaml
  python -m substituterank.evaluation.run_baselines build-reduced --config configs/pf.yaml   # E06 story 1
  python -m substituterank.evaluation.run_baselines build-hnsw --config configs/pf.yaml      # E06 story 1

Every ranked list comes from `SearchPipeline.search` (AD-2). Labels are read only from official-train rows,
which hold `train` and `validation` (INV-3).
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from substituterank.common.config import config_sha256, load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.common.seeding import seed_everything
from substituterank.data_processing import reproduce
from substituterank.data_processing.split import read_split_manifest
from substituterank.evaluation.eval_data import LABEL_LOADABLE, EvalData, load_eval_data  # noqa: F401
from substituterank.evaluation.eval_data import data_dirs as _data_dirs
from substituterank.evaluation.protocols import judged_lists, per_query_path, run_pa, run_pb, write_per_query
from substituterank.evaluation.ranking import evaluate_ranking
from substituterank.evaluation.report import build_comparison, build_report, render_comparisons
from substituterank.inference.latency import merge, validation_queries
from substituterank.inference.pipeline import IndexRefused, SearchPipeline, SearchRequest, catalog_info
from substituterank.retrieval.bm25 import BM25Index, encode_corpus
from substituterank.retrieval.dense import (DenseIndex, DownloadNotApproved, Encoder, ann_recall, build_hnsw,
                                            ensure_model, model_dir, truncate)
from substituterank.retrieval.manifests import read_manifest, write_manifest

PROTOCOLS = ["P-A", "P-B"]
# P-A: the official reduced (Task 1) lists; P-B: every US judgment, so the recall lower bound is tighter.
JUDGED_VERSION = {"P-A": "small_version", "P-B": "large_version"}
COMPARED = {"P-A": ["ndcg@10", "ndcg@20", "map"],
            "P-B": ["ndcg@10", "ndcg@20", "map", "recall@10", "recall@50", "recall@100", "mrr"]}
PAIRS = [("B1", "B0"), ("RRF", "B0"), ("RRF", "B1")]  # (system_a, system_b): delta = a - b


class GateError(RuntimeError):
    """The S1 reproducibility gate cannot run or did not reproduce."""


def _log(ctx: RunContext | None, message: str) -> None:
    print(message, file=sys.stderr, flush=True)
    if ctx is not None:
        ctx.log(message)


def load_catalog(cfg: dict[str, Any]) -> tuple[list[tuple[str, str]], list[str], dict[str, str]]:
    """CT-05 texts of every CT-03 product, rows sorted by (product_locale, product_id)."""
    processed, _ = _data_dirs(cfg)
    info = catalog_info(processed)
    table = pd.read_parquet(processed / f"products_serialized_{info['serialization_version']}.parquet",
                            columns=["product_locale", "product_id", "text"])
    table = table.sort_values(["product_locale", "product_id"], kind="stable")
    return list(zip(table["product_locale"], table["product_id"])), table["text"].tolist(), info


def _items(response) -> list[dict[str, Any]]:
    return [{"product_id": r.product_id, "product_locale": r.product_locale, "score": r.score}
            for r in response.results]


def run_protocol(pipeline: Any, system: str, protocol: str, data: EvalData, top_k: int,
                 catalog_ids: list[str] | None = None) -> list[dict[str, Any]]:
    """CT-12 lines for one system; every list comes from `pipeline.search` (AD-2, E02-REQ-78)."""
    def pa(q: str, cands: list[str]) -> list[dict[str, Any]]:
        if not cands:
            return []
        return _items(pipeline.search(SearchRequest(query=data.queries[q], system=system, top_k=len(cands),
                                                    candidate_ids=cands)))

    def pb(q: str, _cands: list[str]) -> list[dict[str, Any]]:
        return _items(pipeline.search(SearchRequest(query=data.queries[q], system=system, top_k=top_k)))

    if protocol == "P-A":
        return run_pa(judged_lists(data.judgments, data.query_ids, JUDGED_VERSION["P-A"]), system, pa)
    lines, _ = run_pb(data.query_ids, catalog_ids or [], system, pb, index_ids=[])
    return lines


def _start(cfg_path: Path, cfg: dict[str, Any], experiments: Path, capability: str, name: str,
           tracker: str | None, argv: list[str] | None, hardware: dict | None = None) -> RunContext:
    seed = int(cfg["seed"])
    seed_everything(seed)
    return RunContext.start(experiments_root=experiments, capability=capability, name=name, seed=seed, config=cfg,
                            config_file=str(cfg_path), tracker=tracker or "none", hardware=hardware,
                            command=[sys.executable, "-m", __spec__.name, *(argv or [])])


def build_b0(cfg_path: Path, experiments: Path, tracker: str | None = None, argv: list[str] | None = None) -> Path:
    """Index the catalog, choose k1 and b on validation P-B (INV-2), save the chosen index (E02-REQ-63 … 65)."""
    cfg = load_config(cfg_path)
    eval_cfg = load_config(cfg["evaluation_config"])
    bcfg = cfg["bm25"]
    ctx = _start(cfg_path, cfg, experiments, "retrieval", "b0-build", tracker, argv)
    data = load_eval_data(cfg, "validation", Path(eval_cfg["frozen_ledger"]))
    keys, texts, info = load_catalog(cfg)
    corpus = encode_corpus(texts)
    del texts
    ids = [pid for _, pid in keys]
    judged = judged_lists(data.judgments, data.query_ids, JUDGED_VERSION[bcfg["selection_protocol"]])
    metric = bcfg["selection_metric"]
    build = dict(index_id=bcfg["index_id"], catalog_sha256=info["catalog_sha256"],
                 serialization_version=info["serialization_version"])
    grid, best = [], None
    for k1 in bcfg["grid"]["k1"]:
        for b in bcfg["grid"]["b"]:
            index = BM25Index.build(corpus, keys, k1=k1, b=b, **build)
            lines = run_protocol(SearchPipeline(bm25=index), "B0", bcfg["selection_protocol"], data,
                                 cfg["benchmark"]["top_k"], ids)
            value = evaluate_ranking(lines, judged, eval_cfg)["metrics"][metric]
            grid.append({"k1": k1, "b": b, metric: value})
            _log(ctx, f"B0 k1={k1} b={b} validation {bcfg['selection_protocol']} {metric}={value}")
            if best is None or (value or 0.0) > (best[metric] or 0.0):  # grid order breaks ties
                best = grid[-1]
            del index, lines  # one index in memory at a time (~12 GB peak RSS on the real catalog)
    assert best is not None
    out = Path(cfg.get("indexes_dir", "indexes")) / bcfg["index_id"]
    shutil.rmtree(out, ignore_errors=True)
    manifest = BM25Index.build(corpus, keys, k1=best["k1"], b=best["b"], **build).save(out)
    ctx.record.update(
        split_manifest_sha256=data.split_manifest_sha256, selected_checkpoint=bcfg["index_id"],
        selection_reason=f"max validation {bcfg['selection_protocol']} {metric} over the k1 x b grid "
                         f"(k1={best['k1']}, b={best['b']})",
        validation_metrics={f"k1={g['k1']},b={g['b']}": g[metric] for g in grid},
        grid=grid, splits_read=data.splits_read, n_validation_queries=len(data.query_ids))
    ctx.finish(outcome="success", metrics={"chosen": best, "grid": grid, "index_manifest": manifest})
    return out


def build_b1(cfg_path: Path, experiments: Path, tracker: str | None = None, argv: list[str] | None = None,
             approved_by: str | None = None) -> Path:
    """Pinned BGE (download gated, INV-24), CT-09 manifest, exact index over every product (E02-REQ-66 … 69)."""
    cfg = load_config(cfg_path)
    dcfg = cfg["dense"]
    approved_by = approved_by or (cfg.get("downloads") or {}).get("approved_by")
    mdir = ensure_model(dcfg, Path(cfg.get("models_dir", "models")), approved_by)
    ctx = _start(cfg_path, cfg, experiments, "retrieval", "b1-build", tracker, argv)
    keys, texts, info = load_catalog(cfg)
    split_hash = read_split_manifest(_data_dirs(cfg)[1])["split_manifest_sha256"]
    encoder = Encoder(mdir, max_seq_length=dcfg["max_seq_length"], query_prefix=dcfg["query_prefix"] or "",
                      pooling=dcfg["pooling"], num_threads=dcfg.get("num_threads"))
    model_m = encoder.model_manifest(dcfg, serialization_version=info["serialization_version"],
                                     run_id=ctx.record["run_id"], split_manifest_sha256=split_hash,
                                     approved_by=approved_by)
    write_manifest(mdir, model_m)
    t0 = time.monotonic()
    vectors = encoder.encode(texts, batch_size=dcfg["batch_size"], log=lambda m: _log(ctx, m))
    seconds = time.monotonic() - t0
    out = Path(cfg.get("indexes_dir", "indexes")) / dcfg["index_id"]
    shutil.rmtree(out, ignore_errors=True)
    manifest = DenseIndex.build(vectors, keys, index_id=dcfg["index_id"], model=model_m,
                                catalog_sha256=info["catalog_sha256"], build_seconds=seconds).save(out)
    ctx.record.update(base_checkpoint_revision=dcfg["revision"], split_manifest_sha256=split_hash,
                      selected_checkpoint=dcfg["artifact_id"],
                      selection_reason="pretrained checkpoint pinned in config; nothing selected")
    ctx.finish(outcome="success", metrics={"n_items": len(keys), "embedding_dim": encoder.dim,
                                           "encode_seconds": round(seconds, 3),
                                           "items_per_second": round(len(keys) / max(seconds, 1e-9), 1),
                                           "index_manifest": manifest})
    return out


def _report_fields(cfg: dict[str, Any], data: EvalData, revisions: dict[str, Any], hardware: dict,
                   argv: list[str] | None) -> dict[str, Any]:
    return {"question": f"How do {', '.join(revisions)} compare on {data.split}?",
            "split_manifest_sha256": data.split_manifest_sha256, "revisions": revisions,
            "command_and_config": {"command": [sys.executable, "-m", __spec__.name, *(argv or [])],
                                   "config_sha256": config_sha256(cfg)},
            "seeds": [int(cfg["seed"])], "hardware": hardware, "decision": "pending",
            "limitations": ["single run: retrieval is deterministic for fixed artifacts, no seed variance"]}


def display_labels(bench: dict[str, Any]) -> dict[str, str]:
    """Run-name and report labels of the pipeline systems. `benchmark.dense_label` (default B1) names the dense
    branch's index, e.g. B3 for experiment C, so its runs never shadow the stored B1 and RRF runs."""
    dense = bench.get("dense_label") or "B1"
    return {"B0": "B0", "B1": dense, "RRF": "RRF" if dense == "B1" else f"RRF-{dense}"}


def _revision(pipeline: SearchPipeline, system: str) -> dict[str, Any]:
    m = (pipeline.bm25 if system == "B0" else pipeline.dense).manifest  # type: ignore[union-attr]
    if system == "B0":
        return {"index_type": m["index_type"], "k1": m["k1"], "b": m["b"]}
    if system == "B1":
        return {"model_revision": m["model_revision"], "index_type": m["index_type"]}
    return {"rrf_k": pipeline.rrf_k, "branch_depth": pipeline.branch_depth, "dense_index_id": m["index_id"],
            "model_revision": m["model_revision"]}


def benchmark(cfg_path: Path, experiments: Path, tracker: str | None = None, argv: list[str] | None = None,
              systems: list[str] | None = None, pipeline: SearchPipeline | None = None) -> Path | None:
    """Validation P-A and P-B for each system, then CT-13 reports with paired CIs for each of PAIRS run."""
    cfg = load_config(cfg_path)
    eval_cfg = load_config(cfg["evaluation_config"])
    bench = cfg["benchmark"]
    systems = systems or list(bench["systems"])
    label = display_labels(bench)
    pipeline = pipeline or SearchPipeline.from_config(cfg_path)
    for system in systems:
        pipeline.available(system)  # E02-REQ-72: stop before any CT-12 file
    data = load_eval_data(cfg, bench["split"], Path(eval_cfg["frozen_ledger"]))
    hardware = probe()
    label_sets = bench["label_sets"]
    rows: dict[str, dict[str, Any]] = {}
    revisions: dict[str, Any] = {}
    for system in systems:
        index = pipeline.dense if system == "B1" else pipeline.bm25  # RRF: both share the catalog key order
        assert index is not None
        m = (pipeline.bm25 if system == "B0" else pipeline.dense).manifest  # type: ignore[union-attr]
        revisions[label[system]] = _revision(pipeline, system)
        ctx = _start(cfg_path, cfg, experiments, "eval", f"{label[system]}-{data.split}", tracker, argv, hardware)
        ids = [pid for _, pid in index.keys]
        index_ids = pipeline.health["index_ids"] if system == "RRF" else [m["index_id"]]
        out: dict[str, Any] = {"run_id": ctx.record["run_id"], "paths": {}, "per_query": {}, "metrics": {},
                               "index_ids": index_ids, "model_artifact_id": m.get("model_artifact_id")}
        for protocol in PROTOCOLS:
            lines = run_protocol(pipeline, system, protocol, data, bench["top_k"], ids)
            out["paths"][protocol] = str(write_per_query(per_query_path(ctx.run_dir, protocol, data.split), lines))
            judged = judged_lists(data.judgments, data.query_ids, JUDGED_VERSION[protocol])
            for name, labels in label_sets.items():
                res = evaluate_ranking(lines, judged, {**eval_cfg, "relevant_labels": list(labels)})
                out["metrics"][f"{protocol}/{name}"] = res["metrics"]
                out["per_query"][f"{protocol}/{name}"] = res["per_query"]
        ctx.record.update(split_manifest_sha256=data.split_manifest_sha256,
                          per_query_outputs=str(ctx.run_dir / "per_query"), validation_metrics=out["metrics"],
                          base_checkpoint_revision=m.get("model_revision"), splits_read=data.splits_read,
                          pipeline_health=pipeline.health, absent_stages=pipeline.health["absent_stages"],
                          index_ids=index_ids,
                          **({"rrf_k": pipeline.rrf_k, "dense_index_id": m["index_id"]} if system == "RRF" else {}))
        ctx.finish(outcome="success", metrics=out["metrics"])
        rows[system] = out
        _log(ctx, f"{label[system]}: {json.dumps({k: v.get('ndcg@10') for k, v in out['metrics'].items()})}")

    name = f"{label['RRF']}-benchmark" if "RRF" in systems else "s1-benchmark"
    bctx = _start(cfg_path, cfg, experiments, "eval", f"{name}-{data.split}", tracker, argv, hardware)
    fields = _report_fields(cfg, data, revisions, hardware, argv)
    reports, comparisons_all = {}, []
    for protocol in PROTOCOLS:
        for name, labels in label_sets.items():
            key = f"{protocol}/{name}"
            names = list(rows[systems[0]]["metrics"][key])
            metrics: dict[str, Any] = {n: {s: rows[s]["metrics"][key][n] for s in systems}
                                       for n in names if n != "relevant_labels"}
            metrics["relevant_labels"] = list(labels)
            comparisons = [c for a, b in PAIRS if {a, b} <= set(systems)
                           for c in _compare(rows, protocol, key, fields, metrics, experiments, eval_cfg, a, b,
                                             label)]
            metrics = {n: ({label[s]: v for s, v in m.items()} if isinstance(m, dict) else m)
                       for n, m in metrics.items()}
            header = {"protocol": protocol, "question": fields["question"], "systems": [label[s] for s in systems],
                      "split": data.split,
                      "split_manifest_sha256": data.split_manifest_sha256,
                      "run_ids": [rows[s]["run_id"] for s in systems], "seeds": fields["seeds"],
                      "hardware": hardware, "n_queries": len(data.query_ids), "evidence_label": "MEASURED",
                      "index_ids": list(dict.fromkeys(i for s in systems for i in rows[s]["index_ids"])),
                      "model_artifact_ids": list(dict.fromkeys(rows[s]["model_artifact_id"] for s in systems
                                                               if rows[s]["model_artifact_id"])),
                      "judgment_version": JUDGED_VERSION[protocol],
                      "per_query_paths": {label[s]: rows[s]["paths"][protocol] for s in systems},
                      "limitations": list(fields["limitations"])}
            reports[key] = build_report(header, metrics, comparisons=comparisons)
            comparisons_all += comparisons
    (bctx.run_dir).mkdir(parents=True, exist_ok=True)
    (bctx.run_dir / "comparisons.md").write_text(render_comparisons(comparisons_all) if comparisons_all else "")
    bctx.record.update(split_manifest_sha256=data.split_manifest_sha256, splits_read=data.splits_read,
                       validation_metrics={k: r["metrics"].get("ndcg@10") for k, r in reports.items()},
                       per_query_outputs=[rows[s]["paths"] for s in systems],
                       absent_stages=pipeline.health["absent_stages"])
    return bctx.finish(outcome="success", metrics=reports)


def _compare(rows: dict[str, Any], protocol: str, key: str, fields: dict[str, Any], metrics: dict[str, Any],
             experiments: Path, eval_cfg: dict[str, Any], sys_a: str, sys_b: str,
             label: dict[str, str] | None = None) -> list[dict[str, Any]]:
    label = label or {s: s for s in (sys_a, sys_b)}
    out = []
    for metric in COMPARED[protocol]:
        a, b = rows[sys_a]["per_query"][key], rows[sys_b]["per_query"][key]
        qids = [q for q in a if a[q][metric] is not None and b[q][metric] is not None]
        if not qids:
            continue
        row = {s: {"protocol": protocol, "system_id": label[s], "run_ids": [rows[s]["run_id"]],
                   "per_query_path": rows[s]["paths"][protocol]} for s in (sys_a, sys_b)}
        entry = build_comparison(row[sys_a], row[sys_b], {q: a[q][metric] for q in qids},
                                 {q: b[q][metric] for q in qids},
                                 {**fields, "metrics": {metric: {label.get(s, s): v
                                                                 for s, v in metrics[metric].items()}}},
                                 experiments_root=experiments, metric=metric, n_resamples=int(eval_cfg["n_resamples"]),
                                 seed=int(eval_cfg["bootstrap_seed"]), n_examples=int(eval_cfg["n_examples"]))
        ci = entry["paired_ci"]
        entry.update(system_a=label[sys_a], system_b=label[sys_b], label_set=key.split("/", 1)[1], delta=ci["delta"],
                     ci95_low=ci["ci95_low"], ci95_high=ci["ci95_high"], n_resamples=ci["n_resamples"],
                     paired=True, decision="keep" if ci["ci95_low"] > 0 else "drop")
        out.append(entry)
    return out


# ---------------------------------------------------------------- RRF k on validation (E03-REQ-70, REQ-71)

def choose_rrf_k(values: dict[int, float | None], *, metric: str, labels: list[str],
                 dense_index_id: str) -> dict[str, Any]:
    """CT-11 fields for the k with the best validation P-B value (INV-2); ties keep the earlier grid value."""
    best = max(values, key=lambda k: values[k] or 0.0)
    return {"rrf_k": best, "dense_index_id": dense_index_id, "selected_checkpoint": f"rrf_k={best}",
            "selection_reason": f"max validation P-B {metric} ({'+'.join(labels)} relevant) over RRF k {list(values)}",
            "validation_metrics": {f"k={k}": v for k, v in values.items()}}


def tune_rrf(cfg_path: Path, experiments: Path, tracker: str | None = None, argv: list[str] | None = None) -> Path:
    """Choose RRF k on validation P-B, then benchmark B0, the dense branch and RRF with paired CIs."""
    cfg = load_config(cfg_path)
    eval_cfg = load_config(cfg["evaluation_config"])
    fcfg, bench = cfg["fusion"], cfg["benchmark"]
    pipeline = SearchPipeline.from_config(cfg_path)
    pipeline.available("RRF")  # both branches loaded, before any CT-12 file
    assert pipeline.bm25 is not None and pipeline.dense is not None
    data = load_eval_data(cfg, "validation", Path(eval_cfg["frozen_ledger"]))
    ctx = _start(cfg_path, cfg, experiments, "eval", f"{display_labels(bench)['RRF']}-k-validation", tracker, argv)
    judged = judged_lists(data.judgments, data.query_ids, JUDGED_VERSION["P-B"])
    labels, metric = list(bench["label_sets"][fcfg["selection_label_set"]]), fcfg["selection_metric"]
    ids = [pid for _, pid in pipeline.bm25.keys]
    values: dict[int, float | None] = {}
    for k in fcfg["grid"]:
        pipeline.rrf_k = int(k)
        lines = run_protocol(pipeline, "RRF", "P-B", data, bench["top_k"], ids)
        values[int(k)] = evaluate_ranking(lines, judged, {**eval_cfg, "relevant_labels": labels})["metrics"][metric]
        _log(ctx, f"RRF k={k} validation P-B {metric}={values[int(k)]}")
    fields = choose_rrf_k(values, metric=metric, labels=labels, dense_index_id=pipeline.dense.manifest["index_id"])
    ctx.record.update(split_manifest_sha256=data.split_manifest_sha256, splits_read=data.splits_read,
                      n_validation_queries=len(data.query_ids), index_ids=pipeline.health["index_ids"],
                      pipeline_health=pipeline.health, **fields)
    ctx.finish(outcome="success", metrics={"rrf_k": fields["rrf_k"], "grid": {f"k_{k}": v for k, v in values.items()}})
    pipeline.rrf_k = fields["rrf_k"]
    bench_dir = benchmark(cfg_path, experiments, tracker, argv, systems=["B0", "B1", "RRF"], pipeline=pipeline)
    assert bench_dir is not None
    return bench_dir


# ---------------------------------------------------------------- reproducibility gate (E02-REQ-82 … 85)

def b1_tolerance(eval_cfg: dict[str, Any]) -> float:
    value = (eval_cfg.get("reproducibility") or {}).get("b1_tolerance")
    if value is None:
        raise GateError("configs/evaluation.yaml lacks reproducibility.b1_tolerance (E02-REQ-84)")
    return float(value)


def latest_run(experiments: Path, name: str) -> Path:
    pattern = re.compile(rf"^\d{{8}}-\d{{6}}-{re.escape(name)}$")
    runs = sorted(p for p in Path(experiments).glob("*") if (p / "run.json").is_file() and pattern.match(p.name))
    if not runs:
        raise GateError(f"no stored run named *-{name} under {experiments}")
    return runs[-1]


def metric_diffs(stored: Any, new: Any, tol: float, path: str = "") -> list[str]:
    """Paths where two metric trees differ by more than `tol` (numbers) or at all (anything else)."""
    if isinstance(stored, dict) and isinstance(new, dict):
        return [d for k in sorted(set(stored) | set(new))
                for d in metric_diffs(stored.get(k), new.get(k), tol, f"{path}/{k}")]
    numeric = (int, float)
    if isinstance(stored, numeric) and isinstance(new, numeric) and not isinstance(stored, bool):
        return [] if abs(stored - new) <= tol else [f"{path}: {stored} vs {new}"]
    return [] if stored == new else [f"{path}: {stored!r} vs {new!r}"]


def propose_evidence(experiments: Path, out_dir: Path, seed: int, split: str) -> Path:
    """INV-22 rows for B0 and B1 for the owner to approve; labels stay as recorded until then."""
    bench = latest_run(experiments, f"eval-s1-benchmark-{split}-s{seed}")
    reports = json.loads((bench / "metrics.json").read_text())
    rows = []
    for key, rep in reports.items():
        for system, run_id in zip(rep["systems"], rep["run_ids"]):
            run = json.loads((Path(experiments) / run_id / "run.json").read_text())
            rows.append({"system_id": system, "protocol": rep["protocol"], "label_set": key.split("/", 1)[1],
                         "split": rep["split"], "split_manifest_sha256": rep["split_manifest_sha256"],
                         "metrics": {m: rep["metrics"][m][system] for m in COMPARED[rep["protocol"]]},
                         "command": run["command"], "config_sha256": run["config_sha256"], "seed": run["seed"],
                         "hardware": run["hardware"], "per_query_path": rep["per_query_paths"][system],
                         "run_id": run_id, "benchmark_run_id": bench.name, "date": run["ended_at"],
                         "current_label": run["evidence_label"], "status": "proposed: awaiting owner approval"})
    path = Path(out_dir) / "evidence_proposal.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"rows": rows}, indent=2, sort_keys=True) + "\n")
    return path


def gate(cfg_path: Path, workdir: Path, experiments: Path, tracker: str | None = None,
         argv: list[str] | None = None, only: list[str] | None = None) -> int:
    """Rebuild from raw into `workdir`; B0 must match exactly, B1 within the configured tolerance."""
    only = only or ["b0", "b1"]
    cfg = load_config(cfg_path)
    eval_cfg = load_config(cfg["evaluation_config"])
    tol = b1_tolerance(eval_cfg) if "b1" in only else None
    seed, split = int(cfg["seed"]), cfg["benchmark"]["split"]
    data_cfg = load_config(cfg["data_config"])
    workdir = Path(workdir)
    shutil.rmtree(workdir, ignore_errors=True)
    workdir.mkdir(parents=True)
    new_data = dict(data_cfg)
    if "b0" in only:
        new_data["processed_dir"] = str(workdir / "processed")
        new_data.pop("splits_dir", None)
    (workdir / "data.yaml").write_text(yaml.safe_dump(new_data))
    new_cfg = {**cfg, "data_config": str(workdir / "data.yaml"), "indexes_dir": str(workdir / "indexes")}
    if "b1" in only:
        source_model = model_dir(cfg["dense"], Path(cfg.get("models_dir", "models")))
        isolated_model = workdir / "models" / cfg["dense"]["artifact_id"]
        shutil.copytree(source_model, isolated_model)
        new_cfg["models_dir"] = str(workdir / "models")
        new_cfg["dense"] = {**cfg["dense"], "model_dir": str(isolated_model)}
    new_path = workdir / "retrieval.yaml"
    new_path.write_text(yaml.safe_dump(new_cfg))
    new_exp = workdir / "experiments"
    full = {"b0", "b1"} <= set(only)  # a partial rerun gets its own name, so it never shadows the full gate
    name = "s1-reproducibility-gate" + ("" if full else "-" + "-".join(only))
    ctx = _start(cfg_path, cfg, experiments, "eval", name, tracker, argv)
    diffs: dict[str, list[str]] = {}
    if "b0" in only:
        rebuilt = reproduce.rebuild(data_cfg, workdir)
        stored = reproduce.stored_hashes(data_cfg)
        found = [f"{k}: {stored[k]} vs {rebuilt[k]}" for k in stored if stored[k] != rebuilt[k]]
        build_b0(new_path, new_exp)
        benchmark(new_path, new_exp, systems=["B0"])
        old_m = read_manifest(Path(cfg.get("indexes_dir", "indexes")) / cfg["bm25"]["index_id"])
        new_m = read_manifest(workdir / "indexes" / cfg["bm25"]["index_id"])
        found += [f"{k}: {old_m[k]} vs {new_m[k]}" for k in ("k1", "b", "catalog_sha256") if old_m[k] != new_m[k]]
        name = f"eval-b0-{split}-s{seed}"
        old_b, new_b = ((latest_run(r, name) / "metrics.json").read_bytes() for r in (experiments, new_exp))
        if old_b != new_b:
            found += ["B0 metrics.json differs byte for byte", *metric_diffs(json.loads(old_b), json.loads(new_b), 0.0)]
        diffs["b0"] = found
    if "b1" in only:
        assert tol is not None
        build_b1(new_path, new_exp)
        benchmark(new_path, new_exp, systems=["B1"])
        name = f"eval-b1-{split}-s{seed}"
        old, new = (json.loads((latest_run(r, name) / "metrics.json").read_text()) for r in (experiments, new_exp))
        diffs["b1"] = metric_diffs(old, new, tol)
    passed = not any(diffs.values())
    proposal = None
    if passed and full:
        proposal = str(propose_evidence(experiments, ctx.run_dir, seed, split))
    ctx.record.update(evidence_label="IMPLEMENTED_UNVERIFIED")
    ctx.finish(outcome="success" if passed else "failed",
               metrics={"passed": passed, "only": sorted(only), "diffs": diffs, "b1_tolerance": tol,
                        "evidence_proposal": proposal})
    for part, found in diffs.items():
        _log(None, f"{part}: {'reproduced' if not found else 'DIFFERS: ' + '; '.join(found[:20])}")
    return 0 if passed else 1


def _pf_pipeline_cfg(cfg: dict[str, Any]) -> dict[str, Any]:
    return merge(load_config(cfg["pipeline_config"]), cfg.get("pipeline"))


def build_reduced(cfg_path: Path, experiments: Path, argv: list[str] | None = None) -> list[Path]:
    """E06 embedding-size experiment: each `indexes.reduced` entry truncates a flat index to `embedding_dim`
    and re-normalizes (the query encoder applies the same `truncate`); no product is encoded again."""
    cfg = load_config(cfg_path)
    root = Path(_pf_pipeline_cfg(cfg).get("indexes_dir", "indexes"))
    ctx = _start(cfg_path, cfg, experiments, "retrieval", "reduced-index-build", None, argv, probe())
    outs, built = [], []
    for spec in cfg["indexes"]["reduced"]:
        src = DenseIndex.load(root / spec["source_index_id"])
        t0 = time.monotonic()
        vectors = truncate(src.vectors, int(spec["embedding_dim"]))
        keep = {k: v for k, v in src.manifest.items() if k not in ("size_bytes", "id_map_sha256", "embeddings_sha256")}
        manifest = {**keep, "index_id": spec["index_id"], "embedding_dim": int(spec["embedding_dim"]),
                    "build_seconds": round(time.monotonic() - t0, 3), "source_index_id": spec["source_index_id"],
                    "reduction": {"method": "truncate", "from_dim": int(src.manifest["embedding_dim"])}}
        out = root / spec["index_id"]
        shutil.rmtree(out, ignore_errors=True)
        built.append(DenseIndex(vectors, src.keys, manifest).save(out))
        outs.append(out)
        _log(ctx, f"{spec['index_id']}: {manifest['embedding_dim']} dims from {spec['source_index_id']}")
    ctx.record.update(selected_checkpoint=None, selection_reason="no selection: index build")
    ctx.finish(outcome="success", metrics={"indexes": built})
    return outs


def build_hnsw_index(cfg_path: Path, experiments: Path, argv: list[str] | None = None) -> Path:
    """E06-REQ-15: HNSW over a flat index's embeddings, with recall@k against that exact index measured on a
    seeded sample of encoded validation queries and recorded in its CT-10 manifest."""
    cfg = load_config(cfg_path)
    spec, pcfg = cfg["indexes"]["hnsw"], _pf_pipeline_cfg(cfg)
    root = Path(pcfg.get("indexes_dir", "indexes"))
    ctx = _start(cfg_path, cfg, experiments, "retrieval", "hnsw-index-build", None, argv, probe())
    flat = DenseIndex.load(root / spec["source_index_id"])
    hnsw = build_hnsw(flat, index_id=spec["index_id"], m=int(spec["m"]), ef_construction=int(spec["ef_construction"]),
                      ef_search=int(spec["ef_search"]))
    _log(ctx, f"{spec['index_id']}: graph built in {hnsw.manifest['build_seconds']} s")
    queries, split_hash = validation_queries(pcfg["data_config"])
    ids = sorted(queries)
    rng = np.random.default_rng(int(cfg["seed"]))
    sample = [ids[i] for i in rng.permutation(len(ids))[:int(spec["recall_queries"])]]
    dcfg = pcfg["dense"]
    mdir = model_dir(dcfg, pcfg.get("models_dir", "models"))
    model_m = read_manifest(mdir)
    encoder = Encoder(mdir, max_seq_length=model_m["max_seq_len"], query_prefix=model_m["query_prefix"],
                      pooling=model_m["pooling"], num_threads=dcfg.get("num_threads"),
                      output_dim=flat.manifest["embedding_dim"])
    recall = ann_recall(hnsw, flat, encoder.encode([queries[q] for q in sample], query=True), int(spec["recall_k"]))
    out = root / spec["index_id"]
    shutil.rmtree(out, ignore_errors=True)
    manifest = hnsw.save(out)
    ctx.record.update(split_manifest_sha256=split_hash, splits_read=["validation"],
                      selected_checkpoint=None, selection_reason="no selection: index build")
    _log(ctx, f"{spec['index_id']}: recall@{recall['k']} = {recall['recall']} over {recall['n_queries']} queries")
    ctx.finish(outcome="success", metrics={"index_manifest": manifest})
    return out


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["build-b0", "build-b1", "benchmark", "gate", "rrf",
                                                "build-reduced", "build-hnsw"])
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--experiments", default=Path("experiments"), type=Path)
    parser.add_argument("--tracker", default=None)
    parser.add_argument("--approved-by", default=None, help="owner approval of the BGE download (INV-24)")
    parser.add_argument("--systems", nargs="+", choices=["B0", "B1", "RRF"], default=None)
    parser.add_argument("--workdir", type=Path, default=None)
    parser.add_argument("--only", nargs="+", choices=["b0", "b1"], default=None)
    args = parser.parse_args(argv)
    tracker = args.tracker or load_config(args.config).get("tracker", "none")
    try:
        if args.command == "build-b0":
            build_b0(args.config, args.experiments, tracker, argv)
        elif args.command == "build-b1":
            build_b1(args.config, args.experiments, tracker, argv, approved_by=args.approved_by)
        elif args.command == "benchmark":
            print(f"run record: {benchmark(args.config, args.experiments, tracker, argv, args.systems)}")
        elif args.command == "build-reduced":
            print(f"indexes: {build_reduced(args.config, args.experiments, argv)}")
        elif args.command == "build-hnsw":
            print(f"index: {build_hnsw_index(args.config, args.experiments, argv)}")
        elif args.command == "rrf":
            print(f"run record: {tune_rrf(args.config, args.experiments, tracker, argv)}")
        else:
            if args.workdir is None:
                parser.error("gate needs --workdir")
            return gate(args.config, args.workdir, args.experiments, tracker, argv, args.only)
    except (IndexRefused, DownloadNotApproved, GateError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
