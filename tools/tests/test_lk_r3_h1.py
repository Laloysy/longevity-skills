"""Third review round, H1 (engine flow and omics): one regression test per finding, inputs taken from the review
scripts (rr3/t/g1b.py, s1.py, s3.py, s4.py, g1c.py, g1k.py, g1l.py, g1m.py, s5.py, s6.py, g2/c4.py; rl3/g1/labels2.py)."""

import json
import subprocess
import sys

import pytest

from r3_fixtures import LAB, LAB_ZH, LIB, ROOT, block, m_value, young_old

from tools.lk import assess, cli, compare, dnam_age, omics_labels, panel, reference  # noqa: E402
from tools.lk.library import LKError  # noqa: E402


def _people(r):
    return [(p["label"], p["age"], p["sex"], p["values_read"]) for p in r["people"]]


# ------------------------------------------------------------------ E3-P0-1 header lines are not people

@pytest.mark.parametrize("text,age,sex", [
    ("患者性别：男，58岁\n患者血压：130/80 mmHg\n" + LAB_ZH, 58.0, "male"),          # rr3/t/g1b.py
    ("受试者年龄：58岁\n受试者体重：70 kg\n" + LAB_ZH, 58.0, None),
    ("Patient Zhang:\nmale 58 years old\n" + LAB_ZH, 58.0, "male"),
    ("个体信息：男 58岁\n个体血检：\n" + LAB_ZH, 58.0, "male"),
    ("患者姓名：张三\n患者性别：男\n患者年龄：58岁\n" + LAB, 58.0, "male"),           # rr3/t/s1.py
    ("Patient name: John\nPatient weight: 80 kg\nPatient height: 175 cm\n" + LAB, None, None),
    ("H: 172 cm\nW: 70 kg\n" + LAB, None, None),
    ("T: 36.8\nP: 72\n" + LAB, None, None),
    ("患者主诉：乏力\n患者诊断：高血压\n" + LAB, None, None),
    ("Q: my labs\nA: " + LAB, None, None),
    ("患者年龄：58岁\n患者血压：130/80 mmHg\n" + LAB_ZH, 58.0, None),                # rr3/t/s3.py
])
def test_e3_p0_1_report_header_is_one_person(text, age, sex):
    r = assess.assess(LIB, {"panel_text": text})
    assert len(r["people"]) == 1, _people(r)
    p = r["people"][0]
    assert p["label"] is None and p["age"] == age and p["sex"] == sex and p["values_read"] >= 9
    assert len(panel.split_people(text)) == 1


@pytest.mark.parametrize("hdr", ["Sample tissue: whole blood\nSample platform: EPIC\n", "样本组织：全血\n样本平台：EPIC\n",
                                 "Sample tissue:\nwhole blood\nSample array: EPIC v2\n", "Donor OLD:\n"])
def test_e3_p0_1_methylation_header_is_one_sample(hdr):
    _cp, _young, old = young_old()  # rr3/t/s4.py
    r = assess.assess(LIB, {"panel_text": hdr + block(old)})
    meth = r["methylation"]
    assert len(meth) == 1 and meth[0].get("label") is None and meth[0]["status"] == "ok"


def test_e3_p0_1_header_above_two_samples_keeps_the_pair():
    _cp, young, old = young_old()  # rr3/t/s4.py "hdr+AB"
    t = "Sample tissue: whole blood\nSample A:\n" + block(young) + "\nSample B:\n" + block(old)
    assert [p["label"] for p in panel.split_people(t)] == ["A", "B"]
    r = assess.assess(LIB, {"panel_text": t})
    assert r["pair"] and r["pair"]["labels"]["A"] == "A" and r["pair"]["readouts"]["p_older_by_label"]["B"] > 0.5
    cmp = compare.compare_from_payload(LIB, {"panel_text": t})
    assert cmp["status"] == "ok" and cmp["outputs"]["looks_older_label"] == "B"


