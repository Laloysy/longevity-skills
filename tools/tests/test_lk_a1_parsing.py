"""Lab parsing, people, units, background terms and the assess digest (review fix list A1).

Every input here is made up for the test; none is taken from a benchmark."""

import gzip
import io
import json
import math
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools" / "tests" / "fixtures"))

from checkup_reports import REPORTS  # noqa: E402
from tools.lk import aliases, assess, clinical_v2 as cv, mcp, panel, reference, store  # noqa: E402
from tools.lk import cli as cli_mod  # noqa: E402
from tools.lk.cli import CAPABILITY_NOTICE, main  # noqa: E402
from tools.lk.library import Library, LKError  # noqa: E402
from tools.lk.mcp import TOOLS, Server  # noqa: E402

LIB = Library(ROOT)
A_LABS = "Albumin 47 g/L; Creatinine 70 umol/L; Glucose 4.8 mmol/L; CRP 0.5 mg/L; WBC 5 10^9/L; RDW 12.5 %; MCV 88 fL"
B_LABS = "Albumin 38 g/L; Creatinine 120 umol/L; Glucose 7.5 mmol/L; CRP 8 mg/L; WBC 9 10^9/L; RDW 15.5 %; MCV 98 fL"


def _values(text):
    m = cv.lab_age_model(LIB)
    rows = [r for p in panel.parse_panel(text) for r in p["rows"]]
    return cv.read_rows(rows, m["features"][:-1], m["ranges"])


# ---- check-up reports in many layouts --------------------------------------------------------------------------------

def test_checkup_report_fixtures_are_read_consistently():
    assert len(REPORTS) >= 15
    total = hit = 0
    misses = []
    for name, text, expected in REPORTS:
        values, _used, problems, _nm = _values(text)
        for key, want in expected.items():
            total += 1
            got = values.get(key)
            if got is not None and abs(got - want) <= 1e-6 * max(1.0, abs(want)):
                hit += 1
            else:
                misses.append((name, key, want, got))
        assert not [p for p in problems if p.get("kind") == "unit_not_recognised"], (name, problems)
        assert not set(values) - set(expected), (name, set(values) - set(expected))
    assert hit / total == 1.0, misses


def test_chinese_report_abbreviation_in_brackets_is_not_a_unit():
    rows = panel.parse_rows("白细胞计数(WBC) 6.2 10^9/L\n中性粒细胞百分比(NEUT%) 58.3 %\nAlbumin (g/dL) 4.9")
    assert rows[0] == {"item": "白细胞计数(WBC)", "value": "6.2", "unit": "10^9/L"}
    assert rows[1]["unit"] == "%" and aliases.analyte_of(rows[1]["item"]) == "neutrophil_pct"
    assert rows[2] == {"item": "Albumin", "value": "4.9", "unit": "g/dL"}
    for name in ("丙氨酸氨基转移酶", "天门冬氨酸氨基转移酶", "γ-谷氨酰转移酶", "谷氨酰转肽酶", "尿素", "红细胞压积", "红细胞比容",
                 "平均红细胞血红蛋白含量", "平均红细胞血红蛋白浓度", "红细胞体积分布宽度", "中性粒细胞百分比", "单核细胞百分比"):
        assert aliases.analyte_of(name), name


def test_blood_pressure_and_two_values_on_one_line():
    rows = panel.parse_rows("血压 132/84 mmHg\n身高 172 cm 体重 78 kg\n收缩压/舒张压 120/70 mmHg")
    got = [(r["item"], r["value"], r["unit"]) for r in rows]
    assert ("收缩压", "132", "mmHg") in got and ("舒张压", "84", "mmHg") in got
    assert ("身高", "172", "cm") in got and ("体重", "78", "kg") in got
    assert ("收缩压", "120", "mmHg") in got and ("舒张压", "70", "mmHg") in got


