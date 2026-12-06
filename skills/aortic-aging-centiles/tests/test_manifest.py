"""Expected values below are printed in Supplementary Table S6 / Results.

Written before the implementation. These are reference quantiles for specified
age/sex, not fitted expectations or outputs copied from our implementation.
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from presets import load_reference, reference_value, score


def test_s6_female_ascending_diameter():
    # S6: phenotype/category/sex/curve_type/centile/statistic/value/age_at_value.
    # ascending_aorta_mean_diameter_cm Diameter Female centile 2.5 minimum
    # 1.41650920946926 18; centile 50 minimum 1.91262210999604 18;
    # centile 97.5 minimum 2.36306555324402 18.
    for centile, value in [(2.5, 1.41650920946926),
                           (50, 1.91262210999604),
                           (97.5, 2.36306555324402)]:
        assert reference_value("ascending_aorta_mean_diameter_cm", "female", 18,
                               centile) == pytest.approx(value, abs=1e-10)
        assert score("ascending_aorta_mean_diameter_cm", "female", 18,
                     value)["centile"] == pytest.approx(centile, abs=1e-7)


def test_s6_female_arch_height():
    # S6: arch_height_cm Length Female centile 50 minimum
    # 0.274204279122914 18 0.269488515018286 0.279504704555579 18 18.
    assert reference_value("arch_height_cm", "female", 18, 50) == pytest.approx(
        0.274204279122914, abs=1e-10)
    assert score("arch_height_cm", "female", 18,
                 0.274204279122914)["centile"] == pytest.approx(50, abs=1e-7)


def test_results_printed_overall_diameter():
    # Results, Global aortic aging patterns: 1.83 -> 2.70 cm (males),
    # 1.64 -> 2.42 cm (females), ages 18 and 86. Rounding to 0.01 cm.
    for sex, age, expected in [("male", 18, 1.83), ("male", 86, 2.70),
                               ("female", 18, 1.64), ("female", 86, 2.42)]:
        assert reference_value("overall_mean_diameter_cm", sex, age, 50) == pytest.approx(
            expected, abs=0.005)


def test_entire_frozen_table_matches_released_quantiles():
    import numpy as np
    from aac_reference import quantile_value, cdf_prob
    table = load_reference()
    for family, frame in table.groupby("family"):
        params = [frame[p].to_numpy(float) for p in ("mu", "sigma", "nu", "tau")]
        for p in (2.5, 5, 10, 25, 50, 75, 90, 95, 97.5):
            printed = frame[f"c{p:g}"].to_numpy(float)
            np.testing.assert_allclose(quantile_value(family, *params, p / 100),
                                       printed, rtol=1e-9, atol=1e-10)
            np.testing.assert_allclose(cdf_prob(family, *params, printed) * 100,
                                       p, rtol=0, atol=1e-7)


def test_manifest_data_units_and_provenance():
    import hashlib
    from presets import MEASURES, AGE_RANGE
    manifest = json.loads((ROOT / "skill.json").read_text())
    inputs = {s["key"]: s for s in manifest["inputs"] if s["from"] == "measurements"}
    assert set(inputs) == set(MEASURES) == set(load_reference()["phenotype"])
    for key, (label, low, high) in MEASURES.items():
        assert inputs[key]["label_zh"] == label
        assert inputs[key]["unit"] == "cm"
        assert inputs[key]["range"] == [low, high]
        assert inputs[key]["accept"]["mm"] == 0.1
        assert inputs[key]["unit_required"] is True
    for _, frame in load_reference().groupby(["phenotype", "sex"]):
        assert (frame.age.min(), frame.age.max()) == AGE_RANGE
        assert len(frame) == 325 and frame.age.is_unique
    for data in manifest["data_files"]:
        assert hashlib.sha256((ROOT / data["path"]).read_bytes()).hexdigest() == data["sha256"]
    assert manifest["inputs_status"] == "verified"
    assert manifest["validation"]["status"] == "draft"
    assert manifest["validation"]["gap_zh"].startswith("预印本，未经同行评审")
    assert manifest["validation"]["examples"]


def run_report(tmp_path, text, *, age="18", sex="female", protocol="agt-preprint-v1"):
    import personal_report
    path = tmp_path / "input.csv"
    path.write_text(text, encoding="utf-8")
    out = tmp_path / "out"
    args = ["--measurements", str(path), "--out", str(out)]
    for flag, value in (("--age", age), ("--sex", sex), ("--protocol", protocol)):
        if value is not None:
            args += [flag, value]
    return personal_report.main(args), out


S6_INPUT = "marker,value,unit\nascending_aorta_mean_diameter_cm,1.91262210999604,cm\n"


@pytest.mark.parametrize("row", [
    "ascending_aorta_mean_diameter_cm,1.91262210999604,cm",
    "升主动脉平均直径,19.1262210999604,mm",
    "ascending aorta mean diameter,1.91262210999604,cm",
])
def test_report_result_reproduces_s6_and_unit_conversion(tmp_path, row):
    code, out = run_report(tmp_path, "marker,value,unit\n" + row + "\n")
    assert code == 0
    values = json.loads((out / "result.json").read_text())["outputs"]
    prefix = "ascending_aorta_mean_diameter_cm"
    assert values[prefix + "_centile"]["value"] == pytest.approx(50, abs=1e-7)
    assert values[prefix + "_p50"]["value"] == pytest.approx(1.91262210999604, abs=1e-10)
    assert values[prefix + "_p025"]["value"] == pytest.approx(1.41650920946926, abs=1e-10)
    assert values[prefix + "_p975"]["value"] == pytest.approx(2.36306555324402, abs=1e-10)
    assert len(values) == 5  # Missing optional measurements are not imputed.
    report = (out / "report.md").read_text()
    from presets import BOUNDARY
    assert report.index("## 论文卡片") < report.index("## 你的参考位置")
    assert "10.64898/2026.06.25.26356450" in report
    assert BOUNDARY in report and "预印本，未经同行评审" in report
    assert not (out / "problems.json").exists()


@pytest.mark.parametrize("text", [
    "marker,value,unit\n升主动脉平均直径,1.9,mg/L\n",
    "marker,value,unit\n升主动脉平均直径,1.9,\n",
    "marker,value,unit\nascending_aorta_mean_diameter_cm,190,cm\n",
    "marker,value,unit\nascending_aorta_mean_diameter_cm,-1,cm\n",
    "marker,value,unit\nascending_aorta_mean_diameter_cm,nan,cm\n",
    "marker,value,unit\nascending_aorta_mean_diameter_cm,inf,cm\n",
    "marker,value,unit\nascending_aorta_mean_diameter_cm,abc,cm\n",
    "marker,value,unit\n",
    "marker,value,unit\n主动脉最大直径,3.5,cm\n",
    S6_INPUT + "ascending_aorta_mean_diameter_cm,3.5,cm\n",
    S6_INPUT + "overall_mean_diameter_cm,2,cm,unexpected\n",
    S6_INPUT + "aortic_arch_mean_curvature,0.1,1/mm\n",
])
def test_bad_measurements_stop_and_clear_old_result(tmp_path, text):
    assert run_report(tmp_path, S6_INPUT)[0] == 0
    code, out = run_report(tmp_path, text)
    assert code == 3
    assert json.loads((out / "problems.json").read_text())["problems"]
    assert all(s["value"] is None for s in json.loads((out / "result.json").read_text())["outputs"].values())
    report = (out / "report.md").read_text()
    assert "这次没有计算" in report and "## 你的参考位置" not in report
    assert "## 论文卡片" in report and "边界:" in report


@pytest.mark.parametrize("override", [
    {"age": None}, {"age": "17.99"}, {"age": "99.01"}, {"age": "nan"},
    {"age": "inf"}, {"age": "eighteen"}, {"sex": None}, {"sex": "unknown"},
    {"protocol": None}, {"protocol": "agt-v2"}, {"protocol": "manual-ct"},
])
def test_missing_or_wrong_profile_and_protocol(tmp_path, override):
    code, out = run_report(tmp_path, S6_INPUT, **override)
    assert code == 3
    assert (out / "problems.json").exists()


def test_missing_file_reports_problem(tmp_path):
    import personal_report
    out = tmp_path / "out"
    assert personal_report.main(["--measurements", str(tmp_path / "absent.csv"),
                                 "--out", str(out)]) == 3
    assert (out / "problems.json").exists()


def test_actual_cli_exit_status_and_s6_result(tmp_path):
    import subprocess
    path = tmp_path / "cli.csv"
    out = tmp_path / "out"
    args = [sys.executable, str(ROOT / "scripts/personal_report.py"), "--measurements", str(path),
            "--age", "18", "--sex", "female", "--protocol", "agt-preprint-v1", "--out", str(out)]
    for text in ("marker,value,unit\n升主动脉平均直径,1.9,mg/L\n",
                 "marker,value,unit\n升主动脉平均直径,190,cm\n", S6_INPUT):
        path.write_text(text)
        proc = subprocess.run(args, capture_output=True, text=True)
        assert proc.returncode == (0 if text == S6_INPUT else 3), proc.stderr
    assert not (out / "problems.json").exists()
    value = json.loads((out / "result.json").read_text())["outputs"]["ascending_aorta_mean_diameter_cm_centile"]["value"]
    assert value == pytest.approx(50, abs=1e-7)
