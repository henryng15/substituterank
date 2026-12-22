"""B4 teacher against retrieval-only on validation (E04 story 2: E04-REQ-33, 34, 40, 43 … 47, 49).

Usage:
  python -m substituterank.evaluation.teacher_report pool --config configs/b4_eval.yaml [--device cuda]
  python -m substituterank.evaluation.teacher_report report --config configs/b4_eval.yaml
  python -m substituterank.evaluation.teacher_report freeze --config configs/b4_eval.yaml --approved-by <owner>
  python -m substituterank.evaluation.teacher_report b5 --config configs/b5_eval.yaml
  python -m substituterank.evaluation.teacher_report freeze --system B5 --config configs/b5_eval.yaml \
      --approved-by <owner>

`pool` (pod): scores the stored fused (RRF) validation P-B top 100 with the teacher artifact once, then builds B4
for every `rerank_k` of the sweep with the serving `rerank` rule (top K in teacher order, the rest in fused order:
the SearchPipeline `B4` path, AD-2) and picks K by validation nDCG@10 (REQ-40).
`report` (local CPU, no model): validation P-A, P-B and P-C reports from the stored CT-12 files with paired CIs:
the pilot plan's stage, λ₂, imbalance and input comparisons, and B4 against B0, B1 and RRF. A section whose runs
are not set yet is listed under `pending`. The Amazon P-C numbers are official-test references, never rows.
`freeze`: the owner's B4 (or B5) hand-off record for E05 and E06 (REQ-49, REQ-66).
`b5` (local CPU, no model; story 3): the (λ₁, λ₂) sensitivity table and choice (REQ-58, 59), B5 against B4-esci
(ESCI alone), rank-alone, B4 (ESCI + ranking) on one candidate and seed set with paired CIs (REQ-60, 65), and Head 2
quality on the frozen challenge set only, B5 against constraint-alone (REQ-61, 62, 64). Evaluator alone against
evaluator + Head 2 (REQ-63) stays `pending` until the owner picks how the two signals combine.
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
from substituterank.evaluation.bootstrap import paired_bootstrap, paired_f1_bootstrap
from substituterank.evaluation.classification import ESCI
from substituterank.evaluation.constraint_metrics import CONSTRAINT_TYPES
from substituterank.evaluation.eval_data import EvalData, data_dirs, load_eval_data
from substituterank.evaluation.protocols import (
    judged_lists,
    load_challenge_gold,
    per_query_path,
    read_per_query,
    run_pc,
    write_per_query,
)
from substituterank.evaluation.ranking import evaluate_ranking
from substituterank.evaluation.report import (
    ReportError,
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
    CONSTRAINT_ORDER,
    LABEL_ORDER,
    MultiTaskRanker,
    TeacherRefused,
    teacher_mismatch,
    teacher_scores,
)
from substituterank.retrieval import b2_report as b2
from substituterank.retrieval.manifests import read_manifest, sha256_file
from substituterank.training import train_reranker as tr
from substituterank.training.constraint_labels import pair_state
from substituterank.training.teacher_selection import (
    candidate_sha256,
    check_ablation,
    check_one_seed_set,
    check_rerank_grid,
    check_selection_reason,
    check_shortfall,
    choose_imbalance,
    choose_lambdas,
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
                           hardware=probe(), command=[sys.executable, "-m", __spec__.name, *(argv or [])])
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
    """Pilot system ids: B4-esci (Σwₖpₖ), B4-rank-l<λ₂> or B5-l1-<λ₁>-l2-<λ₂>, with -<imbalance> and -title when
    not the default; single-task heads are rank-alone and constraint-alone."""
    heads = row["heads"]
    if heads in (["rank"], ["constraint"]):
        return f"{heads[0]}-alone"
    if "constraint" in heads:
        name = f"B5-l1-{row['lambda_1']}-l2-{row['lambda_2']}"
    else:
        name = "B4-esci" if heads == ["esci"] else f"B4-rank-l{row['lambda_2']}"
    name += "" if row["imbalance"] == "ce" else f"-{row['imbalance']}"
    return name + ("-title" if row["serialization_fields"] == ["title"] else "")


def plan_rows(plan_dir: Path) -> list[dict[str, Any]]:
    """Every run of one teacher_runs plan (smoke and failed ones included), each linked to its run record; a run
    without a ranking head has no P-A file."""
    out = []
    for r in _record(plan_dir)["runs"]:
        run = plan_dir.parent / r["run_id"] if r.get("run_id") else None
        usable = run is not None and r["outcome"] != "failed" and r["rung"] != "smoke"
        out.append({**r, "system_id": system_id(r) if r["rung"] != "smoke" else r["name"],
                    "run_dir": run if usable else None, "run_record": str(run / "run.json") if run else None,
                    "per_query_path": str(per_query_path(run, "P-A", SPLIT))
                    if usable and r["heads"] != ["constraint"] else None})
    return out


def teacher_rows(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    """Every pilot-plan run (smoke and failed ones included) and the final B4, each linked to its run record."""
    runs, out = cfg["runs"], []
    if runs.get("pilot_plan"):
        out += plan_rows(Path(runs["pilot_plan"]))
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
    root = _root(runs + plan_runs)
    hardware = probe()
    ctx = RunContext.start(experiments_root=experiments, capability="eval", name="b4-validation-report",
                           seed=int(cfg["seed"]), config=cfg, config_file=str(cfg_path), tracker=tracker or "none",
                           hardware=hardware, command=[sys.executable, "-m", __spec__.name, *(argv or [])])
    sources, categories = b2.breakdown_inputs(cfg, data)
    out = build_reports(cfg, cfg_path, data, root=root, hardware=hardware, sources=sources, categories=categories)
    ctx.run_dir.mkdir(parents=True, exist_ok=True)
    comparisons = [c for k, r in out.items() if isinstance(r, dict) and "comparisons" in r for c in r["comparisons"]]
    (ctx.run_dir / "comparisons.md").write_text(render_comparisons(comparisons) if comparisons else "")
    ctx.record.update(split_manifest_sha256=data.split_manifest_sha256, splits_read=data.splits_read,
                      selections=out.get("selections"), pending=out["pending"], rows=out["rows"],
                      per_query_outputs={r["system_id"]: r["per_query_path"] for r in out["rows"]})
    return ctx.finish(outcome="success", metrics=out)


# --- b5: what each head adds (story 3) -----------------------------------------------------------------------

HEAD2_FIELDS = ("false_eligibility_rate", "unknown_detection_rate", "ndcg@10", "suitable@10")   # REQ-64
B5_VS_B4 = [*COMPARED["P-A"], "substitute_precision@10", "substitute_recall@10"]                # REQ-65
SELECTION_METRICS = ("ndcg@10", "macro_f1")
LIMITATIONS_B5 = [
    "B4-esci and B4 (ESCI + ranking) come from the story 2 pilot job; B5, rank-alone and constraint-alone from the "
    "B5 job: same code path, seed, scale and validation queries, but another pod and code revision",
    "lambda_2 is the story 2 choice; lambda_1 is searched at that lambda_2 only (a coordinate search, not a full "
    "grid); the selected B5 is compared on the validation queries that chose lambda_1",
    "constraint-alone has no validation ranking or ESCI metric and keeps its last step; it is compared with B5 on "
    "Head 2 accuracy on the frozen challenge set only (E04-REQ-61)",
    "Head 2 is one Satisfied / Violated / Unknown distribution per (query, product) pair (OQ-6 v1 proposal); "
    "challenge gold per pair is violated if any hard constraint is, else unknown if any is, else satisfied"]


def check_head2_row(row: dict[str, Any], freeze_sha256: str) -> None:
    """A Head 2 quality row is graded only against the CT-16 freeze; weak labels are never gold (REQ-61, REQ-62)."""
    if row.get("gold_source") != freeze_sha256:
        raise ReportError(f"Head 2 row {row.get('system_id')}: gold source {row.get('gold_source')!r} is not the "
                          f"frozen challenge set {freeze_sha256} (E04-REQ-61, REQ-62)")


def check_head2_ablation(rows: list[dict[str, Any]]) -> None:
    """Every Head 2 row shows Unknown detection, nDCG@10 and Suitable@10 beside false eligibility (REQ-64)."""
    for row in rows:
        missing = [k for k in HEAD2_FIELDS if k not in row]
        if missing:
            raise ReportError(f"Head 2 row {row.get('system_id')} lacks {missing} beside false eligibility "
                              "(E04-REQ-64)")


def _rate(num: int, den: int) -> float | None:
    return num / den if den else None


def _head2_summary(pairs: list[tuple[str, str]]) -> dict[str, Any]:
    """(gold, predicted) pair states: accuracy, false eligibility (shown as not violated, gold violated) and the
    Unknown detection rate."""
    shown = [g for g, p in pairs if p != "violated"]
    gold_unknown = [p for g, p in pairs if g == "unknown"]
    return {"n_pairs": len(pairs), "accuracy": _rate(sum(g == p for g, p in pairs), len(pairs)),
            "false_eligibility_rate": _rate(sum(g == "violated" for g in shown), len(shown)),
            "unknown_detection_rate": _rate(sum(p == "unknown" for p in gold_unknown), len(gold_unknown))}


def head2_quality(systems: dict[str, dict[str, Any]], freeze: Path, counter: dict[str, dict[str, Any]],
                  eval_cfg: dict[str, Any]) -> dict[str, Any]:
    """Head 2 pair states on the frozen challenge candidates against human gold, overall and per constraint type
    (REQ-61), with validation nDCG@10 and Suitable@10 beside them (REQ-64); B5 against constraint-alone on per-item
    accuracy with a paired CI over items."""
    items, header = load_challenge_gold(freeze)
    sha = header["challenge_freeze_sha256"]
    rows, acc = [], {}
    for sid, s in systems.items():
        lines = read_per_query(s["pd_path"])
        if any(ln.get("challenge_freeze_sha256") != sha for ln in lines):
            raise ValueError(f"{sid}: {s['pd_path']} was not scored on the challenge freeze {sha}")
        probs = {(ln["query_id"], it["product_id"]): it["neural_constraint_probs"] for ln in lines
                 for it in ln["ranked"]}
        typed, acc[sid] = [], {}
        for it in items:
            pairs = [(gold, max(CONSTRAINT_ORDER, key=probs[(it["item_id"], c["product_id"])].__getitem__))
                     for c in it["candidates"] if (gold := pair_state([g["state"] for g in c["gold_states"]]))]
            typed += [(it["constraint_type"], g, p) for g, p in pairs]
            if pairs:
                acc[sid][it["item_id"]] = sum(g == p for g, p in pairs) / len(pairs)
        row = {"system_id": sid, "run_id": s["run_id"], "per_query_path": s["pd_path"], "gold_source": sha,
               "challenge_version": header["challenge_version"], **_head2_summary([(g, p) for _, g, p in typed]),
               "per_type": {t: _head2_summary([(g, p) for k, g, p in typed if k == t]) for t in CONSTRAINT_TYPES},
               "ndcg@10": None, "suitable@10": None, **counter.get(sid, {})}
        check_head2_row(row, sha)
        rows.append(row)
    check_head2_ablation(rows)
    comparisons = [{"systems": ["B5", "constraint-alone"], "metric": "head2_accuracy", "unit": "challenge item",
                    **paired_bootstrap(acc["B5"], acc["constraint-alone"], n_resamples=int(eval_cfg["n_resamples"]),
                                       seed=int(eval_cfg["bootstrap_seed"]))}] if len(acc) == 2 else []
    return {"protocol": "P-D", "split": "challenge", "challenge_freeze_sha256": sha,
            "challenge_version": header["challenge_version"], "rows": rows, "comparisons": comparisons}


def _selected_metrics(rec: dict[str, Any]) -> dict[str, Any]:
    return rec["validation_metrics"][rec["selected_checkpoint"].rsplit("@", 1)[1]]


def _with_states(lines: list[dict[str, Any]], states: dict[tuple[str, str], Any]) -> list[dict[str, Any]]:
    """E05 constraint states on each ranked item (Suitable@10 reads them; a missing pair gives None)."""
    return [{**ln, "ranked": [{**it, "constraint_states": states.get((ln["query_id"], it["product_id"]))}
                              for it in ln["ranked"]]} for ln in lines]


def b5_reports(cfg: dict[str, Any], cfg_path: Path, data: EvalData, *, root: Path, hardware: dict,
               sources: dict[str, str], categories: dict[str, Any]) -> dict[str, Any]:
    eval_cfg, runs, metric = load_config(cfg["evaluation_config"]), cfg["runs"], cfg["selection_metric"]
    if metric not in SELECTION_METRICS:
        raise ValueError(f"selection_metric {metric!r} is not one of {SELECTION_METRICS}")
    if not (runs.get("pilot_plan") and runs.get("b5_plan")):
        raise ValueError("runs.pilot_plan (story 2) and runs.b5_plan (story 3) must name their plan runs")
    rows = [*plan_rows(Path(runs["pilot_plan"])), *plan_rows(Path(runs["b5_plan"]))]
    used = {r["system_id"]: r for r in rows if r["run_dir"] is not None}
    recs = {s: _record(r["run_dir"]) for s, r in used.items()}
    for s, rec in recs.items():
        if rec["split_manifest_sha256"] != data.split_manifest_sha256:
            raise ValueError(f"run {used[s]['run_id']} used another split manifest")
    seeds = check_one_seed_set({s: [r["seed"]] for s, r in used.items()})
    table = [{"system_id": s, "run_id": r["run_id"], "lambda_1": float(r.get("lambda_1") or 0.0),
              "lambda_2": float(r["lambda_2"]), "searched": "constraint" in r["heads"],
              "ndcg@10": _selected_metrics(recs[s])["ndcg@10"],
              "macro_f1": (recs[s].get("validation_pc") or {}).get("macro_f1"), "per_query_path": r["per_query_path"]}
             for s, r in used.items() if {"esci", "rank"} <= set(r["heads"]) and r["imbalance"] == "ce"
             and r["serialization_fields"] != ["title"]]
    points = [t for t in table if t["searched"]]
    if not points:
        raise ValueError(f"{runs['b5_plan']} holds no usable three-head run")
    choice = choose_lambdas({SPLIT: {(t["lambda_1"], t["lambda_2"]): t[metric] for t in points}}, metric)
    check_selection_reason(choice["selection_reason"])
    b5_sid = next(t["system_id"] for t in points if (t["lambda_1"], t["lambda_2"]) == (choice["lambda_1"],
                                                                                        choice["lambda_2"]))
    b4 = next((t["system_id"] for t in table if not t["searched"] and t["lambda_2"] == choice["lambda_2"]), None)
    names = {"B5": b5_sid, "B4-esci": "B4-esci", "rank-alone": "rank-alone", **({b4: b4} if b4 else {})}
    pending = [f"{n} run" for n in ("B4-esci", "rank-alone", "constraint-alone") if n not in used]
    pending += [] if b4 else [f"B4 (ESCI + ranking) pilot at lambda_2 {choice['lambda_2']}"]
    states = None
    if runs.get("constraint_states"):
        states = {(ln["query_id"], it["product_id"]): it.get("constraint_states")
                  for ln in read_per_query(per_query_path(Path(runs["constraint_states"]), "P-A", SPLIT))
                  for it in ln["ranked"]}
    else:
        pending.append("Suitable@10 (runs.constraint_states: an E05 run whose validation P-A file holds "
                       "constraint_states)")
    rel = lambda p: str(Path(p).resolve().relative_to(root))  # noqa: E731
    pa_sys = {}
    for name, sid in names.items():
        if sid in used:
            lines = _lines(Path(used[sid]["per_query_path"]), name)
            pa_sys[name] = {"run_id": rel(used[sid]["run_dir"]), "per_query_path": used[sid]["per_query_path"],
                            "lines": _with_states(lines, states) if states is not None else lines}
    hashes = {n: candidate_sha256(s["lines"]) for n, s in pa_sys.items()}
    check_ablation([{"system_id": n, "candidate_sha256": h, "seeds": [used[names[n]]["seed"]]}
                    for n, h in hashes.items()])
    limitations = [*LIMITATIONS_B5, *seed_limitations(seeds)]
    revisions = {s: {"run_id": r["run_id"], "heads": r["heads"], "lambda_1": r.get("lambda_1"),
                     "lambda_2": r["lambda_2"]} for s, r in used.items()}
    fields = {**_context(cfg, cfg_path, data, seeds, hardware, revisions, limitations),
              "question": f"What does each teacher head add on {SPLIT} (B5 against B4, ESCI alone and rank alone), "
                          "and what does Head 2 add on the frozen challenge set?"}
    with_b4 = [*B5_VS_B4, *(["suitable@10"] if states is not None else [])]
    pairs = [("B5", n, with_b4 if n == b4 else COMPARED["P-A"]) for n in pa_sys if n != "B5"]
    common = {"fields": fields, "eval_cfg": eval_cfg, "label_sets": cfg["label_sets"], "root": root,
              "sources": sources, "categories": categories}
    out: dict[str, Any] = ranking_reports("P-A", pa_sys, pairs, judged_lists(data.judgments, data.query_ids,
                                                                            JUDGED_VERSION["P-A"]), **common)
    pa = out[f"P-A/{next(iter(cfg['label_sets']))}"]
    gold = data.judgments[(data.judgments["large_version"] == 1) & (data.judgments["product_locale"] == "us")]
    pc_sys = {n: {"run_id": pa_sys[n]["run_id"], "per_query_path": recs[names[n]]["per_query_pc"]}
              for n in pa_sys if recs[names[n]].get("per_query_pc")}
    if pc_sys:
        out["P-C"] = pc_report(pc_sys, gold, [("B5", n) for n in pc_sys if n != "B5"], fields=fields,
                               eval_cfg=eval_cfg, root=root)
    head2: dict[str, Any] | None = None
    if cfg.get("challenge_freeze_manifest"):
        h2 = {n: sid for n, sid in (("B5", b5_sid), ("constraint-alone", "constraint-alone"))
              if sid in recs and recs[sid].get("per_query_pd")}
        counter = {"B5": {"ndcg@10": pa["metrics"]["ndcg@10"].get("B5"),
                          "suitable@10": pa["metrics"]["suitable@10"].get("B5") if states is not None else None}}
        head2 = head2_quality({n: {"run_id": rel(used[sid]["run_dir"]), "pd_path": recs[sid]["per_query_pd"]}
                               for n, sid in h2.items()}, Path(cfg["challenge_freeze_manifest"]), counter, eval_cfg)
        out["head2_quality"] = head2
    else:
        pending.append("Head 2 quality (challenge_freeze_manifest: the frozen S4 CT-16 FREEZE.json)")
    pending.append("P-D evaluator alone vs evaluator + Head 2 (E04-REQ-63): the owner picks how the two signals "
                   "combine without changing state")
    h2_acc = {r["system_id"]: r["accuracy"] for r in (head2 or {}).get("rows", [])}
    roles = [("ESCI alone", "B4-esci"), ("ranking alone", "rank-alone"), ("constraint alone", "constraint-alone"),
             ("B4: ESCI + ranking", b4), ("B5: ESCI + ranking + constraint", "B5")]
    pc_f1 = out["P-C"]["metrics"]["macro_f1"] if "P-C" in out else {}
    out["ablation_table"] = [
        {"role": role, "system_id": n, "run_id": r["run_id"], "heads": r["heads"], "seed": r["seed"],
         "candidate_sha256": hashes.get(n), "ndcg@10": pa["metrics"]["ndcg@10"].get(n), "macro_f1": pc_f1.get(n),
         "head2_accuracy": h2_acc.get(n)}
        for role, n in roles if n and (r := used.get(names.get(n, n)))]
    out["lambda_sensitivity"] = {"metric": metric, "rows": table, "selected": b5_sid, "grid": choice["grid"]}
    out["selections"] = {"lambdas": {**choice, "system_id": b5_sid}}
    out["rows"] = result_rows(rows)
    out["pending"] = pending
    out["limitations"] = limitations
    return out


def _root(paths: list[Path]) -> Path:
    root = Path(os.path.commonpath([p.resolve() for p in paths]))
    return root if root.is_dir() and not (root / "run.json").is_file() else root.parent


def b5(cfg_path: Path, experiments: Path, *, tracker: str | None = None, argv: list[str] | None = None) -> Path:
    cfg = load_config(cfg_path)
    eval_cfg = load_config(cfg["evaluation_config"])
    data = load_eval_data(cfg, SPLIT, Path(eval_cfg["frozen_ledger"]))
    plans = [Path(cfg["runs"][k]) for k in ("pilot_plan", "b5_plan") if cfg["runs"].get(k)]
    states = [Path(cfg["runs"]["constraint_states"])] if cfg["runs"].get("constraint_states") else []
    root = _root([p.parent for p in plans] + states)
    hardware = probe()
    ctx = RunContext.start(experiments_root=experiments, capability="eval", name="b5-validation-report",
                           seed=int(cfg["seed"]), config=cfg, config_file=str(cfg_path), tracker=tracker or "none",
                           hardware=hardware, command=[sys.executable, "-m", __spec__.name, *(argv or [])])
    sources, categories = b2.breakdown_inputs(cfg, data)
    out = b5_reports(cfg, cfg_path, data, root=root, hardware=hardware, sources=sources, categories=categories)
    ctx.run_dir.mkdir(parents=True, exist_ok=True)
    comparisons = [c for r in out.values() if isinstance(r, dict) and r.get("protocol") in ("P-A", "P-C")
                   for c in r["comparisons"]]
    (ctx.run_dir / "comparisons.md").write_text(render_comparisons(comparisons) if comparisons else "")
    ctx.record.update(split_manifest_sha256=data.split_manifest_sha256, splits_read=data.splits_read,
                      selections=out["selections"], pending=out["pending"], rows=out["rows"],
                      per_query_outputs={r["system_id"]: r["per_query_path"] for r in out["rows"]})
    return ctx.finish(outcome="success", metrics=out)


# --- freeze ---------------------------------------------------------------------------------------------------

def freeze(cfg_path: Path, experiments: Path, *, approved_by: str | None, system: str = "B4",
           argv: list[str] | None = None) -> Path:
    """The B4 or B5 hand-off record: artifact_id, MANIFEST.json SHA-256, heads, selection reasons (E04-REQ-49,
    REQ-66, INV-24). B4 also names its pool run (rerank_k)."""
    if not approved_by:
        raise PermissionError(f"the owner freezes {system}: pass --approved-by <owner> (E04-REQ-49, REQ-66, INV-24)")
    cfg = load_config(cfg_path)
    runs = cfg["runs"]
    pool = runs.get(f"{system}_pool")
    if system == "B4" and not (runs.get("B4") and pool):
        raise ValueError("runs.B4 and runs.B4_pool must name the selected training run and its pool run")
    if not runs.get(system):
        raise ValueError(f"runs.{system} must name the selected training run")
    art, manifest = load_teacher_manifest(cfg)
    if system == "B5" and sorted(manifest["heads"]) != sorted(tr.HEAD_NAMES):
        raise ValueError(f"{art}: heads {manifest['heads']} are not the three B5 heads {list(tr.HEAD_NAMES)}")
    train_rec = _record(Path(runs[system]))
    pool_rec = _record(Path(pool)) if pool else None
    for rec in filter(None, (train_rec, pool_rec)):
        if rec.get("model_artifact_id") != manifest["artifact_id"]:
            raise ValueError(f"run {rec['run_id']} holds {rec.get('model_artifact_id')}, not {manifest['artifact_id']}")
    for reason in (manifest.get("selection_reason"), *([pool_rec["selection_reason"]] if pool_rec else [])):
        check_selection_reason(reason)
    ctx = RunContext.start(experiments_root=experiments, capability="reranker", name=f"{system.lower()}-freeze",
                           seed=int(train_rec["seed"]), config=cfg, config_file=str(cfg_path), tracker="none",
                           hardware=probe(), command=[sys.executable, "-m", __spec__.name, *(argv or [])])
    ctx.record.update(artifact_id=manifest["artifact_id"], manifest_sha256=sha256_file(art / "MANIFEST.json"),
                      model_dir=str(art), selection_reason=manifest["selection_reason"],
                      selected_checkpoint=train_rec["selected_checkpoint"], train_run_id=train_rec["run_id"],
                      split_manifest_sha256=manifest["split_manifest_sha256"],
                      serialization_version=manifest["serialization_version"], heads=manifest["heads"],
                      base_checkpoint_revision=manifest["base_checkpoint"]["revision"], frozen_by=approved_by,
                      per_query_outputs=train_rec["per_query_outputs"],
                      validation_metrics={"P-A": train_rec.get("validation_metrics"),
                                          **({"P-B rerank_k": pool_rec.get("validation_metrics")} if pool_rec else {})})
    if pool_rec:
        ctx.record.update(rerank_k=pool_rec["rerank_k"], rerank_k_reason=pool_rec["selection_reason"],
                          pool_run_id=pool_rec["run_id"])
    return ctx.finish(outcome="success")


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["pool", "report", "b5", "freeze"])
    parser.add_argument("--system", choices=["B4", "B5"], default="B4", help="freeze: the frozen system")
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
        elif args.command == "b5":
            path = b5(args.config, args.experiments, tracker=args.tracker, argv=argv)
        else:
            path = freeze(args.config, args.experiments, approved_by=args.approved_by, system=args.system, argv=argv)
    except (PermissionError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"run record: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
