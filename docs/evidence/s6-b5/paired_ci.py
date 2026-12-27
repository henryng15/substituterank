"""B5 vs B4 on validation: P-A nDCG@10 and P-C Macro-F1 with paired bootstrap CIs (whole-query resamples).

Usage: uv run python docs/evidence/s6-b5/paired_ci.py B5_RUN_DIR [B5_RUN_DIR ...] > paired_ci.json
Reads only validation per-query files the training runs wrote; settings from configs/evaluation.yaml.
"""
import json
import sys
from pathlib import Path

from substituterank.common.config import load_config
from substituterank.evaluation.bootstrap import paired_bootstrap, paired_f1_bootstrap
from substituterank.evaluation.classification import ESCI
from substituterank.evaluation.eval_data import load_eval_data
from substituterank.evaluation.protocols import judged_lists
from substituterank.evaluation.ranking import evaluate_ranking

B4 = Path("experiments/20261222-151059-compute-runpod-teacher-full-s13/pod/experiments/"
          "20261222-151619-reranker-teacher-esci-rank-full-full-s13")
LABELS = ["E", "S", "C", "I"]  # esci_probs order in the per-query files (model_manifest.label_order)

ecfg = load_config("configs/evaluation.yaml")
data = load_eval_data(load_config("configs/retrieval.yaml"), "validation", Path(ecfg["frozen_ledger"]))
n, seed = int(ecfg["n_resamples"]), int(ecfg["bootstrap_seed"])
judg = judged_lists(data.judgments, data.query_ids, "small_version")
gold = data.judgments[(data.judgments["large_version"] == 1) & (data.judgments["product_locale"] == "us")]
gold = gold.sort_values(["query_id", "product_id"])
gold_q = gold.groupby("query_id", sort=True)["esci_label"].apply(list).to_dict()


def pa(run):
    lines = [json.loads(x) for x in open(run / "per_query/P-A-validation.jsonl")]
    r = evaluate_ranking(lines, judg, ecfg)
    return r["metrics"]["ndcg@10"], {q: m["ndcg@10"] for q, m in r["per_query"].items() if m.get("ndcg@10") is not None}


def pc(run):
    probs = {(ln["query_id"], it["product_id"]): it["esci_probs"]
             for ln in map(json.loads, open(run / "per_query/P-C-validation.jsonl")) for it in ln["ranked"]}
    pred = {}
    for q, p in zip(gold["query_id"], gold["product_id"]):
        v = probs[(q, p)]
        pred.setdefault(q, []).append(LABELS[max(range(4), key=v.__getitem__)])
    return pred


b4_nd, b4_pq = pa(B4)
b4_pc = pc(B4)
out = {"settings": {"n_resamples": n, "bootstrap_seed": seed, "b4_run": str(B4)}, "B4 ndcg@10": b4_nd}
for arg in sys.argv[1:]:
    run = Path(arg)
    nd, pq = pa(run)
    common = sorted(set(pq) & set(b4_pq))
    ra = paired_bootstrap({q: pq[q] for q in common}, {q: b4_pq[q] for q in common}, n_resamples=n, seed=seed)
    rc = paired_f1_bootstrap(gold_q, pc(run), b4_pc, ESCI, n_resamples=n, seed=seed)
    out[run.name] = {"P-A ndcg@10": {k: ra[k] for k in ("n_queries", "mean_a", "mean_b", "delta", "ci95_low", "ci95_high")},
                     "P-C macro_f1": {k: rc[k] for k in ("n_queries", "mean_a", "mean_b", "delta", "ci95_low", "ci95_high")}}
print(json.dumps(out, indent=1))
