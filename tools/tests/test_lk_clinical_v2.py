"""Lab age v2 and survival v2: standard-library inference, units, missing inputs, background, pairs, refusals.

All fixtures are made-up numbers in plausible ranges; none comes from any benchmark.
"""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.lk import advise, assess, clinical_v2 as cv, reference  # noqa: E402
from tools.lk.cli import main  # noqa: E402
from tools.lk.library import Library  # noqa: E402

LIB = Library(ROOT)

YOUNG = [{"item": "Albumin", "value": "4.8", "unit": "g/dL"}, {"item": "Creatinine", "value": "0.8", "unit": "mg/dL"},
         {"item": "Glucose", "value": "86", "unit": "mg/dL"}, {"item": "RDW", "value": "12.2", "unit": "%"},
         {"item": "HbA1c", "value": "5.0", "unit": "%"}, {"item": "Systolic blood pressure", "value": "108", "unit": "mmHg"},
         {"item": "Alkaline phosphatase", "value": "60", "unit": "U/L"}, {"item": "Urea nitrogen", "value": "10", "unit": "mg/dL"},
         {"item": "Total cholesterol", "value": "165", "unit": "mg/dL"}, {"item": "MCV", "value": "87", "unit": "fL"}]
OLD = [{"item": "Albumin", "value": "3.7", "unit": "g/dL"}, {"item": "Creatinine", "value": "1.4", "unit": "mg/dL"},
       {"item": "Glucose", "value": "128", "unit": "mg/dL"}, {"item": "RDW", "value": "15.1", "unit": "%"},
       {"item": "HbA1c", "value": "6.6", "unit": "%"}, {"item": "Systolic blood pressure", "value": "152", "unit": "mmHg"},
       {"item": "Alkaline phosphatase", "value": "95", "unit": "U/L"}, {"item": "Urea nitrogen", "value": "24", "unit": "mg/dL"},
       {"item": "Total cholesterol", "value": "190", "unit": "mg/dL"}, {"item": "MCV", "value": "95", "unit": "fL"}]


def si(rows):
    """The same rows in SI units where they differ."""
    conv = {"Albumin": (10, "g/L"), "Creatinine": (88.4, "umol/L"), "Glucose": (0.0555, "mmol/L"), "Total cholesterol": (0.02586, "mmol/L")}
    out = []
    for r in rows:
        if r["item"] in conv:
            f, u = conv[r["item"]]
            out.append({"item": r["item"], "value": f"{float(r['value']) * f:.6g}", "unit": u})
        else:
            out.append(dict(r))
    return out


# ---- lab age v2 ----

def test_lab_age_reads_older_profile_older_and_is_a_distribution():
    y = cv.lab_age(LIB, YOUNG, "female")
    o = cv.lab_age(LIB, OLD, "female")
    assert y["status"] == o["status"] == "ok" and y["tier"] == "library_reference"
    assert o["outputs"]["age_estimate"] > y["outputs"]["age_estimate"] + 10
    for r in (y, o):
        lo, hi = r["outputs"]["interval_90"]
        assert 18 <= lo <= r["outputs"]["median_age"] <= hi <= cv.TOP_AGE
        assert abs(sum(r["outputs"]["band_probability"].values()) - 1) < 1e-3
        assert abs(sum(r["distribution"]["p"]) - 1) < 1e-3   # five-decimal rounding
    assert cv.p_older(o["distribution"]["p"], y["distribution"]["p"]) > 0.8
    assert cv.p_older(y["distribution"]["p"], y["distribution"]["p"]) == pytest.approx(0.5, abs=1e-9)


def test_lab_age_units_custom_bands_and_echo():
    a = cv.lab_age(LIB, OLD, "male", "18-45,45-65,65+")
    b = cv.lab_age(LIB, si(OLD), "male", "18-45,45-65,65+")
    assert a["outputs"]["age_estimate"] == pytest.approx(b["outputs"]["age_estimate"], abs=0.3)
    assert set(a["outputs"]["band_probability"]) == {"18-45", "45-65", "65+"}
    assert "albumin" in a["used"] and "crp" in a["missing"]["features"]
    assert a["model_card"]["excluded_cycles"].startswith("1999-2000 and 2001-2002")
    text = json.dumps(a, ensure_ascii=False).lower()
    assert "uncertain" not in text


def test_lab_age_abstains_and_flags_bad_values():
    r = cv.lab_age(LIB, YOUNG[:2], "female")
    assert r["status"] == "abstained" and "3" in r["reason_zh"]
    rows = YOUNG + [{"item": "Ferritin", "value": "80", "unit": "ng/mL"}, {"item": "Hemoglobin", "value": "1400", "unit": "g/dL"}]
    r = cv.lab_age(LIB, rows, "female")
    assert "Ferritin" in r["not_modelled"]
    assert any(p["key"] == "hemoglobin" for p in r["problems"])


