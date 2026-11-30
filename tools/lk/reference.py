"""Reference models fitted by this library on public data, with held-out validation (not published methods).

nhanes-age: how routine labs and body measurements change with age in US adults (NHANES 2011-2016, held out
2017-2018). For each sex and analyte the file stores the mean and SD of the transformed value at every age 18-80
and the correlation of residuals between analytes. Given any subset of a person's values, the engine scores every
age by a Gaussian likelihood and returns the posterior over age: a point estimate, a 90% interval and the
probability of each age band. It answers "what age do these values look like", for comparing people or reading
an unlabelled profile; the gap to the real age is NOT a validated biological age.

Standard library only (Cholesky on at most ~45 analytes).
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import aliases, panel, store
from .library import Library, LKError

MODEL_FILE = Path("data") / "reference" / "nhanes_age_reference.json"

# Factors from units seen on reports to the model's unit (value_in_model_unit = value * factor).
CONVERT: Dict[str, Dict[str, float]] = {
    "albumin": {"g/l": 1, "g/dl": 10},
    "alkaline_phosphatase": {"u/l": 1, "iu/l": 1},
    "urea": {"mg/dl": 1, "mmol/l": 2.801},  # model unit: BUN mg/dL; urea mmol/L x 2.801
    "creatinine": {"umol/l": 1, "mg/dl": 88.4},
    "glucose": {"mmol/l": 1, "mg/dl": 0.0555},
    "total_bilirubin": {"umol/l": 1, "mg/dl": 17.1},
    "uric_acid": {"umol/l": 1, "mg/dl": 59.48},
    "total_cholesterol": {"mmol/l": 1, "mg/dl": 0.02586},
    "triglycerides": {"mmol/l": 1, "mg/dl": 0.01129},
    "hdl": {"mmol/l": 1, "mg/dl": 0.02586},
    "ast": {"u/l": 1, "iu/l": 1}, "alt": {"u/l": 1, "iu/l": 1}, "ggt": {"u/l": 1, "iu/l": 1},
    "ldh": {"u/l": 1, "iu/l": 1},
    "total_protein": {"g/l": 1, "g/dl": 10}, "globulin": {"g/l": 1, "g/dl": 10},
    "sodium": {"mmol/l": 1, "meq/l": 1}, "potassium": {"mmol/l": 1, "meq/l": 1},
    "chloride": {"mmol/l": 1, "meq/l": 1}, "bicarbonate": {"mmol/l": 1, "meq/l": 1},
    "calcium": {"mmol/l": 1, "mg/dl": 0.2495}, "phosphorus": {"mmol/l": 1, "mg/dl": 0.3229},
    "wbc": {"10^9/l": 1, "10^3/ul": 1, "1000cells/ul": 1, "k/ul": 1},
    "rbc": {"10^12/l": 1, "10^6/ul": 1, "millioncells/ul": 1},
    "platelets": {"10^9/l": 1, "10^3/ul": 1, "1000cells/ul": 1},
    "lymphocyte_pct": {"%": 1}, "monocyte_pct": {"%": 1}, "neutrophil_pct": {"%": 1},
    "eosinophil_pct": {"%": 1}, "basophil_pct": {"%": 1}, "hematocrit": {"%": 1}, "rdw": {"%": 1},
    "hemoglobin": {"g/dl": 1, "g/l": 0.1, "mmol/l": 1.611}, "mchc": {"g/dl": 1, "g/l": 0.1, "mmol/l": 1.611},
    "mcv": {"fl": 1}, "mch": {"pg": 1}, "hba1c": {"%": 1},
    "crp": {"mg/l": 1, "mg/dl": 10},
    "bmi": {"kg/m^2": 1, "kg/m2": 1},
    "waist": {"cm": 1, "m": 100, "in": 2.54, "inch": 2.54, "inches": 2.54},
    "height": {"cm": 1, "m": 100, "in": 2.54, "inch": 2.54, "inches": 2.54},
    "weight": {"kg": 1, "lb": 0.45359237, "lbs": 0.45359237},
}
CONVERT["vitamin_d_25oh"] = {"nmol/l": 1, "ng/ml": 2.496, "ug/l": 2.496}
CONVERT["weight"].update({"斤": 0.5})
CONVERT["height"].update({"米": 100})
# Units whose reading changes the value (HbA1c IFCC mmol/mol, HCT L/L, G/L, 斤): the shared table aliases.UNIT_REWRITE
# rewrites them to the conventional unit first, then CONVERT applies. AFFINE lists them for messages.
AFFINE: Dict[str, Dict[str, Tuple[float, float]]] = {
    analyte: {u: (slope, intercept) for u, (_t, slope, intercept) in rules.items()} for analyte, rules in aliases.UNIT_REWRITE.items()}
BANDS = [(18, 29), (30, 39), (40, 49), (50, 59), (60, 69), (70, 80)]


def _unit_key(unit: str) -> str:
    return aliases.unit_key(unit)


def accepted_units(analyte: str, extra: Optional[Dict[str, float]] = None) -> List[str]:
    return list({**CONVERT.get(analyte, {}), **(extra or {}), **AFFINE.get(analyte, {})})


def convert(analyte: str, value: float, unit: str, extra: Optional[Dict[str, float]] = None) -> Optional[float]:
    """value in the model unit, or None when the written unit is not one this analyte accepts. unit is a _unit_key."""
    table = {**CONVERT.get(analyte, {}), **(extra or {})}
    if unit in table:
        return value * table[unit]
    rewritten = aliases.rewrite_unit(analyte, value, unit)
    if rewritten is not None:
        target = _unit_key(rewritten[1])
        return rewritten[0] * table[target] if target in table else None
    return None


def _index() -> Dict[str, str]:
    """folded name -> analyte, from both the English names and the library's names (Chinese report names)."""
    idx: Dict[str, str] = {}
    for analyte, names in aliases.ANALYTES.items():
        for n in names["lib"]:
            idx.setdefault(aliases._fold(n), analyte)
    return idx


