"""Is an intervention suitable for this person? Evidence, checks against the person's facts, and what to monitor.

`advise` joins three things for one intervention (caloric restriction, intermittent fasting, exercise, rapamycin …):
  - the human evidence listed for it in data/interventions.json, plus what the library's evidence store holds;
  - every caution in that table, checked against the facts given about the person (age, BMI, labs, conditions,
    medicines, pregnancy); a caution whose facts are not known is reported as `unknown`, never assumed away;
  - what to monitor.
It then states a lean, by fixed rules that the result repeats:
  not_advised                   a caution of level "avoid" applies
  clinician_first               a caution of level "caution" applies, or the intervention is a prescription drug
                                (a caution of level "monitor" never changes the lean; it adds what to monitor)
  reasonable_to_consider        no caution applies and a randomised trial or meta-analysis in people shows benefit
                                (benefit shown only in a patient group counts only for a person in that group)
  insufficient_human_evidence   no caution applies and there is no such human evidence

Every row of the table carries a source and a verbatim quote. `tools/reference/intervention_sources.py check --stamp`
fetches each source's text and stamps a row `verified: true, verified_by: "quote_match"` only when its quote is one
continuous span of that text; rows that are not so stamped, or whose source has neither DOI nor URL, or whose
conditions the engine cannot read, are not loaded (`verified_table`). Numbers given with a unit are converted by a
fixed table (a unit not listed is not used); a stated dose (value, unit, frequency) becomes mg per week. The engine never states a dose and never decides for the person. Standard library only.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from . import aliases, evidence, panel, store
from .library import Library, LKError

TABLE = "data/interventions.json"
NUMERIC = {"age": "years", "bmi": "kg/m2", "weight_kg": "kg", "egfr": "mL/min/1.73m2", "serum_creatinine": "mg/dL",
           "hba1c": "%", "fasting_glucose": "mmol/L", "ldl": "mmol/L", "systolic_bp": "mmHg", "diastolic_bp": "mmHg",
           "alt": "U/L", "platelets": "10^9/L", "vitamin_d_25oh": "nmol/L", "calcium": "mmol/L",
           "ferritin": "ug/L", "transferrin_saturation": "%", "hemoglobin": "g/L", "hematocrit": "%", "psa": "ng/mL",
           "ejection_fraction": "%", "months_since_cardiac_event": "months", "unintentional_weight_loss_pct": "%",
           "weekly_dose_mg": "mg/week"}
BOOLEAN = ("pregnant", "breastfeeding", "smoker")
CATEGORICAL = {"sex": ("male", "female")}
CONDITIONS = ("type_1_diabetes", "type_2_diabetes", "eating_disorder", "underweight", "frailty", "sarcopenia", "osteoporosis",
              "chronic_kidney_disease", "liver_disease", "active_cancer", "immunosuppressed", "active_infection",
              "recent_cardiac_event", "heart_failure", "uncontrolled_hypertension", "gout", "gallstones", "kidney_stones",
              "hypercalcaemia", "bleeding_disorder", "planned_surgery", "wound_healing", "hyperlipidaemia", "depression",
              "child_or_adolescent",
              # added with the rules table (docs/intervention-checklist.md defines each one)
              "fever", "iron_deficiency", "anaemia", "unexplained_weight_loss", "undiagnosed_symptoms", "planning_pregnancy",
              "coronary_heart_disease", "unstable_angina", "arrhythmia", "severe_aortic_stenosis", "hypertrophic_cardiomyopathy",
              "stroke_history", "venous_thromboembolism", "proliferative_retinopathy", "hypoglycaemia_history",
              "diabetic_ketoacidosis_history", "pancreatitis", "inflammatory_bowel_disease", "intestinal_obstruction",
              "fat_metabolism_disorder", "interstitial_lung_disease", "prostate_cancer", "breast_cancer",
              "hormone_sensitive_cancer", "untreated_sleep_apnoea", "erythrocytosis", "lower_urinary_tract_symptoms",
              "undiagnosed_vaginal_bleeding", "fish_allergy", "alcohol_use_disorder", "recurrent_genital_infections",
              "volume_depletion", "hypotension", "raynaud", "cold_urticaria", "epilepsy", "lactose_intolerance",
              "ketogenic_diet_or_caloric_restriction", "regular_resistance_training", "gluten_or_wheat_intolerance",
              "pulmonary_hypertension", "pleural_or_pericardial_effusion", "peripheral_neuropathy", "autonomic_neuropathy",
              "vertebral_fracture", "cirrhosis",
              # used by survival-v2 (clinical_v2.CONDITION_TERMS)
              "diabetes", "myocardial_infarction", "angina", "stroke", "cancer_history", "copd", "emphysema",
              "chronic_bronchitis", "hypertension")
MEDICATIONS = ("insulin", "sulfonylurea", "sglt2_inhibitor", "anticoagulant", "antiplatelet", "immunosuppressant",
               "cyp3a4_inhibitor", "cyp3a4_inducer", "statin", "antihypertensive", "diuretic", "thiazide", "digoxin", "nsaid",
               "chemotherapy", "live_vaccine_planned",
               # added with the rules table
               "metformin", "glp1_agonist", "qt_prolonging_drug", "acid_reducer", "glucocorticoid", "iodinated_contrast_planned",
               "estrogen", "testosterone", "calcineurin_inhibitor", "orlistat", "lithium", "carbonic_anhydrase_inhibitor",
               "cyp3a4_substrate",
               # used by survival-v2 (clinical_v2.MEDICATION_TERMS)
               "oral_antidiabetic", "dpp4_inhibitor", "ace_inhibitor", "arb", "beta_blocker", "calcium_channel_blocker",
              "loop_diuretic", "antianginal", "nitrate", "inhaled_respiratory", "bronchodilator",
              "inhaled_corticosteroid", "opioid", "antidepressant", "antineoplastic", "endocrine_cancer_therapy",
              "corticosteroid", "thyroid_hormone")
OPS = {"<": lambda a, b: a < b, "<=": lambda a, b: a <= b, ">": lambda a, b: a > b, ">=": lambda a, b: a >= b}
LEVELS = ("avoid", "caution", "monitor")
# fact -> {unit as written (lower case): factor to the fact's unit}. Used for facts given as {"value", "unit"} and for
# lab rows (measurements, a pasted report). A unit not listed is not guessed: the value is not used and a note says so.
UNITS: Dict[str, Dict[str, float]] = {
    "hba1c": {"%": 1.0}, "ldl": {"mmol/l": 1.0, "mg/dl": 1 / 38.67},
    "fasting_glucose": {"mmol/l": 1.0, "mg/dl": 1 / 18.016},
    "alt": {"u/l": 1.0, "iu/l": 1.0}, "platelets": {"10^9/l": 1.0, "10^3/ul": 1.0, "1000 cells/ul": 1.0, "x10^9/l": 1.0},
    "calcium": {"mmol/l": 1.0, "mg/dl": 0.2495}, "bmi": {"kg/m2": 1.0, "kg/m^2": 1.0, "": 1.0},
    "egfr": {"ml/min/1.73m2": 1.0, "ml/min/1.73 m2": 1.0, "ml/min/1.73m^2": 1.0, "ml/min": 1.0},
    "serum_creatinine": {"mg/dl": 1.0, "umol/l": 1 / 88.42, "µmol/l": 1 / 88.42, "μmol/l": 1 / 88.42},
    "vitamin_d_25oh": {"nmol/l": 1.0, "ng/ml": 2.496},
    "ferritin": {"ug/l": 1.0, "µg/l": 1.0, "μg/l": 1.0, "ng/ml": 1.0, "pmol/l": 1 / 2.247},
    "transferrin_saturation": {"%": 1.0},
    "hemoglobin": {"g/l": 1.0, "g/dl": 10.0, "mmol/l": 16.11},
    "hematocrit": {"%": 1.0, "l/l": 100.0},
    "psa": {"ng/ml": 1.0, "ug/l": 1.0, "µg/l": 1.0, "μg/l": 1.0},
    "systolic_bp": {"mmhg": 1.0}, "diastolic_bp": {"mmhg": 1.0}, "ejection_fraction": {"%": 1.0},
    "weight_kg": {"kg": 1.0, "lb": 0.45359237, "斤": 0.5, "g": 0.001}}
# analyte as the alias table names it -> fact
_ANALYTE_FACT = {"hba1c": "hba1c", "ldl": "ldl", "alt": "alt", "platelets": "platelets", "calcium": "calcium", "bmi": "bmi",
                 "creatinine": "serum_creatinine", "ferritin": "ferritin", "transferrin_saturation": "transferrin_saturation",
                 "hemoglobin": "hemoglobin", "hematocrit": "hematocrit", "egfr": "egfr", "psa": "psa",
                 "vitamin_d_25oh": "vitamin_d_25oh", "fasting_glucose": "fasting_glucose"}
# dose: unit -> mg; period -> doses' period in weeks
DOSE_UNITS = {"mg": 1.0, "g": 1000.0, "mcg": 0.001, "ug": 0.001, "µg": 0.001, "μg": 0.001, "微克": 0.001, "毫克": 1.0, "克": 1000.0}
DOSE_PER_WEEK = {"day": 7.0, "week": 1.0, "month": 7 / 30.4375}
LEAN_ZH = {"not_advised": "不建议：有明确的不适用情况", "clinician_first": "先由医生评估，再决定是否开始",
           "reasonable_to_consider": "可以考虑：没有发现不适用的情况，且有人体随机试验证据",
           "insufficient_human_evidence": "人体证据不足：没有发现不适用的情况，但也没有可靠的人体试验支持"}


def _fold(text: str) -> str:
    return re.sub(r"[\s_\-]+", "", str(text).casefold())


def _row_problem(row: Dict[str, Any], sources: Dict[str, Any], kind: str) -> Optional[str]:
    """Why a row of the table cannot be loaded (None when it can)."""
    if row.get("verified") is not True or row.get("verified_by") not in ("quote_match", "person"):
        return "quote not verified against the source"
    quote = str(row.get("quote") or "")
    if not quote.strip() or "..." in quote or "\u2026" in quote:
        return "no continuous quote"
    src = row.get("source")
    src = sources.get(src) if isinstance(src, str) else src
    if not isinstance(src, dict) or not (src.get("doi") or src.get("url")):
        return "source has neither DOI nor URL"
    for extra in row.get("also") or []:
        why = _row_problem(extra, sources, "also")
        if why:
            return "also: " + why
    if kind == "cautions":
        if row.get("level") not in LEVELS:
            return f"level {row.get('level')!r} is not one of {', '.join(LEVELS)}"
        for cond in row.get("applies_when") or []:
            why = condition_problem(cond)
            if why:
                return why
    return None


def condition_problem(cond: Dict[str, Any]) -> Optional[str]:
    """A condition the engine cannot read (None when it can). Free text (`field: other`) is allowed and shown as not_checkable."""
    field, op, value = cond.get("field"), cond.get("op"), cond.get("value")
    if field == "other":
        return None
    if field == "condition":
        return None if op == "has" and value in CONDITIONS else f"condition {value!r} is not in the vocabulary"
    if field == "medication":
        return None if op == "has" and value in MEDICATIONS else f"medication {value!r} is not in the vocabulary"
    if field in BOOLEAN:
        return None if op == "is" and isinstance(value, bool) else f"{field} takes op 'is' and true/false"
    if field in CATEGORICAL:
        return None if op == "is" and value in CATEGORICAL[field] else f"{field} takes op 'is' and one of {CATEGORICAL[field]}"
    if field in NUMERIC:
        if op not in OPS or not isinstance(value, (int, float)) or isinstance(value, bool):
            return f"{field} needs a comparison and a number"
        if cond.get("unit") is not None and cond["unit"] != NUMERIC[field]:
            return f"{field} is compared in {NUMERIC[field]}, not {cond['unit']}"
        return None
    return f"field {field!r} is not one the engine knows"


def verified_table(raw: Dict[str, Any]) -> Dict[str, Any]:
    """The table as the engine uses it: source ids resolved, and only rows verified against their source kept."""
    sources = raw.get("sources") or {}
    out = {k: v for k, v in raw.items() if k != "interventions"}
    dropped: List[Dict[str, str]] = []
    items = []
    for item in raw.get("interventions") or []:
        new = dict(item)
        for kind in ("human_evidence", "cautions", "monitoring"):
            kept = []
            for row in item.get(kind) or []:
                why = _row_problem(row, sources, kind)
                if why:
                    dropped.append({"intervention": item.get("id"), "row": row.get("id") or kind, "why": why})
                    continue
                row = dict(row)
                if isinstance(row.get("source"), str):
                    row["source_id"] = row["source"]
                    row["source"] = {k: v for k, v in sources[row["source"]].items() if k not in ("fetch", "text_sha256")}
                if row.get("also"):
                    row["also"] = [{**a, "source": {k: v for k, v in sources[a["source"]].items() if k not in ("fetch", "text_sha256")}}
                                   if isinstance(a.get("source"), str) else a for a in row["also"]]
                kept.append(row)
            new[kind] = kept
        items.append(new)
    out["interventions"] = items
    out["not_loaded"] = dropped
    return out


def load_table(lib: Library) -> Dict[str, Any]:
    path = lib.root / TABLE
    if not path.is_file():
        raise LKError(f"{TABLE} is missing from this library", "library_broken")
    return verified_table(json.loads(path.read_text(encoding="utf-8")))


def find_intervention(table: Dict[str, Any], name: str) -> Optional[Dict[str, Any]]:
    want = _fold(name)
    for item in table.get("interventions", []):
        names = [item["id"]] + list(item.get("names_en") or []) + list(item.get("names_zh") or [])
        if any(_fold(n) == want for n in names):
            return item
    for item in table.get("interventions", []):  # a name that contains a listed one, e.g. "16:8 间歇性禁食"
        names = [item["id"]] + list(item.get("names_en") or []) + list(item.get("names_zh") or [])
        if any(len(_fold(n)) >= 3 and _fold(n) in want for n in names):
            return item
    return None


def convert(fact: str, value: Any, unit: Any) -> Optional[float]:
    """value in `unit` -> the fact's own unit; None when the unit is not one the table lists (never guessed)."""
    key = str(unit or "").strip().lower().replace("²", "2").replace("μ", "µ")
    table = {k.replace("μ", "µ"): v for k, v in UNITS.get(fact, {}).items()}
    factor = table.get(key, table.get(key.replace(" ", "")))
    if factor is None and fact in NUMERIC and key.replace(" ", "") == NUMERIC[fact].lower().replace(" ", ""):
        factor = 1.0
    if factor is None:
        return None
    return round(float(str(value).replace(",", ".")) * factor, 4)


