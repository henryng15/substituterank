"""E07-REQ-26 … REQ-46, REQ-49, REQ-50: the technical report traces every number to its raw outputs (report-mini)."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest

from substituterank.evaluation.protocols import read_per_query
from tests import report_fixture as rf

pytestmark = pytest.mark.gate
A, B, FIVE = "a" * 64, "b" * 64, "5" * 64
TEMPLATE_LABELS = ["Question", "Systems", "Protocol", "Split manifest hash", "Model and data revisions",
                   "Command and config", "Seeds", "Hardware", "Values (units, n)", "Paired 95% CI",
                   "Per-query paths", "Wins and losses", "Decision", "Limitations"]


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return rf.mini(tmp_path)


@pytest.fixture
def built(repo: Path) -> tuple[Path, dict, str]:
    result = rf.build(repo)
    return repo, result, rf.report(repo)


def _rows(table: str) -> list[list[str]]:
    """Body rows of every Markdown table in `table` (header and separator lines dropped)."""
    lines = [ln for ln in table.splitlines() if ln.startswith("|")]
    body = [ln for i, ln in enumerate(lines) if not ln.startswith("| ---")
            and not (i + 1 < len(lines) and lines[i + 1].startswith("| ---"))]
    return [[c.strip() for c in ln[1:-1].split(" | ")] for ln in body]


def _blocks(text: str) -> list[str]:
    return rf.section(text, "Comparisons").split("\n### ")[1:]


def test_test_numbers_come_from_single_opening(built):
    repo, result, _ = built
    test_numbers = [n for n in result["numbers"] if n["split"] in ("test_official", "test_unseen_product")]
    assert test_numbers and {n["run_id"] for n in test_numbers} == {"fx-final-eval"}
    record = json.loads((repo / "experiments/fx-final-eval/run.json").read_text())
    assert record["frozen_evaluation"] is True
    assert sorted(o["split"] for o in record["frozen_openings"]) == ["test_official", "test_unseen_product"]


def test_second_test_opening_fails_build(repo, capsys):
    rf.add_run(repo, "fx-second-opening", frozen_openings=[
        {"split": "test_official", "config_sha256": A, "run_id": "fx-second-opening", "repeat": True}])
    code, _, err = rf.run(repo, capsys)
    assert code != 0 and "fx-final-eval" in err and "fx-second-opening" in err
    assert not (repo / "docs").exists()


def test_config_hash_mismatch_fails_build(repo, capsys):
    rf.add_run(repo, "fx-hash-mismatch", config_sha256=B, frozen_openings=[], frozen_evaluation=False)
    rf.edit_spec(repo, systems=["fx-final-eval", "fx-hash-mismatch"])
    code, _, err = rf.run(repo, capsys)
    assert code != 0 and "fx-hash-mismatch" in err and A in err and B in err
    assert not (repo / "docs").exists()


def test_frozen_hashes_beside_test_tables(built):
    _, _, text = built
    tables = [t for t in rf.section(text, "Final tables").split("\n### ")[1:]
              if any(r[2].startswith("test_") for r in _rows(t))]
    assert len(tables) == 1
    for table in tables:
        caption = table.split("\n|", 1)[0]
        assert f"config_sha256 `{A}`" in caption and f"split_manifest_sha256 `{FIVE}`" in caption


def test_comparisons_carry_all_template_fields(built):
    _, _, text = built
    blocks = _blocks(text)
    assert len(blocks) == 5
    for block in blocks:
        labels = [row[0] for row in _rows(block)]
        assert labels == TEMPLATE_LABELS, block.splitlines()[0]
        assert all(row[1] for row in _rows(block))


def test_missing_template_field_fails_build(repo, capsys):
    rf.edit_json(repo / "experiments/fx-final-eval/metrics.json",
                 lambda m: m["P-A"]["comparisons"][0].pop("seeds"))
    code, _, err = rf.run(repo, capsys)
    assert code != 0 and "B8 vs B0" in err and "seeds" in err
    assert not (repo / "docs").exists()


def test_every_number_links_raw_outputs(built):
    repo, result, text = built
    out_dir = repo / "docs" / "reports"
    found = rf.cites(text)
    assert found
    for _, run_link, raws in found:
        assert run_link.endswith("/run.json") and (out_dir / run_link).resolve().is_file()
        assert raws and all((out_dir / p).resolve().is_file() for p in raws)
    table = rf.section(text, "Final tables")
    for _, run_link, raws in rf.cites(table):
        run_id = Path(run_link).parent.name
        assert re.search(rf"experiments/{re.escape(run_id)}/per_query/P-[A-E]-\w+\.jsonl$", raws[0])
    provenance = {row[0].strip("`"): row for row in _rows(rf.section(text, "Runs cited"))}
    assert set(provenance) == {n["run_id"] for n in result["numbers"]}
    for row in provenance.values():
        assert len(row) == 8 and all(row)  # run, protocols, split hash, command, config, seed, hardware, label


def test_missing_raw_output_fails_build(repo, capsys):
    (repo / "experiments/fx-final-eval/per_query/P-A-test_official.jsonl").unlink()
    code, _, err = rf.run(repo, capsys)
    assert code != 0
    assert "row-b0-p-a-test-official/ndcg@10" in err and "P-A-test_official.jsonl" in err
    assert not (repo / "docs").exists()


def test_build_prints_linked_number_count(repo, capsys):
    code, out, _ = rf.run(repo, capsys)
    n = len(rf.cites(rf.report(repo)))
    assert code == 0 and n > 0 and f"Linked numbers: {n} of {n}" in out


def test_final_tables_present_with_protocols(built):
    _, _, text = built
    tables = rf.section(text, "Final tables")
    titles = re.findall(r"^### (.+)$", tables, re.MULTILINE)
    assert titles == ["System table (B0–B8)", "Ablations", "Sensitivity"]
    parts = dict(zip(titles, tables.split("\n### ")[1:]))
    systems = [r[0].split("</a>")[-1] for r in _rows(parts["System table (B0–B8)"])]
    assert systems == ["B0", "B1", "B8", "B2", "B3", "B4", "B5", "B6", "B7"]
    ablation = [r[0].split("</a>")[-1] for r in _rows(parts["Ablations"])]
    assert ablation == ["B4-single", "B4-multi", "exp-A", "exp-B", "exp-C", "B2", "B3"]  # metrics.json key order
    knobs = [r[0].split("</a>")[-1] for r in _rows(parts["Sensitivity"])]
    assert len(knobs) == 8 and {"B4 lambda1=0.3", "B6 alpha=0.5", "B6 T=2", "B8 threshold=0.6", "RRF k=60",
                                "B4 rerank K=20", "B4 lambda2=0.5"} <= set(knobs)
    for part in parts.values():
        assert all(re.fullmatch(r"P-[A-E]( \(\w+\))?", r[1]) for r in _rows(part))


def test_cross_protocol_comparison_fails_build(repo, capsys):
    rf.edit_json(repo / "experiments/fx-final-eval/metrics.json",
                 lambda m: m["P-A"]["comparisons"][0].update(protocol="P-B"))
    code, _, err = rf.run(repo, capsys)
    assert code != 0 and "B8 vs B0" in err and "P-A" in err and "P-B" in err


def test_pe_beside_official_test(built):
    repo, _, text = built
    table = rf.section(text, "Final tables").split("\n### ")[1]
    rows = {r[0].split("</a>")[-1]: r for r in _rows(table)}
    for system in ("B0", "B1", "B8"):
        assert rows[system][2] == "test_official"
        (value, _, raws), = rf.cites(rows[system][4])
        assert raws[0].endswith("experiments/fx-final-eval/per_query/P-E-test_unseen_product.jsonl")
        lines = [ln for ln in read_per_query(repo / "experiments/fx-final-eval/per_query/P-E-test_unseen_product.jsonl")
                 if ln["system_id"] == system]
        assert float(value) == pytest.approx(sum(ln["metrics"]["ndcg@10"] for ln in lines) / len(lines), abs=1e-4)


def test_every_comparison_shows_paired_ci(built):
    _, _, text = built
    for block in _blocks(text):
        ci = {r[0]: r[1] for r in _rows(block)}["Paired 95% CI"]
        assert re.search(r"delta \[-?[\d.]+\]", ci) and "ci95_low [" in ci and "ci95_high [" in ci
        assert "paired" in ci and "n_resamples 1000" in ci


def test_single_seed_limitation_stated(built):
    _, _, text = built
    rows = {r[0].split("</a>")[-1]: r for r in _rows(rf.section(text, "Final tables").split("\n### ")[1])}
    assert "single-seed limitation" in rows["B7"][-1]
    assert rows["B8"][-1] == "" and rows["B8"][-2] == "13, 42, 7"


def test_error_analysis_by_category_and_bucket(built):
    repo, _, text = built
    lines = read_per_query(repo / "experiments/fx-final-eval/per_query/P-A-test_official.jsonl")
    analysis = rf.section(text, "Error analysis")
    for field, title in (("category", "By product category"), ("source_bucket", "By query source bucket")):
        table = analysis.split(f"### {title}\n", 1)[1].split("\n### ", 1)[0]
        rows = {(r[0], r[1]): r for r in _rows(table)}
        expected = {(ln[field], ln["system_id"]) for ln in lines}
        assert set(rows) == expected
        for (bucket, system), row in rows.items():
            mine = [ln["metrics"]["ndcg@10"] for ln in lines if ln[field] == bucket and ln["system_id"] == system]
            assert rf.cites(row[2])[0][0] == str(len(mine))
            assert float(rf.cites(row[3])[0][0]) == pytest.approx(sum(mine) / len(mine), abs=1e-4)


def test_published_references_labelled(built):
    _, _, text = built
    for ref in ("0.83", "0.23/0.62", "0.44/0.76", "0.9043"):
        hits = [ln for ln in text.splitlines() if re.search(rf"(?<![\d.]){re.escape(ref)}(?![\d])", ln)]
        assert hits, ref
        assert all("published reference" in ln and "protocol difference" in ln for ln in hits), ref
    assert "published reference" not in rf.section(text, "Final tables")


def test_negative_results_kept(built):
    _, _, text = built
    block = next(b for b in _blocks(text) if b.startswith("B3 vs B2"))
    assert "| Decision | drop (outcome: negative) |" in block
    negative = rf.section(text, "Negative and flat results")
    assert "`fx-b3-train`" in negative and "negative" in negative and "B3 vs B2" in negative
    assert "B4-multi vs B4-single" in negative and "flat" in negative


def test_pareto_plot_with_chosen_config(built):
    repo, _, text = built
    latency = rf.section(text, "Latency and Pareto front (P-F)")
    plot = re.search(r"!\[[^]]*\]\(([^)]+)\)", latency).group(1)
    assert (repo / "docs/reports" / plot).resolve() == (repo / "benchmarks/plots/fx-latency-pareto.svg").resolve()
    rows = {r[0]: r for r in _rows(latency)}
    assert set(rows) == {"teacher-only", "student", "cascade-0.6", "cascade-0.8"}
    assert all(rf.cites(r[1]) and rf.cites(r[2]) for r in rows.values())
    assert rows["cascade-0.8"][-1] == "chosen" and [r[-1] for r in rows.values()].count("chosen") == 1


def test_latency_section_reads_okr8(built):
    _, _, text = built
    latency = rf.section(text, "Latency and Pareto front (P-F)")
    warm = next(ln for ln in latency.splitlines() if ln.startswith("Warm"))
    assert [v for v, _, _ in rf.cites(warm)] == ["40", "180", "260"]
    cold = next(ln for ln in latency.splitlines() if ln.startswith("Cold start"))
    assert [v for v, _, _ in rf.cites(cold)] == ["2,100"] and cold.endswith(" ms")
    assert "p95 180 ms ≤ L 200 ms: meets" in latency
    assert "local CPU, 16 logical CPUs, 19 GB RAM" in latency


@pytest.mark.parametrize("change, reason", [
    (lambda repo: rf.edit_json(repo / "experiments/fx-latency/metrics.json",
                               lambda m: m["rows"][1].update(raw_trace_path="benchmarks/traces/gone/trace.jsonl")),
     "no CT-18 trace"),
    (lambda repo: rf.edit_json(repo / "experiments/fx-latency/run.json",
                               lambda r: r.update(compute={"provider": "runpod", "gpu_type": "x"})),
     "RunPod"),
])
def test_latency_without_trace_or_on_pod_fails(repo, capsys, change, reason):
    change(repo)
    code, _, err = rf.run(repo, capsys)
    assert code != 0 and "latency number" in err and reason in err
    assert not (repo / "docs").exists()


def test_hnsw_point_shows_approximate_recall(repo, capsys):
    def add_hnsw(m, recall=None):
        point = {**m["rows"][1], "label": "student-hnsw",
                 "indexes": {"fx-hnsw": {"index_type": "hnsw", **({"ann_recall": recall} if recall else {})}}}
        m["rows"].append(point)

    metrics = repo / "experiments/fx-latency/metrics.json"
    original = metrics.read_text()
    rf.edit_json(metrics, add_hnsw)
    code, _, err = rf.run(repo, capsys)
    assert code != 0 and "student-hnsw" in err and "ann_recall" in err
    metrics.write_text(original)
    rf.edit_json(metrics, lambda m: add_hnsw(m, {"k": 100, "recall": 0.9712, "n_queries": 50}))
    assert rf.run(repo, capsys)[0] == 0
    rows = {r[0]: r for r in _rows(rf.section(rf.report(repo), "Latency and Pareto front (P-F)"))}
    assert rf.cites(rows["student-hnsw"][3])[0][0] == "0.9712" and "recall@100" in rows["student-hnsw"][3]
    assert rows["student"][3] == "exact"


def test_environment_snapshot_written(built):
    repo, result, _ = built
    snapshot = json.loads((repo / "docs/environment/report-environment.json").read_text())
    assert set(snapshot) == {n["run_id"] for n in result["numbers"]}
    for run_id, env in snapshot.items():
        record = json.loads(next((repo / "experiments").glob(f"**/{run_id}/run.json")).read_text())
        assert env == {"library_versions": record["library_versions"], "hardware": record["hardware"]}


def test_outputs_land_in_d012_locations(repo):
    before = {p for p in repo.rglob("*") if p.is_file()}
    result = rf.build(repo)
    new = {p.relative_to(repo).as_posix() for p in repo.rglob("*") if p.is_file()} - {
        p.relative_to(repo).as_posix() for p in before}
    assert new == {Path(p).relative_to(repo).as_posix() for p in result["outputs"]}
    assert {"docs/reports/technical-report.md", "docs/reports/training-instructions.md",
            "docs/reports/evidence-rows.draft.json", "docs/cards/model-card.md", "docs/cards/data-card.md",
            "docs/environment/report-environment.json"} == new
    assert all(os.path.dirname(p) in ("docs/reports", "docs/cards", "docs/environment") for p in new)


def _campaign(repo: Path) -> None:
    """The fixture's opening as the merge (D-043) of two `partial` sessions, one system each."""
    for name, system, hour in (("fx-s1", "B0", 8), ("fx-s2", "B1", 9)):
        run = rf.add_run(repo, name, outcome="partial", resumed_from=None, frozen_openings=[
            {"split": "test_official", "config_sha256": A, "run_id": name, "repeat": False,
             "time": f"2026-12-20T0{hour}:00:00Z"}])
        (run / "metrics.json").write_text(json.dumps({"protocols_done": {system: ["P-A"]}}))
    rf.edit_json(repo / "experiments/fx-final-eval/run.json",
                 lambda r: r.update(outcome="success", resumed_from=["experiments/fx-s1", "experiments/fx-s2"]))