_LIB_NAMES = _index()


def analyte_for(name: str) -> Optional[str]:
    return aliases.analyte_of(name) or _LIB_NAMES.get(aliases._fold(name)) or aliases.analyte_any(name)


def _transform(kind: str, x: float) -> Optional[float]:
    if kind == "none":
        return x
    if kind == "log":
        return math.log(x) if x > 0 else None
    if kind == "log1p":
        return math.log1p(x) if x >= 0 else None
    if kind == "logcrp":
        return math.log(max(x, 0.1))
    raise ValueError(kind)


def _cholesky(a: List[List[float]]) -> List[List[float]]:
    n = len(a)
    L = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            s = a[i][j] - sum(L[i][k] * L[j][k] for k in range(j))
            if i == j:
                L[i][j] = math.sqrt(max(s, 1e-9))
            else:
                L[i][j] = s / L[j][j]
    return L


def _quad(L: List[List[float]], z: List[float]) -> float:
    """z' R^-1 z with R = L L'."""
    y = []
    for i in range(len(z)):
        y.append((z[i] - sum(L[i][k] * y[k] for k in range(i))) / L[i][i])
    return sum(v * v for v in y)


def load_model(lib: Library) -> Dict[str, Any]:
    path = lib.root / MODEL_FILE
    if not path.is_file():
        raise LKError(f"reference model {MODEL_FILE} is missing from this library", "library_broken")
    return json.loads(path.read_text(encoding="utf-8"))