def weekly_dose(dose: Dict[str, Any], item: Optional[Dict[str, Any]]) -> Tuple[float, str]:
    """A stated dose (value, unit, per day|week|month, times per period, or every_days) -> mg per week, and how."""
    try:
        value = float(dose["value"])
    except (KeyError, TypeError, ValueError) as exc:
        raise LKError("dose needs a numeric value", "bad_input", 3) from exc
    unit = str(dose.get("unit") or "").strip().lower()
    if unit in ("iu", "国际单位", "单位"):
        per_mg = (item or {}).get("iu_per_mg")
        if not per_mg:
            raise LKError("this intervention has no IU conversion in the table; give the dose in mg", "bad_input", 3)
        mg, how_unit = value / float(per_mg), f"{value:g} IU = {value / float(per_mg):g} mg ({per_mg:g} IU per mg)"
    elif unit in DOSE_UNITS:
        mg, how_unit = value * DOSE_UNITS[unit], f"{value:g} {unit} = {value * DOSE_UNITS[unit]:g} mg"
    else:
        raise LKError(f"dose unit {unit!r} not understood; use mg, g, mcg or IU", "bad_input", 3)
    if dose.get("every_days") is not None:
        every = float(dose["every_days"])
        if every <= 0:
            raise LKError("every_days must be positive", "bad_input", 3)
        weekly, how_freq = mg * 7 / every, f"once every {every:g} days"
    else:
        per = str(dose.get("per") or "").strip().lower()
        if per not in DOSE_PER_WEEK:
            raise LKError("dose needs per (day, week or month) or every_days", "bad_input", 3)
        times = float(dose.get("times") or 1)
        weekly, how_freq = mg * times * DOSE_PER_WEEK[per], f"{times:g} time(s) per {per}"
    return round(weekly, 4), f"{how_unit}, {how_freq} -> {round(weekly, 4):g} mg/week"


