"""Time one frozen system on 50 validation queries, the way the S6 opening calls it (no test split read).

usage: python time_system.py <freeze.json> <system_id> <out.json>
"""
import json
import random
import sys
import time
from pathlib import Path

import resource

from substituterank.common.config import load_config
from substituterank.evaluation.eval_data import load_eval_data
from substituterank.evaluation.final_eval import make_runner
from substituterank.evaluation.protocols import judged_lists

freeze_path, sid, out_path = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
record = json.loads(freeze_path.read_text())
entry = next(s for s in record["systems"] if s["system_id"] == sid)
cfg = load_config(Path("configs/final.yaml"))
eval_cfg = load_config(cfg["evaluation_config"])
val = load_eval_data(cfg, "validation", Path(eval_cfg["frozen_ledger"]))
qids = sorted(random.Random(13).sample(sorted(val.query_ids), 51))
small = judged_lists(val.judgments, qids, "small_version")
large_rows = val.judgments[(val.judgments["large_version"] == 1) & (val.judgments["product_locale"] == "us")]
large = {q: list(g["product_id"]) for q, g in large_rows[large_rows["query_id"].isin(qids)].groupby("query_id")}

t0 = time.perf_counter()
runner = make_runner(entry)
load_s = time.perf_counter() - t0
pipe = getattr(runner, "pipeline", None)
refused = dict(pipe.refused) if pipe is not None else {}
head_device = str(getattr(getattr(runner, "head", None), "device", None))
print("refused", refused, "head device", head_device, flush=True)
if refused:
    sys.exit(f"{sid}: refused stages {refused}")

warm, timed = qids[0], qids[1:]
runner.rank(val.queries[warm], sorted(small[warm]), len(small[warm]))
times = {p: [] for p in runner.protocols if p in ("P-A", "P-B", "P-C")}
for q in timed:
    text = val.queries[q]
    if "P-A" in times:
        c = sorted(small[q]); t = time.perf_counter(); runner.rank(text, c, len(c)); times["P-A"].append(time.perf_counter() - t)
    if "P-B" in times:
        t = time.perf_counter(); runner.rank(text, None, int(cfg["top_k"])); times["P-B"].append(time.perf_counter() - t)
    if "P-C" in times and large.get(q):
        t = time.perf_counter(); runner.esci(text, large[q]); times["P-C"].append(time.perf_counter() - t)

res = {"system_id": sid, "load_s": round(load_s, 1), "n_queries": len(timed), "protocols": runner.protocols,
       "mean_s": {p: round(sum(v) / len(v), 4) for p, v in times.items() if v},
       "p95_s": {p: round(sorted(v)[int(0.95 * (len(v) - 1))], 4) for p, v in times.items() if v},
       "mean_small_candidates": round(sum(len(small[q]) for q in timed) / len(timed), 1),
       "mean_large_candidates": round(sum(len(large.get(q, [])) for q in timed) / len(timed), 1),
       "refused": refused, "head_device": head_device, "peak_rss_gb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6, 1)}
out_path.write_text(json.dumps(res, indent=2) + "\n")
print(json.dumps(res))
