"""Interface/integrity tests, NOT reproduction of a printed personal example.

No input-output example is printed in Tables 1–3, Figures 1–3, supplement
Figures S1–S6/Tables S1–S7, or the author's README/demo/mock data.
Consequently validation must remain draft. Do not manufacture a golden label.
"""
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def test_manifest_matches_presets():
    from presets import FEATURES, INPUT_RANGE
    from personal_report import load_forest
    m = json.loads((ROOT / "skill.json").read_text())
    specs = [x for x in m["inputs"] if x["from"] == "measurements"]
    assert [x["key"] for x in specs] == [x[0] for x in FEATURES]
    assert all(x["unit"] == "1" and x["range"] == list(INPUT_RANGE) for x in specs)
    assert load_forest()["features"] == [x[1] for x in FEATURES]
    assert m["validation"]["status"] == "draft"


def run_report(tmp_path, rows=None, extra=()):
    from presets import FEATURES
    if rows is None:
        rows = [(x[0], "0", "1") for x in FEATURES]
    path = tmp_path / "answers.csv"
    path.write_text("marker,value,unit\n" + "\n".join(",".join(r) for r in rows) + "\n")
    out = tmp_path / "out"
    run = subprocess.run([sys.executable, str(ROOT / "scripts/personal_report.py"),
                          "--measurements", str(path), "--out", str(out), *extra],
                         text=True, capture_output=True)
    return run, out


def test_normal_result_contract(tmp_path):
    run, out = run_report(tmp_path)
    assert run.returncode == 0, run.stderr
    result = json.loads((out / "result.json").read_text())["outputs"]
    assert set(result) == {"dietary_pattern", "dp1_vote_fraction", "dp2_vote_fraction", "dp3_vote_fraction"}
    assert set(result["dietary_pattern"]["value"].split("|")) <= {"DP1", "DP2", "DP3"}
    votes = [result[f"dp{i}_vote_fraction"]["value"] for i in (1, 2, 3)]
    assert all(0 <= v <= 1 for v in votes)
    assert sum(votes) == pytest.approx(1)
    report = (out / "report.md").read_text()
    assert report.index("## 论文卡片") < report.index("## 你的结果")
    assert "边界:" in report and "不是患病概率" in report
    levers = json.loads((out / "levers.json").read_text())
    assert levers["schema"] == "longevity-levers/1"
    assert len(levers["sensitivity"]) == len(votes) * 4


@pytest.mark.parametrize("value,unit", [("2", "1"), ("-1", "1"), ("0.5", "1"),
                                        ("1", "g/d"), ("nan", "1"), ("yes", "1")])
def test_invalid_input_exits_three(tmp_path, value, unit):
    from presets import FEATURES
    rows = [(x[0], "0", "1") for x in FEATURES]
    rows[0] = (rows[0][0], value, unit)
    run, out = run_report(tmp_path, rows)
    assert run.returncode == 3, run.stderr
    assert (out / "problems.json").exists()
    assert not (out / "result.json").exists()
    assert not (out / "levers.json").exists()
    report = (out / "report.md").read_text()
    assert "## 论文卡片" in report and "边界:" in report
    assert "## 你的结果" not in report


def test_missing_clears_stale_outputs(tmp_path):
    from presets import FEATURES
    assert run_report(tmp_path)[0].returncode == 0
    run, out = run_report(tmp_path, [(x[0], "0", "1") for x in FEATURES[:-1]])
    assert run.returncode == 3
    assert not (out / "result.json").exists()
    assert not (out / "levers.json").exists()
    assert any(x["kind"] == "missing" for x in json.loads((out / "problems.json").read_text())["problems"])


def test_aliases_and_targets(tmp_path):
    from presets import FEATURES
    target = tmp_path / "target.csv"
    target.write_text("marker,value,unit\nWholeGrains,1,1\n")
    run, out = run_report(tmp_path, [(x[1], "0", "1") for x in FEATURES],
                          ("--targets", str(target)))
    assert run.returncode == 0, run.stderr
    levers = json.loads((out / "levers.json").read_text())
    assert len(levers["levers"]) == 1
    assert levers["targets"]["values"] == {"whole_grains_choice": 1}
    assert levers["levers"][0]["result"] == levers["targets"]["result"]


@pytest.mark.parametrize("content", ["marker,value,unit\nWholeGrains,0.3,1\n",
                                       "marker,value,unit\nunknown,1,1\n"])
def test_bad_target_has_no_result(tmp_path, content):
    target = tmp_path / "target.csv"
    target.write_text(content)
    run, out = run_report(tmp_path, extra=("--targets", str(target)))
    assert run.returncode == 3
    assert not (out / "result.json").exists()


def test_unreadable_file(tmp_path):
    run, out = run_report(tmp_path, extra=("--measurements", str(tmp_path / "absent.csv")))
    assert run.returncode == 3
    assert (out / "problems.json").exists()
