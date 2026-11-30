"""Third review round, H1 (clinical v2 and command exit codes). Inputs are the reviewers' reproduction inputs
(/private/tmp/rr3/t/g1f.py, /private/tmp/rl3/g1/p10.py, /private/tmp/rl3/g1/rc.py); made-up numbers, none from any benchmark."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.lk import assess, clinical_v2 as cv  # noqa: E402
from tools.lk.cli import main  # noqa: E402
from tools.lk.library import Library  # noqa: E402

LIB = Library(ROOT)
G1F = "Albumin 45 g/L\nCreatinine 80 umol/L\nGlucose 5 mmol/L\nCRP 1 mg/L\n"


def _surv(bg):
    payload = {"panel_text": G1F, "age": 60, "sex": "male"}
    if bg is not None:
        payload["background"] = bg
    return assess.assess(LIB, payload)["people"][0]["survival_v2"]


def _p20(s):
    return s["outputs"]["survival_probability"]["20"]


# ---- E3-P1-5: an incomplete history is not "no history" ---------------------------------------------------------------

@pytest.mark.parametrize("bg", [{"conditions": []}, {"conditions": ["N/A"]}, {"conditions": ["unknown"]},
                                {"conditions": ["不详"]}, {"conditions": ["gout"]}])
def test_empty_na_or_unmodelled_only_history_is_unknown_not_absent(bg):
    nothing = _surv(None)
    s = _surv(bg)
    assert _p20(s) == _p20(nothing)                       # same as no history at all (imputed), not "none of them"
    assert "stroke" not in s["background_used"] and "unknown" in s["background_used"]["conditions"]
    assert s["background_assumptions_zh"] and "未知" in s["background_assumptions_zh"][0]


def test_explicit_none_still_means_none_and_says_so():
    none = _surv({"conditions": ["none"]})
    assert _p20(none) > _p20(_surv(None))                 # stated "none": others absent
    assert none["background_used"]["stroke"].startswith("not in the list")
    assert any("写明“无”" in a for a in none["background_assumptions_zh"])


def test_listed_condition_writes_the_absent_assumption():
    s = _surv({"conditions": ["diabetes", "gout"]})
    assert s["background_used"]["diabetes"].startswith("given") and s["background_used"]["stroke"].startswith("not in the list")
    text = " ".join(s["background_assumptions_zh"])
    assert "其余按“没有”计" in text and "stroke" in text


def test_empty_medication_list_is_unknown_and_no_rx_count_zero():
    s = _surv({"medications": []})
    assert "rx_count" not in s["background_used"] and "unknown" in s["background_used"]["medications"]
    s = _surv({"medications": ["none"]})
    assert s["background_used"]["rx_count"].startswith("no prescription")


def test_cli_no_conditions_still_means_none(tmp_path, capsys):
    f = tmp_path / "p.txt"
    f.write_text("62-year-old male.\n" + G1F, encoding="utf-8")
    assert main(["--library", str(ROOT), "assess", "--no-conditions", str(f)]) == 0
    s = json.loads(capsys.readouterr().out)["people"][0]["survival_v2"]
    assert s["background_used"]["stroke"].startswith("not in the list")


# ---- L3-P2-3: survival v2 does not compute from values outside its training range -------------------------------------

P10 = ("Age 50\nSex male\nAlbumin 10 g/L\nCreatinine 3000 umol/L\nGlucose 60 mmol/L\nCRP 300 mg/L\nLymphocyte 1 %\n"
       "MCV 140 fL\nRDW 40 %\nALP 3000 U/L\nWBC 80 10^9/L\n")


def test_survival_abstains_when_extreme_values_dominate():
    s = assess.assess(LIB, {"panel_text": P10})["people"][0]["survival_v2"]
    assert s["status"] == "abstained" and "超出" in s["reason_zh"]
    assert {"mcv", "rdw"} <= {q["key"] for q in s["problems"] if q.get("kind") == "outside_training_range"}


def test_survival_drops_a_single_out_of_range_value_instead_of_clipping():
    rows = [{"item": "Albumin", "value": 44, "unit": "g/L"}, {"item": "Creatinine", "value": 80, "unit": "umol/L"},
            {"item": "Glucose", "value": 5.2, "unit": "mmol/L"}, {"item": "RDW", "value": 40, "unit": "%"}]
    s = cv.survival(LIB, rows, 50, "male")
    assert s["status"] == "ok" and "rdw" not in s["used"]
    assert s["outputs"]["n_values_outside_training_range"] == 1
    assert any(q.get("kind") == "outside_training_range" and q["key"] == "rdw" for q in s["problems"])
    same = cv.survival(LIB, rows[:3], 50, "male")
    assert s["outputs"]["survival_probability"] == same["outputs"]["survival_probability"]


def test_lab_age_drops_values_above_its_training_range():
    rows = [{"item": "Albumin", "value": 44, "unit": "g/L"}, {"item": "Creatinine", "value": 80, "unit": "umol/L"},
            {"item": "Glucose", "value": 5.2, "unit": "mmol/L"}, {"item": "MCV", "value": 140, "unit": "fL"}]
    out = cv.lab_age(LIB, rows, "male")
    assert out["status"] == "ok" and "mcv" not in out["used"]
    assert any(q.get("kind") == "outside_training_range" for q in out["problems"])


# ---- L3-P2-5: the unused NHANES subset is not in the runtime data -----------------------------------------------------

def test_runtime_nhanes_reference_has_no_unused_subset():
    meta = json.loads((ROOT / "data/reference/nhanes_age_reference.json").read_text())
    assert "chemistry_cbc_21" not in meta["validation"]
    assert set(meta["validation"]) >= {"all", "phenoage_9", "routine_checkup_cn"}
    assert "picked by hand" in (ROOT / "tools/reference/fit_nhanes_age.py").read_text()


# ---- L3-P2-1 / E3-P2-4: input_problem and not_in_table exit 3 on every command ----------------------------------------

@pytest.mark.parametrize("args", [["expression-age", "--tissue", "whole_blood"], ["protein-age"], ["estimate-age", "--panel-file"],
                                  ["compare-age", "--panel-file"], ["run", "ckd-epi-2021-egfr", "--panel-file"]])
def test_input_problem_exits_3(args, tmp_path, capsys):
    f = tmp_path / "x.txt"
    f.write_text("hello 1\nfoo 2\n", encoding="utf-8")
    code = main(["--library", str(ROOT), *args, str(f)])
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "input_problem" and code == 3


def test_not_in_table_exits_3(capsys):
    code = main(["--library", str(ROOT), "advise", "unicorn tears"])
    out = json.loads(capsys.readouterr().out)
    assert out["status"] in ("not_in_table", "ambiguous", "input_problem")
    if out["status"] in ("not_in_table", "input_problem"):
        assert code == 3


def test_help_states_the_exit_codes():
    from tools.lk import cli
    assert "3 input problem" in cli.USAGE and "not_in_table" in cli.USAGE
