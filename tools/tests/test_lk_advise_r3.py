"""Third-round fixes of intervention advice (V1-FIXLIST-R3, group H2). Each test names the item it guards; the inputs are
the ones of the review scripts (/private/tmp/rr3/g4, /private/tmp/rl3)."""

import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.lk import advise, mcp  # noqa: E402
from tools.lk.library import Library, LKError  # noqa: E402

LIB = Library(ROOT)
RAW = json.loads((ROOT / "data" / "interventions.json").read_text(encoding="utf-8"))
TABLE = advise.load_table(LIB)
# the review's "normal" person (rl3/ns_sweep.py BASE): every number in range, no conditions, no medicines
BASE = dict(age=45, sex="male", bmi=25, egfr=95, hba1c=5.2, fasting_glucose=5.0, ldl=2.6, systolic_bp=118, diastolic_bp=74,
            alt=20, platelets=250, vitamin_d_25oh=60, calcium=2.35, ferritin=120, transferrin_saturation=30, hemoglobin=145,
            hematocrit=43, psa=0.8, ejection_fraction=60, serum_creatinine=0.9, weight_kg=78, albumin=44,
            unintentional_weight_loss_pct=0, pregnant="no", breastfeeding="no", smoker="no", conditions=[], medications=[])


def run(**payload):
    return advise.advise(LIB, payload)


def applying(out, level=None):
    return {c["id"] for c in out["checks"] if c["applies"] is True and (level is None or c["level"] == level)}


def cover(out, rid):
    return [b for b in out["benefit_coverage"] if b["id"] == rid][0]["covers_person"]


def item(iid):
    return [i for i in TABLE["interventions"] if i["id"] == iid][0]


def _set(p, w):
    """Make one condition of a rule true (rl3/ns_sweep.py setfield)."""
    f, op, v = w["field"], w["op"], w.get("value")
    if f == "condition":
        p["conditions"] = p["conditions"] + [v]
    elif f == "medication":
        p["medications"] = p["medications"] + [v]
    elif op == "is":
        p[f] = v if f == "sex" else ("yes" if v in (True, "yes") else "no")
    else:
        p[f] = v + {"<": -1, "<=": 0, ">": 1, ">=": 0}[op] * max(1, abs(v) * 0.05)


# ---- E3-P0-4 / L3-P0-1: an evidence gap that applies never leaves "reasonable_to_consider" -------------------------

def test_no_applying_gap_gives_reasonable_unless_a_benefit_row_represents_it():
    """Whole-table sweep: for every not_studied row, a person for whom it holds never gets reasonable_to_consider,
    unless a benefit row states (represents) that its trials included such people."""
    checked = 0
    for it in TABLE["interventions"]:
        for row in it["cautions"]:
            if row["level"] != "not_studied" or any(w["field"] in ("other", "weekly_dose_mg") for w in row["applies_when"]):
                continue
            p = copy.deepcopy(BASE)
            p["intervention"] = it["id"]
            for w in row["applies_when"]:
                _set(p, w)
            out = run(**p)
            if row["id"] not in {g["id"] for g in out["evidence_gaps"]}:
                continue  # the sweep's value did not make it hold (e.g. a sex the row is not about)
            checked += 1
            represented = [h for h in it["human_evidence"] if row["id"] in (h.get("represents") or [])]
            if not represented:
                assert out["lean"] != "reasonable_to_consider", (it["id"], row["id"], row.get("limits"))
    assert checked >= 100


def test_limits_empty_rows_no_longer_relax_intermittent_fasting():
    # the nine rows of rl3/ns_sweep.py that gave "reasonable_to_consider"
    for cond in ("planning_pregnancy", "recent_cardiac_event", "coronary_heart_disease", "liver_disease", "active_cancer"):
        p = {**copy.deepcopy(BASE), "intervention": "intermittent_fasting", "conditions": [cond]}
        assert run(**p)["lean"] != "reasonable_to_consider", cond
    for med in ("antidepressant", "glucocorticoid"):
        p = {**copy.deepcopy(BASE), "intervention": "intermittent_fasting", "medications": [med]}
        assert run(**p)["lean"] != "reasonable_to_consider", med
    assert run(**{**BASE, "intervention": "intermittent_fasting", "egfr": 24})["lean"] != "reasonable_to_consider"
    assert run(**{**BASE, "intervention": "intermittent_fasting", "months_since_cardiac_event": 2})["lean"] != "reasonable_to_consider"
    assert run(**{**BASE, "intervention": "intermittent_fasting"})["lean"] == "reasonable_to_consider", "a healthy adult still is"


