"""Expectations transcribed from Extended Data Tables 1 and 8 before implementation."""
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def run(tmp_path, nfl="100", unit="pg/mL", cohort="1", assay="1", age="101", sex="female", horizon="3", text=None):
    source = tmp_path / "measurements.csv"
    source.write_text(text if text is not None else
                      f"item,value,unit\nplasma_nfl_pg_ml,{nfl},{unit}\ncohort_code,{cohort},1\nassay_code,{assay},1\nhorizon_years,{horizon},a\n")
    args = [sys.executable, str(ROOT / "scripts/personal_report.py"),
            "--measurements", str(source), "--out", str(tmp_path / "out")]
    if age is not None:
        args += ["--age", age]
    if sex is not None:
        args += ["--sex", sex]
    return subprocess.run(args, capture_output=True, text=True), tmp_path / "out"


def outputs(out):
    return {k: v["value"] for k, v in json.loads((out / "result.json").read_text())["outputs"].items()}


def test_table8_dutch_100_printed_example(tmp_path):
    # Table 8 Dutch row: 100 | 0.80 (0.76, 0.84) | -0.4 | 63.3 (57.1, 69.6)
    # | 1.29 (1.19, 1.39) | -1.3 | 33.3 (26.8, 39.7)
    # | 1.50 (1.36, 1.65) | -2.3 | 12.6 (7.9, 17.3)
    p, out = run(tmp_path)
    assert p.returncode == 0, p.stderr
    got = outputs(out)
    assert got["nfl_tertile"] == 3
    assert got["lookup_status"] == "exact_printed_row"
    from personal_report import lookup
    row, = lookup(100, 1)["reference_rows"]
    assert got["lower_reference_nfl_pg_ml"] == got["upper_reference_nfl_pg_ml"] == 100
    assert got["lower_survival_pct"] == got["upper_survival_pct"] == 12.6
    assert got["lower_rmst_years"] == 1.50
    assert got["lower_delta_months"] == -2.3
    assert row["nfl_pg_ml"] == 100
    assert row["horizons_years"] == [1, 2, 3]
    assert row["rmst_years"] == [0.80, 1.29, 1.50]
    assert row["rmst_ci_years"] == [[0.76, 0.84], [1.19, 1.39], [1.36, 1.65]]
    assert row["delta_months"] == [-0.4, -1.3, -2.3]
    assert row["survival_pct"] == [63.3, 33.3, 12.6]
    assert row["survival_ci_pct"] == [[57.1, 69.6], [26.8, 39.7], [7.9, 17.3]]
    report = (out / "report.md").read_text()
    assert report.index("论文卡片") < report.index("你的测量与队列参照")
    assert "预印本，未经同行评审" in report
    assert "边界:" in report and "不是你的个人死亡概率或剩余寿命" in report


def test_table8_other_cohorts():
    from personal_report import lookup
    # Table 8 Danish centenarians, median 49.3; nonagenarians, median 34.1.
    r = lookup(49.3, 2)["reference_rows"][0]
    assert r["survival_pct"] == [77.1, 46.8, 24.6]
    assert r["rmst_years"] == [0.91, 1.53, 1.88]
    r = lookup(34.1, 3)["reference_rows"][0]
    assert r["horizons_years"] == [2, 4, 6]
    assert r["survival_pct"] == [74.9, 44.4, 22.1]
    assert r["rmst_years"] == [1.77, 2.96, 3.60]


@pytest.mark.parametrize("cohort,cut1,cut2,minimum,maximum", [
    (1, 40.8, 63.6, 11.9, 378.6), (2, 42.0, 59.8, 22.0, 460.9),
    (3, 29.6, 45.3, 13.9, 384.7),
])
def test_table1_upper_limits(cohort, cut1, cut2, minimum, maximum):
    from personal_report import lookup
    assert lookup(minimum, cohort)["nfl_tertile"] == 1
    assert lookup(cut1, cohort)["nfl_tertile"] == 1
    assert lookup(cut1 + 0.01, cohort)["nfl_tertile"] == 2
    assert lookup(cut2, cohort)["nfl_tertile"] == 2
    assert lookup(cut2 + 0.01, cohort)["nfl_tertile"] == 3
    assert lookup(maximum, cohort)["nfl_tertile"] == 3
    for value in (minimum - 0.1, maximum + 0.1):
        r = lookup(value, cohort)
        assert r["nfl_tertile"] is None
        assert r["reference_rows"] == []
        assert r["lookup_status"] == "outside_observed_range"


