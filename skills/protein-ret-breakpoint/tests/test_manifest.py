"""Source transcription checks plus engineering tests, NOT a printed personal example.

Written before the implementation. Figure 5 prints the breakpoint and its CI;
it does not print a person's total protein, body mass and computed readout.
Validation must therefore remain draft. Synthetic fixtures test only arithmetic.
"""
import json
import math
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import personal_report as report
import presets

MANIFEST = json.loads((ROOT / "skill.json").read_text())


def test_figure5_reference_transcription_not_reproduction():
    # Figure 5 caption: “break point=1.62 g protein/kg/day, p=0.079.”
    # “Solid arrow indicates 95% CI, (1.03 to 2.20).”
    assert presets.BREAKPOINT == 1.62
    assert presets.BREAKPOINT_CI == (1.03, 2.20)
    assert presets.MODEL_P == 0.079
    # Discussion, Muscle mass: “ranging from 0.9 ... to 2.4 ...”
    assert presets.STUDIED_INTAKE_RANGE == (0.9, 2.4)
    assert MANIFEST["validation"]["status"] == "draft"


def test_manifest_matches_presets():
    assert {x["key"]: x["unit"] for x in MANIFEST["inputs"]
            if x["from"] == "measurements"} == presets.INPUT_UNITS


def run(tmp_path, rows="weight_kg,100,kg\ntotal_protein_g_d,162,g/d\n", extra=()):
    path = tmp_path / "measurements.csv"
    path.write_text("marker,value,unit\n" + rows)
    return subprocess.run([sys.executable, str(ROOT / "scripts/personal_report.py"),
                           "--measurements", str(path), "--age", "40",
                           "--study-context", "eligible", "--out", str(tmp_path / "out"),
                           *extra], capture_output=True, text=True)


def outputs(tmp_path):
    return {k: v["value"] for k, v in json.loads(
        (tmp_path / "out/result.json").read_text())["outputs"].items()}


def test_synthetic_ratio_cli_and_report(tmp_path):
    # Synthetic arithmetic fixture, not a paper participant or validation example.
    assert run(tmp_path).returncode == 0
    result = outputs(tmp_path)
    assert result["protein_g_kg_d"] == pytest.approx(1.62)
    assert result["difference_from_breakpoint_g_kg_d"] == pytest.approx(0)
    assert result["breakpoint_position"] == "at_breakpoint"
    text = (tmp_path / "out/report.md").read_text()
    assert text.index("论文卡片") < text.index("你的读出")
    assert "10.1136/bjsports-2017-097608" in text
    assert "0.079" in text and "1.03" in text and "2.20" in text
    assert presets.BOUNDARY in text and "边界:" in text
    assert "仍在验证" in text


@pytest.mark.parametrize("value,position", [
    (0.9, "below_breakpoint"), (1.03, "below_breakpoint"),
    (1.62, "at_breakpoint"), (2.20, "above_breakpoint"),
    (2.4, "above_breakpoint"), (0.8, "outside_studied_range"),
    (4.4, "outside_studied_range"),
])
def test_printed_reference_boundaries(value, position):
    # These are reference comparisons, not fitted regression predictions.
    assert report.position(value) == position


def test_immediate_neighbors_are_not_rounded_into_breakpoint():
    assert report.position(math.nextafter(1.62, 0)) == "below_breakpoint"
    assert report.position(math.nextafter(1.62, 3)) == "above_breakpoint"


