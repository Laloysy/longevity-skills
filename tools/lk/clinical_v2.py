"""Two models fitted by this library on NHANES 2003-2018 (not published methods), standard library only.

lab-age-v2    age unknown: "what age do these routine labs and body measurements look like", as a distribution over
              age 18-80+ (LightGBM multiclass over 5-year bins, trained with random masking so any subset works).
              Gives a point estimate, a 90% interval, the probability of any age band and P(A older than B).
survival-v2   age known: survival 5/10/15/20 years on, the probability of each survival-time band, each band's
              likelihood ratio against people of the same age and sex, and P(A outlives B) from the two curves.
              Cox model on the attained-age scale with a parametric (spline) baseline; inputs are labs, body
              measurements and structured background (conditions, medicines, smoking, self-rated health, activity
              limitation, education). Missing inputs are replaced by their conditional mean given what is known
              (per-sex multivariate normal) and the curve is averaged over the remaining uncertainty.

Both are tier `library_reference`. Neither was fitted, tuned or given features using 1999-2002 or any benchmark item.
Model files: data/reference/lab_age_v2.json.gz and survival_v2.json.gz (fitted by tools/reference/fit_*_v2.py).
"""

from __future__ import annotations

import gzip
import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from . import aliases, reference
from .library import Library, LKError

LAB_AGE_FILE = Path("data") / "reference" / "lab_age_v2.json.gz"
SURVIVAL_FILE = Path("data") / "reference" / "survival_v2.json.gz"
_CACHE: Dict[str, Any] = {}

# report unit -> factor to the model unit, for the features the v1 table does not cover (the rest come from reference.CONVERT)
EXTRA_UNITS: Dict[str, Dict[str, float]] = {
    "iron": {"umol/l": 1, "ug/dl": 0.179, "mcg/dl": 0.179},
    "wbc": {"/ul": 0.001, "cells/ul": 0.001}, "platelets": {"/ul": 0.001, "cells/ul": 0.001},
    "alt": {"ukat/l": 60}, "ast": {"ukat/l": 60}, "ggt": {"ukat/l": 60}, "alkaline_phosphatase": {"ukat/l": 60}, "ldh": {"ukat/l": 60},
    "vitamin_b12": {"pmol/l": 1, "pg/ml": 0.738, "ng/l": 0.738},
    "mpv": {"fl": 1},
    "sbp": {"mmhg": 1, "kpa": 7.50062}, "dbp": {"mmhg": 1, "kpa": 7.50062},
    "pulse": {"/min": 1, "bpm": 1, "beats/min": 1, "次/分": 1, "min-1": 1},
    "crp": {"mg/l": 1, "mg/dl": 10},
    "vitamin_a": {"umol/l": 1, "ug/dl": 0.0349, "mcg/dl": 0.0349},
    "vitamin_e": {"umol/l": 1, "ug/dl": 0.02322, "mcg/dl": 0.02322, "mg/dl": 23.22, "mg/l": 2.322, "ug/ml": 2.322},
    "cadmium": {"nmol/l": 1, "ug/l": 8.897, "mcg/l": 8.897, "ng/ml": 8.897},
}
# extra names for features the alias table lacks
EXTRA_NAMES = {"mean platelet volume": "mpv", "mpv": "mpv", "平均血小板体积": "mpv", "serum iron": "iron", "血清铁": "iron",
               "vitamin a": "vitamin_a", "retinol": "vitamin_a", "serum retinol": "vitamin_a", "维生素a": "vitamin_a", "视黄醇": "vitamin_a",
               "vitamin e": "vitamin_e", "alpha-tocopherol": "vitamin_e", "alpha tocopherol": "vitamin_e", "α-tocopherol": "vitamin_e",
               "维生素e": "vitamin_e", "cadmium": "cadmium", "blood cadmium": "cadmium", "whole blood cadmium": "cadmium",
               "镉": "cadmium", "血镉": "cadmium"}

