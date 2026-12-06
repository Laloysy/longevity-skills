"""Printed validation precedes implementation; group means test ONLY the linear rescaling.

Table S3: Psychomotor speed 63/32 95.8 86.2 0.55 0.12, 0.99 0.015.
Table S12: Psychomotor speed 1.77 years per point.
Methods p.34 lines 895–897: Before bounding, mean gaps across the four
bands were 7.4, 7.8, 18.7 and 24.4 years.
The individual ages needed to reproduce bounded group means are unavailable.
"""
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def test_printed_unbounded_psychomotor_gaps():
    from presets import unbounded_gap
    # Expected values are printed, NOT derived from implementation output.
    # Both mean scores (one decimal) and coefficient (two decimals) are rounded.
    assert unbounded_gap("psychomotor_speed", 95.8) == pytest.approx(7.4, abs=0.16)
    assert unbounded_gap("psychomotor_speed", 86.2) == pytest.approx(24.4, abs=0.21)


VALID = "marker,value,unit\ncns_standard_score,86.2,score\ncns_validity,1,1\n"


def run_report(tmp_path, text=VALID, age="40.6", sex="female", domain="psychomotor_speed", targets=None):
    path = tmp_path / "scores.csv"
    path.write_text(text)
    out = tmp_path / "out"
    args = [sys.executable, str(ROOT / "scripts/personal_report.py"),
            "--measurements", str(path), "--out", str(out)]
    for flag, value in [("--age", age), ("--sex", sex), ("--domain", domain)]:
        if value is not None:
            args += [flag, value]
    if targets is not None:
        target = tmp_path / "targets.csv"
        target.write_text(targets)
        args += ["--targets", str(target)]
    return subprocess.run(args, capture_output=True, text=True), out


def test_manifest_matches_presets():
    from presets import INPUTS, DOMAINS
    m = json.loads((ROOT / "skill.json").read_text())
    assert {s["key"]: (s["unit"], tuple(s["range"])) for s in m["inputs"] if "range" in s} == INPUTS
    assert len(DOMAINS) == 15
    assert "global_cognition" not in DOMAINS
    assert m["validation"]["status"] == "draft"
    assert m["validation"]["gap_zh"].startswith("预印本，未经同行评审")


def test_cli_printed_gap_and_report(tmp_path):
    run, out = run_report(tmp_path)
    assert run.returncode == 0, run.stderr
    values = json.loads((out / "result.json").read_text())["outputs"]
    assert values["unbounded_gap_years"]["value"] == pytest.approx(24.4, abs=0.21)
    # Age here is a synthetic context, not a published individual example.
    assert values["cognitive_age_years"]["value"] - 40.6 == pytest.approx(values["unbounded_gap_years"]["value"])
    assert values["bound_status"]["value"] == "none"
    report = (out / "report.md").read_text()
    assert report.index("## 论文卡片") < report.index("## 你的结果")
    assert "预印本，未经同行评审" in report and "边界:" in report


@pytest.mark.parametrize("text", [
    VALID.replace("86.2,score", "86.2,ms"),
    VALID.replace("86.2,score", "201,score"),
    VALID.replace("86.2,score", "nan,score"),
    VALID.replace("cns_standard_score,86.2,score\n", ""),
    VALID.replace("cns_validity,1,1\n", ""),
    VALID.replace("cns_validity,1,1", "cns_validity,0,1"),
    VALID.replace("cns_validity,1,1", "cns_validity,0.5,1"),
    VALID + "MoCA,27,score\n",
    VALID + "cns_standard_score,90,score\n",
])
def test_bad_measurements_exit_three(tmp_path, text):
    run, out = run_report(tmp_path, text=text)
    assert run.returncode == 3, run.stderr
    assert (out / "problems.json").exists()
    assert not (out / "result.json").exists()
    assert not (out / "levers.json").exists()
    report = (out / "report.md").read_text()
    assert "## 论文卡片" in report and "边界:" in report
    assert "## 你的结果" not in report


@pytest.mark.parametrize("kwargs", [
    {"age": None}, {"age": "17"}, {"age": "91"}, {"age": "nan"},
    {"age": "unknown"}, {"sex": None}, {"sex": "male"},
    {"domain": None}, {"domain": "global_cognition"},
])
def test_bad_context_exit_three(tmp_path, kwargs):
    run, out = run_report(tmp_path, **kwargs)
    assert run.returncode == 3, run.stderr
    assert (out / "problems.json").exists()


def test_bounds_and_sign_all_domains():
    from presets import DOMAINS, cognitive_age
    for domain in DOMAINS:
        assert cognitive_age(domain, 100, 50)["cognitive_age_years"] == 50
        assert cognitive_age(domain, 99, 50)["cognitive_age_gap_years"] > 0
        assert cognitive_age(domain, 101, 50)["cognitive_age_gap_years"] < 0
        # Published age boundaries; synthetic inputs deliberately exceed them.
        assert cognitive_age(domain, -1000, 50)["cognitive_age_years"] == 90
        assert cognitive_age(domain, 200, 50)["cognitive_age_years"] == 18


def test_aliases_stale_outputs_and_targets(tmp_path):
    run, out = run_report(tmp_path, text=VALID.replace("cns_standard_score", "CNSVS standard score").replace("cns_validity", "测验有效性标志"),
                          targets="marker,value,unit\ncns_standard_score,100,score\n")
    assert run.returncode == 0, run.stderr
    levers = json.loads((out / "levers.json").read_text())
    assert levers["targets"]["cognitive_age_gap_years"] == 0
    run, out = run_report(tmp_path, age=None)
    assert run.returncode == 3 and not (out / "result.json").exists()
    assert not (out / "levers.json").exists()
    run, out = run_report(tmp_path)
    assert run.returncode == 0 and not (out / "problems.json").exists()


@pytest.mark.parametrize("row", ["", "cns_standard_score,90,ms", "age,30,a", "cns_validity,1,1"])
def test_bad_targets(tmp_path, row):
    run, out = run_report(tmp_path, targets="marker,value,unit\n" + row + "\n")
    assert run.returncode == 3
    assert not (out / "result.json").exists()


def test_missing_file(tmp_path):
    out = tmp_path / "out"
    run = subprocess.run([sys.executable, str(ROOT / "scripts/personal_report.py"),
                          "--measurements", str(tmp_path / "absent.csv"), "--out", str(out)], capture_output=True)
    assert run.returncode == 3 and (out / "problems.json").exists()
