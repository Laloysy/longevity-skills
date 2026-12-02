"""Everything the library can compute from the data in a piece of text, in one call.

`assess` is the precompute step shared by every host: the Claude Code prompt hook, the command line, the MCP tool
and any wrapper that puts results in front of a model. It reads a pasted panel (or rows the caller already has),
finds the people in it, and for each person runs every published method the data completes. When a person's age is
not given it adds the library's reference estimate of the age the values look like; when the text holds two omics
profiles side by side it adds which one looks older. Nothing here decides what the answer to the user's question
is: the host reads the results together with what the tools cannot see (history, medicines) and answers.

Each result carries its tier:
  published           a method from a paper, run as published
  library_reference   an estimate fitted or assembled by this library from public data; not a published method

Names the library does not recognise are returned as `unmatched`; the host can map them with `name_map`
({"name in the text": "name the library knows"}) and call again. Standard library only.
"""

from __future__ import annotations

import re
import time
from typing import Any, Dict, List, Optional, Tuple

from . import aliases, clinical_v2, compare, dnam_age, panel, proteome, reference, store, transcriptome
from .library import Library, LKError
from .run import run as run_method

SCHEMA = "longevity-assess/1"
MAX_TEXT = 200_000        # lab-panel scanning limit
MAX_OMICS_TEXT = 3_000_000  # a whole transcriptome as text


def _round(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 2) if abs(value) >= 1 else round(value, 4)
    return value


# Published methods whose readouts depend on how many of their inputs were given: (output key with the count of
# missing inputs, how many inputs the method takes). LinAge sets each missing parameter to 0 (its SKILL: 61 parameters).
_MISSING_INPUTS = {"principal-component-clinical-aging": ("missing_count", 61)}
# Where published methods were developed (from their papers); shown so a reader knows they were not built on Chinese data.
POPULATION = {"accelerated-biological-aging-risk": "US (NHANES III)", "principal-component-clinical-aging": "US (NHANES)",
              "ckd-epi-2021-egfr": "US and European cohorts", "navy-circumference-body-fat": "US Navy personnel",
              "china-par-ascvd-risk": "Chinese cohorts (China-PAR)"}
NOT_CN_VALIDATED = "trained on US population data, not validated in Chinese populations"


def _published(lib: Library, name: str, person: Dict[str, Any], rows: List[Dict[str, Any]], timeout: int) -> Dict[str, Any]:
    payload: Dict[str, Any] = {"measurements": rows}
    if person.get("age") is not None:
        payload["age"] = person["age"]
    if person.get("sex"):
        payload["sex"] = person["sex"]
    try:
        out = run_method(lib, name, payload, timeout=timeout)
    except LKError as exc:
        return {"method": name, "tier": "published", "status": "input_problem", "message": str(exc)}
    paper = out.get("paper") or {}
    result: Dict[str, Any] = {"method": name, "tier": "published", "label_zh": out.get("label_zh"),
                              "validation_status": out.get("validation_status"),
                              "paper": {k: paper.get(k) for k in ("journal", "year", "doi") if paper.get(k)},
                              "population": POPULATION.get(name, "see the paper"),
                              "status": out.get("status")}
    if out.get("status") == "ok":
        result["readouts"] = {k: {"value": _round(v.get("value")), "unit": v.get("unit"), "label_zh": v.get("label_zh")}
                              for k, v in (out.get("outputs") or {}).items() if isinstance(v, dict) and v.get("value") is not None}
        if name in _MISSING_INPUTS:
            key, total = _MISSING_INPUTS[name]
            missing = (result["readouts"].get(key) or {}).get("value")
            if isinstance(missing, (int, float)) and missing > total / 2:
                result["reliability"] = "too_many_missing"
                result["reliability_zh"] = f"缺项过多（{int(missing)}/{total} 项没有给出、按 0 计），结果仅供参考，不宜当作年龄读数。"
        notes = _method_notes(name, out)
        if notes:
            result["notes"] = notes
    else:
        # the specific reason ("HbA1c 的单位 mmol/mol 不能换算成 %"), not only the method's generic message
        reasons = [str(p.get("message_zh") or p.get("message") or p) if isinstance(p, dict) else str(p)
                   for p in (out.get("problems") or [])[:4]]
        result["message_zh"] = "；".join(reasons) or out.get("message_zh") or out.get("message") or None
    return result


# LinAge inputs that are history answers (scored 0/1/2); not given -> counted as 0 ("no") by the method
_LINAGE_HISTORY = ("hypertension", "diabetes_mellitus", "renal_impairment", "asthma", "anemia", "arthritis", "coronary_heart_disease",
                   "angina", "previous_myocardial_infarction", "previous_stroke", "emphysema", "thyroid_disease", "obesity",
                   "chronic_bronchitis", "liver_disease", "malignancy", "previous_hip_fracture", "previous_wrist_fracture",
                   "previous_spine_fracture", "osteoporosis", "cognitive_impairment", "overnight_hospitalization", "fair_general_health")


def _method_notes(name: str, out: Dict[str, Any]) -> List[str]:
    """What a reader must know about a published method's readouts that the numbers do not say."""
    notes: List[str] = []
    if name == "principal-component-clinical-aging":
        outputs = out.get("outputs") or {}
        if (outputs.get("ldl_mmol_l") or {}).get("value") is not None:
            notes.append("ldl_mmol_l is computed by the method from total cholesterol, HDL and triglycerides (Friedewald), not "
                         "the LDL printed on the report; the two can differ")
        matched = set(((out.get("checked") or {}).get("matched") or {}))
        if not matched & set(_LINAGE_HISTORY):
            notes.append("no history answers (comorbidities, hospital stays, self-rated health) were given: the method counts "
                         "each missing one as 0 (absent); if the person has any of them, run_method with those answers")
    return notes


def _reference(lib: Library, person: Dict[str, Any], rows: List[Dict[str, Any]], bands: Any) -> Optional[Dict[str, Any]]:
    if not person.get("sex") or len({a for a in (reference.analyte_for(r["item"]) for r in rows) if a}) < 3:
        return None
    out = reference.estimate_age(lib, rows, person["sex"], bands)
    if out.get("status") != "ok":
        return None
    o = out["outputs"]
    acc = out.get("accuracy") or {}
    return {"method": out.get("method"), "tier": "library_reference", "label_zh": out.get("label_zh"), "status": "ok",
            "readouts": {k: _round(o[k]) for k in o if k != "band_probability"},
            "band_probabilities": o.get("band_probability"),
            "accuracy": {"held_out": out.get("held_out"), "mae_years": acc.get("mae_years"), "basis_zh": acc.get("basis_zh"),
                         "mae_if_guessing_the_mean": acc.get("mae_if_guessing_the_mean")}}


def _lab_age_v2(lib: Library, person: Dict[str, Any], rows: List[Dict[str, Any]], bands: Any) -> Optional[Dict[str, Any]]:
    try:
        out = clinical_v2.lab_age(lib, rows, person.get("sex"), bands)
    except LKError as exc:
        return {"method": "lab-age-v2", "tier": "library_reference", "status": "input_problem", "message": str(exc)}
    return out


def _survival_v2(lib: Library, person: Dict[str, Any], rows: List[Dict[str, Any]], background: Optional[Dict[str, Any]], bands: Any):
    try:
        return clinical_v2.survival(lib, rows, person.get("age"), person.get("sex"), background, bands)
    except LKError as exc:
        return {"method": "survival-v2", "tier": "library_reference", "status": "input_problem", "message": str(exc)}


def _bad(message: str) -> LKError:
    return LKError(message, "bad_input", 3)


def _age_value(value: Any, where: str) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        age = aliases.parse_number(value)
    except (TypeError, ValueError):
        raise _bad(f"{where}: age {value!r} is not a number of years")
    if not 0 <= age <= 125:
        raise _bad(f"{where}: age {value!r} is outside 0-125 years")
    return age


def _sex_value(value: Any, where: str) -> Optional[str]:
    if value is None or value == "":
        return None
    sex = aliases.norm_sex(value)
    if sex is None:
        raise _bad(f"{where}: sex {value!r} is not recognised; use male or female (男/女, M/F)")
    return sex


_BG_LISTS = ("conditions", "medications", "conditions_unknown")
_BG_SCALARS = ("rx_count", "smoking", "self_rated_health", "activity_limited", "education")
MODALITIES = ("transcriptomics", "proteomics", "methylation")
VALUE_SCALES = ("tpm", "log1p_tpm", "log2_tpm1")
PROTEIN_SCALES = ("npx", "standardised", "offset_levels")


def _check_background(bg: Any, where: str) -> None:
    """background {conditions: [..], medications: [..], rx_count, smoking, ...}: lists of words and single values."""
    if bg is None:
        return
    if not isinstance(bg, dict):
        raise _bad(f"{where}: background must be an object {{conditions, medications, rx_count, smoking, ...}}")
    for k in _BG_LISTS:
        v = bg.get(k)
        if v is None or isinstance(v, str):
            continue
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            raise _bad(f"{where}: background.{k} must be a list of words (or one comma-separated string), not {type(v).__name__}"
                       + (" holding non-text items" if isinstance(v, list) else ""))
    for k in _BG_SCALARS:
        v = bg.get(k)
        if v is not None and not isinstance(v, (str, int, float, bool)):
            raise _bad(f"{where}: background.{k} must be a single value, not {type(v).__name__}")
    if bg.get("rx_count") is not None:
        try:
            if isinstance(bg["rx_count"], bool) or aliases.parse_number(bg["rx_count"]) < 0:
                raise ValueError
        except (TypeError, ValueError):
            raise _bad(f"{where}: background.rx_count must be a number of medicines (0 or more)")


def _check_prior(value: Any, where: str = "prior_age") -> None:
    """prior_age: an age interval from the population context ('15-50', '65+', [lo, hi]); a wrong type is bad_input."""
    if value in (None, "", []):
        return
    if isinstance(value, bool) or not isinstance(value, (str, int, float, list, tuple)):
        raise _bad(f"{where} must be an age interval such as '20-45', '60+' or [20, 45], not {type(value).__name__}")
    if isinstance(value, (list, tuple)) and (len(value) != 2 or not all(isinstance(x, (int, float)) and not isinstance(x, bool)
                                                                        for x in value)):
        raise _bad(f"{where} as a list must be two numbers [low, high]")
    try:
        lo, hi = dnam_age.parse_prior(value)
    except LKError:
        raise
    except (TypeError, ValueError):
        raise _bad(f"{where} {value!r}: use an age interval such as '20-45', '60+' or '<18'")
    if not 0 <= lo <= hi <= 110:
        raise _bad(f"{where} {value!r} must lie within 0-110 years")
    dnam_age.prior_decision(value, None)  # a single age (0-0, 110+) is refused here, before anything runs


