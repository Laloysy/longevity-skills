"""Eight-component column, Supplementary Table S2(a), PDF page 4.

DOI 10.64898/2026.10.15.26365671 (Simhal et al., medRxiv 2026).
The 120-month horizon is in the cited BioAge R/phenoage_calc.R,
commit b1f9fc02f086cd4aa74185f2335ab1366082e7fe. No refitting here.
"""
INTERCEPT = -17.770519284
WEIGHTS = {
    "albumin_g_l": -0.028894491,
    "creatinine_umol_l": 0.0068392,
    "glucose_mmol_l": 0.104152143,
    "lymphocyte_pct": -0.011517186,
    "mcv_fl": 0.024864997,
    "rdw_pct": 0.241783074,
    "alp_u_l": 0.002104687,
    "wbc_10e3_ul": 0.061915138,
    "age": 0.077707238,
}
UNITS = {
    "albumin_g_l": "g/L", "creatinine_umol_l": "umol/L",
    "glucose_mmol_l": "mmol/L", "lymphocyte_pct": "%",
    "mcv_fl": "fL", "rdw_pct": "%", "alp_u_l": "U/L",
    "wbc_10e3_ul": "10^3/uL",
}
GAMMA = 0.007459589
AGE_INTERCEPT = 83.602451
LOG_SCALE = 1
AGE_SLOPE = 0.085489137
HORIZON_MONTHS = 120
TITLE = "八项版表型年龄报告"
BOUNDARY = "预印本，未经同行评审；八项版表型年龄是血液指标的模型读数，在癌症中可能反映疾病负担，不能据此认定真实生物年龄、衰老速度、肿瘤分期或个人预后，也不能据此开始或停止任何药物。"