def test_merged_sessions_count_as_one_opening(repo):
    _campaign(repo)
    result = rf.build(repo)
    assert {n["run_id"] for n in result["numbers"] if n["split"].startswith("test_")} == {"fx-final-eval"}
    opening = rf.section(rf.report(repo), "Frozen test opening")
    assert "fx-s1" in opening and "fx-s2" in opening


@pytest.mark.parametrize("run, change, reason", [
    ("fx-s1", {"outcome": "success"}, "opened"),
    ("fx-s1", {"config_sha256": B}, "opened"),
    ("fx-final-eval", {"resumed_from": ["experiments/fx-s1"]}, "opened"),
    ("fx-final-eval", {"outcome": "partial"}, "opened"),
])
def test_unplanned_openings_still_fail_build(repo, capsys, run, change, reason):
    _campaign(repo)
    rf.edit_json(repo / "experiments" / run / "run.json", lambda r: r.update(change))
    code, _, err = rf.run(repo, capsys)
    assert code != 0 and reason in err and not (repo / "docs").exists()


def test_double_evaluation_across_sessions_fails_build(repo, capsys):
    _campaign(repo)
    (repo / "experiments/fx-s2/metrics.json").write_text(json.dumps({"protocols_done": {"B0": ["P-A"]}}))
    code, _, err = rf.run(repo, capsys)
    assert code != 0 and "B0 P-A" in err