def test_e3_p0_1_age_sex_only_part_joins_the_next_part():
    text = "Patient Li:\n男，58岁\nSample blood:\n" + LAB
    assert len(panel.split_people(text)) == 1
    # two parts that each state their own age and sex stay two people
    two = "Participant A: male, 40 years old\n" + LAB + "\nParticipant B: female, 70 years old\n" + LAB
    assert [p["label"] for p in panel.split_people(two)] == ["A", "B"]


# ------------------------------------------------------------------ E3-P0-2 a global age with a lab and an omics person

def test_e3_p0_2_global_age_is_not_given_to_the_lab_person_next_to_a_methylation_person():
    _cp, young, _old = young_old()  # rr3/t/g1m.py
    y = block(young)
    r = assess.assess(LIB, {"people": [{"label": "Dad", "text": LAB}, {"label": "Me", "text": y}], "age": 35, "sex": "male"})
    dad = r["people"][0]
    assert dad["label"] == "Dad" and dad["age"] is None and dad["survival_v2"] is None
    assert any("not applied to anyone" in n and "2 people" in n for n in r["notes"])
    r = assess.assess(LIB, {"panel_text": "Sample Dad:\n" + LAB + "\nSample Me:\n" + y, "age": 35})
    assert r["people"][0]["age"] is None and r["people"][0]["survival_v2"] is None
    assert any("not applied to anyone" in n and "Me" in n for n in r["notes"])
    # one person: still applied
    r = assess.assess(LIB, {"panel_text": LAB, "age": 35, "sex": "male"})
    assert r["people"][0]["age"] == 35.0


# ------------------------------------------------------------------ E3-P1-3 estimate_age routes people by kind

def test_e3_p1_3_estimate_age_people_lab_and_methylation_each_get_their_own_method():
    _cp, _young, old = young_old()  # rr3/t/g1l.py "est people lab+meth"
    lab = "male\n" + LAB
    r = reference.estimate_from_payload(LIB, {"people": [{"label": "x", "text": lab}, {"label": "y", "text": block(old)}]})
    x, y = r["people"]
    assert x["method"] == "nhanes-age-reference" and x["status"] == "ok" and x["v2"]["status"] == "ok"
    assert y["method"] == "dnam-partial-age-blood" and y["status"] == "ok"
    assert "different kinds of data" in r["note"]


# ------------------------------------------------------------------ E3-P1-4 heights and durations are not ages

@pytest.mark.parametrize("text", ["I'm 5'10\"", "I am 6 foot", "I am 4 years into treatment", "I am 5 foot 10",
                                  "I'm 6 feet tall and 80 kg", "I am 30 kg overweight", "I'm 70kg", "I am 18 months pregnant"])
def test_e3_p1_4_height_weight_duration_not_read_as_age(text):
    assert panel.parse_panel(text)[0]["age"] is None


@pytest.mark.parametrize("text,age", [("I'm 45", 45.0), ("I am 52", 52.0), ("My son is 10. I'm 40.", 40.0),
                                      ("I have been taking it for 10 years, I am 52", 52.0)])
def test_e3_p1_4_own_age_still_read(text, age):
    assert panel.parse_panel(text)[0]["age"] == age


# ------------------------------------------------------------------ E3-P2 sex written as M 45, F/45, 45 yo M, He is 50

@pytest.mark.parametrize("text,age,sex", [("M 45", 45.0, "male"), ("45 yo M", 45.0, "male"), ("F/45", 45.0, "female"),
                                          ("He is 50", 50.0, "male"), ("She is 61 and has diabetes", 61.0, "female")])
def test_e3_p2_sex_short_forms(text, age, sex):
    p = panel.parse_panel(text)[0]
    assert (p["age"], p["sex"]) == (age, sex)


def test_e3_p2_sex_short_forms_do_not_fire_on_lab_rows():
    for t in ("FT4 15 pmol/L", "TSH 2.1 mIU/L", "WBC 6.2 10^9/L\nMCV 90 fL", LAB):
        assert panel.parse_panel(t)[0]["sex"] is None, t


# ------------------------------------------------------------------ E3-P1-6 what is not compared, and why

