"""S2 transcription and software checks, NOT a reproduced patient example.

No matched individual inputs/output are printed in the article or S1–S3.
Synthetic panels below only test units, the stated formula and error handling.
"""
import csv
import json
import math
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import personal_report as report
import presets

MANIFEST = json.loads((ROOT / "skill.json").read_text())
# Transcribed from Supplementary Table S2(a), Eight-component column.
PRINTED = {
    "albumin_g_l": -0.028894491, "creatinine_umol_l": 0.0068392,
    "glucose_mmol_l": 0.104152143, "lymphocyte_pct": -0.011517186,
    "mcv_fl": 0.024864997, "rdw_pct": 0.241783074,
    "alp_u_l": 0.002104687, "wbc_10e3_ul": 0.061915138,
    "age": 0.077707238,
}
PANEL = [
    ("白蛋白", 42, "g/L"), ("肌酐", 88.4, "umol/L"),
    ("葡萄糖", 5.55, "mmol/L"), ("淋巴细胞百分比", 25, "%"),
    ("MCV", 90, "fL"), ("RDW-CV", 13, "%"),
    ("碱性磷酸酶", 70, "U/L"), ("白细胞计数", 6, "10^9/L"),
]


def write_csv(path, rows):
    with path.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["marker", "value", "unit"])
        writer.writerows(rows)
    return path


def run(tmp_path, rows=PANEL, age="60", targets=None):
    args = [sys.executable, str(ROOT / "scripts/personal_report.py"),
            "--biomarkers", str(write_csv(tmp_path / "input.csv", rows)),
            "--out", str(tmp_path / "out")]
    if age is not None:
        args += ["--age", age]
    if targets is not None:
        args += ["--targets", str(write_csv(tmp_path / "targets.csv", targets))]
    return subprocess.run(args, capture_output=True, text=True)


def test_s2_parameter_transcription_and_manifest():
    assert presets.WEIGHTS == PRINTED
    assert presets.INTERCEPT == -17.770519284
    assert (presets.GAMMA, presets.AGE_INTERCEPT, presets.LOG_SCALE, presets.AGE_SLOPE) == (
        0.007459589, 83.602451, 1, 0.085489137)
    specs = {s["key"]: s for s in MANIFEST["inputs"] if s["from"] == "measurements"}
    assert {key: s["unit"] for key, s in specs.items()} == presets.UNITS
    assert set(specs) == set(PRINTED) - {"age"}
    assert MANIFEST["validation"]["status"] == "draft"
    assert MANIFEST["validation"]["gap_zh"].startswith("预印本，未经同行评审")


def test_normal_result_obeys_published_transform(tmp_path):
    assert run(tmp_path).returncode == 0
    result = json.loads((tmp_path / "out/result.json").read_text())["outputs"]
    # Independent literal evaluation of S2 and the cited BioAge 120-month
    # Gompertz procedure. This is an algebra check, not a printed output.
    inputs = [42, 88.4, 5.55, 25, 90, 13, 70, 6, 60]
    xb = -17.770519284 + sum(w*x for w, x in zip(PRINTED.values(), inputs))
    mortality = 1 - math.exp(-math.exp(xb) * (math.exp(120 * 0.007459589)-1) / 0.007459589)
    expected = 83.602451 + math.log(-math.log1p(-mortality)) / 0.085489137
    assert result["phenoage"]["value"] == pytest.approx(expected, abs=1e-10)
    assert result["phenoage_advance"]["value"] == pytest.approx(expected - 60, abs=1e-10)
    text = (tmp_path / "out/report.md").read_text()
    assert text.index("## 论文卡片") < text.index("## 你的结果")
    assert "10.64898/2026.10.15.26365671" in text
    assert "预印本，未经同行评审" in text
    assert presets.BOUNDARY in text


def test_units_convert_to_identical_readout(tmp_path):
    assert run(tmp_path).returncode == 0
    original = json.loads((tmp_path / "out/result.json").read_text())
    alternate = list(PANEL)
    alternate[:3] = [("ALB", 4.2, "g/dL"), ("CREA", 1, "mg/dL"), ("GLU", 100, "mg/dL")]
    assert run(tmp_path, alternate).returncode == 0
    assert json.loads((tmp_path / "out/result.json").read_text()) == original


@pytest.mark.parametrize("rows,age", [
    (PANEL[:-1], "60"),
    ([*PANEL[:5], ("RDW-CV", 42, "fL"), *PANEL[6:]], "60"),
    ([("白蛋白", 700, "g/L"), *PANEL[1:]], "60"),
    ([*PANEL[:2], ("葡萄糖", 6, ""), *PANEL[3:]], "60"),
    (PANEL, None), (PANEL, "bad"), (PANEL, "nan"), (PANEL, "400"),
    ([("白蛋白", "nan", "g/L"), *PANEL[1:]], "60"),
])
def test_bad_inputs_exit_three_and_clear_stale_results(tmp_path, rows, age):
    assert run(tmp_path).returncode == 0
    result = run(tmp_path, rows, age)
    assert result.returncode == 3, result.stderr
    out = tmp_path / "out"
    assert json.loads((out / "problems.json").read_text())["problems"]
    assert not (out / "result.json").exists()
    assert not (out / "levers.json").exists()
    text = (out / "report.md").read_text()
    assert "这次没有计算" in text and "## 你的结果" not in text
    assert "## 论文卡片" in text and presets.BOUNDARY in text


def test_targets_sensitivity_and_combined_deltas(tmp_path):
    targets = [("白蛋白", 4.4, "g/dL"), ("葡萄糖", 5, "mmol/L")]
    assert run(tmp_path, targets=targets).returncode == 0
    data = json.loads((tmp_path / "out/levers.json").read_text())
    assert data["schema"] == "longevity-levers/1"
    by_key = {s["key"]: s for s in data["sensitivity"]}
    for key, weight in PRINTED.items():
        slope = weight / 0.085489137
        assert by_key[key]["years_per_unit"] == pytest.approx(slope)
    assert by_key["age"]["modifiable"] is False
    deltas = {r["key"]: r["phenoage_delta"] for r in data["levers"]}
    assert deltas["albumin_g_l"] == pytest.approx(-0.028894491 * (44-42) / 0.085489137)
    assert deltas["glucose_mmol_l"] == pytest.approx(0.104152143 * (5-5.55) / 0.085489137)
    assert data["targets"]["phenoage_delta"] == pytest.approx(sum(deltas.values()))
    assert data["targets"]["phenoage"] == pytest.approx(data["current"]["phenoage"] + sum(deltas.values()))


@pytest.mark.parametrize("targets", [[("葡萄糖", 5, "fL")], [("age", 40, "a")], [("CRP", 1, "mg/L")]])
def test_bad_targets_are_not_silently_ignored(tmp_path, targets):
    assert run(tmp_path, targets=targets).returncode == 3
    assert not (tmp_path / "out/levers.json").exists()


def test_extreme_valid_panel_stays_finite():
    values = {s["key"]: s["range"][1] for s in MANIFEST["inputs"] if "range" in s}
    assert math.isfinite(report.phenotypic_age(values))