@pytest.mark.parametrize("extra", [
    {"egfr": 20}, {"conditions": ["CKD 4期"]}, {"conditions": ["on_dialysis"]}, {"conditions": ["active_cancer"]},
    {"months_since_cardiac_event": 2}, {"conditions": ["decompensated_heart_failure"]},
    {"sex": "female", "pregnant": "yes"}, {"sex": "female", "conditions": ["planning_pregnancy"]}, {"conditions": ["cirrhosis"]}])
def test_if_meta_analysis_lists_who_it_did_not_represent(extra):
    p = {**copy.deepcopy(BASE), "intervention": "intermittent_fasting", **extra}
    out = run(**p)
    assert cover(out, "intermittent_fasting.e1") == "not_covered"
    assert out["lean"] != "reasonable_to_consider"


def test_if_not_represented_unknown_is_asked_not_assumed():
    p = {k: v for k, v in BASE.items() if k != "conditions"}
    out = run(**{**p, "intervention": "intermittent_fasting"})
    assert out["lean"] == "needs_facts"


def test_trials_inside_the_meta_analysis_name_it():
    raw = [i for i in RAW["interventions"] if i["id"] == "intermittent_fasting"][0]
    rows = [r for r in raw["cautions"] if r["level"] == "not_studied"
            and r["source"] in ("adf_trepanowski_nct", "liu_tre_nct", "treat_nct")]
    assert len(rows) >= 8
    for row in rows:
        assert row["limits"] == ["intermittent_fasting.e1"], row["id"]
        # the meta-analysis's reference list and the trial record's result publication, both quoted
        assert {"if_nma_bmj2025", row["source"]} <= {a["source"] for a in row["also"]}, row["id"]


@pytest.mark.parametrize("cond,rule", [
    ("chronic_kidney_disease", "intermittent_fasting.ckd"), ("on_dialysis", "intermittent_fasting.ckd"),
    ("coronary_heart_disease", "intermittent_fasting.coronary_heart_disease_risk"),
    ("heart_failure", "intermittent_fasting.heart_failure"), ("atrial fibrillation", "intermittent_fasting.atrial_fibrillation"),
    ("stroke", "intermittent_fasting.stroke_history_risk"), ("active_cancer", "intermittent_fasting.active_cancer_risk"),
    ("copd", "intermittent_fasting.chronic_lung_disease"), ("venous_thromboembolism", "intermittent_fasting.vte"),
    ("hypoglycaemia_history", "intermittent_fasting.hypoglycaemia_history")])
def test_fasting_risks_stand_alone_without_diabetes(cond, rule):
    out = run(**{**BASE, "intervention": "intermittent_fasting", "conditions": [cond]})
    assert rule in applying(out, "caution") and out["lean"] in ("clinician_first", "not_advised")


def test_ckd_stage_words_and_numbers_read_the_same():
    # rr3/g4/ckd.py and cli.py inputs
    for word in ("chronic kidney disease stage 4", "慢性肾病4期", "CKD 4期", "CKD G4", "stage 4 CKD", "慢性肾脏病 5 期"):
        assert advise.read_terms("conditions", [word])["present"] >= {"chronic_kidney_disease", "ckd_stage_4_5"}, word
    assert "on_dialysis" in advise.read_terms("conditions", ["CKD 5D"])["present"]
    stage3 = advise.read_terms("conditions", ["CKD 3a期"])
    assert "ckd_stage_1_3" in stage3["present"] and "ckd_stage_4_5" not in stage3["possible"]
    assert "ckd_stage_4_5" in advise.read_terms("conditions", ["ckd"])["possible"], "unstaged CKD leaves the stage unknown"
    by_number = run(**{**BASE, "intervention": "intermittent fasting", "egfr": 20})
    by_word = run(**{**BASE, "intervention": "intermittent fasting", "egfr": None, "conditions": ["慢性肾病4期"]})
    for out in (by_number, by_word):
        assert "intermittent_fasting.ckd_stage_4_5" in applying(out, "caution"), "an eGFR below 30 alone is enough"
        assert "intermittent_fasting.egfr_below_30" in {g["id"] for g in out["evidence_gaps"]}
        assert cover(out, "intermittent_fasting.e1") == "not_covered"