@pytest.mark.parametrize("rows,extra", [
    ("weight_kg,100,kg\ntotal_protein_g_d,162,mg/dL\n", []),
    ("weight_kg,1000,kg\ntotal_protein_g_d,162,g/d\n", []),
    ("weight_kg,0,kg\ntotal_protein_g_d,162,g/d\n", []),
    ("weight_kg,100,kg\n", []),
    ("weight_kg,100,kg\ntotal_protein_g_d,nan,g/d\n", []),
    ("体重,100,\n总蛋白摄入量,162,g/d\n", []),
    ("weight_kg,100,kg\n总蛋白摄入量,162,\n", []),
    ("weight_kg,100,kg\ntotal_protein_g_d,162,g/d\n", ["--age", "17"]),
    ("weight_kg,100,kg\ntotal_protein_g_d,162,g/d\n", ["--age", "bad"]),
    ("weight_kg,100,kg\ntotal_protein_g_d,162,g/d\n", ["--study-context", "unknown"]),
    ("weight_kg,100,kg\ntotal_protein_g_d,162,g/d\n", ["--study-context", "outside"]),
    ("weight_kg,100,kg\ntotal_protein_g_d,162,g/d\n", ["--sex", "bad"]),
    ("weight_kg,100,kg\nweight_kg,80,kg\ntotal_protein_g_d,162,g/d\n", []),
])
def test_input_problems(tmp_path, rows, extra):
    assert run(tmp_path, rows, extra).returncode == 3
    assert (tmp_path / "out/problems.json").exists()
    assert all(v is None for v in outputs(tmp_path).values())
    assert not (tmp_path / "out/levers.json").exists()
    text = (tmp_path / "out/report.md").read_text()
    assert "论文卡片" in text and presets.BOUNDARY in text
    assert "你的读出" not in text


def test_alias_and_exact_weight_conversion(tmp_path):
    assert run(tmp_path, "体重,100000,g\nTotal protein intake,162,g/d\n").returncode == 0
    assert outputs(tmp_path)["protein_g_kg_d"] == pytest.approx(1.62)
    assert run(tmp_path, "Body weight,200,lb\n总蛋白摄入量,162,g/d\n").returncode == 0
    assert outputs(tmp_path)["protein_g_kg_d"] == pytest.approx(162 / (200 * 0.45359237))


def test_user_scenario_and_sensitivity(tmp_path):
    target = tmp_path / "targets.csv"
    target.write_text("marker,value,unit\ntotal_protein_g_d,220,g/d\nweight_kg,110,kg\n")
    assert run(tmp_path, extra=["--targets", str(target)]).returncode == 0
    data = json.loads((tmp_path / "out/levers.json").read_text())
    assert data["schema"] == "longevity-levers/1"
    assert data["targets"]["protein_g_kg_d"] == pytest.approx(2)
    assert data["targets"]["protein_g_kg_d_delta"] == pytest.approx(2 - 1.62)
    by_key = {x["key"]: x for x in data["levers"]}
    assert by_key["total_protein_g_d"]["protein_g_kg_d"] == pytest.approx(2.20)
    assert by_key["weight_kg"]["protein_g_kg_d"] == pytest.approx(162 / 110)
    slopes = {x["key"]: x["protein_g_kg_d_per_unit"] for x in data["sensitivity"]}
    assert slopes == pytest.approx({"total_protein_g_d": 0.01, "weight_kg": -0.0162})
    assert "不是" in data["note_zh"]


def test_outside_range_is_arithmetic_only(tmp_path):
    assert run(tmp_path, "weight_kg,100,kg\ntotal_protein_g_d,440,g/d\n").returncode == 0
    assert outputs(tmp_path)["breakpoint_position"] == "outside_studied_range"
    assert "不作研究分档" in (tmp_path / "out/report.md").read_text()


def test_bad_targets_and_stale_outputs(tmp_path):
    target = tmp_path / "targets.csv"
    assert run(tmp_path).returncode == 0
    for row in ("unknown,20,g/d", "weight_kg,0,kg", "", "total_protein_g_d,200,mg/dL"):
        target.write_text("marker,value,unit\n" + row + "\n")
        assert run(tmp_path, extra=["--targets", str(target)]).returncode == 3
        assert all(v is None for v in outputs(tmp_path).values())
        assert not (tmp_path / "out/levers.json").exists()


def test_missing_arguments_have_structured_problems(tmp_path):
    proc = subprocess.run([sys.executable, str(ROOT / "scripts/personal_report.py"),
                           "--out", str(tmp_path / "out")], capture_output=True)
    assert proc.returncode == 3
    keys = {x["key"] for x in json.loads((tmp_path / "out/problems.json").read_text())["problems"]}
    assert keys >= {"weight_kg", "total_protein_g_d", "age", "study_context"}