def parse_bands(text: Any, continuous: bool = False) -> Optional[List[Tuple[str, int, int]]]:
    """"18-30, 30-45, 75+" -> [(label, low, high)]; a shared edge belongs to the higher band (30 is in 30-45).

    Whole years (ages): "<30" is 0-29. Continuous quantities (years from now, `continuous`): "<5" is [0, 5). Bands that
    overlap by more than a shared edge are refused."""
    if text in (None, "", []):
        return None
    if not isinstance(text, (str, list)):
        raise LKError("bands must be text such as '18-30, 30-45, 75+'", "bad_input", 3)
    parts = text if isinstance(text, list) else str(text).replace("，", ",").replace("；", ",").replace("、", ",").split(",")
    out = []
    for part in parts:
        p = str(part).strip()
        if not p:
            continue
        m = re.match(r"^(\d{1,3})\s*(?:-|–|~|～|to)\s*(\d{1,3})$", p) or re.match(r"^(\d{1,3})\s*\+$", p) or re.match(r"^<\s*(\d{1,3})$", p)
        if not m:
            raise LKError(f"band {p!r}: use 30-45, 75+ or <30", "bad_input", 3)
        if p.startswith("<"):
            out.append((p, 0, int(m.group(1)) - (0 if continuous else 1)))
        elif p.endswith("+"):
            out.append((p, int(m.group(1)), 200))
        else:
            lo, hi = int(m.group(1)), int(m.group(2))
            if hi < lo:
                raise LKError(f"band {p!r}: the upper end is below the lower end", "bad_input", 3)
            out.append((p, lo, hi))
    if not out:
        return None
    ordered = sorted(out, key=lambda x: (x[1], x[2]))
    for (la, _lo_a, hi_a), (lb, lo_b, _hi_b) in zip(ordered, ordered[1:]):
        if lo_b < hi_a:
            raise LKError(f"bands {la} and {lb} overlap; give ranges that only share an edge", "bad_input", 3)
    return out


def band_of(age: int, bands: List[Tuple[str, int, int]]) -> Optional[str]:
    """The band an age falls in; an edge shared by two bands (45 in 30-45 and 45-60) goes to the higher one."""
    hit = [(lo, lab) for lab, lo, hi in bands if lo <= age <= hi]
    return max(hit)[1] if hit else None


def band_summary(ages: List[int], dist: List[float], bands: List[Tuple[str, int, int]], probs: Dict[str, float]) -> Dict[str, Any]:
    """most likely band (the highest probability), the band densest per year of its width (shown separately), the band
    holding the median, how much of the distribution the bands cover, and the width used for open-ended bands."""
    lo_age, top = ages[0], ages[-1]
    widths = {lab: max(1, min(hi, top) - max(lo, lo_age) + 1) for lab, lo, hi in bands if lab in probs}
    density = {lab: probs[lab] / widths[lab] for lab in widths}
    acc, median_age = 0.0, ages[-1]
    for a, p in zip(ages, dist):
        acc += p
        if acc >= 0.5:
            median_age = a
            break
    total = round(sum(probs.values()), 4)
    out = {"most_likely_band": max(probs, key=probs.get) if probs else None,
           "most_likely_band_how": "the band with the highest probability",
           "densest_band_per_year": max(density, key=density.get) if density else None,
           "median_band": band_of(median_age, bands), "bands_total_probability": total}
    open_ended = {lab: f"{max(lo, lo_age)}-{min(hi, top)} ({widths[lab]} years)" for lab, lo, hi in bands
                  if lab in widths and (hi >= 200 or lo <= 0 or hi > top or lo < lo_age)}
    if open_ended:
        out["open_band_width"] = open_ended
        out["open_band_width_is"] = "the ages an open-ended band covers on this model's age grid (used for the per-year density)"
    if total < 0.995:
        out["bands_note"] = f"the bands cover {round(total * 100)}% of the distribution; the rest lies outside them"
    return out