# ---- structured background vocabulary (shared with advise.CONDITIONS / MEDICATIONS) -------------------------------
CONDITION_TERMS: Dict[str, List[str]] = {
    "coronary_heart_disease": ["coronary_heart_disease", "myocardial_infarction", "angina", "recent_cardiac_event"],
    "heart_failure": ["heart_failure"],
    "stroke": ["stroke"],
    "cancer": ["cancer_history", "active_cancer"],
    "diabetes": ["diabetes", "type_1_diabetes", "type_2_diabetes"],
    "copd": ["copd", "emphysema", "chronic_bronchitis"],
    "chronic_kidney_disease": ["chronic_kidney_disease"],
    "liver_disease": ["liver_disease"],
    "hypertension": ["hypertension", "uncontrolled_hypertension"],
}
MEDICATION_TERMS: Dict[str, List[str]] = {
    "rx_insulin": ["insulin"],
    "rx_antidiabetic_non_insulin": ["sulfonylurea", "sglt2_inhibitor", "metformin", "oral_antidiabetic", "glp1_agonist", "dpp4_inhibitor"],
    "rx_statin": ["statin"],
    "rx_antihypertensive": ["antihypertensive", "thiazide", "ace_inhibitor", "arb", "beta_blocker", "calcium_channel_blocker"],
    "rx_loop_diuretic": ["loop_diuretic"],
    "rx_anticoagulant": ["anticoagulant"],
    "rx_antiplatelet": ["antiplatelet"],
    "rx_digoxin": ["digoxin"],
    "rx_antianginal": ["antianginal", "nitrate"],
    "rx_inhaled_respiratory": ["inhaled_respiratory", "bronchodilator", "inhaled_corticosteroid"],
    "rx_opioid": ["opioid"],
    "rx_antidepressant": ["antidepressant"],
    "rx_antineoplastic": ["chemotherapy", "antineoplastic", "endocrine_cancer_therapy"],
    "rx_systemic_corticosteroid": ["corticosteroid"],
    "rx_immunosuppressant": ["immunosuppressant"],
    "rx_thyroid_hormone": ["thyroid_hormone"],
}
# Common names (Chinese and English) -> a listed term. Lookups fold case, spaces, hyphens and underscores.
CONDITION_SYNONYMS: Dict[str, str] = {
    "冠心病": "coronary_heart_disease", "冠状动脉粥样硬化性心脏病": "coronary_heart_disease", "chd": "coronary_heart_disease",
    "cad": "coronary_heart_disease", "coronary artery disease": "coronary_heart_disease", "ischemic heart disease": "coronary_heart_disease",
    "心肌梗死": "myocardial_infarction", "心梗": "myocardial_infarction", "心肌梗塞": "myocardial_infarction", "heart attack": "myocardial_infarction",
    "mi": "myocardial_infarction", "心绞痛": "angina",
    "心衰": "heart_failure", "心力衰竭": "heart_failure", "chf": "heart_failure", "congestive heart failure": "heart_failure",
    "中风": "stroke", "卒中": "stroke", "脑卒中": "stroke", "脑梗": "stroke", "脑梗死": "stroke", "脑出血": "stroke",
    "cerebrovascular accident": "stroke", "cva": "stroke",
    "癌症": "cancer_history", "肿瘤": "cancer_history", "恶性肿瘤": "cancer_history", "cancer": "cancer_history",
    "history of cancer": "cancer_history", "malignancy": "cancer_history",
    "糖尿病": "diabetes", "1型糖尿病": "type_1_diabetes", "2型糖尿病": "type_2_diabetes", "t1d": "type_1_diabetes",
    "t2d": "type_2_diabetes", "t2dm": "type_2_diabetes", "type 1 diabetes": "type_1_diabetes", "type 2 diabetes": "type_2_diabetes",
    "diabetes mellitus": "diabetes", "dm": "diabetes",
    "慢阻肺": "copd", "慢性阻塞性肺疾病": "copd", "chronic obstructive pulmonary disease": "copd", "肺气肿": "emphysema",
    "慢性支气管炎": "chronic_bronchitis", "慢支": "chronic_bronchitis",
    "慢性肾病": "chronic_kidney_disease", "慢性肾脏病": "chronic_kidney_disease", "肾病": "chronic_kidney_disease", "ckd": "chronic_kidney_disease",
    "kidney disease": "chronic_kidney_disease", "肾功能不全": "chronic_kidney_disease",
    "肝病": "liver_disease", "肝硬化": "liver_disease", "慢性肝病": "liver_disease", "肝炎": "liver_disease", "cirrhosis": "liver_disease",
    "hepatitis": "liver_disease", "chronic liver disease": "liver_disease",
    "高血压": "hypertension", "高血压病": "hypertension", "high blood pressure": "hypertension", "htn": "hypertension",
    "liver condition": "liver_disease", "fatty liver": "liver_disease", "脂肪肝": "liver_disease",
    "kidney condition": "chronic_kidney_disease", "weak kidneys": "chronic_kidney_disease", "failing kidneys": "chronic_kidney_disease",
    "weak or failing kidneys": "chronic_kidney_disease", "kidney failure": "chronic_kidney_disease", "renal insufficiency": "chronic_kidney_disease",
    "coronary heart disease": "coronary_heart_disease", "heart disease": "coronary_heart_disease",
    # narrower states in the intervention checker's vocabulary that this model counts under a broader term
    "stroke_history": "stroke", "recent_stroke": "stroke", "unstable_angina": "angina",
    "decompensated_heart_failure": "heart_failure", "on_dialysis": "chronic_kidney_disease", "breast_cancer": "cancer_history",
    "prostate_cancer": "cancer_history", "hormone_sensitive_cancer": "cancer_history",
}
MEDICATION_SYNONYMS: Dict[str, str] = {
    "胰岛素": "insulin", "二甲双胍": "metformin", "格华止": "metformin", "磺脲类": "sulfonylurea", "格列齐特": "sulfonylurea",
    "格列美脲": "sulfonylurea", "格列吡嗪": "sulfonylurea", "gliclazide": "sulfonylurea", "glimepiride": "sulfonylurea",
    "glipizide": "sulfonylurea", "glibenclamide": "sulfonylurea", "glyburide": "sulfonylurea",
    "达格列净": "sglt2_inhibitor", "恩格列净": "sglt2_inhibitor", "卡格列净": "sglt2_inhibitor", "司美格鲁肽": "glp1_agonist",
    "利拉鲁肽": "glp1_agonist", "度拉糖肽": "glp1_agonist", "西格列汀": "dpp4_inhibitor", "沙格列汀": "dpp4_inhibitor",
    "利格列汀": "dpp4_inhibitor", "阿卡波糖": "oral_antidiabetic", "acarbose": "oral_antidiabetic", "降糖药": "oral_antidiabetic",
    "他汀": "statin", "他汀类": "statin", "阿托伐他汀": "statin", "瑞舒伐他汀": "statin", "辛伐他汀": "statin", "普伐他汀": "statin",
    "匹伐他汀": "statin", "降压药": "antihypertensive", "氢氯噻嗪": "thiazide", "吲达帕胺": "thiazide", "hydrochlorothiazide": "thiazide",
    "chlorthalidone": "thiazide", "indapamide": "thiazide", "氨氯地平": "calcium_channel_blocker", "硝苯地平": "calcium_channel_blocker",
    "非洛地平": "calcium_channel_blocker", "diltiazem": "calcium_channel_blocker", "verapamil": "calcium_channel_blocker",
    "呋塞米": "loop_diuretic", "速尿": "loop_diuretic", "托拉塞米": "loop_diuretic", "furosemide": "loop_diuretic",
    "torsemide": "loop_diuretic", "bumetanide": "loop_diuretic",
    "华法林": "anticoagulant", "利伐沙班": "anticoagulant", "达比加群": "anticoagulant", "阿哌沙班": "anticoagulant",
    "warfarin": "anticoagulant", "rivaroxaban": "anticoagulant", "apixaban": "anticoagulant", "dabigatran": "anticoagulant",
    "阿司匹林": "antiplatelet", "氯吡格雷": "antiplatelet", "替格瑞洛": "antiplatelet", "aspirin": "antiplatelet",
    "clopidogrel": "antiplatelet", "ticagrelor": "antiplatelet", "地高辛": "digoxin", "硝酸甘油": "nitrate", "单硝酸异山梨酯": "nitrate",
    "nitroglycerin": "nitrate", "isosorbide": "nitrate", "吸入剂": "inhaled_respiratory", "沙丁胺醇": "bronchodilator",
    "噻托溴铵": "bronchodilator", "salbutamol": "bronchodilator", "albuterol": "bronchodilator", "tiotropium": "bronchodilator",
    "布地奈德": "inhaled_corticosteroid", "budesonide": "inhaled_corticosteroid", "fluticasone": "inhaled_corticosteroid",
    "阿片类": "opioid", "吗啡": "opioid", "羟考酮": "opioid", "曲马多": "opioid", "morphine": "opioid", "oxycodone": "opioid",
    "tramadol": "opioid", "抗抑郁药": "antidepressant", "舍曲林": "antidepressant", "氟西汀": "antidepressant",
    "艾司西酞普兰": "antidepressant", "sertraline": "antidepressant", "fluoxetine": "antidepressant", "escitalopram": "antidepressant",
    "化疗": "chemotherapy", "他莫昔芬": "endocrine_cancer_therapy", "来曲唑": "endocrine_cancer_therapy", "tamoxifen": "endocrine_cancer_therapy",
    "letrozole": "endocrine_cancer_therapy", "anastrozole": "endocrine_cancer_therapy", "激素": "corticosteroid", "泼尼松": "corticosteroid",
    "甲泼尼龙": "corticosteroid", "prednisone": "corticosteroid", "prednisolone": "corticosteroid", "methylprednisolone": "corticosteroid",
    "dexamethasone": "corticosteroid", "地塞米松": "corticosteroid", "免疫抑制剂": "immunosuppressant", "他克莫司": "immunosuppressant",
    "环孢素": "immunosuppressant", "tacrolimus": "immunosuppressant", "cyclosporine": "immunosuppressant", "methotrexate": "immunosuppressant",
    "甲氨蝶呤": "immunosuppressant", "左甲状腺素": "thyroid_hormone", "优甲乐": "thyroid_hormone", "levothyroxine": "thyroid_hormone",
    "euthyrox": "thyroid_hormone", "statins": "statin", "beta blocker": "beta_blocker", "ace inhibitor": "ace_inhibitor",
    "acei": "ace_inhibitor", "arb": "arb", "ccb": "calcium_channel_blocker",
}
# Drug-name endings that name a class unambiguously (INN stems).
MEDICATION_STEMS = [("statin", "statin"), ("pril", "ace_inhibitor"), ("sartan", "arb"), ("olol", "beta_blocker"),
                    ("dipine", "calcium_channel_blocker"), ("gliflozin", "sglt2_inhibitor"), ("gliptin", "dpp4_inhibitor"),
                    ("glutide", "glp1_agonist"), ("普利", "ace_inhibitor"), ("沙坦", "arb"), ("洛尔", "beta_blocker"),
                    ("地平", "calcium_channel_blocker"), ("他汀", "statin"), ("格列净", "sglt2_inhibitor"), ("格列汀", "dpp4_inhibitor"),
                    ("鲁肽", "glp1_agonist")]
# Common conditions that are recognised but not part of this model (they neither count as unknown words nor change any
# input). Borderline diabetes / prediabetes is coded "no diabetes", as in training (NHANES DIQ010 = 3 counted as no).
NOT_MODELLED_CONDITIONS = {
    "arthritis", "osteoarthritis", "rheumatoid arthritis", "asthma", "thyroid problem", "thyroid disease", "hypothyroidism",
    "hyperthyroidism", "anemia", "anaemia", "anemia requiring treatment", "gout", "osteoporosis", "depression", "anxiety",
    "obesity", "overweight", "high cholesterol", "hypercholesterolemia", "hyperlipidemia", "dyslipidemia", "migraine",
    "psoriasis", "cataract", "glaucoma", "allergies", "hay fever", "back pain", "borderline diabetes", "prediabetes",
    "pre-diabetes", "关节炎", "哮喘", "甲状腺疾病", "甲减", "甲亢", "贫血", "痛风", "骨质疏松", "抑郁", "高血脂", "高脂血症", "血脂异常",
    "糖尿病前期", "肥胖"}
NEW_CONDITIONS = tuple(t for ts in CONDITION_TERMS.values() for t in ts)
NEW_MEDICATIONS = tuple(t for ts in MEDICATION_TERMS.values() for t in ts)
SMOKING = {"never": (0.0, 0.0), "former": (0.0, 1.0), "current": (1.0, 0.0),
           "从不": (0.0, 0.0), "不吸烟": (0.0, 0.0), "已戒": (0.0, 1.0), "戒烟": (0.0, 1.0), "吸烟": (1.0, 0.0), "现在吸烟": (1.0, 0.0)}
HEALTH = {"excellent": 1, "very_good": 2, "very good": 2, "good": 3, "fair": 4, "poor": 5,
          "很好": 1, "好": 2, "较好": 2, "一般": 3, "较差": 4, "差": 5, "很差": 5}
EDUCATION = {"less_than_9th_grade": 1, "9_11th_grade": 2, "high_school": 3, "some_college": 4, "college_graduate": 5,
             "小学": 1, "初中": 2, "高中": 3, "中专": 3, "大专": 4, "本科": 5, "研究生": 5}
NOT_MODELLED_ALWAYS = ["family history", "genetics", "diet", "physical activity amount", "alcohol", "income and insurance",
                       "medicine doses and adherence", "how recent or severe a condition is", "anything after the examination"]


def _load(lib: Library, rel: Path) -> Dict[str, Any]:
    path = lib.root / rel
    key = str(path)
    if key not in _CACHE:
        if not path.is_file():
            raise LKError(f"reference model {rel} is missing from this library", "library_broken")
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            _CACHE[key] = json.load(fh)
    return _CACHE[key]


def lab_age_model(lib: Library) -> Dict[str, Any]:
    return _load(lib, LAB_AGE_FILE)


def survival_model(lib: Library) -> Dict[str, Any]:
    return _load(lib, SURVIVAL_FILE)


# ---- reading measurement rows into model units ---------------------------------------------------------------------

def feature_for(name: str) -> Optional[str]:
    folded = aliases._fold(name)
    for k, v in EXTRA_NAMES.items():
        if aliases._fold(k) == folded:
            return v
    return reference.analyte_for(name)