def test_lab_age_guesses_a_missing_unit_only_when_one_reading_is_plausible():
    rows = [dict(r) for r in YOUNG]
    rows[0] = {"item": "Albumin", "value": "48", "unit": ""}          # only g/L is plausible
    r = cv.lab_age(LIB, rows, "female")
    assert "单位为推测" in r["used"]["albumin"]


# ---- survival v2 ----

def test_survival_curve_is_coherent():
    r = cv.survival(LIB, OLD, 70, "male")
    assert r["status"] == "ok" and r["tier"] == "library_reference"
    s = r["outputs"]["survival_probability"]
    assert 1 > s["5"] > s["10"] > s["15"] > s["20"] > 0
    bp = r["outputs"]["band_probability"]
    assert set(bp) == {"0-5", "5-10", "10-15", "15+"} and abs(sum(bp.values()) - 1) < 2e-3
    assert bp["0-5"] == pytest.approx(1 - s["5"], abs=1e-3)
    assert all(v > 0 for v in r["outputs"]["likelihood_ratio"].values())
    assert "family history" in r["not_modelled"] and r["missing"]["features"]


def test_survival_responds_to_age_labs_and_history():
    base = cv.survival(LIB, YOUNG, 60, "female")["outputs"]["survival_probability"]["10"]
    older = cv.survival(LIB, YOUNG, 75, "female")["outputs"]["survival_probability"]["10"]
    worse = cv.survival(LIB, OLD, 60, "female")["outputs"]["survival_probability"]["10"]
    sick = cv.survival(LIB, YOUNG, 60, "female", {"conditions": ["heart_failure", "copd"], "smoking": "current"})
    assert older < base and worse < base
    assert sick["outputs"]["survival_probability"]["10"] < base
    assert sick["background_used"]["stroke"].startswith("not in the list")
    # "none" written out (E3-P1-5: an empty list now means "not known")
    healthy = cv.survival(LIB, YOUNG, 60, "female", {"conditions": ["none"], "medications": ["none"], "smoking": "never", "self_rated_health": "excellent"})
    assert healthy["outputs"]["survival_probability"]["10"] > sick["outputs"]["survival_probability"]["10"]
    assert healthy["background_used"]["rx_count"].startswith("no prescription")


def test_survival_age_sex_only_matches_its_population():
    r = cv.survival(LIB, [], 65, "male", bands="0-10,10+")
    for v in r["outputs"]["likelihood_ratio"].values():
        assert 0.8 < v < 1.25
    assert any("只有年龄和性别" in c for c in r["caveats_zh"])


def test_survival_refuses_without_age_or_sex_and_keeps_unknown_terms():
    assert cv.survival(LIB, OLD, None, "male")["status"] == "abstained"
    assert cv.survival(LIB, OLD, 60, None)["status"] == "abstained"
    assert cv.survival(LIB, OLD, 120, "male")["status"] == "abstained"
    r = cv.survival(LIB, OLD, 60, "male", {"conditions": ["zz unheard disease", "stroke"], "medications": ["zz unheard pill"]})
    assert "condition zz unheard disease (not recognised)" in r["not_modelled"]
    assert "medication zz unheard pill (not recognised)" in r["not_modelled"]
    # one unreadable term: what was recognised counts as present, every other term stays unknown (imputed), never "absent"
    assert r["background_used"]["stroke"].startswith("given") and "not recognised" in r["background_used"]["conditions"]
    assert "diabetes" not in r["background_used"] and "rx_statin" not in r["background_used"]
    assert any(p.get("kind") == "term_not_recognised" for p in r["problems"])
    r = cv.survival(LIB, OLD, 60, "male", {"conditions": ["脑卒中", "2型糖尿病"], "medications": ["二甲双胍", "atorvastatin"]})
    assert r["background_used"]["stroke"].startswith("given") and r["background_used"]["diabetes"].startswith("given")
    assert r["background_used"]["rx_statin"].startswith("given") and r["background_used"]["rx_antidiabetic_non_insulin"].startswith("given")


def test_pairwise_survival_integrates_both_curves():
    a = cv.survival(LIB, YOUNG, 55, "female")
    b = cv.survival(LIB, OLD, 75, "male")
    ab, ba = cv.compare_survival(a, b), cv.compare_survival(b, a)
    assert ab["p_A_survives_longer_from_now"] > 0.8
    assert ab["p_A_survives_longer_from_now"] + ba["p_A_survives_longer_from_now"] == pytest.approx(1, abs=0.01)
    same = cv.compare_survival(a, a)
    assert same["p_A_survives_longer_from_now"] == pytest.approx(0.5, abs=0.01)