# ---- E3-P0-5: ESPEN and the IF review's "advanced age" carried to IF and keto with the same level -------------------

def test_espen_rows_have_one_level_per_quote():
    levels = {}
    for it in RAW["interventions"]:
        for row in it["cautions"]:
            if row["source"] in ("espen2022_geriatrics_practical",) or row["id"].endswith(("older_muscle_loss", ".sarcopenia")):
                levels.setdefault((row["source"], row["quote"], tuple(w["field"] for w in row["applies_when"])), set()).add(row["level"])
    assert levels and all(len(v) == 1 for v in levels.values()), levels
    for iid in ("caloric_restriction", "intermittent_fasting", "ketogenic_low_carb"):
        ids = {r["id"]: r["level"] for r in item(iid)["cautions"]}
        assert ids[f"{iid}.older_not_obese_espen"] == "avoid" and ids[f"{iid}.older_obese_espen"] == "caution"
        assert ids[f"{iid}.older_muscle_loss"] == "caution" and ids[f"{iid}.sarcopenia"] == "caution"
        out = run(**{**BASE, "intervention": iid, "age": 72, "bmi": 24})
        assert out["lean"] == "not_advised" and f"{iid}.older_not_obese_espen" in applying(out, "avoid")
        out = run(**{**BASE, "intervention": iid, "age": 40, "conditions": ["sarcopenia"]})
        assert f"{iid}.sarcopenia" in applying(out, "caution")


def test_if_review_advanced_age_is_encoded():
    row = [r for r in item("intermittent_fasting")["cautions"] if r["id"] == "intermittent_fasting.advanced_age"][0]
    assert "adults of advanced age" in row["quote"] and "dissuaded" in row["quote"] and row["level"] == "caution"
    out = run(**{**BASE, "intervention": "intermittent_fasting", "age": 70, "bmi": 32})
    assert "intermittent_fasting.advanced_age" in applying(out, "caution")


# ---- E3-P1-1: SGLT2 inhibitor with caloric restriction or intermittent fasting -------------------------------------

@pytest.mark.parametrize("iid", ["caloric_restriction", "intermittent_fasting"])
def test_sglt2_with_restricted_intake_is_a_caution(iid):
    out = run(**{**BASE, "intervention": iid, "age": 35, "bmi": 24, "medications": ["dapagliflozin"],
                 "conditions": ["type_2_diabetes"]})
    assert f"{iid}.sglt2_inhibitor" in applying(out, "caution")
    assert "reduced caloric intake" in [c for c in out["checks"] if c["id"] == f"{iid}.sglt2_inhibitor"][0]["quote"]


# ---- L3-P1-2: other relaxations ---------------------------------------------------------------------------------------

def test_caloric_restriction_infection_hypoglycaemia_and_recent_cardiac_event():
    cr = {**BASE, "intervention": "caloric_restriction", "age": 40, "bmi": 26}
    assert "caloric_restriction.infection_fever" in applying(run(**{**cr, "conditions": ["active_infection", "fever"]}), "caution")
    assert "caloric_restriction.hypoglycaemia_history" in applying(run(**{**cr, "conditions": ["hypoglycaemia_history"]}), "caution")
    recent = run(**{**cr, "months_since_cardiac_event": 1})
    assert "caloric_restriction.recent_cardiac_event" in applying(recent, "caution") and recent["lean"] == "clinician_first"
    assert "caloric_restriction.recent_cardiac_event" not in applying(run(**{**cr, "months_since_cardiac_event": 12}))