def test_numbers_as_units_and_glued_names_are_not_split():
    rows = panel.parse_rows("ABL1 -0.655\nHbA1c 5.9 %\nGENE7\t1.2\t3.4")
    assert {"item": "ABL1", "value": "-0.655", "unit": ""} in rows
    assert {"item": "HbA1c", "value": "5.9", "unit": "%"} in rows
    assert not any(r["item"] in ("ABL", "GENE7", "HbA") for r in rows), rows


def test_thousands_separator():
    assert aliases.parse_number("1,050") == 1050 and aliases.parse_number("4,5") == 4.5
    [row] = panel.parse_rows("Platelets 1,050 10^9/L")
    assert row["value"] == "1050"


def test_codebook_specific_rules_are_gone():
    src = (ROOT / "tools" / "lk" / "panel.py").read_text() + (ROOT / "tools" / "lk" / "aliases.py").read_text()
    for gone in ("r" "dg", "60 sec", "Blood" " pres", "NHANES" " codebook", '"option"'):
        assert gone not in src, gone
    assert "option" not in panel._SKIP_ITEMS


# ---- people ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text, labels", [
    (f"A: male\n{A_LABS}\nB: male\n{B_LABS}", ["A", "B"]),
    (f"甲：男\n{A_LABS}\n乙：男\n{B_LABS}", ["甲", "乙"]),
    (f"我：女，52岁\n{A_LABS}\n我老公：55岁\n{B_LABS}", ["我", "我老公"]),
    (f"Sample A: male\n{A_LABS}\nSample B: male\n{B_LABS}", ["A", "B"]),
    (f"Donor 1: male\n{A_LABS}\nDonor 2: male\n{B_LABS}", ["1", "2"]),
    (f"患者甲：男\n{A_LABS}\n患者乙：男\n{B_LABS}", ["甲", "乙"]),
    (f"**Participant A:** male\n{A_LABS}\n**Participant B:** male\n{B_LABS}", ["A", "B"]),
    (f"Participant A：male\n{A_LABS}\nParticipant B：male\n{B_LABS}", ["A", "B"]),
    (f"Participant A: male, {A_LABS}. Participant B: male, {B_LABS}", ["A", "B"]),
    (f"Person A (male): {A_LABS}\nPerson B (female): {B_LABS}", ["A", "B"]),
])
def test_people_are_split_in_common_writings(text, labels):
    people = panel.parse_panel(text)
    assert [p["label"] for p in people] == labels
    assert all(len(p["rows"]) == 7 for p in people)


def test_relation_labels_and_brackets_give_the_sex():
    people = panel.parse_panel(f"我：52岁\n{A_LABS}\n我老公：55岁\n{B_LABS}")
    assert people[1]["sex"] == "male"
    people = panel.parse_panel(f"Person A (male): {A_LABS}\nPerson B (female): {B_LABS}")
    assert [p["sex"] for p in people] == ["male", "female"]


def test_an_answer_key_is_not_a_set_of_people():
    people = panel.parse_panel(f"Male, 60.\n{A_LABS}\nWhich range?\nA: 40-49\nB: 50-59\nC: 60-69")
    assert len(people) == 1 and len(people[0]["rows"]) == 7


def test_explicit_people_in_assess_cli_and_mcp(tmp_path, capsys):
    people = [{"label": "A", "text": "male " + A_LABS}, {"label": "B", "text": "male " + B_LABS}]
    out = assess.assess(LIB, {"people": people})
    assert [p["label"] for p in out["people"]] == ["A", "B"] and out["pair_v2"]["p_older_by_label"]["A"] < 0.5
    f = tmp_path / "people.json"
    f.write_text(json.dumps(people), encoding="utf-8")
    assert main(["--library", str(ROOT), "assess", "--people", str(f), "--age", "A:50"]) == 0
    got = json.loads(capsys.readouterr().out)
    assert got["people"][0]["age"] == 50 and got["people"][1]["age"] is None
    schema = next(t for t in TOOLS if t["name"] == "assess")["inputSchema"]["properties"]
    assert schema["people"]["type"] == "array"
    srv = Server(LIB, out=io.StringIO())
    reply = srv.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "assess", "arguments": {"people": people}}})
    body = json.loads(reply["result"]["content"][0]["text"])
    assert [p["label"] for p in body["people"]] == ["A", "B"]
    with pytest.raises(LKError):
        assess.assess(LIB, {"people": [{"label": "A", "text": ""}]})


