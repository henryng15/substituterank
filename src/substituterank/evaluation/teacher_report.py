"""B4 teacher against retrieval-only on validation (E04 story 2: E04-REQ-33, 34, 40, 43 … 47, 49).

Usage:
  python -m substituterank.evaluation.teacher_report pool --config configs/b4_eval.yaml [--device cuda]
  python -m substituterank.evaluation.teacher_report report --config configs/b4_eval.yaml
  python -m substituterank.evaluation.teacher_report freeze --config configs/b4_eval.yaml --approved-by <owner>

`pool` (pod): scores the stored fused (RRF) validation P-B top 100 with the teacher artifact once, then builds B4
for every `rerank_k` of the sweep with the serving `rerank` rule (top K in teacher order, the rest in fused order:
the SearchPipeline `B4` path, AD-2) and picks K by validation nDCG@10 (REQ-40).
`report` (local CPU, no model): validation P-A, P-B and P-C reports from the stored CT-12 files with paired CIs:
the pilot plan's stage, λ₂, imbalance and input comparisons, and B4 against B0, B1 and RRF. A section whose runs
are not set yet is listed under `pending`. The Amazon P-C numbers are official-test references, never rows.
`freeze`: the owner's B4 hand-off record for E05 and E06 (REQ-49).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import pandas as pd
from transformers import AutoTokenizer

from substituterank.common.config import config_sha256, load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.evaluation.bootstrap import paired_f1_bootstrap
from substituterank.evaluation.classification import ESCI
from substituterank.evaluation.eval_data import EvalData, data_dirs, load_eval_data
from substituterank.evaluation.protocols import judged_lists, per_query_path, read_per_query, run_pc, write_per_query
from substituterank.evaluation.ranking import evaluate_ranking
from substituterank.evaluation.report import (
    build_report,
    check_row,
    check_template_fields,
    render_comparisons,
    win_loss,
)
from substituterank.evaluation.run_baselines import COMPARED, JUDGED_VERSION
from substituterank.inference.pipeline import catalog_info, rerank
from substituterank.models.cross_encoder import compute_record, product_texts, resolve_device
from substituterank.models.multitask_ranker import (
    LABEL_ORDER,
    MultiTaskRanker,
    TeacherRefused,
    teacher_mismatch,
    teacher_scores,
)
from substituterank.retrieval import b2_report as b2
from substituterank.retrieval.manifests import read_manifest, sha256_file
from substituterank.training import train_reranker as tr
from substituterank.training.teacher_selection import (
    check_one_seed_set,
    check_rerank_grid,
    check_selection_reason,
    check_shortfall,
    choose_imbalance,
    choose_rerank_k,
    result_rows,
    seed_limitations,
)

SPLIT = "validation"
BASELINES = ("B0", "B1", "RRF")
# BENCHMARK_PLAN §7: Amazon ESCI baselines on the official test split; shown beside, never compared.
REFERENCES = [{"source": "Amazon ESCI repository baseline", "split": "test_official", "comparable": False,
               "task2_esci": {"macro_f1": 0.23, "micro_f1": 0.62},
               "task3_substitute": {"macro_f1": 0.44, "micro_f1": 0.76},
               "note": "official-test numbers: shown beside the validation P-C block, not a comparable row"}]


def _record(run: Path) -> dict[str, Any]:
    return json.loads((Path(run) / "run.json").read_text())


def catalog_version(cfg: dict[str, Any]) -> str:
    """The catalog's CT-05 version as serving reads it (data_quality.json), for the AD-9 check."""
    return catalog_info(data_dirs(cfg)[0])["serialization_version"]


def serving_version(cfg: dict[str, Any], manifest: dict[str, Any]) -> str:
    return f"{catalog_version(cfg)}-{'+'.join(manifest.get('serialization_fields') or [])}"


