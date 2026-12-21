"""Intervention advice: cautions checked against a person's facts, and a lean derived by fixed rules."""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.lk import advise  # noqa: E402
from tools.lk.library import Library, LKError  # noqa: E402

LIB = Library(ROOT)
LIB_REAL = LIB
SRC = {"title": "fixture", "year": 2020, "doi": None, "pmid": None, "url": "https://example.org", "kind": "guideline"}
FIXTURE = {"interventions": [
    {"id": "caloric_restriction", "names_en": ["caloric restriction", "calorie restriction"], "names_zh": ["热量限制"], "kind": "lifestyle",
     "status": {"text": "fixture"},
     "human_evidence": [{"claim_zh": "示例", "design": "RCT", "direction": "benefit", "source": SRC, "quote": "q", "verified": True}],
     "cautions": [
         {"level": "avoid", "applies_when": [{"field": "bmi", "op": "<", "value": 18.5}], "reason_zh": "体重过低", "source": SRC, "quote": "q"},
         {"level": "avoid", "applies_when": [{"field": "pregnant", "op": "is", "value": True}], "reason_zh": "妊娠", "source": SRC, "quote": "q"},
         {"level": "caution", "applies_when": [{"field": "medication", "op": "has", "value": "insulin"}], "reason_zh": "低血糖风险", "source": SRC, "quote": "q"},
         {"level": "caution", "applies_when": [{"field": "age", "op": ">=", "value": 65}, {"field": "condition", "op": "has", "value": "sarcopenia"}],
          "reason_zh": "老年肌少症", "source": SRC, "quote": "q"},
         {"level": "caution", "applies_when": [{"field": "other", "op": "text", "value": "history of syncope"}], "reason_zh": "其他", "source": SRC, "quote": "q"}],
     "monitoring": [{"what": "体重", "why": "防止过度下降", "source": SRC}]},
    {"id": "rapamycin", "names_en": ["rapamycin", "sirolimus"], "names_zh": ["雷帕霉素"], "kind": "drug", "status": {"text": "fixture"},
     "human_evidence": [], "cautions": [], "monitoring": []},
    {"id": "fisetin", "names_en": ["fisetin"], "names_zh": ["漆黄素"], "kind": "supplement", "status": {"text": "fixture"},
     "human_evidence": [{"claim_zh": "示例", "design": "RCT", "direction": "no_effect", "source": SRC, "quote": "q", "verified": True}],
     "cautions": [], "monitoring": []}]}


@pytest.fixture(autouse=True)
def table(monkeypatch):
    monkeypatch.setattr(advise, "load_table", lambda lib: FIXTURE)


def run(**payload):
    return advise.advise(LIB, payload)


def test_lean_follows_the_fixed_rules():
    everything_known = dict(intervention="热量限制", age=52, bmi=27.5, pregnant=False, conditions=[], medications=[])
    ok = run(**everything_known)
    assert ok["status"] == "ok" and ok["lean"] == "reasonable_to_consider" and ok["missing_facts"] == []
    assert [c["applies"] for c in ok["checks"]] == ["not_checkable"], "cautions that do not apply are not listed; the uncheckable one is shown"
    thin = run(**{**everything_known, "bmi": 17.9})
    assert thin["lean"] == "not_advised" and thin["checks"][0]["reason_zh"] == "体重过低" and thin["checks"][0]["applies"] is True
    on_insulin = run(**{**everything_known, "medications": ["insulin"]})
    assert on_insulin["lean"] == "clinician_first"
    old = run(**{**everything_known, "age": 70, "conditions": ["sarcopenia"]})
    assert old["lean"] == "clinician_first", "a rule with two conditions applies only when both hold"
    assert run(**{**everything_known, "age": 70})["lean"] == "reasonable_to_consider"
    assert run(intervention="sirolimus", conditions=[], medications=[])["lean"] == "clinician_first", "a prescription drug always goes to a clinician"
    assert run(intervention="漆黄素")["lean"] == "insufficient_human_evidence"


def test_missing_facts_are_reported_not_assumed():
    out = run(intervention="calorie restriction", age=40)
    assert out["lean"] == "needs_facts" and set(out["missing_facts"]) == {"bmi", "pregnant", "medications"}
    assert "可以考虑" not in out["lean_zh"] or "不给出可以考虑" in out["lean_zh"], "missing key facts never read as reasonable"
    unknown = [c for c in out["checks"] if c["applies"] == "unknown"]
    assert len(unknown) == 3 and any("缺少" in c for c in out["caveats_zh"])
    assert "conditions" not in out["missing_facts"], "the sarcopenia rule cannot apply at 40, so its condition is not asked for"