def facts_from(payload: Dict[str, Any], item: Optional[Dict[str, Any]] = None) -> Tuple[Dict[str, Any], List[str]]:
    """What is known about the person: numbers, yes/no facts, conditions and medicines, and where each came from."""
    facts: Dict[str, Any] = {}
    notes: List[str] = []
    for key in NUMERIC:
        given = payload.get(key)
        if given is None:
            continue
        if isinstance(given, dict):  # {"value": 120, "unit": "ng/mL"}
            try:
                value = convert(key, given.get("value"), given.get("unit"))
            except (TypeError, ValueError) as exc:
                raise LKError(f"{key} must be a number", "bad_input", 3) from exc
            if value is None:
                notes.append(f"{key}: unit {given.get('unit')!r} not converted, value not used")
                continue
            facts[key] = value
            continue
        try:
            facts[key] = float(given)
        except (TypeError, ValueError) as exc:
            raise LKError(f"{key} must be a number in {NUMERIC[key]}", "bad_input", 3) from exc
    if payload.get("dose") is not None and "weekly_dose_mg" not in facts:
        if not isinstance(payload["dose"], dict):
            raise LKError("dose must be an object: value, unit, per (day|week|month), times, or every_days", "bad_input", 3)
        facts["weekly_dose_mg"], how = weekly_dose(payload["dose"], item)
        notes.append("dose: " + how)
    for key in BOOLEAN:
        if payload.get(key) is not None:
            facts[key] = payload[key] is True or str(payload[key]).strip().lower() in ("true", "yes", "y", "1", "是")
    for key, allowed in (("conditions", CONDITIONS), ("medications", MEDICATIONS)):
        given = payload.get(key)
        if given is None:
            continue
        if not isinstance(given, list):
            raise LKError(f"{key} must be a list", "bad_input", 3)
        unknown = [g for g in given if g not in allowed]
        if unknown:
            raise LKError(f"unknown {key}: {', '.join(map(str, unknown))}; use: {', '.join(allowed)}", "bad_input", 3)
        facts[key] = list(given)
    text = store.resolve(payload) if (payload.get("panel_text") or payload.get("panel_ref")) else None
    rows = list(payload.get("measurements") or [])
    if text:
        people = panel.parse_panel(text)
        pick = [p for p in people if str(p["label"]).upper() == str(payload.get("person", "")).strip().upper()] if payload.get("person") else people
        if len(pick) == 1:
            rows += pick[0]["rows"]
            if "age" not in facts and pick[0]["age"] is not None:
                facts["age"] = float(pick[0]["age"])
            if payload.get("sex") is None and pick[0]["sex"]:
                payload = {**payload, "sex": pick[0]["sex"]}
        elif len(pick) > 1:
            notes.append("the text describes several people; give person to read one of them")
    if payload.get("sex"):
        sex = str(payload["sex"]).strip().lower()
        sex = {"m": "male", "man": "male", "男": "male", "f": "female", "woman": "female", "女": "female"}.get(sex, sex)
        if sex not in CATEGORICAL["sex"]:
            raise LKError("sex must be male or female", "bad_input", 3)
        facts["sex"] = sex
    for row in rows:
        name = str(row.get("item", ""))
        analyte = aliases.analyte_of(name) or _fold(name)
        fact = _ANALYTE_FACT.get(analyte) or (analyte if analyte in UNITS else None)
        if fact is None:
            continue
        try:
            value = convert(fact, row.get("value"), row.get("unit"))
        except (TypeError, ValueError):
            continue
        if value is None:
            notes.append(f"{name}: unit {row.get('unit')!r} not converted, value not used")
        elif fact not in facts:
            facts[fact] = value
    return facts, notes