def load_teacher_manifest(cfg: dict[str, Any]) -> tuple[Path, dict[str, Any]]:
    """The configured teacher artifact after the AD-9 manifest check (role, label order, version, file hashes)."""
    art = Path(cfg["teacher"]["artifact_dir"])
    manifest = read_manifest(art)
    field = teacher_mismatch(art, manifest, serving_version(cfg, manifest))
    if field:
        raise TeacherRefused(field, f"{art}: teacher {field} fails the serving check (AD-9)")
    return art, manifest


# --- pool: B4 P-B lines and the rerank_k sweep ---------------------------------------------------------------

def b4_lines(rrf_lines: list[dict[str, Any]], score_of: dict[tuple[str, str], float],
             probs_of: dict[tuple[str, str], list[float]], k: int) -> list[dict[str, Any]]:
    """B4 CT-12 lines from fused lines: top `k` in teacher order, the rest in fused order (SearchPipeline B4).
    Metrics are read in that served order, never re-sorted across the teacher / fused score scales."""
    out = []
    for ln in rrf_lines:
        q, items = ln["query_id"], ln.get("ranked") or []
        keys = [(it.get("product_locale", "us"), it["product_id"]) for it in items]
        tail = [(key, it["score"]) for key, it in zip(keys[k:], items[k:])]
        line = {**ln, "system_id": "B4", "rerank_k": k}
        if ln.get("failed") or any(loc != "us" for loc, _ in keys[:k]):   # the teacher serves US only: FP-2
            ordered = [(key, it["score"]) for key, it in zip(keys, items)]
            line["degraded"] = sorted({*ln.get("degraded", []), "no_rerank"})
        else:
            ordered = rerank(keys[:k], {key: score_of[(q, key[1])] for key in keys[:k]}) + tail
        # The head holds teacher scores and the tail fused scores (different scales); the metric library orders by
        # `score`, so `score` is the served order (1 / rank) and the stage's own score is kept as `rerank_score`.
        line["ranked"] = [{"product_id": p, "product_locale": loc, "score": 1.0 / (i + 1), "rerank_score": float(s),
                           "rank": i + 1,
                           **({"esci_probs": probs_of[(q, p)]} if (q, p) in probs_of else {})}
                          for i, ((loc, p), s) in enumerate(ordered)]
        out.append(line)
    return out