def test_facts_are_read_from_a_pasted_report():
    text = "52-year-old male. BMI 17.2 kg/m2; LDL (mg/dL) 130; Glycohemoglobin (%) 5.6"
    out = run(intervention="热量限制", panel_text=text)
    assert out["facts_used"]["age"] == 52 and out["facts_used"]["bmi"] == 17.2 and out["facts_used"]["hba1c"] == 5.6
    assert abs(out["facts_used"]["ldl"] - 3.362) < 0.01, "mg/dL is converted to mmol/L"
    assert out["lean"] == "not_advised"


def test_names_vocabulary_and_unknown_interventions():
    assert run(intervention="16:8 calorie restriction plan", bmi=25)["intervention"]["id"] == "caloric_restriction"
    missing = run(intervention="冷水浴")
    assert missing["status"] == "not_in_table" and "library_evidence" in missing and "rapamycin" in missing["interventions_in_table"]
    odd = run(intervention="热量限制", age=70, bmi=27.5, pregnant=False, conditions=["made_up_condition"], medications=[])
    assert odd["lean"] == "needs_facts" and "conditions" in odd["missing_facts"], "an unrecognised word makes the list unknown"
    assert odd["facts_used"]["conditions_unrecognised"] == ["made_up_condition"] and any("not recognised" in n for n in odd["notes"])
    with pytest.raises(LKError):
        run()
    out = run(intervention="热量限制", bmi=25)
    assert "不给剂量" in out["caveats_zh"][0] and out["monitoring"][0]["what"] == "体重" and out["library_evidence"]["counts"] is not None


def test_the_everyday_name_for_intermittent_fasting_is_in_the_table():
    """"间歇断食" is how people say it; the rule carries 间歇性禁食 and 间歇禁食 but not this, and none of the
    three matching steps reach it (not equal to a listed name, not contained in one, not a prefix of one). It was
    the one everyday spelling of a listed intervention that fell through to not_in_table.

    Read against the real table on disk: the autouse fixture above would otherwise answer from FIXTURE."""
    table = json.loads((ROOT / "data" / "interventions.json").read_text(encoding="utf-8"))
    by_name = {name: advise.match_intervention(table, name) for name in
               ("间歇断食", "间歇性禁食", "间歇禁食", "轻断食", "限时进食", "16:8 进食")}
    for name, (item, _) in by_name.items():
        assert item is not None and item["id"] == "intermittent_fasting", (name, item, by_name[name][1])
    assert by_name["间歇断食"][0] is by_name["间歇性禁食"][0], "the everyday name and the listed one are one rule"
    # and nothing else was pulled in by the new alias
    for other in ("热量限制", "生酮", "雷帕霉素"):
        item, _ = advise.match_intervention(table, other)
        assert item is not None and item["id"] != "intermittent_fasting", other


def test_every_name_the_real_table_lists_reaches_its_own_rule():
    """The other direction of the test above, for the whole table: a name added under one rule must not take over a
    name another rule lists, and every listed name and id must reach its own rule through the matcher. The fix for
    间歇断食 checked this by hand; check_interventions reads every row of the table but not the alias lists."""
    table = json.loads((ROOT / "data" / "interventions.json").read_text(encoding="utf-8"))
    listed = [(item["id"], name) for item in table["interventions"]
              for name in [item["id"]] + list(item.get("names_en") or []) + list(item.get("names_zh") or [])]
    assert len(listed) > 200, "the real table was not read"
    for own, name in listed:
        item, others = advise.match_intervention(table, name)
        assert item is not None and item["id"] == own, (name, own, item and item["id"], others)