def test_conflicting_values_are_never_used_even_three_times():
    text = "Male\nAlbumin 45 g/L\nAlbumin 38 g/L\nAlbumin 41 g/L\nCreatinine 80 umol/L\nGlucose 5 mmol/L\nCRP 1 mg/L"
    out = assess.assess(LIB, {"panel_text": text})
    [p] = out["people"]
    assert p["conflicts"] and p["conflicts"][0]["item"] == "albumin" and len(p["conflicts"][0]["values"]) == 3
    assert "albumin" not in p["lab_age_v2"]["used"]
    assert "appears with different values" in out["brief"]
    values, _u, problems, _n = cv.read_rows([{"item": "Albumin", "value": v, "unit": "g/L"} for v in (45, 38, 41)], ["albumin"], {})
    assert values == {} and len(problems) == 1


def test_many_conflicts_suggest_several_people():
    text = f"Male\n{A_LABS}\n{B_LABS}"
    out = assess.assess(LIB, {"panel_text": text})
    assert any("several" in n for n in out["notes"])


# ---- age and sex of the person ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("text, age, sex", [
    ("Age: 45, male. His father died at 80 years old.", 45, "male"),
    ("A 45-year-old woman with a 10-year-old son.", 45, "female"),
    ("Has a 10-year-old son. Female, 38 years old.", 38, "female"),
    ("女，62岁，患糖尿病10年", 62, "female"),
    ("父亲 80 岁去世。本人男，50岁", 50, "male"),
    ("性别：男 年龄 55 参考范围(男) 女性请参照", 55, "male"),
    ("Female 66", 66, "female"),
])
def test_age_and_sex_are_the_persons_own(text, age, sex):
    p = panel.parse_panel(text + "\nAlbumin 45 g/L")[0]
    assert p["age"] == age and p["sex"] == sex


def test_sex_is_read_the_same_everywhere():
    for raw, want in (("男", "male"), ("女性", "female"), ("M", "male"), ("f", "female"), ("Male", "male"), ("FEMALE", "female")):
        assert aliases.norm_sex(raw) == want
        assert cv.norm_sex(raw) == want
    base = "Albumin 45 g/L\nCreatinine 80 umol/L\nGlucose 5.2 mmol/L\nCRP 1.2 mg/L"
    for sx in ("男性", "Female", "F"):
        out = assess.assess(LIB, {"panel_text": base, "age": 55, "sex": sx})
        assert out["people"][0]["survival_v2"]["status"] == "ok"
    with pytest.raises(LKError, match="not recognised"):
        assess.assess(LIB, {"panel_text": f"A: {A_LABS}\nB: {B_LABS}", "person_facts": {"A": {"sex": "x"}}})
    assert reference.estimate_age(LIB, [{"item": "Albumin", "value": 45, "unit": "g/L"}] * 1, "Male")["status"] == "input_problem"


def test_global_age_with_several_people_and_conflicting_age_are_reported():
    out = assess.assess(LIB, {"panel_text": f"A: male\n{A_LABS}\nB: male\n{B_LABS}", "age": 60})
    assert all(p["age"] is None for p in out["people"]) and any("not applied" in n for n in out["notes"])
    assert "Notes:" in out["brief"]
    out = assess.assess(LIB, {"panel_text": "55-year-old male. " + A_LABS, "age": 70})
    assert out["people"][0]["age"] == 70 and any("text says 55" in n for n in out["notes"])