def test_vocabulary_is_shared_with_advise():
    assert set(cv.NEW_CONDITIONS) <= set(advise.CONDITIONS)
    assert set(cv.NEW_MEDICATIONS) <= set(advise.MEDICATIONS)


# ---- integration ----

PAIR_NO_AGE = """Participant A: female. Albumin 4.8 g/dL; Creatinine 0.8 mg/dL; Glucose 86 mg/dL; RDW 12.2 %; HbA1c 5.0 %; MCV 87 fL
Participant B: female. Albumin 3.7 g/dL; Creatinine 1.4 mg/dL; Glucose 128 mg/dL; RDW 15.1 %; HbA1c 6.6 %; MCV 95 fL
"""


def test_assess_runs_lab_age_v2_and_pairs_without_age():
    out = assess.assess(LIB, {"panel_text": PAIR_NO_AGE})
    assert out["status"] == "ok"
    assert all(p["lab_age_v2"]["status"] == "ok" for p in out["people"])
    assert out["pair_v2"]["p_older_by_label"]["A"] < 0.2
    assert all(p["reference_estimate"] is None for p in out["people"]), "v1 stays as the fallback only"
    assert "lab age v2" in out["brief"] and "uncertain" not in out["brief"].lower()


def test_assess_runs_survival_v2_with_ages_and_background(capsys, tmp_path):
    text = PAIR_NO_AGE.replace("female.", "female, 60 years old.", 1).replace("Participant B: female.", "Participant B: female, 72 years old.")
    f = tmp_path / "p.txt"
    f.write_text(text, encoding="utf-8")
    assert main(["--library", str(ROOT), "assess", str(f), "--condition", "B:heart_failure", "--no-conditions-for", "A",
                 "--smoking", "A:never", "--bands", "0-5,5-10,10+"]) == 0
    out = json.loads(capsys.readouterr().out)
    a, b = out["people"]
    assert a["survival_v2"]["status"] == b["survival_v2"]["status"] == "ok"
    assert set(a["survival_v2"]["outputs"]["band_probability"]) == {"0-5", "5-10", "10+"}
    assert b["survival_v2"]["background_used"]["heart_failure"].startswith("given")
    assert out["pair_v2"]["p_survives_longer_from_now_by_label"]["A"] > 0.6
    assert "_curve" not in json.dumps(out)


