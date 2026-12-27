"""P-D: B5 Head 2 on the frozen challenge set v1 against the unconstrained systems (owner-approved re-read, 2026-12-27).

Usage: uv run python docs/evidence/s6-b5/pd_head2.py B5_RUN_DIR MODEL_DIR [--device cpu]
Scores the 1,288 frozen v1 candidates with the trainer's own `head2_lines`, writes per_query/P-D-challenge.jsonl
into a new run record and grades it as the final tables do (constraint_metrics._summary): a candidate is eligible
unless Head 2's arg-max is `violated` (filter policy). The unconstrained systems keep every candidate eligible.
Delta CIs: whole-item bootstrap of the pooled rate (n_resamples and bootstrap_seed from configs/evaluation.yaml).
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from transformers import AutoTokenizer

from substituterank.common.config import load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.evaluation.protocols import load_challenge_gold
from substituterank.evaluation.constraint_metrics import CONSTRAINT_TYPES
from substituterank.models.cross_encoder import resolve_device
from substituterank.models.multitask_ranker import CONSTRAINT_ORDER, MultiTaskRanker
from substituterank.retrieval.manifests import read_manifest
from substituterank.training import train_reranker as tr
from substituterank.training.constraint_labels import pair_state

FREEZE = Path("data/challenge_sets/v1/FREEZE.json")

ap = argparse.ArgumentParser()
ap.add_argument("run_dir", type=Path)
ap.add_argument("model_dir", type=Path)
ap.add_argument("--device", default="cpu")
args = ap.parse_args()

cfg = load_config(args.run_dir / "config.resolved.yaml")
ecfg = load_config("configs/evaluation.yaml")
manifest = read_manifest(args.model_dir)
ctx = RunContext.start(experiments_root=Path("experiments"), capability="eval", name="pd-head2-challenge-v1",
                       seed=13, config={"b5_run": str(args.run_dir), "model": str(args.model_dir),
                                        "freeze": str(FREEZE), "device": args.device, "policy": "filter"},
                       config_file=None, tracker="none", hardware=probe(),
                       command=[sys.executable, *sys.argv])
dev = resolve_device(args.device)
model = MultiTaskRanker.load(args.model_dir).to(dev)
challenge = tr.challenge_inputs(FREEZE, cfg)
lines = tr.head2_lines(model, AutoTokenizer.from_pretrained(str(args.model_dir)), challenge, cfg, dev, system_id="B5")
pq = ctx.run_dir / "per_query"
pq.mkdir(parents=True, exist_ok=True)
(pq / "P-D-challenge.jsonl").write_text("".join(json.dumps(ln) + "\n" for ln in lines))

items, header = load_challenge_gold(FREEZE)
probs = {(ln["query_id"], it["product_id"]): it["neural_constraint_probs"] for ln in lines for it in ln["ranked"]}
rows = []   # one per candidate: item, type, gold-violated, gold pair state, Head 2 state, gold_eligible
for it in items:
    for c in it["candidates"]:
        states = [g["state"] for g in c["gold_states"]]
        pred = max(CONSTRAINT_ORDER, key=probs[(it["item_id"], c["product_id"])].__getitem__)
        rows.append({"item": it["item_id"], "type": it["constraint_type"], "violated": "violated" in states,
                     "gold": pair_state(states), "pred": pred, "gold_eligible": c.get("gold_eligible")})


def summary(rs):
    elig = [r for r in rs if r["pred"] != "violated"]
    unk = [r for r in rs if r["gold"] == "unknown"]
    excl = [r for r in rs if r["pred"] == "violated"]
    return {"n_results": len(rs), "n_violated": sum(r["violated"] for r in rs),
            "unconstrained_false_eligibility_rate": (sum(r["violated"] for r in rs) / len(rs)) if rs else None,
            "n_eligible": len(elig), "n_false_eligible": sum(r["violated"] for r in elig),
            "false_eligibility_rate": (sum(r["violated"] for r in elig) / len(elig)) if elig else None,
            "n_excluded": len(excl), "n_excluded_gold_eligible": sum(r["gold_eligible"] is True for r in excl),
            "n_gold_unknown": len(unk), "n_detected_unknown": sum(r["pred"] == "unknown" for r in unk),
            "unknown_detection_rate": (sum(r["pred"] == "unknown" for r in unk) / len(unk)) if unk else None,
            "pair_state_accuracy": sum(r["gold"] == r["pred"] for r in rs if r["gold"]) / max(1, sum(bool(r["gold"]) for r in rs))}


ids = sorted({r["item"] for r in rows})
by = {i: [r for r in rows if r["item"] == i] for i in ids}
num_b5 = np.array([sum(r["violated"] for r in by[i] if r["pred"] != "violated") for i in ids], float)
den_b5 = np.array([sum(r["pred"] != "violated" for r in by[i]) for i in ids], float)
num_u = np.array([sum(r["violated"] for r in by[i]) for i in ids], float)
den_u = np.array([len(by[i]) for i in ids], float)
draws = np.random.default_rng(int(ecfg["bootstrap_seed"])).integers(0, len(ids), (int(ecfg["n_resamples"]), len(ids)))
w = np.stack([np.bincount(d, minlength=len(ids)) for d in draws]).astype(float)
delta = (w @ num_b5) / (w @ den_b5) - (w @ num_u) / (w @ den_u)
lo, hi = (float(x) for x in np.percentile(delta, [2.5, 97.5]))
metrics = {"challenge_version": header["challenge_version"], "challenge_freeze_sha256": header["challenge_freeze_sha256"],
           "n_items": len(ids), "overall": summary(rows),
           "per_type": {t: summary([r for r in rows if r["type"] == t]) for t in CONSTRAINT_TYPES},
           "false_eligibility_delta_vs_unconstrained": {
               "delta": float(num_b5.sum() / den_b5.sum() - num_u.sum() / den_u.sum()), "ci95_low": lo, "ci95_high": hi,
               "unit": "challenge item", "n_resamples": int(ecfg["n_resamples"]), "seed": int(ecfg["bootstrap_seed"])}}
ctx.record.update(splits_read=["challenge"], challenge_freeze_sha256=header["challenge_freeze_sha256"],
                  model_artifact_id=manifest.get("artifact_id"), model_run_id=manifest.get("run_id"),
                  per_query_outputs={"B5": str(pq / "P-D-challenge.jsonl")}, evidence_label="MEASURED",
                  note="second read of challenge v1 (owner approval 2026-12-27); rule-parsable constraints only")
run_dir = ctx.finish(outcome="success", metrics=metrics)
o = metrics["overall"]
print(f"P-D v1: false eligibility B5 {o['n_false_eligible']}/{o['n_eligible']} vs unconstrained "
      f"{o['n_violated']}/{o['n_results']}; delta {metrics['false_eligibility_delta_vs_unconstrained']}\nrun record: {run_dir}")