def test_e3_p1_6_lab_person_and_methylation_person_are_not_compared_and_it_is_said():
    _cp, _young, old = young_old()  # rr3/t/g1k.py "A lab, B meth"
    r = assess.assess(LIB, {"panel_text": "Sample A:\n" + LAB + "\nSample B:\n" + block(old)})
    assert r["pair"] is None and r["pair_v2"] is None
    assert any("different kinds of data" in n for n in r["notes"]), r["notes"]


def test_e3_p1_6_three_people_given_explicitly_say_no_pairwise_comparison():
    _cp, young, old = young_old()  # rr3/t/s5.py "people 3 meth"
    y, o = block(young), block(old)
    r = assess.assess(LIB, {"people": [{"label": "x", "text": y}, {"label": "y", "text": o}, {"label": "z", "text": y}]})
    assert any("3 people: no pairwise comparison" in n for n in r["notes"])


def test_e3_p1_6_compare_with_one_or_three_people_gives_the_reason():
    _cp, young, old = young_old()  # rr3/t/g1l.py "cmp people 3" / "cmp people 1"
    y, o = block(young), block(old)
    three = compare.compare_from_payload(LIB, {"people": [{"label": "x", "text": y}, {"label": "y", "text": o},
                                                          {"label": "z", "text": o}]})
    assert three["status"] == "input_problem" and "3 个人" in three["message_zh"] and "两个人" in three["message_zh"]
    one = compare.compare_from_payload(LIB, {"people": [{"label": "x", "text": y}]})
    assert one["status"] == "input_problem" and "只有 1 个人" in one["message_zh"]
    text3 = "Sample A:\n" + y + "\nSample B:\n" + o + "\nSample C:\n" + y
    got = compare.compare_from_payload(LIB, {"panel_text": text3})
    assert got["status"] == "input_problem" and "3 个人" in got["message_zh"]
    single = compare.compare_from_payload(LIB, {"panel_text": y})
    assert single["status"] == "input_problem" and "只读到 1 份" in single["message_zh"]


# ------------------------------------------------------------------ E3-P1-7/8 one case rule for labels

def test_e3_p1_8_people_A_and_a_are_not_merged_into_one_key():
    _cp, young, old = young_old()  # rr3/t/s6.py
    y, o = block(young), block(old)
    for call in (assess.assess, reference.estimate_from_payload, compare.compare_from_payload):
        with pytest.raises(LKError) as e:
            call(LIB, {"people": [{"label": "A", "text": y}, {"label": "a", "text": o}]})
        assert e.value.code == "bad_input" and "differ only in case" in str(e.value)
    with pytest.raises(LKError):
        assess.assess(LIB, {"people": [{"label": "B", "text": "male 50 years old\n" + LAB},
                                       {"label": "b", "text": "female 70 years old\n" + LAB}]})