def estimate_age(lib: Library, rows: List[Dict[str, Any]], sex: Optional[str], bands: Any = None) -> Dict[str, Any]:
    meta = load_model(lib)
    head = {"method": "nhanes-age-reference",
            "label_zh": "自建参考模型（美国 NHANES 2011–2016 公开数据训练，2017–2018 留出验证；不是已发表方法）",
            "source": meta["fitted_on"], "held_out": meta["held_out"],
            "validation": {k: v for k, v in meta["validation"].items() if k in ("all", "phenoage_9", "routine_checkup_cn")},
            **lib.stamp()}
    sex = aliases.norm_sex(sex)
    if sex not in ("male", "female"):
        return {**head, "status": "input_problem", "problems": [{"key": "sex", "message_zh": "需要性别（男或女）：男女的参考曲线不同。"}]}
    m = meta["model"][sex]
    feats: List[str] = m["features"]
    used: Dict[str, Dict[str, Any]] = {}
    problems: List[Dict[str, str]] = []
    ignored: List[str] = []
    conflicted: set = set()
    for r in rows:
        analyte = analyte_for(r["item"])
        if analyte not in feats:
            ignored.append(r["item"])
            continue
        if analyte in conflicted:
            continue
        try:
            value = aliases.parse_number(r["value"])
        except (TypeError, ValueError):
            problems.append({"key": analyte, "message_zh": f"{r['item']} 的值「{r['value']}」不是有限的数。"})
            continue
        unit = _unit_key(r.get("unit", ""))
        table = CONVERT.get(analyte, {})
        converted = convert(analyte, value, unit) if unit else (value * next(iter(table.values())) if len(set(table.values())) == 1 else None)
        if converted is None:
            problems.append({"key": analyte, "message_zh": f"{r['item']} 的单位「{r.get('unit') or '未写'}」不认识或缺失；可用："
                                                         f"{'、'.join(accepted_units(analyte))}。"})
            continue
        x = _transform(meta["features"][analyte]["transform"], converted)
        if x is None:
            problems.append({"key": analyte, "message_zh": f"{r['item']} 的值 {value} 不能用。"})
            continue
        lo = min(m["mean"][analyte][i] - 8 * m["sd"][analyte][i] for i in range(len(m["mean"][analyte])))
        hi = max(m["mean"][analyte][i] + 8 * m["sd"][analyte][i] for i in range(len(m["mean"][analyte])))
        if not lo <= x <= hi:
            problems.append({"key": analyte, "message_zh": f"{r['item']} {value} {r.get('unit', '')} 远超人群范围，多半是单位写错；这一项没有用。"})
            continue
        if analyte in used and abs(used[analyte]["x"] - x) > 1e-9:
            problems.append({"key": analyte, "kind": "conflict", "message_zh": f"{r['item']} 出现多次且数值不同，这一项没有用。"})
            used.pop(analyte)
            conflicted.add(analyte)
            continue
        used[analyte] = {"x": x, "from": f"{r['item']} {r['value']} {r.get('unit', '')}".strip()}
    if len(used) < 3:
        return {**head, "status": "input_problem", "problems": problems + [{"key": "", "message_zh": f"能用的项目只有 {len(used)} 个，至少要 3 个。"}],
                "ignored": ignored}
    keys = list(used)
    idx = [feats.index(k) for k in keys]
    R = [[m["corr"][i][j] for j in idx] for i in idx]
    L = _cholesky(R)
    ages = list(range(meta["ages"][0], meta["ages"][1] + 1))
    logp = []
    for i in range(len(ages)):
        z, logsd = [], 0.0
        for k in keys:
            sd = m["sd"][k][i]
            z.append(max(-4.0, min(4.0, (used[k]["x"] - m["mean"][k][i]) / sd)))
            logsd += math.log(sd)
        logp.append(-0.5 * _quad(L, z) - logsd)
    top = max(logp)
    p = [math.exp(v - top) for v in logp]
    total = sum(p)
    p = [v / total for v in p]
    cdf, acc = [], 0.0
    for v in p:
        acc += v
        cdf.append(acc)
    pick = lambda q: ages[next(i for i, c in enumerate(cdf) if c >= q)]  # noqa: E731
    estimate = sum(a * v for a, v in zip(ages, p))
    custom = parse_bands(bands) or [(f"{a}-{b}" if b < 80 else f"{a}+", a, b if b < 80 else 200) for a, b in BANDS]
    band_p: Dict[str, float] = {lab: 0.0 for lab, _lo, _hi in custom}
    for age, v in zip(ages, p):
        lab = band_of(age, custom)
        if lab:
            band_p[lab] += v
    bands_out = {k: round(v, 3) for k, v in band_p.items()}
    acc = v1_accuracy(meta, len(keys))
    return {**head, "status": "ok",
            "outputs": {"age_estimate": round(estimate, 1), "interval_90": [pick(0.05), pick(0.95)],
                        "most_likely_age": ages[p.index(max(p))], "band_probability": bands_out,
                        **band_summary(ages, p, custom, bands_out),
                        "n_values_used": len(keys)},
            "accuracy": acc,
            "used": {k: used[k]["from"] for k in keys}, "ignored": ignored, "problems": problems,
            "caveats_zh": ["美国成人参考人群训练，没有在中国人群验证；80 表示 80 岁及以上。",
                           "这是“这些化验值像多少岁的人”，不是生物年龄：和实际年龄的差没有验证过与健康结局的关系。",
                           f"留出数据上（{meta['held_out']}，{acc['basis_zh']}）平均误差约 {acc['mae_years']} 岁，"
                           f"90% 区间覆盖约 {acc['coverage_90']}。"]}