def test_omega3_e4_states_product_and_dose_and_excludes_bleeding_disorders():
    e4 = [h for h in item("omega_3")["human_evidence"] if h["id"] == "omega_3.e4"][0]
    assert e4["product_note_zh"] and e4["dose_studied"]["min_mg_week"] == 3500
    fish = {**BASE, "intervention": "fish oil"}
    assert run(**fish)["lean"] == "reasonable_to_consider"
    bleed = run(**{**fish, "conditions": ["bleeding_disorder"]})
    assert bleed["lean"] != "reasonable_to_consider" and cover(bleed, "omega_3.e4") == "not_covered"
    low = run(**{**fish, "dose": {"value": 200, "unit": "mg", "per": "day"}})
    assert cover(low, "omega_3.e4") == "not_covered", "0.2 g/day is below the doses the review covered"


# ---- E3-P1-2: malformed input never crashes --------------------------------------------------------------------------

@pytest.mark.parametrize("bad", [
    {"intervention": "creatine", "measurements": "abc"}, {"intervention": "creatine", "measurements": [1, 2]},
    {"intervention": "creatine", "panel_text": 123}, {"intervention": "creatine", "measurements": [{"item": None, "value": None}]},
    {"intervention": "creatine", "conditions": [["ckd"]]}, {"intervention": "creatine", "sex": ["male"]},
    {"intervention": ["creatine"]}, {"intervention": "x" * 100000}, {"intervention": "creatine", "panel_text": "x" * 2_000_000},
    {"intervention": "creatine", "dose": {"value": 1e308, "unit": "g", "per": "day"}},
    {"intervention": "creatine", "dose": {"value": 5, "unit": "g", "every_days": 1e-300}}])
def test_malformed_input_is_bad_input(bad):
    with pytest.raises(LKError) as err:
        run(**bad)
    assert err.value.code == "bad_input"


def test_malformed_input_through_the_cli():
    exe = str(ROOT / "longevity")
    for stdin, args in (("[1]", ["advise", "x", "--input", "-"]),
                        ('{"intervention": "creatine", "measurements": "abc"}', ["advise", "--input", "-"]),
                        ('{"intervention": "creatine", "panel_text": 12}', ["advise", "--input", "-"])):
        res = subprocess.run([sys.executable, exe] + args, input=stdin, capture_output=True, text=True)
        assert res.returncode == 3 and json.loads(res.stdout)["error"] == "bad_input", (args, res.stderr[-300:])


# ---- E3-P1-14: the shared unit table ---------------------------------------------------------------------------------

@pytest.mark.parametrize("fact,value,unit,want", [
    ("fasting_glucose", 110, "mg%", 6.1057), ("hemoglobin", 14, "g/100mL", 140.0), ("hemoglobin", 14, "gm/dl", 140.0),
    ("ferritin", 50, "mcg/L", 50.0), ("psa", 1.2, "mcg/L", 1.2), ("ldl", 130, "mg/100 mL", 3.3618), ("platelets", 250, "G/L", 250.0),
    ("hba1c", 48, "mmol/mol", 6.543), ("weight_kg", 130, "斤", 65.0), ("weight_kg", 70, "公斤", 70.0)])
def test_units_read_through_the_shared_table(fact, value, unit, want):
    assert advise.convert(fact, value, unit) == pytest.approx(want, abs=1e-3)


def test_ml_per_min_is_not_an_egfr():
    facts, notes = advise.facts_from({"egfr": {"value": 25, "unit": "mL/min"}})
    assert "egfr" not in facts and any("not converted" in n for n in notes)
    assert advise.facts_from({"egfr": {"value": 25, "unit": "mL/min/1.73 m²"}})[0]["egfr"] == 25


# ---- P2 items fixed in this round ------------------------------------------------------------------------------------

def test_fact_with_or_without_a_space():
    assert advise.split_value_unit("2.7mg/dL") == ("2.7", "mg/dL") == advise.split_value_unit("2.7 mg/dL")
    exe = str(ROOT / "longevity")
    res = subprocess.run([sys.executable, exe, "advise", "vitamin_d", "--fact", "calcium=10.8mg/dL", "--sex", "male"],
                         capture_output=True, text=True)
    assert json.loads(res.stdout)["facts_used"]["calcium"] == pytest.approx(2.6946, abs=1e-3)


