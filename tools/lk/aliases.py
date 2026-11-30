"""English lab-report names and units for the measurements the library's methods take.

Skills declare their own aliases (mostly the names on Chinese reports). English reports, Chinese check-up reports
and LOINC-style long names often differ ("Serum glucose", "C-reactive protein", "Lymphocyte percent",
"White blood cell count (1000 cells/uL)"). Before a row is matched against a method's inputs, the engine tries the
row's own name; when the method does not know it, it looks the name up here and uses the first equivalent name the
method does know. Units are normalised the same way. Structural data, not judgement: a name maps to one analyte.

Unit conventions follow NHANES as documented in biolearn's clinical registry (BSD-3-Clause,
https://github.com/bio-learn/biolearn/blob/master/biolearn/clinical/registry.py).
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, List, Optional

# analyte -> (names seen on English reports, names the library's skills use for it)
ANALYTES: Dict[str, Dict[str, List[str]]] = {
    "albumin": {"en": ["albumin", "serum albumin", "alb"], "lib": ["albumin", "alb", "白蛋白", "血清白蛋白", "albumin_g_l", "albumin_gl"]},
    "alkaline_phosphatase": {"en": ["alkaline phosphatase", "alk phos", "alp", "alkp"], "lib": ["alp", "alkaline phosphatase", "akp", "碱性磷酸酶", "alp_u_l"]},
    "creatinine": {"en": ["creatinine", "serum creatinine", "creat", "scr", "cr"], "lib": ["creatinine", "scr", "cr", "crea", "肌酐", "血肌酐", "creatinine_umol_l", "creat_umol"]},
    "glucose": {"en": ["serum glucose", "glucose", "fasting glucose", "fasting plasma glucose", "glucose fasting", "plasma glucose", "fbg", "fpg"],
                "lib": ["glucose", "glu", "fpg", "葡萄糖", "空腹血糖", "血糖", "glucose_mmol_l", "glucose_mmol"]},
    "crp": {"en": ["c-reactive protein", "c reactive protein", "crp", "hs-crp", "hscrp", "high-sensitivity c-reactive protein", "high sensitivity crp"],
            "lib": ["crp", "hs-crp", "hscrp", "c-反应蛋白", "c反应蛋白", "超敏c反应蛋白", "超敏c-反应蛋白", "crp_mg_dl"]},
    "lymphocyte_pct": {"en": ["lymphocyte percent", "lymphocytes percent", "lymphocyte percentage", "lymphocytes", "lymphs", "lymphocyte %", "lymph %"],
                       "lib": ["lymph%", "lymphocyte %", "ly%", "lymphocyte percent", "淋巴细胞%", "淋巴细胞百分比", "淋巴细胞百分数", "淋巴细胞比率", "淋巴细胞比例", "lymph_pct"]},
    "mcv": {"en": ["mean cell volume", "mean corpuscular volume", "mcv"], "lib": ["mcv", "mean cell volume", "平均红细胞体积", "红细胞平均体积", "mcv_fl"]},
    "rdw": {"en": ["red cell distribution width", "red blood cell distribution width", "rdw", "rdw-cv"], "lib": ["rdw", "rdw-cv", "red cell distribution width", "红细胞分布宽度", "rdw_pct"]},
    "wbc": {"en": ["white blood cell count", "white blood cells", "white cell count", "leukocytes", "leukocyte count", "wbc"],
            "lib": ["wbc", "white blood cell count", "leukocytes", "白细胞", "白细胞计数", "wbc_10e3", "wbc_10e9_l"]},
    "rbc": {"en": ["red blood cell count", "red blood cells", "erythrocytes", "rbc"], "lib": ["rbc", "red blood cell count", "红细胞", "红细胞计数", "rbc_10e12_l"]},
    "hemoglobin": {"en": ["hemoglobin", "haemoglobin", "hgb", "hb"], "lib": ["hgb", "hb", "hemoglobin", "血红蛋白", "hgb_g_dl"]},
    "hematocrit": {"en": ["hematocrit", "haematocrit", "hct"], "lib": ["hct", "hematocrit", "红细胞比容", "hct_pct"]},
    "platelets": {"en": ["platelet count", "platelets", "plt"], "lib": ["plt", "platelet count", "血小板", "血小板计数", "plt_10e9_l"]},
    "mch": {"en": ["mean cell hemoglobin", "mean corpuscular hemoglobin", "mch"], "lib": ["mch", "mean cell hemoglobin", "mch_pg"]},
    "mchc": {"en": ["mean cell hemoglobin concentration", "mean corpuscular hemoglobin concentration", "mchc", "mean cell hgb conc"], "lib": ["mchc", "mchc_g_dl"]},
    "neutrophil_pct": {"en": ["segmented neutrophils percent", "neutrophils percent", "neutrophil percent", "neutrophils", "neutrophil %"],
                       "lib": ["neut%", "ne%", "neutrophil percent", "中性粒细胞%", "neut_pct"]},
    "monocyte_pct": {"en": ["monocyte percent", "monocytes percent", "monocytes", "monocyte %"], "lib": ["mono%", "mo%", "monocyte percent", "单核细胞%", "mono_pct"]},
    "eosinophil_pct": {"en": ["eosinophils percent", "eosinophil percent", "eosinophils", "eosinophil %"], "lib": ["eo%", "eos%", "eosinophil percent", "嗜酸性粒细胞%", "eos_pct"]},
    "basophil_pct": {"en": ["basophils percent", "basophil percent", "basophils", "basophil %"], "lib": ["baso%", "ba%", "basophil percent", "嗜碱性粒细胞%", "baso_pct"]},
    "urea": {"en": ["blood urea nitrogen", "urea nitrogen", "bun", "urea"], "lib": ["bun", "urea", "blood urea nitrogen", "尿素氮", "urea_mmol_l"]},
    "uric_acid": {"en": ["uric acid", "urate", "ua"], "lib": ["uric acid", "ua", "尿酸", "uric_acid_umol_l"]},
    "total_cholesterol": {"en": ["total cholesterol", "cholesterol total", "cholesterol", "tc", "chol"],
                          "lib": ["tc", "chol", "total cholesterol", "总胆固醇", "胆固醇", "tc_mmol_l", "tc_mg_dl"]},
    "hdl": {"en": ["hdl", "hdl cholesterol", "hdl-c", "hdl-cholesterol", "high-density lipoprotein cholesterol", "direct hdl-cholesterol"],
            "lib": ["hdl", "hdl-c", "high-density lipoprotein", "高密度脂蛋白", "高密度脂蛋白胆固醇", "hdl_mmol_l", "hdl_mg_dl"]},
    "ldl": {"en": ["ldl", "ldl cholesterol", "ldl-c", "ldl-cholesterol", "low-density lipoprotein cholesterol"],
            "lib": ["ldl", "ldl-c", "低密度脂蛋白", "低密度脂蛋白胆固醇", "ldl_mmol_l"]},
    "triglycerides": {"en": ["triglycerides", "triglyceride", "tg", "trig"], "lib": ["tg", "triglycerides", "甘油三酯", "三酰甘油", "tg_mmol_l"]},
    "hba1c": {"en": ["glycohemoglobin", "hemoglobin a1c", "haemoglobin a1c", "hba1c", "a1c", "glycated hemoglobin", "glycated haemoglobin"],
              "lib": ["hba1c", "a1c", "glycohemoglobin", "糖化血红蛋白", "糖化血红蛋白a1c", "hba1c_pct"]},
    "total_bilirubin": {"en": ["total bilirubin", "bilirubin total", "bilirubin", "tbil"], "lib": ["tbil", "total bilirubin", "bilirubin", "总胆红素", "tbil_umol_l"]},
    "alt": {"en": ["alanine aminotransferase", "alt", "sgpt", "gpt"], "lib": ["alt", "gpt", "alanine aminotransferase", "谷丙转氨酶", "alt_u_l"]},
    "ast": {"en": ["aspartate aminotransferase", "ast", "sgot", "got"], "lib": ["ast", "got", "aspartate aminotransferase", "谷草转氨酶", "ast_u_l"]},
    "ggt": {"en": ["gamma glutamyl transferase", "gamma-glutamyl transferase", "ggt", "gamma gt"], "lib": ["ggt", "gamma glutamyl transferase", "谷氨酰转肽酶", "ggt_u_l"]},
    "ldh": {"en": ["lactate dehydrogenase", "ldh", "ld"], "lib": ["ldh", "ld", "lactate dehydrogenase", "乳酸脱氢酶", "ldh_u_l"]},
    "total_protein": {"en": ["total protein", "protein total", "tp"], "lib": ["tp", "total protein", "总蛋白", "total_protein_g_l"]},
    "globulin": {"en": ["globulin", "glob"], "lib": ["globulin", "glb", "glob", "球蛋白", "globulin_g_l"]},
    "calcium": {"en": ["calcium", "total calcium", "ca"], "lib": ["calcium", "ca", "钙", "总钙", "calcium_mmol_l"]},
    "phosphorus": {"en": ["phosphorus", "phosphate", "inorganic phosphorus"], "lib": ["phosphorus", "phos", "磷", "无机磷", "phosphorus_mmol_l"]},
    "sodium": {"en": ["sodium", "na"], "lib": ["sodium", "na", "钠", "sodium_mmol_l"]},
    "potassium": {"en": ["potassium", "k"], "lib": ["potassium", "k", "钾", "potassium_mmol_l"]},
    "chloride": {"en": ["chloride", "cl"], "lib": ["chloride", "cl", "氯", "chloride_mmol_l"]},
    "bicarbonate": {"en": ["bicarbonate", "total co2", "co2", "hco3"], "lib": ["bicarbonate", "hco3", "co2", "tco2", "bicarbonate_mmol_l"]},
    "cystatin_c": {"en": ["cystatin c", "cystatin-c", "cysc"], "lib": ["cystatin c", "cys-c", "cysc", "胱抑素c", "cystatin_c_mg_l"]},
    "ferritin": {"en": ["ferritin", "serum ferritin"], "lib": ["ferritin", "fer", "血清铁蛋白", "ferritin_ug_l"]},
    "iron": {"en": ["iron", "serum iron"], "lib": ["iron", "fe", "铁", "iron_umol_l"]},
    "tibc": {"en": ["total iron binding capacity", "tibc"], "lib": ["tibc", "total iron binding capacity", "tibc_umol_l"]},
    "transferrin_saturation": {"en": ["transferrin saturation", "tsat", "iron saturation"], "lib": ["tsat", "transferrin saturation", "铁饱和度", "tsat_pct"]},
    "folate": {"en": ["folate", "serum folate", "folic acid"], "lib": ["folate", "fol", "叶酸", "folate_nmol_l"]},
    "vitamin_b12": {"en": ["vitamin b12", "b12", "cobalamin"], "lib": ["vitamin b12", "b12", "vitb12", "维生素 b12", "b12_pmol_l"]},
    "ntprobnp": {"en": ["nt-probnp", "ntprobnp", "n-terminal pro-bnp", "n-terminal pro b-type natriuretic peptide"], "lib": ["nt-probnp", "ntprobnp", "ntprobnp_pg_ml"]},
    "fibrinogen": {"en": ["fibrinogen"], "lib": ["fibrinogen", "fib", "fbg", "fibrinogen_g_l"]},
    "cotinine": {"en": ["cotinine", "serum cotinine"], "lib": ["cotinine", "serum cotinine", "可替宁", "cotinine_ng_ml"]},
    "uacr": {"en": ["urine albumin creatinine ratio", "urine albumin-to-creatinine ratio", "albumin/creatinine ratio", "uacr", "acr"],
             "lib": ["uacr", "acr", "urine albumin-to-creatinine ratio", "尿白蛋白肌酐比", "uacr_mg_g", "acr_mg_g"]},
    "sbp": {"en": ["systolic blood pressure", "systolic bp", "sbp", "systolic"], "lib": ["sbp", "systolic blood pressure", "收缩压", "高压", "sbp_mmhg"]},
    "dbp": {"en": ["diastolic blood pressure", "diastolic bp", "dbp", "diastolic"], "lib": ["dbp", "diastolic blood pressure", "舒张压", "低压", "dbp_mmhg"]},
    "pulse": {"en": ["pulse", "heart rate", "resting heart rate", "pulse rate"], "lib": ["pulse", "heart rate", "心率", "pulse_per_min"]},
    "bmi": {"en": ["bmi", "body mass index"], "lib": ["bmi", "body mass index", "身体质量指数", "bmi_kg_m2"]},
    "waist": {"en": ["waist circumference", "waist"], "lib": ["waist", "waist circumference", "腰围", "waist_cm"]},
    "height": {"en": ["height", "standing height", "body height"], "lib": ["height", "身高", "height_cm"]},
    "weight": {"en": ["weight", "body weight"], "lib": ["weight", "体重", "weight_kg"]},
}

# Names printed on Chinese check-up reports (医院体检单) that the skills do not list, by analyte. Lookups fold case,
# spaces, hyphens and a trailing "(缩写)", so "白细胞计数(WBC)" and "γ-谷氨酰转移酶" match.
ZH: Dict[str, List[str]] = {
    "albumin": ["白蛋白", "血清白蛋白", "清蛋白"],
    "alkaline_phosphatase": ["碱性磷酸酶"],
    "creatinine": ["肌酐", "血肌酐", "血清肌酐", "肌酐(酶法)", "肌酐(苦味酸法)"],
    "glucose": ["空腹血糖", "空腹葡萄糖", "葡萄糖", "血糖", "空腹血浆葡萄糖", "血清葡萄糖", "空腹血糖(GLU)"],
    "crp": ["超敏c反应蛋白", "超敏c-反应蛋白", "高敏c反应蛋白", "c反应蛋白", "c-反应蛋白", "全程c反应蛋白"],
    "lymphocyte_pct": ["淋巴细胞百分比", "淋巴细胞百分数", "淋巴细胞比率", "淋巴细胞比例", "淋巴细胞%"],
    "neutrophil_pct": ["中性粒细胞百分比", "中性粒细胞百分数", "中性粒细胞比率", "中性粒细胞比例", "中性粒细胞%", "中性细胞百分比"],
    "monocyte_pct": ["单核细胞百分比", "单核细胞百分数", "单核细胞比率", "单核细胞比例", "单核细胞%"],
    "eosinophil_pct": ["嗜酸性粒细胞百分比", "嗜酸性粒细胞百分数", "嗜酸性粒细胞比率", "嗜酸粒细胞百分比", "嗜酸性粒细胞%"],
    "basophil_pct": ["嗜碱性粒细胞百分比", "嗜碱性粒细胞百分数", "嗜碱性粒细胞比率", "嗜碱粒细胞百分比", "嗜碱性粒细胞%"],
    "mcv": ["平均红细胞体积", "红细胞平均体积"],
    "mch": ["平均红细胞血红蛋白含量", "平均红细胞血红蛋白量", "红细胞平均血红蛋白量", "红细胞平均血红蛋白含量"],
    "mchc": ["平均红细胞血红蛋白浓度", "红细胞平均血红蛋白浓度"],
    "rdw": ["红细胞体积分布宽度", "红细胞分布宽度", "红细胞体积分布宽度-cv", "红细胞分布宽度-cv", "红细胞分布宽度变异系数"],
    "wbc": ["白细胞计数", "白细胞", "白细胞数"],
    "rbc": ["红细胞计数", "红细胞", "红细胞数"],
    "hemoglobin": ["血红蛋白", "血红蛋白浓度", "血色素"],
    "hematocrit": ["红细胞压积", "红细胞比容", "红细胞比积", "血细胞比容"],
    "platelets": ["血小板计数", "血小板", "血小板数"],
    "mpv": ["平均血小板体积"],
    "urea": ["尿素", "尿素氮", "血尿素氮", "血尿素"],
    "uric_acid": ["尿酸", "血尿酸"],
    "total_cholesterol": ["总胆固醇", "胆固醇", "血清总胆固醇"],
    "hdl": ["高密度脂蛋白胆固醇", "高密度脂蛋白", "高密度脂蛋白-胆固醇"],
    "ldl": ["低密度脂蛋白胆固醇", "低密度脂蛋白", "低密度脂蛋白-胆固醇"],
    "triglycerides": ["甘油三酯", "三酰甘油", "甘油三脂"],
    "hba1c": ["糖化血红蛋白", "糖化血红蛋白a1c", "糖化血红蛋白(hba1c)"],
    "total_bilirubin": ["总胆红素", "血清总胆红素"],
    "alt": ["丙氨酸氨基转移酶", "丙氨酸转氨酶", "谷丙转氨酶", "丙氨酸氨基转换酶"],
    "ast": ["天门冬氨酸氨基转移酶", "天冬氨酸氨基转移酶", "门冬氨酸氨基转移酶", "天门冬氨酸转氨酶", "谷草转氨酶"],
    "ggt": ["γ-谷氨酰转移酶", "γ-谷氨酰转肽酶", "谷氨酰转肽酶", "谷氨酰转移酶", "r-谷氨酰转移酶", "r-谷氨酰转肽酶", "y-谷氨酰转移酶"],
    "ldh": ["乳酸脱氢酶"],
    "total_protein": ["总蛋白", "血清总蛋白"],
    "globulin": ["球蛋白"],
    "calcium": ["钙", "总钙", "血钙", "血清钙"],
    "phosphorus": ["磷", "无机磷", "血磷", "血清磷"],
    "sodium": ["钠", "血钠", "血清钠"],
    "potassium": ["钾", "血钾", "血清钾"],
    "chloride": ["氯", "血氯", "血清氯"],
    "bicarbonate": ["二氧化碳结合力", "二氧化碳", "总二氧化碳", "碳酸氢根"],
    "cystatin_c": ["胱抑素c", "半胱氨酸蛋白酶抑制剂c"],
    "ferritin": ["铁蛋白", "血清铁蛋白"],
    "iron": ["血清铁", "铁"],
    "vitamin_b12": ["维生素b12", "血清维生素b12"],
    "folate": ["叶酸", "血清叶酸"],
    "sbp": ["收缩压", "高压"],
    "dbp": ["舒张压", "低压"],
    "pulse": ["脉搏", "心率", "静息心率"],
    "bmi": ["体重指数", "身体质量指数", "体质指数", "体质量指数"],
    "waist": ["腰围"],
    "height": ["身高"],
    "weight": ["体重"],
}
ANALYTES.setdefault("mpv", {"en": ["mean platelet volume", "mpv"], "lib": ["mpv", "mean platelet volume", "平均血小板体积"]})

# Units as reports print them -> the forms skillkit already understands.
UNITS: Dict[str, str] = {
    "1000 cells/ul": "10^3/uL", "1000 cells/µl": "10^3/uL", "thousand/ul": "10^3/uL", "x10^3/ul": "10^3/uL",
    "10^3 cells/ul": "10^3/uL", "k/µl": "10^3/uL", "10e3/ul": "10^3/uL", "x10e3/ul": "10^3/uL",
    "million cells/ul": "10^12/L", "million/ul": "10^12/L", "x10^6/ul": "10^12/L", "10^6/ul": "10^12/L", "10e6/ul": "10^12/L",
    "x10^9/l": "10^9/L", "x10^12/l": "10^12/L",
}
_SUPERSCRIPT = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")


def _power_of_ten(text: str) -> str:
    """'×10^9/L', 'x10⁹/L', '10*9/L', '10E9/L', '×10^9 /L' -> '10^9/L' (a count per volume)."""
    t = text.translate(_SUPERSCRIPT).replace(" ", "")
    m = re.fullmatch(r"(?i)[×x*]?10(?:\^|\*|e|\*\*)?(\d{1,2})(/.+)", t)
    if m and m.group(1) in ("3", "6", "9", "12"):
        return f"10^{m.group(1)}{m.group(2)}"
    return text


def norm_sex(sex: Any) -> Optional[str]:
    """The one reading of a sex written by a person or a caller: male/female, 男/女/男性/女性, M/F, man/woman.

    Anything else (including '') gives None; callers that were handed a sex they cannot read report it."""
    if sex is None or isinstance(sex, bool):
        return None
    key = unicodedata.normalize("NFKC", str(sex)).strip().casefold()
    return _SEX.get(key)


_SEX = {"male": "male", "m": "male", "man": "male", "men": "male", "男": "male", "男性": "male", "男士": "male",
        "female": "female", "f": "female", "woman": "female", "women": "female", "女": "female", "女性": "female", "女士": "female"}


def parse_number(text: Any) -> float:
    """A number as written on a report: '1,050' is one thousand and fifty, '4,5' is four and a half, '５.２' is 5.2.

    Raises ValueError for anything else (including NaN and infinity)."""
    if isinstance(text, bool):
        raise ValueError(f"{text!r} is not a number")
    if isinstance(text, (int, float)):
        value = float(text)
    else:
        s = unicodedata.normalize("NFKC", str(text)).strip().replace(" ", "")
        if re.fullmatch(r"[-+]?\d{1,3}(?:,\d{3})+(?:\.\d+)?", s):
            s = s.replace(",", "")          # thousands separators
        elif re.fullmatch(r"[-+]?\d+,\d+", s):
            s = s.replace(",", ".")         # a decimal comma
        value = float(s)
    if value != value or value in (float("inf"), float("-inf")):
        raise ValueError(f"{text!r} is not a finite number")
    return value


def _fold(text: str) -> str:
    s = unicodedata.normalize("NFKC", str(text)).casefold()
    s = re.sub(r"\s*\([^)]*\)\s*$", "", s.rstrip(" ."))  # drop a trailing "(unit)" or "(abbreviation)"
    return re.sub(r"[\s_\-·•:：,，/\\]+", "", s)


_EN_INDEX: Dict[str, str] = {}
for _analyte, _names in ANALYTES.items():
    for _name in _names["en"]:
        _EN_INDEX.setdefault(_fold(_name), _analyte)
for _analyte, _names_zh in ZH.items():
    for _name in _names_zh:
        _EN_INDEX.setdefault(_fold(_name), _analyte)


_QUALIFIERS = {"serum", "plasma", "level", "levels", "s", "p", "the", "of", "in", "result", "frozen", "refrigerated", "refrig",
               "si", "direct"}


def _tokens(text: str) -> str:
    """Word-order-free form: "Glucose, serum" and "Serum glucose" give the same key."""
    s = unicodedata.normalize("NFKC", str(text)).casefold()
    s = re.sub(r"\s*\([^)]*\)\s*$", "", s.rstrip(" ."))
    words = [w for w in re.split(r"[^0-9a-z%#]+", s) if w and w not in _QUALIFIERS]
    return " ".join(sorted(words))


_TOKEN_INDEX: Dict[str, str] = {}
_AMBIGUOUS = set()
for _analyte, _names in ANALYTES.items():
    for _name in _names["en"]:
        _key = _tokens(_name)
        if _key in _TOKEN_INDEX and _TOKEN_INDEX[_key] != _analyte:
            _AMBIGUOUS.add(_key)
        _TOKEN_INDEX.setdefault(_key, _analyte)
for _key in _AMBIGUOUS:
    del _TOKEN_INDEX[_key]


_LIB_INDEX: Dict[str, str] = {}
for _analyte, _names in ANALYTES.items():
    for _name in _names["lib"]:
        _LIB_INDEX.setdefault(_fold(_name), _analyte)


def analyte_any(name: str) -> Optional[str]:
    """analyte_of, then the names the library's skills use (lib lists)."""
    return analyte_of(name) or _LIB_INDEX.get(_fold(name))