def read_rows(rows: List[Dict[str, Any]], features: Sequence[str], ranges: Dict[str, List[float]]):
    """-> (values {feature: value in model unit}, used {feature: text}, problems, not_modelled names).

    A unit that is written but not recognised is an input problem (the row is not used; no guessing). Only a row with
    no unit at all has its unit inferred from the value range, and that is marked "unit inferred". An item given twice
    with different values is not used at all, however many more times it appears."""
    values: Dict[str, float] = {}
    used: Dict[str, str] = {}
    problems: List[Dict[str, str]] = []
    not_modelled: List[str] = []
    conflicted: set = set()
    for r in rows:
        if not isinstance(r, dict):
            problems.append({"key": "", "message_zh": f"测量行「{r!r}」不是 {{item, value, unit}} 对象。"})
            continue
        item = str(r.get("item", ""))
        f = feature_for(item)
        if f not in features:
            not_modelled.append(item)
            continue
        if f in conflicted:
            continue
        try:
            value = aliases.parse_number(r.get("value"))
        except (TypeError, ValueError):
            problems.append({"key": f, "message_zh": f"{item} 的值「{r.get('value')}」不是有限的数。"})
            continue
        extra = EXTRA_UNITS.get(f, {})
        table = {**reference.CONVERT.get(f, {}), **extra}
        unit_text = str(r.get("unit") or "").strip()
        unit = reference._unit_key(unit_text)
        lo, hi = ranges.get(f, [None, None])

        def plausible(x: float) -> bool:
            return lo is None or (lo - abs(lo) * 0.5 - 1e-9 <= x <= hi * 2 + 1e-9)

        note = ""
        if unit:
            x = reference.convert(f, value, unit, extra)
            if x is None:
                problems.append({"key": f, "kind": "unit_not_recognised",
                                 "message_zh": f"{item} 的单位「{unit_text}」不认识，这一项没有用；可用："
                                               f"{'、'.join(reference.accepted_units(f, extra))}。"})
                continue
        elif len(set(table.values())) <= 1:
            x = value * (next(iter(table.values())) if table else 1.0)
        else:
            fits = sorted({value * fac for fac in table.values() if plausible(value * fac)})
            if len(fits) == 1:
                x, note = fits[0], "unit_guessed"
            else:
                problems.append({"key": f, "kind": "unit_missing",
                                 "message_zh": f"{item} 没写单位，按数值也判断不出；可用：{'、'.join(table)}。"})
                continue
        if not plausible(x):
            problems.append({"key": f, "kind": "implausible",
                             "message_zh": f"{item} {value:g} {unit_text} 远超人群范围，多半是单位写错；这一项没有用。"})
            continue
        if f in values and abs(values[f] - x) > 1e-9:
            problems.append({"key": f, "kind": "conflict", "message_zh": f"{item} 出现多次且数值不同，这一项没有用。"})
            values.pop(f)
            used.pop(f, None)
            conflicted.add(f)
            continue
        values[f] = x
        used[f] = f"{item} {r.get('value')} {unit_text}".strip() + ("（单位为推测）" if note else "")
    return values, used, problems, not_modelled


def drop_outside_training(values: Dict[str, float], used: Dict[str, str], ranges: Dict[str, List[float]],
                          problems: List[Dict[str, str]], lower: bool = True) -> List[str]:
    """Values the model never saw in training are not used (principle 10: no reading from a value held at the edge of
    the training range). `ranges` are in the model unit; with `lower` False only the upper end is checked (lab age v2:
    its lower ends are 0.1% quantiles that sit at assay floors, where a lower value means the same thing). Returns the
    features dropped; each gets a problem saying so."""
    dropped = []
    for f in list(values):
        lo, hi = (ranges.get(f) or [None, None])[:2]
        if lo is None or hi is None:
            continue
        x = values[f]
        if x > hi * (1 + 1e-9) or (lower and x < lo * (1 - 1e-9) - 1e-12):
            dropped.append(f)
            problems.append({"key": f, "kind": "outside_training_range",
                             "message_zh": f"{used.get(f, f)} 超出模型训练数据的范围（约 {lo:.3g}–{hi:.3g}，按模型单位），"
                                           "这一项没有用，也没有把它截到边界再算。"})
            values.pop(f)
            used.pop(f, None)
    return dropped


# ---- lab age v2 ------------------------------------------------------------------------------------------------------

def _walk(model: Dict[str, Any], x: List[Optional[float]]) -> List[float]:
    k = model["num_class"]
    raw = [0.0] * k
    for i, t in enumerate(model["trees"]):
        if not t["f"]:
            raw[i % k] += t["v"][0]
            continue
        node = 0
        f, thr, dl, mt, left, right = t["f"], t["t"], t["d"], t["m"], t["l"], t["r"]
        while node >= 0:
            v = x[f[node]]
            m = mt[node]
            if v is None and m == 2 or m == 1 and (v is None or v == 0.0):
                go = dl[node] == 1
            else:
                go = (0.0 if v is None else v) <= thr[node]
            node = left[node] if go else right[node]
        raw[i % k] += t["v"][-node - 1]
    top = max(raw)
    e = [math.exp(r - top) for r in raw]
    s = sum(e)
    return [v / s for v in e]


def age_distribution(meta: Dict[str, Any], values: Dict[str, float], sex: Optional[str]) -> Tuple[List[int], List[float]]:
    feats = meta["features"]
    x = [values.get(f) for f in feats[:-1]] + [1.0 if sex == "male" else 0.0 if sex == "female" else None]
    probs = _walk(meta["model"], x)
    edges = meta["bins"]
    ages = list(range(18, 81))
    dist = [0.0] * len(ages)
    for k, p in enumerate(probs):
        lo, hi = edges[k], (edges[k + 1] if k + 1 < len(edges) else 81)
        for a in range(lo, hi):
            dist[a - 18] += p / (hi - lo)
    return ages, dist


TOP_AGE = 110   # the extended age grid ends here; above 80 the labs carry no age information (training ages top-coded)


def tail_weights(lib: Library, sex: Optional[str]) -> List[float]:
    """How the probability of "80 and over" spreads over ages 80..TOP_AGE: a stationary population above 80, i.e. weight
    proportional to the chance of living from 80 to that age, from this library's survival baseline (US NHANES
    death follow-up, same-sex average risk). Unknown sex averages the two."""
    key = ("tail", str(lib.root), sex)
    if key not in _CACHE:
        model = survival_model(lib)
        sexes = [sex] if sex in ("male", "female") else ["male", "female"]
        acc = [0.0] * (TOP_AGE - 80 + 1)
        for sx in sexes:
            c = curve(model, sx, 80.0, _pop_mean_lp(model, sx, 80.0))
            w = [at(c, a - 80 + 0.5) for a in range(80, TOP_AGE + 1)]
            tot = sum(w)
            acc = [x + y / tot / len(sexes) for x, y in zip(acc, w)]
        _CACHE[key] = acc
    return _CACHE[key]


def extend_tail(lib: Library, dist: List[float], sex: Optional[str]) -> Tuple[List[int], List[float]]:
    """18..80(+) distribution -> 18..TOP_AGE, the 80+ mass spread by tail_weights."""
    w = tail_weights(lib, sex)
    top = dist[-1]
    return list(range(18, TOP_AGE + 1)), list(dist[:-1]) + [top * x for x in w]


def band_probabilities(ages: List[int], dist: List[float], bands: Any) -> Dict[str, float]:
    custom = reference.parse_bands(bands)
    if not custom:
        custom = default_age_bands()
    out = {lab: 0.0 for lab, _lo, _hi in custom}
    for a, p in zip(ages, dist):
        lab = reference.band_of(a, custom)
        if lab:
            out[lab] += p
    return {k: round(v, 4) for k, v in out.items()}


def bin_probabilities(dist80: List[float], edges: List[int]) -> Dict[str, float]:
    """The model's own 5-year bins (18-19, 20-24, ..., 75-79, 80+) from the 18..80(+) per-year distribution."""
    out = {}
    for k, lo in enumerate(edges):
        hi = edges[k + 1] if k + 1 < len(edges) else None
        lab = f"{lo}+" if hi is None else f"{lo}-{hi - 1}"
        out[lab] = round(sum(dist80[lo - 18:(hi - 18) if hi else None]), 4)
    return out


def default_age_bands() -> List[Tuple[str, int, int]]:
    return [(f"{a}-{b}" if b < 80 else f"{a}+", a, b if b < 80 else 200) for a, b in reference.BANDS]


# Highest band right? Checked on held-out NHANES 2017-2018 (tools/reference/check_lab_age_v2_bands.py -> lab_age_v2_bands.json;
# band sets fixed before it ran). Includes that cycle's analyser change, which reads people older than 2003-2016 did.
BAND_CHECK = {
    "held_out": "NHANES 2017-2018 (J), n=5227",
    "all": {"10-year": {"accuracy": 0.494, "balanced_accuracy": 0.478, "chance": 0.167}, "15-year": {"accuracy": 0.557, "balanced_accuracy": 0.563, "chance": 0.2}, "20-year": {"accuracy": 0.718, "balanced_accuracy": 0.709, "chance": 0.333}, "mean_error_by_true_age": {"18-29": 11.1, "30-44": 7.3, "45-59": 2.4, "60-74": -1.9, "75+": -4.1}},
    "21": {"10-year": {"accuracy": 0.393, "balanced_accuracy": 0.378, "chance": 0.167}, "15-year": {"accuracy": 0.447, "balanced_accuracy": 0.447, "chance": 0.2}, "20-year": {"accuracy": 0.616, "balanced_accuracy": 0.605, "chance": 0.333}, "mean_error_by_true_age": {"18-29": 16.9, "30-44": 9.3, "45-59": 1.2, "60-74": -6.1, "75+": -11.3}},
}


