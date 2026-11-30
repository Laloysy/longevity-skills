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
    assert "caloric_restriction.low_ferritin" in applying(low)
    edge = run(intervention="热量限制", **{**HEALTHY, "ferritin": 15})
    assert "caloric_restriction.low_ferritin" not in applying(edge), "the WHO cut-off is ferritin < 15 µg/L"


def test_kidney_function_and_metformin():
    assert run(intervention="二甲双胍", **{**HEALTHY, "egfr": 29.9})["lean"] == "not_advised"
    assert "metformin.egfr_30_45_initiation" in applying(run(intervention="metformin", **{**HEALTHY, "egfr": 30}))
    assert applying(run(intervention="metformin", **{**HEALTHY, "egfr": 45}), "avoid") == set()
    creat = run(intervention="metformin", **{**HEALTHY, "egfr": None, "measurements": [{"item": "eGFR", "value": 25, "unit": "mL/min/1.73m2"}]})
    assert creat["facts_used"]["egfr"] == 25 and creat["lean"] == "not_advised"


def test_doses_against_the_studied_range():
    base = {**HEALTHY, "age": 60}
    assert "rapamycin.dose_above_studied" not in applying(run(intervention="雷帕霉素", **base, dose={"value": 5, "unit": "mg", "per": "week"}))
    assert "rapamycin.dose_above_studied" in applying(run(intervention="雷帕霉素", **base, dose={"value": 2, "unit": "mg", "per": "day"}))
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