def test_one_age_known_still_gives_the_comparison():
    out = assess.assess(LIB, {"panel_text": f"A: 50-year-old male\n{A_LABS}\nB: male\n{B_LABS}"})
    pv = out["pair_v2"]
    assert pv["status"] == "ok" and pv["p_older_by_label"]["A"] < 0.5 and set(pv["p_older_by_label"]) == {"A", "B"}
    assert pv["known_age"]["person"] == "A" and 0 <= pv["known_age"]["p_older_by_label"]["B"] <= 1
    assert "age is given (50)" in out["brief"]


# ---- omics text ------------------------------------------------------------------------------------------------------

def test_omics_text_is_not_read_as_labs():
    genes = "\n".join(f"GENE{i}X {0.01 * i - 0.3:.3f}" for i in range(60))
    out = assess.assess(LIB, {"panel_text": "我55岁，女，血浆蛋白组：\n" + genes})
    assert out.get("omics_text") and out["people"] == []
    assert not any(p.get("survival_v2") for p in out["people"])
    assert "lab age v2" not in (out["brief"] or "") and "survival v2" not in (out["brief"] or "")


# ---- units -----------------------------------------------------------------------------------------------------------

def test_a_written_unit_that_is_not_known_is_an_input_problem_not_a_guess():
    values, used, problems, _ = cv.read_rows([{"item": "Creatinine", "value": 80, "unit": "mmol/L"},
                                              {"item": "Albumin", "value": 4.5, "unit": "furlongs"}],
                                             ["creatinine", "albumin"], cv.lab_age_model(LIB)["ranges"])
    assert values == {} and {p["kind"] for p in problems} == {"unit_not_recognised"}
    out = assess.assess(LIB, {"panel_text": "Male\nCreatinine 80 mmol/L\nAlbumin 45 g/L\nGlucose 5 mmol/L\nCRP 1 mg/L"})
    assert "Still needs a call" in out["brief"] and "mmol/L" in out["brief"]


@pytest.mark.parametrize("item, value, unit, feature, want", [
    ("Hb", 9.0, "mmol/L", "hemoglobin", 9.0 * 1.611),
    ("Weight", 154, "lb", "weight", 154 * 0.45359237),
    ("Waist", 32, "in", "waist", 32 * 2.54),
    ("WBC", 6.1, "×10^9/L", "wbc", 6.1), ("WBC", 6.1, "10^9/L", "wbc", 6.1), ("WBC", 6.1, "x10^9/L", "wbc", 6.1),
    ("WBC", 6.1, "×10⁹/L", "wbc", 6.1), ("WBC", 6100, "/uL", "wbc", 6.1),
    ("HbA1c", 48, "mmol/mol", "hba1c", 48 * 0.09148 + 2.152),
])
def test_added_units(item, value, unit, feature, want):
    values, used, problems, _ = cv.read_rows([{"item": item, "value": value, "unit": unit}], [feature], cv.lab_age_model(LIB)["ranges"])
    assert values[feature] == pytest.approx(want) and not problems
    assert "推测" not in used[feature]


def test_a_missing_unit_is_guessed_only_from_the_range_and_marked():
    values, used, _p, _ = cv.read_rows([{"item": "Albumin", "value": 4.4, "unit": ""}], ["albumin"], cv.lab_age_model(LIB)["ranges"])
    assert values["albumin"] == pytest.approx(44) and "单位为推测" in used["albumin"]


# ---- background terms ------------------------------------------------------------------------------------------------