def lab_accuracy(meta: Dict[str, Any], n_used: int) -> Dict[str, Any]:
    """Held-out error for about as many items as were used (random subsets of 5, 9, 15, 21 items, or all of them)."""
    v = meta["validation"]
    kept = v.get("items_kept_random", {})
    n_all = len(meta["features"]) - 1
    sizes = sorted(int(k) for k in kept if k.isdigit())
    if n_used >= n_all or not sizes:
        key, basis = "all", f"all {n_all} items"
    else:
        below = [k for k in sizes if k <= n_used]
        key = str(below[-1] if below else sizes[0])
        basis = f"{key} items kept at random" + ("" if below else f" (you gave {n_used}: expect a larger error)")
    c = kept.get(key) or v["all_features"]
    return {"held_out": meta["training"]["held_out"], "mae_years": c["mae"], "coverage_90": c["coverage_90"],
            "basis": basis, "n_values_used": n_used,
            "mae_by_items_kept": {k: x["mae"] for k, x in kept.items()},
            "mae_if_guessing_the_mean": v["guess_training_mean"]["mae"],
            "band_check": {"basis": "all items" if n_used >= n_all else "21 items kept at random"
                           + ("" if n_used >= 21 else f" (you gave {n_used}: expect lower)"),
                           "held_out": BAND_CHECK["held_out"], **BAND_CHECK["all" if n_used >= n_all else "21"]}}


norm_sex = aliases.norm_sex  # the one sex reader shared with assess, the command line and run


def _as_list(v: Any) -> Optional[List[str]]:
    if v is None:
        return None
    if isinstance(v, str):
        return [x.strip() for x in v.replace("，", ",").replace("；", ",").split(",") if x.strip()]
    return [str(x) for x in v]


def lab_age(lib: Library, rows: List[Dict[str, Any]], sex: Optional[str], bands: Any = None) -> Dict[str, Any]:
    sex = norm_sex(sex)
    meta = lab_age_model(lib)
    tr = meta["training"]
    v = meta["validation"]
    head = {"method": "lab-age-v2", "tier": "library_reference",
            "label_zh": "化验年龄 v2：这些化验和体测“像多少岁的人”（本库用美国 NHANES 2003–2016 拟合，2017–2018 留出；不是已发表方法）",
            "model_card": model_card_lab_age(meta), **lib.stamp()}
    values, used, problems, not_modelled = read_rows(rows, meta["features"][:-1], meta.get("ranges", {}))
    drop_outside_training(values, used, meta.get("ranges", {}), problems, lower=False)
    if len(values) < 3:
        return {**head, "status": "abstained", "reason_zh": f"能用的化验/体测只有 {len(values)} 项，至少要 3 项才估计。",
                "problems": problems, "not_modelled": not_modelled}
    requested = reference.parse_bands(bands)
    custom = requested or default_age_bands()
    ages80, dist80 = age_distribution(meta, values, sex)
    ages, dist = extend_tail(lib, dist80, sex)
    cdf, acc = [], 0.0
    for p in dist:
        acc += p
        cdf.append(acc)
    pick = lambda q: ages[next((i for i, c in enumerate(cdf) if c >= q - 1e-12), len(ages) - 1)]  # noqa: E731
    est = sum(a * p for a, p in zip(ages, dist))
    bp = band_probabilities(ages, dist, custom and ",".join(lab for lab, _l, _h in custom))
    missing = [f for f in meta["features"][:-1] if f not in values]
    return {**head, "status": "ok",
            "outputs": {"age_estimate": round(est, 1), "median_age": pick(0.5), "interval_90": [pick(0.05), pick(0.95)],
                        "band_probability": bp, "bands_requested": bool(requested),
                        "band_probability_is": "the model's probability of each band (calibrated on its training years; see "
                                               "accuracy.band_check for how often the highest band was right on held-out people)",
                        **{k: v for k, v in reference.band_summary(ages, dist, custom, bp).items()
                           if k not in ("median_band", "densest_band_per_year")},   # one reading per band question: the probabilities
                        "bin_probability": bin_probabilities(dist80, meta["bins"]), "n_values_used": len(values),
                        "p_80_and_over": round(dist80[-1], 4),
                        "above_80": "training ages were top-coded at 80, so the probability of 80 and over is spread over "
                                    "80-110 by the population age distribution above 80 (US, this library's survival baseline)",
                        "sex_used": sex if sex in ("male", "female") else None},
            "distribution": {"ages": [18, 80], "p": [round(p, 5) for p in dist80], "note": "80 = 80 and over",
                             "bin_edges": meta["bins"], "bin_edges_are": "the model's own age bins (each spread evenly over its years)"},
            "used": used, "missing": {"features": missing, "handling": "not measured: the trees route a missing value as learned under random masking; nothing is filled in"},
            "problems": problems, "not_modelled": not_modelled + ([] if sex in ("male", "female") else ["sex (unknown: averaged over as learned in training)"]),
            "accuracy": lab_accuracy(meta, len(values)),
            "caveats_zh": ["美国成人人群训练，没有在中国人群验证；训练数据的年龄上限记为 80 岁，80 岁以上的概率按美国人群 80 岁以上的年龄分布分摊。",
                           "这是“这些数值像多少岁的人”，不是生物年龄；与实际年龄之差没有验证过与健康结局的关系。"]}


# P(A older) checked on held-out NHANES 2017-2018 same-sex pairs (tools/reference/check_lab_age_v2_pairs.py ->
# lab_age_v2_pairs.json): calibrated; numbers for 21 items kept at random, concordance 0.855 with all items (refit 2026-12-02).
PAIR_CHECK = {"held_out": "NHANES 2017-2018 same-sex pairs", "concordance_21_items": 0.763, "concordance_all_items": 0.855,
              "right_by_P_21_items": {"0.5-0.6": 0.554, "0.6-0.7": 0.692, "0.7-0.8": 0.777, "0.8-0.9": 0.897, "0.9-1.0": 0.978}}


def p_older(dist_a: List[float], dist_b: List[float]) -> float:
    """P(A's age > B's age) for two independent distributions on the same age grid; ties count half."""
    ta, tb = sum(dist_a) or 1.0, sum(dist_b) or 1.0     # outputs are rounded; renormalise
    dist_a, dist_b = [p / ta for p in dist_a], [p / tb for p in dist_b]
    cum_b, acc = [], 0.0
    for p in dist_b:
        cum_b.append(acc)
        acc += p
    return sum(pa * (cb + 0.5 * pb) for pa, cb, pb in zip(dist_a, cum_b, dist_b))


def model_card_lab_age(meta: Dict[str, Any]) -> Dict[str, Any]:
    tr = meta["training"]
    return {"tier": "library_reference", "training_data": tr["data"], "held_out": tr["held_out"], "excluded_cycles": tr["excluded_cycles"],
            "n_train": tr["n_train_people"], "held_out_results": meta["validation"]["all_features"], "method": meta["method"],
            "file": str(LAB_AGE_FILE)}


# ---- survival v2 -----------------------------------------------------------------------------------------------------

def _chol(a: List[List[float]]) -> List[List[float]]:
    n = len(a)
    L = [[0.0] * n for _ in range(n)]
    for i in range(n):
        Li = L[i]
        for j in range(i + 1):
            Lj = L[j]
            s = a[i][j] - sum(Li[k] * Lj[k] for k in range(j))
            if i == j:
                Li[j] = math.sqrt(max(s, 1e-10))
            else:
                Li[j] = s / Lj[j]
    return L


def _solve(L: List[List[float]], b: List[float]) -> List[float]:
    n = len(b)
    y = [0.0] * n
    for i in range(n):
        y[i] = (b[i] - sum(L[i][k] * y[k] for k in range(i))) / L[i][i]
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (y[i] - sum(L[k][i] * x[k] for k in range(i + 1, n))) / L[i][i]
    return x


def _inverse(L: List[List[float]]) -> List[List[float]]:
    n = len(L)
    cols = [_solve(L, [1.0 if i == j else 0.0 for i in range(n)]) for j in range(n)]
    return [[cols[j][i] for j in range(n)] for i in range(n)]


def _conditional(normal: Dict[str, Any], x: List[Optional[float]]):
    """Conditional mean and covariance of the missing entries of a multivariate normal given the observed ones.

    Uses the covariance when few entries are observed and the precision matrix when few are missing, so the work is
    cubic in the smaller of the two."""
    mu, S, P = normal["mean"], normal["cov"], normal["precision"]
    o = [i for i, v in enumerate(x) if v is not None]
    m = [i for i, v in enumerate(x) if v is None]
    if not m:
        return m, [], []
    d = [x[i] - mu[i] for i in o]
    if len(m) <= len(o):
        L = _chol([[P[i][j] for j in m] for i in m])
        cov = _inverse(L)
        rhs = [sum(P[i][o[k]] * d[k] for k in range(len(o))) for i in m]
        shift = _solve(L, rhs)
        mean = [mu[i] - shift[a] for a, i in enumerate(m)]
        return m, mean, cov
    L = _chol([[S[i][j] for j in o] for i in o])
    r = _solve(L, d)
    mean = [mu[i] + sum(S[i][o[k]] * r[k] for k in range(len(o))) for i in m]
    W = [_solve(L, [S[i][j] for j in o]) for i in m]
    cov = [[S[i][j] - sum(S[i][o[k]] * W[b][k] for k in range(len(o))) for b, j in enumerate(m)] for i in m]
    return m, mean, cov


