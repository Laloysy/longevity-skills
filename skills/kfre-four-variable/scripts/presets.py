"""Tangri et al., JAMA 2016; eAppendix 2, PDF page 9 (bold preferred rows).

Only original four-variable coefficients are used. Region changes S0, not LP.
No constants inferred from third-party calculators or fitted outputs.
"""
BETA = {'age': -0.2201, 'male': 0.2467, 'egfr': -0.5567, 'log_acr': 0.4510}
CENTER = {'age': 7.036, 'male': 0.5642, 'egfr': 7.222, 'log_acr': 5.137}
SCALE = {'age': 10, 'egfr': 5}
SURVIVAL = {
    'north-america': {2: 0.9750, 5: 0.9240},
    'non-north-america': {2: 0.9832, 5: 0.9365},
}
UNITS = {'age': 'a', 'egfr_ml_min_1_73m2': 'mL/min/1.73m2', 'acr_mg_g': 'mg/g'}
CALIBRATION = {'north-america': '北美：原始四变量方程',
               'non-north-america': '非北美：地区校准的原始四变量方程'}
EGFR_UPPER_EXCLUSIVE = 60  # Methods, Participating Cohorts.
