"""Evaluation mode in the deep analysis: `la.py methods plan` and `methods run` keep the held-out skills out.

data/benchmarks.json names, per benchmark, the skills that hold its answers and those fitted on its test individuals.
With $LONGEVITY_EVAL set the engine hides and refuses them; the deep analysis does the same: plan does not list them,
run does not run them (also when the plan was made outside evaluation mode), and an unknown benchmark name stops.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent
SKILL = Path(__file__).resolve().parents[2] / "agent" / "skills" / "longevity" / "deep"
sys.path.insert(0, str(SKILL / "scripts"))
import la  # noqa: E402
from lalib import common as C  # noqa: E402
from lalib import methods  # noqa: E402

LIB = os.environ.get("LONGEVITY_SKILLS_HOME") or str(Path(__file__).resolve().parents[2])
pytestmark = pytest.mark.skipif(not (LIB and (Path(LIB) / "catalog.json").exists()), reason="needs longevity-skills")
LINAGE = "principal-component-clinical-aging"


def ok(*args):
    assert la.main(list(args)) == 0, args


def _planned_case_a(tmp_path, capsys) -> Path:
    ws = tmp_path / "ws"
    ok("init", str(ROOT / "examples" / "case-A" / "raw"), str(ws), "--member-id", "caseA", "--age", "67", "--sex", "f",
       "--sample-date", "2026-09-10", "--longevity-skills", LIB)
    ok("intake", str(ws))
    st = json.loads((ws / "state.json").read_text())
    beta = next(f["id"] for f in st["files"] if f["kind"] == "methylation_beta")
    ok("assign", str(ws), "--file", beta, "--what", "tissue", "--value", "whole_blood", "--reason", "fixture")
    ok("assign", str(ws), "--what", "identity", "--value", "consistent", "--reason", "fixture")
    capsys.readouterr()
    ok("labs", "candidates", str(ws))
    pend = json.loads(capsys.readouterr().out)["pending"]
    ans = ws / "lab_answers.json"
    ans.write_text(json.dumps({"answers": [{"row_key": p["row_key"], "answer": "yes", "why": "fixture"} for p in pend]}))
    ok("labs", "confirm", str(ws), "--answers", str(ans), "--reason", "fixture")
    ok("preflight", str(ws), "--no-network")
    ok("member", str(ws), "smoker=no", "treated=no", "diabetes=no", "north=no", "genetic_disclosure=yes", "--source", "fixture")
    return ws


def _items(ws: Path) -> dict:
    return {i["method"]: i for i in json.loads((ws / "state.json").read_text())["methods"]["items"]}


def test_held_out_list_follows_benchmarks_json(monkeypatch):
    home = Path(LIB)
    monkeypatch.delenv("LONGEVITY_EVAL", raising=False)
    assert methods.held_out_for_evaluation(home) == {}
    monkeypatch.setenv("LONGEVITY_EVAL", "LongevityBench")          # the display name, any case
    held = methods.held_out_for_evaluation(home)
    assert {"opengenes", "synergy-age", LINAGE} <= set(held)
    monkeypatch.setenv("LONGEVITY_EVAL", "agingagentbench")
    assert LINAGE not in methods.held_out_for_evaluation(home)
    monkeypatch.setenv("LONGEVITY_EVAL", "longevity-bench-typo")
    with pytest.raises(C.LAError) as err:
        methods.held_out_for_evaluation(home)
    assert err.value.code == C.EXIT_USAGE and "not a benchmark" in str(err.value)


def test_plan_and_run_keep_held_out_skills_out(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("LONGEVITY_EVAL", raising=False)
    ws = _planned_case_a(tmp_path, capsys)
    ok("methods", "plan", str(ws))
    assert _items(ws)[LINAGE]["status"] == "ready", "outside evaluation mode the fixture's labs plan LinAge"

    # a plan made outside evaluation mode, run inside it: LinAge is not run and gives no readout
    monkeypatch.setenv("LONGEVITY_EVAL", "longevitybench")
    ok("methods", "run", str(ws))
    assert _items(ws)[LINAGE]["status"] == "not_run_held_out"
    readouts = json.loads((ws / "work" / "readouts.json").read_text())["readouts"]
    assert not any(r["id"].startswith(LINAGE + ".") for r in readouts)

    # plan inside evaluation mode does not list it at all
    capsys.readouterr()
    ok("methods", "plan", str(ws))
    out = capsys.readouterr().out
    assert LINAGE not in _items(ws) and LINAGE not in out
    assert any(i["status"] == "ready" for i in _items(ws).values()), "other methods are still planned"

    # an unknown benchmark name stops plan and run
    monkeypatch.setenv("LONGEVITY_EVAL", "no-such-benchmark")
    assert la.main(["methods", "plan", str(ws)]) == C.EXIT_USAGE
    assert la.main(["methods", "run", str(ws)]) == C.EXIT_USAGE


def test_run_skill_refuses_a_held_out_skill(tmp_path, monkeypatch):
    monkeypatch.setenv("LONGEVITY_EVAL", "longevitybench")
    with pytest.raises(C.LAError) as err:
        methods._run_skill(Path(LIB), {"method": LINAGE, "run": {"kind": "skill"}}, {}, tmp_path / "out")
    assert err.value.code == C.EXIT_BLOCKED