GH = [(-2.651961356835233, 0.0009717812450995), (-1.673551628767471, 0.0545155828191270), (-0.816287882858965, 0.4256072526101278),
      (0.0, 0.8102646175568073), (0.816287882858965, 0.4256072526101278), (1.673551628767471, 0.0545155828191270),
      (2.651961356835233, 0.0009717812450995)]   # Gauss-Hermite (physicists'), 7 nodes; weights sum to sqrt(pi)


def _transform(kind: str, x: float) -> Optional[float]:
    if kind == "none":
        return x
    if kind == "log":
        return math.log(x) if x > 0 else None
    if kind == "log1p":
        return math.log1p(x) if x >= 0 else None
    raise ValueError(kind)


def linear_predictor(model: Dict[str, Any], age: float, sex: str, values: Dict[str, float], background: Dict[str, float]):
    """-> (mean lp, variance of lp from the missing inputs, imputed {feature: value on the z scale})."""
    base, labs = model["base"], {d["name"]: d["transform"] for d in model["labs"]}
    mean, sd, clip = model["scale"]["mean"], model["scale"]["sd"], model["z_clip"]
    z: List[Optional[float]] = []
    for j, f in enumerate(base):
        if f in labs:
            raw = values.get(f)
            t = _transform(labs[f], raw) if raw is not None else None
            z.append(None if t is None else max(-clip, min(clip, (t - mean[j]) / sd[j])))
        else:
            raw = background.get(f)
            if raw is not None and f == "rx_count":
                raw = math.log1p(raw)
            z.append(None if raw is None else (raw - mean[j]) / sd[j])
    x = [(age - 50) / 15] + z
    m, cm, cv = _conditional(model["normal"][sex], x)
    zm = list(z)
    zv = [0.0] * len(z)
    for k, i in enumerate(m):
        j = i - 1
        val = cm[k]
        f = base[j]
        if f not in labs and f != "rx_count" and f not in ("self_rated_health", "education"):
            lo, hi = (0 - mean[j]) / sd[j], (1 - mean[j]) / sd[j]   # a yes/no answer imputed as a probability in [0, 1]
            val = max(lo, min(hi, val))
        zm[j] = val
        zv[j] = max(cv[k][k], 0.0)
    beta = model["beta"]
    lp = 0.0
    grad = [0.0] * len(z)
    for j, f in enumerate(base):
        b = beta.get(f, 0.0)
        lp += b * zm[j]
        grad[j] = b
        q = beta.get(f + "^2")
        if q is not None:
            lp += q * min(zm[j] ** 2 + zv[j], 16.0)
            grad[j] += 2 * q * zm[j]
    lp -= model["lp_center"]
    var = 0.0
    for a, i in enumerate(m):
        for b_, j in enumerate(m):
            var += grad[i - 1] * cv[a][b_] * grad[j - 1]
    imputed = {base[i - 1]: zm[i - 1] for i in m}
    return lp, max(var, 0.0), imputed


def _log_h0(base: Dict[str, Any], sex: str, a: float) -> float:
    p = base[sex]
    s = [a - 60] + [max(a - k, 0.0) for k in base["knots"]]
    return p["intercept"] + sum(c * v for c, v in zip(p["slopes"], s))


STEP = 0.25
MAX_AGE = 121.0   # the oldest age a 20-year horizon from 100 reaches; the baseline is extrapolated past the data


def curve(model: Dict[str, Any], sex: str, age: float, lp: float) -> List[float]:
    """S(t) at t = 0, STEP, 2*STEP, ... up to MAX_AGE."""
    base = model["baseline"]
    n = max(1, int(math.ceil((MAX_AGE - age) / STEP)))
    out = [1.0]
    cum = 0.0
    for k in range(n):
        t = (k + 0.5) * STEP
        h = math.exp(_log_h0(base, sex, age + t) + lp * (base["theta"] + base["gamma"] * min(t, base["t_cap"])))
        cum += h * STEP
        out.append(math.exp(-cum))
    return out


def marginal_curve(model: Dict[str, Any], sex: str, age: float, lp: float, var: float) -> List[float]:
    if var < 1e-8:
        return curve(model, sex, age, lp)
    sdv = math.sqrt(2 * var)
    acc = None
    for node, w in GH:
        c = curve(model, sex, age, lp + sdv * node)
        acc = [w * v for v in c] if acc is None else [a + w * v for a, v in zip(acc, c)]
    return [a / math.sqrt(math.pi) for a in acc]


def at(c: List[float], years: float) -> float:
    k = years / STEP
    i = int(k)
    if i >= len(c) - 1:
        return c[-1] if i == len(c) - 1 else 0.0
    return c[i] + (c[i + 1] - c[i]) * (k - i)


def parse_survival_bands(text: Any) -> List[Tuple[str, float, float]]:
    """'0-5,5-10,10-15,15+' -> [(label, from, to)] in years from now; to = inf for 'N+'."""
    if text in (None, "", []):
        text = "0-5,5-10,10-15,15+"
    out = []
    for lab, lo, hi in reference.parse_bands(text, continuous=True) or []:
        out.append((lab, float(lo), math.inf if hi >= 200 else float(hi)))
    return out


def band_probs(c: List[float], bands: List[Tuple[str, float, float]]) -> Dict[str, float]:
    return {lab: round(at(c, lo) - (0.0 if hi == math.inf else at(c, hi)), 4) for lab, lo, hi in bands}


IF_DIES_HORIZON = 20.0   # the longest horizon the model reports (5/10/15/20 y); fixed by that, not by any benchmark
# Checked once, evaluation only, on NHANES 2001-2002 decedents (follow-up to 18.5 y; tools/reference/check_death_bands_2001.py
# writes death_bands_2001_2002.json next to it): the highest band of this conditional reading, bands 0-5/5-10/10-15/15+,
# was right for 0.393 balanced accuracy (chance 0.25), the unconditional reading for 0.393 (rerun 2026-12-02 on the refit model).
IF_DIES_CHECK = {"cohort": "NHANES 2001-2002 decedents (n=1,391, evaluation only)", "bands": "0-5, 5-10, 10-15, 15+",
                 "balanced_accuracy_of_highest_band": 0.393, "chance": 0.25,
                 # tools/reference/death_bands_2001_2002.json, "if_dies_within, with history": the highest band was the open last
                 # band for 48% of decedents, whose true share was 17% (follow-up there ended by 18.5 years, before the horizon)
                 "highest_is_last_band_share": 0.459, "true_last_band_share": 0.17, "follow_up_max_years": 18.5,
                 # same file, added 2026-12-02 (bins fixed before the run): age and sex alone (the same-age, same-sex
                 # average's highest band), and how often the highest band was right by its lead over the second. The lead
                 # is not shown in the hook: a host told a small lead was no better than age and sex fell back on the
                 # all-outcomes line instead of its own judgment (dev run 2026-12-02); kept here as data
                 "age_sex_only_balanced_accuracy": 0.349, "age_sex_only_accuracy": 0.295,
                 "right_by_lead": [(0.0, 0.10, 0.309, 0.687), (0.10, 0.20, 0.359, 0.212), (0.20, 1.01, 0.617, 0.101)]}


def if_dies_within(c: List[float], bands: List[Tuple[str, float, float]], horizon: float = IF_DIES_HORIZON) -> Dict[str, Any]:
    """Given death within `horizon` years: the probability that it falls in each band (bands cut at the horizon; an
    open band "N+" becomes "N-horizon"). The bands' probabilities sum to 1 when they cover 0..horizon."""
    p_dies = 1.0 - at(c, horizon)
    out: Dict[str, float] = {}
    for lab, lo, hi in bands:
        if lo >= horizon:
            continue
        top = min(hi, horizon)
        name = lab if hi <= horizon else f"{lo:g}-{horizon:g}"
        out[name] = (at(c, lo) - at(c, top)) / p_dies if p_dies > 1e-9 else 0.0
    return {"horizon_years": horizon, "p_dies_within": p_dies, "band_probability": out}


def population_curves(model: Dict[str, Any], sex: str, age: float) -> List[List[float]]:
    pq = model["population_lp_quantiles"]
    a = int(round(min(max(age, pq["ages"][0]), pq["ages"][1])))
    return [curve(model, sex, age, q) for q in pq[sex][a - pq["ages"][0]]]


def survival_core(model: Dict[str, Any], age: float, sex: str, values: Dict[str, float], background: Dict[str, float],
                  horizons: Sequence[int] = (5, 10, 15, 20), bands: Any = None, with_population: bool = False) -> Dict[str, Any]:
    lp, var, imputed = linear_predictor(model, age, sex, values, background)
    c = marginal_curve(model, sex, age, lp, var)
    out: Dict[str, Any] = {"lp": lp, "lp_sd_from_missing": math.sqrt(var), "imputed": imputed, "curve": c,
                           "survival": {str(h): at(c, h) for h in horizons}}
    out["log_hazard_at_exam"] = _log_h0(model["baseline"], sex, age) + lp * model["baseline"]["theta"]
    if bands is not None or with_population:
        bl = parse_survival_bands(bands)
        bp = band_probs(c, bl)
        out["band_probability"] = bp
        if with_population:
            pops = population_curves(model, sex, age)
            pop = {lab: sum(band_probs(pc, bl)[lab] for pc in pops) / len(pops) for lab, _lo, _hi in bl}
            out["population_band_probability"] = {k: round(v, 4) for k, v in pop.items()}
            out["likelihood_ratio"] = {k: (round(bp[k] / pop[k], 3) if pop[k] > 1e-6 else None) for k in bp}
            out["population_survival"] = {str(h): round(sum(at(pc, h) for pc in pops) / len(pops), 4) for h in horizons}
            cond = if_dies_within(c, bl)
            pcs = [if_dies_within(pc, bl)["band_probability"] for pc in pops]
            pcond = {k: sum(x[k] for x in pcs) / len(pcs) for k in cond["band_probability"]}
            out["if_dies_within"] = {
                "horizon_years": cond["horizon_years"], "p_dies_within": round(cond["p_dies_within"], 4),
                "band_probability": {k: round(v, 4) for k, v in cond["band_probability"].items()},
                "population_band_probability": {k: round(v, 4) for k, v in pcond.items()},
                "likelihood_ratio": {k: (round(v / pcond[k], 3) if pcond[k] > 1e-6 else None) for k, v in cond["band_probability"].items()}}
    return out