def test_e3_p1_7_cli_labels_in_different_case_are_one_person(tmp_path):
    two = "Mom:\n" + LAB + "\n\nDad:\n" + LAB.replace("45 g/L", "40 g/L")
    f = tmp_path / "two.txt"
    f.write_text(two, encoding="utf-8")
    out = subprocess.run([sys.executable, str(ROOT / "longevity"), "assess", "--age", "mom:60", "--sex", "Mom:female",
                          "--age", "DAD:62", "--sex", "dad:male", str(f)], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    d = json.loads(out.stdout)
    assert [(p["label"], p["age"], p["sex"]) for p in d["people"]] == [("Mom", 60.0, "female"), ("Dad", 62.0, "male")]
    assert not d["notes"]


def test_e3_p1_7_label_rule_is_the_same_everywhere():
    assert panel.label_key("Mom") == panel.label_key("mom") == panel.label_key("MOM")
    assert panel.label_key("a") == panel.label_key("A")
    text = "Sample A:\n" + LAB + "\nSample B:\n" + LAB.replace("45 g/L", "40 g/L") + "\nSample a:\nHbA1c 5.5 %"
    assert [p["label"] for p in panel.split_people(text)] == ["A", "B"]
    assert omics_labels.split_people("Sample A:\nIL6 1\nTNF 2\nCRP 3\nSample a:\nIL6 2\nTNF 3\nCRP 4") == []
    r = assess.assess(LIB, {"panel_text": "Mom:\n" + LAB + "\nDad:\n" + LAB, "person_facts": {"MOM": {"age": 60}}})
    assert r["people"][0]["age"] == 60.0


# ------------------------------------------------------------------ L3-P2-9 / E3-P2-8 more ways of marking people

@pytest.mark.parametrize("a,b,labels", [("**A**", "**B**", ["A", "B"]), ("## A", "## B", ["A", "B"]),
                                        ("Mother:", "Father:", ["Mother", "Father"]), ("Mom:", "Dad:", ["Mom", "Dad"]),
                                        ("患者一：", "患者二：", ["患者一", "患者二"])])
def test_l3_p2_9_labels_without_colon_and_relations(a, b, labels):
    body1 = "Glucose 5.6 mmol/L\nCreatinine 70 umol/L\nAlbumin 42 g/L\nCRP 1.2 mg/L\n"  # rl3/g1/labels2.py
    body2 = "Glucose 4.9 mmol/L\nCreatinine 50 umol/L\nAlbumin 46 g/L\nCRP 0.3 mg/L\n"
    r = assess.assess(LIB, {"panel_text": f"{a}\n{body1}\n{b}\n{body2}"})
    assert [p["label"] for p in r["people"]] == labels
    assert r["people"][0]["conflicts"] == []


def test_l3_p2_9_single_word_headings_are_not_people():
    text = "**Biochemistry**\nAlbumin 45 g/L\nCreatinine 80 umol/L\n**Hematology**\nWBC 6 10^9/L\nMCV 90 fL"
    assert len(panel.split_people(text)) == 1
    assert len(panel.split_people("Mother: diabetes\nFather: hypertension\n" + LAB)) == 1


# ------------------------------------------------------------------ E3-P0-3 a degenerate sample does not vote

def _ab(fa, fb):
    _cp, young, old = young_old()
    return ("Sample A:\n" + "\n".join(f"{c} {fa(v)}" for c, v in young.items())
            + "\nSample B:\n" + "\n".join(f"{c} {fb(v)}" for c, v in old.items()))


@pytest.mark.parametrize("name,fa", [("beta young x1.7", lambda v: f"{v * 1.7:.3f}"), ("const .5", lambda v: "0.5")])
def test_e3_p0_3_vote_abstains_when_one_sample_fails_the_single_sample_checks(name, fa):
    t = _ab(fa, lambda v: f"{v:.3f}")  # rr3/g2/c4.py
    r = compare.compare_from_payload(LIB, {"panel_text": t})
    assert r["status"] == "abstained" and not r.get("outputs"), name
    assert r["scale"]["gate"]["A"] == "failed" and not r["scale"].get("assumed_same_scale")
    a = assess.assess(LIB, {"panel_text": t})
    assert a["pair"] is None
    assert not any("Leans to" in ln for ln in a["brief"].splitlines())


def test_e3_p0_3_valid_mixed_scales_still_vote():
    for fa, fb in ((lambda v: f"{m_value(v):.3f}", lambda v: f"{v:.3f}"), (lambda v: f"{v * 100:.1f}%", lambda v: f"{v:.3f}")):
        r = compare.compare_from_payload(LIB, {"panel_text": _ab(fa, fb)})
        assert r["status"] == "ok" and r["outputs"]["looks_older_label"] == "B"


def test_e3_p0_3_same_scale_assumed_only_when_both_unknown_and_not_degenerate():
    import random
    rng = random.Random(5)
    fake = [f"cg{99000000 + i:08d}" for i in range(30)]
    both = ("Sample A:\n" + "\n".join(f"{c} {rng.random():.3f}" for c in fake)
            + "\nSample B:\n" + "\n".join(f"{c} {rng.random():.3f}" for c in fake))
    got = compare._methylation_on_m(LIB, compare.parse_pairs(both))
    assert got[1].get("assumed_same_scale") is True
    const = "Sample A:\n" + "\n".join(f"{c} 0.5" for c in fake) + "\nSample B:\n" + "\n".join(f"{c} {rng.random():.3f}" for c in fake)
    pairs, info = compare._methylation_on_m(LIB, compare.parse_pairs(const))
    assert pairs is None and not info.get("assumed_same_scale")


# ------------------------------------------------------------------ L3-P1-1 a prior never enters the answer

def test_l3_p1_1_main_result_has_no_prior_and_conflict_is_by_probability_outside():
    _cp, _young, old = young_old()  # rr3/t/g1g.py
    o_text = block(old)
    free = assess.assess(LIB, {"panel_text": o_text})["methylation"][0]["outputs"]
    r = assess.assess(LIB, {"panel_text": o_text, "prior_age": "20-30"})
    o = r["methylation"][0]["outputs"]
    assert o["age_estimate"] == free["age_estimate"] and o["interval_90"] == free["interval_90"]
    assert o["with_prior"]["conflict"] is True and o["with_prior"]["p_outside_prior"] >= dnam_age.PRIOR_CONFLICT_P
    assert "(no prior)" in r["brief"] and "extra result, not the answer" in r["brief"]
    ok = assess.assess(LIB, {"panel_text": o_text, "prior_age": "18-110"})["methylation"][0]["outputs"]
    assert ok["with_prior"]["conflict"] is False and ok["age_estimate"] == free["age_estimate"]


def test_l3_p1_1_prior_equal_to_or_inside_a_band_is_not_used():
    _cp, _young, old = young_old()
    bands = "18-30, 30-45, 45-60, 60-75, 75+"
    for pr in ("60-75", "62-70", "75+"):
        out = dnam_age.estimate(LIB, old, prior=pr, bands=bands)
        assert out["outputs"]["with_prior"] is None and out["outputs"]["prior"]["used"] is False, pr
        assert any("没有采用" in c for c in out["caveats_zh"])
    used = dnam_age.estimate(LIB, old, prior="18-110", bands=bands)
    assert used["outputs"]["prior"]["used"] is True


def test_l3_p1_1_very_narrow_priors_are_refused_or_explained():
    _cp, _young, old = young_old()
    for pr in ("0-0", "110+"):
        with pytest.raises(LKError):
            assess.assess(LIB, {"panel_text": block(old), "prior_age": pr})
    out = dnam_age.estimate(LIB, old, prior="<1")
    assert out["outputs"]["with_prior"] is not None and any("先验只有" in c for c in out["caveats_zh"])


def test_l3_p1_1_prior_given_to_a_comparison_protein_or_expression_is_said_unused():
    _cp, young, old = young_old()
    t = "Sample A:\n" + block(young) + "\nSample B:\n" + block(old)
    r = assess.assess(LIB, {"panel_text": t, "prior_age": "18-110"})
    assert r["pair"] and any("prior_age is used only" in n for n in r["notes"])
    c = compare.compare_from_payload(LIB, {"panel_text": t, "prior_age": "18-110"})
    assert "prior_not_used_zh" in c
    from tools.lk import mcp
    got = mcp.call(LIB, "compare_age", {"panel_text": t, "prior_age": "18-110"})
    assert "prior_not_used_zh" in got


def test_l3_p1_1_examples_are_wide_population_intervals_only():
    import re
    from tools.lk import mcp
    descs = [t["inputSchema"]["properties"]["prior_age"]["description"] for t in mcp.TOOLS
             if "prior_age" in t["inputSchema"].get("properties", {})]
    cli_src = (ROOT / "tools/lk/cli.py").read_text(encoding="utf-8")
    descs += re.findall(r'"--prior-age", help=((?:"[^"]*"\s*)+)', cli_src)
    assert len(descs) >= 4
    for d in descs:
        assert "18-110" in d and not re.search(r"20-45|65\+|60\+|<18", d), d
    skill = (ROOT / "agent/skills/longevity/SKILL.md").read_text(encoding="utf-8")
    assert "某个年龄段的人群" not in skill and "`18-110`" in skill


# ------------------------------------------------------------------ E3-P1-9 methylation caveats reach the summary

def test_e3_p1_9_methylation_caveats_are_in_the_summary():
    import random
    rng = random.Random(0)
    from r3_fixtures import sample, top
    few = sample(rng.sample(top()[:20000], 5), 25, rng)  # rr3/new/d1.py: 5 CpGs -> corroborating only
    r = assess.assess(LIB, {"panel_text": block(few)})
    m = r["methylation"][0]
    assert m["status"] == "ok" and m.get("summary_zh")
    assert "Caveats: " + m["summary_zh"] in r["brief"]


# ------------------------------------------------------------------ E3-P2 smaller items fixed on the way

def test_e3_p2_same_value_in_two_units_is_not_a_conflict():
    base = "Male\nAlbumin 45 g/L\nAlbumin {} g/dL\nCreatinine 80 umol/L\nGlucose 5.2 mmol/L\nCRP 1 mg/L"  # rr3/t/g1o.py
    assert assess.assess(LIB, {"panel_text": base.format("4.5")})["people"][0]["conflicts"] == []
    assert assess.assess(LIB, {"panel_text": base.format("3.5")})["people"][0]["conflicts"][0]["item"] == "albumin"


def test_e3_p2_lymphocyte_percent_and_absolute_count_with_wbc():
    t = ("male 60 years old\nAlbumin 45 g/L\nCreatinine 80 umol/L\nGlucose 5.2 mmol/L\nCRP 1.2 mg/L\nWBC 6 10^9/L\nMCV 90 fL\n"
         "RDW 13 %\nALP 70 U/L\n{}")
    for lymph in ("淋巴细胞 30 %", "淋巴细胞绝对值 1.8 10^9/L", "Lymphocyte 1.8 10^9/L"):  # rr3/t/g1d.py, g1e.py
        r = assess.assess(LIB, {"panel_text": t.format(lymph)})
        pheno = next(x for x in r["people"][0]["published"] if x["method"] == "accelerated-biological-aging-risk")
        assert pheno["status"] == "ok", (lymph, pheno)
    from tools.lk import aliases
    got = aliases.derive_lymphocyte_pct([{"item": "WBC", "value": "6", "unit": "10^9/L"},
                                         {"item": "淋巴细胞绝对值", "value": "1.8", "unit": "10^9/L"}])
    assert got[1]["value"] == "30.0" and got[1]["unit"] == "%" and "derived_from" in got[1]


def test_e3_p2_hook_ignores_group_summary_values():
    for t in ("Study cohort mean values: Albumin 42 g/L, CRP 3 mg/L, WBC 7 10^9/L (n=500)",  # rr3/new/hk.py
              "队列均值：白蛋白 42 g/L，肌酐 80 umol/L，血糖 5.2 mmol/L"):
        assert assess.has_personal_measurements(t) is False
    assert assess.has_personal_measurements("My doctor said: albumin 45 g/L, creatinine 80 umol/L, glucose 5.2 mmol/L. Am I ok?")


def test_e3_p2_mcp_descriptions_match_behaviour():
    from tools.lk import mcp
    tools = {t["name"]: t["description"] for t in mcp.TOOLS}
    assert "about 12 with the 9 PhenoAge items" in tools["estimate_age"]
    assert "always gives the side" not in tools["compare_age"] and "'either'" in tools["compare_age"]
    skill = (ROOT / "agent/skills/longevity/SKILL.md").read_text(encoding="utf-8")
    assert "恰好等于 0.5 时任选一方" in skill


def test_e3_p2_methylation_abstention_reason_is_exact():
    _cp, _young, old = young_old()  # rr3/new/d6.py: every value NaN
    out = dnam_age.estimate(LIB, {k: float("nan") for k in old})
    assert out["status"] == "input_problem" and "不是有限数" in out["message_zh"] and "没有读到" not in out["message_zh"]
