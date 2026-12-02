"""Two-person survival: reading of free-text panels and the wording a host model sees.

Made-up people in a generic report layout; nothing here comes from any benchmark.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.lk import assess, panel  # noqa: E402
from tools.lk.library import Library  # noqa: E402

LIB = Library(ROOT)

HEALTHY = ("Albumin 4.6 g/dL; Creatinine 0.9 mg/dL; Glucose 90 mg/dL; CRP 0.1 mg/dL; Lymphocytes 32 %; MCV 89 fL; "
           "RDW 12.4 %; ALP 62 U/L; WBC 5.6 10^3/uL; HbA1c 5.2 %")
SICK = ("Albumin 3.4 g/dL; Creatinine 1.9 mg/dL; Glucose 190 mg/dL; CRP 2.4 mg/dL; Lymphocytes 14 %; MCV 99 fL; "
        "RDW 16.8 %; ALP 150 U/L; WBC 11.8 10^3/uL; HbA1c 8.9 %")


def _pair(age_a, labs_a, age_b, labs_b, intro="Records of two clinic visitors."):
    return (f"{intro}\n\nPatient A:\n{age_a}-year-old man. Seated readings: systolic blood pressure 128 mm Hg, "
            f"diastolic blood pressure 78 mm Hg, pulse 70 bpm.\nLabs: {labs_a}\n\n"
            f"Patient B:\n{age_b}-year-old man. Seated readings: systolic blood pressure 150 mm Hg, "
            f"diastolic blood pressure 92 mm Hg, pulse 88 bpm.\nLabs: {labs_b}\n")


def test_blood_pressure_unit_with_a_space_is_read():
    rows = panel.parse_rows("systolic blood pressure 132.0 mm Hg, diastolic blood pressure 81 mm Hg, pulse 64 bpm")
    assert [(r["item"], r["value"], r["unit"]) for r in rows] == [
        ("systolic blood pressure", "132.0", "mm Hg"), ("diastolic blood pressure", "81", "mm Hg"), ("pulse", "64", "bpm")]
    out = assess.assess(LIB, {"panel_text": "58-year-old woman. systolic blood pressure 132 mm Hg; " + HEALTHY})
    p = out["people"][0]
    assert not [q for q in p["problems"] if q.get("key") in ("sbp", "dbp")]
    assert "sbp" in p["survival_v2"]["used"]
    kpa = assess.assess(LIB, {"panel_text": "58-year-old woman. systolic blood pressure 17.6 kPa; " + HEALTHY})["people"][0]
    assert not kpa["problems"] and "sbp" in kpa["survival_v2"]["used"]


def test_people_are_in_the_order_their_own_text_starts():
    # a line above both people ends with the second label: that passing mention must not put B first
    text = _pair(60, HEALTHY, 61, SICK, intro="Please compare Patient A and Patient B")
    assert [p["label"] for p in panel.split_people(text)] == ["A", "B"]
    out = assess.assess(LIB, {"panel_text": text})
    assert [p["label"] for p in out["people"]] == ["A", "B"]
    assert out["pair_v2"]["people"] == ["A", "B"]


def test_pair_wording_names_the_person_and_the_question_each_number_answers():
    out = assess.assess(LIB, {"panel_text": _pair(60, HEALTHY, 62, SICK)})
    pv = out["pair_v2"]
    assert pv["p_survives_longer_from_now_by_label"]["A"] > 0.6
    b = out["brief"]
    assert "survival time from now" in b and "A more likely, P(A survives longer than B)" in b
    assert "age at death" in b and "point to different people" not in b


def test_pair_wording_flags_when_time_from_now_and_age_at_death_disagree():
    # two healthy men forty years apart: the younger one should outlive the older one from now, while the older one,
    # already 86, has the better chance of the older age at death
    out = assess.assess(LIB, {"panel_text": _pair(86, HEALTHY, 44, HEALTHY)})
    pv = out["pair_v2"]
    now, old = pv["p_survives_longer_from_now_by_label"], pv["p_dies_at_older_age_by_label"]
    assert now["B"] > 0.5 and old["A"] > 0.5
    b = out["brief"]
    assert "B more likely, P(B survives longer than A)" in b
    assert "A more likely, P(A dies at an older age than B)" in b
    assert "point to different people" in b


def test_no_background_is_said_plainly():
    b = assess.assess(LIB, {"panel_text": _pair(60, HEALTHY, 62, SICK)})["brief"]
    assert "found no history, medicines, schooling or smoking it could read in the text" in b


def test_lymphocyte_percent_below_five_is_kept_only_when_the_unit_is_written():
    base = HEALTHY.replace("Lymphocytes 32 %", "{}")
    with_unit = assess.assess(LIB, {"panel_text": "64-year-old man. " + base.format("Lymphocytes 4.5 %")})
    r = next(x for x in with_unit["people"][0]["published"] if x["method"] == "accelerated-biological-aging-risk")
    assert r["status"] == "ok"
    bare = assess.assess(LIB, {"panel_text": "64-year-old man. " + base.format("Lymphocytes 2.1")})
    r = next(x for x in bare["people"][0]["published"] if x["method"] == "accelerated-biological-aging-risk")
    assert r["status"] == "input_problem"  # a bare 2.1 may be an absolute count; it is not taken as a percentage


def test_pair_gives_its_held_out_record_at_this_p():
    # the host can weigh the comparison only if it sees how often the favoured person really lived longer at this P
    out = assess.assess(LIB, {"panel_text": _pair(60, HEALTHY, 62, SICK)})
    ck = out["pair_v2"]["check"]
    assert ck["setting"] == "without history" and 0.8 < ck["concordance"] < 1
    assert "Held-out record" in out["brief"] and "age and sex alone" in out["brief"]
    from tools.lk import clinical_v2
    rb = clinical_v2.SURVIVAL_PAIR_CHECK["with history"]["right_by_P"]
    assert list(rb) == ["0.5-0.6", "0.6-0.7", "0.7-0.8", "0.8-0.9", "0.9-1.0"]
    assert assess._survival_check_text({**clinical_v2.SURVIVAL_PAIR_CHECK["with history"], "held_out": "x", "setting": "with history",
                                        "age_sex_only_concordance": 0.87}, 0.55).endswith("at P 0.5-0.6, as here, in 48%")


def test_answer_rule_asks_for_the_answer_first_and_the_same_answer_last():
    # hosts wrote the other person's letter after a long explanation; the brief asks for it up front and copied at the end
    b = assess.assess(LIB, {"panel_text": _pair(60, HEALTHY, 62, SICK)})["brief"]
    assert b.rstrip().endswith(assess.ANSWER_RULE)
    assert "begin with the answer" in assess.ANSWER_RULE and "Copy the last line from your first line" in assess.ANSWER_RULE


def test_pair_record_matches_the_age_gap_and_says_when_both_died():
    # random adult pairs are mostly decades apart (about 0.9 right); two people of similar age who both died are a much
    # harder question (about 0.64), so the record shown is the one for pairs about as far apart, both settings named
    from tools.lk import clinical_v2
    out = assess.assess(LIB, {"panel_text": _pair(60, HEALTHY, 62, SICK)})
    gp = out["pair_v2"]["check"]["by_age_gap"]
    assert gp["stratum"] == "0-5" and gp["age_gap_years"] == 2
    assert gp["both died"]["concordance"] < 0.7 < gp["order known"]["concordance"]
    assert "if both are known to have died" in out["brief"] and "if one may still be alive" in out["brief"]
    assert "not calibrated for people who both died" in out["brief"]
    assert [clinical_v2.age_gap_stratum(g) for g in (0, 5, 5.5, 10, 30)] == ["0-5", "0-5", "5-10", "5-10", "10+"]
    for who in ("both died", "order known"):
        for st in clinical_v2.SURVIVAL_PAIR_CHECK_BY_GAP[who].values():
            assert list(st["right_by_P"]) == ["0.5-0.6", "0.6-0.7", "0.7-0.8", "0.8-0.9", "0.9-1.0"]
    far = assess.assess(LIB, {"panel_text": _pair(40, HEALTHY, 75, SICK)})
    assert far["pair_v2"]["check"]["by_age_gap"]["stratum"] == "10+"