def test_between_rows_does_not_interpolate():
    from personal_report import lookup
    r = lookup(75, 1)
    assert r["lookup_status"] == "between_printed_rows"
    assert [x["nfl_pg_ml"] for x in r["reference_rows"]] == [50.5, 100]
    assert [x["survival_pct"][0] for x in r["reference_rows"]] == [69.5, 63.3]


def test_manifest_and_units(tmp_path):
    import presets
    m = json.loads((ROOT / "skill.json").read_text())
    for key, (unit, bounds) in presets.INPUT_SPECS.items():
        s = next(x for x in m["inputs"] if x["key"] == key)
        assert s["unit"] == unit and s["range"] == list(bounds)
    s = next(x for x in m["inputs"] if x["key"] == "plasma_nfl_pg_ml")
    assert s["accept"] == {"ng/L": 1, "ng/mL": 1000}
    assert s["unit_required"] is True
    assert m["validation"]["status"] == "draft"
    assert m["validation"]["gap_zh"].startswith("预印本，未经同行评审")
    for value, unit in [(100, "ng/L"), (0.1, "ng/mL")]:
        p, out = run(tmp_path, nfl=str(value), unit=unit)
        assert p.returncode == 0, p.stderr
        assert outputs(out)["lower_survival_pct"] == 12.6


@pytest.mark.parametrize("kwargs", [
    {"unit": "mg/dL"}, {"unit": ""}, {"nfl": "100001"}, {"nfl": "-1"},
    {"nfl": "nan"}, {"nfl": "<100"}, {"age": None}, {"age": "91"},
    {"age": "108"}, {"age": "nan"}, {"sex": None}, {"sex": "unknown"},
    {"horizon": "4"}, {"horizon": "1.5"}, {"cohort": "1.5"}, {"cohort": "4"}, {"assay": "2"}, {"assay": "0"},
    {"text": "item,value,unit\ncohort_code,1,1\nassay_code,1,1\n"},
    {"text": "item,value,unit\nplasma_nfl_pg_ml,100,pg/mL\n"},
    {"text": "item,value,unit\nplasma_nfl_pg_ml,100,pg/mL\ncohort_code,1,1\nassay_code,1,1\nNfL,50,pg/mL\n"},
])
def test_input_problems_exit_3(tmp_path, kwargs):
    p, out = run(tmp_path, **kwargs)
    assert p.returncode == 3, p.stderr
    assert json.loads((out / "problems.json").read_text())["problems"]
    assert not (out / "result.json").exists()
    report = (out / "report.md").read_text()
    assert "论文卡片" in report and "边界:" in report
    assert "你的测量与队列参照" not in report


def test_stale_output_removed(tmp_path):
    assert run(tmp_path)[0].returncode == 0
    _, out = run(tmp_path, unit="mg/dL")
    assert not (out / "result.json").exists()
    assert run(tmp_path)[0].returncode == 0
    assert not (out / "problems.json").exists()


@pytest.mark.parametrize("cohort,age,horizon,expected", [("2", "100", "2", 32.5), ("3", "93", "6", 12.1)])
def test_danish_cli_printed_100(tmp_path, cohort, age, horizon, expected):
    # Table 8, 100 pg/mL: Danish centenarians 2 y S=32.5%; nonagenarians 6 y S=12.1%.
    p, out = run(tmp_path, cohort=cohort, assay="2", age=age, horizon=horizon)
    assert p.returncode == 0, p.stderr
    assert outputs(out)["lower_survival_pct"] == expected


def test_alias_and_bracket_cli(tmp_path):
    p, out = run(tmp_path, text="项目,结果,单位\n血浆神经丝轻链,75,pg/mL\n参考队列,1,1\n检测方法编码,1,1\n时间窗,1,a\n")
    assert p.returncode == 0, p.stderr
    got = outputs(out)
    assert got["lower_reference_nfl_pg_ml"] == 50.5
    assert got["upper_reference_nfl_pg_ml"] == 100
    assert got["lower_survival_pct"] == 69.5
    assert got["upper_survival_pct"] == 63.3


def test_outside_range_cli(tmp_path):
    p, out = run(tmp_path, nfl="500")
    assert p.returncode == 0, p.stderr
    got = outputs(out)
    assert got["lookup_status"] == "outside_observed_range"
    assert got["nfl_tertile"] is None
    assert all(v is None for k, v in got.items() if k.startswith(("lower_", "upper_")))
