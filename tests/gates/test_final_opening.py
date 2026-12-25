"""E02-REQ-103 … REQ-107 (INV-3, INV-4, AD-7): the final freeze record, the pre-flight and the single opening,
on the `final_tiny` fixture (tests/final_fixture.py). Fixture splits only; no real test split is read here."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import pytest

from substituterank.common.config import config_sha256
from substituterank.evaluation import final_eval as fe
from substituterank.evaluation import final_report as fr
from substituterank.evaluation import final_tables as ft
from substituterank.evaluation.guard import FrozenSplitError
from tests.final_fixture import SYSTEMS, final_config, opening_workspace, stub_runners

pytestmark = [pytest.mark.gate, pytest.mark.fixture]


@pytest.fixture(scope="module")
def ws(tmp_path_factory: pytest.TempPathFactory) -> dict:
    return opening_workspace(tmp_path_factory.mktemp("final_tiny"))


def _ready(ws: dict, tmp: Path) -> tuple[Path, Path, Path]:
    cfg = final_config(ws, tmp)
    exp = tmp / "experiments"
    return cfg, fe.freeze(cfg, exp, approved_by="owner"), fe.leakage(cfg, exp)


def _ledger(tmp: Path) -> list[dict]:
    path = tmp / "frozen-openings.jsonl"
    return [json.loads(x) for x in path.read_text().splitlines()] if path.is_file() else []


def _no_labels(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*_a, **_k):
        raise AssertionError("a test split was loaded")
    monkeypatch.setattr(fe, "load_eval_data", refuse)


def _open(cfg: Path, freeze: Path, leakage: Path, ws: dict, tmp: Path) -> Path:
    return fe.open_tests(cfg, freeze, leakage, tmp / "experiments", frozen_evaluation=True, approved_by="owner",
                         runners=stub_runners(ws))


def test_freeze_record_fields(ws, tmp_path):
    cfg = final_config(ws, tmp_path)
    with pytest.raises(fe.FinalRefused, match="approved-by"):
        fe.freeze(cfg, tmp_path / "experiments", approved_by=None)
    record = json.loads(fe.freeze(cfg, tmp_path / "experiments", approved_by="owner").read_text())
    assert [s["system_id"] for s in record["systems"]] == SYSTEMS
    split_hash = json.loads((Path(ws["base"]["data_config"]).parent / "processed" / "splits" / "MANIFEST.json")
                            .read_text())["split_manifest_sha256"]
    for s in record["systems"]:
        assert len(s["config_sha256"]) == 64 and s["split_manifest_sha256"] == split_hash
        assert s["model_artifact_ids"] or s["index_ids"]
        for a in s["artifacts"]:
            assert hashlib.sha256(Path(a["manifest"]).read_bytes()).hexdigest() == a["manifest_sha256"]
    by = {s["system_id"]: s for s in record["systems"]}
    assert by["B0"]["index_ids"] and not by["B0"]["model_artifact_ids"]
    assert {"fx-student", "fx-teacher", "fx-calibrator"} <= set(by["B8"]["model_artifact_ids"])
    body = {k: v for k, v in record.items() if k != "config_sha256"}
    assert record["config_sha256"] == config_sha256(body) and record["frozen_by"] == "owner"


def test_preflight_missing_artifact_stops(ws, tmp_path, monkeypatch):
    cfg, freeze, leakage = _ready(ws, tmp_path)
    manifest = ws["student_manifest"]
    saved = manifest.read_bytes()
    manifest.unlink()
    try:
        _no_labels(monkeypatch)
        with pytest.raises(fe.FinalRefused, match=rf"B8: missing {manifest}"):
            _open(cfg, freeze, leakage, ws, tmp_path)
    finally:
        manifest.write_bytes(saved)
    assert _ledger(tmp_path) == []


def test_preflight_leakage_must_pass(ws, tmp_path, monkeypatch):
    cfg, freeze, leakage = _ready(ws, tmp_path)
    assert json.loads(leakage.read_text())["status"] == "passed"
    failed = tmp_path / "leakage-failed.json"
    failed.write_text(json.dumps({**json.loads(leakage.read_text()), "status": "failed", "error": "query 5 in train"}))
    _no_labels(monkeypatch)
    for path, match in ((failed, "leakage check: status 'failed'"), (tmp_path / "absent.json", "leakage check: no status")):
        with pytest.raises(fe.FinalRefused, match=match):
            _open(cfg, freeze, path, ws, tmp_path)
    assert _ledger(tmp_path) == []


def test_opening_needs_flag_and_owner(ws, tmp_path):
    cfg, freeze, leakage = _ready(ws, tmp_path)
    for flag, owner in ((False, "owner"), (True, None)):
        with pytest.raises(fe.FinalRefused, match="frozen-evaluation"):
            fe.open_tests(cfg, freeze, leakage, tmp_path / "experiments", frozen_evaluation=flag, approved_by=owner)
    assert _ledger(tmp_path) == []


def test_opening_evaluates_every_frozen_system(ws, tmp_path):
    cfg, freeze, leakage = _ready(ws, tmp_path)
    run = _open(cfg, freeze, leakage, ws, tmp_path)
    for sid in SYSTEMS:
        splits = {p.stem.split("-", 2)[2] for p in (run / "per_query" / sid).glob("*.jsonl")}
        assert {"test_official", "test_unseen_product"} <= splits, sid
    frozen_hash = json.loads(freeze.read_text())["config_sha256"]
    tests = [x for x in _ledger(tmp_path) if x["split"] in fe.TEST_SPLITS]
    assert sorted(x["split"] for x in tests) == ["test_official", "test_unseen_product"]
    assert {x["config_sha256"] for x in tests} == {frozen_hash} and not any(x["repeat"] for x in tests)
    record = json.loads((run / "run.json").read_text())
    assert record["frozen_evaluation"] is True and record["config_sha256"] == frozen_hash
    assert {x["split"] for x in record["frozen_openings"]} == {*fe.TEST_SPLITS, "challenge"}
    assert "fx-student" in record["model_artifact_ids"] and record["index_ids"]
    line = json.loads((run / "per_query" / "B8" / "P-A-test_official.jsonl").read_text().splitlines()[0])
    assert {"source_bucket", "category", "metrics"} <= set(line) and "ndcg@10" in line["metrics"]   # E07 Q3
    refrozen = fe.freeze(cfg, tmp_path / "experiments2", approved_by="owner-2")   # a new freeze: a new hash
    assert json.loads(refrozen.read_text())["config_sha256"] != frozen_hash
    with pytest.raises(FrozenSplitError, match="already opened"):
        _open(cfg, refrozen, leakage, ws, tmp_path)


def test_protocols_at_opening(ws, tmp_path):
    cfg, freeze, leakage = _ready(ws, tmp_path)
    exp = tmp_path / "experiments"
    before = {p: p.read_bytes() for p in exp.glob("*/metrics.json")}
    run = _open(cfg, freeze, leakage, ws, tmp_path)
    reports = json.loads((run / "metrics.json").read_text())
    splits = {k: r["split"] for k, r in reports.items()}
    assert splits == {"P-A": "test_official", "P-B": "test_official", "P-C": "test_official",
                      "P-E": "test_unseen_product", "P-D": "challenge", "P-A/B-A0": "test_official"}
    challenge = json.loads(ws["challenge"].read_text())["sha256"]
    assert reports["P-D"]["challenge_freeze_sha256"] == challenge
    assert sorted(reports["P-C"]["systems"]) == ["B4", "B8"] and reports["P-A/B-A0"]["comparable_to"]
    for r in reports.values():
        assert r["run_ids"] == [run.name] and r["evidence_label"] == "MEASURED"
    assert {p: p.read_bytes() for p in before} == before   # no other report rewritten
    ft.tables(cfg, run, exp)   # tables read files only: the ledger keeps its two test lines
    assert len([x for x in _ledger(tmp_path) if x["split"] in fe.TEST_SPLITS]) == 2
    e07 = fr.Build(Path("."), {"experiments": str(exp), "systems": [run.name]}, tmp_path)
    assert e07.check_test_numbers()["run_id"] == run.name   # E07 story 2 reads it as the single opening
    assert all(json.loads(p.read_text()).get("split") != "validation" for p in exp.glob("*/metrics.json"))


def test_student_only_b8_needs_no_teacher(tmp_path):
    """D-037: B8 frozen as the student alone lists the student and its calibrator; B4 still needs its teacher."""
    cfg = {"bm25": {"index_id": "bm"}, "dense": {"index_id": "dn", "artifact_id": "bi"}, "indexes_dir": "ix",
           "models_dir": "md", "rerank": {"student_dir": "md/st", "teacher_dir": None,
                                          "cascade": {"calibrator_dir": "md/cal"}}}
    paths = [str(p) for _, p in fe.manifest_paths("B8", cfg, "B8")]
    assert paths[-2:] == ["md/st/MANIFEST.json", "md/cal/MANIFEST.json"] and not any("teacher" in p for p in paths)
    with pytest.raises(fe.FinalRefused, match="teacher_dir"):
        fe.manifest_paths("B4", {**cfg, "rerank": {"teacher_dir": None}}, "B4")


def test_attribute_store_pinned_in_freeze(ws, tmp_path):
    """B6-rules serves with the CT-07 store, which has no manifest: the freeze pins its SHA-256 and the pre-flight
    refuses a rebuilt or missing store before any test read."""
    import yaml

    from substituterank.common.config import load_config

    store = tmp_path / "rules.parquet"
    store.write_bytes(b"store v0")
    b6 = tmp_path / "b6_rules.yaml"
    b6.write_text(yaml.safe_dump({**yaml.safe_load(Path(ws["configs"]["B4"]).read_text()),
                                  "constraints": {"attribute_store": str(store), "violation_policy": "filter"}}))
    cfg_path = final_config(ws, tmp_path, systems=[{"system_id": "B6-rules", "config": str(b6), "request": "B6-rules"}])
    exp = tmp_path / "experiments"
    freeze, leakage = fe.freeze(cfg_path, exp, approved_by="owner"), fe.leakage(cfg_path, exp)
    entry = json.loads(freeze.read_text())["systems"][0]
    assert entry["data_files"] == [{"kind": "attribute_store", "path": str(store),
                                    "sha256": hashlib.sha256(b"store v0").hexdigest()}]
    cfg = load_config(cfg_path)
    fe.preflight(cfg, freeze, leakage)
    store.write_bytes(b"store v1")                          # rebuilt after the freeze
    with pytest.raises(fe.FinalRefused, match="changed after the freeze"):
        fe.preflight(cfg, freeze, leakage)
    store.unlink()
    with pytest.raises(fe.FinalRefused, match="missing or changed"):
        fe.preflight(cfg, freeze, leakage)


def test_opening_holds_one_system_at_a_time(ws, tmp_path, monkeypatch):
    """A 19 GB host fits one real pipeline: every system loads once before the first test read and is freed
    before the next loads; after the opening each system loads again, is evaluated and is freed."""
    import gc
    import weakref

    events, alive = [], weakref.WeakSet()
    real_make, real_load = fe.make_runner, fe.load_eval_data

    def make(entry, device=None):
        gc.collect()
        events.append(("load", entry["system_id"], len(alive)))
        runner = real_make(entry, device)
        alive.add(runner)
        return runner

    def load(*a, **k):
        events.append(("open", None, None))
        return real_load(*a, **k)

    monkeypatch.setattr(fe, "make_runner", make)
    monkeypatch.setattr(fe, "load_eval_data", load)
    cfg, freeze, leakage = _ready(ws, tmp_path)
    _open(cfg, freeze, leakage, ws, tmp_path)
    first_open = next(i for i, e in enumerate(events) if e[0] == "open")
    built = [e[1] for e in events if e[0] == "load"]
    stubbed = set(stub_runners(ws))
    expected = [s for s in SYSTEMS if s not in stubbed]
    assert built == expected * 2                                  # a load check, then the evaluation load
    assert [e[1] for e in events[:first_open]] == expected       # every check before any test read
    assert all(n == 0 for kind, _, n in events if kind == "load")  # nothing else alive when one loads


def test_kept_lines_give_the_same_reports(ws, tmp_path):
    """The opening keeps only report fields in memory; on the fixture opening the reports rebuilt from the full
    CT-12 files equal the ones it wrote."""
    run = _open(*_ready(ws, tmp_path), ws, tmp_path)
    for path in sorted((run / "per_query").glob("*/*.jsonl")):
        protocol = path.name.split("-test")[0].split("-challenge")[0]
        full = [json.loads(x) for x in path.read_text().splitlines()]
        small = fe.kept(protocol, full)
        if protocol == "P-C":
            assert ft.pc_metrics(small) == ft.pc_metrics(full)
        else:
            names = {n for ln in full for n in ln.get("metrics", {})}
            assert {n: ft._mean(small, n) for n in names} == {n: ft._mean(full, n) for n in names}
            assert [ln["query_id"] for ln in small] == [ln["query_id"] for ln in full]


def test_opening_across_sessions_equals_one_run(ws, tmp_path):
    """A GPU session has a time limit: runs over some systems or protocols end `partial` without reports, and can
    run side by side; a run resumed from all of them evaluates the rest and writes the same reports as one run.
    A changed file of a finished system, or two runs that disagree, refuse."""
    cfg, freeze, leakage = _ready(ws, tmp_path)
    exp = tmp_path / "experiments"

    def run(**kw) -> Path:
        return fe.open_tests(cfg, freeze, leakage, exp, frozen_evaluation=True, approved_by="owner",
                             runners=stub_runners(ws), **kw)

    def same(r: Path) -> str:  # run id, ledger times and the free-disk probe differ between runs, nothing else may
        def drop(x):
            if isinstance(x, dict):
                return {k: drop(v) for k, v in x.items() if k != "hardware"}
            return [drop(v) for v in x] if isinstance(x, list) else x
        text = json.dumps(drop(json.loads((r / "metrics.json").read_text())), sort_keys=True)
        return re.sub(r"\d{4}-\d\d-\d\dT[\d:]+\+00:00", "TIME", text.replace(r.name, "RUN"))

    whole = run()
    for kw, match in (({"systems": ["B9"]}, "not served"), ({"protocols": ["P-Z"]}, "not a protocol")):
        with pytest.raises(fe.FinalRefused, match=match):
            run(**kw)
    first, rest = SYSTEMS[:2], SYSTEMS[2:]
    a = run(systems=first)
    b = run(systems=rest[:1], protocols=["P-B"])   # side by side: one system's protocols split over two runs
    c = run(systems=rest[:1], protocols=["P-A", "P-C", "P-D", "P-E"])
    assert json.loads((a / "run.json").read_text())["outcome"] == "partial"
    assert json.loads((b / "metrics.json").read_text())["protocols_done"] == {rest[0]: ["P-B"]}
    merged = run(resume=[a, b, c])
    record = json.loads((merged / "run.json").read_text())
    assert record["outcome"] == "success" and record["resumed_systems"] == sorted([*first, rest[0]])
    assert record["evaluated_systems"] == rest[1:]
    assert same(merged) == same(whole)
    assert json.loads((merged / "per_query" / rest[1] / fe.DONE_FILE).read_text())["resumed"] == []
    assert record["evaluated_in"][rest[0]] == {"P-B": b.name, **{p: c.name for p in ("P-A", "P-C", "P-D", "P-E")}}
    assert set(record["evaluated_in"][rest[1]].values()) == {merged.name}
    victim = next((a / "per_query" / first[0]).glob("*.jsonl"))
    saved = victim.read_text()
    victim.write_text(saved + "\n{}\n")
    with pytest.raises(fe.FinalRefused, match="changed after its system finished"):
        run(resume=[a])
    victim.write_text(saved)
    other = run(systems=rest[:1], protocols=["P-B"])
    line = (other / "per_query" / rest[0] / "P-B-test_official.jsonl")
    line.write_text(line.read_text().replace('"rank": 1', '"rank": 0', 1))
    done = other / "per_query" / rest[0] / fe.DONE_FILE
    mark = json.loads(done.read_text())
    mark["files"]["P-B"] = hashlib.sha256(line.read_bytes()).hexdigest()
    done.write_text(json.dumps(mark))
    with pytest.raises(fe.FinalRefused, match="hold different results"):
        run(resume=[b, other])