def _fold_term(text: Any) -> str:
    import unicodedata
    return re.sub(r"[\s_\-]+", " ", unicodedata.normalize("NFKC", str(text)).casefold()).strip()


_COND_INDEX = {_fold_term(t): t for t in NEW_CONDITIONS}
_COND_INDEX.update({_fold_term(k): v for k, v in CONDITION_SYNONYMS.items()})
_NOT_MODELLED_INDEX = {_fold_term(t) for t in NOT_MODELLED_CONDITIONS}
_MED_INDEX = {_fold_term(t): t for t in NEW_MEDICATIONS}
_MED_INDEX.update({_fold_term(k): v for k, v in MEDICATION_SYNONYMS.items()})


DRUG_FILE = Path("data") / "reference" / "drug_classes.json.gz"


def drug_names(lib: Optional[Library]) -> Dict[str, List[str]]:
    """Generic medicine name (folded) -> survival-v2 medicine classes, from the NHANES drug file the model was fitted
    with (an empty list: a recognised medicine with no modelled class). Empty when the library has no such file."""
    if lib is None or not (lib.root / DRUG_FILE).is_file():
        return {}
    key = ("drugs", str(lib.root))
    if key not in _CACHE:
        _CACHE[key] = {_fold_term(k): v for k, v in _load(lib, DRUG_FILE)["names"].items()}
    return _CACHE[key]


def drug_classes(text: Any, drugs: Dict[str, List[str]]) -> Optional[set]:
    """Model medicine terms of a medicine as written ("A; B" or "A/B" for a combined product), by the NHANES drug file
    (whole name first, then each ingredient); None when no part is in the file."""
    key = _fold_term(re.sub(r"\s*[(（][^()（）]*[)）]", "", str(text)))
    if not drugs or not key:
        return None
    if key in drugs:
        return set(drugs[key])
    parts = [p.strip() for p in re.split(r"\s*[;/+；]\s*|\s+and\s+", key) if p.strip()]
    found = [drugs.get(p) for p in parts]
    if len(parts) < 2 or any(f is None for f in found):
        return None
    return {t for f in found for t in f}


def canonical_term(text: Any, kind: str) -> Optional[str]:
    """A condition or medicine as written -> the listed term, or None when it is not recognised."""
    key = _fold_term(re.sub(r"\s*[(（][^()（）]*[)）]", "", str(text)))   # "diabetes (on tablets)": the bracket is a remark
    if not key:
        return None
    index = _COND_INDEX if kind == "condition" else _MED_INDEX
    if key in index:
        return index[key]
    if kind == "medication":
        word = key.replace(" ", "")
        for stem, term in MEDICATION_STEMS:
            if word.endswith(stem):
                return term
    return None


_SMOKING_WORDS = {"current smoker": "current", "smoker": "current", "smokes": "current", "yes": "current", "吸烟者": "current",
                  "抽烟": "current", "former smoker": "former", "ex smoker": "former", "quit": "former", "已戒烟": "former",
                  "non smoker": "never", "nonsmoker": "never", "never smoked": "never", "no": "never", "不抽烟": "never"}


def _smoking_key(v: Any) -> str:
    if v is True:
        return "current"
    key = _fold_term(v)
    return _SMOKING_WORDS.get(key, key)


# entries that say the answer is not known ("N/A", "unknown", "不详"): not the same as "none"; the list stays unknown
_UNKNOWN_WORDS = {"n/a", "na", "n.a.", "unknown", "not known", "don't know", "dont know", "?",
                  "不详", "未知", "不知道", "不清楚", "待查", "不确定"}


def _is_unknown_word(text: Any) -> bool:
    import unicodedata
    key = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", str(text)).strip().casefold()).strip(" .。;；,，")
    return key in _UNKNOWN_WORDS or str(text).strip().casefold() in _UNKNOWN_WORDS


def _list_state(words: List[str]) -> Tuple[List[str], bool]:
    """(words with "unknown" entries removed, whether an explicit "none" was written)."""
    rest = [w for w in words if not _is_unknown_word(w)]
    return [w for w in rest if not aliases.is_none_word(w)], any(aliases.is_none_word(w) for w in rest)


def _map_terms(words: List[str], kind: str, drugs: Optional[Dict[str, List[str]]] = None) -> Tuple[Dict[str, set], List[str], List[str]]:
    """Words of a history or medicine list -> ({word: listed terms}, unrecognised words, words recognised but not part
    of this model). "none" / "无" / "没有" mean the list is empty. A word the intervention checker knows (advise's
    vocabulary, e.g. gout) but this model does not use is not an unknown word: it does not make the whole list unknown."""
    from . import advise  # the shared condition and medicine vocabulary (advise imports nothing from here)
    mapped: Dict[str, set] = {}
    unread: List[str] = []
    other: List[str] = []
    listed = set(NEW_CONDITIONS if kind == "condition" else NEW_MEDICATIONS)
    for w in words:
        if aliases.is_none_word(w):
            continue
        t = canonical_term(w, kind)
        if t is not None:
            mapped[w] = {t}
            continue
        if kind == "condition" and _fold_term(re.sub(r"\s*[(（][^()（）]*[)）]", "", w)) in _NOT_MODELLED_INDEX:
            other.append(w)
            continue
        if kind == "medication":
            got = drug_classes(w, drugs or {})
            if got is not None:
                if got & listed:
                    mapped[w] = got & listed
                else:
                    other.append(w)
                continue
        read = advise.read_terms("conditions" if kind == "condition" else "medications", [w])
        terms = set(read["present"]) & listed
        if terms:
            mapped[w] = terms
        elif read["present"] or read["ignored"]:
            other.append(w)
        else:
            unread.append(w)
    return mapped, unread, other