def test_command_line_and_mcp_entry(capsys):
    from tools.lk.cli import main
    assert main(["--library", str(ROOT), "advise", "热量限制", "--age", "52", "--fact", "bmi=17", "--no-conditions", "--no-medications", "--pregnant", "no"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["lean"] == "not_advised" and out["missing_facts"] == []
    from tools.lk import mcp
    tool = next(t for t in mcp.TOOLS if t["name"] == "advise_intervention")
    assert "stroke" in tool["inputSchema"]["properties"]["conditions"]["items"]["enum"]


# ---- the verified table, units, doses and the monitor level -----------------------------------------------------

V = {"verified": True, "verified_by": "quote_match", "verified_on": "2026-11-30"}
RAW = {"sources": {"who": {"title": "WHO ferritin", "year": 2020, "url": "https://example.org/who", "kind": "guideline",
                           "fetch": {"url": "https://example.org/who"}, "text_sha256": "x"},
                   "nodoi": {"title": "no locator", "year": 2020, "kind": "guideline"}},
       "interventions": [
    {"id": "plant_based", "names_en": ["vegan diet"], "names_zh": ["纯素饮食"], "kind": "lifestyle",
     "human_evidence": [{"claim_zh": "示例", "design": "RCT", "direction": "benefit", "source": "who", "quote": "q", **V}],
     "cautions": [
         {"id": "plant_based.iron", "level": "caution", "applies_when": [{"field": "ferritin", "op": "<", "value": 15, "unit": "ug/L"}],
          "reason_zh": "缺铁", "source": "who", "quote": "ferritin < 15", **V},
         {"id": "plant_based.anaemia_f", "level": "caution", "applies_when": [{"field": "sex", "op": "is", "value": "female"},
                                                                             {"field": "hemoglobin", "op": "<", "value": 120, "unit": "g/L"}],
          "reason_zh": "贫血", "source": "who", "quote": "q", **V},
         {"id": "plant_based.b12_preg", "level": "monitor", "applies_when": [{"field": "pregnant", "op": "is", "value": True}],
          "reason_zh": "妊娠需补 B12", "monitor": ["维生素 B12"], "source": "who", "quote": "q", **V},
         {"id": "plant_based.unverified", "level": "avoid", "applies_when": [{"field": "age", "op": "<", "value": 99}],
          "reason_zh": "未核验", "source": "who", "quote": "q", "verified": False},
         {"id": "plant_based.no_locator", "level": "avoid", "applies_when": [{"field": "age", "op": "<", "value": 99}],
          "reason_zh": "无出处", "source": "nodoi", "quote": "q", **V},
         {"id": "plant_based.ellipsis", "level": "avoid", "applies_when": [{"field": "age", "op": "<", "value": 99}],
          "reason_zh": "截断", "source": "who", "quote": "a ... b", **V},
         {"id": "plant_based.bad_term", "level": "avoid", "applies_when": [{"field": "condition", "op": "has", "value": "made_up"}],
          "reason_zh": "词表外", "source": "who", "quote": "q", **V},
         {"id": "plant_based.bad_unit", "level": "avoid", "applies_when": [{"field": "ferritin", "op": "<", "value": 15, "unit": "pmol/L"}],
          "reason_zh": "单位不符", "source": "who", "quote": "q", **V},
         {"id": "plant_based.bad_also", "level": "avoid", "applies_when": [{"field": "age", "op": "<", "value": 99}],
          "reason_zh": "附带出处未核验", "source": "who", "quote": "q", "also": [{"source": "who", "quote": "t"}], **V}],
     "monitoring": [{"what_zh": "维生素 B12", "source": "who", "quote": "q", **V}, {"what_zh": "未核验", "source": "who", "quote": "q"}]},
    {"id": "vitamin_d", "names_en": ["vitamin D"], "names_zh": ["维生素D"], "kind": "supplement", "iu_per_mg": 40000,
     "human_evidence": [],
     "cautions": [{"id": "vitamin_d.dose", "level": "caution", "applies_when": [{"field": "weekly_dose_mg", "op": ">", "value": 0.7, "unit": "mg/week"}],
                   "reason_zh": "超过可耐受上限", "source": "who", "quote": "q", **V}],
     "monitoring": []}]}


@pytest.fixture
def verified(monkeypatch):
    table = advise.verified_table(RAW)
    monkeypatch.setattr(advise, "load_table", lambda lib: table)
    return table


def test_only_verified_readable_rows_are_loaded(verified):
    cautions = verified["interventions"][0]["cautions"]
    assert [c["id"] for c in cautions] == ["plant_based.iron", "plant_based.anaemia_f", "plant_based.b12_preg"]
    why = {d["row"]: d["why"] for d in verified["not_loaded"]}
    assert set(why) >= {"plant_based.unverified", "plant_based.no_locator", "plant_based.ellipsis", "plant_based.bad_term",
                        "plant_based.bad_unit", "plant_based.bad_also"}
    assert "not verified" in why["plant_based.unverified"] and "neither DOI nor URL" in why["plant_based.no_locator"]
    assert cautions[0]["source"]["title"] == "WHO ferritin" and "fetch" not in cautions[0]["source"], "source ids are resolved"
    assert len(verified["interventions"][0]["monitoring"]) == 1
    out = run(intervention="vegan diet", age=30, sex="female", ferritin=40, hemoglobin=130, pregnant=False)
    assert out["table_rows_not_loaded"] == 7 and out["lean"] == "reasonable_to_consider"


def test_normal_ferritin_never_triggers_iron_deficiency(verified):
    base = dict(intervention="纯素饮食", age=30, sex="female", hemoglobin=130, pregnant=False)
    cases = [(120, "ng/mL", False), (120, "ug/L", False), (15, "ng/mL", False), (14.9, "µg/L", True), (12, "ng/mL", True),
             (269.6, "pmol/L", False), (22, "pmol/L", True)]  # 269.6 pmol/L is 120 µg/L; the rule is "< 15", so 15 is not below
    for value, unit, applies in cases:
        out = run(**base, ferritin={"value": value, "unit": unit})
        hit = any(c["id"] == "plant_based.iron" and c["applies"] is True for c in out["checks"])
        assert hit is applies, (value, unit, out["facts_used"].get("ferritin"))
        assert out["lean"] == ("clinician_first" if applies else "reasonable_to_consider")
    plain = run(**base, ferritin=120)
    assert plain["facts_used"]["ferritin"] == 120 and plain["lean"] == "reasonable_to_consider"
    unread = run(**base, ferritin={"value": 120, "unit": "mg/dL"})
    assert "ferritin" not in unread["facts_used"] and any("not converted" in n for n in unread["notes"])
    assert "ferritin" in unread["missing_facts"], "a value in a unit the table lacks is not used, so the fact stays unknown"
    lab = run(**{k: v for k, v in base.items() if k != "hemoglobin"}, measurements=[{"item": "Ferritin", "value": 8, "unit": "ng/mL"},
                                                                                  {"item": "Hemoglobin", "value": 11.5, "unit": "g/dL"}])
    assert lab["facts_used"]["ferritin"] == 8 and lab["facts_used"]["hemoglobin"] == 115
    assert {c["id"] for c in lab["checks"] if c["applies"] is True} == {"plant_based.iron", "plant_based.anaemia_f"}


def test_sex_specific_threshold(verified):
    base = dict(intervention="vegan diet", age=30, ferritin=60, pregnant=False)
    assert run(**base, sex="female", hemoglobin=115)["lean"] == "clinician_first"
    assert run(**base, sex="male", hemoglobin=115)["lean"] == "reasonable_to_consider", "the rule names women only"
    assert run(**base, sex="女", hemoglobin={"value": 12.5, "unit": "g/dL"})["lean"] == "reasonable_to_consider"
    unknown = run(**base, hemoglobin=115)
    assert "sex" in unknown["missing_facts"] and unknown["lean"] == "needs_facts"
    with pytest.raises(LKError):
        run(**base, sex="other")


def test_monitor_level_adds_monitoring_without_changing_the_lean(verified):
    out = run(intervention="vegan diet", age=30, sex="female", ferritin=60, hemoglobin=130, pregnant=True)
    assert out["lean"] == "reasonable_to_consider"
    assert any(c["id"] == "plant_based.b12_preg" and c["applies"] is True for c in out["checks"])
    assert any(m.get("because") == "plant_based.b12_preg" for m in out["monitoring"]) and any("监测" in c for c in out["caveats_zh"])


def test_doses_become_mg_per_week(verified):
    def weekly(**dose):
        return run(intervention="vitamin D", dose=dose)["facts_used"]["weekly_dose_mg"]
    assert weekly(value=4000, unit="IU", per="day") == 0.7
    assert weekly(value=100, unit="mcg", per="day") == 0.7
    assert weekly(value=50000, unit="IU", per="week") == 1.25
    assert weekly(value=50000, unit="IU", per="month") == pytest.approx(0.2875, abs=1e-3)
    assert weekly(value=1, unit="mg", every_days=14) == 0.5
    assert weekly(value=1, unit="mg", per="day", times=2) == 14
    assert run(intervention="vitamin D", dose={"value": 4000, "unit": "IU", "per": "day"})["lean"] == "insufficient_human_evidence", "0.7 is not > 0.7"
    high = run(intervention="vitamin D", dose={"value": 10000, "unit": "IU", "per": "day"})
    assert high["lean"] == "clinician_first" and any("IU" in n for n in high["notes"])
    assert run(intervention="vitamin D", weekly_dose_mg=0.5)["lean"] == "insufficient_human_evidence"
    no_dose = run(intervention="vitamin D")
    assert "weekly_dose_mg" not in no_dose["missing_facts"] and no_dose["lean"] != "needs_facts", \
        "an unstated dose does not hold the lean back when only dose rules depend on it"
    assert no_dose["dose_limits"] and all(d["applies"] == "if_dose_exceeds" for d in no_dose["dose_limits"])
    assert "剂量" in no_dose["lean_zh"], "the lean states its premise about the dose"
    for bad in ({"value": 5, "unit": "drops", "per": "day"}, {"value": 5, "unit": "mg"}, {"value": "x", "unit": "mg", "per": "day"},
                {"value": 5, "unit": "mg", "every_days": 0}):
        with pytest.raises(LKError):
            run(intervention="vitamin D", dose=bad)
    with pytest.raises(LKError):
        run(intervention="vegan diet", dose={"value": 5, "unit": "IU", "per": "day"})


def test_command_line_units_and_dose(verified, capsys):
    from tools.lk.cli import main
    assert main(["--library", str(ROOT), "advise", "纯素饮食", "--age", "30", "--sex", "female", "--fact", "ferritin=120 ng/mL",
                 "--fact", "hemoglobin=13.1 g/dL", "--pregnant", "no"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["facts_used"]["ferritin"] == 120 and out["facts_used"]["hemoglobin"] == 131 and out["lean"] == "reasonable_to_consider"
    assert main(["--library", str(ROOT), "advise", "vitamin D", "--dose-value", "10000", "--dose-unit", "IU", "--dose-per", "day"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["facts_used"]["weekly_dose_mg"] == 1.75 and out["lean"] == "clinician_first"


def test_checklist_defines_every_fact_the_engine_reads():
    text = (ROOT / "docs" / "intervention-checklist.md").read_text(encoding="utf-8")
    for term in list(advise.CONDITIONS) + list(advise.MEDICATIONS) + list(advise.NUMERIC) + list(advise.BOOLEAN):
        assert term in text, f"{term} is not defined in docs/intervention-checklist.md"


def test_benefit_in_a_patient_group_counts_only_for_that_group(monkeypatch):
    raw = copy_raw()
    raw["interventions"][0]["human_evidence"][0]["population_condition"] = ["type_2_diabetes"]
    table = advise.verified_table(raw)
    monkeypatch.setattr(advise, "load_table", lambda lib: table)
    base = dict(intervention="vegan diet", age=50, sex="male", ferritin=90, hemoglobin=150, pregnant=False, medications=[])
    assert run(**base, conditions=[])["lean"] == "insufficient_human_evidence"
    assert run(**base, conditions=["type_2_diabetes"])["lean"] == "reasonable_to_consider"


def copy_raw():
    return json.loads(json.dumps(RAW))


# ---- 2026-11-30 review: needs_facts, words, numbers that imply conditions, evidence gaps, grading -----------------

def test_needs_facts_whenever_an_avoid_or_caution_is_undecided(verified):
    base = dict(intervention="vegan diet", age=30, sex="female", ferritin=40, pregnant=False)
    assert run(**base)["lean"] == "needs_facts", "the anaemia rule needs haemoglobin"
    assert run(**base, hemoglobin=130)["lean"] == "reasonable_to_consider"
    assert run(**base, hemoglobin=110)["lean"] == "clinician_first"


def test_a_man_is_not_asked_about_pregnancy(verified):
    out = run(intervention="vegan diet", age=30, sex="male", ferritin=40, hemoglobin=150)
    assert out["facts_used"]["pregnant"] is False and "pregnant" not in out["missing_facts"]
    assert any("male" in n for n in out["notes"])


def test_words_are_mapped_or_reported():
    facts, notes = advise.facts_from({"conditions": ["stroke", "肝硬化", "脑梗", "iron deficiency anaemia", "gout"],
                                      "medications": ["华法林", "diltiazem", "diuretic"]})
    assert {"stroke_history", "liver_disease", "cirrhosis", "anaemia", "iron_deficiency"} <= set(facts["conditions"])
    assert "recent_stroke" in facts["conditions_possible"], "a stroke may be recent: rules about recent stroke stay unknown"
    assert {"anticoagulant", "cyp3a4_inhibitor", "calcium_channel_blocker", "antihypertensive", "diuretic"} <= set(facts["medications"])
    assert "loop_diuretic" in facts["medications_possible"]
    assert any("gout" in n for n in notes) and "conditions_unrecognised" not in facts, "gout is recognised and set aside"
    state = advise._condition_state
    assert state("recent_stroke", facts) == "unknown" and state("stroke_history", facts) is True and state("epilepsy", facts) is False
    med_only, _ = advise.facts_from({"medications": ["dpp4_inhibitor", "nitrate"]})
    assert state("type_2_diabetes", med_only) is True and state("coronary_heart_disease", med_only) is True
    assert state("epilepsy", med_only) == "unknown", "medicines say nothing about the other conditions"


def test_every_vocabulary_term_is_used_by_a_rule_or_mapped():
    raw = json.loads((ROOT / "data" / "interventions.json").read_text(encoding="utf-8"))
    used = set()
    for item in raw["interventions"]:
        for rule in item["cautions"]:
            used |= {c["value"] for c in rule["applies_when"] if c["field"] in ("condition", "medication")}
        for row in item["human_evidence"]:
            used |= set(row.get("population_condition") or [])
            used |= {c["value"] for c in row.get("population_when") or [] if c["field"] in ("condition", "medication")}
    used |= {t["condition"] for t in raw.get("thresholds") or [] if t.get("condition")}

    def reaches(term, seen=()):
        if term in used:
            return True
        spec = advise.TERMS.get(term) or {}
        targets = [t for k in ("is", "may_be", "is_condition", "may_be_condition") for t in spec.get(k, ())]
        return any(t not in seen and reaches(t, seen + (term,)) for t in targets)
    dead = [t for t in advise.CONDITIONS + advise.MEDICATIONS if not reaches(t)]
    assert dead == [], f"vocabulary terms no rule uses and no mapping reaches: {dead}"
    for key, vocab in (("conditions", advise.CONDITIONS), ("medications", advise.MEDICATIONS)):
        for term, targets in advise.SYNONYMS[key].items():
            assert set(targets) <= set(vocab), (term, targets)


def test_conditions_follow_from_numbers_by_sourced_thresholds():
    table = advise.verified_table(json.loads((ROOT / "data" / "interventions.json").read_text(encoding="utf-8")))
    assert {t.get("condition") for t in table["thresholds"]} >= {"child_or_adolescent", "underweight", "anaemia", "iron_deficiency",
                                                              "hypercalcaemia", "overweight_or_obesity"}
    assert all(t["quote"] and (t["source"].get("doi") or t["source"].get("url")) for t in table["thresholds"])

    def derived(**facts):
        return {d["condition"]: d["present"] for d in advise.derive(table, facts)}
    assert derived(age=15)["child_or_adolescent"] is True and derived(age=18)["child_or_adolescent"] is False
    assert derived(calcium=2.7) == {"hypercalcaemia": True} and derived(calcium=2.6) == {}
    assert derived(bmi=17.9, age=40)["underweight"] is True and "underweight" not in derived(bmi=17.9, age=15)
    assert derived(sex="male", age=40, hemoglobin=125)["anaemia"] is True and "anaemia" not in derived(sex="female", age=40, hemoglobin=125, pregnant=False)
    assert derived(ferritin=8, age=40)["iron_deficiency"] is True


def test_lab_names_from_reports():
    rows = [{"item": "Fasting glucose", "value": 99, "unit": "mg/dL"}, {"item": "空腹血糖", "value": 7.1, "unit": "mmol/L"},
            {"item": "PSA", "value": 5.6, "unit": "ng/mL"}, {"item": "eGFR", "value": 52, "unit": "mL/min/1.73m2"},
            {"item": "25-羟维生素D", "value": 30, "unit": "ng/mL"}, {"item": "血红蛋白", "value": 102, "unit": "g/L"},
            {"item": "血糖", "value": 9.9, "unit": "mmol/L"}]
    facts, _ = advise.facts_from({"measurements": rows})
    assert abs(facts["fasting_glucose"] - 5.495) < 0.01 and facts["psa"] == 5.6 and facts["egfr"] == 52
    assert abs(facts["vitamin_d_25oh"] - 74.88) < 0.01 and facts["hemoglobin"] == 102
    assert facts["fasting_glucose"] != 9.9, "a glucose that does not say fasting is not used as fasting glucose"