def v1_accuracy(meta: Dict[str, Any], n_used: int) -> Dict[str, Any]:
    """Held-out error that matches how many items were used: all held-out people with every item, or with the 9
    items of the PhenoAge panel when about that few were used (never a benchmark-shaped subset)."""
    val = meta["validation"]
    n_all = len(meta["model"]["male"]["features"])
    if n_used <= 12 and "phenoage_9" in val:
        v, basis = val["phenoage_9"], "约 9 项常规化验"
    else:
        v, basis = val["all"], f"全部 {n_all} 项"
    return {"mae_years": v.get("mae"), "coverage_90": v.get("coverage_90"), "n_held_out": v.get("n"), "basis_zh": basis,
            "n_values_used": n_used, "mae_if_guessing_the_mean": v.get("mae_guess_mean")}


def _with_v2(lib: Library, v1: Dict[str, Any], rows: List[Dict[str, Any]], sex: Optional[str], bands: Any) -> Dict[str, Any]:
    from . import clinical_v2
    v2 = clinical_v2.lab_age(lib, rows, sex, bands)
    return {**v1, "v2": clinical_v2.public(v2)}


def _methylation_people(lib: Library, people_in: List[Dict[str, Any]], payload: Dict[str, Any]) -> Dict[str, Any]:
    """Explicit people, routed one by one: a text with CpG values gets the methylation age posterior, a lab panel the
    lab age (v1 and v2). People with different kinds of data are not compared, and the result says so."""
    from . import assess, dnam_age
    out, kinds = [], []
    bands = payload.get("bands")
    for parsed, given in zip(panel.parse_people(people_in), people_in):
        if dnam_age.looks_like_methylation(given["text"]):
            out.extend(assess._methylation_single(lib, parsed["label"], given["text"], payload))
            kinds.append("methylation")
        else:
            sex = aliases.norm_sex(payload.get("sex")) if len(people_in) == 1 else None
            sex = sex or parsed["sex"]
            rows = [r for r in parsed["rows"] if assess.is_lab_row(r)]
            out.append({"label": parsed["label"], **_with_v2(lib, estimate_age(lib, rows, sex, bands), rows, sex, bands)})
            kinds.append("lab values")
    result: Dict[str, Any] = {"status": "per_person", "people": out}
    if len(people_in) > 2:
        result["note"] = "three or more people: no pairwise comparison; call again with the two to compare"
    elif len(set(kinds)) > 1:
        result["note"] = (f"{out[0].get('label')} has {kinds[0]} and {out[-1].get('label')} has {kinds[-1]}: different kinds "
                          "of data, so the two are not compared; each result stands on its own")
    return result