def test_testosterone_psa_caution_from_the_label():
    out = run(**{**BASE, "intervention": "testosterone", "age": 60, "psa": 5.6})
    assert "testosterone.psa_above_4" in applying(out, "caution")
    assert "testosterone.psa_above_4" not in applying(run(**{**BASE, "intervention": "testosterone", "age": 60, "psa": 1.2}))


def test_prescription_only_omega3_rows_say_so():
    rows = {r["id"]: r for r in item("omega_3")["cautions"]}
    for rid in ("omega_3.liver_disease", "omega_3.arrhythmia"):
        assert "处方" in rows[rid]["product_scope_zh"]
    out = run(**{**BASE, "intervention": "omega_3", "conditions": ["hepatic_impairment"]})
    assert [c for c in out["checks"] if c["id"] == "omega_3.liver_disease"][0]["product_scope_zh"]


def test_china_bmi_is_stated_beside_espen():
    out = run(**{**BASE, "intervention": "caloric_restriction", "age": 70, "bmi": 29})
    assert any("WS/T 428" in n for n in out["notes"]) and out["lean"] == "not_advised"
    assert not any("WS/T 428" in n for n in run(**{**BASE, "intervention": "caloric_restriction", "age": 70, "bmi": 24})["notes"])


def test_monitor_rows_do_not_ask_for_facts():
    # rr3/g4/dbg.py: omega-3 without medications; only monitor rows depend on medications
    p = {k: v for k, v in BASE.items() if k != "medications"}
    out = run(**{**p, "intervention": "omega_3"})
    assert "medications" not in out["missing_facts"]
    assert not any("结论可能改变" in c for c in out["caveats_zh"])


def test_ruled_out_cardiac_event_is_not_asked_again():
    out = run(**{**BASE, "intervention": "testosterone", "age": 60})
    unknown = {g["id"] for g in out["evidence_coverage_unknown"]}
    assert "testosterone.recent_cardiac_event" not in unknown
    assert "months_since_cardiac_event" not in out["missing_facts"]


def test_contradictory_pregnancy_is_flagged():
    male = run(intervention="vitamin_d", pregnant=True, sex="male")
    assert any(n.startswith("warning: pregnant") for n in male["notes"])
    child = run(intervention="vitamin_d", age=3, pregnant=True, sex="female")
    assert any(n.startswith("warning: pregnant") and "age" in n for n in child["notes"])


def test_person_not_in_the_text_is_an_error():
    with pytest.raises(LKError) as err:
        run(intervention="creatine", person="C", panel_text="A: male 50y\nAlbumin 40 g/L\nB: female 60y\nAlbumin 40 g/L")
    assert err.value.code == "bad_input"


@pytest.mark.parametrize("word,sex", [("先生", "male"), ("男的", "male"), ("女的", "female")])
def test_spoken_sex_words(word, sex):
    assert run(intervention="creatine", sex=word)["facts_used"]["sex"] == sex


@pytest.mark.parametrize("name,iid", [("跑步", "endurance_training"), ("vit D", "vitamin_d"), ("维D", "vitamin_d"),
                                      ("OMAD", "intermittent_fasting")])
def test_common_names(name, iid):
    assert advise.find_intervention(TABLE, name)["id"] == iid


def test_mcp_dose_schema_matches_the_engine():
    tool = [t for t in mcp.TOOLS if t["name"] == "advise_intervention"][0]
    dose = tool["inputSchema"]["properties"]["dose"]
    for unit in ("mg", "g", "mcg", "µg", "ug", "IU", "国际单位"):
        assert unit in dose["properties"]["unit"]["enum"]
        if unit != "IU" and unit != "国际单位":
            advise.weekly_dose({"value": 1, "unit": unit, "per": "day"}, None)
    assert {"required": ["per"]} in dose["anyOf"] and {"required": ["every_days"]} in dose["anyOf"]
    assert tool["inputSchema"]["properties"]["intervention"]["maxLength"] == advise.MAX_NAME
