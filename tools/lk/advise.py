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
  needs_facts                   nothing applies yet, but a caution of level "avoid" or "caution" could apply and the
                                facts that decide it are missing (listed in missing_facts); never "reasonable"
  reasonable_to_consider        every avoid/caution check was decided and none applies, and a randomised trial or a
                                meta-analysis of randomised trials in people shows benefit on a clinical outcome, body
                                weight, an established cardiometabolic risk factor or physical function
                                (benefit shown only in a patient group counts only for a person in that group, and no
                                benefit counts for a person the evidence left out: see not_studied below)
  insufficient_human_evidence   every avoid/caution check was decided and none applies, and there is no such evidence
A row of level "not_studied" records that the evidence behind the intervention did not include people like this one
(a trial's exclusion criteria, a label's "not established"). It is not a caution: it never makes the lean
clinician_first or not_advised. It is listed under `evidence_gaps`, and because the evidence does not cover the
person, benefit is not claimed for them (the lean is at most insufficient_human_evidence).

Conditions and medicines may be given as the vocabulary's terms, as common names in English or Chinese (SYNONYMS), or as
broader terms that imply or may imply narrower ones (TERMS: "stroke" is a stroke history that may be recent; "diuretic"
may be a loop diuretic). A word the engine does not recognise is not dropped silently: the whole list is then treated
as unknown for every rule that depends on it, and a note says so. Some conditions follow from numbers by published
thresholds (the table's `thresholds` rows: age below 18, BMI, haemoglobin, ferritin, calcium); a man is taken as not
pregnant and not breastfeeding.

Every row of the table carries a source and a verbatim quote. `tools/reference/intervention_sources.py check --stamp`
fetches each source's text and stamps a row `verified: true, verified_by: "quote_match"` only when its quote is one
continuous span of that text; rows that are not so stamped, or whose source has neither DOI nor URL, or whose
conditions the engine cannot read, are not loaded (`verified_table`). Numbers given with a unit are converted by a
fixed table (a unit not listed is not used); a stated dose (value, unit, frequency) becomes mg per week. The engine never states a dose and never decides for the person. Standard library only.
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from . import aliases, evidence, panel, reference, store
from .aliases import norm_sex
from .library import Library, LKError

TABLE = "data/interventions.json"
NUMERIC = {"age": "years", "bmi": "kg/m2", "weight_kg": "kg", "egfr": "mL/min/1.73m2", "serum_creatinine": "mg/dL",
           "hba1c": "%", "fasting_glucose": "mmol/L", "ldl": "mmol/L", "systolic_bp": "mmHg", "diastolic_bp": "mmHg",
           "alt": "U/L", "platelets": "10^9/L", "vitamin_d_25oh": "nmol/L", "calcium": "mmol/L",
           "ferritin": "ug/L", "transferrin_saturation": "%", "hemoglobin": "g/L", "hematocrit": "%", "psa": "ng/mL",
           "ejection_fraction": "%", "months_since_cardiac_event": "months", "unintentional_weight_loss_pct": "%",
           "weekly_dose_mg": "mg/week", "albumin": "g/L"}
BOOLEAN = ("pregnant", "breastfeeding", "smoker")
CATEGORICAL = {"sex": ("male", "female")}
CONDITIONS = ("type_1_diabetes", "type_2_diabetes", "eating_disorder", "underweight", "frailty", "sarcopenia", "osteoporosis",
              "chronic_kidney_disease", "liver_disease", "active_cancer", "immunosuppressed", "active_infection",
              "recent_cardiac_event", "heart_failure", "uncontrolled_hypertension", "gallstones", "kidney_stones",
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
              "volume_depletion", "hypotension", "raynaud", "cold_urticaria", "epilepsy",
              "ketogenic_diet_or_caloric_restriction", "regular_resistance_training", "gluten_or_wheat_intolerance",
              "pulmonary_hypertension", "pleural_or_pericardial_effusion", "peripheral_neuropathy", "autonomic_neuropathy",
              "vertebral_fracture", "cirrhosis",
              # 2026-11-30: narrower states the sources name, and states implied by broader words
              "recent_stroke", "acute_venous_thromboembolism", "uncontrolled_arrhythmia", "decompensated_heart_failure",
              "on_dialysis", "chronic_lung_disease", "sleep_apnoea", "overweight_or_obesity",
              # 2026-11-30 (second round): a label's "hepatic impairment" is narrower than liver disease; fatty liver is a
              # liver disease that may or may not impair liver function
              "hepatic_impairment", "fatty_liver",
              # 2026-11-30 (third round): KDIGO GFR categories G4-G5 (eGFR <30, or dialysis) versus G1-G3, so that "CKD 4期"
              # and an eGFR below 30 read the same, and "CKD 3期" settles that it is not G4-G5
              "ckd_stage_4_5", "ckd_stage_1_3",
              # used by survival-v2 (clinical_v2.CONDITION_TERMS); read here through TERMS
              "diabetes", "myocardial_infarction", "angina", "stroke", "cancer_history", "copd", "emphysema",
              "chronic_bronchitis", "hypertension")
MEDICATIONS = ("insulin", "sulfonylurea", "sglt2_inhibitor", "anticoagulant", "antiplatelet", "immunosuppressant",
               "cyp3a4_inhibitor", "cyp3a4_inducer", "statin", "antihypertensive", "diuretic", "thiazide", "digoxin",
               "chemotherapy", "live_vaccine_planned",
               # added with the rules table
               "metformin", "glp1_agonist", "qt_prolonging_drug", "acid_reducer", "glucocorticoid", "iodinated_contrast_planned",
               "calcineurin_inhibitor", "orlistat", "lithium", "carbonic_anhydrase_inhibitor",
               "cyp3a4_substrate",
               # 2026-11-30: the labels grade strong and moderate/weak CYP3A4 modulators differently
               "strong_cyp3a4_inhibitor", "strong_cyp3a4_inducer", "moderate_cyp3a4_inhibitor", "moderate_cyp3a4_inducer",
               # 2026-11-30 (second round): NIH ODS names atorvastatin, lovastatin and simvastatin for vitamin D
               "cyp3a4_metabolised_statin", "other_statin",
               # used by survival-v2 (clinical_v2.MEDICATION_TERMS); read here through TERMS
               "oral_antidiabetic", "dpp4_inhibitor", "ace_inhibitor", "arb", "beta_blocker", "calcium_channel_blocker",
               "loop_diuretic", "antianginal", "nitrate", "inhaled_respiratory", "bronchodilator",
               "inhaled_corticosteroid", "opioid", "antidepressant", "antineoplastic", "endocrine_cancer_therapy",
               "corticosteroid", "thyroid_hormone")
# term -> what it means for the rules. "is": the person also has these (same list); "may_be": these are possible, so a
# rule that names one of them is unknown (not "does not apply") until the host says which; "is_condition" /
# "may_be_condition": the same for a medicine that implies a condition. Every term of the vocabulary is either named by
# a rule of the table or listed here with a target that a rule names (tools/tests/test_lk_advise.py checks this).
TERMS: Dict[str, Dict[str, Tuple[str, ...]]] = {
    # conditions
    "stroke": {"is": ("stroke_history",), "may_be": ("recent_stroke",)},
    "stroke_history": {"may_be": ("recent_stroke",)},
    "recent_stroke": {"is": ("stroke_history",)},
    "myocardial_infarction": {"is": ("coronary_heart_disease",), "may_be": ("recent_cardiac_event",)},
    "angina": {"is": ("coronary_heart_disease",), "may_be": ("unstable_angina",)},
    "unstable_angina": {"is": ("coronary_heart_disease",)},
    "coronary_heart_disease": {"may_be": ("unstable_angina", "recent_cardiac_event")},
    "diabetes": {"may_be": ("type_1_diabetes", "type_2_diabetes")},
    "cancer_history": {"may_be": ("active_cancer", "breast_cancer", "prostate_cancer", "hormone_sensitive_cancer")},
    "copd": {"is": ("chronic_lung_disease",)},
    "emphysema": {"is": ("chronic_lung_disease",)},
    "chronic_bronchitis": {"is": ("chronic_lung_disease",)},
    "hypertension": {"may_be": ("uncontrolled_hypertension",)},
    # labels grade hepatic impairment by Child-Pugh class, which is a grading of cirrhosis: cirrhosis is hepatic impairment
    "cirrhosis": {"is": ("liver_disease", "hepatic_impairment")},
    "liver_disease": {"may_be": ("cirrhosis", "hepatic_impairment")},
    "hepatic_impairment": {"is": ("liver_disease",)},
    "fatty_liver": {"is": ("liver_disease",)},
    "heart_failure": {"may_be": ("decompensated_heart_failure",)},
    "decompensated_heart_failure": {"is": ("heart_failure",)},
    "venous_thromboembolism": {"may_be": ("acute_venous_thromboembolism",)},
    "acute_venous_thromboembolism": {"is": ("venous_thromboembolism",)},
    "arrhythmia": {"may_be": ("uncontrolled_arrhythmia",)},
    "uncontrolled_arrhythmia": {"is": ("arrhythmia",)},
    "on_dialysis": {"is": ("chronic_kidney_disease", "ckd_stage_4_5")},
    "chronic_kidney_disease": {"may_be": ("ckd_stage_4_5",)},
    "ckd_stage_4_5": {"is": ("chronic_kidney_disease",)},
    "ckd_stage_1_3": {"is": ("chronic_kidney_disease",), "is_not": ("ckd_stage_4_5",)},
    "sleep_apnoea": {"may_be": ("untreated_sleep_apnoea",)},
    "untreated_sleep_apnoea": {"is": ("sleep_apnoea",)},
    "active_cancer": {"may_be": ("breast_cancer", "prostate_cancer", "hormone_sensitive_cancer")},
    "breast_cancer": {"may_be": ("hormone_sensitive_cancer", "active_cancer")},
    "prostate_cancer": {"may_be": ("active_cancer",)},
    "hormone_sensitive_cancer": {"may_be": ("breast_cancer", "active_cancer")},
    # medicines. "cyp3a4_inhibitor" / "cyp3a4_inducer" without a strength may be strong; the moderate/weak terms say
    # it is not strong ("is_not"), so the label's avoid rule for strong ones does not stay unknown for them
    "cyp3a4_inhibitor": {"may_be": ("strong_cyp3a4_inhibitor",)},
    "cyp3a4_inducer": {"may_be": ("strong_cyp3a4_inducer",)},
    "strong_cyp3a4_inhibitor": {"is": ("cyp3a4_inhibitor",)},
    "strong_cyp3a4_inducer": {"is": ("cyp3a4_inducer",)},
    "moderate_cyp3a4_inhibitor": {"is": ("cyp3a4_inhibitor",), "is_not": ("strong_cyp3a4_inhibitor",)},
    "moderate_cyp3a4_inducer": {"is": ("cyp3a4_inducer",), "is_not": ("strong_cyp3a4_inducer",)},
    "statin": {"may_be": ("cyp3a4_metabolised_statin",)},
    "cyp3a4_metabolised_statin": {"is": ("statin",)},
    "other_statin": {"is": ("statin",), "is_not": ("cyp3a4_metabolised_statin",)},
    "ace_inhibitor": {"is": ("antihypertensive",)},
    "arb": {"is": ("antihypertensive",)},
    "beta_blocker": {"is": ("antihypertensive",)},
    "calcium_channel_blocker": {"is": ("antihypertensive",)},
    "thiazide": {"is": ("diuretic", "antihypertensive")},
    "loop_diuretic": {"is": ("diuretic",)},
    "diuretic": {"may_be": ("loop_diuretic", "thiazide")},
    "oral_antidiabetic": {"may_be": ("sulfonylurea", "sglt2_inhibitor", "metformin")},
    "dpp4_inhibitor": {"is_condition": ("type_2_diabetes",)},
    "glp1_agonist": {"may_be_condition": ("type_2_diabetes",)},
    "antianginal": {"is_condition": ("coronary_heart_disease",)},
    "nitrate": {"is_condition": ("coronary_heart_disease",)},
    "inhaled_respiratory": {"is_condition": ("chronic_lung_disease",)},
    "bronchodilator": {"is_condition": ("chronic_lung_disease",)},
    "inhaled_corticosteroid": {"is_condition": ("chronic_lung_disease",)},
    "antidepressant": {"may_be_condition": ("depression",)},
    "antineoplastic": {"may_be": ("chemotherapy",), "may_be_condition": ("active_cancer",)},
    "endocrine_cancer_therapy": {"is_condition": ("hormone_sensitive_cancer",)},
    "corticosteroid": {"is": ("glucocorticoid",)},
    "immunosuppressant": {"is_condition": ("immunosuppressed",)},
    "calcineurin_inhibitor": {"is": ("immunosuppressant",), "is_condition": ("immunosuppressed",)},
    "chemotherapy": {"may_be_condition": ("active_cancer",)},
}
# Common names (English or Chinese, compared case- and space-insensitively) -> vocabulary terms.
_SYN_CONDITIONS: Dict[str, Tuple[str, ...]] = {
    "type_1_diabetes": ("t1d", "t1dm", "type 1 diabetes", "type i diabetes", "1型糖尿病", "i型糖尿病", "一型糖尿病", "lada"),
    "type_2_diabetes": ("t2d", "t2dm", "type 2 diabetes", "type ii diabetes", "2型糖尿病", "ii型糖尿病", "二型糖尿病"),
    "diabetes": ("diabetes mellitus", "dm", "糖尿病"),
    "eating_disorder": ("anorexia nervosa", "bulimia", "bulimia nervosa", "binge eating disorder", "进食障碍", "厌食症",
                        "神经性厌食", "神经性厌食症", "暴食症", "贪食症"),
    "underweight": ("体重过低", "低体重"),
    "frailty": ("frail", "衰弱", "衰弱综合征"),
    "sarcopenia": ("肌少症", "肌肉减少症"),
    "osteoporosis": ("骨质疏松", "骨质疏松症"),
    "chronic_kidney_disease": ("ckd", "chronic kidney disease", "kidney disease", "renal impairment", "慢性肾病", "慢性肾脏病",
                               "肾功能不全", "肾病"),
    "on_dialysis": ("dialysis", "haemodialysis", "hemodialysis", "透析", "血液透析", "腹膜透析"),
    "liver_disease": ("chronic liver disease", "慢性肝病", "肝病", "慢性肝炎"),
    "hepatic_impairment": ("hepatic impairment", "liver impairment", "impaired liver function", "肝功能不全", "肝功能受损",
                           "肝功能损害", "肝损害"),
    "fatty_liver": ("fatty liver", "fatty liver disease", "nafld", "masld", "mafld", "nash", "mash", "脂肪肝",
                    "非酒精性脂肪肝", "非酒精性脂肪性肝病", "代谢相关脂肪性肝病", "代谢功能障碍相关脂肪性肝病"),
    "cirrhosis": ("liver cirrhosis", "肝硬化"),
    "active_cancer": ("cancer", "active cancer", "malignancy", "癌症", "恶性肿瘤"),
    "cancer_history": ("history of cancer", "癌症史", "既往癌症", "肿瘤病史"),
    "prostate_cancer": ("前列腺癌",),
    "breast_cancer": ("乳腺癌",),
    "hormone_sensitive_cancer": ("激素敏感肿瘤", "激素受体阳性乳腺癌"),
    "immunosuppressed": ("immunocompromised", "免疫抑制", "免疫功能低下", "器官移植后"),
    "active_infection": ("infection", "感染"),
    "fever": ("发热", "发烧"),
    "coronary_heart_disease": ("chd", "cad", "coronary artery disease", "ischaemic heart disease", "ischemic heart disease",
                               "冠心病", "缺血性心脏病"),
    "myocardial_infarction": ("heart attack", "mi", "心梗", "心肌梗死", "心肌梗塞"),
    "angina": ("心绞痛",),
    "unstable_angina": ("不稳定型心绞痛", "不稳定心绞痛"),
    "heart_failure": ("hf", "chf", "congestive heart failure", "心衰", "心力衰竭"),
    "decompensated_heart_failure": ("失代偿性心衰", "失代偿性心力衰竭"),
    "arrhythmia": ("atrial fibrillation", "af", "afib", "心律失常", "房颤", "心房颤动"),
    "severe_aortic_stenosis": ("重度主动脉瓣狭窄",),
    "hypertrophic_cardiomyopathy": ("hcm", "肥厚型心肌病"),
    "stroke": ("cva", "cerebrovascular accident", "卒中", "中风", "脑卒中", "脑梗", "脑梗死", "脑出血"),
    "stroke_history": ("tia", "transient ischaemic attack", "transient ischemic attack", "短暂性脑缺血发作"),
    "venous_thromboembolism": ("vte", "dvt", "deep vein thrombosis", "pulmonary embolism", "thrombophilia", "深静脉血栓",
                               "肺栓塞", "易栓症"),
    "hypertension": ("htn", "high blood pressure", "高血压"),
    "uncontrolled_hypertension": ("血压控制不佳", "未控制的高血压"),
    "hypotension": ("低血压", "体位性低血压"),
    "proliferative_retinopathy": ("增殖期视网膜病变", "增殖性糖尿病视网膜病变"),
    "hypoglycaemia_history": ("hypoglycemia history", "低血糖史", "反复低血糖"),
    "diabetic_ketoacidosis_history": ("dka", "酮症酸中毒", "糖尿病酮症酸中毒"),
    "pancreatitis": ("胰腺炎",),
    "inflammatory_bowel_disease": ("ibd", "crohn's disease", "crohn disease", "ulcerative colitis", "炎症性肠病", "溃疡性结肠炎",
                                   "克罗恩病"),
    "intestinal_obstruction": ("肠梗阻",),
    "interstitial_lung_disease": ("ild", "pulmonary fibrosis", "间质性肺病", "肺纤维化"),
    "sleep_apnoea": ("sleep apnea", "osa", "obstructive sleep apnoea", "obstructive sleep apnea", "睡眠呼吸暂停"),
    "untreated_sleep_apnoea": ("未治疗的睡眠呼吸暂停",),
    "erythrocytosis": ("polycythaemia", "polycythemia", "红细胞增多症"),
    "gallstones": ("cholelithiasis", "胆结石", "胆囊结石", "胆石症"),
    "kidney_stones": ("nephrolithiasis", "肾结石", "尿路结石"),
    "hypercalcaemia": ("hypercalcemia", "高钙血症"),
    "bleeding_disorder": ("haemophilia", "hemophilia", "出血性疾病", "血友病", "凝血障碍"),
    "iron_deficiency": ("缺铁",),
    "anaemia": ("anemia", "贫血"),
    "depression": ("抑郁", "抑郁症"),
    "hyperlipidaemia": ("hyperlipidemia", "dyslipidaemia", "dyslipidemia", "high cholesterol", "高脂血症", "高血脂", "血脂异常",
                        "高胆固醇"),
    "fish_allergy": ("shellfish allergy", "鱼过敏", "海鲜过敏"),
    "alcohol_use_disorder": ("alcoholism", "alcohol dependence", "酗酒", "酒精依赖", "酒精使用障碍"),
    "planning_pregnancy": ("trying to conceive", "备孕"),
    "child_or_adolescent": ("child", "adolescent", "teenager", "儿童", "青少年", "未成年"),
    "planned_surgery": ("upcoming surgery", "计划手术", "即将手术"),
    "raynaud": ("raynaud's", "raynaud's phenomenon", "雷诺", "雷诺现象"),
    "cold_urticaria": ("寒冷性荨麻疹",),
    "epilepsy": ("癫痫",),
    "gluten_or_wheat_intolerance": ("coeliac disease", "celiac disease", "麸质不耐受", "乳糜泻"),
    "pulmonary_hypertension": ("肺动脉高压",),
    "pleural_or_pericardial_effusion": ("胸腔积液", "心包积液"),
    "peripheral_neuropathy": ("周围神经病变",),
    "autonomic_neuropathy": ("自主神经病变",),
    "vertebral_fracture": ("椎体骨折", "压缩性骨折"),
    "copd": ("慢阻肺", "慢性阻塞性肺病", "慢性阻塞性肺疾病"),
    "emphysema": ("肺气肿",),
    "chronic_bronchitis": ("慢性支气管炎",),
}
_SYN_MULTI_CONDITIONS: Dict[str, Tuple[str, ...]] = {
    "iron deficiency anaemia": ("anaemia", "iron_deficiency"), "iron deficiency anemia": ("anaemia", "iron_deficiency"),
    "缺铁性贫血": ("anaemia", "iron_deficiency")}
_SYN_MEDICATIONS: Dict[str, Tuple[str, ...]] = {
    "insulin": ("胰岛素",),
    "sulfonylurea": ("glimepiride", "gliclazide", "glipizide", "glyburide", "glibenclamide", "repaglinide", "磺脲类",
                     "格列美脲", "格列齐特", "格列吡嗪", "格列本脲", "瑞格列奈"),
    "sglt2_inhibitor": ("dapagliflozin", "empagliflozin", "canagliflozin", "sglt2抑制剂", "达格列净", "恩格列净", "卡格列净"),
    "metformin": ("二甲双胍",),
    "glp1_agonist": ("semaglutide", "liraglutide", "dulaglutide", "tirzepatide", "司美格鲁肽", "利拉鲁肽", "度拉糖肽", "替尔泊肽"),
    "dpp4_inhibitor": ("sitagliptin", "linagliptin", "西格列汀", "利格列汀"),
    "anticoagulant": ("warfarin", "rivaroxaban", "apixaban", "dabigatran", "edoxaban", "heparin", "华法林", "利伐沙班",
                      "阿哌沙班", "达比加群", "肝素", "抗凝药"),
    "antiplatelet": ("aspirin", "clopidogrel", "ticagrelor", "阿司匹林", "氯吡格雷", "替格瑞洛", "抗血小板药"),
    "immunosuppressant": ("methotrexate", "mycophenolate", "azathioprine", "甲氨蝶呤", "吗替麦考酚酯", "硫唑嘌呤", "免疫抑制剂"),
    "calcineurin_inhibitor": ("tacrolimus", "cyclosporine", "ciclosporin", "他克莫司", "环孢素"),
    "glucocorticoid": ("prednisone", "prednisolone", "methylprednisolone", "dexamethasone", "泼尼松", "泼尼松龙", "甲泼尼龙",
                       "地塞米松", "糖皮质激素"),
    "strong_cyp3a4_inhibitor": ("ketoconazole", "itraconazole", "voriconazole", "clarithromycin", "erythromycin",
                                "telithromycin", "酮康唑", "伊曲康唑", "伏立康唑", "克拉霉素", "红霉素"),
    "moderate_cyp3a4_inhibitor": ("diltiazem", "verapamil", "fluconazole", "nicardipine", "地尔硫䓬", "维拉帕米", "氟康唑", "尼卡地平"),
    "strong_cyp3a4_inducer": ("rifampin", "rifampicin", "rifabutin", "carbamazepine", "phenytoin", "phenobarbital",
                              "利福平", "利福布汀", "卡马西平", "苯妥英", "苯巴比妥"),
    "moderate_cyp3a4_inducer": ("st john's wort", "st. john's wort", "圣约翰草"),
    "qt_prolonging_drug": ("amiodarone", "胺碘酮"),
    "acid_reducer": ("ppi", "proton pump inhibitor", "omeprazole", "esomeprazole", "pantoprazole", "rabeprazole", "famotidine",
                     "质子泵抑制剂", "奥美拉唑", "埃索美拉唑", "泮托拉唑", "雷贝拉唑", "法莫替丁", "抑酸药"),
    "statin": ("他汀", "他汀类"),
    "cyp3a4_metabolised_statin": ("atorvastatin", "simvastatin", "lovastatin", "阿托伐他汀", "辛伐他汀", "洛伐他汀"),
    "other_statin": ("rosuvastatin", "pravastatin", "pitavastatin", "fluvastatin", "瑞舒伐他汀", "普伐他汀", "匹伐他汀", "氟伐他汀"),
    "antihypertensive": ("降压药",),
    "ace_inhibitor": ("enalapril", "lisinopril", "依那普利", "赖诺普利"),
    "arb": ("valsartan", "losartan", "缬沙坦", "氯沙坦"),
    "beta_blocker": ("metoprolol", "bisoprolol", "美托洛尔", "比索洛尔"),
    "calcium_channel_blocker": ("amlodipine", "nifedipine", "氨氯地平", "硝苯地平"),
    "diuretic": ("利尿剂",),
    "thiazide": ("hydrochlorothiazide", "indapamide", "chlorthalidone", "氢氯噻嗪", "吲达帕胺", "氯噻酮"),
    "loop_diuretic": ("furosemide", "torsemide", "bumetanide", "呋塞米", "托拉塞米", "布美他尼"),
    "digoxin": ("地高辛",),
    "lithium": ("lithium carbonate", "锂盐", "碳酸锂"),
    "carbonic_anhydrase_inhibitor": ("acetazolamide", "topiramate", "zonisamide", "乙酰唑胺", "托吡酯", "唑尼沙胺"),
    "orlistat": ("奥利司他",),
    "chemotherapy": ("化疗",),
    "live_vaccine_planned": ("活疫苗",),
    "iodinated_contrast_planned": ("增强ct", "造影"),
    "opioid": ("morphine", "oxycodone", "fentanyl", "tramadol", "阿片类", "吗啡", "羟考酮", "芬太尼", "曲马多"),
    "antidepressant": ("sertraline", "fluoxetine", "escitalopram", "抗抑郁药", "舍曲林", "氟西汀", "艾司西酞普兰"),
    "thyroid_hormone": ("levothyroxine", "左甲状腺素", "优甲乐"),
    "inhaled_corticosteroid": ("budesonide", "fluticasone", "布地奈德", "氟替卡松"),
    "bronchodilator": ("salbutamol", "albuterol", "tiotropium", "沙丁胺醇", "噻托溴铵"),
}
_SYN_MULTI_MEDICATIONS: Dict[str, Tuple[str, ...]] = {
    # labelled as weak/moderate CYP3A4 inhibitors by the sirolimus label and also calcium channel blockers
    "diltiazem": ("moderate_cyp3a4_inhibitor", "calcium_channel_blocker"),
    "地尔硫䓬": ("moderate_cyp3a4_inhibitor", "calcium_channel_blocker"),
    "verapamil": ("moderate_cyp3a4_inhibitor", "calcium_channel_blocker"),
    "维拉帕米": ("moderate_cyp3a4_inhibitor", "calcium_channel_blocker"),
    "cimetidine": ("moderate_cyp3a4_inhibitor", "acid_reducer"), "西咪替丁": ("moderate_cyp3a4_inhibitor", "acid_reducer")}
# Recognised words that no rule of the table depends on: not used as facts, and a note says so (they do not make the
# rest of the list unknown, because the engine knows they change nothing).
IGNORED: Dict[str, str] = {
    "gout": "规则表中没有依赖痛风的注意事项", "痛风": "规则表中没有依赖痛风的注意事项",
    "lactose_intolerance": "规则表中没有依赖乳糖不耐受的注意事项", "乳糖不耐受": "规则表中没有依赖乳糖不耐受的注意事项",
    # being on estrogen or testosterone already: no rule of the table depends on it (docs/intervention-checklist.md
    # lists these words as "not used"; 2026-11-30 second round)
    **{w: "规则表中没有依赖正在使用雌激素的注意事项" for w in (
        "estrogen", "oestrogen", "estradiol", "oral contraceptive", "combined oral contraceptive", "雌激素", "雌二醇",
        "口服避孕药", "避孕药")},
    **{w: "规则表中没有依赖正在使用睾酮的注意事项" for w in ("testosterone", "androgen", "睾酮", "雄激素", "十一酸睾酮")},
    "nsaid": "规则表中没有依赖非甾体抗炎药的注意事项（原白藜芦醇–NSAID 规则的引语不涉及 NSAID，已删除）",
    "ibuprofen": "规则表中没有依赖非甾体抗炎药的注意事项", "布洛芬": "规则表中没有依赖非甾体抗炎药的注意事项"}
OPS = {"<": lambda a, b: a < b, "<=": lambda a, b: a <= b, ">": lambda a, b: a > b, ">=": lambda a, b: a >= b}
LEVELS = ("avoid", "caution", "monitor", "not_studied")
# designs whose benefit can make the lean "reasonable_to_consider"; a meta-analysis of cohort studies
# ("cohort_meta-analysis") and single cohorts or pilots never do
RANDOMISED = ("rct", "meta-analysis")
# fact -> {unit as written (lower case): factor to the fact's unit}. Used for facts given as {"value", "unit"} and for
# lab rows (measurements, a pasted report). A unit not listed is not guessed: the value is not used and a note says so.
UNITS: Dict[str, Dict[str, float]] = {
    "hba1c": {"%": 1.0, "% (ngsp)": 1.0}, "ldl": {"mmol/l": 1.0, "mg/dl": 1 / 38.67},
    "fasting_glucose": {"mmol/l": 1.0, "mg/dl": 1 / 18.016},
    "alt": {"u/l": 1.0, "iu/l": 1.0}, "platelets": {"10^9/l": 1.0, "10^3/ul": 1.0, "1000 cells/ul": 1.0, "k/ul": 1.0},
    "calcium": {"mmol/l": 1.0, "mg/dl": 0.2495}, "bmi": {"kg/m2": 1.0, "": 1.0},
    # "mL/min" alone is a clearance, not an eGFR (which is per 1.73 m2): not converted (2026-11-30 third round)
    "egfr": {"ml/min/1.73m2": 1.0},
    "serum_creatinine": {"mg/dl": 1.0, "umol/l": 1 / 88.42},
    "vitamin_d_25oh": {"nmol/l": 1.0, "ng/ml": 2.496, "ug/l": 2.496},
    "ferritin": {"ug/l": 1.0, "ng/ml": 1.0, "pmol/l": 1 / 2.247},
    "transferrin_saturation": {"%": 1.0},
    "hemoglobin": {"g/l": 1.0, "g/dl": 10.0, "mmol/l": 16.11},
    "hematocrit": {"%": 1.0},
    "psa": {"ng/ml": 1.0, "ug/l": 1.0},
    "systolic_bp": {"mmhg": 1.0}, "diastolic_bp": {"mmhg": 1.0}, "ejection_fraction": {"%": 1.0},
    "weight_kg": {"kg": 1.0, "kgs": 1.0, "lb": 0.45359237, "lbs": 0.45359237, "pound": 0.45359237, "pounds": 0.45359237,
                  "磅": 0.45359237, "g": 0.001},
    "albumin": {"g/l": 1.0, "g/dl": 10.0}}
# fact -> the analyte name of the shared unit rewrites (tools/lk/aliases.UNIT_REWRITE: HbA1c mmol/mol, L/L, G/L, 斤 ...),
# applied before this module's own table so that one unit reads the same in every module
_REWRITE_ANALYTE = {"hba1c": "hba1c", "hematocrit": "hematocrit", "platelets": "platelets", "weight_kg": "weight"}
# analyte as the alias table (or the library's own names) calls it -> fact
_ANALYTE_FACT = {"hba1c": "hba1c", "ldl": "ldl", "alt": "alt", "platelets": "platelets", "calcium": "calcium", "bmi": "bmi",
                 "creatinine": "serum_creatinine", "ferritin": "ferritin", "transferrin_saturation": "transferrin_saturation",
                 "hemoglobin": "hemoglobin", "hematocrit": "hematocrit", "egfr": "egfr", "psa": "psa",
                 "vitamin_d_25oh": "vitamin_d_25oh", "fasting_glucose": "fasting_glucose", "weight": "weight_kg",
                 "sbp": "systolic_bp", "dbp": "diastolic_bp", "albumin": "albumin",
                 # names the shared alias table may use for 25-hydroxyvitamin D (R-P1-7, coordinated with G1)
                 "vitamin_d": "vitamin_d_25oh", "25ohd": "vitamin_d_25oh", "vitamin_d_25_oh": "vitamin_d_25oh"}
# report names for facts the shared alias table (tools/lk/aliases.py) does not carry yet. A plain "glucose" / "血糖" is
# not taken as fasting glucose: only a name that says fasting is.
_LAB_NAMES: Dict[str, Tuple[str, ...]] = {
    "fasting_glucose": ("fasting glucose", "fasting plasma glucose", "fasting blood glucose", "glucose fasting",
                        "glucose, fasting", "fpg", "fbg", "空腹血糖", "空腹葡萄糖", "空腹血浆葡萄糖", "glu(空腹)"),
    "psa": ("psa", "total psa", "tpsa", "prostate specific antigen", "prostate-specific antigen", "前列腺特异性抗原",
            "总前列腺特异性抗原"),
    "egfr": ("egfr", "estimated gfr", "estimated glomerular filtration rate", "egfr ckd-epi", "egfr (ckd-epi)",
             "估算肾小球滤过率", "肾小球滤过率估算值", "估算的肾小球滤过率"),
    "vitamin_d_25oh": ("25-hydroxyvitamin d", "25 hydroxyvitamin d", "25(oh)d", "25-oh vitamin d", "25-oh-d",
                       "vitamin d, 25-hydroxy", "vitamin d 25-oh", "total 25(oh)d", "25-羟维生素d", "25羟维生素d",
                       "25-羟基维生素d", "总25-羟维生素d"),
}
# dose: unit -> mg; period -> doses' period in weeks
DOSE_UNITS = {"mg": 1.0, "g": 1000.0, "mcg": 0.001, "ug": 0.001, "µg": 0.001, "μg": 0.001, "微克": 0.001, "毫克": 1.0, "克": 1000.0}
DOSE_PER_WEEK = {"day": 7.0, "week": 1.0, "month": 7 / 30.4375}
DOSE_IU_UNITS = ("IU", "iu", "国际单位", "单位")
LEAN_ZH = {"not_advised": "不建议：有明确的不适用情况", "clinician_first": "先由医生评估，再决定是否开始",
           "needs_facts": "还缺关键事实：有可能不适用的情况尚未核对，补上 missing_facts 后再判断，在此之前不给出可以考虑",
           "reasonable_to_consider": "可以考虑：已核对的注意事项都不适用，且有人体随机试验证据",
           "insufficient_human_evidence": "人体证据不足：已核对的注意事项都不适用，但也没有可靠的人体随机试验支持"}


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
    if kind == "human_evidence":
        for cond in row.get("population_condition") or []:
            if cond not in CONDITIONS:
                return f"population condition {cond!r} is not in the vocabulary"
        for cond in row.get("population_when") or []:
            why = condition_problem(cond)
            if why or cond.get("field") == "other":
                return "population: " + (why or "free text cannot decide who the evidence covers")
        why = benefit_fields_problem(row)
        if why:
            return why
    if kind in ("thresholds", "classifications"):
        if not row.get("when"):
            return "a threshold states when the condition follows"
        sets = row.get("sets")
        if kind == "classifications":
            if not row.get("class_zh") or row.get("fact") not in NUMERIC:
                return "a classification names a numeric fact and a class"
        elif sets is not None:
            if not isinstance(sets, dict) or not sets or any(k not in BOOLEAN or not isinstance(v, bool) for k, v in sets.items()):
                return "a threshold sets only yes/no facts"
        elif row.get("condition") not in CONDITIONS:
            return f"threshold condition {row.get('condition')!r} is not in the vocabulary"
        for cond in list(row.get("when") or []) + list(row.get("unless") or []) + list(row.get("absent_when") or []):
            why = condition_problem(cond)
            if why or cond.get("field") in ("condition", "medication", "other"):
                return why or "a threshold is read from numbers and yes/no facts only"
    if kind == "cautions":
        if row.get("level") not in LEVELS:
            return f"level {row.get('level')!r} is not one of {', '.join(LEVELS)}"
        if row.get("level") == "not_studied" and not isinstance(row.get("limits"), list):
            return "a not_studied row lists the benefit rows it limits (limits: [] when none, ['*'] for all)"
        for cond in row.get("applies_when") or []:
            why = condition_problem(cond)
            if why:
                return why
    return None


def benefit_fields_problem(row: Dict[str, Any]) -> Optional[str]:
    """not_represented, dose_studied and represents on a human_evidence row, as the engine reads them (None when fine)."""
    groups = row.get("not_represented")
    if groups is not None:
        if not isinstance(groups, list):
            return "not_represented must be a list of {when, zh}"
        for group in groups:
            if not isinstance(group, dict) or not group.get("when") or not group.get("zh"):
                return "each not_represented entry states when (conditions) and zh"
            for cond in group["when"]:
                why = condition_problem(cond)
                if why or cond.get("field") == "other":
                    return "not_represented: " + (why or "free text cannot decide who the evidence covers")
    studied = row.get("dose_studied")
    if studied is not None:
        if not isinstance(studied, dict) or not any(isinstance(studied.get(k), (int, float)) for k in ("min_mg_week", "max_mg_week")):
            return "dose_studied gives min_mg_week and/or max_mg_week"
    represents = row.get("represents")
    if represents is not None and (not isinstance(represents, list) or not all(isinstance(x, str) for x in represents)):
        return "represents lists not_studied row ids"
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
    for section in ("thresholds", "classifications"):
        kept_rows = []
        for row in raw.get(section) or []:
            why = _row_problem(row, sources, section)
            if why:
                dropped.append({"intervention": None, "row": row.get("id") or section, "why": why})
                continue
            row = dict(row)
            if isinstance(row.get("source"), str):
                row["source_id"] = row["source"]
                row["source"] = {k: v for k, v in sources[row["source"]].items() if k not in ("fetch", "text_sha256")}
            kept_rows.append(row)
        out[section] = kept_rows
    out["not_loaded"] = dropped
    return out


def load_table(lib: Library) -> Dict[str, Any]:
    path = lib.root / TABLE
    if not path.is_file():
        raise LKError(f"{TABLE} is missing from this library", "library_broken")
    return verified_table(json.loads(path.read_text(encoding="utf-8")))


# words that name a group of interventions in the table rather than one of them
UMBRELLA = {"nad": ("nicotinamide_riboside", "nmn"), "nad+": ("nicotinamide_riboside", "nmn"),
            "nadprecursor": ("nicotinamide_riboside", "nmn"), "nad+precursor": ("nicotinamide_riboside", "nmn"),
            "nad补充剂": ("nicotinamide_riboside", "nmn"), "nad+补充剂": ("nicotinamide_riboside", "nmn"),
            "senolytic": ("dasatinib_quercetin", "fisetin"), "senolytics": ("dasatinib_quercetin", "fisetin"),
            "衰老细胞清除剂": ("dasatinib_quercetin", "fisetin"),
            # common words for a kind of training or of fasting (2026-11-30 second round): the host picks one
            **{w: ("hiit", "resistance_training", "endurance_training") for w in (
                "exercise", "physical activity", "workout", "training", "运动", "锻炼", "体育锻炼", "健身", "体育运动",
                "身体活动", "体力活动")},
            **{w: ("intermittent_fasting", "caloric_restriction") for w in (
                "fasting", "禁食", "断食", "节食")}}
UMBRELLA = {_fold(k): v for k, v in UMBRELLA.items()}


def _raw_names(item: Dict[str, Any]) -> List[str]:
    return [item["id"]] + list(item.get("names_en") or []) + list(item.get("names_zh") or [])


def _contains(query: str, listed: str) -> bool:
    """The query names a listed name: as whole words for Latin names ("heparin" does not contain EPA), and not right
    after 抗 ("anti-") for Chinese names."""
    if len(_fold(listed)) < 3:
        return False
    q = str(query).casefold()
    if re.fullmatch(r"[\x00-\x7f]+", listed):
        words = re.sub(r"[\s_\-]+", " ", listed.casefold()).strip()
        pattern = r"(?<![a-z0-9])" + r"[\s_\-]*".join(re.escape(w) for w in words.split(" ")) + r"(?![a-z0-9])"
        return re.search(pattern, q) is not None
    folded, target = _fold(query), _fold(listed)
    at = folded.find(target)
    while at >= 0:
        if not folded[max(0, at - 1):at] == "抗":
            return True
        at = folded.find(target, at + 1)
    return False


def _names(item: Dict[str, Any]) -> List[str]:
    return [_fold(n) for n in [item["id"]] + list(item.get("names_en") or []) + list(item.get("names_zh") or [])]


def match_intervention(table: Dict[str, Any], name: str) -> Tuple[Optional[Dict[str, Any]], List[str]]:
    """(the intervention, []) or (None, the ids a broader or partial name could mean)."""
    want = _fold(name)
    items = table.get("interventions", [])
    if want in UMBRELLA:
        return None, [i for i in UMBRELLA[want] if any(it["id"] == i for it in items)]
    for item in items:
        if want in _names(item):
            return item, []
    # a name that contains a listed one ("16:8 间歇性禁食"), or a listed name that starts with the query ("keto")
    hits = [item for item in items if any(_contains(name, n) for n in _raw_names(item))]
    if not hits and len(want) >= 4:
        hits = [item for item in items if any(n.startswith(want) for n in _names(item))]
    if len(hits) == 1:
        return hits[0], []
    return None, [h["id"] for h in hits]


def find_intervention(table: Dict[str, Any], name: str) -> Optional[Dict[str, Any]]:
    return match_intervention(table, name)[0]


def _unit(unit: Any) -> str:
    """A unit as the shared table reads it (tools/lk/aliases.unit_key: mg% = mg/dL, g/100 mL = g/dL, gm/dl, mcg = ug,
    ×10⁹/L = 10^9/L, 公斤 = kg ...), with m^2 written m2."""
    key = aliases.unit_key(str(unit or "").strip())
    key = key.replace("m^2", "m2").replace("x10^", "10^")
    return re.sub(r"^10\*\*?([0-9])", r"10^\1", key)


def convert(fact: str, value: Any, unit: Any) -> Optional[float]:
    """value in `unit` -> the fact's own unit; None when the unit is not one the table lists (never guessed). Units are
    read through the shared unit table (aliases.unit_key and aliases.rewrite_unit), as every module of the library does."""
    if fact in _REWRITE_ANALYTE:
        rewritten = aliases.rewrite_unit(_REWRITE_ANALYTE[fact], value, unit)
        if rewritten is not None:
            value, unit = rewritten
    key = _unit(unit)
    table = {_unit(k): v for k, v in UNITS.get(fact, {}).items()}
    factor = table.get(key)
    if factor is None and fact in NUMERIC and key == _unit(NUMERIC[fact]):
        factor = 1.0
    if factor is None:
        return None
    return round(_number(value) * factor, 4)


def weekly_dose(dose: Dict[str, Any], item: Optional[Dict[str, Any]]) -> Tuple[float, str]:
    """A stated dose (value, unit, per day|week|month, times per period, or every_days) -> mg per week, and how."""
    try:
        value = _number(dose["value"])
    except (KeyError, TypeError, ValueError) as exc:
        raise LKError("dose needs a numeric value", "bad_input", 3) from exc
    if value <= 0:
        raise LKError(f"dose value must be positive, not {value:g}", "bad_input", 3)
    unit = str(dose.get("unit") or "").strip().lower()
    if unit in {u.lower() for u in DOSE_IU_UNITS}:
        per_mg = (item or {}).get("iu_per_mg")
        if not per_mg:
            raise LKError("this intervention has no IU conversion in the table; give the dose in mg", "bad_input", 3)
        mg, how_unit = value / float(per_mg), f"{value:g} IU = {value / float(per_mg):g} mg ({per_mg:g} IU per mg)"
    elif unit in DOSE_UNITS:
        mg, how_unit = value * DOSE_UNITS[unit], f"{value:g} {unit} = {value * DOSE_UNITS[unit]:g} mg"
    else:
        raise LKError(f"dose unit {unit!r} not understood; use mg, g, mcg (µg, ug) or IU (国际单位)", "bad_input", 3)
    if dose.get("every_days") is not None:
        try:
            every = _number(dose["every_days"])
        except (TypeError, ValueError) as exc:
            raise LKError("every_days must be a number", "bad_input", 3) from exc
        if every <= 0:
            raise LKError("every_days must be positive", "bad_input", 3)
        weekly, how_freq = mg * 7 / every, f"once every {every:g} days"
    else:
        per = str(dose.get("per") or "").strip().lower()
        if per not in DOSE_PER_WEEK:
            raise LKError("dose needs per (day, week or month) or every_days", "bad_input", 3)
        try:
            times = 1.0 if dose.get("times") is None else _number(dose["times"])
        except (TypeError, ValueError) as exc:
            raise LKError("times must be a number", "bad_input", 3) from exc
        if times <= 0:
            raise LKError(f"times must be positive, not {times:g}", "bad_input", 3)
        weekly, how_freq = mg * times * DOSE_PER_WEEK[per], f"{times:g} time(s) per {per}"
    return round(weekly, 4), f"{how_unit}, {how_freq} -> {round(weekly, 4):g} mg/week"


def _syn_index() -> Dict[str, Dict[str, Tuple[str, ...]]]:
    out: Dict[str, Dict[str, Tuple[str, ...]]] = {"conditions": {}, "medications": {}}
    for key, vocab, single, multi in (("conditions", CONDITIONS, _SYN_CONDITIONS, _SYN_MULTI_CONDITIONS),
                                      ("medications", MEDICATIONS, _SYN_MEDICATIONS, _SYN_MULTI_MEDICATIONS)):
        index = out[key]
        for term in vocab:
            index[_fold(term)] = (term,)
            index[_fold(term.replace("_", " "))] = (term,)
        for term, names in single.items():
            for n in names:
                index.setdefault(_fold(n), (term,))
        for n, terms in multi.items():
            index[_fold(n)] = terms
    return out


SYNONYMS = _syn_index()
# "CKD 4期", "CKD stage 3a", "CKD G5", "慢性肾病 4 期", "慢性肾脏病G2期", "stage 4 CKD", "CKD 5D" (KDIGO GFR categories G1-G5;
# 5D = on dialysis). Folded words (no spaces, lower case) are matched.
_CKD_NAME = r"(?:ckd|chronickidneydisease|慢性肾脏?病|慢性肾功能不全|肾病)"
_CKD_STAGE = re.compile(r"^(?:" + _CKD_NAME + r"(?:stage|g|第)?([1-5一二三四五])([ab]|d)?期?|(?:stage|g)([1-5])([ab]|d)?" + _CKD_NAME + r")$")
_CN_DIGIT = {"一": "1", "二": "2", "三": "3", "四": "4", "五": "5"}


def ckd_stage_terms(word: Any) -> Optional[Tuple[str, ...]]:
    """The vocabulary terms a staged CKD word stands for, or None when the word is not one."""
    m = _CKD_STAGE.match(_fold(word))
    if not m:
        return None
    stage = _CN_DIGIT.get(m.group(1) or m.group(3), m.group(1) or m.group(3))
    suffix = m.group(2) or m.group(4) or ""
    if stage == "5" and suffix == "d":
        return ("on_dialysis",)
    return ("ckd_stage_4_5",) if stage in ("4", "5") else ("ckd_stage_1_3",)
_IGNORED_FOLDED = {_fold(k): v for k, v in IGNORED.items()}


def _expand(terms: Iterable[str]) -> Dict[str, Set[str]]:
    """One word's terms -> what is present, what is possible, and conditions implied (present / possible)."""
    present: Set[str] = set()
    possible: Set[str] = set()
    excluded: Set[str] = set()
    implied: Set[str] = set()
    implied_possible: Set[str] = set()
    stack = list(terms)
    while stack:
        term = stack.pop()
        if term in present:
            continue
        present.add(term)
        spec = TERMS.get(term) or {}
        stack.extend(spec.get("is", ()))
        possible.update(spec.get("may_be", ()))
        excluded.update(spec.get("is_not", ()))
        implied.update(spec.get("is_condition", ()))
        implied_possible.update(spec.get("may_be_condition", ()))
    # what a possible term implies is possible too (a diuretic may be a thiazide, so may be an antihypertensive)
    queue = list(possible)
    while queue:
        spec = TERMS.get(queue.pop()) or {}
        for t in list(spec.get("is", ())) + list(spec.get("may_be", ())):
            if t not in possible:
                possible.add(t)
                queue.append(t)
        implied_possible.update(tuple(spec.get("is_condition", ())) + tuple(spec.get("may_be_condition", ())))
    return {"present": present, "possible": possible - present - excluded, "implied": implied, "implied_possible": implied_possible}


def read_terms(key: str, given: Iterable[Any]) -> Dict[str, Any]:
    """A list of conditions or medicines as the person gave it -> present terms (with what they imply), possible
    terms, conditions implied by medicines, unrecognised words and ignored words. Each word is expanded on its own, so
    "not strong" said of one medicine does not settle another."""
    present: Set[str] = set()
    possible: Set[str] = set()
    implied: Set[str] = set()
    implied_possible: Set[str] = set()
    unrecognised: List[str] = []
    ignored: List[str] = []
    for word in given:
        if word is None or not str(word).strip() or aliases.is_none_word(word):
            continue  # "none" / "无" / "没有": nothing listed (the same reading as survival-v2)
        folded = _fold(word)
        if folded in _IGNORED_FOLDED:
            ignored.append(str(word))
            continue
        terms = SYNONYMS[key].get(folded) or (ckd_stage_terms(word) if key == "conditions" else None)
        if not terms:
            unrecognised.append(str(word))
            continue
        one = _expand(terms)
        present |= one["present"]
        possible |= one["possible"]
        implied |= one["implied"]
        implied_possible |= one["implied_possible"]
    return {"present": present, "possible": possible - present, "implied_conditions": implied,
            "possible_conditions": implied_possible, "unrecognised": unrecognised, "ignored": ignored}


def _expand_conditions(terms: Iterable[str]) -> Tuple[Set[str], Set[str]]:
    out = read_terms("conditions", list(terms))
    return out["present"], out["possible"]


def derive(table: Dict[str, Any], facts: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Conditions that follow from numbers by the table's thresholds: present (when holds and unless does not) or
    absent (absent_when holds)."""
    out = []
    # a term of the vocabulary defined by a number (docs/intervention-checklist.md): recent_cardiac_event is a cardiac
    # event in the last 6 months, so months_since_cardiac_event settles it either way
    months = facts.get("months_since_cardiac_event")
    if months is not None:
        out.append({"condition": "recent_cardiac_event", "present": months < RECENT_CARDIAC_MONTHS,
                    "by": "definition.recent_cardiac_event",
                    "reason_zh": f"按清单定义：近期心脏事件指 {RECENT_CARDIAC_MONTHS} 个月内（距最近一次事件 {months:g} 个月）"})
    for row in table.get("thresholds") or []:
        if not row.get("when") or not row.get("condition"):
            continue
        when, _ = check({"applies_when": row["when"]}, facts)
        unless, _ = check({"applies_when": row["unless"]}, facts) if row.get("unless") else (False, [])
        absent, _ = check({"applies_when": row["absent_when"]}, facts) if row.get("absent_when") else (False, [])
        if when is True and unless is not True:
            out.append({"condition": row["condition"], "present": True, "by": row.get("id"), "reason_zh": row.get("reason_zh"),
                        "source": row.get("source"), "quote": row.get("quote")})
        elif absent is True:
            out.append({"condition": row["condition"], "present": False, "by": row.get("id"), "reason_zh": row.get("reason_zh"),
                        "source": row.get("source"), "quote": row.get("quote")})
    return out


def classify(table: Dict[str, Any], facts: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Parallel classifications of a number under different published schemes (BMI by WHO and by the Chinese
    standard): shown to the host, never used by a rule."""
    out = []
    for row in table.get("classifications") or []:
        held, _ = check({"applies_when": row["when"]}, facts)
        if held is True:
            out.append({"fact": row.get("fact"), "scheme_zh": row.get("scheme_zh"), "class_zh": row.get("class_zh"),
                        "by": row.get("id"), "source": row.get("source"), "quote": row.get("quote")})
    return out


def _analyte(name: str) -> Optional[str]:
    """The fact a report name stands for: the shared alias table (tools/lk/aliases.py, through reference.analyte_for)
    first, so advise reads names the way the rest of the library does; this module's own list only for names the
    shared table does not carry."""
    folded = _fold(name)
    analyte = reference.analyte_for(name)
    if analyte is not None and (analyte in _ANALYTE_FACT or analyte in UNITS):
        return analyte
    for fact, names in _LAB_NAMES.items():
        if folded in {_fold(n) for n in names}:
            return fact
    if analyte is None:
        bare = re.sub(r"[(\[（【][^)\]）】]*[)\]）】]", " ", name).strip()
        if bare and bare != name:
            return _analyte(bare)
        return folded if folded in UNITS else None
    return analyte


RECENT_CARDIAC_MONTHS = 6
WHO_OBESITY_BMI = 30
CHINA_OBESITY_BMI = 28
ALBUMIN_REFERENCE_G_L = 40.0
CALCIUM_PER_G_L_ALBUMIN = 0.02
_YES = {"true", "yes", "y", "1", "是", "有", "是的"}
_NO = {"false", "no", "n", "0", "否", "无", "没有", "不是"}
# values outside these ranges (in the engine's unit) are not used: a number in another unit (haemoglobin 13 meant as
# g/dL) is not read as written, and the note asks for the unit
PLAUSIBLE = {"age": (0, 120), "bmi": (8, 90), "weight_kg": (2, 400), "egfr": (1, 200), "serum_creatinine": (0.1, 25),
             "hba1c": (2, 20), "fasting_glucose": (1, 40), "ldl": (0.1, 20), "systolic_bp": (50, 300), "diastolic_bp": (20, 200),
             "alt": (1, 5000), "platelets": (1, 2000), "vitamin_d_25oh": (1, 1000), "calcium": (0.5, 6), "ferritin": (0.5, 20000),
             "transferrin_saturation": (0.5, 100), "hemoglobin": (30, 250), "hematocrit": (10, 80), "psa": (0, 10000),
             "ejection_fraction": (5, 90), "months_since_cardiac_event": (0, 1200), "unintentional_weight_loss_pct": (0, 80),
             "albumin": (10, 70)}


def split_value_unit(text: str) -> Tuple[str, str]:
    """"120 ng/mL" or "120ng/mL" -> ("120", "ng/mL"); text that does not start with a number is returned whole (the
    caller then reports it as not a number)."""
    m = re.fullmatch(r"\s*([-+]?[0-9][0-9.,]*)\s*(\S.*)?", str(text))
    if not m:
        return str(text).strip(), ""
    return m.group(1), (m.group(2) or "").strip()


def _number(value: Any) -> float:
    """A number as given; a thousands comma ("1,200") is refused because "1,2" style decimals also occur."""
    if isinstance(value, bool):
        raise ValueError("a yes/no is not a number")
    text = str(value).strip()
    if re.fullmatch(r"[-+]?\d{1,3}(,\d{3})+", text):
        raise ValueError(f"{text} could be a thousands separator or a decimal comma")
    number = float(text.replace(",", "."))
    if number != number or number in (float("inf"), float("-inf")):
        raise ValueError("not a finite number")
    return number


def _plausible(key: str, value: float, notes: List[str]) -> bool:
    low, high = PLAUSIBLE.get(key, (float("-inf"), float("inf")))
    if low <= value <= high:
        return True
    notes.append(f"{key}: {value:g} is outside {low:g}-{high:g} {NUMERIC.get(key, '')}; not used (give the unit if it is another one)")
    return False


# input size limits (characters / entries): longer input is refused, not cut
MAX_NAME = 200
MAX_TEXT = 200_000
MAX_LIST = 200
MAX_ROWS = 2_000
# a stated dose above this (mg per week; 1 kg per day) is not a dose anyone takes: refused as a typing error
DOSE_MAX_MG_WEEK = 7_000_000.0


def check_payload(payload: Any) -> None:
    """Refuse malformed input with bad_input and the reason, before any of it is read (never a crash)."""
    if not isinstance(payload, dict):
        raise LKError("the input must be a JSON object with intervention and the person's facts", "bad_input", 3)
    for key in ("intervention", "person", "sex", "panel_ref"):
        value = payload.get(key)
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, (str, int, float)):
            raise LKError(f"{key} must be text", "bad_input", 3)
        if len(str(value)) > MAX_NAME:
            raise LKError(f"{key} is longer than {MAX_NAME} characters", "bad_input", 3)
    text = payload.get("panel_text")
    if text is not None:
        if not isinstance(text, str):
            raise LKError("panel_text must be text (a pasted report)", "bad_input", 3)
        if len(text) > MAX_TEXT:
            raise LKError(f"panel_text is longer than {MAX_TEXT} characters", "bad_input", 3)
    rows = payload.get("measurements")
    if rows is not None:
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise LKError("measurements must be a list of objects {item, value, unit}", "bad_input", 3)
        if len(rows) > MAX_ROWS:
            raise LKError(f"measurements has more than {MAX_ROWS} rows", "bad_input", 3)
        for r in rows:
            if not isinstance(r.get("item"), str) or len(r["item"]) > MAX_NAME:
                raise LKError("each measurement needs item as text (at most %d characters)" % MAX_NAME, "bad_input", 3)
            if r.get("unit") is not None and (not isinstance(r["unit"], str) or len(r["unit"]) > MAX_NAME):
                raise LKError("a measurement's unit must be text", "bad_input", 3)
    for key in ("conditions", "medications"):
        given = payload.get(key)
        if isinstance(given, str) and len(given) > MAX_TEXT:
            raise LKError(f"{key} is too long", "bad_input", 3)
        if isinstance(given, list):
            if len(given) > MAX_LIST:
                raise LKError(f"{key} has more than {MAX_LIST} entries", "bad_input", 3)
            if any(g is not None and (not isinstance(g, str) or len(g) > MAX_NAME) for g in given):
                raise LKError(f"each entry of {key} must be text of at most {MAX_NAME} characters", "bad_input", 3)


def facts_from(payload: Dict[str, Any], item: Optional[Dict[str, Any]] = None,
               table: Optional[Dict[str, Any]] = None) -> Tuple[Dict[str, Any], List[str]]:
    """What is known about the person: numbers, yes/no facts, conditions and medicines, and where each came from."""
    check_payload(payload)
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
            if _plausible(key, value, notes):
                facts[key] = value
            continue
        try:
            value = _number(given)
        except (TypeError, ValueError) as exc:
            raise LKError(f"{key} must be a number in {NUMERIC[key]} ({exc})", "bad_input", 3) from exc
        if _plausible(key, value, notes):
            facts[key] = value
    if payload.get("dose") is not None and "weekly_dose_mg" not in facts:
        if not isinstance(payload["dose"], dict):
            raise LKError("dose must be an object: value, unit, per (day|week|month), times, or every_days", "bad_input", 3)
        facts["weekly_dose_mg"], how = weekly_dose(payload["dose"], item)
        if facts["weekly_dose_mg"] > DOSE_MAX_MG_WEEK:
            raise LKError(f"dose {facts['weekly_dose_mg']:g} mg/week is above {DOSE_MAX_MG_WEEK:g} mg/week (1 kg a day); "
                          "check the value and unit", "bad_input", 3)
        notes.append("dose: " + how)
    for key in BOOLEAN:
        given = payload.get(key)
        if given is None:
            continue
        word = str(given).strip().lower()
        if given is True or word in _YES:
            facts[key] = True
        elif given is False or word in _NO:
            facts[key] = False
        else:
            notes.append(f"{key}: {given!r} is neither yes nor no; treated as not known")
    lists: Dict[str, Dict[str, Any]] = {}
    for key in ("conditions", "medications"):
        given = payload.get(key)
        if given is None:
            continue
        if isinstance(given, str):
            given = [g for g in re.split(r"[,，、;；]+", given) if g.strip()]
            if not given:
                continue
        if not isinstance(given, list):
            raise LKError(f"{key} must be a list", "bad_input", 3)
        usable = [g for g in given if g is not None and str(g).strip()]
        if given and not usable:
            notes.append(f"{key}: the list holds only blank entries; treated as not given")
            continue
        lists[key] = read_terms(key, usable)
        if lists[key]["unrecognised"]:
            notes.append(f"{key}: not recognised: {', '.join(lists[key]['unrecognised'])}; every rule that depends on "
                         f"{key} is treated as unknown (use the terms in docs/intervention-checklist.md)")
        for word in lists[key]["ignored"]:
            notes.append(f"{key}: {word} not used（{_IGNORED_FOLDED[_fold(word)]}）")
    if "conditions" in lists or "medications" in lists:
        cond = lists.get("conditions") or read_terms("conditions", [])
        med = lists.get("medications") or read_terms("medications", [])
        implied_present, implied_possible = _expand_conditions(med["implied_conditions"])
        possible_from_meds, _ = _expand_conditions(med["possible_conditions"])
        if "conditions" in lists:
            facts["conditions"] = sorted(cond["present"] | implied_present)
            facts["conditions_possible"] = sorted((cond["possible"] | implied_possible | possible_from_meds)
                                                  - set(facts["conditions"]))
            if cond["unrecognised"]:
                facts["conditions_unrecognised"] = cond["unrecognised"]
        elif implied_present or possible_from_meds:
            facts["conditions_partial"] = sorted(implied_present)  # known from medicines; the rest is unknown
        if "medications" in lists:
            facts["medications"] = sorted(med["present"])
            facts["medications_possible"] = sorted(med["possible"] - med["present"])
            if med["unrecognised"]:
                facts["medications_unrecognised"] = med["unrecognised"]
    text = store.resolve(payload) if (payload.get("panel_text") or payload.get("panel_ref")) else None
    rows = list(payload.get("measurements") or [])
    if text:
        people = panel.parse_panel(text)
        pick = [p for p in people if str(p["label"]).upper() == str(payload.get("person", "")).strip().upper()] if payload.get("person") else people
        if payload.get("person") and not pick:
            raise LKError(f"person {payload['person']!r} is not in the text; the people found are: "
                          + (", ".join(str(p["label"]) for p in people) or "none"), "bad_input", 3)
        if len(pick) == 1:
            rows += pick[0]["rows"]
            if "age" not in facts and pick[0]["age"] is not None:
                facts["age"] = float(pick[0]["age"])
            if payload.get("sex") is None and pick[0]["sex"]:
                payload = {**payload, "sex": pick[0]["sex"]}
        elif len(pick) > 1:
            notes.append("the text describes several people; give person to read one of them")
    if payload.get("sex"):
        # the shared reading (tools/lk/aliases.norm_sex); trailing punctuation ("female.") is not part of the word
        sex = norm_sex(re.sub(r"[\s.,;:!?。，；：！？]+$", "", str(payload["sex"])))
        if sex not in CATEGORICAL["sex"]:
            raise LKError(f"sex {payload['sex']!r} not understood: give male or female (男/女)", "bad_input", 3)
        facts["sex"] = sex
    for row in rows:
        name = str(row.get("item", ""))
        analyte = _analyte(name)
        fact = _ANALYTE_FACT.get(analyte or "") or (analyte if analyte in UNITS else None)
        if fact is None:
            continue
        try:
            value = convert(fact, row.get("value"), row.get("unit"))
        except (TypeError, ValueError) as exc:
            notes.append(f"{name}: value {row.get('value')!r} not used ({exc})")
            continue
        if value is None:
            notes.append(f"{name}: unit {row.get('unit')!r} not converted, value not used")
        elif fact not in facts and _plausible(fact, value, notes):
            facts[fact] = value
    for key in ("pregnant", "breastfeeding"):
        # a contradiction is reported, never resolved by the engine: the stated yes is kept (its rules stay in force)
        if facts.get(key) is True and facts.get("sex") == "male":
            notes.append(f"warning: {key} is yes but sex is male; check the input (the yes is kept, so its rules apply)")
        if facts.get(key) is True and facts.get("age") is not None and facts["age"] < 10:
            notes.append(f"warning: {key} is yes but age is {facts['age']:g}; check the input (the yes is kept)")
    if facts.get("sex") == "male":
        for key in ("pregnant", "breastfeeding"):
            if key not in facts:
                facts[key] = False
                notes.append(f"{key}: no (the person is male)")
    if "calcium" in facts:
        if "albumin" in facts:
            # MSD Manual: total calcium moves about 0.2 mmol/L per 1 g/dL (10 g/L) of albumin, normal albumin 40 g/L
            # (source msd_hypocalcemia, quoted on the table's hypercalcaemia threshold)
            total = facts["calcium"]
            facts["calcium_total"] = total
            facts["calcium"] = round(total + CALCIUM_PER_G_L_ALBUMIN * (ALBUMIN_REFERENCE_G_L - facts["albumin"]), 3)
            notes.append(f"calcium: total {total:g} mmol/L corrected for albumin {facts['albumin']:g} g/L -> {facts['calcium']:g} mmol/L")
        else:
            notes.append("calcium: total calcium, not corrected for albumin (give albumin to correct it)")
    if table is not None:
        for row in table.get("thresholds") or []:
            sets = row.get("sets") or {}
            if not sets:
                continue
            when, _ = check({"applies_when": row["when"]}, facts)
            if when is True:
                for key, value in sets.items():
                    if key not in facts:
                        facts[key] = value
                        notes.append(f"{key}: {'yes' if value else 'no'} ({row.get('reason_zh')})")
        derived = derive(table, facts)
        if derived:
            facts["conditions_derived"] = derived
        classes = classify(table, facts)
        if classes:
            facts["classifications"] = classes
    return facts, notes


def _condition_state(value: str, facts: Dict[str, Any]) -> Any:
    """True | False | "unknown" for one condition of the vocabulary."""
    derived = {d["condition"]: d["present"] for d in facts.get("conditions_derived") or []}
    if value in (facts.get("conditions") or []) or value in (facts.get("conditions_partial") or []):
        return True
    if derived.get(value) is True:
        return True
    if derived.get(value) is False:  # a number that defines the condition settles it, even after a broader word
        return False
    if "conditions" not in facts:
        return "unknown"
    if value in (facts.get("conditions_possible") or []):
        return "unknown"
    if facts.get("conditions_unrecognised"):
        return "unknown"
    return False


def _medication_state(value: str, facts: Dict[str, Any]) -> Any:
    if "medications" not in facts:
        return "unknown"
    if value in facts["medications"]:
        return True
    if value in (facts.get("medications_possible") or []) or facts.get("medications_unrecognised"):
        return "unknown"
    return False


def check(rule: Dict[str, Any], facts: Dict[str, Any]) -> Tuple[Any, List[str]]:
    """(True | False | "unknown" | "not_checkable", the facts it would need)."""
    result: Any = True
    need: List[str] = []
    for cond in rule.get("applies_when") or []:
        field, op, value = cond.get("field"), cond.get("op"), cond.get("value")
        if field == "other":
            return "not_checkable", []
        if field in ("condition", "medication"):
            state = _condition_state(value, facts) if field == "condition" else _medication_state(value, facts)
            if state == "unknown":
                need.append(field + "s")
                result = "unknown" if result is True else result
            elif state is False:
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
            if (field == "months_since_cardiac_event" and field not in facts and op in ("<", "<=")
                    and float(value) <= RECENT_CARDIAC_MONTHS and _condition_state("recent_cardiac_event", facts) is False):
                # a cardiac event within the last 6 months is already ruled out, so one within fewer months is too: the
                # number is not asked for again (2026-11-30 third round)
                result = False
            elif field not in facts:
                need.append(field)
                result = "unknown" if result is True else result
            elif not OPS[op](facts[field], float(value)):
                result = False
        else:
            return "not_checkable", []
    return result, need


def _gap_names(gap: Dict[str, Any], row: Dict[str, Any]) -> bool:
    """Whether an evidence gap (a not_studied row) holds this benefit row back. It does unless the benefit row states,
    with a quote, that its population did include such people (`represents` lists the gap). `limits` names rows the
    gap is known to restrict (a trial excluded these people and the trial is part of that evidence); a gap that names
    no row (limits: []) still holds back every row that does not state it represents them: no benefit is carried to
    people the evidence is not shown to include (2026-11-30 third round)."""
    rid = row.get("id")
    limits = gap.get("limits") or []
    if rid in limits or "*" in limits:
        return True
    return gap.get("id") not in (row.get("represents") or [])


def _benefit_status(row: Dict[str, Any], facts: Dict[str, Any], gaps: List[Dict[str, Any]],
                    unknown_gaps: List[Dict[str, Any]]) -> Tuple[str, List[str], str]:
    """Does this benefit row count for this person? ("covered" | "not_covered" | "unknown", facts it needs, why).

    A row counts only when it is a randomised benefit, the person is in the population it was shown in
    (population_condition: one of these groups; population_when: every listed fact holds), the person is in none of the
    groups the row lists as not represented in that evidence (not_represented), a stated dose is within the doses
    studied (dose_studied), it is not specific to a product other than the intervention as such, and no evidence gap
    (an applying not_studied row) holds it back (_gap_names)."""
    if row.get("direction") != "benefit" or str(row.get("design", "")).lower() not in RANDOMISED:
        return "not_covered", [], "not a randomised benefit"
    if row.get("product_specific"):
        return "not_covered", [], "shown for a specific product: " + str(row["product_specific"])
    need: List[str] = []
    state = "covered"
    groups = row.get("population_condition") or []
    if groups:
        states = [_condition_state(g, facts) for g in groups]
        if True not in states:
            if "unknown" in states:
                state, need = "unknown", ["conditions"]
            else:
                return "not_covered", [], "the benefit was shown only in " + ", ".join(groups)
    if row.get("population_when"):
        held, more = check({"applies_when": row["population_when"]}, facts)
        if held is False:
            return "not_covered", [], "the person is outside the population the benefit was shown in"
        if held != True:  # noqa: E712 - "unknown"
            state = "unknown"
            need += [n for n in more if n not in need]
    for group in row.get("not_represented") or []:
        held, more = check({"applies_when": group.get("when") or []}, facts)
        if held is True:
            return "not_covered", [], "people like this one were not represented in this evidence: " + str(group.get("zh") or "")
        if held == "unknown":
            state = "unknown"
            need += [n for n in more if n not in need]
    studied = row.get("dose_studied") or {}
    dose = facts.get("weekly_dose_mg")
    if studied and dose is not None:
        low, high = studied.get("min_mg_week"), studied.get("max_mg_week")
        if (low is not None and dose < low) or (high is not None and dose > high):
            return "not_covered", [], "the stated dose is outside the doses studied: " + str(studied.get("zh") or "")
    if any(_gap_names(g, row) for g in gaps):
        return "not_covered", [], "an evidence gap applies to this person"
    for g in unknown_gaps:
        if _gap_names(g, row):
            state = "unknown"
            need += [n for n in g.get("need") or [] if n not in need]
    return state, need, ("covered" if state == "covered" else "whether the evidence covers this person depends on facts not given")


def _benefit_applies(row: Dict[str, Any], facts: Dict[str, Any]) -> bool:
    return _benefit_status(row, facts, [], [])[0] == "covered"


def _dose_only(need: List[str]) -> bool:
    return bool(need) and all(n == "weekly_dose_mg" for n in need)


def advise(lib: Library, payload: Dict[str, Any]) -> Dict[str, Any]:
    check_payload(payload)
    name = payload.get("intervention")
    if not isinstance(name, str) or not name.strip():
        raise LKError("give intervention (a name such as 热量限制, intermittent fasting, rapamycin)", "bad_input", 3)
    table = load_table(lib)
    item, candidates = match_intervention(table, name)
    library = evidence.query(lib, [name], limit=6)["results"][0]
    held = {"counts": library.get("counts"), "trial_effects": (library.get("trial_effects") or [])[:6],
            "human_rows": ((library.get("human") or {}).get("rows") or [])[:4]}
    head = {"method": "intervention advice", "label_zh": "干预建议：分级证据、按这个人的情况核对适用与禁忌、需要监测的项目（不给剂量，不替人决定）",
            **lib.stamp()}
    if item is None and candidates:
        return {**head, "status": "ambiguous", "intervention": name, "candidates": candidates,
                "message_zh": "这个名称对应规则表中的多项干预，请选定其中一项再查：" + "、".join(candidates)}
    if item is None:
        known = [i["id"] for i in table.get("interventions", [])]
        return {**head, "status": "not_in_table", "intervention": name, "library_evidence": held,
                "message_zh": "规则表里没有这项干预，无法核对适用与禁忌；下面只有证据库里的记录。", "interventions_in_table": known}
    facts, notes = facts_from(payload, item, table)
    bmi = facts.get("bmi")
    if bmi is not None and CHINA_OBESITY_BMI <= bmi < WHO_OBESITY_BMI and any(
            c.get("field") == "bmi" and c.get("value") == WHO_OBESITY_BMI
            for rule in item.get("cautions") or [] for c in rule.get("applies_when") or []):
        # L3-P2-11: the rule keeps the guideline's own cut-off; the other standard is stated, not silently applied
        notes.append(f"bmi: {bmi:g} 按中国成人标准（WS/T 428—2013，BMI ≥28）属肥胖，按 WHO 标准（BMI ≥30）未达肥胖；"
                     "规则表中以 BMI 30 为界的条目照指南原文（ESPEN 用 WHO 标准）判断，没有改用中国标准，请医生结合判断")
    checks, gaps, unknown_gaps, dose_limits, missing = [], [], [], [], []
    for rule in item.get("cautions") or []:
        result, need = check(rule, facts)
        if result is False:
            continue
        entry = {"id": rule.get("id"), "level": rule["level"], "applies": result, "reason_zh": rule.get("reason_zh"),
                 "reason_en": rule.get("reason_en"), "when": rule.get("applies_when"), "monitor": rule.get("monitor") or [],
                 "source": rule.get("source"), "quote": rule.get("quote"), "also": rule.get("also") or []}
        if rule.get("product_scope_zh"):
            entry["product_scope_zh"] = rule["product_scope_zh"]
        if result == "unknown" and _dose_only(need):
            # the dose was not stated and this rule depends only on it: not a missing fact that holds the lean back
            # (a lean is still given, on the stated premise that the dose stays within this limit)
            dose_limits.append({**entry, "applies": "if_dose_exceeds"})
            continue
        if rule["level"] == "not_studied":
            entry["limits"] = rule.get("limits") or []
            if result is True:
                gaps.append(entry)
            elif result == "unknown":
                unknown_gaps.append({**entry, "need": need})
            continue
        checks.append(entry)
        if rule["level"] in ("avoid", "caution"):
            # a monitor row never changes the lean, so its unknown facts are not missing facts (they stay on the row)
            for n in need:
                if n not in missing:
                    missing.append(n)
    applying = [c for c in checks if c["applies"] is True]
    undecided = [c for c in checks if c["applies"] == "unknown" and c["level"] in ("avoid", "caution")]
    human = item.get("human_evidence") or []
    # an evidence gap whose facts are unknown asks for those facts (missing_facts) whenever it could change the lean:
    # when it names a benefit row that would otherwise still count for this person. Unknown is never taken as covered.
    for g in unknown_gaps:
        g["could_change_lean"] = any(
            _gap_names(g, row) and _benefit_status(row, facts, gaps, [])[0] != "not_covered" for row in human)
        if g["could_change_lean"]:
            for n in g["need"]:
                if n not in missing:
                    missing.append(n)
    benefit = []
    for row in human:
        if row.get("direction") != "benefit" or str(row.get("design", "")).lower() not in RANDOMISED:
            continue
        state, need, why_row = _benefit_status(row, facts, gaps, unknown_gaps)
        benefit.append({"id": row.get("id"), "claim_zh": row.get("claim_zh"), "covers_person": state, "why": why_row})
        if state == "unknown":
            for n in need:
                if n not in missing:
                    missing.append(n)
    covered = [b for b in benefit if b["covers_person"] == "covered"]
    open_cover = [b for b in benefit if b["covers_person"] == "unknown"]
    harms = [h for h in human if h.get("direction") == "harm"]
    if any(c["level"] == "avoid" for c in applying):
        lean, why = "not_advised", "an 'avoid' caution applies to this person"
    elif any(c["level"] == "caution" for c in applying) or item.get("kind") == "drug":
        lean, why = "clinician_first", ("a 'caution' applies to this person" if any(c["level"] == "caution" for c in applying)
                                        else "it is a prescription drug")
    elif undecided:
        lean, why = "needs_facts", ("no caution applies yet, but " + str(len(undecided)) +
                                    " avoid/caution check(s) depend on facts not given (missing_facts)")
    elif covered:
        lean, why = "reasonable_to_consider", ("every avoid/caution check was decided and none applies, and a randomised "
                                               "trial or meta-analysis of trials in people shows benefit for people like this one")
    elif open_cover:
        lean, why = "needs_facts", ("no caution applies, but whether the randomised evidence of benefit covers this person "
                                    "depends on facts not given (missing_facts); unknown is not taken as covered")
    elif benefit:
        lean, why = "insufficient_human_evidence", (
            "every avoid/caution check was decided and none applies, but the randomised evidence of benefit does not "
            "cover this person (" + "; ".join(sorted({b["why"] for b in benefit})) + ")")
    else:
        lean, why = "insufficient_human_evidence", (
            "every avoid/caution check was decided and none applies, and no randomised trial or meta-analysis of trials "
            "in people shows benefit")
    lean_zh = LEAN_ZH[lean]
    if lean == "insufficient_human_evidence" and benefit:
        lean_zh = ("人体证据未覆盖此人：已核对的注意事项都不适用，有随机试验显示获益，但获益证据的纳入人群不包括与此人情况相同的人"
                   "（见 benefit_coverage、evidence_gaps），获益不能推到此人身上")
    elif lean == "needs_facts" and not undecided and open_cover:
        lean_zh = "还缺关键事实：获益证据是否覆盖此人取决于尚未提供的事实（见 missing_facts、benefit_coverage），在此之前不给出可以考虑"
    if dose_limits and lean in ("reasonable_to_consider", "insufficient_human_evidence", "needs_facts", "clinician_first"):
        lean_zh += "。未提供剂量：以上倾向以剂量不超过 dose_limits 所列界限为前提，超过时按该行等级重新判断"
    if harms and lean != "not_advised":
        lean_zh += "。另有随机试验报告的不良结果（见 harm_evidence），需一并权衡"
    monitoring = list(item.get("monitoring") or [])
    for c in applying:
        if c["level"] == "monitor" or c["monitor"]:
            monitoring += [{"what_zh": m, "because": c["id"] or c["reason_zh"], "source": c["source"]} for m in c["monitor"]]
    caveats = ["这是按公开证据和已知情况做的核对，不是处方；不给剂量，是否开始由本人和医生决定。"]
    if missing:
        caveats.append("有些核对项缺少这个人的信息（见 missing_facts）；补上后结论可能改变。")
    if facts.get("conditions_unrecognised") or facts.get("medications_unrecognised"):
        caveats.append("病史或用药中有未能识别的词（见 notes），依赖病史或用药的核对项一律按未知处理，没有当作不存在。")
    if any(c["applies"] == "not_checkable" for c in checks):
        caveats.append("标为 not_checkable 的注意事项无法自动核对，需要对照本人情况逐条看。")
    if any(c["level"] == "monitor" for c in applying) and lean != "not_advised":
        caveats.append("有适用于这个人的监测项（level monitor）：它不改变倾向，但开始后需要按 monitoring 定期检查。")
    if gaps:
        caveats.append("证据未覆盖：支撑这项干预的某些人体试验或说明书没有纳入与此人相同情况的人（见 evidence_gaps）。"
                       "这不是禁忌，不会让倾向变成需先由医生评估或不建议；被它点名的获益证据不推到此人身上（见 benefit_coverage）。")
    if unknown_gaps:
        caveats.append("有证据覆盖范围因缺事实无法判定（见 evidence_coverage_unknown）；未知不按已覆盖处理。")
    if dose_limits:
        caveats.append("未提供剂量，与剂量有关的核对项列在 dose_limits：剂量超过所列界限时适用。")
    if harms:
        caveats.append("人体试验报告过不良结果（见 harm_evidence），即使倾向为可以考虑，也需要权衡这些结果。")
    order = {"avoid": 0, "caution": 1, "monitor": 2}
    return {**head, "status": "ok", "intervention": {k: item.get(k) for k in ("id", "names_zh", "names_en", "kind", "category", "status")},
            "facts_used": facts, "lean": lean, "lean_zh": lean_zh, "lean_rule": why,
            "checks": sorted(checks, key=lambda c: (c["applies"] is not True, order.get(c["level"], 3))),
            "evidence_gaps": gaps, "evidence_coverage_unknown": unknown_gaps, "benefit_coverage": benefit,
            "dose_limits": dose_limits, "missing_facts": missing, "human_evidence": human,
            "harm_evidence": [{"id": h.get("id"), "claim_zh": h.get("claim_zh"), "design": h.get("design"),
                               "outcome_en": h.get("outcome_en"), "source": h.get("source")} for h in harms],
            "library_evidence": held, "monitoring": monitoring, "notes": notes, "caveats_zh": caveats,
            "table_rows_not_loaded": len([d for d in table.get("not_loaded") or [] if d.get("intervention") == item.get("id")])}