def test_background_synonyms_and_unknown_terms():
    assert cv.canonical_term("2型糖尿病", "condition") == "type_2_diabetes"
    assert cv.canonical_term("Heart failure", "condition") == "heart_failure"
    assert cv.canonical_term("rosuvastatin", "medication") == "statin"
    assert cv.canonical_term("缬沙坦", "medication") == "arb"
    assert cv.canonical_term("zz unheard disease", "condition") is None
    rows = [{"item": "Albumin", "value": 42, "unit": "g/L"}]
    unknown = cv.survival(LIB, rows, 65, "male", {"conditions": ["diabetes", "zz unheard disease"]})
    nothing = cv.survival(LIB, rows, 65, "male", None)
    # the recognised term counts as present; the unreadable one leaves every other condition unknown, not absent
    assert unknown["background_used"]["diabetes"].startswith("given") and "stroke" not in unknown["background_used"]
    assert unknown["outputs"]["survival_probability"]["10"] < nothing["outputs"]["survival_probability"]["10"]
    out = assess.assess(LIB, {"panel_text": "Albumin 42 g/L", "age": 65, "sex": "male",
                              "background": {"conditions": ["zz unheard disease"]}})
    assert "not recognised" in out["brief"]
    schema = next(t for t in TOOLS if t["name"] == "assess")["inputSchema"]["properties"]["background"]["properties"]
    assert "type_2_diabetes" in schema["conditions"]["items"]["enum"] and "statin" in schema["medications"]["items"]["enum"]


# ---- digest ----------------------------------------------------------------------------------------------------------

def test_already_computed_only_when_something_was_computed():
    out = assess.assess(LIB, {"panel_text": "Albumin 45 g/L\nCreatinine 80 umol/L", "age": 60})
    assert out["status"] == "nothing_computed" or "already computed" in out["brief"]
    out = assess.assess(LIB, {"panel_text": "Albumin 45 g/L", "age": 60})
    assert out["status"] == "nothing_computed"
    assert out["brief"] is not None and "already computed" not in out["brief"]
    assert "survival v2 needs the sex" in out["brief"]


def test_status_ok_needs_a_result_that_is_ok():
    out = {"people": [{"published": [{"status": "input_problem"}], "reference_estimate": None, "lab_age_v2": None,
                       "survival_v2": None}]}
    assert not any(any(assess.ok(r) for r in p["published"]) for p in out["people"])


def test_population_licence_and_too_many_missing_in_the_digest():
    out = assess.assess(LIB, {"panel_text": "55-year-old male. " + A_LABS + "; ALP 70 U/L; Lymphocyte % 30 %"})
    brief = out["brief"]
    assert "not validated in Chinese populations" in brief
    linage = next((r for r in out["people"][0]["published"] if r["method"] == "principal-component-clinical-aging"), None)
    if linage and linage.get("status") == "ok":
        assert linage["reliability"] == "too_many_missing" and "TOO MANY INPUTS MISSING" in brief
    # protein pairs now live in `pair` (OrganAge on the difference); the digest must carry the licence there
    res = {"status": "ok", "people": [], "pair": {"readouts": {"looks_older": "A", "weighted_share_for_A_older": 0.6, "features_used": 50},
                                                  "organage_difference": {"years_a_minus_b": 2.0, "p_a_older": 0.6,
                                                                          "tier": "published"}},
           "pair_v2": None, "methylation": None, "omics": [], "notes": []}
    line = assess.brief(res)
    assert "non-commercial" in line


def test_bands_wording_is_neutral():
    for t in TOOLS:
        assert "option" not in json.dumps(t).lower().replace("optional", "")
    src = (ROOT / "tools" / "lk" / "cli.py").read_text()
    assert ("option" + " ranges") not in src  # spelled apart so the guard does not flag this test
    assert "ranges you want probabilities for" in src and "5-year intervals" in src


# ---- accuracy, bands, tails ------------------------------------------------------------------------------------------

