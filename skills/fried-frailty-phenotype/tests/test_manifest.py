"""Paper cutoffs first. These are not a published complete patient example.

Fried et al. (2001), Appendix, p. M156: male BMI <=24 -> grip cutoff
29 kg; BMI 24.1–26 -> 30; 26.1–28 -> 30; >28 -> 32.
Female BMI <=23 -> 17; 23.1–26 -> 17.3; 26.1–29 -> 18; >29 -> 21.
Walk-time cutoffs at male height 173 / female height 159: 7 seconds;
above those heights: 6 seconds. Activity cutoffs: 383 / 270 kcal/week.
"""

import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


@pytest.mark.parametrize("sex,bmi,expected", [
    ("male", 24, 29), ("male", 24.1, 30), ("male", 26, 30),
    ("male", 26.1, 30), ("male", 28, 30), ("male", 29, 32),
    ("female", 23, 17), ("female", 23.1, 17.3), ("female", 26, 17.3),
    ("female", 26.1, 18), ("female", 29, 18), ("female", 30, 21),
])
def test_appendix_printed_grip_cutoffs(sex, bmi, expected):
    from personal_report import grip_cutoff
    assert grip_cutoff(sex, bmi) == expected


def test_appendix_printed_walk_and_activity_cutoffs():
    from personal_report import walk_cutoff
    from presets import ACTIVITY_CUTOFFS
    assert walk_cutoff("male", 173) == 7
    assert walk_cutoff("female", 159) == 7
    assert walk_cutoff("male", 174) == 6
    assert walk_cutoff("female", 160) == 6
    assert ACTIVITY_CUTOFFS == {"male": 383, "female": 270}


def test_manifest_matches_presets():
    from presets import MEASUREMENTS
    manifest = json.loads((ROOT / "skill.json").read_text())
    assert {s["key"]: (s["unit"], tuple(s["range"])) for s in manifest["inputs"]
            if s["from"] == "measurements"} == MEASUREMENTS
    assert manifest["validation"]["status"] == "draft"


# Synthetic boundary fixture, explicitly NOT a participant printed in the paper.
VALID = [
    ("unintentional_weight_loss_over10lb", "0", "1"),
    ("effort_response_code", "0", "score"),
    ("get_going_response_code", "0", "score"),
    ("bmi_kg_m2", "24", "kg/m^2"),
    ("height_cm", "173", "cm"),
    ("dominant_grip_mean_kg", "29", "kg"),
    ("walk_15ft_time_s", "7", "s"),
    ("minnesota_activity_energy_ratio", "383", "1"),
]


def run_report(tmp_path, rows=VALID, sex="male", age="75"):
    source = tmp_path / "measurements.csv"
    source.write_text("marker,value,unit\n" + "\n".join(",".join(r) for r in rows) + "\n")
    args = [sys.executable, str(ROOT / "scripts/personal_report.py"),
            "--measurements", str(source), "--out", str(tmp_path / "out")]
    if sex is not None:
        args.extend(["--sex", sex])
    if age is not None:
        args.extend(["--age", age])
    return subprocess.run(args, capture_output=True, text=True), tmp_path / "out"


def outputs(out):
    return {k: v["value"] for k, v in json.loads((out / "result.json").read_text())["outputs"].items()}


def test_result_json_and_report(tmp_path):
    run, out = run_report(tmp_path)
    assert run.returncode == 0, run.stderr
    result = outputs(out)
    assert result["weakness_score"] == 1
    assert result["slowness_score"] == 1
    assert result["low_activity_score"] == 0  # equality is NOT below 383
    assert result["frailty_score"] == 2
    assert result["frailty_category"] == "prefrail"
    report = (out / "report.md").read_text()
    assert report.index("## 论文卡片") < report.index("## 你的结果")
    assert "边界:" in report and "暂定" in report and "基线" in report
    assert not (out / "problems.json").exists()