def test_estimate_age_keeps_v1_and_adds_v2(capsys, tmp_path):
    f = tmp_path / "p.txt"
    f.write_text(PAIR_NO_AGE, encoding="utf-8")
    assert main(["--library", str(ROOT), "estimate-age", "--panel-file", str(f), "--bands", "18-40,40-60,60+"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["status"] == "per_person" and all(p["v2"]["status"] == "ok" for p in out["people"])
    assert all(p["method"] == "nhanes-age-reference" for p in out["people"])
    assert 0 <= out["pair_v2"]["p_older_by_label"]["A"] < 0.2


def test_engine_imports_only_the_standard_library():
    import ast
    tree = ast.parse((ROOT / "tools" / "lk" / "clinical_v2.py").read_text())
    names = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    names |= {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module and n.level == 0}
    assert names <= {"gzip", "json", "math", "pathlib", "re", "typing", "unicodedata", "__future__"}, names


def test_loose_inputs_are_normalised():
    a = cv.survival(LIB, OLD, 66, "男", {"conditions": "stroke, diabetes", "medications": "insulin"})
    b = cv.survival(LIB, OLD, 66, "male", {"conditions": ["stroke", "diabetes"], "medications": ["insulin"]})
    assert a["status"] == "ok" and a["outputs"] == b["outputs"]
    assert cv.lab_age(LIB, OLD, "F")["outputs"]["sex_used"] == "female"


# ---- v1.1: conditional death-time bands, any-band cumulative line, named pair lines ----

def test_if_dies_within_is_conditional_on_death_and_cuts_open_band():
    r = cv.survival(LIB, YOUNG, 60, "female")
    o = r["outputs"]
    cd = o["if_dies_within"]
    assert cd["horizon_years"] == 20 and set(cd["band_probability"]) == {"0-5", "5-10", "10-15", "15-20"}
    assert sum(cd["band_probability"].values()) == pytest.approx(1, abs=2e-3)
    assert cd["p_dies_within"] == pytest.approx(1 - o["survival_probability"]["20"], abs=1e-3)
    # conditional = unconditional / P(death within 20 y) for a closed band
    assert cd["band_probability"]["0-5"] == pytest.approx(o["band_probability"]["0-5"] / cd["p_dies_within"], abs=2e-3)
    # the unconditional open band is dominated by survivors; the conditional one is not
    assert o["band_probability"]["15+"] > 0.5 > cd["band_probability"]["15-20"]
    # a higher-risk person: deaths come earlier given they come
    sick = cv.survival(LIB, OLD, 80, "male")["outputs"]["if_dies_within"]["band_probability"]
    assert sick["0-5"] > cd["band_probability"]["0-5"]
    assert cd["check"]["chance"] == 0.25 and "decedents" in cd["check"]["cohort"]


def test_if_dies_within_drops_bands_beyond_horizon():
    c = cv.survival_core(cv.survival_model(LIB), 50, "male", {}, {})["curve"]
    got = cv.if_dies_within(c, cv.parse_survival_bands("0-10,10-25,25+"))
    assert set(got["band_probability"]) == {"0-10", "10-20"}
    assert sum(got["band_probability"].values()) == pytest.approx(1, abs=1e-6)


def test_brief_survival_gives_both_readings_and_says_which_is_which():
    text = "Female, 70 years old. Albumin 3.7 g/dL; Creatinine 1.4 mg/dL; Glucose 128 mg/dL; RDW 15.1 %; HbA1c 6.6 %; MCV 95 fL"
    b = assess.assess(LIB, {"panel_text": text})["brief"]
    assert "years until death, all outcomes" in b and "if death comes within 20 y" in b
    assert "how long someone who died survived" in b and "how long someone will live from now" in b
    assert "0.393 balanced accuracy" in b   # the weak-signal check is stated, not hidden


def test_brief_lab_age_single_person_gives_bins_check_and_unseen_items():
    text = ("Female. Albumin 4.8 g/dL; Creatinine 0.8 mg/dL; Glucose 86 mg/dL; RDW 12.2 %; HbA1c 5.0 %; MCV 87 fL; "
            "Cystatin C 0.7 mg/L; Zzfoo marker 3.1 nmol/L")
    out = assess.assess(LIB, {"panel_text": text})
    b = out["brief"]
    # one reading for any band: the model's own 5-year bins (no default bands with their own "most likely" that
    # disagreed with the bands a question asks, no cumulative line, no median band)
    assert "20-24 " in b and "add its bins" in b and "most likely band" not in b and "P(under" not in b
    assert "median in" not in b and "densest per year" not in b
    assert "the band with the highest probability was right" in b and "one band at random" in b
    assert "do not pick a band by where the mean falls" in b
    la0 = out["people"][0]["lab_age_v2"]["outputs"]
    assert abs(sum(la0["bin_probability"].values()) - 1.0) < 0.01
    assert "given but not in this model: Cystatin C" in b
    assert "not used by any method here" in b and "weigh them yourself" in b
    la = out["people"][0]["lab_age_v2"]
    under = dict(assess._under_ages(la))
    assert under[20] <= under[50] <= under[80] <= 1.0


def test_brief_two_people_names_the_likelier_older_one():
    out = assess.assess(LIB, {"panel_text": PAIR_NO_AGE})
    b = out["brief"]
    assert "more likely older: B (P(B older than A) =" in b
    assert "P(under 25)" not in b, "with two people the pair line is the reading"
    assert "P is calibrated" in b
    assert set(out["pair_v2"]["p_older_by_label"]) == {"A", "B"}
    swapped = PAIR_NO_AGE.replace("Participant A:", "Participant X:").replace("Participant B:", "Participant A:").replace("Participant X:", "Participant B:")
    sb = assess.assess(LIB, {"panel_text": swapped})["brief"]
    assert "more likely older: A (P(A older than B) =" in sb


def test_lab_age_requested_bands_give_one_reading_and_the_band_check():
    rows = [{"item": "Albumin", "value": 45, "unit": "g/L"}, {"item": "Creatinine", "value": 80, "unit": "umol/L"},
            {"item": "Glucose", "value": 5.2, "unit": "mmol/L"}, {"item": "RDW", "value": 12.5, "unit": "%"}]
    r = cv.lab_age(LIB, rows, "female", "20-40, 40-60, 60+")
    o = r["outputs"]
    assert o["bands_requested"] is True and set(o["band_probability"]) == {"20-40", "40-60", "60+"}
    assert "median_band" not in o and "densest_band_per_year" not in o
    bc = r["accuracy"]["band_check"]
    assert bc["15-year"]["accuracy"] < 0.6 and "expect lower" in bc["basis"]   # 4 values: below the checked 21
    d = cv.lab_age(LIB, rows, "female")["outputs"]
    assert d["bands_requested"] is False


def test_if_dies_within_brief_states_the_last_band_over_call():
    chk = cv.IF_DIES_CHECK
    assert chk["highest_is_last_band_share"] > chk["true_last_band_share"]