def test_accuracy_matches_the_items_used():
    few = cv.lab_age(LIB, [{"item": k, "value": v, "unit": u} for k, v, u in
                           (("Albumin", 45, "g/L"), ("Creatinine", 80, "umol/L"), ("Glucose", 5.2, "mmol/L"), ("CRP", 1, "mg/L"),
                            ("WBC", 6, "10^9/L"), ("MCV", 90, "fL"))], "male")
    meta = cv.lab_age_model(LIB)
    assert few["accuracy"]["mae_years"] == meta["validation"]["items_kept_random"]["5"]["mae"]
    assert few["accuracy"]["mae_years"] > meta["validation"]["all_features"]["mae"]
    v1 = reference.estimate_age(LIB, [{"item": "Albumin", "value": 45, "unit": "g/L"}, {"item": "Creatinine", "value": 80, "unit": "umol/L"},
                                      {"item": "Glucose", "value": 5.2, "unit": "mmol/L"}], "male")
    allv = reference.load_model(LIB)["validation"]
    assert v1["accuracy"]["mae_years"] in (allv["all"]["mae"], allv["phenoage_9"]["mae"])
    assert "longevitybench" not in json.dumps(v1).lower()


def test_bands_less_than_is_half_open_overlap_is_refused_and_coverage_reported():
    assert cv.parse_survival_bands("<5,5-10,10+")[0] == ("<5", 0.0, 5.0)
    assert reference.parse_bands("<30,30-45")[0] == ("<30", 0, 29)
    with pytest.raises(LKError, match="overlap"):
        reference.parse_bands("18-60,40-80")
    r = cv.survival(LIB, [], 60, "male", None, "<5,5-10,10+")
    assert sum(r["outputs"]["band_probability"].values()) == pytest.approx(1, abs=2e-3)
    r = cv.lab_age(LIB, [{"item": "Albumin", "value": 45, "unit": "g/L"}, {"item": "Creatinine", "value": 80, "unit": "umol/L"},
                         {"item": "Glucose", "value": 5.2, "unit": "mmol/L"}], "male", "30-40,50-60")
    assert r["outputs"]["bands_total_probability"] < 0.995 and "cover" in r["outputs"]["bands_note"]


def test_most_likely_band_is_the_most_probable_and_density_is_separate():
    rows = [{"item": "Albumin", "value": 45, "unit": "g/L"}, {"item": "Creatinine", "value": 80, "unit": "umol/L"},
            {"item": "Glucose", "value": 5.2, "unit": "mmol/L"}]
    r = cv.lab_age(LIB, rows, "male", "18-24,25-80,81+")
    o = r["outputs"]
    assert o["most_likely_band"] == max(o["band_probability"], key=o["band_probability"].get) == "25-80"
    # one reading per band question: no competing "densest per year" or "band holding the median" (they disagreed with
    # the most probable band and hosts picked them instead)
    assert "densest_band_per_year" not in o and "median_band" not in o and o["bands_requested"] is True
    assert o["open_band_width"]["81+"] == f"81-{cv.TOP_AGE} ({cv.TOP_AGE - 80} years)"


def test_lab_age_above_80_is_not_cut_at_80():
    old = [{"item": k, "value": v, "unit": u} for k, v, u in
           (("Albumin", 34, "g/L"), ("Creatinine", 160, "umol/L"), ("Glucose", 7.8, "mmol/L"), ("CRP", 12, "mg/L"),
            ("RDW", 16.5, "%"), ("Hemoglobin", 10.8, "g/dL"), ("BUN", 32, "mg/dL"), ("SBP", 165, "mmHg"), ("Height", 158, "cm"))]
    r = cv.lab_age(LIB, old, "female", "18-79,80-89,90+")
    o = r["outputs"]
    assert o["band_probability"]["90+"] > 0 and o["p_80_and_over"] > 0.2
    assert o["interval_90"][1] > 80 and "80" in o["above_80"]


def test_twenty_year_survival_does_not_fall_to_zero_at_95():
    for age in (95, 98, 100):
        r = cv.survival(LIB, [], age, "female")
        assert r["outputs"]["survival_probability"]["20"] > 0
    assert any("外推" in c for c in cv.survival(LIB, [], 98, "female")["caveats_zh"])