def pool(cfg_path: Path, experiments: Path, *, device: str | None = None, platform: str | None = None,
         tracker: str | None = None, argv: list[str] | None = None) -> Path:
    cfg = load_config(cfg_path)
    if platform:
        cfg["compute"]["platform"] = platform
    eval_cfg = load_config(cfg["evaluation_config"])
    grid = check_rerank_grid(list(cfg["pool"]["rerank_k_grid"]))
    if not cfg["pool"].get("rrf_run"):
        raise ValueError("pool.rrf_run is not set: name the eval-RRF-validation run whose P-B top 100 B4 reranks")
    rrf_dir = Path(cfg["pool"]["rrf_run"])
    art, manifest = load_teacher_manifest(cfg)
    data = load_eval_data(cfg, SPLIT, Path(eval_cfg["frozen_ledger"]))
    if _record(rrf_dir)["split_manifest_sha256"] != data.split_manifest_sha256:
        raise ValueError(f"RRF run {rrf_dir.name} used another split manifest")
    rrf = read_per_query(per_query_path(rrf_dir, "P-B", SPLIT))
    if {ln["query_id"] for ln in rrf} != set(data.query_ids):
        raise ValueError(f"RRF run {rrf_dir.name} does not hold one P-B line per validation query")
    dev = resolve_device(device or cfg["compute"]["device"])
    ctx = RunContext.start(experiments_root=experiments, capability="eval", name="b4-pool-validation",
                           seed=int(cfg["seed"]), config=cfg, config_file=str(cfg_path), tracker=tracker or "none",
                           hardware=probe(), command=[sys.executable, "-m", __name__, *(argv or [])])
    t0 = time.monotonic()
    pairs = sorted({(ln["query_id"], it["product_id"]) for ln in rrf if not ln.get("failed")
                    for it in ln["ranked"][:max(grid)] if it.get("product_locale", "us") == "us"})
    processed, _ = data_dirs(cfg)
    texts = product_texts(processed, catalog_version(cfg), list(manifest["serialization_fields"]),
                          {p for _, p in pairs})
    model = MultiTaskRanker.load(art).to(dev)
    amp = dev.type == "cuda" and cfg["compute"]["precision"] == "bf16"
    probs, rank = tr.teacher_outputs(model, AutoTokenizer.from_pretrained(str(art)),
                                     [data.queries[q] for q, _ in pairs], [texts[p] for _, p in pairs],
                                     int(manifest["max_seq_len"]), int(cfg["compute"]["eval_batch_size"]), dev, amp)
    score_of = dict(zip(pairs, teacher_scores(probs, rank, manifest["gain_weights"]).tolist()))
    probs_of = {pair: [round(float(x), 6) for x in pr] for pair, pr in zip(pairs, probs)}
    judged = judged_lists(data.judgments, data.query_ids, JUDGED_VERSION["P-B"])
    lines = {k: b4_lines(rrf, score_of, probs_of, k) for k in grid}
    choice = choose_rerank_k({SPLIT: {k: evaluate_ranking(lines[k], judged, eval_cfg)["metrics"]["ndcg@10"]
                                      for k in grid}})
    pq = write_per_query(per_query_path(ctx.run_dir, "P-B", SPLIT), lines[choice["rerank_k"]])
    ctx.record.update(split_manifest_sha256=data.split_manifest_sha256, splits_read=data.splits_read,
                      per_query_outputs=str(pq), model_artifact_id=manifest["artifact_id"], rrf_run_id=rrf_dir.name,
                      base_checkpoint_revision=manifest["base_checkpoint"]["revision"], n_scored_pairs=len(pairs),
                      selected_checkpoint=f"{manifest['artifact_id']}@rerank_k={choice['rerank_k']}", **choice,
                      compute=compute_record(cfg, dev, time.monotonic() - t0, cfg["compute"].get("approved_by")))
    return ctx.finish(outcome="success", metrics={"rerank_k": choice["rerank_k"],
                                                  "grid": choice["validation_metrics"]})


# --- report ---------------------------------------------------------------------------------------------------

def system_id(row: dict[str, Any]) -> str:
    """Pilot system ids: B4-esci (Σwₖpₖ) or B4-rank-l<λ₂>, with -<imbalance> and -title when not the default."""
    name = "B4-esci" if row["heads"] == ["esci"] else f"B4-rank-l{row['lambda_2']}"
    name += "" if row["imbalance"] == "ce" else f"-{row['imbalance']}"
    return name + ("-title" if row["serialization_fields"] == ["title"] else "")