def estimate_from_payload(lib: Library, payload: Dict[str, Any]) -> Dict[str, Any]:
    """Routine labs: v1 (Gaussian reference, kept as the fallback) at the top level and lab age v2 under "v2".
    CpG values (text with cg ids, a file of them, or `values`) go to the methylation age posterior (dnam_age)."""
    from . import assess, clinical_v2, dnam_age
    if not isinstance(payload, dict):
        raise LKError("the input must be a JSON object", "bad_input", 3)
    payload = {**payload, "panel_text": store.resolve(payload)}
    text = payload.get("panel_text")
    assess._check_prior(payload.get("prior_age"))
    vals = payload.get("values")
    if vals is not None:
        if not isinstance(vals, dict) or not vals:
            raise LKError("values must be an object {cg id: number}", "bad_input", 3)
        for k, v in vals.items():
            if isinstance(v, bool) or not isinstance(v, (int, float, str)):
                raise LKError(f"values[{k!r}] must be a number, not {type(v).__name__}", "bad_input", 3)
            if isinstance(v, str):  # a number written as text; NaN/inf as numbers are left to the reader (it drops that CpG)
                try:
                    aliases.parse_number(v)
                except (TypeError, ValueError):
                    raise LKError(f"values[{k!r}] = {v!r} is not a number", "bad_input", 3)
    if payload.get("people") is not None:
        people_in = payload["people"]
        panel.parse_people(people_in)  # shape and labels
        if any(dnam_age.looks_like_methylation(p["text"]) for p in people_in):
            return _methylation_people(lib, people_in, payload)
    if vals or payload.get("file") or (isinstance(text, str) and dnam_age.looks_like_methylation(text)):
        if isinstance(text, str) and not vals and not payload.get("file") and len(panel.split_people(text)) < 2:
            clash = assess._conflict_entry("methylation", None, text)
            if clash:
                return {"method": "dnam-age-posterior", "status": "input_problem", **{k: v for k, v in clash.items() if k != "kind"}}
        return dnam_age.estimate_from_payload(lib, payload)
    bands = payload.get("bands")
    if payload.get("sex") not in (None, "") and aliases.norm_sex(payload["sex"]) is None:
        raise LKError(f"sex {payload['sex']!r} is not recognised; use male or female (男/女, M/F)", "bad_input", 3)
    if bands is not None:
        parse_bands(bands)
    if payload.get("panel_text") is not None or payload.get("people") is not None:
        if payload.get("people") is not None:
            people = panel.parse_people(payload["people"])
        elif not isinstance(payload["panel_text"], str):
            raise LKError("panel_text must be a string", "bad_input", 3)
        else:
            people = panel.parse_panel(payload["panel_text"])
        if len(people) > 1:
            out = []
            for p in people:
                sex = aliases.norm_sex(payload.get("sex")) or p["sex"]
                out.append({"label": p["label"], **_with_v2(lib, estimate_age(lib, p["rows"], sex, bands), p["rows"], sex, bands)})
            result: Dict[str, Any] = {"status": "per_person", "people": out}
            if len(out) == 2 and all((x.get("v2") or {}).get("status") == "ok" for x in out):
                la, lb = (str(x["label"]) for x in out)
                grids = [clinical_v2.extend_tail(lib, x["v2"]["distribution"]["p"], x["v2"]["outputs"].get("sex_used"))[1] for x in out]
                pa = clinical_v2.p_older(grids[0], grids[1])
                result["pair_v2"] = {"people": [la, lb], "p_older_by_label": {la: round(pa, 3), lb: round(1 - pa, 3)},
                                     "method": "lab-age-v2 pairwise", "tier": "library_reference",
                                     "how": "from the two lab age distributions over 18-110, taken as independent; ties count half"}
            elif len(out) > 2:
                result["note"] = "three or more people: no pairwise comparison; call again with the two to compare"
            return result
        person = people[0]
        sex = aliases.norm_sex(payload.get("sex")) or person["sex"]
        return _with_v2(lib, estimate_age(lib, person["rows"], sex, bands), person["rows"], sex, bands)
    rows = payload.get("measurements") or []
    if not isinstance(rows, list) or not all(isinstance(r, dict) and r.get("item") and r.get("value") is not None for r in rows):
        raise LKError("measurements must be a list of {item, value, unit}", "bad_input", 3)
    return _with_v2(lib, estimate_age(lib, rows, payload.get("sex"), bands), rows, payload.get("sex"), bands)
