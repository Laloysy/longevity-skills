"""Expectations copied from Additional file 1, p.41, Tables S14/S15.

Written before implementation. Tests validate printed table lookup, not spline
refitting, causal effects, or the authors' original meta-analysis.
"""
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


@pytest.mark.parametrize("intake,expected", [
    (0, (1.00, None, None)),
    (5, (0.89, 0.87, 0.91)),
    (10, (0.84, 0.81, 0.87)),
    (15, (0.82, 0.79, 0.85)),
    (20, (0.82, 0.80, 0.84)),
    (25, (0.84, 0.82, 0.85)),
    (28, (0.85, 0.83, 0.86)),
])
def test_s15_printed_all_cause(intake, expected):
    from personal_report import lookup
    got = lookup(intake, "all_cause_mortality")
    assert got["lookup_status"] == "exact"
    assert (got["rr"], got["rr_ci_low"], got["rr_ci_high"]) == expected


@pytest.mark.parametrize("endpoint,expected", [
    ("chd_combined", (0.77, 0.74, 0.79)),
    ("chd_incidence", (0.81, 0.74, 0.89)),
    ("chd_mortality", (0.75, 0.72, 0.77)),
    ("stroke_combined", (0.97, 0.94, 1.01)),
    ("stroke_incidence", (0.97, 0.92, 1.02)),
    ("stroke_mortality", (0.97, 0.91, 1.04)),
    ("cvd_combined", (0.82, 0.81, 0.84)),
    ("cvd_incidence", (0.89, 0.84, 0.95)),
    ("cvd_mortality", (0.81, 0.80, 0.83)),
    ("cancer_mortality", (0.88, 0.85, 0.91)),
    ("respiratory_mortality", (0.63, 0.49, 0.81)),
    ("diabetes_mortality", (0.74, 0.63, 0.86)),
    ("neurodegenerative_mortality", (0.55, 0.42, 0.73)),
])
def test_s14_s15_printed_20g(endpoint, expected):
    from personal_report import lookup
    got = lookup(20, endpoint)
    assert (got["rr"], got["rr_ci_low"], got["rr_ci_high"]) == expected


def run(tmp_path, text="marker,value,unit\nnut_intake_g_d,20,g/d\n", extra=()):
    args = [sys.executable, str(ROOT / "scripts/personal_report.py"),
            "--age", "50", "--out", str(tmp_path / "out")]
    if text is not None:
        path = tmp_path / "input.csv"
        path.write_text(text, encoding="utf-8")
        args += ["--measurements", str(path)]
    return subprocess.run(args + list(extra), text=True, capture_output=True), tmp_path / "out"


def outputs(out):
    return {k: v["value"] for k, v in json.loads((out / "result.json").read_text())["outputs"].items()}


def test_manifest_and_cli(tmp_path):
    import presets
    manifest = json.loads((ROOT / "skill.json").read_text())
    for key, (unit, bounds) in presets.INPUT_SPECS.items():
        spec = next(s for s in manifest["inputs"] if s["key"] == key)
        assert spec["unit"] == unit
        assert spec["range"] == list(bounds)
    p, out = run(tmp_path)
    assert p.returncode == 0, p.stderr
    assert outputs(out)["rr"] == 0.82
    report = (out / "report.md").read_text()
    assert report.index("论文卡片") < report.index("你的摄入量")
    assert "边界:" in report and "不是个人" in report
    assert "peanuts" in report and "不能据此开始或停止药物" in report
    assert json.loads((out / "levers.json").read_text())["sensitivity"][0]["rr_per_g_d"] is None


def test_neighbor_rows_are_not_interpolated():
    from personal_report import lookup
    got = lookup(12, "all_cause_mortality")
    assert got["lookup_status"] == "between_printed_points"
    assert got["rr"] is None
    assert (got["lower_intake_g_d"], got["lower_rr"]) == (10, 0.84)
    assert (got["upper_intake_g_d"], got["upper_rr"]) == (15, 0.82)
    assert lookup(40, "all_cause_mortality")["lookup_status"] == "outside_published_points"
    assert lookup(100, "all_cause_mortality")["rr"] is None
    assert lookup(28, "cancer_mortality")["lookup_status"] == "unreported_cell"
    assert lookup(25, "cvd_incidence")["rr"] is None
    assert lookup(27, "respiratory_mortality")["lower_rr"] is None


@pytest.mark.parametrize("text", [
    None,
    "marker,value,unit\nnut_intake_g_d,20,mg/L\n",
    "marker,value,unit\nnut_intake_g_d,501,g/d\n",
    "marker,value,unit\nnut_intake_g_d,-1,g/d\n",
    "marker,value,unit\nnut_intake_g_d,nan,g/d\n",
    "marker,value,unit\n坚果摄入量,20,\n",
])
def test_invalid_inputs_exit_three(tmp_path, text):
    p, out = run(tmp_path, text)
    assert p.returncode == 3, p.stderr
    assert (out / "problems.json").exists()
    assert not (out / "result.json").exists()
    assert not (out / "levers.json").exists()
    assert "论文卡片" in (out / "report.md").read_text()


def test_alias_and_missing_file(tmp_path):
    p, out = run(tmp_path, "项目,结果,单位\nNut consumption,10,g/d\n")
    assert p.returncode == 0, p.stderr
    assert outputs(out)["rr"] == 0.84
    p, out = run(tmp_path, None, ["--measurements", str(tmp_path / "absent.csv")])
    assert p.returncode == 3
    assert not (out / "result.json").exists()


def test_targets_and_stale_cleanup(tmp_path):
    target = tmp_path / "target.csv"
    target.write_text("marker,value,unit\nnut_intake_g_d,10,g/d\n")
    p, out = run(tmp_path, extra=["--targets", str(target)])
    assert p.returncode == 0, p.stderr
    data = json.loads((out / "levers.json").read_text())
    assert data["targets"]["outputs"]["rr"] == 0.84
    assert data["levers"][0]["rr_delta"] == pytest.approx(0.84 - 0.82)
    target.write_text("marker,value,unit\nnut_intake_g_d,12,g/d\n")
    p, out = run(tmp_path, extra=["--targets", str(target)])
    assert p.returncode == 0
    data = json.loads((out / "levers.json").read_text())
    assert data["targets"]["outputs"]["rr"] is None
    assert data["levers"][0]["rr_delta"] is None
    target.write_text("marker,value,unit\nnot_nuts,10,g/d\n")
    p, out = run(tmp_path, extra=["--targets", str(target)])
    assert p.returncode == 3
    assert not (out / "result.json").exists()
    assert not (out / "levers.json").exists()


@pytest.mark.parametrize("extra", [["--age", "17"], ["--age", "nan"], ["--endpoint", "unknown"]])
def test_invalid_context(tmp_path, extra):
    p, out = run(tmp_path, extra=extra)
    assert p.returncode == 3
    assert (out / "problems.json").exists()
