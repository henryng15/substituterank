import json
from pathlib import Path
from substituterank.common.config import load_config
from substituterank.evaluation.eval_data import load_eval_data
from substituterank.evaluation.protocols import judged_lists
from substituterank.evaluation.ranking import evaluate_ranking
from substituterank.evaluation.bootstrap import paired_bootstrap
cfg = load_config("configs/retrieval.yaml"); ecfg = load_config(cfg["evaluation_config"]) if "evaluation_config" in cfg else load_config("configs/evaluation.yaml")
data = load_eval_data(cfg, "validation", Path(ecfg["frozen_ledger"]))
judg = judged_lists(data.judgments, data.query_ids, "small_version")
def pq(path):
    lines = [json.loads(l) for l in open(path)]
    r = evaluate_ranking(lines, judg, ecfg)
    return r["metrics"]["ndcg@10"], {q: m["ndcg@10"] for q, m in r["per_query"].items() if m.get("ndcg@10") is not None}
ma, a = pq("experiments/20261226-195353-eval-b-a0-validation-s13/per_query/P-A-validation.jsonl")
out = {"B-A0 ndcg@10 (check 0.754368)": ma}
for n, p in [("B0", "experiments/20261226-012508-eval-b0-validation-s13/per_query/P-A-validation.jsonl"), ("B1", "experiments/20261226-012653-eval-b1-validation-s13/per_query/P-A-validation.jsonl")]:
    mb, b = pq(p); c = sorted(set(a) & set(b))
    r = paired_bootstrap({q: a[q] for q in c}, {q: b[q] for q in c}, n_resamples=1000, seed=13)
    out[f"B-A0 - {n}"] = {"mean_b": mb, **{k: r[k] for k in ("n_queries", "delta", "ci95_low", "ci95_high")}}
print(json.dumps(out, indent=1))
