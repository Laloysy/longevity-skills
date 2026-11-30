"""The shipped rules table: every row loads, and a few clinical anchors and boundaries hold."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.lk import advise  # noqa: E402
from tools.lk.library import Library  # noqa: E402

LIB = Library(ROOT)
RAW = json.loads((ROOT / "data" / "interventions.json").read_text(encoding="utf-8"))
HEALTHY = dict(age=45, sex="male", bmi=24, egfr=95, hemoglobin=148, ferritin=120, transferrin_saturation=30, pregnant=False,
               breastfeeding=False, conditions=[], medications=[])


def run(**payload):
    return advise.advise(LIB, payload)


def applying(out, level=None):
    return {c["id"] for c in out["checks"] if c["applies"] is True and (level is None or c["level"] == level)}


def gaps(out):
    return {g["id"] for g in out["evidence_gaps"]}


def test_every_row_is_verified_and_loads():
    table = advise.load_table(LIB)
    assert table["not_loaded"] == [], table["not_loaded"][:3]
    assert len(table["interventions"]) >= 20
    for item in table["interventions"]:
        assert item["cautions"] and item["human_evidence"], item["id"]
        for c in item["cautions"]:
            assert c["verified_by"] in ("quote_match", "person") and c["quote"] and (c["source"].get("doi") or c["source"].get("url"))


def test_normal_ferritin_and_haemoglobin_trigger_nothing():
    for name in ("热量限制", "纯素饮食", "间歇性禁食"):
        out = run(intervention=name, **HEALTHY)
        assert not any("ferritin" in str(c["when"]) or "hemoglobin" in str(c["when"]) for c in out["checks"] if c["applies"] is True), name
    low = run(intervention="热量限制", **{**HEALTHY, "ferritin": {"value": 9, "unit": "ng/mL"}})
    assert "caloric_restriction.low_ferritin" in gaps(low), "CALERIE only excluded low iron: an evidence gap, not a caution"
    edge = run(intervention="热量限制", **{**HEALTHY, "ferritin": 15})
    assert "caloric_restriction.low_ferritin" not in gaps(edge), "the WHO cut-off is ferritin < 15 µg/L"


def test_kidney_function_and_metformin():
    assert run(intervention="二甲双胍", **{**HEALTHY, "egfr": 29.9})["lean"] == "not_advised"
    assert "metformin.egfr_30_45_initiation" in applying(run(intervention="metformin", **{**HEALTHY, "egfr": 30}))
    assert applying(run(intervention="metformin", **{**HEALTHY, "egfr": 45}), "avoid") == set()
    creat = run(intervention="metformin", **{**HEALTHY, "egfr": None, "measurements": [{"item": "eGFR", "value": 25, "unit": "mL/min/1.73m2"}]})
    assert creat["facts_used"]["egfr"] == 25 and creat["lean"] == "not_advised"


def test_doses_against_the_studied_range():
    base = {**HEALTHY, "age": 60}
    assert "rapamycin.dose_above_studied" not in gaps(run(intervention="雷帕霉素", **base, dose={"value": 5, "unit": "mg", "per": "week"}))
    assert "rapamycin.dose_above_studied" in gaps(run(intervention="雷帕霉素", **base, dose={"value": 2, "unit": "mg", "per": "day"}))
    high = run(intervention="维生素D", **base, dose={"value": 10000, "unit": "IU", "per": "day"})
    assert high["facts_used"]["weekly_dose_mg"] == 1.75 and high["lean"] == "clinician_first"


def test_absolute_contraindications_and_prescription_drugs():
    assert run(intervention="生酮饮食", **{**HEALTHY, "conditions": ["fat_metabolism_disorder"]})["lean"] == "not_advised"
    assert run(intervention="hiit", **{**HEALTHY, "conditions": ["unstable_angina"]})["lean"] == "not_advised"
    assert run(intervention="维生素D", **{**HEALTHY, "conditions": ["hypercalcaemia"]})["lean"] == "not_advised"
    assert run(intervention="acarbose", **{**HEALTHY, "conditions": ["liver_disease", "cirrhosis"]})["lean"] == "not_advised"
    assert run(intervention="testosterone", **{**HEALTHY, "conditions": ["prostate_cancer"]})["lean"] == "not_advised"
    assert run(intervention="雷帕霉素", **{**HEALTHY, "age": 60})["lean"] == "clinician_first"


def test_population_specific_benefit_is_not_generalised():
    healthy = run(intervention="桑拿", **HEALTHY)
    assert healthy["lean"] in ("insufficient_human_evidence", "reasonable_to_consider")
    keto = run(intervention="生酮饮食", **HEALTHY)
    assert keto["lean"] == "insufficient_human_evidence", "the benefit rows are in type 2 diabetes only"


HEALTHY_FULL = {**HEALTHY, "systolic_bp": 118, "diastolic_bp": 76, "calcium": 2.35, "vitamin_d_25oh": 70, "smoker": False,
                "platelets": 250, "alt": 20, "hba1c": 5.3, "ldl": 2.6, "hematocrit": 44, "psa": 0.8, "fasting_glucose": 4.9}


def test_trial_exclusions_are_evidence_gaps_not_cautions():
    table = advise.load_table(LIB)
    rows = [r for item in table["interventions"] for r in item["cautions"]]
    gap_rows = [r for r in rows if r["level"] == "not_studied"]
    assert len(gap_rows) >= 100
    assert all(r.get("change_zh") for r in gap_rows if r["id"] != "testosterone.opioid_not_studied"), "every change records why"
    old = run(intervention="热量限制", **{**HEALTHY_FULL, "age": 60})
    assert "caloric_restriction.age_over_50" in gaps(old) and old["lean"] == "insufficient_human_evidence", \
        "a gap is not a caution, but CALERIE's benefit is not claimed for a person it left out"
    young = run(intervention="热量限制", **{**HEALTHY_FULL, "age": 40, "bmi": 24})
    assert young["evidence_gaps"] == [] and young["lean"] == "reasonable_to_consider"
    assert any("证据未覆盖" in c for c in old["caveats_zh"])


def test_label_wording_sets_the_level():
    base = {**HEALTHY, "age": 60}
    strong = run(intervention="雷帕霉素", **{**base, "medications": ["clarithromycin"]})
    moderate = run(intervention="雷帕霉素", **{**base, "medications": ["diltiazem"]})
    assert "rapamycin.cyp3a4_inhibitor" in applying(strong, "avoid") and strong["lean"] == "not_advised"
    assert applying(moderate, "avoid") == set() and "rapamycin.moderate_cyp3a4_inhibitor" in applying(moderate, "caution")
    assert run(intervention="D+Q", **{**base, "medications": ["omeprazole"]})["lean"] == "not_advised"
    assert run(intervention="D+Q", **{**base, "medications": ["ketoconazole"]})["lean"] == "not_advised"


def test_conditions_are_no_wider_than_the_quote():
    full = {**HEALTHY_FULL, "months_since_cardiac_event": 60}
    old_stroke = run(intervention="hiit", **{**full, "conditions": ["stroke_history"]})
    assert "hiit.stroke_history" not in applying(old_stroke) and old_stroke["lean"] == "needs_facts", "recent or not is asked"
    recent = run(intervention="hiit", **{**full, "conditions": ["recent_stroke"]})
    assert "hiit.stroke_history" in applying(recent)
    assert "sglt2_inhibitor.diuretic" not in applying(run(intervention="sglt2", **{**full, "medications": ["thiazide"]}))
    assert "sglt2_inhibitor.diuretic" in applying(run(intervention="sglt2", **{**full, "medications": ["furosemide"]}))
    same = [(i["id"], r["level"]) for i in advise.load_table(LIB)["interventions"] for r in i["cautions"]
            if r["quote"].startswith("1.2.15 Advise people that intentional weight loss during pregnancy")]
    assert {lvl for _, lvl in same} == {"avoid"} and len(same) >= 2, "the same NICE sentence has the same level everywhere"


def test_cohort_meta_analysis_is_not_trial_evidence_and_calerie_counts():
    healthy = {**HEALTHY_FULL, "months_since_cardiac_event": None}
    rt = run(intervention="抗阻训练", **{k: v for k, v in healthy.items() if v is not None})
    benefit = [e for e in rt["human_evidence"] if e["direction"] == "benefit" and e["design"].lower() in advise.RANDOMISED]
    assert benefit and all(e["source_id"] != "momma2022_mse" for e in benefit)
    assert rt["lean"] == "reasonable_to_consider"
    cr = run(intervention="热量限制", **{**HEALTHY_FULL, "age": 40, "bmi": 24})
    assert cr["lean"] == "reasonable_to_consider", (cr["lean"], [c["id"] for c in cr["checks"] if c["applies"] is not True])


def test_common_names_and_groups():
    assert run(intervention="keto", **HEALTHY)["intervention"]["id"] == "ketogenic_low_carb"
    assert run(intervention="low carb", **HEALTHY)["intervention"]["id"] == "ketogenic_low_carb"
    nad = run(intervention="NAD+", **HEALTHY)
    assert nad["status"] == "ambiguous" and set(nad["candidates"]) == {"nicotinamide_riboside", "nmn"}
    assert run(intervention="senolytic")["status"] == "ambiguous"


def test_vitamin_d_in_pregnancy_uses_the_upper_level():
    preg = {**HEALTHY_FULL, "sex": "female", "pregnant": True}
    low = run(intervention="维生素D", **preg, dose={"value": 1000, "unit": "IU", "per": "day"})
    assert "vitamin_d.pregnancy_above_label" in gaps(low) and applying(low, "caution") == set()
    high = run(intervention="维生素D", **preg, dose={"value": 5000, "unit": "IU", "per": "day"})
    assert "vitamin_d.dose_above_ul" in applying(high, "caution")


def test_adversarial_review_findings():
    """Each case came from an adversarial review: a fact that is not known must never read as absent."""
    woman = {**HEALTHY_FULL, "sex": "female", "pregnant": False, "breastfeeding": False}
    cancer = run(intervention="resveratrol", **{**woman, "conditions": ["癌症"]})
    assert {c["id"] for c in cancer["checks"] if c["applies"] == "unknown"} >= {"resveratrol.breast_cancer", "resveratrol.hormone_sensitive"}
    prostate = run(intervention="testosterone", **{**HEALTHY_FULL, "age": 60, "conditions": ["前列腺癌"]})
    assert "testosterone.active_cancer_hypercalcaemia" in {c["id"] for c in prostate["checks"] if c["applies"] == "unknown"}
    unsure = run(intervention="intermittent fasting", **{**woman, "pregnant": "不确定", "age": 40, "bmi": 23})
    assert "pregnant" in unsure["missing_facts"] and unsure["lean"] != "reasonable_to_consider"
    generic = run(intervention="rapamycin", **{**HEALTHY, "age": 60, "medications": ["CYP3A4 inhibitor"]})
    assert "rapamycin.cyp3a4_inhibitor" in {c["id"] for c in generic["checks"] if c["applies"] == "unknown"}
    diuretic = run(intervention="sauna", **{**HEALTHY_FULL, "medications": ["利尿剂"]})
    assert "sauna.antihypertensive" in {c["id"] for c in diuretic["checks"] if c["applies"] == "unknown"}
    blank = run(intervention="热量限制", **{**HEALTHY_FULL, "conditions": [""]})
    assert "conditions" in blank["missing_facts"] or blank["lean"] != "reasonable_to_consider"
    comma, _ = advise.facts_from({"measurements": [{"item": "ferritin", "value": "1,200", "unit": "ng/mL"}]})
    assert "ferritin" not in comma
    assert run(intervention="heparin")["status"] == "not_in_table" and run(intervention="抗雌激素治疗")["status"] == "not_in_table"
    low_unit, notes = advise.facts_from({"hemoglobin": 13})
    assert "hemoglobin" not in low_unit and any("outside" in n for n in notes)


# ---- 2026-11-30 second round (G4) ------------------------------------------------------------------------------

def test_unknown_coverage_is_never_more_lenient_than_known():
    base = dict(intervention="热量限制", sex="male", age=35, bmi=24, conditions=[], medications=[], hemoglobin=150,
                ferritin=100, systolic_bp=120, diastolic_bp=75)
    assert run(**base)["lean"] == "reasonable_to_consider"
    known_gap = run(**{**base, "bmi": 21})
    assert known_gap["lean"] == "insufficient_human_evidence" and "未覆盖" in known_gap["lean_zh"]
    unknown = run(**{k: v for k, v in base.items() if k != "bmi"})
    assert unknown["lean"] == "needs_facts" and "bmi" in unknown["missing_facts"], "unknown BMI is asked for, not assumed covered"


def test_a_trial_in_the_meta_analysis_limits_it():
    # 2026-11-30 third round: the ADF trial is one of the network meta-analysis's included trials, so its exclusion names
    # the meta-analysis (limits), and the review's chronic-disease caution now applies on its own
    out = run(intervention="intermittent fasting", sex="male", age=50, bmi=26, conditions=["coronary_heart_disease"],
              medications=[], systolic_bp=120, diastolic_bp=75, egfr=90, months_since_cardiac_event=60)
    assert "intermittent_fasting.coronary_heart_disease" in gaps(out)
    assert [g for g in out["evidence_gaps"] if g["id"] == "intermittent_fasting.coronary_heart_disease"][0]["limits"] == [
        "intermittent_fasting.e1"]
    assert out["lean"] == "clinician_first" and "intermittent_fasting.coronary_heart_disease_risk" in applying(out, "caution")
    child = run(intervention="intermittent fasting", age=15, bmi=20, conditions=[], medications=[])
    assert "intermittent_fasting.child_nice" in applying(child, "caution")


def test_benefit_population_and_product():
    rt = dict(intervention="creatine", sex="male", age=60, conditions=["regular_resistance_training"], medications=[])
    assert run(**rt)["lean"] == "reasonable_to_consider"
    assert run(**{**rt, "conditions": []})["lean"] == "insufficient_human_evidence", "benefit shown only with resistance training"
    fish = run(intervention="fish oil", sex="male", age=60, conditions=["coronary_heart_disease"], medications=[])
    reduce_it = [b for b in fish["benefit_coverage"] if b["id"] == "omega_3.e2"][0]
    assert reduce_it["covers_person"] == "not_covered" and "product" in reduce_it["why"]


def test_second_round_row_corrections():
    statin = run(intervention="vitamin D", sex="male", age=50, conditions=[], medications=["rosuvastatin"])
    assert "vitamin_d.statin" not in applying(statin)
    atorva = run(intervention="vitamin D", sex="male", age=50, conditions=[], medications=["阿托伐他汀"])
    assert "vitamin_d.statin" in applying(atorva, "monitor") and atorva["lean"] != "clinician_first"
    fatty = run(intervention="metformin", sex="male", age=50, conditions=["脂肪肝"], medications=[], egfr=90)
    assert "metformin.liver_disease" not in applying(fatty), "fatty liver is not hepatic impairment"
    assert "metformin.liver_disease" in applying(run(intervention="metformin", conditions=["肝硬化"], medications=[], egfr=90), "avoid")
    warfarin = run(intervention="fish oil", sex="male", age=50, conditions=[], medications=["warfarin"])
    assert "omega_3.anticoagulant" in applying(warfarin, "monitor")
    frail = run(intervention="热量限制", sex="female", age=50, bmi=24, conditions=["frailty"], medications=[])
    assert "caloric_restriction.frailty_espen" in applying(frail, "caution")
    old = run(intervention="热量限制", sex="female", age=72, bmi=24, conditions=[], medications=[])
    assert "caloric_restriction.older_not_obese_espen" in applying(old, "avoid")
    assert "pregnant" not in old["missing_facts"] and old["facts_used"]["pregnant"] is False
    su = run(intervention="热量限制", sex="male", age=40, bmi=25, conditions=["type_2_diabetes"], medications=["格列美脲"])
    assert "caloric_restriction.sulfonylurea_medicine_review" in applying(su, "caution") and su["lean"] == "clinician_first"


def test_second_round_thresholds_and_classifications():
    table = advise.load_table(LIB)
    derived = lambda **f: {d["condition"]: d["present"] for d in advise.derive(table, f)}  # noqa: E731
    assert derived(ferritin=13, age=12)["iron_deficiency"] is True
    assert "iron_deficiency" not in derived(ferritin=13, age=3) and derived(ferritin=11, age=3)["iron_deficiency"] is True
    assert derived(months_since_cardiac_event=2)["recent_cardiac_event"] is True
    assert derived(months_since_cardiac_event=12)["recent_cardiac_event"] is False
    facts, notes = advise.facts_from({"calcium": 2.5, "albumin": 25}, None, table)
    assert facts["calcium"] == 2.8 and facts["calcium_total"] == 2.5 and derived(**facts)["hypercalcaemia"] is True
    facts, notes = advise.facts_from({"calcium": 2.5}, None, table)
    assert any("not corrected" in n for n in notes)
    facts, _ = advise.facts_from({"bmi": 25.5, "age": 40}, None, table)
    assert {c["class_zh"] for c in facts["classifications"]} == {"超重（未达肥胖）", "超重"}
    facts, _ = advise.facts_from({"bmi": 24.5, "age": 40}, None, table)
    assert [c["scheme_zh"][:2] for c in facts["classifications"]] == ["中国"], "24.5 is overweight only by the Chinese standard"


def test_names_units_sex_and_doses():
    assert run(intervention="运动")["status"] == "ambiguous" and run(intervention="禁食")["status"] == "ambiguous"
    assert run(intervention="低碳水")["intervention"]["id"] == "ketogenic_low_carb"
    assert run(intervention="creatine", sex="男士")["facts_used"]["sex"] == "male"
    f, _ = advise.facts_from({"measurements": [{"item": "HbA1c", "value": 48, "unit": "mmol/mol"},
                                               {"item": "PLT", "value": 250, "unit": "×10^9/L"}],
                              "weight_kg": {"value": 150, "unit": "lbs"}})
    assert abs(f["hba1c"] - 6.54) < 0.01 and f["platelets"] == 250 and abs(f["weight_kg"] - 68.04) < 0.01
    for bad in ({"value": 6, "unit": "mg", "per": "week", "times": 0}, {"value": -6, "unit": "mg", "per": "week"},
                {"value": 6, "unit": "mg", "every_days": 0}):
        with __import__("pytest").raises(advise.LKError):
            run(intervention="rapamycin", dose=bad)
    f, notes = advise.facts_from({"medications": ["口服避孕药", "睾酮"]})
    assert f["medications"] == [] and "medications_unrecognised" not in f and len(notes) == 2


def test_every_not_studied_row_names_what_it_limits():
    for item in RAW["interventions"]:
        ids = {h["id"] for h in item["human_evidence"]}
        for c in item["cautions"]:
            if c["level"] == "not_studied":
                assert isinstance(c.get("limits"), list) and all(x == "*" or x in ids for x in c["limits"]), c["id"]