def test_pareto_plot_and_limitations_without_a_plot_file(repo):
    import yaml

    spec = yaml.safe_load((repo / "report.yaml").read_text())
    del spec["latency"]["plot"]
    rf.edit_spec(repo, latency=spec["latency"], limitations=["no constraint layer was served"])
    rf.build(repo)
    assert (repo / "docs/reports/pf-pareto.svg").read_text().startswith("<svg")
    assert "no constraint layer was served" in rf.section(rf.report(repo), "Known limitations and unmet goals")


@pytest.mark.parametrize("argv, capability, want", [
    (["/tmp/x/.venv/bin/python3", "-m", "__main__", "build-b1", "--config", "c.yaml"], "retrieval",
     "uv run python -m substituterank.evaluation.run_baselines build-b1 --config c.yaml"),
    (["/workspace/.venv-pod/bin/python", "-m", "__main__", "--config", "c.yaml"], "retrieval",
     "uv run python -m substituterank.retrieval.train_biencoder --config c.yaml"),
    (["/home/a/repo/src/substituterank/compute/runpod.py", "launch", "--job", "j.yaml"], "compute",
     "uv run python -m substituterank.compute.runpod launch --job j.yaml"),
])
def test_recorded_commands_rerun_from_the_repo_root(argv, capability, want):
    from substituterank.evaluation.final_report import rerun_command

    assert rerun_command(argv, capability) == want
