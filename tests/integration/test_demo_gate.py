"""E07 story 3: the demo gate steps 1 to 5 (BUILD_PLAN.md §4) through the demo script, on `serving-mini` and a copy of
`report-mini` whose frozen rows list the serving-mini artifacts. Step 5 reruns a B0 validation benchmark on the s1
esci_tiny workspace (a subprocess); every value is a fixture value, never a result."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
import yaml

from substituterank.evaluation import demo_gate
from substituterank.evaluation import run_baselines as rb
from tests.api_fixture import ARTIFACTS, break_stage, client
from tests.conftest import REPO_ROOT
from tests.report_fixture import edit_json, mini

pytestmark = pytest.mark.integration

MODELS, INDEXES = ["calibrator-fx-student", "fx-bi-encoder", "fx-student", "fx-teacher"], ["fx-bm25", "fx-flat-ip"]
ROW = "B0 · P-A · nDCG@10"
RESULT = re.compile(r"^\s*(\d+)\. (FX-\d+)  .*$", re.MULTILINE)


def frozen_repo(tmp: Path, models: list[str] = MODELS) -> Path:
    """report-mini whose frozen test rows list `models` and the serving-mini indexes."""
    repo = mini(tmp)

    def ids(data: dict) -> None:
        for rep in data.values():
            rep.update(model_artifact_ids=models, index_ids=INDEXES)

    edit_json(repo / "experiments" / "fx-final-eval" / "metrics.json", ids)
    return repo


@pytest.fixture(scope="module")
def apis(serving_mini: Path, tmp_path_factory: pytest.TempPathFactory) -> dict:
    tmp = tmp_path_factory.mktemp("demo")
    return {"final": client(serving_mini, tmp / "final"), "B0": client(serving_mini, tmp / "b0", system="B0"),
            "B1": client(serving_mini, tmp / "b1", system="B1")}


@pytest.fixture(scope="module")
def repo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return frozen_repo(tmp_path_factory.mktemp("report"))


def step(capsys, n: int, apis: dict, repo: Path) -> tuple[int, str, str]:
    code = demo_gate.run_step(n, apis, repo, repo / "report.yaml")
    out = capsys.readouterr()
    return code, out.out, out.err


def results(out: str, section: str = "final system") -> list[tuple[int, str, str]]:
    """(rank, product ID, line) of the result lines after `section` (up to the excluded list)."""
    body = out.split(section, 1)[1].split("excluded (Violated):", 1)[0]
    return [(int(m.group(1)), m.group(2), m.group(0)) for m in RESULT.finditer(body)]


def line(out: str, pid: str, section: str = "final system") -> str:
    return next(text for _, p, text in results(out, section) if p == pid)


def test_demo_starts_from_frozen_artifacts(apis, repo, capsys):
    code, out, _ = step(capsys, 1, apis, repo)
    assert code == 0
    served = re.search(r"served artifacts \(/health\): (.*)", out).group(1).split(", ")
    frozen = re.search(r"report frozen artifacts: +(.*)", out).group(1).split(", ")
    assert served == frozen == sorted(ARTIFACTS)
    assert out.index("report frozen artifacts") < out.index("step 1:")


def test_artifact_mismatch_stops_demo(apis, tmp_path, capsys):
    repo = frozen_repo(tmp_path, ["calibrator-fx-student", "fx-bi-encoder", "fx-student-v2", "fx-teacher"])
    code, out, err = step(capsys, 1, apis, repo)
    assert code != 0 and "step 1:" not in out and "the demo stops" in err
    assert "fx-student-v2" in out.split("report frozen artifacts")[1]
    assert "fx-student," in out.split("served artifacts (/health):")[1].split("\n")[0]


def test_step1_b0_b1_beside_final_with_states(apis, repo, capsys):
    _, out, _ = step(capsys, 1, apis, repo)
    header = next(ln for ln in out.splitlines() if ln.startswith("rank |"))
    assert [c.strip() for c in header.split("|")[1:]] == ["B0", "B1", "final"]
    rows = [[c.strip() for c in ln.split("|")] for ln in out.splitlines() if re.match(r"^\s+\d+ \|", ln)]
    for name, col in (("B0", 1), ("B1", 2), ("final", 3)):
        assert [r[col] for r in rows if r[col]], name
    assert rows[0][3] == "FX-001"
    final = results(out)
    assert [p for _, p, _ in final] == [r[3] for r in rows if r[3]] and final[0][1] == "FX-001"
    for _, _, text in final:
        assert re.search(r"power_w (Satisfied|Unknown|Violated)", text) and re.search(r"length_m (Satisfied|"
                                                                                     r"Unknown|Violated)", text)


def test_step2_negation_violation_caught(apis, repo, capsys):
    code, out, _ = step(capsys, 2, apis, repo)
    assert code == 0
    assert "feature:ring Violated" in line(out, "FX-005", "excluded (Violated):")
    first = results(out)[0]
    assert first[1] == "FX-006" and "feature:ring Satisfied" in first[2]


def test_step3_missing_attribute_shows_unknown(apis, repo, capsys):
    _, out, _ = step(capsys, 3, apis, repo)
    fx004 = line(out, "FX-004")
    assert "power_w Unknown" in fx004 and "power_w Satisfied" not in fx004
    final = results(out)
    rank = next(r for r, p, _ in final if p == "FX-004")
    satisfied = [r for r, _, text in final if "Unknown" not in text and "Violated" not in text]
    assert satisfied and all(r < rank for r in satisfied)
    assert "Unknown, never Satisfied (INV-13): FX-004 (power_w)" in out


def test_step4_forced_teacher_timeout(serving_mini, repo, tmp_path, capsys):
    timeout = {"final": client(serving_mini, tmp_path, "teacher-timeout")}
    code, out, _ = step(capsys, 4, timeout, repo)
    assert code == 0 and "degraded: teacher_timeout" in out
    assert results(out)[0][1] == "FX-001"


def test_confidence_comes_from_api(apis, repo, capsys):
    _, out, _ = step(capsys, 1, apis, repo)
    body = apis["final"].post("/search", json={"query": demo_gate.Q1}).json()
    api_conf = next(r["confidence"] for r in body["results"] if r["product_id"] == "FX-001")
    assert f"confidence {round(api_conf, 2):.2f} " in line(out, "FX-001")


def test_error_envelope_displayed(serving_mini, repo, tmp_path, capsys, monkeypatch):
    down = {"final": client(serving_mini, tmp_path)}
    break_stage(down["final"], monkeypatch, "retrieval-down")
    message = down["final"].post("/search", json={"query": demo_gate.Q1}).json()["error"]["message"]
    code, out, _ = step(capsys, 3, down, repo)
    assert code != 0 and f"error retrieval_unavailable: {message}" in out
    assert "FX-0" not in out and "final system" not in out


# --- step 5 -------------------------------------------------------------------------------------------------------

def reported_repo(s1_workspace: Path, tmp_path: Path) -> Path:
    """report-mini plus one B0 validation benchmark run on esci_tiny, listed in the B0–B8 table."""
    repo = frozen_repo(tmp_path)
    cfg = yaml.safe_load(s1_workspace.read_text())
    cfg["benchmark"]["label_sets"] = {"es": ["E", "S"]}   # one P-A report, so "B0 · P-A · nDCG@10" is one row
    config = tmp_path / "retrieval.yaml"
    config.write_text(yaml.safe_dump(cfg))
    assert rb.main(["benchmark", "--config", str(config), "--experiments", str(repo / "experiments"),
                    "--systems", "B0"]) == 0
    bench = next(p.parent.name for p in (repo / "experiments").glob("*s1-benchmark*/metrics.json"))
    spec = yaml.safe_load((repo / "report.yaml").read_text())
    spec["systems"].append(bench)
    (repo / "report.yaml").write_text(yaml.safe_dump(spec, sort_keys=False, allow_unicode=True))
    return repo


def reproduce(repo: Path, capfd) -> tuple[int, str, str]:
    code = demo_gate.reproduce(repo, repo / "report.yaml", ROW, REPO_ROOT / "configs" / "evaluation.yaml")
    out = capfd.readouterr()
    return code, out.out, out.err


def b0_value(repo: Path) -> tuple[Path, float]:
    path = next((repo / "experiments").glob("*s1-benchmark*/metrics.json"))
    return path, json.loads(path.read_text())["P-A/es"]["metrics"]["ndcg@10"]["B0"]


def test_step5_reproduces_report_row(s1_workspace, tmp_path, capfd):
    repo = reported_repo(s1_workspace, tmp_path)
    _, reported = b0_value(repo)
    code, out, err = reproduce(repo, capfd)
    assert code == 0, err
    assert "rerun: " in out and "-m substituterank.evaluation.run_baselines benchmark" in out
    assert f"{ROW}: reported {reported} · recomputed {reported} · tolerance" in out   # BM25 is deterministic
    assert "(validation, P-A/es" in out   # the test_official B0 row is never rerun (INV-3)


def test_step5_mismatch_fails(s1_workspace, tmp_path, capfd):
    repo = reported_repo(s1_workspace, tmp_path)
    path, value = b0_value(repo)
    edit_json(path, lambda d: d["P-A/es"]["metrics"]["ndcg@10"].update(B0=value + 0.01))
    code, _, err = reproduce(repo, capfd)
    assert code != 0
    assert f"report row {ROW} does not reproduce: reported {value + 0.01}, recomputed {value}" in err


def test_served_system_takes_its_ids_from_the_freeze_record(tmp_path, apis, capsys):
    repo = frozen_repo(tmp_path, ["fx-bi-encoder", "fx-teacher", "fx-another-system-model"])
    freeze = repo / "freeze.json"
    freeze.write_text(json.dumps({"systems": [{"system_id": "B8", "model_artifact_ids": MODELS,
                                               "index_ids": INDEXES}]}))
    edit_json(repo / "experiments" / "fx-final-eval" / "run.json", lambda r: r.update(freeze_record="freeze.json"))
    spec = yaml.safe_load((repo / "report.yaml").read_text())
    (repo / "report.yaml").write_text(yaml.safe_dump({**spec, "served_system": "B8"}, sort_keys=False))
    code, out, _ = step(capsys, 1, apis, repo)
    assert code == 0 and "fx-another-system-model" not in out


@pytest.mark.parametrize("n", [2, 3])
def test_steps_2_and_3_fail_without_constraint_states(apis, repo, capsys, n):
    class Bare:
        def get(self, path):
            return apis["final"].get(path)

        def post(self, path, json):
            body = apis["final"].post(path, json=json).json()
            for r in body["results"] + (body.get("excluded") or []):
                r["constraints"] = None
            return type("Reply", (), {"json": lambda self: body})()

    code, _, err = step(capsys, n, {**apis, "final": Bare()}, repo)
    assert code != 0 and "no constraint state" in err