@pytest.mark.parametrize("key,value,unit", [
    ("dominant_grip_mean_kg", "29", "mg/dL"),
    ("height_cm", "1730", "cm"),
    ("effort_response_code", "2.5", "score"),
    ("get_going_response_code", "4", "score"),
    ("unintentional_weight_loss_over10lb", "0.5", "1"),
    ("bmi_kg_m2", "24.05", "kg/m^2"),
    ("walk_15ft_time_s", "0", "s"),
    ("dominant_grip_mean_kg", "NaN", "kg"),
    ("minnesota_activity_energy_ratio", "-1", "1"),
    ("minnesota_activity_energy_ratio", "383", "kJ/wk"),
])
def test_invalid_input_exits_three(tmp_path, key, value, unit):
    rows = [(k, value, unit) if k == key else (k, v, u) for k, v, u in VALID]
    run, out = run_report(tmp_path, rows)
    assert run.returncode == 3, run.stderr
    assert (out / "problems.json").exists()
    assert not (out / "result.json").exists()
    report = (out / "report.md").read_text()
    assert "## 论文卡片" in report and "边界:" in report
    assert "## 你的结果" not in report


@pytest.mark.parametrize("sex", [None, "unknown", "other"])
def test_missing_or_unsupported_sex(tmp_path, sex):
    run, out = run_report(tmp_path, sex=sex)
    assert run.returncode == 3
    assert any(p["key"] == "sex" for p in json.loads((out / "problems.json").read_text())["problems"])


def test_missing_measurement_and_stale_output(tmp_path):
    assert run_report(tmp_path)[0].returncode == 0
    run, out = run_report(tmp_path, VALID[:-1])
    assert run.returncode == 3 and not (out / "result.json").exists()
    assert any(p["key"] == "minnesota_activity_energy_ratio" and p["kind"] == "missing"
               for p in json.loads((out / "problems.json").read_text())["problems"])
    assert run_report(tmp_path)[0].returncode == 0
    assert not (out / "problems.json").exists()


def test_aliases_and_unit_conversions(tmp_path):
    rows = [(k, v, u) for k, v, u in VALID]
    rows[4] = ("Standing height", "1.73", "m")
    rows[5] = ("优势手三次平均握力", "29000", "g")
    run, out = run_report(tmp_path, rows, sex="男")
    assert run.returncode == 0, run.stderr
    assert outputs(out)["frailty_score"] == 2


@pytest.mark.parametrize("age", ["unknown", "nan", "130"])
def test_bad_age(tmp_path, age):
    assert run_report(tmp_path, age=age)[0].returncode == 3


def test_population_warning_without_changing_score(tmp_path):
    run, out = run_report(tmp_path, age="55")
    assert run.returncode == 0
    assert outputs(out)["frailty_score"] == 2
    assert "65–101" in (out / "report.md").read_text()


def test_all_criteria_and_three_categories():
    from personal_report import calculate, classify
    values = {k: float(v) for k, v, _ in VALID}
    values.update(unintentional_weight_loss_over10lb=1, effort_response_code=2,
                  minnesota_activity_energy_ratio=382)
    result = calculate(values, "male")
    assert result["frailty_score"] == 5 and result["frailty_category"] == "frail"
    assert [classify(n) for n in range(6)] == ["robust", "prefrail", "prefrail", "frail", "frail", "frail"]


def test_exhaustion_either_question_and_female_activity_boundary():
    from personal_report import calculate
    values = {k: float(v) for k, v, _ in VALID}
    values.update(bmi_kg_m2=23.1, height_cm=159, dominant_grip_mean_kg=17.3,
                  minnesota_activity_energy_ratio=270)
    for left in range(4):
        for right in range(4):
            values.update(effort_response_code=left, get_going_response_code=right)
            result = calculate(values, "female")
            assert result["exhaustion_score"] == int(left in (2, 3) or right in (2, 3))
            assert result["low_activity_score"] == 0
            assert result["weakness_score"] == 1
    values["minnesota_activity_energy_ratio"] = 269
    assert calculate(values, "female")["low_activity_score"] == 1


@pytest.mark.parametrize("sex,bmi", [("male", 24.05), ("male", 26.05), ("female", 23.05), ("female", 26.05)])
def test_unprinted_bmi_gaps_are_not_interpolated(sex, bmi):
    from personal_report import grip_cutoff
    with pytest.raises(ValueError, match="BMI"):
        grip_cutoff(sex, bmi)