def _check_choice(p: Dict[str, Any], key: str, allowed: tuple) -> None:
    v = p.get(key)
    if v is not None and v not in allowed:
        raise _bad(f"{key} {v!r} is not one of {', '.join(allowed)}")


def validate(payload: Any) -> Dict[str, Any]:
    """Every field assess takes, checked up front so a wrong type gives a reason instead of a crash."""
    if not isinstance(payload, dict):
        raise _bad("the input must be a JSON object")
    p = dict(payload)
    for k in ("panel_text", "panel_ref", "tissue"):
        if p.get(k) is not None and not isinstance(p[k], str):
            raise _bad(f"{k} must be a string")
    if p.get("measurements") is not None:
        rows = p["measurements"]
        if not isinstance(rows, list):
            raise _bad("measurements must be a list of {item, value, unit}")
        for i, r in enumerate(rows):
            if not isinstance(r, dict) or not str(r.get("item") or "").strip() or r.get("value") is None:
                raise _bad(f"measurements[{i}] must be an object with item and value (unit recommended)")
            if isinstance(r["value"], (list, dict, bool)):
                raise _bad(f"measurements[{i}].value must be one number (or its text), not {type(r['value']).__name__}")
            try:
                aliases.parse_number(r["value"])
            except (TypeError, ValueError):
                raise _bad(f"measurements[{i}].value {r['value']!r} is not a finite number")
            if r.get("unit") is not None and not isinstance(r["unit"], str):
                raise _bad(f"measurements[{i}].unit must be a string")
        p["measurements"] = [{**r, "item": str(r["item"]).strip()} for r in rows]
    nm = p.get("name_map")
    if nm is not None and (not isinstance(nm, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in nm.items())):
        raise _bad("name_map must be an object {name in the text: name the library knows} with string values")
    p["age"] = _age_value(p.get("age"), "age")
    p["sex"] = _sex_value(p.get("sex"), "sex")
    _check_background(p.get("background"), "background")
    _check_prior(p.get("prior_age"))
    pf = p.get("person_facts")
    if pf is not None:
        if not isinstance(pf, dict) or not all(isinstance(v, dict) for v in pf.values()):
            raise _bad("person_facts must be an object {label: {age, sex, background}}")
        clean = {}
        for label, facts in pf.items():
            where = f"person_facts[{label}]"
            key = panel.norm_label(label)
            if panel.label_key(key) in {panel.label_key(k) for k in clean}:
                raise _bad(f"person_facts: label {label!r} is given twice (labels are compared without regard to case)")
            clean[key] = {**facts, "age": _age_value(facts.get("age"), where), "sex": _sex_value(facts.get("sex"), where)}
            _check_background(facts.get("background"), where)
        p["person_facts"] = clean
    for k, allowed in (("include_reference", ("auto", "always", "never")), ("library_models", ("auto", "never"))):
        if p.get(k) is not None and p[k] not in allowed:
            raise _bad(f"{k} must be one of {', '.join(allowed)}")
    _check_choice(p, "modality", MODALITIES)
    _check_choice(p, "value_scale", VALUE_SCALES)
    _check_choice(p, "protein_scale", PROTEIN_SCALES)
    if p.get("bands") is not None:
        if not isinstance(p["bands"], (str, list)):
            raise _bad("bands must be text such as '18-30, 30-45, 75+'")
        reference.parse_bands(p["bands"])  # syntax and overlap; the meaning depends on whether age is known
    if p.get("people") is not None:
        panel.parse_people(p["people"])  # shape and labels
    return p