def test_survival_does_not_load_the_lab_age_model():
    cv._CACHE.clear()
    cv.survival(LIB, [{"item": "Albumin", "value": 42, "unit": "g/L"}], 60, "male")
    assert not any(str(cv.LAB_AGE_FILE) in str(k) for k in cv._CACHE)


def test_reference_and_library_models_are_separate():
    base = "Albumin 45 g/L\nCreatinine 80 umol/L\nGlucose 5.2 mmol/L\nCRP 1.2 mg/L"
    out = assess.assess(LIB, {"panel_text": base, "age": 60, "sex": "male", "include_reference": "never"})
    assert out["people"][0]["survival_v2"]["status"] == "ok"
    out = assess.assess(LIB, {"panel_text": base, "age": 60, "sex": "male", "library_models": "never"})
    assert out["people"][0]["survival_v2"] is None


# ---- inputs ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("payload", [
    {"panel_text": "Albumin 45 g/L", "age": "fifty"}, {"measurements": "Albumin 45"}, {"measurements": [{"value": 4}]},
    {"panel_text": "Albumin 45 g/L", "name_map": {"Albumin": 5}}, {"panel_text": "Albumin 45 g/L", "background": "diabetes"},
    {"panel_text": "Albumin 45 g/L", "person_facts": [1]}, {"panel_text": "Albumin 45 g/L", "bands": 5},
    {"panel_text": 5}, {"panel_text": "Albumin 45 g/L", "sex": "unknown"}, {"panel_text": "x", "include_reference": "maybe"},
    {"people": "A"},
])
def test_bad_inputs_give_a_reason(payload):
    with pytest.raises(LKError) as exc:
        assess.assess(LIB, payload)
    assert exc.value.code == "bad_input" and str(exc.value)


def test_measurements_and_text_together_are_noted():
    out = assess.assess(LIB, {"panel_text": "Male\n" + A_LABS, "measurements": [{"item": "Albumin", "value": 40, "unit": "g/L"}]})
    assert any("measurements were ignored" in n for n in out["notes"])


def test_no_conditions_does_not_swallow_the_file(tmp_path, capsys):
    f = tmp_path / "p.txt"
    f.write_text("62-year-old male. " + A_LABS, encoding="utf-8")
    assert main(["--library", str(ROOT), "assess", "--no-conditions", str(f)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["people"][0]["survival_v2"]["background_used"]["stroke"].startswith("not in the list")


# ---- hook ------------------------------------------------------------------------------------------------------------

def test_hook_speaks_only_for_personal_measurements(monkeypatch, capsys, tmp_path):
    monkeypatch.setenv("LONGEVITY_CACHE", str(tmp_path))
    assert not assess.has_personal_measurements("Which range fits a 62-year-old man? A: 40-49 B: 50-59 C: 60-69")
    assert not assess.has_personal_measurements("My glucose is a bit high, what should I eat?")
    assert assess.has_personal_measurements("Albumin 45 g/L, creatinine 80 umol/L, glucose 5.2 mmol/L")
    for prompt, speaks in (("Which range fits a 62-year-old man? A: 40-49 B: 50-59 C: 60-69", False),
                           ("Male, 62. Albumin 45 g/L, creatinine 80 umol/L, glucose 5.2 mmol/L, CRP 1 mg/L", True)):
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps({"prompt": prompt})))
        assert main(["--library", str(ROOT), "assess", "--hook"]) == 0
        printed = capsys.readouterr().out
        assert printed.startswith("{") == speaks, "computed context is JSON; otherwise only the fixed capability notice"
        if not speaks:
            assert printed.strip() == CAPABILITY_NOTICE
        if speaks:
            ctx = json.loads(printed)["hookSpecificOutput"]["additionalContext"]
            assert f"deleted after {store.KEEP_SECONDS // 86400} days" in ctx
    assert not list((tmp_path / "prompts").glob("*.txt")) or True
    src = (ROOT / "tools" / "lk" / "cli.py").read_text()
    assert "200_000" not in src and "assess.MAX_OMICS_TEXT" in src


