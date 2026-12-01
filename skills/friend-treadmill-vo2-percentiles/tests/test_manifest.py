"""Expected lookup cells transcribed from Kaminsky et al. 2015, Table 3, FRIEND only."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import presets


# Table 3 column order: 5th, 10th, 25th, 50th, 75th, 90th, 95th.
# These independent literals are printed data, not generated script outputs.
PRINTED_ROWS = [
    ("male", 20, (29.0, 32.1, 40.1, 48.0, 55.2, 61.8, 66.3)),
    ("male", 30, (27.2, 30.2, 35.9, 42.4, 49.2, 56.5, 59.8)),
    ("male", 40, (24.2, 26.8, 31.9, 37.8, 45.0, 52.1, 55.6)),
    ("male", 50, (20.9, 22.8, 27.1, 32.6, 39.7, 45.6, 50.7)),
    ("male", 60, (17.4, 19.8, 23.7, 28.2, 34.5, 40.3, 43.0)),
    ("male", 70, (16.3, 17.1, 20.4, 24.4, 30.4, 36.6, 39.7)),
    ("female", 20, (21.7, 23.9, 30.5, 37.6, 44.7, 51.3, 56.0)),
    ("female", 30, (19.0, 20.9, 25.3, 30.2, 36.1, 41.4, 45.8)),
    ("female", 40, (17.0, 18.8, 22.1, 26.7, 32.4, 38.4, 41.7)),
    ("female", 50, (16.0, 17.3, 19.9, 23.4, 27.6, 32.0, 35.9)),
    ("female", 60, (13.4, 14.6, 17.2, 20.0, 23.8, 27.0, 29.4)),
    ("female", 70, (13.1, 13.6, 15.6, 18.3, 20.8, 23.1, 24.1)),
]


@pytest.mark.parametrize("sex,age,expected", PRINTED_ROWS)
def test_table_3_printed_percentiles(sex, age, expected):
    assert presets.reference_row(age, sex) == expected
    for percentile, vo2 in zip((5, 10, 25, 50, 75, 90, 95), expected):
        result = presets.calculate(age, sex, vo2)
        assert result["percentile_lower"] == percentile
        assert result["percentile_upper"] == percentile
        assert result["threshold_lower_ml_kg_min"] == vo2
        assert result["threshold_upper_ml_kg_min"] == vo2
        assert result["reference_p50_ml_kg_min"] == expected[3]


def run(tmp_path, rows="VO2max,48.0,mL/kg/min\nRER,1.20,1\n", extra=()):
    path = tmp_path / "measurements.csv"
    path.write_text("marker,value,unit\n" + rows, encoding="utf-8")
    return subprocess.run([
        sys.executable, str(ROOT / "scripts/personal_report.py"),
        "--measurements", str(path), "--age", "20", "--sex", "male",
        "--protocol", "treadmill-cpx-maximal", "--reference-population", "no-cvd-copd",
        "--out", str(tmp_path / "out"), *extra,
    ], capture_output=True, text=True)


def outputs(tmp_path):
    return {k: v["value"] for k, v in json.loads(
        (tmp_path / "out/result.json").read_text())["outputs"].items()}


def test_manifest_units_and_printed_cli_example(tmp_path):
    manifest = json.loads((ROOT / "skill.json").read_text())
    assert {x["key"]: x["unit"] for x in manifest["inputs"]
            if x["from"] == "measurements"} == presets.INPUT_UNITS
    assert run(tmp_path).returncode == 0
    result = outputs(tmp_path)
    assert result["reference_p50_ml_kg_min"] == 48.0
    assert result["percentile_lower"] == result["percentile_upper"] == 50
    text = (tmp_path / "out/report.md").read_text()
    assert text.index("论文卡片") < text.index("你的结果")
    assert text.rstrip().endswith(presets.BOUNDARY)


@pytest.mark.parametrize("rows,extra", [
    ("VO2max,48,mL/kg/min,extra-column\nRER,1.2,1\n", ()),
    ("VO2max,48,mg/dL\nRER,1.2,1\n", ()),
    ("VO2max,480,mL/kg/min\nRER,1.2,1\n", ()),
    ("VO2max,48,\nRER,1.2,1\n", ()),
    ("VO2max,nan,mL/kg/min\nRER,1.2,1\n", ()),
    ("VO2max,48,mL/kg/min\n", ()),
    ("RER,1.2,1\n", ()),
    ("VO2max,48,mL/kg/min\nRER,0.99,1\n", ()),
    ("VO2max,48,mL/kg/min\nRER,120,1\n", ()),
    ("VO2max,48,mL/kg/min\nRER,1.2,1\n最大摄氧量,50,mL/kg/min\n", ()),
    ("VO2max,48,mL/kg/min\nRER,1.2,1\n", ("--age", "19")),
    ("VO2max,48,mL/kg/min\nRER,1.2,1\n", ("--age", "80")),
    ("VO2max,48,mL/kg/min\nRER,1.2,1\n", ("--age", "29.5")),
    ("VO2max,48,mL/kg/min\nRER,1.2,1\n", ("--age", "nan")),
    ("VO2max,48,mL/kg/min\nRER,1.2,1\n", ("--sex", "unknown")),
    ("VO2max,48,mL/kg/min\nRER,1.2,1\n", ("--protocol", "cycle")),
    ("VO2max,48,mL/kg/min\nRER,1.2,1\n", ("--reference-population", "cvd")),
])
def test_invalid_inputs_exit_three(tmp_path, rows, extra):
    assert run(tmp_path, rows, extra).returncode == 3
    assert json.loads((tmp_path / "out/problems.json").read_text())["problems"]
    assert all(v is None for v in outputs(tmp_path).values())
    text = (tmp_path / "out/report.md").read_text()
    assert "论文卡片" in text and "你的结果" not in text
    assert text.rstrip().endswith(presets.BOUNDARY)


def test_missing_all_inputs(tmp_path):
    proc = subprocess.run([sys.executable, str(ROOT / "scripts/personal_report.py"),
                           "--out", str(tmp_path / "out")], capture_output=True)
    assert proc.returncode == 3
    keys = {p["key"] for p in json.loads((tmp_path / "out/problems.json").read_text())["problems"]}
    assert keys >= {"vo2max_ml_kg_min", "peak_rer", "age", "sex", "protocol", "reference_population"}


def test_aliases_and_stale_results(tmp_path):
    assert run(tmp_path, "最大摄氧量,48.0,mL/kg/min\n呼吸交换率,1.00,ratio\n").returncode == 0
    assert outputs(tmp_path)["percentile_lower"] == 50
    assert run(tmp_path, "VO2max,48,kg\n").returncode == 3
    assert all(v is None for v in outputs(tmp_path).values())
    assert run(tmp_path).returncode == 0
    assert not (tmp_path / "out/problems.json").exists()


def test_age_edges_and_intervals():
    # Synthetic interior/tail values check implementation policy, not paper examples.
    for sex, age, row in PRINTED_ROWS:
        assert presets.reference_row(age + 9, sex) == row
    for value, lower, upper in [(28.0, None, 5), (30.0, 5, 10), (70.0, 95, None)]:
        result = presets.calculate(20, "male", value)
        assert (result["percentile_lower"], result["percentile_upper"]) == (lower, upper)
    assert presets.calculate(29, "male", 48.0)["reference_p50_ml_kg_min"] == 48.0
    assert presets.calculate(30, "male", 42.4)["reference_p50_ml_kg_min"] == 42.4
    assert presets.calculate(79, "female", 18.3)["percentile_lower"] == 50
