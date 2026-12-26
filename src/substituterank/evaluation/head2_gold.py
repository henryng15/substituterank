"""Head 2 on the B5 clean-label gold pairs, beside the rule evaluator (docs/plans/B5_CLEAN_LABEL_PLAN.md).

Usage (device-agnostic; validation pairs only):
  python -m substituterank.evaluation.head2_gold --gold data/processed/clean_labels/gold.jsonl \
      [--model models/<artifact>] [--device auto] [--batch-size 32] [--data-config configs/data.yaml]

The gold file is `clean_labels build` output: pairs both labellers agree on, with `label` and the rules-v1 pair
state `weak_label` (null when the rule parser finds no hard constraint). Head 2 predicts the arg-max of its
probabilities over the checkpoint's own serialization (manifest `serialization_fields`). The rule baseline maps a
null weak label to satisfied: the rules let that product through. Without `--model` only the rule baseline is
reported. Accuracy is Micro-F1 over the three states.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from substituterank.common.config import load_config
from substituterank.common.hardware import probe
from substituterank.common.run_record import RunContext
from substituterank.constraints.challenge import read_jsonl
from substituterank.evaluation.classification import classification_metrics
from substituterank.models.multitask_ranker import CONSTRAINT_ORDER
from substituterank.retrieval.manifests import read_manifest, sha256_file


def _metrics(gold: list[str], pred: list[str]) -> dict[str, Any]:
    m = classification_metrics(gold, pred, CONSTRAINT_ORDER)
    return {**m, "accuracy": m["micro_f1"]}


def gold_report(gold: list[dict], head2: list[str] | None) -> dict[str, Any]:
    """Rule baseline (and Head 2 when given) against the gold labels."""
    labels = [g["label"] for g in gold]
    out = {"n_pairs": len(gold), "n_queries": len({g["query_id"] for g in gold}),
           "gold_counts": dict(Counter(labels)), "n_rule_parsed": sum(g["weak_label"] is not None for g in gold),
           "rules": _metrics(labels, [g["weak_label"] or "satisfied" for g in gold])}
    if head2 is not None:
        out["head2"] = _metrics(labels, head2)
    return out


def head2_predictions(model: Any, tokenizer: Any, gold: list[dict], texts: dict[str, str], *, max_len: int,
                      batch_size: int, device: Any) -> list[str]:
    from substituterank.models.cross_encoder import batched

    if missing := sorted({g["product_id"] for g in gold} - set(texts)):
        raise ValueError(f"gold product(s) {missing[:5]} have no US catalog text")
    probs = batched(lambda inputs: model.outputs(inputs)["constraint"], model, tokenizer, [g["query"] for g in gold],
                    [texts[g["product_id"]] for g in gold], max_len, batch_size, device)
    return [CONSTRAINT_ORDER[i] for i in probs.argmax(axis=1)]


def run(gold_path: Path, model_dir: Path | None, *, device: str, batch_size: int, data_config: Path,
        experiments: Path, argv: list[str]) -> Path:
    gold = read_jsonl(gold_path)
    cfg = {"gold": str(gold_path), "model": str(model_dir) if model_dir else None, "device": device,
           "batch_size": batch_size, "data_config": str(data_config)}
    ctx = RunContext.start(experiments_root=experiments, capability="eval", name="head2-gold", seed=13, config=cfg,
                           config_file=None, tracker="none", hardware=probe(),
                           command=[sys.executable, "-m", __spec__.name, *argv])
    head2 = None
    if model_dir:
        from transformers import AutoTokenizer

        from substituterank.models.cross_encoder import product_texts, resolve_device
        from substituterank.models.multitask_ranker import MultiTaskRanker

        manifest = read_manifest(model_dir)
        if "constraint" not in manifest["heads"]:
            raise ValueError(f"{model_dir}: heads {manifest['heads']} hold no constraint head")
        data = load_config(data_config)
        texts = product_texts(Path(data.get("processed_dir", "data/processed")), data["serialization"]["version"],
                              list(manifest["serialization_fields"]), ids={g["product_id"] for g in gold})
        dev = resolve_device(device)
        model = MultiTaskRanker.load(model_dir).to(dev)
        head2 = head2_predictions(model, AutoTokenizer.from_pretrained(str(model_dir)), gold, texts,
                                  max_len=int(manifest["max_seq_len"]), batch_size=batch_size, device=dev)
        ctx.record.update(model_artifact_id=manifest.get("artifact_id"), model_run_id=manifest.get("run_id"),
                          serialization_fields=manifest["serialization_fields"], device=str(dev))
    metrics = gold_report(gold, head2)
    ctx.record.update(splits_read=["validation"], gold_file=str(gold_path), gold_sha256=sha256_file(gold_path),
                      evidence_label="IMPLEMENTED_UNVERIFIED",
                      note="LLM gold labels (two labellers agree); preliminary until the owner audit")
    run_dir = ctx.finish(outcome="success", metrics=metrics)
    summary = {k: round(metrics[k]["accuracy"], 4) for k in ("rules", "head2") if k in metrics}
    print(f"head 2 gold: {metrics['n_pairs']} pairs, accuracy {summary}\nrun record: {run_dir}")
    return run_dir


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--gold", type=Path, required=True)
    parser.add_argument("--model", type=Path, default=None)
    parser.add_argument("--device", default="auto")
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--data-config", type=Path, default=Path("configs/data.yaml"))
    parser.add_argument("--experiments", type=Path, default=Path("experiments"))
    args = parser.parse_args(argv)
    run(args.gold, args.model, device=args.device, batch_size=args.batch_size, data_config=args.data_config,
        experiments=args.experiments, argv=argv)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