def analyte_of(name: str) -> Optional[str]:
    """The analyte a report name stands for; a name with an abbreviation in brackets ("白细胞计数(WBC)") is also tried
    by the abbreviation when the full name is not known."""
    found = _EN_INDEX.get(_fold(name)) or (_TOKEN_INDEX.get(_tokens(name)) if _tokens(name) else None)
    if found is None:
        inner = re.findall(r"[(（]([^()（）]{1,20})[)）]", str(name))
        if inner:
            found = _EN_INDEX.get(_fold(inner[-1]))
            if found is None:
                bare = re.sub(r"\s*[(（][^()（）]*[)）]\s*", " ", str(name)).strip()
                found = _EN_INDEX.get(_fold(bare)) if bare and bare != str(name) else None
    if found is None and re.search(r"[\u4e00-\u9fff]", str(name)) and re.search(r"[A-Za-z]", str(name)):
        # "空腹血糖 GLU", "GLU空腹血糖": the Chinese name and the abbreviation side by side
        zh = "".join(re.findall(r"[\u4e00-\u9fff]+", str(name)))
        en = " ".join(re.findall(r"[A-Za-z][A-Za-z0-9%\-]*", str(name)))
        found = _EN_INDEX.get(_fold(zh)) or _EN_INDEX.get(_fold(en)) or _LIB_INDEX.get(_fold(en))
    return found


def unit_of(unit: str) -> str:
    text = re.sub(r"(?i)^iu/", "U/", str(unit or "").strip())   # IU/L for enzymes is U/L
    text = _power_of_ten(text)
    key = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text)).casefold()
    return UNITS.get(key, text)


def translate_rows(rows: List[dict], known, normalize_unit=None) -> List[dict]:
    """Rows whose name the method does not know get the first equivalent name it does know.

    known(name) -> bool tells whether the method's own alias index matches a name (skillkit rules). A name in
    parentheses ("Glycohemoglobin (%)") is tried with and without it."""
    out = []
    for row in rows:
        row = dict(row)
        row["unit"] = unit_of(row.get("unit", ""))
        if not known(row["item"]):
            analyte = analyte_of(row["item"]) or analyte_of(re.sub(r"[(\[（【][^)\]）】]*[)\]）】]", " ", row["item"]))
            if analyte:
                for candidate in ANALYTES[analyte]["lib"]:
                    if known(candidate):
                        row["source_item"] = row["item"]
                        row["item"] = candidate
                        break
        out.append(row)
    return out