def teacher_rows(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Every pilot-plan run (smoke and failed ones included) and the final B4, each linked to its run record."""
    runs, out = cfg["runs"], []
    if runs.get("pilot_plan"):
        plan_dir = Path(runs["pilot_plan"])
        for r in _record(plan_dir)["runs"]:
            run = plan_dir.parent / r["run_id"] if r.get("run_id") else None
            usable = run is not None and r["outcome"] != "failed" and r["rung"] != "smoke"
            out.append({**r, "system_id": system_id(r) if r["rung"] != "smoke" else r["name"],
                        "run_dir": run if usable else None, "run_record": str(run / "run.json") if run else None,
                        "per_query_path": str(per_query_path(run, "P-A", SPLIT)) if usable else None})
    if runs.get("B4"):
        run, rec = Path(runs["B4"]), _record(Path(runs["B4"]))
        out.append({"system_id": "B4", "run_id": run.name, "run_dir": run, "run_record": str(run / "run.json"),
                    "per_query_path": str(per_query_path(run, "P-A", SPLIT)), "outcome": rec["outcome"],
                    "seed": rec["seed"], "heads": rec["heads"], "imbalance": rec["imbalance"],
                    "lambda_2": rec["lambda_2"], "serialization_fields": rec.get("serialization_fields")})
    return out


def _lines(path: Path, sid: str) -> list[dict[str, Any]]:
    return [{**ln, "system_id": sid} for ln in read_per_query(path)]


def _context(cfg: dict[str, Any], cfg_path: Path, data: EvalData, seeds: list[int], hardware: dict,
             revisions: dict[str, Any], limitations: list[str]) -> dict[str, Any]:
    return {"question": f"Does the B4 teacher beat retrieval-only (B0, B1, RRF) on {SPLIT}, and what do its "
                        "stage, loss and input choices add?", "split_manifest_sha256": data.split_manifest_sha256,
            "revisions": revisions, "command_and_config": {"config_file": str(cfg_path),
                                                           "config_sha256": config_sha256(cfg)},
            "seeds": seeds, "hardware": hardware, "decision": "pending", "limitations": limitations}


def _header(protocol: str, systems: dict[str, dict[str, Any]], fields: dict[str, Any], n_queries: int,
            judgment_version: str) -> dict[str, Any]:
    return {"protocol": protocol, "question": fields["question"], "systems": list(systems), "split": SPLIT,
            "split_manifest_sha256": fields["split_manifest_sha256"],
            "run_ids": [s["run_id"] for s in systems.values()], "seeds": fields["seeds"],
            "hardware": fields["hardware"], "n_queries": n_queries, "evidence_label": "MEASURED",
            "judgment_version": judgment_version, "per_query_paths": {k: s["per_query_path"] for k, s in systems.items()},
            "limitations": list(fields["limitations"])}


def ranking_reports(protocol: str, systems: dict[str, dict[str, Any]], pairs: list[tuple[str, str, list[str]]],
                    judged: dict[str, dict[str, str]], *, fields: dict[str, Any], eval_cfg: dict[str, Any],
                    label_sets: dict[str, list[str]], root: Path, sources: dict[str, str],
                    categories: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """One CT-13 report per label set with paired-CI comparisons; error analysis when B4 does not beat RRF."""
    prov = {s: {"protocol": protocol, "system_id": s, "run_ids": [r["run_id"]], "per_query_path": r["per_query_path"]}
            for s, r in systems.items()}
    reports = {}
    for name, labels in label_sets.items():
        res, metrics = b2.evaluate_systems(systems, judged, eval_cfg, labels, sources, categories)
        comparisons = [c for a, b, ms in pairs if a in systems and b in systems for m in ms
                       if (c := b2.pair_comparison(res, prov, a, b, m, fields=fields, metrics=metrics,
                                                   eval_cfg=eval_cfg, experiments_root=root, label_set=name))]
        report = build_report(_header(protocol, systems, fields, len(judged), JUDGED_VERSION[protocol]), metrics,
                              comparisons=comparisons)
        if {"B4", "RRF"} <= set(res) and any(c["systems"] == ["B4", "RRF"] and c["metric"] == "ndcg@10"
                                             and c["ci95_low"] <= 0 for c in comparisons):
            report["error_analysis"] = b2.error_analysis(res["B4"], res["RRF"], ("B4", "RRF"))
        check_shortfall(report)
        reports[f"{protocol}/{name}"] = report
    return reports


def pc_report(systems: dict[str, dict[str, Any]], gold: pd.DataFrame, pairs: list[tuple[str, str]], *,
              fields: dict[str, Any], eval_cfg: dict[str, Any], root: Path) -> dict[str, Any]:
    """Validation P-C (large version) per system, Macro-F1 paired CIs (whole-query resamples), Amazon references."""
    gold = gold.sort_values(["query_id", "product_id"])
    keys = list(zip(gold["query_id"], gold["product_id"]))
    gold_q = gold.groupby("query_id", sort=True)["esci_label"].apply(list).to_dict()
    preds, per_metric = {}, {}
    for s, r in systems.items():
        probs = {(ln["query_id"], it["product_id"]): it["esci_probs"] for ln in read_per_query(r["per_query_path"])
                 for it in ln["ranked"]}
        missing = [k for k in keys if k not in probs]
        if missing:
            raise ValueError(f"{s}: P-C file lacks {len(missing)} validation pairs, e.g. {missing[:3]}")
        preds[s] = [LABEL_ORDER[max(range(4), key=probs[k].__getitem__)] for k in keys]
        m = run_pc(gold, lambda _, s=s: preds[s])
        for name in ("macro_f1", "micro_f1", "per_class", "confusion_matrix", "task3_macro_f1", "task3_micro_f1",
                     "n_pairs"):
            per_metric.setdefault(name, {})[s] = m[name]
    by_q = {s: pd.Series(p, index=gold["query_id"].to_numpy()).groupby(level=0, sort=True).apply(list).to_dict()
            for s, p in preds.items()}
    acc = {s: {q: sum(g == x for g, x in zip(gold_q[q], v[q])) / len(v[q]) for q in v} for s, v in by_q.items()}
    comparisons = []
    for a, b in pairs:
        if a not in systems or b not in systems:
            continue
        ci = paired_f1_bootstrap(gold_q, by_q[a], by_q[b], ESCI, n_resamples=int(eval_cfg["n_resamples"]),
                                 seed=int(eval_cfg["bootstrap_seed"]))
        entry = {**fields, "protocol": "P-C", "systems": [a, b], "metric": "macro_f1",
                 "metrics": {"macro_f1": {a: ci["mean_a"], b: ci["mean_b"]}}, "paired_ci": ci,
                 "per_query_paths": [systems[a]["per_query_path"], systems[b]["per_query_path"]],
                 "error_examples": win_loss(acc[a], acc[b], int(eval_cfg["n_examples"]))}
        for s in (a, b):
            check_row({"system_id": s, "run_ids": [systems[s]["run_id"]],
                       "per_query_path": systems[s]["per_query_path"]}, root)
        check_template_fields(entry)
        entry.update(system_a=a, system_b=b, delta=ci["delta"], ci95_low=ci["ci95_low"], ci95_high=ci["ci95_high"],
                     n_resamples=ci["n_resamples"], paired=True, decision="keep" if ci["ci95_low"] > 0 else "drop")
        comparisons.append(entry)
    report = build_report(_header("P-C", systems, fields, len(gold_q), "large_version"), per_metric,
                          comparisons=comparisons)
    report["references"] = REFERENCES
    return report


def build_reports(cfg: dict[str, Any], cfg_path: Path, data: EvalData, *, root: Path, hardware: dict,
                  sources: dict[str, str], categories: dict[str, Any]) -> dict[str, Any]:
    eval_cfg = load_config(cfg["evaluation_config"])
    rows = teacher_rows(cfg)
    used = [r for r in rows if r["run_dir"] is not None]
    for r in used:
        if _record(r["run_dir"])["split_manifest_sha256"] != data.split_manifest_sha256:
            raise ValueError(f"run {r['run_id']} used another split manifest")
    seeds = check_one_seed_set({r["system_id"]: [r["seed"]] for r in used})
    limitations = ["P-B recall is a judged-recall lower bound: unjudged products count as misses",
                   "pilot comparisons change one setting at a time against B4-esci (ce, full text); interactions "
                   "between the chosen settings are not measured", *seed_limitations(seeds)]
    rel = lambda p: str(Path(p).resolve().relative_to(root))  # noqa: E731
    teach = {r["system_id"]: {"run_id": rel(r["run_dir"]), "per_query_path": r["per_query_path"],
                              "lines": _lines(Path(r["per_query_path"]), r["system_id"])} for r in used}
    base = {s: Path(cfg["runs"][s]) for s in BASELINES if cfg["runs"].get(s)}
    for s, run in base.items():
        if _record(run)["split_manifest_sha256"] != data.split_manifest_sha256:
            raise ValueError(f"{s} run {run.name} used another split manifest")
    revisions = {r["system_id"]: {"run_id": r["run_id"], "heads": r["heads"], "imbalance": r["imbalance"],
                                  "lambda_2": r["lambda_2"], "serialization_fields": r["serialization_fields"]}
                 for r in used} | {s: {"run_id": run.name, "index_ids": _record(run).get("index_ids")}
                                   for s, run in base.items()}
    fields = _context(cfg, cfg_path, data, seeds, hardware, revisions, limitations)
    rank_runs = [s for s in teach if s.startswith("B4-rank-l") and "-" not in s.removeprefix("B4-rank-l")]
    pa_pairs = ([(s, "B4-esci", COMPARED["P-A"]) for s in rank_runs]                       # REQ-33
                + [("B4-esci", "B4-esci-title", ["ndcg@10"])]                              # REQ-47
                + [("B4", s, COMPARED["P-A"]) for s in BASELINES])                         # REQ-43
    common = {"fields": fields, "eval_cfg": eval_cfg, "label_sets": cfg["label_sets"], "root": root,
              "sources": sources, "categories": categories}
    pa_sys = {**teach, **{s: {"run_id": rel(run), "per_query_path": str(per_query_path(run, "P-A", SPLIT)),
                              "lines": _lines(per_query_path(run, "P-A", SPLIT), s)} for s, run in base.items()}}
    out: dict[str, Any] = ranking_reports("P-A", pa_sys, pa_pairs, judged_lists(data.judgments, data.query_ids,
                                                                                JUDGED_VERSION["P-A"]), **common)
    pending = [name for name, ok in (("pilot plan (stage, imbalance, input)", bool(cfg["runs"].get("pilot_plan"))),
                                     ("B4 full run", bool(cfg["runs"].get("B4"))),
                                     ("B4 pool run (P-B, rerank_k)", bool(cfg["runs"].get("B4_pool"))),
                                     *((f"{s} baseline", s in base) for s in BASELINES)) if not ok]
    if cfg["runs"].get("B4_pool"):
        pool_run = Path(cfg["runs"]["B4_pool"])
        pb_sys = {"B4": {"run_id": rel(pool_run), "per_query_path": str(per_query_path(pool_run, "P-B", SPLIT)),
                         "lines": _lines(per_query_path(pool_run, "P-B", SPLIT), "B4")},
                  **{s: {"run_id": rel(run), "per_query_path": str(per_query_path(run, "P-B", SPLIT)),
                         "lines": _lines(per_query_path(run, "P-B", SPLIT), s)} for s, run in base.items()}}
        out |= ranking_reports("P-B", pb_sys, [("B4", s, COMPARED["P-A"]) for s in BASELINES],
                               judged_lists(data.judgments, data.query_ids, JUDGED_VERSION["P-B"]), **common)
        out["rerank_k"] = {k: _record(pool_run)[k] for k in ("rerank_k", "selection_reason", "validation_metrics")}
    gold = data.judgments[(data.judgments["large_version"] == 1) & (data.judgments["product_locale"] == "us")]
    pc_sys = {s: {"run_id": teach[s]["run_id"], "per_query_path": str(per_query_path(r["run_dir"], "P-C", SPLIT))}
              for s, r in ((r["system_id"], r) for r in used)}
    options = {s: r["imbalance"] for s, r in ((r["system_id"], r) for r in used)
               if r["heads"] == ["esci"] and r["serialization_fields"] != ["title"]}
    if pc_sys:
        pc = pc_report(pc_sys, gold, [(s, "B4-esci") for s, o in options.items() if o != "ce"]
                       + [("B4-esci", "B4-esci-title")], fields=fields, eval_cfg=eval_cfg, root=root)
        pc["imbalance_table"] = [{"system_id": s, "imbalance": o, "run_id": pc_sys[s]["run_id"],
                                  "macro_f1": pc["metrics"]["macro_f1"][s], "micro_f1": pc["metrics"]["micro_f1"][s],
                                  "per_class_f1": {c: v["f1"] for c, v in pc["metrics"]["per_class"][s].items()}}
                                 for s, o in options.items()]
        out["P-C"] = pc
        cis = {o: c["paired_ci"] for c in pc["comparisons"] for s, o in options.items() if c["systems"] == [s, "B4-esci"]}
        if "B4-esci" in options:
            out["selections"] = {"imbalance": choose_imbalance({SPLIT: cis})}
    pa = out[f"P-A/{next(iter(cfg['label_sets']))}"]
    if rank_runs:
        best = max(rank_runs, key=lambda s: (pa["metrics"]["ndcg@10"][s] or 0.0))
        stage = next((c for c in pa["comparisons"] if c["systems"] == [best, "B4-esci"] and c["metric"] == "ndcg@10"),
                     None)
        out.setdefault("selections", {})["lambda_2"] = {
            "lambda_2": teach_row(rows, best)["lambda_2"], "system_id": best,
            "selection_reason": f"max validation P-A ndcg@10 over {rank_runs} ({best}, "
                                f"{pa['metrics']['ndcg@10'][best]:.6f})"}
        if stage:
            keep = stage["ci95_low"] > 0
            out["selections"]["heads"] = {
                "heads": ["esci", "rank"] if keep else ["esci"],
                "selection_reason": f"{'ranking head kept' if keep else 'ESCI head alone kept'}: validation P-A "
                                    f"ndcg@10 {best} minus B4-esci paired 95% CI [{stage['ci95_low']:.4f}, "
                                    f"{stage['ci95_high']:.4f}] (E04-REQ-33)"}
    ablation = next((c for c in pa["comparisons"] if c["systems"] == ["B4-esci", "B4-esci-title"]), None)
    if ablation:
        title = ablation["ci95_high"] < 0   # title-only only when its gain over full text excludes zero
        out.setdefault("selections", {})["serialization_fields"] = {
            "serialization_fields": ["title"] if title else teach_row(rows, "B4-esci")["serialization_fields"],
            "selection_reason": f"{'title only' if title else 'full text kept'}: validation P-A ndcg@10 full text "
                                f"minus title only paired 95% CI [{ablation['ci95_low']:.4f}, "
                                f"{ablation['ci95_high']:.4f}] (E04-REQ-47)"}
    for sel in (out.get("selections") or {}).values():
        check_selection_reason(sel["selection_reason"])
    out["rows"] = result_rows(rows)
    out["pending"] = pending
    out["limitations"] = limitations
    return out


def teach_row(rows: list[dict[str, Any]], sid: str) -> dict[str, Any]:
    return next(r for r in rows if r["system_id"] == sid)


def report(cfg_path: Path, experiments: Path, *, tracker: str | None = None, argv: list[str] | None = None) -> Path:
    cfg = load_config(cfg_path)
    eval_cfg = load_config(cfg["evaluation_config"])
    data = load_eval_data(cfg, SPLIT, Path(eval_cfg["frozen_ledger"]))
    runs = [Path(v) for k, v in cfg["runs"].items() if v]
    if not runs:
        raise ValueError("no run is set under runs: nothing to report")
    plan_runs = [Path(cfg["runs"]["pilot_plan"]).parent] if cfg["runs"].get("pilot_plan") else []
    root = Path(os.path.commonpath([p.resolve() for p in runs + plan_runs]))
    root = root if root.is_dir() and not (root / "run.json").is_file() else root.parent
    hardware = probe()
    ctx = RunContext.start(experiments_root=experiments, capability="eval", name="b4-validation-report",
                           seed=int(cfg["seed"]), config=cfg, config_file=str(cfg_path), tracker=tracker or "none",
                           hardware=hardware, command=[sys.executable, "-m", __name__, *(argv or [])])
    sources, categories = b2.breakdown_inputs(cfg, data)
    out = build_reports(cfg, cfg_path, data, root=root, hardware=hardware, sources=sources, categories=categories)
    ctx.run_dir.mkdir(parents=True, exist_ok=True)
    comparisons = [c for k, r in out.items() if isinstance(r, dict) and "comparisons" in r for c in r["comparisons"]]
    (ctx.run_dir / "comparisons.md").write_text(render_comparisons(comparisons) if comparisons else "")
    ctx.record.update(split_manifest_sha256=data.split_manifest_sha256, splits_read=data.splits_read,
                      selections=out.get("selections"), pending=out["pending"], rows=out["rows"],
                      per_query_outputs={r["system_id"]: r["per_query_path"] for r in out["rows"]})
    return ctx.finish(outcome="success", metrics=out)


# --- freeze ---------------------------------------------------------------------------------------------------

def freeze(cfg_path: Path, experiments: Path, *, approved_by: str | None, argv: list[str] | None = None) -> Path:
    """The B4 hand-off record: artifact_id, MANIFEST.json SHA-256, selection reasons (E04-REQ-49, INV-24)."""
    if not approved_by:
        raise PermissionError("the owner freezes B4: pass --approved-by <owner> (E04-REQ-49, INV-24)")
    cfg = load_config(cfg_path)
    runs = cfg["runs"]
    if not (runs.get("B4") and runs.get("B4_pool")):
        raise ValueError("runs.B4 and runs.B4_pool must name the selected training run and its pool run")
    art, manifest = load_teacher_manifest(cfg)
    train_rec, pool_rec = _record(Path(runs["B4"])), _record(Path(runs["B4_pool"]))
    for rec in (train_rec, pool_rec):
        if rec.get("model_artifact_id") != manifest["artifact_id"]:
            raise ValueError(f"run {rec['run_id']} holds {rec.get('model_artifact_id')}, not {manifest['artifact_id']}")
    for reason in (manifest.get("selection_reason"), pool_rec["selection_reason"]):
        check_selection_reason(reason)
    ctx = RunContext.start(experiments_root=experiments, capability="reranker", name="b4-freeze",
                           seed=int(train_rec["seed"]), config=cfg, config_file=str(cfg_path), tracker="none",
                           hardware=probe(), command=[sys.executable, "-m", __name__, *(argv or [])])
    ctx.record.update(artifact_id=manifest["artifact_id"], manifest_sha256=sha256_file(art / "MANIFEST.json"),
                      model_dir=str(art), selection_reason=manifest["selection_reason"],
                      selected_checkpoint=train_rec["selected_checkpoint"], rerank_k=pool_rec["rerank_k"],
                      rerank_k_reason=pool_rec["selection_reason"], train_run_id=train_rec["run_id"],
                      pool_run_id=pool_rec["run_id"], split_manifest_sha256=manifest["split_manifest_sha256"],
                      serialization_version=manifest["serialization_version"], heads=manifest["heads"],
                      base_checkpoint_revision=manifest["base_checkpoint"]["revision"], frozen_by=approved_by,
                      per_query_outputs=train_rec["per_query_outputs"], validation_metrics={
                          "P-A": train_rec.get("validation_metrics"), "P-B rerank_k": pool_rec.get("validation_metrics")})
    return ctx.finish(outcome="success")


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["pool", "report", "freeze"])
    parser.add_argument("--config", type=Path, default=Path("configs/b4_eval.yaml"))
    parser.add_argument("--experiments", type=Path, default=Path("experiments"))
    parser.add_argument("--device", default=None)
    parser.add_argument("--platform", default=None, help="pool: local or runpod")
    parser.add_argument("--approved-by", default=None)
    parser.add_argument("--tracker", default=None)
    args = parser.parse_args(argv)
    try:
        if args.command == "pool":
            path = pool(args.config, args.experiments, device=args.device, platform=args.platform,
                        tracker=args.tracker, argv=argv)
        elif args.command == "report":
            path = report(args.config, args.experiments, tracker=args.tracker, argv=argv)
        else:
            path = freeze(args.config, args.experiments, approved_by=args.approved_by, argv=argv)
    except (PermissionError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"run record: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