def background_from(spec: Optional[Dict[str, Any]], model: Dict[str, Any],
                    assumptions: Optional[List[str]] = None, drugs: Optional[Dict[str, List[str]]] = None
                    ) -> Tuple[Dict[str, float], Dict[str, str], List[str], List[Dict[str, str]]]:
    """Structured background -> (model values, how each was set, not modelled terms, problems). `assumptions`, when
    given, receives one plain sentence per assumption made about what was not written (others counted as absent, or a
    list treated as unknown)."""
    assumptions = [] if assumptions is None else assumptions
    bg: Dict[str, float] = {}
    how: Dict[str, str] = {}
    nm: List[str] = []
    problems: List[Dict[str, str]] = []
    if not spec:
        return bg, how, nm, problems
    unknown_c = {canonical_term(x, "condition") or x for x in (_as_list(spec.get("conditions_unknown")) or [])}
    conds = _as_list(spec.get("conditions"))
    if conds is not None:
        words, said_none = _list_state(conds)
        mapped, unread, known_other = _map_terms(words, "condition")
        if known_other:
            nm += [f"condition {c} (recognised; not part of this model)" for c in known_other]
        text_list = "conditions" in ((spec.get("_from_text") or []))
        if not unread and not mapped and not said_none and not (text_list and known_other):
            # an empty list, "N/A", or only conditions this model does not use (gout): nothing says the modelled
            # conditions are absent, so they stay unknown (imputed), not "no". A person's own history statement read
            # from the text ("history of arthritis") is the whole list as written, so there the others count as absent
            why = (f"only conditions this model does not use were given ({', '.join(known_other)})" if known_other
                   else "the list was empty or said not known (N/A)")
            how["conditions"] = (f"{why}; the modelled conditions are treated as unknown (imputed from the other inputs), "
                                 "not as absent. To count them as absent, say so (conditions: none)")
            assumptions.append(f"病史：{'只列了本模型不用的病（' + '、'.join(known_other) + '）' if known_other else '为空或写的是“不详/N/A”'}，"
                               "模型里的病按“未知”推算，没有当作“没有”。")
        elif unread:
            # one unreadable term makes "everything not listed is absent" unsafe: the conditions recognised in the list
            # count as present, every other condition stays unknown (imputed), none is taken as absent
            nm += [f"condition {c} (not recognised)" for c in unread]
            for term, names in CONDITION_TERMS.items():
                hit = sorted(c for c, ts in mapped.items() if ts & set(names))
                if hit and term not in unknown_c:
                    bg[term] = 1.0
                    how[term] = f"given ({', '.join(hit)})"
            how["conditions"] = (f"not recognised: {', '.join(unread)}; the conditions recognised count as present, all others "
                                 f"are treated as unknown (imputed from the other inputs), not as absent. Use the listed terms: "
                                 f"{', '.join(NEW_CONDITIONS)}")
            problems.append({"key": "conditions", "kind": "term_not_recognised",
                             "message_zh": f"病史里有不认识的词（{'、'.join(unread)}）：认出的病按“有”计，其余病史按“未知”处理，没有当作“没有”。"})
        else:
            for term, names in CONDITION_TERMS.items():
                if term in unknown_c or any(n in unknown_c for n in names):
                    continue
                hit = sorted(c for c, ts in mapped.items() if ts & set(names))
                bg[term] = 1.0 if hit else 0.0
                how[term] = f"given ({', '.join(hit)})" if hit else "not in the list of conditions given: taken as absent"
            absent = [t for t in CONDITION_TERMS if bg.get(t) == 0.0]
            if absent:
                given = "、".join(list(mapped) + known_other)
                assumptions.append(f"病史只写了：{given}；其余按“没有”计（{'、'.join(absent)}）。若其中有未写的病，结果会变。"
                                   if given else f"病史写明“无”：模型里的病都按“没有”计（{'、'.join(absent)}）。")
    meds = _as_list(spec.get("medications"))
    if meds is not None:
        words, said_none = _list_state(meds)
        mapped, unread, known_other = _map_terms(words, "medication", drugs)
        if known_other:
            nm += [f"medication {m} (recognised; not part of this model)" for m in known_other]
        text_list = "medications" in ((spec.get("_from_text") or []))
        if not unread and not mapped and not said_none and not (text_list and known_other):
            why = (f"only medicines this model does not use were given ({', '.join(known_other)})" if known_other
                   else "the list was empty or said not known (N/A)")
            how["medications"] = (f"{why}; the modelled medicine classes are treated as unknown (imputed), not as not taken. "
                                  "To count them as not taken, say so (medications: none)")
            assumptions.append(f"用药：{'只列了本模型不用的药（' + '、'.join(known_other) + '）' if known_other else '为空或写的是“不详/N/A”'}，"
                               "模型里的药物类别按“未知”推算，没有当作“没用”。")
        elif unread:
            nm += [f"medication {m} (not recognised)" for m in unread]
            for term, names in MEDICATION_TERMS.items():
                hit = sorted(m for m, ts in mapped.items() if ts & set(names))
                if hit:
                    bg[term] = 1.0
                    how[term] = f"given ({', '.join(hit)})"
            how["medications"] = (f"not recognised: {', '.join(unread)}; the medicine classes recognised count as taken, all "
                                  f"others are treated as unknown (imputed), not as not taken. Use the listed terms: "
                                  f"{', '.join(NEW_MEDICATIONS)}")
            problems.append({"key": "medications", "kind": "term_not_recognised",
                             "message_zh": f"用药里有不认识的词（{'、'.join(unread)}）：认出的药物类别按“在用”计，其余按“未知”处理，没有当作“没用”。"})
        else:
            for term, names in MEDICATION_TERMS.items():
                hit = sorted(m for m, ts in mapped.items() if ts & set(names))
                bg[term] = 1.0 if hit else 0.0
                how[term] = f"given ({', '.join(hit)})" if hit else "not in the list of medicines given: taken as not taken"
            absent = [t for t in MEDICATION_TERMS if bg.get(t) == 0.0]
            if absent:
                given = "、".join(list(mapped) + known_other)
                assumptions.append(f"用药只写了：{given}；其余药物类别按“没用”计（{'、'.join(absent)}）。若有未写的药，结果会变。"
                                   if given else "用药写明“无”：模型里的药物类别都按“没用”计。")
            if said_none and not mapped and not known_other and spec.get("rx_count") is None:
                bg["rx_count"] = 0.0
                how["rx_count"] = "no prescription medicines given: 0"
    if (spec.get("rx_count") is not None and "rx_count" in (spec.get("_from_text") or []) and meds is not None
            and _list_state(meds)[0] and not any(canonical_term(w, "medication") or drug_classes(w, drugs or {}) is not None
                                                 for w in _list_state(meds)[0])):
        spec = {**spec, "rx_count": None}   # a count of entries none of which reads as a medicine is not a medicine count
    if spec.get("rx_count") is not None:
        try:
            bg["rx_count"] = max(0.0, float(spec["rx_count"]))
            how["rx_count"] = "given"
        except (TypeError, ValueError):
            problems.append({"key": "rx_count", "message_zh": "处方药数量要写成数字。"})
    if spec.get("smoking") is not None:
        s = SMOKING.get(_smoking_key(spec["smoking"]))
        if s is None:
            problems.append({"key": "smoking", "message_zh": "吸烟状态用 never / former / current。"})
        else:
            bg["smoking_current"], bg["smoking_former"] = s
            how["smoking_current"] = how["smoking_former"] = f"given ({spec['smoking']})"
    if spec.get("self_rated_health") is not None:
        h = HEALTH.get(str(spec["self_rated_health"]).strip().lower())
        if h is None:
            problems.append({"key": "self_rated_health", "message_zh": "自评健康用 excellent / very_good / good / fair / poor。"})
        else:
            bg["self_rated_health"] = float(h)
            how["self_rated_health"] = f"given ({spec['self_rated_health']})"
    if spec.get("activity_limited") is not None:
        v = spec["activity_limited"]
        bg["activity_limited"] = 1.0 if (v is True or str(v).strip().lower() in ("yes", "true", "1", "是", "y")) else 0.0
        how["activity_limited"] = f"given ({v})"
    if spec.get("education") is not None:
        e = EDUCATION.get(str(spec["education"]).strip().lower())
        if e is None:
            problems.append({"key": "education", "message_zh": "教育程度用 less_than_9th_grade / 9_11th_grade / high_school / some_college / college_graduate。"})
        else:
            bg["education"] = float(e)
            how["education"] = f"given ({spec['education']})"
    return bg, how, nm, problems


def survival(lib: Library, rows: List[Dict[str, Any]], age: Any, sex: Optional[str], background: Optional[Dict[str, Any]] = None,
             bands: Any = None) -> Dict[str, Any]:
    sex = norm_sex(sex)
    model = survival_model(lib)
    head = {"method": "survival-v2", "tier": "library_reference",
            "label_zh": "生存模型 v2：按年龄、性别、化验、体测和病史等估计今后 5–20 年存活概率（本库用美国 NHANES 2003–2018 及死亡随访拟合，2005–2006 留出；不是已发表方法）",
            "model_card": model_card_survival(model), **lib.stamp()}
    try:
        age_f = float(age)
    except (TypeError, ValueError):
        return {**head, "status": "abstained", "reason_zh": "需要实际年龄：这个模型以年龄为时间尺度。"}
    if sex not in ("male", "female"):
        return {**head, "status": "abstained", "reason_zh": "需要性别：男女的基线死亡率不同。"}
    if not 18 <= age_f <= 100:
        return {**head, "status": "abstained", "reason_zh": "年龄超出 18–100 岁，模型不适用。"}
    ranges = survival_ranges(model)
    feats = [d["name"] for d in model["labs"]]
    values, used, problems, not_modelled = read_rows(rows, feats, ranges)
    dropped = drop_outside_training(values, used, ranges, problems)
    extreme = sorted({q["key"] for q in problems if q.get("kind") in ("implausible", "outside_training_range")})
    if len(extreme) >= 2 and len(extreme) >= len(values):
        # most of what was given lies outside anything the model saw: a reading from the rest would describe someone else
        return {**head, "status": "abstained", "problems": problems,
                "reason_zh": f"{len(extreme)} 项数值超出人群或训练范围（{'、'.join(extreme)}），多于可用的 {len(values)} 项："
                             "这样的数值多半提示急症或录入错误，模型没有依据，不给存活概率。请先核对这些数值。"}
    assumptions: List[str] = []
    bg, how, nm, bproblems = background_from(background, model, assumptions, drugs=drug_names(lib))
    from_text = set((background or {}).get("_from_text") or [])
    if from_text:
        src = {"conditions": set(CONDITION_TERMS) | {"conditions"}, "medications": set(MEDICATION_TERMS) | {"medications"},
               "rx_count": {"rx_count"}, "education": {"education"}, "smoking": {"smoking_current", "smoking_former"},
               "self_rated_health": {"self_rated_health"}, "activity_limited": {"activity_limited"}}
        for part in from_text:
            for k in src.get(part, ()):
                if k in how:
                    how[k] += " [read from the text]"
    try:
        sb = parse_survival_bands(bands)
    except LKError:
        raise
    core = survival_core(model, age_f, sex, values, bg, bands=bands, with_population=True)
    c = core["curve"]
    imputed = sorted(core["imputed"])
    known_bg = sorted(bg)
    caveats = ["美国 NHANES 人群训练，没有在中国人群验证；死亡随访最长约 16 年，20 年存活是沿年龄外推的。",
               "缺项不按“正常”处理：用已知信息推算其条件期望，并把推算的不确定性计入存活曲线。"]
    if age_f > 85:
        caveats.append("85 岁以上训练样本很少，基线是外推的。")
    if age_f + 20 > 100:
        caveats.append(f"{age_f:g} 岁再过 20 年超过 100 岁：这段存活曲线沿基线外推到 {MAX_AGE:g} 岁，不是数据直接给出的。")
    if not values and not bg:
        caveats.append("只有年龄和性别：结果相当于同龄同性别人群的平均。")
    if dropped:
        caveats.append(f"{len(dropped)} 项数值超出训练范围（{'、'.join(dropped)}），没有使用：这样极端的数值多半提示急症或录入错误，"
                       "模型对此没有依据，结果只反映其余各项，请先核对这些数值。")
    life_q = {}
    for q in (0.5, 0.25, 0.75):
        idx = next((i for i, s in enumerate(c) if s <= q), None)
        life_q[str(q)] = None if idx is None else round(age_f + idx * STEP, 1)
    return {**head, "status": "ok",
            "outputs": {"survival_probability": {k: (round(v, 4) if v >= 0.001 else float(f"{v:.3g}")) for k, v in core["survival"].items()},
                        "population_survival_same_age_sex": core["population_survival"],
                        "band_probability": core["band_probability"], "bands_are": "years from now until death",
                        "bands_total_probability": round(sum(core["band_probability"].values()), 4),
                        "population_band_probability": core["population_band_probability"],
                        "likelihood_ratio": core["likelihood_ratio"],
                        "likelihood_ratio_is": "each band's probability relative to people of the same age and sex (times the same-age average)",
                        "if_dies_within": {**core["if_dies_within"],
                                           "is": f"given death within the next {IF_DIES_HORIZON:g} years, when it happens: each band's "
                                                 "probability among those deaths (an open last band is cut at the horizon). "
                                                 "Use it when death is taken as given (how long someone who died survived; "
                                                 "'if it happens, when'); use band_probability for how long someone will live from now.",
                                           "check": IF_DIES_CHECK},
                        "age_at_death_quantiles": {"median": life_q["0.5"], "25%_die_by": life_q["0.75"], "75%_die_by": life_q["0.25"]},
                        "log_hazard_vs_same_age_sex_average": round(core["lp"] - _pop_mean_lp(model, sex, age_f), 3),
                        "n_values_used": len(values), "n_background_known": len(known_bg),
                        "n_values_outside_training_range": len(dropped)},
            "used": used, "background_used": how, "background_assumptions_zh": assumptions,
            "missing": {"features": imputed, "handling": "conditional mean given age, sex and the observed inputs (multivariate normal fitted on the training data); survival averaged over the remaining spread",
                        "lp_sd_from_missing": round(core["lp_sd_from_missing"], 3)},
            "problems": problems + bproblems, "not_modelled": not_modelled + nm + NOT_MODELLED_ALWAYS, "caveats_zh": caveats,
            "_curve": c, "_age": age_f}