def _merged_background(person: Dict[str, Any], facts: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Background the caller gave, filled in per part (history, medicines, number of medicines, schooling, smoking) from
    what the person's own text states; the caller's parts win. Parts taken from the text are listed in `_from_text`."""
    given = dict(facts.get("background") or {})
    text_bg = person.get("background_text") or {}
    if not text_bg:
        return given or None
    taken = [k for k in text_bg if given.get(k) is None and not (k == "rx_count" and given.get("medications") is not None)]
    merged = {**given, **{k: text_bg[k] for k in taken}}
    if taken:
        merged["_from_text"] = taken
    return merged


def _facts_for(payload: Dict[str, Any], label: Optional[str], single: bool) -> Dict[str, Any]:
    """Age, sex and structured background the caller gave for one person (by label, compared without regard to case,
    or for the only person)."""
    by = payload.get("person_facts") or {}
    facts: Dict[str, Any] = {}
    if label is not None:
        want = panel.label_key(label)
        facts = dict(next((v for k, v in by.items() if panel.label_key(k) == want), None) or {})
    if single:
        for k in ("age", "sex", "background"):
            if payload.get(k) is not None and facts.get(k) is None:
                facts[k] = payload[k]
        if not facts and by and len(by) == 1:
            facts = dict(next(iter(by.values())))
    return {k: v for k, v in facts.items() if v is not None}


_GENE_LIKE = re.compile(r"(?:[A-Z][A-Z0-9]{1,12}(?:[-.][A-Z0-9]{1,6})?|ENSG\d{6,}(?:\.\d+)?|cg\d{6,10}|ch\.\d+\.\d+[A-Z]?)", re.I)


def omics_rows(rows: List[Dict[str, Any]]) -> List[str]:
    """Rows that read as gene, protein or CpG values rather than lab results: a symbol-like name, no unit, not a lab name."""
    return [r["item"] for r in rows if not str(r.get("unit") or "").strip() and _GENE_LIKE.fullmatch(str(r["item"]).strip())
            and reference.analyte_for(r["item"]) is None and clinical_v2.feature_for(r["item"]) is None]


def looks_like_omics(text: str, people: List[Dict[str, Any]], lib: Optional[Library] = None) -> bool:
    """Omics text (gene expression, Olink, CpG values) is not read as a lab panel. With `lib`, the omics readers
    themselves decide too (an Olink 'NAME (value)' list or an expression profile in bins or as a ranked list)."""
    if dnam_age.looks_like_methylation(text) or compare.looks_pairwise_omics(text):
        return True
    rows = [r for p in people for r in p["rows"]]
    gene = omics_rows(rows)
    if len(gene) >= 20 and len(gene) >= 0.6 * len(rows):
        return True
    if lib is None:
        return False
    if proteome.looks_like_proteins(lib, text[:MAX_TEXT]):
        return True
    two = compare.read_two(text[:MAX_TEXT]) if len(rows) < 20 else None
    texts = two["texts"] if two and two.get("layout") == "blocks" else [text[:MAX_TEXT]]
    return all(transcriptome.looks_like_expression(lib, t) for t in texts)


# a CpG id with a value after it on the same line ("cg00000029 0.51", "cg00000029: 51%", "cg00000029 A: 0.5")
_CG_VALUE = re.compile(r"\b(cg\d{6,10})(?:_[A-Za-z]{2}\d+)?\b[ \t:=,;|]*(?:[A-Za-z]{1,12}[ \t]*[:=][ \t]*)?"
                       r"(?<![A-Za-z0-9_.])[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?![\d.]*[A-Za-z_])", re.I)
_CG_ID = re.compile(r"\bcg\d{6,10}\b", re.I)


def cpgs_with_values(text: str) -> int:
    """How many different CpG ids carry a value in the text (an id alone, as in a question about a clock, does not count)."""
    return len({m.group(1).lower() for m in _CG_VALUE.finditer(text or "")})


def is_lab_row(row: Dict[str, Any]) -> bool:
    """A row the lab readers may use: not a CpG, gene or protein value (a symbol-like name without a unit)."""
    item = str(row.get("item") or "").strip()
    if _CG_ID.match(item) or re.fullmatch(r"ENSG\d{6,}(?:\.\d+)?", item, re.I):
        return False
    return not (not str(row.get("unit") or "").strip() and _GENE_LIKE.fullmatch(item)
                and reference.analyte_for(item) is None and clinical_v2.feature_for(item) is None)


def lab_part(person: Dict[str, Any], omics_text: bool) -> Dict[str, Any]:
    """The lab rows of one person: CpG and gene rows never; in omics text only rows with a lab name and a written unit
    (an Olink "CRP 0.4" is a protein level, not a lab value)."""
    rows = [r for r in person["rows"] if is_lab_row(r)]
    if omics_text:
        rows = [r for r in rows if str(r.get("unit") or "").strip()
                and (reference.analyte_for(r["item"]) or clinical_v2.feature_for(r["item"]))]
    return {**person, "rows": rows}


# words that make the values a group's summary rather than one person's ("cohort mean", "队列均值", "n=500")
_GROUP_SUMMARY = re.compile(r"(?i)\b(?:cohort|study|trial|population|group|participants|patients|subjects|sample)\s+"
                            r"(?:mean|median|average|averages|means|medians)\b|\b(?:mean|median|average)\s+(?:values?|levels?)\b|"
                            r"\(\s*n\s*=\s*\d+\s*\)|\bn\s*=\s*\d{2,}\b|(?:队列|研究|人群|组|受试者|患者)(?:的)?(?:均值|平均值|平均|中位数)|"
                            r"均值\s*[±+]|mean\s*±|±\s*SD\b")


def has_personal_measurements(text: str, lib: Optional[Library] = None) -> bool:
    """Whether a prompt holds a person's own health measurements: at least 3 lab or body values ("name + value") the
    library recognises for one person, at least 5 CpG ids with values, or a whole omics profile (gene or protein
    values, or two profiles side by side). Ids without values, questions, prose and lists of ranges do not count; the
    prompt hook stays silent for them.

    With `lib`, an omics profile is recognised by the same readers `assess` uses (Olink 'NAME (value)' lists, expression
    values, bins or ranked gene lists), so the hook does not stay silent on a profile `assess` would compute from."""
    if not isinstance(text, str) or not text.strip():
        return False
    head = text[:MAX_TEXT]
    if cpgs_with_values(head) >= 5 or compare.looks_pairwise_omics(head):
        return True
    people = panel.parse_panel(head)
    if len(people) == 1 and _GROUP_SUMMARY.search(head):
        return False  # a cohort's or trial's summary values (mean, median, n=500), not one person's
    rows = [r for p in people for r in p["rows"]]
    gene = omics_rows(rows)
    if len(gene) >= 20 and len(gene) >= 0.6 * len(rows):
        return True
    if lib is not None and (proteome.looks_like_proteins(lib, head) or transcriptome.looks_like_expression(lib, head)):
        return True
    for p in people:
        known = {_row_key(r["item"]) for r in p["rows"] if is_lab_row(r)
                 and (reference.analyte_for(r["item"]) or clinical_v2.feature_for(r["item"]))}
        if len(known) >= 3:
            return True
    return False


def _row_key(item: str) -> str:
    return reference.analyte_for(item) or clinical_v2.feature_for(item) or aliases._fold(item)


def _same_after_conversion(analyte: str, rows: List[Dict[str, Any]]) -> bool:
    """True when every row converts to the same value (within 1%) in the analyte's reference unit."""
    vals = []
    for r in rows:
        try:
            v = reference.convert(analyte, aliases.parse_number(r.get("value")), reference._unit_key(r.get("unit") or ""))
        except (LKError, TypeError, ValueError, KeyError):
            v = None
        if v is None:
            return False
        vals.append(v)
    lo, hi = min(vals), max(vals)
    return hi - lo <= 0.01 * max(abs(hi), abs(lo), 1e-9)


def split_conflicts(rows: List[Dict[str, Any]]) -> (List[Dict[str, Any]], List[Dict[str, Any]]):
    """Rows for one person -> (rows to use, conflicts). An item given more than once with different values is dropped
    from every method (no first/last/third value is picked); repeats with the same value are kept once."""
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        groups.setdefault(_row_key(str(r["item"])), []).append(r)
    keep, conflicts = [], []
    for key, rs in groups.items():
        seen = {(str(r.get("value")).strip(), reference._unit_key(r.get("unit") or "")) for r in rs}
        if len(seen) > 1 and _same_after_conversion(key, rs):
            seen = {next(iter(seen))}  # "Albumin 45 g/L" and "Albumin 4.5 g/dL": one value in two units
        if len(seen) > 1:
            conflicts.append({"item": key, "values": [f"{r['item']} {r.get('value')} {r.get('unit') or ''}".strip() for r in rs]})
        else:
            keep.append(rs[0])
    order = {id(r): i for i, r in enumerate(rows)}
    return sorted(keep, key=lambda r: order[id(r)]), conflicts


def _row_problems(*results: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out, seen = [], set()
    for r in results:
        for p in (r or {}).get("problems") or []:
            if p.get("message_zh") not in seen:
                seen.add(p.get("message_zh"))
                out.append(p)
    return out


def _is_omics_text(text: str, lib: Optional[Library] = None) -> bool:
    return looks_like_omics(text, panel.parse_panel(text[:MAX_TEXT]), lib) if len(text) <= MAX_TEXT else True


def assess(lib: Library, payload: Dict[str, Any], budget_seconds: float = 30.0) -> Dict[str, Any]:
    start = time.monotonic()
    payload = validate(payload)
    notes: List[str] = []
    text = store.resolve(payload) if (payload.get("panel_text") or payload.get("panel_ref")) else None
    if text is not None and len(text) > MAX_OMICS_TEXT:
        raise LKError("the text is too long to scan; pass the measurements instead", "bad_input", 3)
    if text is not None and payload.get("measurements"):
        notes.append("both panel_text and measurements were given: the text was read and measurements were ignored; "
                     "pass one of them")
    given_people = payload.get("people")
    if given_people is not None and text is not None:
        notes.append("both people and panel_text were given: people was used and the text was not read; pass one of them")
        text = None
    long_text = text is not None and len(text) > MAX_TEXT  # only omics profiles are read from very long text
    name_map = payload.get("name_map") or {}
    omics_text = False
    omics_people: List[Dict[str, Any]] = []   # explicit people whose text is an omics profile
    few_cpgs = 0
    if given_people is not None:
        people = []
        for given, parsed in zip(given_people, panel.parse_people(given_people)):
            if _is_omics_text(given["text"], lib):
                omics_people.append({"label": parsed["label"], "text": given["text"]})
                part = lab_part(parsed, True)
                if part["rows"]:
                    people.append(part)
            else:
                people.append(lab_part(parsed, False))
                few_cpgs += cpgs_with_values(given["text"])
    elif long_text:
        people = []
    elif text is not None:
        parsed = panel.parse_panel(text)
        omics_text = looks_like_omics(text, parsed, lib)
        people = [lab_part(p, omics_text) for p in parsed]
        if omics_text:  # gene, protein and CpG values are not lab rows; lab rows next to them are still read
            people = [p for p in people if p["rows"]]
        else:
            few_cpgs = cpgs_with_values(text)
    elif payload.get("measurements"):
        people = [{"label": None, "age": None, "sex": None, "rows": payload["measurements"]}]
    else:
        raise LKError("give panel_text, panel_ref, people or measurements", "bad_input", 3)
    if text is not None and not long_text and not omics_text and not any(p["rows"] for p in people):
        n_prot = len(proteome.parse_npx(lib, text))
        if 5 <= n_prot < proteome.MIN_PROTEINS:
            notes.append(f"{n_prot} Olink protein value(s) read: too few for a protein age (at least {proteome.MIN_PROTEINS} proteins are "
                         "needed to judge the NPX scale, and the model's age sensitivity needs many more), so not used")
    if few_cpgs:
        notes.append(f"{few_cpgs} CpG value(s) read: too few for a methylation age (at least 5 CpGs with values) and not lab "
                     "values, so not used")
    methyl = (text is not None and dnam_age.looks_like_methylation(text)) or any(
        dnam_age.looks_like_methylation(p["text"]) for p in omics_people)
    # how many people the input describes, lab and omics alike: a global age, sex or background is applied only when
    # there is exactly one (a lab person next to a methylation person is two people)
    marked_labels: List[str] = []
    if given_people is not None:
        n_total = len(given_people)
    elif text is not None and not long_text:
        marked = panel.split_people(text)
        marked_labels = [str(m["label"]) for m in marked if m["label"] is not None]
        n_total = max(len(people), len(marked) if marked[0]["label"] is not None else 1,
                      2 if (omics_text or methyl) and compare.looks_pairwise_omics(text) else 1)
    else:
        n_total = max(1, len(people))
    include_reference = payload.get("include_reference") or "auto"
    library_models = payload.get("library_models") or "auto"
    if n_total > 1 and any(payload.get(k) is not None for k in ("age", "sex", "background")):
        given = ", ".join(k for k in ("age", "sex", "background") if payload.get(k) is not None)
        names = ([str(p["label"]) for p in people if p.get("label") is not None] + [str(p["label"]) for p in omics_people]
                 + marked_labels)
        names = list(dict.fromkeys(names))
        notes.append(f"{given} given without a person label while the input describes {n_total} people"
                     + (f" ({', '.join(names)})" if names else "") + ": not applied to anyone. Give them per person "
                     "(person_facts, or --age LABEL:60 on the command line)")
    known_labels = {panel.label_key(p.get("label")) for p in people if p.get("label") is not None}
    known_labels |= {panel.label_key(p["label"]) for p in omics_people}
    if text is not None and not long_text:
        known_labels |= {panel.label_key(m["label"]) for m in panel.split_people(text) if m["label"] is not None}
    for label in payload.get("person_facts") or {}:
        if n_total > 1 and panel.label_key(label) not in known_labels:
            notes.append(f"person_facts for {label!r}: no person with that label in the text "
                         f"({', '.join(sorted(str(p.get('label')) for p in people)) or 'none'}); not applied")
    from .methods import methods as list_methods
    out_people, not_run = [], []
    v2_raw: List[Dict[str, Any]] = []
    for person in people:
        facts = _facts_for(payload, person.get("label"), n_total == 1)
        person = dict(person)
        who = f"person {person['label']}" if person.get("label") else "the person"
        if facts.get("age") is not None:
            if person.get("age") is not None and abs(float(person["age"]) - float(facts["age"])) >= 1:
                notes.append(f"{who}: age given as {facts['age']:g} but the text says {person['age']:g}; used {facts['age']:g}")
            person["age"] = float(facts["age"])
        if facts.get("sex"):
            if person.get("sex") and person["sex"] != facts["sex"]:
                notes.append(f"{who}: sex given as {facts['sex']} but the text says {person['sex']}; used {facts['sex']}")
            person["sex"] = facts["sex"]
        person["sex"] = aliases.norm_sex(person.get("sex"))
        rows = [{**r, "item": name_map.get(r["item"], r["item"])} for r in person["rows"]]
        rows, conflicts = split_conflicts(rows)
        rows = aliases.derive_lymphocyte_pct(rows)  # an absolute lymphocyte count with a WBC -> the percentage
        names = [r["item"] for r in rows]
        english = {n: aliases.analyte_of(n) for n in names}
        have = names + [a for a in english.values() if a] + [n for a in english.values() if a for n in aliases.ANALYTES[a]["lib"][:2]]
        have += ["age"] if person.get("age") is not None else []
        have += ["sex"] if person.get("sex") else []
        listed = list_methods(lib, have=have)["methods"] if names else []
        complete = [m["name"] for m in listed if m.get("complete") and m.get("status") == "runnable"]
        results = []
        for name in complete:
            left = budget_seconds - (time.monotonic() - start)
            if left < 1.5:
                not_run.append({"person": person["label"], "method": name, "reason": "time budget"})
                continue
            results.append(_published(lib, name, person, rows, timeout=max(2, int(left))))
        lab_v2 = surv_v2 = None
        if library_models == "never":
            pass
        elif person.get("age") is None and rows:
            lab_v2 = _lab_age_v2(lib, person, rows, payload.get("bands"))
        elif person.get("age") is not None:
            surv_v2 = _survival_v2(lib, person, rows, _merged_background(person, facts), payload.get("bands"))
        v2_raw.append({"lab": lab_v2, "surv": surv_v2, "person": person, "rows": rows})
        ref = None
        v2_ok = lab_v2 is not None and lab_v2.get("status") == "ok"
        if include_reference == "always" or (include_reference == "auto" and person.get("age") is None and not v2_ok):
            ref = _reference(lib, person, rows, payload.get("bands"))
        unmatched = [n for n in names if english.get(n) is None and reference.analyte_for(n) is None
                     and clinical_v2.feature_for(n) is None and not any(n in (r.get("uses") or []) for r in listed)]
        out_people.append({"label": person["label"], "age": person.get("age"), "sex": person.get("sex"),
                           "values_read": len(rows), "published": results, "reference_estimate": ref,
                           "lab_age_v2": _strip(lab_v2), "survival_v2": _strip(surv_v2),
                           "conflicts": conflicts, "problems": _row_problems(lab_v2, surv_v2),
                           "unmatched": list(dict.fromkeys(unmatched))})
    if len(people) == 1 and len(out_people[0]["conflicts"]) >= 3:
        notes.append(f"{len(out_people[0]['conflicts'])} items appear with different values: the text may describe several "
                     "people. Mark each person (A:, B:, Participant A:) or pass people=[{label, text}]")
    pair, omics, methylation = None, [], None
    try:
        two = None
        if len(omics_people) == 2:
            two = compare.read_two(None, omics_people)
        elif text is not None:
            two = compare.read_two(text)
        pair, two_omics = _two_profiles(lib, two, payload, methyl)
    except LKError as exc:  # a missing omics reference must not stop the lab results
        two_omics = [{"kind": "omics", "status": "error", "message": str(exc)}]
    if two_omics is not None:
        omics = two_omics
    if pair is None and two_omics is None:
        singles: List[Dict[str, Any]] = []
        if omics_people:
            singles = omics_people
        elif text is not None:
            marked = panel.split_people(text) if (methyl or omics_text) and len(text) <= MAX_TEXT else []
            singles = ([{"label": m["label"], "text": m["text"]} for m in marked] if len(marked) >= 2
                       else [{"label": None, "text": text}])
        methylation = []
        for one in singles:
            if dnam_age.looks_like_methylation(one["text"]):
                methylation.extend(_methylation_single(lib, one["label"], one["text"], payload))
            else:
                try:
                    omics.extend(_omics(lib, one["text"], payload, one["label"],
                                        explain=bool(omics_people) or omics_text or bool(payload.get("tissue"))))
                except LKError as exc:
                    omics.append({"kind": "omics", "label": one["label"], "status": "error", "message": str(exc)})
        methylation = methylation or None
    meth_ok = bool(methylation) and any(m.get("status") == "ok" for m in methylation)
    if payload.get("prior_age") not in (None, "", []) and not methylation:
        what = [w for w, on in (("the two-sample comparison", pair is not None or any(str(o.get("kind", "")).endswith("_pair") for o in omics)),
                                ("protein age", any(o.get("kind") == "proteome" for o in omics)),
                                ("expression age", any(o.get("kind") == "transcriptome" for o in omics)),
                                ("lab values", any(p["values_read"] for p in out_people))) if on]
        notes.append("prior_age is used only for one methylation sample's age posterior; not used here"
                     + (f" ({', '.join(what)})" if what else ""))
    pair_v2 = _pair_v2(lib, v2_raw, out_people, payload.get("bands")) if len(v2_raw) == 2 and library_models != "never" else None
    if max(n_total, len(v2_raw)) > 2:
        notes.append(f"{max(n_total, len(v2_raw))} people: no pairwise comparison is made for three or more people; to compare "
                     "two of them, call assess with just those two (people=[{label, text}, {label, text}])")
    elif n_total == 2 and pair is None and pair_v2 is None and not any(o.get("kind", "").endswith("_pair") for o in omics):
        kinds: Dict[str, set] = {}
        for p in out_people:
            if p.get("values_read"):
                kinds.setdefault(str(p["label"]), set()).add("lab values")
        for m in methylation or []:
            kinds.setdefault(str(m.get("label")), set()).add("methylation")
        for o in omics:
            if o.get("kind") in ("transcriptome", "proteome"):
                kinds.setdefault(str(o.get("label")), set()).add({"transcriptome": "expression", "proteome": "Olink proteins"}[o["kind"]])
        if len(kinds) == 2:
            (la, ka), (lb, kb) = kinds.items()
            if not ka & kb:
                notes.append(f"{la} has {', '.join(sorted(ka))} and {lb} has {', '.join(sorted(kb))}: different kinds of data, so "
                             "the two are not compared; each result stands on its own")
    computed = (any(any(ok(r) for r in p["published"]) or ok(p["reference_estimate"]) or ok(p["lab_age_v2"])
                    or ok(p["survival_v2"]) for p in out_people)
                or ok(pair) or ok(pair_v2) or meth_ok or any(ok(x) for x in omics))
    result = {"schema": SCHEMA, "status": "ok" if computed else "nothing_computed",
              "people": out_people, "pair": pair, "pair_v2": pair_v2, "methylation": methylation, "omics": omics, "not_run": not_run,
              "notes": notes, **({"omics_text": True} if omics_text else {}), **lib.stamp()}
    result["brief"] = brief(result)
    return result


def _conflict_entry(kind: str, label: Optional[str], text: str) -> Optional[Dict[str, Any]]:
    """One person's omics text that lists the same id with different values: refused, with what to do instead."""
    clash = panel.conflicting_ids(text)
    if not clash:
        return None
    shown = "; ".join(f"{c['id']} {', '.join(f'{v:g}' for v in c['values'])}" for c in clash[:3])
    return {"kind": kind, "label": label, "status": "input_problem", "conflicting_ids": clash[:20],
            "message_zh": f"同一份样本里有 {len(clash)} 个编号出现了不同数值（{shown}）：很可能是两个人的数据连在一起，"
                          "没有计算。请用 people=[{label, text}] 把每个人分开传入。"}


def _methylation_single(lib: Library, label: Optional[str], text: str, payload: Dict[str, Any]) -> List[Dict[str, Any]]:
    clash = _conflict_entry("methylation", label, text)
    if clash:
        return [{k: v for k, v in clash.items() if k != "kind"}]
    out = dnam_age.estimate(lib, dnam_age.parse_values(text), payload.get("prior_age"), payload.get("bands"))
    return [{"label": label, **m} for m in methylation_summary(out)]


def _survival_pair_check(sa: Dict[str, Any], sb: Dict[str, Any]) -> Dict[str, Any]:
    """The held-out check that matches this comparison: with history when both people's background was given, and the
    record for pairs whose ages differ as much as these two (both known to have died / one may still be alive)."""
    both = all(((x.get("outputs") or {}).get("n_background_known") or 0) > 0 for x in (sa, sb))
    setting = "with history" if both else "without history"
    ck = clinical_v2.SURVIVAL_PAIR_CHECK
    out = {"held_out": ck["held_out"], "setting": setting, "age_sex_only_concordance": ck["age_sex_only_concordance"], **ck[setting]}
    ages = [x.get("_age") for x in (sa, sb)]
    if all(isinstance(a, (int, float)) for a in ages):
        gap = abs(ages[0] - ages[1])
        st = clinical_v2.age_gap_stratum(gap)
        g = clinical_v2.SURVIVAL_PAIR_CHECK_BY_GAP
        out["by_age_gap"] = {"age_gap_years": round(gap, 1), "stratum": st, "held_out": g["held_out"],
                             "both died": g["both died"][st], "order known": g["order known"][st]}
    return out


def _pair_v2(lib: Library, v2_raw: List[Dict[str, Any]], out_people: List[Dict[str, Any]], bands: Any) -> Optional[Dict[str, Any]]:
    """Two people: from both survival curves when both ages are known, otherwise from what the labs look like. Every
    probability is keyed by the people's real labels."""
    a, b = v2_raw
    la, lb = [str(p["label"]) if p["label"] is not None else str(i + 1) for i, p in enumerate(out_people)]
    if all(x["surv"] and x["surv"].get("status") == "ok" for x in (a, b)):
        cs = clinical_v2.compare_survival(a["surv"], b["surv"])
        p_long, p_old = cs["p_A_survives_longer_from_now"], cs["p_A_dies_at_older_age"]
        return {"method": "survival-v2 pairwise", "tier": "library_reference", "status": "ok", "people": [la, lb],
                "p_survives_longer_from_now_by_label": {la: p_long, lb: round(1 - p_long, 3)},
                "p_dies_at_older_age_by_label": {la: p_old, lb: round(1 - p_old, 3)}, "how": cs["how"],
                "check": _survival_pair_check(a["surv"], b["surv"])}
    labs = []
    for x in (a, b):  # a person whose age is known still has a lab age distribution for the comparison
        lab = x["lab"] if ok(x["lab"]) else (_lab_age_v2(lib, x["person"], x["rows"], bands) if x["rows"] else None)
        labs.append(lab)
    if not all(ok(x) for x in labs):
        why = [f"{lab}: {(x or {}).get('reason_zh') or (x or {}).get('message') or 'no lab values'}"
               for lab, x in zip((la, lb), labs) if not ok(x)]
        return {"method": "lab-age-v2 pairwise", "tier": "library_reference", "people": [la, lb],
                "status": "not_computed", "reason": "; ".join(why)}
    # the 18..110 grid: the "80 and over" mass spread by the population distribution above 80 (not cut at 80)
    grids = [clinical_v2.extend_tail(lib, lab["distribution"]["p"], x["person"].get("sex")) for lab, x in zip(labs, (a, b))]
    pa = clinical_v2.p_older(grids[0][1], grids[1][1])
    out = {"method": "lab-age-v2 pairwise", "tier": "library_reference", "status": "ok", "people": [la, lb],
           "p_older_by_label": {la: round(pa, 3), lb: round(1 - pa, 3)},
           "how": "from the two lab age distributions over 18-110 (80 and over spread by the population distribution), "
                  "taken as independent; ties count half", "check": clinical_v2.PAIR_CHECK}
    if _near_half(pa):
        out["near_equal_zh"] = f"两人的化验年龄分布几乎相同，倾向任一方，把握很低（P={round(pa, 3)}）"
    known = [(lab, x["person"].get("age"), i) for i, (lab, x) in enumerate(zip((la, lb), (a, b))) if x["person"].get("age") is not None]
    if len(known) == 1:
        (klab, kage, k), = known
        other = 1 - k
        olab = (la, lb)[other]
        ages, dist = grids[other]
        tot = sum(dist) or 1.0
        p_older = (sum(p for age, p in zip(ages, dist) if age > kage) + 0.5 * sum(p for age, p in zip(ages, dist) if age == kage)) / tot
        out["known_age"] = {"person": klab, "age": kage, "other": olab,
                            "p_older_by_label": {olab: round(p_older, 3), klab: round(1 - p_older, 3)},
                            "how": f"{olab}'s lab age distribution over 18-110 against {klab}'s stated age"}
    return out


def ok(r: Optional[Dict[str, Any]]) -> bool:
    return bool(r) and r.get("status") == "ok"


def _strip(r: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if r is None:
        return None
    r = clinical_v2.public(r)
    return r


def _pct(x: Any) -> str:
    return f"{round(float(x) * 100)}%" if isinstance(x, (int, float)) else str(x)


def _under_ages(la: Dict[str, Any]) -> List[Tuple[int, float]]:
    """[(age, P(younger than age))] at the model's 5-year bin edges, from the 18..80(+) distribution (kept for callers;
    the brief gives the bins themselves)."""
    d = (la.get("distribution") or {})
    p = d.get("p") or []
    lo = (d.get("ages") or [18])[0]
    if not p:
        return []
    tot = sum(p) or 1.0
    edges = [a for a in (d.get("bin_edges") or []) if a > lo]
    return [(a, sum(p[: a - lo]) / tot) for a in edges]


def _bucket(p: float, right_by: Dict[str, float]) -> Tuple[str, float]:
    """The held-out bucket ("0.7-0.8") holding max(p, 1-p), and its share right."""
    c = max(p, 1 - p)
    for k, v in right_by.items():
        lo, hi = (float(x) for x in k.split("-"))
        if lo <= c < hi or (hi >= 1.0 and c >= lo):
            return k, v
    k = next(iter(right_by))
    return k, right_by[k]


def _brief_v2(p: Dict[str, Any], needs: List[str], single: bool = True) -> List[str]:
    lines = []
    who = f"person {p['label']}" if p.get("label") else "the person"
    la = p.get("lab_age_v2")
    if ok(la):
        o, acc = la["outputs"], la.get("accuracy") or {}
        bc = acc.get("band_check") or {}
        lines.append(f"  - lab age v2 [fitted by this library on NHANES 2003-2016, not a published method, {NOT_CN_VALIDATED}; "
                     f"held-out mean error {acc.get('mae_years')} y with {acc.get('basis')}, 90% interval coverage "
                     f"{acc.get('coverage_90')}]: looks like {o['age_estimate']} y (the mean of its age distribution; 90% interval "
                     f"{o['interval_90'][0]}-{o['interval_90'][1]}; {o['n_values_used']} values)")
        if single and o.get("bands_requested"):   # with two people the pair line is the reading
            lines.append("    probability of each band asked (the model's probabilities, calibrated on its training years): "
                         + ", ".join(f"{b} {_pct(v)}" for b, v in o["band_probability"].items())
                         + f"; highest {o.get('most_likely_band')}" + (f"; {o['bands_note']}" if o.get("bands_note") else ""))
        elif single and o.get("bin_probability"):
            lines.append("    probability of each age (the model's own 5-year bins; calibrated on its training years): "
                         + ", ".join(f"{b} {float(v) * 100:.1f}%" for b, v in o["bin_probability"].items())
                         + ". For any age band add its bins (a band a-b holds ages a up to b; ages shared by two bands go "
                           "to the higher one); the band with the largest total is the model's answer"
                         + ("; 80+ is spread over 80-110 by the population age distribution above 80 (training ages were "
                            "top-coded at 80)" if (o.get("p_80_and_over") or 0) >= 0.05 else ""))
        if single and bc.get("15-year"):
            lines.append(f"    check on held-out people ({bc.get('held_out')}, {bc.get('basis')}): the band with the highest "
                         f"probability was right {_pct(bc['15-year']['accuracy'])} of the time with 15-year bands and "
                         f"{_pct(bc['10-year']['accuracy'])} with 10-year bands (one band at random: "
                         f"{_pct(bc['15-year']['chance'])} and {_pct(bc['10-year']['chance'])}). The mean age above is pulled "
                         "toward the middle, as any estimate from noisy values is; the bin probabilities already allow for "
                         "that, so do not pick a band by where the mean falls and do not shift the bins for it. A modest "
                         "signal: weigh it with what the rest of the prompt tells you.")
        unseen = [n for n in dict.fromkeys(la.get("not_modelled") or []) if n not in (p.get("unmatched") or [])]
        if unseen:
            lines.append(f"    given but not in this model: {', '.join(unseen)} (it did not see them; weigh them yourself)")
    elif la and la.get("status") == "abstained":
        lines.append(f"  - lab age v2: not estimated ({la.get('reason_zh')})")
    elif la and la.get("status") == "input_problem":
        needs.append(f"{who}: lab age v2 not computed ({la.get('message')}); fix that and call assess again")
    sv = p.get("survival_v2")
    if ok(sv):
        o = sv["outputs"]
        mc = sv.get("model_card") or {}
        lines.append(f"  - survival v2 [fitted by this library on NHANES 2003-2018 with death follow-up, not a published method, "
                     f"{NOT_CN_VALIDATED}; held-out C index {((mc.get('held_out_c_index') or {}).get('v2_full'))}]: alive in 5/10/15/20 y "
                     + "/".join(_pct(o["survival_probability"][k]) for k in ("5", "10", "15", "20"))
                     + " (same age and sex average " + "/".join(_pct(o["population_survival_same_age_sex"][k]) for k in ("5", "10", "15", "20")) + ")")
        lines.append("    years until death, all outcomes (an open last band also holds everyone still alive then): "
                     + ", ".join(f"{b} {_pct(v)} ({o['likelihood_ratio'][b]} times the same-age, same-sex average)"
                                 for b, v in o["band_probability"].items()))
        cd = o.get("if_dies_within") or {}
        if cd.get("band_probability"):
            chk = cd.get("check") or {}
            lines.append(f"    if death comes within {cd['horizon_years']:g} y (P {_pct(cd['p_dies_within'])}), when: "
                         + ", ".join(f"{b} {_pct(v)} (same-age, same-sex {_pct(cd['population_band_probability'][b])})"
                                     for b, v in cd["band_probability"].items())
                         + ". Use this line when death is taken as given (how long someone who died survived; if it happens, "
                           "when); the line above for how long someone will live from now. Weak signal: on "
                         + f"{chk.get('cohort', 'held-out decedents')} its highest band was right for "
                         + f"{chk.get('balanced_accuracy_of_highest_band')} balanced accuracy over {chk.get('bands')} "
                         + f"(chance {chk.get('chance')})"
                         + (f"; it named the last band for {_pct(chk['highest_is_last_band_share'])} of them against a true "
                            f"{_pct(chk['true_last_band_share'])} (their follow-up ended by {chk.get('follow_up_max_years'):g} y, "
                            f"before the {cd['horizon_years']:g}-y horizon here), so it over-calls the last band; what the labs "
                            "add is the gap from the same-age, same-sex share in brackets"
                            if chk.get("highest_is_last_band_share") is not None else "")
                         + (f"; age and sex alone (the same-age, same-sex shares) gave {chk['age_sex_only_balanced_accuracy']}"
                            if chk.get("age_sex_only_balanced_accuracy") is not None else "")
                         + ". Weigh it with the history and medicines the model did not see.")
        if (o.get("bands_total_probability") or 1) < 0.995:
            lines.append(f"    the bands cover {_pct(o['bands_total_probability'])} of the survival distribution; the rest lies outside them")
        used = sv.get("background_used") or {}
        if not used:
            needs.append(f"{who}: survival v2 found no history, medicines, schooling or smoking it could read in the text (it "
                         "took the average for the same age, sex and labs); if the prompt states them, call assess with "
                         "background {conditions, medications, smoking, self_rated_health, activity_limited}")
        from_text = sorted(k for k, v in used.items() if "[read from the text]" in str(v))
        if from_text:
            yes = [k for k in from_text if str(used[k]).startswith("given (") and k != "rx_count"]
            lines.append("    read from the text and used: " + (", ".join(yes) if yes else "no modelled condition or medicine class")
                         + ("; number of medicines listed" if "rx_count" in from_text else "")
                         + "; every other modelled condition and medicine class "
                         + ("as written (absent when the list names it not)" if any("taken as" in str(used[k]) for k in from_text)
                            else "unknown (imputed)")
                         + ". No further call is needed for these.")
        for k in ("conditions", "medications"):
            if k in used:
                lines.append(f"    {k}: {used[k]}")
        for a in sv.get("background_assumptions_zh") or []:
            lines.append(f"    assumption: {a}")
    elif sv and sv.get("status") == "abstained":
        lines.append(f"  - survival v2: not computed ({sv.get('reason_zh')})")
        if "性别" in str(sv.get("reason_zh")):
            needs.append(f"{who}: survival v2 needs the sex; call assess with sex (or person_facts / --sex {p.get('label') or ''}"
                         f"{':' if p.get('label') else ''}male|female)")
    elif sv and sv.get("status") == "input_problem":
        needs.append(f"{who}: survival v2 not computed ({sv.get('message')}); fix that and call assess again")
    return lines


def _pair_entry(got: Dict[str, Any]) -> Dict[str, Any]:
    pair = {"method": got.get("method"), "tier": "library_reference", "status": "ok", "label_zh": got.get("label_zh"), "modality": got.get("modality"),
            "labels": got.get("labels"), "reference": got.get("reference"), "readouts": got.get("outputs"),
            "accuracy": got.get("independent_check")}
    for k in ("organage_difference", "age_posterior"):
        if got.get(k):
            pair[k] = got[k]
    ro = dict(pair.get("readouts") or {})
    p = ro.get("p_A_older", ro.get("weighted_share_for_A_older"))
    if _near_half(p):  # identical or constant profiles: no side is named as the older one
        ro.update({"looks_older": "either", "looks_older_label": None, "near_equal": True,
                   "near_equal_zh": f"两份几乎相同，倾向任一方，把握很低（P={p}）"})
        pair["readouts"] = ro
    return pair


def _two_profiles(lib: Library, two: Optional[Dict[str, Any]], payload: Dict[str, Any], methyl: bool):
    """(pair, omics entries) for two profiles side by side, or (None, None) when the text does not hold two omics
    profiles. Protein and methylation comparisons go to `pair`; expression to `omics` with each profile's age band."""
    if not two:
        return None, None
    if two["layout"] != "blocks":  # a table or inline pairs: only when the names are omics features, not lab items
        names = two.get("names") or list(two.get("pairs") or {})
        if len(names) < 10 or compare.omics_share(lib, names[:5000]) < 0.5:
            return None, None
    if two.get("status") == "too_many_columns":
        return None, [{"kind": "omics_pair", "status": "input_problem",
                       "message_zh": f"表格里每行有 {two['columns']} 列数值；一次只比较两份，请用 people 分别传入。"}]
    tissue, bands = payload.get("tissue"), payload.get("bands")
    modality = compare.decide_modality(lib, two, payload.get("modality"), tissue)
    if modality == "methylation" and not methyl and two["layout"] == "blocks":
        return None, None
    if modality == "transcriptomics":
        pa, pb = compare.tx_profiles(lib, two)
        if not all(p.get("kind") in ("bins", "ranked", "bins_unordered") or len(p.get("values") or {}) >= 10 for p in (pa, pb)):
            return None, None
        out = [{"kind": "transcriptome_pair", **compare.compare_two_profiles(lib, two, "transcriptomics", tissue, bands)}]
        for lab, p in zip(two["labels"], (pa, pb)):
            out.append({"kind": "transcriptome", "label": lab, **transcriptome.estimate(lib, p, tissue, bands, payload.get("value_scale"))})
        return None, out
    pairs = compare.pairs_of(lib, two, modality)
    if modality == "proteomics" and two["layout"] == "blocks":
        named = sum(1 for k in pairs if proteome.norm_name(lib, k))
        if named < 5 or named < 0.5 * len(pairs):  # e.g. two lab panels: not protein profiles
            return None, None
    got = compare.compare_two_profiles(lib, two, modality, tissue, bands)
    if got.get("status") != "ok":
        if not pairs:
            return None, None
        entry = {"kind": f"{modality}_pair", **got}
        if not entry.get("message_zh"):
            entry["message_zh"] = (f"两份谱共有 {len(pairs)} 项，其中能在年龄方向表里找到的不足 5 项，没有比较；"
                                   "需要更多两份都有的位点或蛋白。")
        return None, [entry]
    out = []
    if modality == "proteomics":
        for i, lab in enumerate(two["labels"]):
            vals = {k: v[i] for k, v in pairs.items()}
            if len(vals) >= proteome.MIN_PROTEINS:
                out.append({"kind": "proteome", "label": lab, **proteome.protein_age(lib, vals, payload.get("protein_scale"), bands)})
    return _pair_entry(got), out


def _omics(lib: Library, text: str, payload: Dict[str, Any], label: Optional[str] = None, explain: bool = False) -> List[Dict[str, Any]]:
    """One expression or Olink profile found in the text (structure only). With `explain` (the text is an omics
    profile), a profile that cannot be read still gets an entry saying why."""
    out: List[Dict[str, Any]] = []
    tissue, bands = payload.get("tissue"), payload.get("bands")
    profile = transcriptome.parse_profile(lib, text)
    prot = proteome.parse_npx(lib, text)
    n_gene = len(profile.get("values") or {})
    # genes in a binned or ranked profile count too: an expression profile written as bins has thousands of genes and
    # only its top bin with numbers, which must not make it look like an Olink list
    listed = len({x for b in (profile.get("bins") or []) for x in b} | {x for x in (profile.get("ranked") or []) if x})
    olink = len(prot) >= proteome.MIN_PROTEINS and len(prot) >= 0.6 * max(n_gene, listed, 1)
    modality = payload.get("modality") or ("transcriptomics" if tissue else "proteomics" if olink else None)
    readable = profile.get("kind") in ("values", "bins", "ranked", "bins_unordered")
    if modality != "proteomics" and (readable or (explain and modality == "transcriptomics" and n_gene)):
        clash = _conflict_entry("transcriptome", label, text)
        if clash:
            return [clash]
        out.append({"kind": "transcriptome", "label": label, **transcriptome.estimate(lib, profile, tissue, bands, payload.get("value_scale"))})
        return out
    if modality == "proteomics" and len(prot) >= proteome.MIN_PROTEINS:
        clash = _conflict_entry("proteome", label, text)
        if clash:
            return [clash]
        out.append({"kind": "proteome", "label": label, **proteome.protein_age(lib, prot, payload.get("protein_scale"), bands)})
        return out
    if explain:
        why = (f"能识别的基因 {n_gene} 个、Olink 蛋白 {len(prot)} 个，" +
               ("不够组成表达谱（基因+数值至少 50 个，或按表达量分档/排序的基因名单）" if modality == "transcriptomics" else
                f"蛋白不足 {proteome.MIN_PROTEINS} 个；若是表达谱，需要给出组织（tissue）"))
        out.append({"kind": "omics", "label": label, "status": "not_computed", "message_zh": why + "；没有计算。"})
    return out


def methylation_summary(out: Dict[str, Any]) -> List[Dict[str, Any]]:
    """One entry per methylation sample: the age posterior, what was read, and the model card."""
    items = out["people"] if out.get("status") == "per_person" else [{"label": None, **out}]
    keep = ("label", "method", "tier", "label_zh", "evidence_level", "status", "outputs", "input", "message_zh", "caveats_zh",
            "summary_zh", "model_card")
    return [{k: it.get(k) for k in keep if it.get(k) is not None} for it in items]


# How the host states its answer. Hosts were seen concluding one person or option in the first sentence and writing the
# other one's letter alone on the last line, after a long explanation that ended on the other person's values. Writing
# the answer once at the top, with what it stands for, and copying it to the last line keeps the two the same.
ANSWER_RULE = ("Always give one best answer. In your final reply (after any tool calls), begin with the answer in the format the "
               "question sets (for example one option letter or a number) followed by what it stands for (which person, "
               "option or value), then give your reasoning, and end with that same answer, exactly in the question's format, "
               "alone on the last line. Copy the last line from your first line; do not decide it anew after the reasoning.")


def brief(result: Dict[str, Any]) -> Optional[str]:
    """A short plain-text digest for a model's context, or None when there is nothing to say.

    It opens with "already computed" only when something was computed; what still needs a call (and with which
    parameter) is listed at the end."""
    lines: List[str] = []
    needs: List[str] = []
    for p in result["people"]:
        who = f"Person {p['label']}" if p["label"] else "The person"
        known = ", ".join(x for x in ([f"{p['age']:g} y" if isinstance(p.get("age"), (int, float)) else None, p.get("sex")]) if x)
        body = []
        for r in p["published"]:
            paper = r.get("paper") or {}
            src = " ".join(str(paper[k]) for k in ("journal", "year") if paper.get(k)) or "paper in read_method"
            pop = r.get("population") or "see the paper"
            tag = f"developed in {pop}" + ("" if "Chinese" in pop else ", not validated in Chinese populations")
            if r.get("status") == "ok" and r.get("readouts"):
                vals = "; ".join(f"{k} {v['value']}{(' ' + v['unit']) if v.get('unit') else ''}" for k, v in list(r["readouts"].items())[:8])
                if r.get("reliability") == "too_many_missing":
                    body.append(f"  - {r['method']} [published method, {src}; {tag}]: TOO MANY INPUTS MISSING, for reference only, "
                                f"not a usable reading ({r.get('reliability_zh')}): {vals}")
                else:
                    body.append(f"  - {r['method']} [published method, {src}; {tag}]: {vals}")
                for n in r.get("notes") or []:
                    body.append(f"    note: {n}")
            elif r.get("status") in ("input_problem", "refused"):
                needs.append(f"{who}: {r['method']} not computed ({r.get('message_zh') or r.get('message')})")
        ref = p.get("reference_estimate")
        if ref:
            ro, acc = ref["readouts"], ref.get("accuracy") or {}
            line = f"  - reference age estimate [fitted by this library on public data, not a published method, {NOT_CN_VALIDATED}"
            line += f"; held-out mean error {acc['mae_years']} y ({acc.get('basis_zh')})" if acc.get("mae_years") else ""
            line += "]: " + "; ".join(f"{k} {'-'.join(str(x) for x in v) if isinstance(v, list) else v}"
                                      for k, v in ro.items() if not isinstance(v, dict))
            if ref.get("band_probabilities"):
                line += "; band probabilities " + ", ".join(f"{b} {round(pr * 100)}%" for b, pr in ref["band_probabilities"].items())
            body.append(line)
        body.extend(_brief_v2(p, needs, single=len(result["people"]) == 1))
        for c in p.get("conflicts") or []:
            body.append(f"  - {c['item']} appears with different values ({'; '.join(c['values'][:4])}): not used by any method")
        for q in p.get("problems") or []:
            if q.get("kind") in ("unit_not_recognised", "unit_missing", "term_not_recognised"):
                needs.append(f"{who}: {q['message_zh']}")
        if body:
            lines.append(f"{who}{(' (' + known + ')') if known else ''}, {p['values_read']} values read:")
            lines.extend(body)
            if p["unmatched"]:
                lines.append(f"  - not used by any method here: {', '.join(p['unmatched'][:8])} (that is not a sign they carry no "
                             f"information: weigh them yourself; if a name is just spelled differently, map it with name_map)")
    pair = result.get("pair")
    if pair and pair.get("readouts"):
        ro = pair["readouts"]
        lab = pair.get("labels") or {"A": "A", "B": "B"}
        fused = (pair.get("age_posterior") or {}).get("p_A_older_fused") is not None
        p_a = ro.get("p_A_older")
        share = ro.get("weighted_share_for_A_older")
        lean = (f"Leans to {ro.get('looks_older_label') or ro.get('looks_older')} looking older, confidence {ro.get('confidence')}"
                if not _near_half(p_a if p_a is not None else share) else
                "The two are almost the same: leans to either one, very low confidence")
        lines.append(f"Two {pair.get('modality') or 'omics'} profiles compared [age-direction vote, this library's method on published cohorts"
                     f"{'; for methylation fused with both age posteriors, weights validated on held-out series' if fused else ''}]: "
                     f"A = {_where(lab, 'A')}, B = {_where(lab, 'B')}. {lean} (weighted share for A older {share}"
                     f"{', P(A older) ' + str(p_a) if p_a is not None else ''}, "
                     f"{ro.get('features_used')} features used{', few strongly age-related features' if ro.get('low_confidence') else ''})"
                     + (f"; {compare.VOTE_CHECK[pair.get('modality')]}" if pair.get("modality") in compare.VOTE_CHECK else "") + ".")
        mc = (compare.methylation_pair_check(ro.get("features_given"), ro.get("confidence"))
              if pair.get("modality") == "methylation" and not _near_half(p_a if p_a is not None else share) else None)
        if mc:
            lines.append(f"  - {mc}")
        post = pair.get("age_posterior") or {}
        if post.get("status") == "ok":
            lines.append(f"  - age posteriors [library reference model on public blood series]: A {post['A']['age_estimate']} "
                         f"(90% {post['A']['interval_90'][0]}-{post['A']['interval_90'][1]}), B {post['B']['age_estimate']} "
                         f"(90% {post['B']['interval_90'][0]}-{post['B']['interval_90'][1]}); P(A older) from posteriors "
                         f"{post['p_A_older_posterior']}" + (f", fused with the vote {post['p_A_older_fused']}" if post.get("p_A_older_fused") is not None else ""))
        if pair.get("organage_difference"):
            od = pair["organage_difference"]
            lines.append(f"  - OrganAge on the difference [published model, {od.get('tier')}; non-commercial licence, research use only]: "
                         f"A minus B {od['years_a_minus_b']:+} y, P(A older) {od['p_a_older']}.")
    pv = result.get("pair_v2")
    if pv:
        la, lb = pv.get("people") or ["A", "B"]
        if pv.get("status") == "not_computed":
            needs.append(f"two-person comparison not computed: {pv.get('reason')}")
        elif pv.get("p_older_by_label"):
            p = pv["p_older_by_label"][la]
            ck = pv.get("check") or {}
            rb = ck.get("right_by_P_21_items") or {}
            w, pw = _likelier(pv["p_older_by_label"])
            lines.append(f"Two people compared [lab age v2; probabilities keyed by the labels as written]: " + (
                f"more likely older: {w} (P({w} older than {lb if w == la else la}) = {pw})." if w and not _near_half(p) else
                f"the two look almost the same, leaning to either one with very low confidence (P({la} looks older than {lb}) = {p}).")
                + (f" Held-out check ({ck.get('held_out')}, 21 items kept at random): P is calibrated; at P {_bucket(p, rb)[0]} the "
                   f"person it favours was the older one {round(_bucket(p, rb)[1] * 100)}% of the time." if rb else ""))
            ka = pv.get("known_age")
            if ka:
                kp = ka['p_older_by_label'][ka['other']]
                lines.append(f"  - {ka['person']}'s age is given ({ka['age']:g}); {ka['other']}'s is not: more likely older: "
                             f"{ka['other'] if kp > 0.5 else ka['person']} (P({ka['other']}'s labs look older than {ka['age']:g}) = {kp}).")
        elif pv.get("p_survives_longer_from_now_by_label"):
            lines.extend(_survival_pair_lines(pv, result["people"]))
    for m in result.get("methylation") or []:
        who = f"Methylation sample {m['label']}" if m.get("label") else "Methylation sample"
        inp = m.get("input") or {}
        if m.get("status") == "ok":
            o, card = m["outputs"], m.get("model_card") or {}
            ext = (card.get("external_validation") or {})
            wp, pr = o.get("with_prior"), o.get("prior") or {}
            lines.append(f"{who} [age posterior, fitted by this library on public whole-blood GEO series, not a published clock"
                         f"{'; corroborating evidence only' if m.get('evidence_level') == 'corroborating_only' else ''}]: "
                         f"estimate {o['age_estimate']} y, 90% interval {o['interval_90'][0]}-{o['interval_90'][1]} (no prior), "
                         f"{o['cpgs_used']} of {inp.get('cpgs_read')} CpGs used, values read as {(inp.get('scale') or {}).get('judged')}, "
                         f"{'informative' if o['informative'] else 'uninformative (interval nearly as wide as 0-110)'}"
                         + "; band probabilities " + ", ".join(f"{b} {round(pr_ * 100)}%" for b, pr_ in o["band_probability"].items() if pr_ >= 0.01)
                         + (f"; external check {ext.get('summary')}" if ext.get("summary") else "") + "."
                         + (f" Caveats: {m['summary_zh']}" if m.get("summary_zh") else "")
                         + (f" With the prior {pr['requested'][0]:g}-{pr['requested'][1]:g} (extra result, not the answer): "
                            f"{wp['age_estimate']} y (90% {wp['interval_90'][0]}-{wp['interval_90'][1]}); "
                            f"P(outside the prior without it) {wp['p_outside_prior']}." if wp else "")
                         + (" A prior from a fact about the population (not ranges listed in the question) may be given with "
                            "prior_age; it is reported as an extra result only." if not pr else ""))
        else:
            lines.append(f"{who}: age posterior not computed ({inp.get('cpgs_read', 0)} CpGs read, "
                         f"{inp.get('cpgs_matched', 0)} in the reference): {m.get('message_zh')}")
        if inp.get("input_form") == "extremes_only":
            lines.append(f"  - {who} lists only the sample's most and least methylated sites. This library's own model, fitted "
                         "on exactly this form within complete public arrays, did barely better than always guessing the median "
                         "age (numbers above), so the library gives no age for it; and how close the two ends sit to 0 and 1 "
                         "mostly reflects the array and its processing, so do not read age from the tightness of the ends. That "
                         "check covers this library's model only, not what you know about particular sites: use your own "
                         "reading of the sites, the tissue and the donor's description together, as your own judgment (a guess "
                         "of the typical donor's age is not a measurement either), give the most likely band or number, and "
                         "say that the confidence is low.")
    for o in result.get("omics") or []:
        lines.extend(_omics_lines(o, needs))
    notes = list(result.get("notes") or [])
    if not lines and not needs and not notes:
        return None
    computed = result.get("status") == "ok"
    ends_only = bool(result.get("methylation")) and all((m.get("input") or {}).get("input_form") == "extremes_only"
                                                        for m in result["methylation"]) and not result.get("people")
    pending = bool(needs) and not computed and not lines
    head = ("longevity plugin: already computed from the measurements in this prompt (only the results listed below)."
            if computed else
            "longevity plugin: the prompt has measurements that a method of the library can read, but it needs one more call "
            "first (below); nothing has been computed yet. Make that call, then answer."
            if pending else "longevity plugin: the prompt has measurements, but no method gave a result for them (why is below). "
                             "That is about the tools, not the question: answer it anyway with your best estimate from your own "
                             + ("knowledge and the rest of the question" if ends_only else "knowledge of these measurements")
                             + ", in the format the question asks for.")
    out = [head] + lines
    if notes:
        out += ["Notes:"] + [f"  - {n}" for n in notes]
    if needs:
        out += ["还需要调用（尚未计算） / Still needs a call (not computed yet):"] + [f"  - {n}" for n in dict.fromkeys(needs)]
        out.append("  先补这些调用再给最终答案 / Make these calls before the final answer, passing panel_ref and the facts the "
                   "prompt states (for example history, medicines and smoking as background). Skip one only when its facts are "
                   "not in the prompt or the call fails; then answer with the most likely case.")
    if computed:
        out.append("Use these numbers rather than judging the values by eye or recomputing by hand. Facts in the prompt that a "
                   "tool takes (history, medicines, smoking) belong in the call listed above, not in an adjustment by eye; "
                   "adjust by your own judgment only for what no tool takes (for example pregnancy). Weigh each result by the check "
                   "shown next to it: a method close to chance should not override what you know. Say which result you "
                   "relied on and its source, and say so if you set a result aside.")
    elif not pending:
        out.append("Nothing above is a reading. If the data type or a value was read wrongly (for example gene expression of "
                   "a named tissue read as plasma protein), call assess again with the right options (tissue, modality, "
                   "protein_scale, name_map); otherwise answer from your own knowledge, as an AI judgement.")
    out.append(ANSWER_RULE)
    return "\n".join(out)


def _zero_point_text(ro: Dict[str, Any]) -> str:
    """Values centred per protein: 0 is the average person of the cohort they were centred in, whose age one profile does
    not show. Say so, with the interval that assumes a known zero point and how to move the estimate."""
    zp = ro.get("zero_point") or {}
    if not zp or zp.get("known"):
        return ""
    a, b = zp["assumed_range"]
    k0, k1 = zp["interval_90_if_zero_point_known"]
    rel = zp["years_vs_zero_point"]
    return (f"Zero point unknown: the values sit near 0 per protein, i.e. centred within some cohort (or UK Biobank NPX), so 0 "
            f"stands for that cohort's average person and the estimate is only as right as the assumption that the cohort's mean "
            f"age is {zp['assumed_mean_age']:g} (UK Biobank). The 90% interval above allows that mean anywhere in {a}-{b} y "
            f"(SD {zp['sd_years_in_interval']} y; with a known zero point it would be {k0}-{k1}). If the question or what you "
            f"know about the cohort or samples gives their mean age M, the estimate is about M {rel:+g} y; otherwise keep "
            f"{ro['age_estimate']}.")


def _likelier(probs: Dict[str, float]) -> Tuple[Optional[str], float]:
    """(label with the higher probability, its probability); (None, p) when the two are within 0.01 of a half."""
    lab = max(probs, key=probs.get)
    return (None if _near_half(probs[lab]) else lab), probs[lab]


def _survival_check_text(ck: Optional[Dict[str, Any]], p: Any) -> str:
    """The held-out record of this comparison at this P, so that the host can weigh it against what the model did not see.

    For two people whose ages are known it is the record of pairs about as far apart in age, split by whether both are
    known to have died (then "survived longer after the examination" means "died later", and the model is much weaker
    than on random pairs) or one may still be alive. Which applies is for the host to read from the question."""
    if not isinstance(p, (int, float)):
        return ""
    gp = (ck or {}).get("by_age_gap")
    if gp:
        d, o = gp["both died"], gp["order known"]
        bd, rd = _bucket(float(p), d["right_by_P"])
        bo, ro = _bucket(float(p), o["right_by_P"])
        span = {"0-5": "5 y or less", "5-10": "5-10 y", "10+": "more than 10 y"}[gp["stratum"]]
        return (f". Held-out record (NHANES 2005-2006, held out of fitting; pairs whose ages differ by {span}, as here, "
                f"{gp['age_gap_years']:g} y; checked with history answers"
                + ("; this pair has none, which on random pairs changed agreement by under 0.01" if ck.get("setting") == "without history" else "")
                + f"): if both are known to have died, so that the "
                f"question is who died first, the person it favoured died later in {round(d['concordance'] * 100)}% of pairs "
                f"(2001-2002: {round(d['concordance_2001'] * 100)}%; age and sex alone {round(d['age_sex_only'] * 100)}%, "
                f"the younger one {round(d['younger_lives_longer'] * 100)}%), at P {bd}, as here, in {round(rd * 100)}%; "
                f"if one may still be alive, it was right in {round(o['concordance'] * 100)}% (age and sex alone "
                f"{round(o['age_sex_only'] * 100)}%), at P {bo} in {round(ro * 100)}%. This P is not calibrated for "
                "people who both died: read the record, not P, as the chance it is right")
    rb = (ck or {}).get("right_by_P") or {}
    if not rb:
        return ""
    band, right = _bucket(float(p), rb)
    return (f". Held-out check ({ck['held_out']}; {ck['setting']}): the person it favoured outlived the other in "
            f"{round(ck['concordance'] * 100)}% of pairs (age and sex alone: {round(ck['age_sex_only_concordance'] * 100)}%); "
            f"at P {band}, as here, in {round(right * 100)}%")


def _survival_pair_lines(pv: Dict[str, Any], people: List[Dict[str, Any]]) -> List[str]:
    """Two-person survival in words that name the person, one line per question it answers.

    Two different quantities: time from now until death (who survives longer after this examination) and age at death
    (who reaches the older age). With different ages they can point to different people; the line says which question
    each one answers, so neither is read as the other (an older person may reach an older age yet die sooner)."""
    la, lb = pv.get("people") or ["A", "B"]
    now, old = pv["p_survives_longer_from_now_by_label"], pv["p_dies_at_older_age_by_label"]
    w_now, p_now = _likelier(now)
    w_old, p_old = _likelier(old)
    out = ["Two people compared [survival v2, from both survival curves; probabilities keyed by the labels as written]:"]
    out.append("  - survival time from now (who lives longer after this examination, who is the less likely to die first): "
               + (f"{w_now} more likely, P({w_now} survives longer than {lb if w_now == la else la}) = {p_now}"
                  if w_now else f"almost even, leaning to either with very low confidence (P({la} survives longer) = {now[la]})")
               + _survival_check_text(pv.get("check"), now[la]))
    out.append("  - age at death (who reaches the older age; the person who is older now starts ahead): "
               + (f"{w_old} more likely, P({w_old} dies at an older age than {lb if w_old == la else la}) = {p_old}"
                  if w_old else f"almost even (P({la} dies at an older age) = {old[la]})"))
    if w_now and w_old and w_now != w_old:
        out.append("  - these two point to different people because the ages differ: a question about time after the examination, "
                   "death within some years or remaining life is answered by the first; one about lifespan or age at death by "
                   "the second")
    risk = {}
    for p in people:
        r = next((x for x in p.get("published") or [] if x.get("method") == "accelerated-biological-aging-risk"
                  and x.get("status") == "ok"), None)
        if r and (r.get("readouts") or {}).get("mortality_10y_pct"):
            risk[str(p["label"])] = r["readouts"]["mortality_10y_pct"]["value"]
    if w_now and len(risk) == 2 and set(risk) == {la, lb} and risk[la] != risk[lb]:
        lower = min(risk, key=risk.get)
        if lower != w_now:
            out.append(f"  - PhenoAge's 10-year mortality (9 labs and age only) is lower for {lower}, the opposite direction: "
                       "survival v2 also uses body measures, blood pressure, more labs and any background given; say which "
                       "you followed and why")
    return out


def _near_half(p: Any) -> bool:
    """A probability so close to 0.5 that neither side can be called more likely (identical or constant profiles)."""
    return isinstance(p, (int, float)) and abs(float(p) - 0.5) < 0.01


def _where(labels: Dict[str, Any], side: str) -> str:
    where = (labels.get("where") or {}).get(side)
    return f"'{labels.get(side)}'" + (f" ({where})" if where else "")


TISSUE_CALL = ("expression age needs the tissue, which the engine does not guess from the text: call assess again with "
               "tissue=<the tissue the prompt names> and the same panel_ref (names such as 'Whole Blood', 'Lung', 'Adipose "
               "Tissue' are normalised)")


def _omics_lines(o: Dict[str, Any], needs: Optional[List[str]] = None) -> List[str]:
    who = f"Profile {o['label']}" if o.get("label") else "The profile"
    kind = o.get("kind")
    needs = needs if needs is not None else []
    if kind == "transcriptome":
        if o.get("status") == "outside_training_range":
            return [f"{who} (expression, tissue {o.get('tissue')}): outside the training range, no age given - {o.get('message_zh')}"]
        if o.get("status") == "tissue_needed":
            if not any(n.startswith(TISSUE_CALL) for n in needs):
                needs.append(TISSUE_CALL)
            return []
        if o.get("status") != "ok":
            return [f"{who} (expression): no age from the expression model - {o.get('message_zh') or o.get('reason_zh') or o.get('status')}"]
        ro, inp, card = o["outputs"], o["input"], o["model_card"]
        cv = next((v for k, v in card.items() if k.startswith("cv_")), {}) or {}
        return [f"{who} (expression, tissue {o['tissue']}, {inp.get('kind')}, model genes present {inp.get('model_genes_present')}) "
                f"[age-band model of this library trained on GTEx v10 public data, a held-out donor list excluded; read by "
                f"{o.get('reader')}; donor-grouped CV for this input form ({o.get('validation_entry')}): band accuracy "
                f"{cv.get('band_accuracy')} (always guessing the commonest band: {cv.get('majority_band_rate')}), MAE "
                f"{cv.get('mae_years_vs_band_midpoint')} y, pairwise {cv.get('pairwise_accuracy')}]: "
                f"age estimate {ro['age_estimate']} (90% {ro['interval_90'][0]}-{ro['interval_90'][1]}); band probabilities "
                + ", ".join(f"{b} {round(p * 100)}%" for b, p in ro["band_probability"].items())
                + f" (most likely {ro.get('most_likely_band')}; these probabilities already carry the input's lost detail"
                + (f" and the {ro['band_prior']}" if ro.get("band_prior") else "") + ")"
                + (f"; in that CV the true band was the model's most likely band {_pct(cv['true_band_rank_shares'][0])}, its 2nd "
                   f"{_pct(cv['true_band_rank_shares'][1])}, its 3rd or lower {_pct(sum(cv['true_band_rank_shares'][2:]))} of the time"
                   if cv.get("true_band_rank_shares") else "")
                + (f"; {inp.get('feature')}" if inp.get("feature") else "")
                + (f"; read on the GTEx {'read-count' if inp.get('scale') == 'counts' else 'TPM'} scale ({inp.get('scale_reason')})" if inp.get("scale") else "")
                + (f"; {ro['bands_note_zh']}" if ro.get("bands_note_zh") else "")
                + (f"; {inp['misfit_zh']}" if inp.get("misfit_zh") else "")
                + (f"; {inp['repeated_genes_zh']}" if inp.get("repeated_genes_zh") else "")]
    if kind == "transcriptome_pair":
        line = (f"Two expression profiles [age-direction vote over non-GTEx published age effects, table '{o.get('reference_table')}'"
                f"{', across-tissue fallback, low confidence' if not o.get('tissue_specific_table', True) else ''}]: ")
        lab = o.get("labels") or {"A": "A", "B": "B"}
        line += f"A = {_where(lab, 'A')}, B = {_where(lab, 'B')}; "
        if o.get("status") == "ok" and (o.get("outputs") or {}).get("looks_older") == "no_lean":
            ro, vc = o["outputs"], o.get("vote_check") or {}
            line += (f"no lean given: weighted share for A older {ro['weighted_share_for_A_older']} ({ro['features_used']} genes), "
                     f"but this vote was right only {vc.get('pairwise_accuracy')} of the time on GTEx pairs for this table and input "
                     f"form, below the {vc.get('no_skill_bar')} no-skill bar (chance 0.5) - close to a coin flip, do not let it "
                     f"decide")
        elif o.get("status") == "ok":
            ro = o["outputs"]
            line += (f"vote leans to {ro.get('looks_older_label') or ro['looks_older']} looking older "
                     f"(weighted share for A older {ro['weighted_share_for_A_older']}, {ro['features_used']} genes; how far the "
                     f"share is from 0.5 is not a validated confidence - {compare.VOTE_CHECK['transcriptomics']})")
        else:
            line += f"vote not computed - {o.get('message_zh')}"
        gm = o.get("gtex_model") or {}
        if gm.get("status") == "tissue_needed":
            needs.append(TISSUE_CALL + "; for two profiles it adds the GTEx-trained model next to the vote")
            gm = {}
        if gm.get("status") == "ok":
            conf = f", confidence {gm['confidence']}" if gm.get("confidence") else ""
            by = gm.get("p_older_by_label") or {}
            line += (f"; GTEx-trained model leans to {gm.get('looks_older_label') or gm.get('looks_older')} looking older: "
                     + (", ".join(f"P({k} older) {v}" for k, v in by.items()) if by else f"P(A older) {gm.get('p_a_older')}")
                     + f"{conf} (read by {gm.get('reader')}; donor-grouped CV pairwise accuracy for this input form "
                       f"{gm.get('pairwise_check')}, chance 0.5)")
        elif gm.get("status"):
            line += f"; GTEx-trained model not computed ({gm.get('status')}{': ' + gm['message_zh'] if gm.get('message_zh') else ''})"
        sig = o.get("signals") or {}
        if sig.get("disagree_zh"):
            line += f". {sig['disagree_zh']}"
        return [line + "."]
    if kind == "proteome" and o.get("conflicting_ids"):
        return [f"{who} (Olink): not computed - {o.get('message_zh')}"]
    if kind == "proteome":
        g = o.get("scale_gate") or {}
        if o.get("status") != "ok":
            return [f"{who} (Olink): scale {g.get('scale')}; no age - {o.get('reason_zh') or o.get('message_zh')}"]
        ro, cov = o["outputs"], o["coverage"]
        corrected = o.get("tier") == "published_with_library_correction"
        return [f"{who} (Olink, scale gate: {g.get('scale')}, {cov['present']}/{cov['model_proteins']} model proteins, age sensitivity covered {cov['age_sensitivity_share']}) "
                f"[published OrganAge conventional model, Goeminne 2025 Cell Metab{'; rescaled for missing proteins by this library' if corrected else ''}; "
                f"non-commercial licence, research use only]: "
                f"age estimate {ro['age_estimate']} (90% {ro['interval_90'][0]}-{ro['interval_90'][1]}; as published {ro['published_prediction']}; "
                f"{ro['years_vs_ukb_mean_age']:+} y vs the UK Biobank mean age; {proteome.CHECK_SHORT}). "
                + _zero_point_text(ro)]
    if o.get("status") != "ok" and (o.get("message_zh") or o.get("message") or o.get("reason_zh")):
        what = {"omics": "omics values", "omics_pair": "two omics profiles"}.get(kind or "", str(kind or "omics").replace("_", " "))
        who = "Two profiles" if str(kind).endswith("_pair") else who
        return [f"{who} ({what}): not computed - {o.get('message_zh') or o.get('reason_zh') or o.get('message')}"]
    return []
