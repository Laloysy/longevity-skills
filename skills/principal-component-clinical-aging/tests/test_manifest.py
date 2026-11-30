"""LinAge on two made-up people, the inputs skill.json declares, and how wrong input is refused.

The reproduction of the authors' printed values is tests/test_paper_examples.py. Here the expected LinAge of each
made-up person is recomputed independently from the 61 published parameters (presets.PARAMS) with the model equation
of the Methods, and pinned to the value the script gave once the reproduction passed.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import personal_report
import skillkit
from presets import C1, CHRON_AGE_BETA_PER_MONTH, COMORBIDITIES, PARAMS, SELF_HEALTH_KEYS

MANIFEST = json.loads((ROOT / "skill.json").read_text(encoding="utf-8"))
TOL = 1e-9

# Two made-up people (not NHANES participants): plausible values chosen for this test. The paper's own subjects,
# whose printed LinAge the script reproduces to 1e-9 years, are in tests/test_paper_examples.py; their raw inputs are
# kept outside the skill (repository root, tests/reference_repro/).
SYNTH_MALE = {
    "pulse_per_min": 72, "sbp_mmhg": 131, "dbp_mmhg": 82, "bmi_kg_m2": 27.4, "iron_umol_l": 18.2,
    "tibc_umol_l": 60.5, "tsat_pct": 30, "ferritin_ug_l": 150, "folate_nmol_l": 25.0, "b12_pmol_l": 350.0,
    "cotinine_ng_ml": 0.05, "tc_mmol_l": 5.1, "hdl_mmol_l": 1.12, "wbc_10e9_l": 6.8, "lymph_pct": 30.0,
    "mono_pct": 8.0, "neut_pct": 58.0, "eos_pct": 3.0, "baso_pct": 1.0, "lymph_10e9_l": 2.0, "mono_10e9_l": 0.5,
    "neut_10e9_l": 3.9, "baso_10e9_l": 0.1, "rbc_10e12_l": 4.8, "hgb_g_dl": 14.8, "hct_pct": 44.0, "mcv_fl": 91.0,
    "mch_pg": 30.8, "mchc_g_dl": 33.6, "rdw_pct": 13.1, "plt_10e9_l": 240, "mpv_fl": 8.9, "crp_mg_dl": 0.25,
    "fibrinogen_g_l": 3.4, "hba1c_pct": 5.8, "ntprobnp_pg_ml": 60.0, "albumin_g_l": 44, "alt_u_l": 28,
    "ast_u_l": 24, "alp_u_l": 72, "urea_mmol_l": 5.5, "calcium_mmol_l": 2.38, "bicarbonate_mmol_l": 25,
    "ggt_u_l": 35, "glucose_mmol_l": 5.6, "ldh_u_l": 160, "phosphorus_mmol_l": 1.1, "tbil_umol_l": 11.0,
    "total_protein_g_l": 72, "tg_mmol_l": 1.6, "uric_acid_umol_l": 380.0, "creatinine_umol_l": 88.0,
    "sodium_mmol_l": 140.0, "potassium_mmol_l": 4.2, "chloride_mmol_l": 103.0, "globulin_g_l": 28,
    "acr_mg_g": 8.5,
    # comorbidity index 1/22, self-health index 0, HUQ050 code 2.
    "hypertension": 1, "diabetes": 0, "huq050": 2,
}

SYNTH_FEMALE = {
    "pulse_per_min": 76, "sbp_mmhg": 124, "dbp_mmhg": 76, "bmi_kg_m2": 24.1, "iron_umol_l": 15.0,
    "tibc_umol_l": 64.0, "tsat_pct": 24, "ferritin_ug_l": 80, "folate_nmol_l": 33.0, "b12_pmol_l": 420.0,
    "cotinine_ng_ml": 0.03, "tc_mmol_l": 5.6, "hdl_mmol_l": 1.55, "wbc_10e9_l": 6.1, "lymph_pct": 33.0,
    "mono_pct": 7.0, "neut_pct": 56.0, "eos_pct": 2.5, "baso_pct": 0.5, "lymph_10e9_l": 2.0, "mono_10e9_l": 0.4,
    "neut_10e9_l": 3.4, "baso_10e9_l": 0.0, "rbc_10e12_l": 4.4, "hgb_g_dl": 13.6, "hct_pct": 40.5, "mcv_fl": 92.0,
    "mch_pg": 30.9, "mchc_g_dl": 33.6, "rdw_pct": 13.0, "plt_10e9_l": 265, "mpv_fl": 9.0, "crp_mg_dl": 0.18,
    "fibrinogen_g_l": 3.2, "hba1c_pct": 5.6, "ntprobnp_pg_ml": 95.0, "albumin_g_l": 43, "alt_u_l": 19,
    "ast_u_l": 21, "alp_u_l": 80, "urea_mmol_l": 5.0, "calcium_mmol_l": 2.36, "bicarbonate_mmol_l": 25,
    "ggt_u_l": 22, "glucose_mmol_l": 5.2, "ldh_u_l": 170, "phosphorus_mmol_l": 1.15, "tbil_umol_l": 9.0,
    "total_protein_g_l": 71, "tg_mmol_l": 1.2, "uric_acid_umol_l": 280.0, "creatinine_umol_l": 64.0,
    "sodium_mmol_l": 140.0, "potassium_mmol_l": 4.1, "chloride_mmol_l": 104.0, "globulin_g_l": 28,
    "acr_mg_g": 6.0,
    # comorbidity index 3/22; self-health index 1 = fair x 2 x (1 - 0.5 better); HUQ050 code 3.
    "hypertension": 1, "arthritis": 1, "osteoporosis": 1,
    "fair_general_health": 1, "better_current_health": 1, "huq050": 3,
}
FEMALE_AGE = 62
FEMALE_LINAGE = 64.23387476907787


def _csv(path: Path, values: dict, units: dict | None = None) -> Path:
    units = units or {}
    rows = [f"{key},{value!r},{units.get(key, '')}" for key, value in values.items()]
    path.write_text("item,value,unit\n" + "\n".join(rows) + "\n", encoding="utf-8")
    return path


def _run(tmp_path: Path, values: dict, age, sex, units=None, name="out"):
    out = tmp_path / name
    code = personal_report.main(["--measurements", str(_csv(tmp_path / f"{name}.csv", values, units)),
                                 "--age", str(age), "--sex", sex, "--out", str(out)])
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))["outputs"]
    return code, {key: item["value"] for key, item in result.items()}, out


def _independent_linage(values: dict, age: float, sex: str, comorbidity: float, self_health: float, huq: float) -> float:
    """deltaBioAge = C1 + beta0 x months + sum(beta_i x (x_i - median_i) / MAD_i), written out again from the Methods."""
    import math

    derived = {"comorbidity_index": comorbidity, "self_health_index": self_health, "healthcare_use_code": huq,
               "ldl_mmol_l": values["tc_mmol_l"] - values["tg_mmol_l"] / 5 - values["hdl_mmol_l"]}
    total = C1[sex] + CHRON_AGE_BETA_PER_MONTH[sex] * age * 12
    for _code, key, transform, men, women in PARAMS:
        median, mad, beta = men if sex == "male" else women
        x = derived[key] if key in derived else values[key]
        if transform == "ln":
            x = math.log(x)
        elif transform == "cotinine_bins":
            x = 0 if x < 10 else 1 if x < 100 else 2 if x < 200 else 3
        total += beta * (x if median is None else (x - median) / mad)
    return age + total


def test_made_up_man(tmp_path: Path):
    code, result, _out = _run(tmp_path, SYNTH_MALE, 55, "male")
    assert code == 0 and result["missing_count"] == 0
    assert result["comorbidity_index"] == pytest.approx(1 / 22, abs=TOL)
    assert result["ldl_mmol_l"] == pytest.approx(3.66, abs=TOL)
    assert result["linage_years"] == pytest.approx(_independent_linage(SYNTH_MALE, 55, "male", 1 / 22, 0, 2), abs=TOL)
    assert result["linage_years"] == pytest.approx(54.915207831373024, abs=TOL)


def test_made_up_woman(tmp_path: Path):
    code, result, _out = _run(tmp_path, SYNTH_FEMALE, FEMALE_AGE, "女")
    assert code == 0
    assert result["comorbidity_index"] == pytest.approx(3 / 22, abs=TOL)
    assert result["self_health_index"] == 1
    assert result["healthcare_use_code"] == 3
    expected = _independent_linage(SYNTH_FEMALE, FEMALE_AGE, "female", 3 / 22, 1, 3)
    assert result["linage_years"] == pytest.approx(expected, abs=TOL)
    assert result["linage_years"] == pytest.approx(FEMALE_LINAGE, abs=TOL)


def test_command_line_reads_the_same_file(tmp_path: Path):
    path = _csv(tmp_path / "m.csv", SYNTH_FEMALE)
    out = tmp_path / "cli"
    done = subprocess.run([sys.executable, str(ROOT / "scripts" / "personal_report.py"), "--measurements", str(path),
                           "--age", str(FEMALE_AGE), "--sex", "女", "--out", str(out)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    result = json.loads((out / "result.json").read_text(encoding="utf-8"))["outputs"]
    assert result["linage_years"]["value"] == pytest.approx(FEMALE_LINAGE, abs=TOL)


def test_other_units_and_lab_names_give_the_same_linage(tmp_path: Path):
    values = dict(SYNTH_FEMALE)
    names = {"tc_mmol_l": "总胆固醇", "hdl_mmol_l": "HDL-C", "tg_mmol_l": "甘油三酯", "glucose_mmol_l": "血糖",
             "crp_mg_dl": "超敏C反应蛋白", "hgb_g_dl": "血红蛋白", "albumin_g_l": "ALB", "creatinine_umol_l": "肌酐"}
    converted = dict(values)
    units = {}
    converted["tc_mmol_l"] = values["tc_mmol_l"] / 0.02586; units["tc_mmol_l"] = "mg/dL"
    converted["crp_mg_dl"] = values["crp_mg_dl"] * 10; units["crp_mg_dl"] = "mg/L"
    converted["hgb_g_dl"] = values["hgb_g_dl"] * 10; units["hgb_g_dl"] = "g/L"
    renamed = {names.get(key, key): value for key, value in converted.items()}
    renamed_units = {names.get(key, key): unit for key, unit in units.items()}
    renamed_units.update({"甘油三酯": "mmol/L"})
    code, result, _out = _run(tmp_path, renamed, FEMALE_AGE, "female", renamed_units)
    assert code == 0
    assert result["linage_years"] == pytest.approx(FEMALE_LINAGE, abs=1e-6)


def test_manifest_matches_the_script():
    keys = [spec["key"] for spec in skillkit.input_specs(MANIFEST)]
    model = [key for _code, key, _t, _m, _f in PARAMS
             if key not in ("comorbidity_index", "self_health_index", "healthcare_use_code", "ldl_mmol_l")]
    assert keys[: len(model)] == model
    assert keys[len(model): len(model) + 22] == [key for key, _label, _item in COMORBIDITIES]
    assert keys[len(model) + 22:] == [*SELF_HEALTH_KEYS, "huq050", "healthcare_visits_past_year"]
    assert len(PARAMS) == 61
    profile = {spec["key"]: spec for spec in skillkit.input_specs(MANIFEST, "profile")}
    assert profile["age"]["required"] and profile["sex"]["required"]
    assert MANIFEST["inputs_status"] == "verified"
    assert MANIFEST["entry"]["sex_flag"] == "--sex"
    assert {item["key"] for item in MANIFEST["outputs"]} >= {"linage_years", "linage_delta_years", "missing_count"}


@pytest.mark.parametrize("change, units, age, sex, kind", [
    ({"crp_mg_dl": 1.2}, {"crp_mg_dl": "mmol/L"}, 62, "female", "unit"),
    ({"tc_mmol_l": 220}, {}, 62, "female", "range"),
    ({"hypertension": 2}, {}, 62, "female", "range"),
    ({"poor_general_health": 1}, {}, 62, "female", "parse"),
    ({}, {}, None, "female", "missing"),
    ({}, {}, 62, "", "missing"),
    ({}, {}, 30, "female", "range"),
])
def test_wrong_or_missing_input_exits_3(tmp_path: Path, change, units, age, sex, kind):
    values = dict(SYNTH_FEMALE, **change)
    path = _csv(tmp_path / "bad.csv", values, units)
    argv = ["--measurements", str(path), "--sex", sex, "--out", str(tmp_path / "bad")]
    if age is not None:
        argv += ["--age", str(age)]
    assert personal_report.main(argv) == skillkit.EXIT_INPUT_PROBLEM
    problems = json.loads((tmp_path / "bad" / "problems.json").read_text(encoding="utf-8"))["problems"]
    assert kind in {item["kind"] for item in problems}
    result = json.loads((tmp_path / "bad" / "result.json").read_text(encoding="utf-8"))["outputs"]
    assert result["linage_years"]["value"] is None


def test_crp_needs_a_unit_when_named_by_label(tmp_path: Path):
    values = {("C反应蛋白" if key == "crp_mg_dl" else key): value for key, value in SYNTH_FEMALE.items()}
    code, _result, out = _run(tmp_path, values, FEMALE_AGE, "female")
    assert code == skillkit.EXIT_INPUT_PROBLEM
    problems = json.loads((out / "problems.json").read_text(encoding="utf-8"))["problems"]
    assert {item["kind"] for item in problems} == {"unit_missing"}


def test_no_lab_at_all_exits_3(tmp_path: Path):
    path = _csv(tmp_path / "q.csv", {"hypertension": 1})
    assert personal_report.main(["--measurements", str(path), "--age", "60", "--sex", "male",
                                 "--out", str(tmp_path / "q")]) == skillkit.EXIT_INPUT_PROBLEM


def test_missing_items_count_zero_and_are_reported(tmp_path: Path):
    values = {key: value for key, value in SYNTH_MALE.items() if key not in ("ntprobnp_pg_ml", "fibrinogen_g_l")}
    code, result, out = _run(tmp_path, values, 55, "male")
    assert code == 0
    assert result["missing_count"] == 2
    # Weights of the two missing parameters for men, Supplementary Table 7: SSBNP 1.7226, LBDFBSI 1.0257.
    assert result["missing_weight_years"] == pytest.approx(1.7226 + 1.0257)
    text = (out / "report.md").read_text(encoding="utf-8")
    assert "N端脑钠肽前体" in text and "纤维蛋白原" in text