def check(rule: Dict[str, Any], facts: Dict[str, Any]) -> Tuple[Any, List[str]]:
    """(True | False | "unknown" | "not_checkable", the facts it would need)."""
    result: Any = True
    need: List[str] = []
    for cond in rule.get("applies_when") or []:
        field, op, value = cond.get("field"), cond.get("op"), cond.get("value")
        if field == "other":
            return "not_checkable", []
        if field in ("condition", "medication"):
            key = field + "s"
            if key not in facts:
                need.append(key)
                result = "unknown" if result is True else result
            elif value not in facts[key]:
                result = False
        elif field in BOOLEAN:
            if field not in facts:
                need.append(field)
                result = "unknown" if result is True else result
            elif facts[field] is not bool(value):
                result = False
        elif field in CATEGORICAL and op == "is":
            if field not in facts:
                need.append(field)
                result = "unknown" if result is True else result
            elif facts[field] != value:
                result = False
        elif field in NUMERIC and op in OPS and (cond.get("unit") in (None, NUMERIC[field])):
            if field not in facts:
                need.append(field)
                result = "unknown" if result is True else result
            elif not OPS[op](facts[field], float(value)):
                result = False
        else:
            return "not_checkable", []
    return result, need


def advise(lib: Library, payload: Dict[str, Any]) -> Dict[str, Any]:
    name = payload.get("intervention")
    if not isinstance(name, str) or not name.strip():
        raise LKError("give intervention (a name such as 热量限制, intermittent fasting, rapamycin)", "bad_input", 3)
    table = load_table(lib)
    item = find_intervention(table, name)
    library = evidence.query(lib, [name], limit=6)["results"][0]
    held = {"counts": library.get("counts"), "trial_effects": (library.get("trial_effects") or [])[:6],
            "human_rows": ((library.get("human") or {}).get("rows") or [])[:4]}
    head = {"method": "intervention advice", "label_zh": "干预建议：分级证据、按这个人的情况核对适用与禁忌、需要监测的项目（不给剂量，不替人决定）",
            **lib.stamp()}
    if item is None:
        known = [i["id"] for i in table.get("interventions", [])]
        return {**head, "status": "not_in_table", "intervention": name, "library_evidence": held,
                "message_zh": "规则表里没有这项干预，无法核对适用与禁忌；下面只有证据库里的记录。", "interventions_in_table": known}
    facts, notes = facts_from(payload, item)
    checks, missing = [], []
    for rule in item.get("cautions") or []:
        result, need = check(rule, facts)
        if result is False:
            continue
        checks.append({"id": rule.get("id"), "level": rule["level"], "applies": result, "reason_zh": rule.get("reason_zh"),
                       "reason_en": rule.get("reason_en"), "when": rule.get("applies_when"), "monitor": rule.get("monitor") or [],
                       "source": rule.get("source"), "quote": rule.get("quote"), "also": rule.get("also") or []})
        missing += [n for n in need if n not in missing]
    applying = [c for c in checks if c["applies"] is True]
    human = item.get("human_evidence") or []
    # benefit shown in a particular patient group (population_condition) counts only for a person in that group
    supported = any(e.get("direction") == "benefit" and str(e.get("design", "")).lower() in ("rct", "meta-analysis")
                    and (not e.get("population_condition") or set(e["population_condition"]) & set(facts.get("conditions") or []))
                    for e in human)
    if any(c["level"] == "avoid" for c in applying):
        lean, why = "not_advised", "an 'avoid' caution applies to this person"
    elif any(c["level"] == "caution" for c in applying) or item.get("kind") == "drug":
        lean, why = "clinician_first", ("a 'caution' applies to this person" if any(c["level"] == "caution" for c in applying)
                                        else "it is a prescription drug")
    elif supported:
        lean, why = "reasonable_to_consider", "no caution applies and a randomised trial or meta-analysis in people shows benefit"
    else:
        lean, why = "insufficient_human_evidence", "no caution applies and no randomised trial or meta-analysis in people shows benefit"
    monitoring = list(item.get("monitoring") or [])
    for c in applying:
        if c["level"] == "monitor" or c["monitor"]:
            monitoring += [{"what_zh": m, "because": c["id"] or c["reason_zh"], "source": c["source"]} for m in c["monitor"]]
    caveats = ["这是按公开证据和已知情况做的核对，不是处方；不给剂量，是否开始由本人和医生决定。"]
    if missing:
        caveats.append("有些核对项缺少这个人的信息（见 missing_facts）；补上后结论可能改变。")
    if any(c["applies"] == "not_checkable" for c in checks):
        caveats.append("标为 not_checkable 的注意事项无法自动核对，需要对照本人情况逐条看。")
    if any(c["level"] == "monitor" for c in applying) and lean != "not_advised":
        caveats.append("有适用于这个人的监测项（level monitor）：它不改变倾向，但开始后需要按 monitoring 定期检查。")
    order = {"avoid": 0, "caution": 1, "monitor": 2}
    return {**head, "status": "ok", "intervention": {k: item.get(k) for k in ("id", "names_zh", "names_en", "kind", "category", "status")},
            "facts_used": facts, "lean": lean, "lean_zh": LEAN_ZH[lean], "lean_rule": why,
            "checks": sorted(checks, key=lambda c: (c["applies"] is not True, order.get(c["level"], 3))),
            "missing_facts": missing, "human_evidence": human, "library_evidence": held,
            "monitoring": monitoring, "notes": notes, "caveats_zh": caveats,
            "table_rows_not_loaded": len([d for d in table.get("not_loaded") or [] if d.get("intervention") == item.get("id")])}