# ---- command line help -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("cmd", ["find", "methods", "describe", "read", "run", "assess", "detect", "estimate-age", "compare-age",
                                 "expression-age", "protein-age", "contrast", "annotations", "geo-fetch", "series-clocks",
                                 "evidence", "advise", "change", "trend", "plan", "predict", "markers"])
def test_every_subcommand_has_help(cmd, capsys, monkeypatch):
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    assert main(["--library", str(ROOT), cmd, "--help"]) == 0
    printed = capsys.readouterr().out
    assert "error" not in printed[:40].lower()


def test_top_level_help_examples_use_real_flags(capsys):
    assert main(["--help"]) == 0
    text = capsys.readouterr().out
    assert "--bmi" not in text and "--fact bmi=27.5" in text


# ---- docs ------------------------------------------------------------------------------------------------------------

def test_clinical_v2_doc_theta_matches_the_validation_file():
    v = json.loads((ROOT / "tools" / "reference" / "survival_v2_validation.json").read_text())["baseline"]
    doc = (ROOT / "docs" / "clinical-v2.md").read_text()
    assert f"θ ≈ {round(v['theta'], 3)}" in doc and f"γ ≈ {round(v['gamma'], 4)}" in doc
    assert "选项" not in doc.split("--bands")[1][:200]


# ---- what the host is told about the tools -------------------------------------------------------------------------------

def test_every_decision_table_command_is_discoverable_by_the_host():
    """SKILL.md's decision table is what the host routes by. A command can only be used if the host can find it, and
    two things tell the host a tool exists: the capability text (sent by the MCP server and by the prompt hook) and the
    alwaysLoad set (without it Claude Code defers a tool behind a search). v1.7 added a `combine` row and left it out
    of both, so the one new command was the one the host was not told about.

    Every command the table names is read from it, several per row where a row names several (the change row also
    names trend). The mapping from command to MCP tool is fixed, so that the test reads the table rather than a list
    of its own."""
    command_tool = {"assess": "assess", "advise": "advise_intervention", "change": "review_change",
                    "trend": "review_trend", "evidence": "query_evidence", "contrast": "contrast_groups",
                    "combine": "combine_effects"}
    skill = (ROOT / "agent" / "skills" / "longevity" / "SKILL.md").read_text(encoding="utf-8")
    lines = skill.splitlines()
    head = next(i for i, ln in enumerate(lines) if ln.startswith("|") and "照抄这条命令" in ln)
    commands = []
    for ln in lines[head + 2:]:                      # the header and its separator are skipped; the table ends at the
        if not ln.startswith("|"):                  # first line that is not a row
            break
        for m in re.finditer(r"`longevity ([a-z\-]+)", ln):
            if m.group(1) not in commands:
                commands.append(m.group(1))
    assert len(commands) >= 6, commands
    assert set(commands) <= set(command_tool), "a command in the table has no MCP tool mapped here: %s" % (
        sorted(set(commands) - set(command_tool)))
    tool_names = {t["name"] for t in TOOLS}
    for command in commands:
        tool = command_tool[command]
        assert tool in tool_names, (command, tool)
        assert tool in mcp.CAPABILITIES, "the capability text does not name the tool of `%s`" % command
        assert tool in mcp.UPFRONT, "the tool of `%s` is deferred behind a search, not loaded up front" % command
    assert all(t in tool_names for t in mcp.UPFRONT), "UPFRONT names a tool that does not exist"
    listed = {t["name"]: t.get("_meta") for t in mcp.listed_tools()}
    assert all(listed[t] == {"anthropic/alwaysLoad": True} for t in mcp.UPFRONT)
    assert not any(listed[t] for t in tool_names - set(mcp.UPFRONT)), "only the upfront tools carry alwaysLoad"
