"""Printed constants: Supplementary Methods Tables 1–3, Cambridge pp.12–14.

Use the more precise coefficients explicitly printed in Table 3, not fitted
constants. SBP coefficients here are per mmHg, unlike main Table 2 (per 10 mmHg).
The Table 1 region coefficients are used consistently; see contract.md for
conflicting worked examples and its independent graphical-abstract validation.
"""
MEASUREMENT_UNITS = {'sbp_mmhg': 'mmHg', 'tc_mmol_l': 'mmol/L', 'hdl_mmol_l': 'mmol/L'}
CENTER = {'age': 73, 'sbp_mmhg': 150, 'tc_mmol_l': 6, 'hdl_mmol_l': 1.4}
COEFFICIENTS = {
    'male': {'age': 0.0634, 'diabetes': 0.4245, 'smoker': 0.3524,
             'sbp_mmhg': 0.0094, 'tc_mmol_l': 0.0850, 'hdl_mmol_l': -0.3564,
             'age_diabetes': -0.0174, 'age_smoker': -0.0247,
             'age_sbp_mmhg': -0.0005, 'age_tc_mmol_l': 0.0073, 'age_hdl_mmol_l': 0.0091,
             'survival': 0.7576, 'mean_lp': 0.0929},
    'female': {'age': 0.0789, 'diabetes': 0.6010, 'smoker': 0.4921,
               'sbp_mmhg': 0.0102, 'tc_mmol_l': 0.0605, 'hdl_mmol_l': -0.3040,
               'age_diabetes': -0.0107, 'age_smoker': -0.0255,
               'age_sbp_mmhg': -0.0004, 'age_tc_mmol_l': -0.0009, 'age_hdl_mmol_l': 0.0154,
               'survival': 0.8082, 'mean_lp': 0.229},
}
RESCALING = {
    'low': {'male': (-0.34, 1.19), 'female': (-0.52, 1.01)},
    'moderate': {'male': (0.01, 1.25), 'female': (-0.1, 1.1)},
    'high': {'male': (0.08, 1.15), 'female': (0.38, 1.09)},
    'very_high': {'male': (0.05, 0.7), 'female': (0.38, 0.69)},
}
REGION_LABELS = {'low': '低风险地区', 'moderate': '中等风险地区', 'high': '高风险地区', 'very_high': '很高风险地区'}
# Conservative product scope, not a claim that CONOR's oldest participant was 89.
ACCEPTED_AGES = (70, 89)
TITLE = 'SCORE2-OP 十年心血管事件风险'
VALIDATION_NOTE = ('已复现正式图形摘要的男女四地区示例；补充方法表 3 的另两例使用不同校准参数，'
                   '本报告统一采用补充方法表 1 的地区参数。')
BOUNDARY = ('这是历史人群方程的模型估计，不是诊断、个人寿命或治疗获益预测；'
            '目标值变化仅是模型情景，不能据此开始、停止或调整药物。'
            '地区校准不能按族裔选择，也未对中国人群重新校准。')
