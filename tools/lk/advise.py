"""Is an intervention suitable for this person? Evidence, checks against the person's facts, and what to monitor.

`advise` joins three things for one intervention (caloric restriction, intermittent fasting, exercise, rapamycin …):
  - the human evidence listed for it in data/interventions.json, plus what the library's evidence store holds;
  - every caution in that table, checked against the facts given about the person (age, BMI, labs, conditions,
    medicines, pregnancy); a caution whose facts are not known is reported as `unknown`, never assumed away;
  - what to monitor.
It then states a lean, by fixed rules that the result repeats:
  not_advised                   a caution of level "avoid" applies
  clinician_first               a caution of level "caution" applies, or the intervention is a prescription drug
  reasonable_to_consider        no caution applies and a randomised trial or meta-analysis in people shows benefit
  insufficient_human_evidence   no caution applies and there is no such human evidence

Every row of the table carries a source and a verbatim quote; rows that could not be verified against the source
are not loaded. The engine never states a dose and never decides for the person. Standard library only.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

from . import aliases, evidence, panel, store
from .library import Library, LKError

TABLE = "data/interventions.json"
NUMERIC = {"age": "years", "bmi": "kg/m2", "egfr": "mL/min/1.73m2", "hba1c": "%", "fasting_glucose": "mmol/L", "ldl": "mmol/L",
           "systolic_bp": "mmHg", "alt": "U/L", "platelets": "10^9/L", "vitamin_d_25oh": "nmol/L", "calcium": "mmol/L"}
BOOLEAN = ("pregnant", "breastfeeding", "smoker")
CONDITIONS = ("type_1_diabetes", "type_2_diabetes", "eating_disorder", "underweight", "frailty", "sarcopenia", "osteoporosis",
              "chronic_kidney_disease", "liver_disease", "active_cancer", "immunosuppressed", "active_infection",
              "recent_cardiac_event", "heart_failure", "uncontrolled_hypertension", "gout", "gallstones", "kidney_stones",
              "hypercalcaemia", "bleeding_disorder", "planned_surgery", "wound_healing", "hyperlipidaemia", "depression",
              "child_or_adolescent",
              # used by survival-v2 (clinical_v2.CONDITION_TERMS)
              "diabetes", "coronary_heart_disease", "myocardial_infarction", "angina", "stroke", "cancer_history", "copd",
              "emphysema", "chronic_bronchitis", "hypertension")
MEDICATIONS = ("insulin", "sulfonylurea", "sglt2_inhibitor", "anticoagulant", "antiplatelet", "immunosuppressant",
               "cyp3a4_inhibitor", "cyp3a4_inducer", "statin", "antihypertensive", "diuretic", "thiazide", "digoxin", "nsaid",
               "chemotherapy", "live_vaccine_planned",
               # used by survival-v2 (clinical_v2.MEDICATION_TERMS)
               "metformin", "oral_antidiabetic", "glp1_agonist", "dpp4_inhibitor", "ace_inhibitor", "arb", "beta_blocker",
               "calcium_channel_blocker", "loop_diuretic", "antianginal", "nitrate", "inhaled_respiratory", "bronchodilator",
               "inhaled_corticosteroid", "opioid", "antidepressant", "antineoplastic", "endocrine_cancer_therapy", "corticosteroid",
               "thyroid_hormone")
OPS = {"<": lambda a, b: a < b, "<=": lambda a, b: a <= b, ">": lambda a, b: a > b, ">=": lambda a, b: a >= b}
# analyte (as the alias table names it) -> (fact, {unit as written: factor to the fact's unit})
_FROM_LABS = {"hba1c": ("hba1c", {"%": 1.0}), "ldl": ("ldl", {"mmol/l": 1.0, "mg/dl": 1 / 38.67}),
              "alt": ("alt", {"u/l": 1.0, "iu/l": 1.0}), "platelets": ("platelets", {"10^9/l": 1.0, "10^3/ul": 1.0, "1000 cells/ul": 1.0}),
              "calcium": ("calcium", {"mmol/l": 1.0, "mg/dl": 0.2495}), "bmi": ("bmi", {"kg/m2": 1.0, "kg/m^2": 1.0, "": 1.0})}
LEAN_ZH = {"not_advised": "不建议：有明确的不适用情况", "clinician_first": "先由医生评估，再决定是否开始",
           "reasonable_to_consider": "可以考虑：没有发现不适用的情况，且有人体随机试验证据",
           "insufficient_human_evidence": "人体证据不足：没有发现不适用的情况，但也没有可靠的人体试验支持"}


def _fold(text: str) -> str:
    return re.sub(r"[\s_\-]+", "", str(text).casefold())


def load_table(lib: Library) -> Dict[str, Any]:
    path = lib.root / TABLE
    if not path.is_file():
        raise LKError(f"{TABLE} is missing from this library", "library_broken")
    return json.loads(path.read_text(encoding="utf-8"))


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


def facts_from(payload: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    """What is known about the person: numbers, yes/no facts, conditions and medicines, and where each came from."""
    facts: Dict[str, Any] = {}
    notes: List[str] = []
    for key in NUMERIC:
        if payload.get(key) is not None:
            try:
                facts[key] = float(payload[key])
            except (TypeError, ValueError) as exc:
                raise LKError(f"{key} must be a number in {NUMERIC[key]}", "bad_input", 3) from exc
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
        facts["sex"] = str(payload["sex"]).lower()
    for row in rows:
        analyte = aliases.analyte_of(str(row.get("item", ""))) or _fold(row.get("item", ""))
        if analyte not in _FROM_LABS:
            continue
        fact, units = _FROM_LABS[analyte]
        factor = units.get(str(row.get("unit") or "").strip().lower().replace("²", "2"))
        try:
            value = float(str(row.get("value")).replace(",", "."))
        except (TypeError, ValueError):
            continue
        if factor is None:
            notes.append(f"{row.get('item')}: unit {row.get('unit')!r} not converted, value not used")
        elif fact not in facts:
            facts[fact] = round(value * factor, 3)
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
        elif field in NUMERIC and op in OPS:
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
    facts, notes = facts_from(payload)
    checks, missing = [], []
    for rule in item.get("cautions") or []:
        result, need = check(rule, facts)
        if result is False:
            continue
        checks.append({"level": rule["level"], "applies": result, "reason_zh": rule.get("reason_zh"), "reason_en": rule.get("reason_en"),
                       "when": rule.get("applies_when"), "source": rule.get("source"), "quote": rule.get("quote")})
        missing += [n for n in need if n not in missing]
    applying = [c for c in checks if c["applies"] is True]
    human = item.get("human_evidence") or []
    supported = any(e.get("direction") == "benefit" and str(e.get("design", "")).lower() in ("rct", "meta-analysis") for e in human)
    if any(c["level"] == "avoid" for c in applying):
        lean, why = "not_advised", "an 'avoid' caution applies to this person"
    elif applying or item.get("kind") == "drug":
        lean, why = "clinician_first", ("a caution applies to this person" if applying else "it is a prescription drug")
    elif supported:
        lean, why = "reasonable_to_consider", "no caution applies and a randomised trial or meta-analysis in people shows benefit"
    else:
        lean, why = "insufficient_human_evidence", "no caution applies and no randomised trial or meta-analysis in people shows benefit"
    caveats = ["这是按公开证据和已知情况做的核对，不是处方；不给剂量，是否开始由本人和医生决定。"]
    if missing:
        caveats.append("有些核对项缺少这个人的信息（见 missing_facts）；补上后结论可能改变。")
    if any(c["applies"] == "not_checkable" for c in checks):
        caveats.append("标为 not_checkable 的注意事项无法自动核对，需要对照本人情况逐条看。")
    return {**head, "status": "ok", "intervention": {k: item.get(k) for k in ("id", "names_zh", "names_en", "kind", "status")},
            "facts_used": facts, "lean": lean, "lean_zh": LEAN_ZH[lean], "lean_rule": why,
            "checks": sorted(checks, key=lambda c: (c["applies"] is not True, c["level"] != "avoid")),
            "missing_facts": missing, "human_evidence": human, "library_evidence": held,
            "monitoring": item.get("monitoring") or [], "notes": notes, "caveats_zh": caveats}