def survival_ranges(model: Dict[str, Any]) -> Dict[str, List[float]]:
    """Plausible range of each lab in the model unit: training mean +- 4.5 SD on the model's own scale (so the survival
    model needs only its own file)."""
    key = ("ranges", id(model))
    if key not in _CACHE:
        base, mean, sd = model["base"], model["scale"]["mean"], model["scale"]["sd"]
        inv = {"none": lambda x: x, "log": math.exp, "log1p": math.expm1}
        out = {}
        for d in model["labs"]:
            j = base.index(d["name"])
            f = inv[d["transform"]]
            out[d["name"]] = [max(0.0, f(mean[j] - 4.5 * sd[j])), f(mean[j] + 4.5 * sd[j])]
        _CACHE[key] = out
    return _CACHE[key]


def _pop_mean_lp(model: Dict[str, Any], sex: str, age: float) -> float:
    pq = model["population_lp_quantiles"]
    a = int(round(min(max(age, pq["ages"][0]), pq["ages"][1])))
    qs = pq[sex][a - pq["ages"][0]]
    return sum(qs) / len(qs)


# Two people, held out (tools/reference/check_survival_pairs.py writes survival_v2_pairs.json): NHANES 2005-2006 (D), not
# used in fitting; 4,000 random adult pairs whose order is known (Harrell); P bins fixed before the run, as for the lab
# age pairs. How often the person the engine favours (P(survives longer from now)) really outlived the other.
SURVIVAL_PAIR_CHECK = {"held_out": "NHANES 2005-2006 (held out of fitting), 4,000 random adult pairs whose order is known",
                       "age_sex_only_concordance": 0.87,
                       "with history": {"concordance": 0.899, "right_by_P": {"0.5-0.6": 0.48, "0.6-0.7": 0.586, "0.7-0.8": 0.72, "0.8-0.9": 0.837, "0.9-1.0": 0.975}},
                       "without history": {"concordance": 0.896, "right_by_P": {"0.5-0.6": 0.492, "0.6-0.7": 0.621, "0.7-0.8": 0.742, "0.8-0.9": 0.836, "0.9-1.0": 0.973}}}


# Two people of known order split by what is known about them (tools/reference/check_survival_decedent_pairs.py writes
# survival_v2_decedent_pairs.json; settings, age-gap strata and P bins fixed before it ran, nothing fitted). The random
# pairs above are mostly decades apart, so their 0.9 says little about two people of similar age. "both died": both died
# during follow-up, so "who survived longer after the examination" = "who died first"; "order known": Harrell's rule,
# one may still be alive. With history; NHANES 2005-2006 (held out of fitting), concordance_2001 = the same on NHANES
# 2001-2002 (evaluation only). A reading conditioned on both dying within 20 y was checked too and was no better
# (2005-2006: -0.003, 95% CI -0.010..0.004 at gap 0-5), so the engine's P is kept and only its record is shown.
SURVIVAL_PAIR_CHECK_BY_GAP = {
    "held_out": "NHANES 2005-2006 (held out of fitting), 4,000 pairs per setting; 2001-2002 (evaluation only) alongside",
    "both died": {
        "0-5": {"concordance": 0.642, "concordance_2001": 0.65, "age_sex_only": 0.537, "younger_lives_longer": 0.535,
                "right_by_P": {"0.5-0.6": 0.535, "0.6-0.7": 0.564, "0.7-0.8": 0.68, "0.8-0.9": 0.738, "0.9-1.0": 0.827}},
        "5-10": {"concordance": 0.651, "concordance_2001": 0.652, "age_sex_only": 0.561, "younger_lives_longer": 0.561,
                 "right_by_P": {"0.5-0.6": 0.518, "0.6-0.7": 0.621, "0.7-0.8": 0.635, "0.8-0.9": 0.708, "0.9-1.0": 0.805}},
        "10+": {"concordance": 0.639, "concordance_2001": 0.639, "age_sex_only": 0.6, "younger_lives_longer": 0.6,
                "right_by_P": {"0.5-0.6": 0.506, "0.6-0.7": 0.527, "0.7-0.8": 0.585, "0.8-0.9": 0.656, "0.9-1.0": 0.71}}},
    "order known": {
        "0-5": {"concordance": 0.737, "concordance_2001": 0.707, "age_sex_only": 0.565, "younger_lives_longer": 0.561,
                "right_by_P": {"0.5-0.6": 0.548, "0.6-0.7": 0.669, "0.7-0.8": 0.754, "0.8-0.9": 0.846, "0.9-1.0": 0.957}},
        "5-10": {"concordance": 0.758, "concordance_2001": 0.746, "age_sex_only": 0.654, "younger_lives_longer": 0.654,
                 "right_by_P": {"0.5-0.6": 0.554, "0.6-0.7": 0.622, "0.7-0.8": 0.733, "0.8-0.9": 0.841, "0.9-1.0": 0.946}},
        "10+": {"concordance": 0.94, "concordance_2001": 0.916, "age_sex_only": 0.926, "younger_lives_longer": 0.926,
                "right_by_P": {"0.5-0.6": 0.585, "0.6-0.7": 0.67, "0.7-0.8": 0.753, "0.8-0.9": 0.856, "0.9-1.0": 0.977}}}}


def age_gap_stratum(gap: float) -> str:
    return "0-5" if gap <= 5 else ("5-10" if gap <= 10 else "10+")


def p_outlives(ca: List[float], cb: List[float], shift: float = 0.0) -> float:
    """P(T_A > T_B + shift) with S_A, S_B on the same STEP grid (shift in years, may be negative); ties count half."""
    def sb(t: float) -> float:
        return 1.0 if t <= 0 else at(cb, t)
    p = 0.0
    for k in range(len(ca) - 1):
        f = ca[k] - ca[k + 1]
        t0, t1 = k * STEP - shift, (k + 1) * STEP - shift
        p += f * (1.0 - (sb(t0) + sb(t1)) / 2)   # A dies in (k, k+1]; B already dead before that point
    tail_a = ca[-1]
    return p + tail_a * (1.0 - 0.5 * sb(len(ca) * STEP - shift))


def compare_survival(a: Dict[str, Any], b: Dict[str, Any]) -> Dict[str, Any]:
    ca, cb = a["_curve"], b["_curve"]
    p_long = p_outlives(ca, cb)
    p_older = p_outlives(ca, cb, shift=b["_age"] - a["_age"])
    return {"method": "survival-v2 pairwise", "tier": "library_reference",
            "p_A_survives_longer_from_now": round(p_long, 3),
            "p_A_dies_at_older_age": round(p_older, 3),
            "how": "integrated over both survival curves (not a difference of linear predictors)"}


def model_card_survival(model: Dict[str, Any]) -> Dict[str, Any]:
    tr = model["training"]
    v = model.get("validation", {})
    return {"tier": "library_reference", "training_data": tr["data"], "held_out": tr["held_out"], "excluded_cycles": tr["excluded_cycles"],
            "n_train": tr["n_people"], "deaths": tr["deaths"],
            "held_out_c_index": {k: (round(x, 3) if isinstance(x, float) else x) for k, x in (v.get("c_index") or {}).items()},
            "held_out_calibration_slope_10y": (v.get("calibration_10y") or {}).get("v2_full", {}).get("slope"),
            "method": "Cox on attained age, sex-stratified, spline baseline with fading lab effects; missing inputs imputed by conditional mean",
            "file": str(SURVIVAL_FILE)}


def public(result: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in result.items() if not k.startswith("_")}
